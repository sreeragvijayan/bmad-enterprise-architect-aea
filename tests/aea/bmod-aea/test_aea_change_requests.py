# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.6: Phase H change request intake (`ingest-decision` with `change_requests`, written as Change Management
records CR1, CR2, ... with association links to their drivers, work packages and applies_to elements), and the legacy
rule-pack fallback (a --rule-pack named togaf-archimate-rules.yaml falls back to aea-rules.yaml with a structured warning),
and the rule-pack migration helper (`migrate-rules`, rewriting legacy references in _bmad/config.toml and manifest.yaml).
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_change_requests.py"""

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_handoff_ingest import IntakeMixin, element_on_disk, model_bytes, on_disk, principled_model, stderr_json  # noqa: E402
from test_aea_model_v11 import RepoTest  # noqa: E402
from test_aea_publish import PublishTestCase, docx_text, needs_docx, publisher  # noqa: E402

aea_model = base.aea_model
PACK = aea_model.DEFAULT_RULE_PACK


def without_recorded_change_requests(model: dict) -> dict:
    """The principled model less its one recorded change request (CR1), so numbering starts afresh."""
    model["motivation"]["elements"] = [e for e in model["motivation"]["elements"] if e["id"] != "req-ig-cr1"]
    for data in model.values():
        if isinstance(data, dict) and data.get("relationships"):
            data["relationships"] = [r for r in data["relationships"] if "req-ig-cr1" not in (r["source"], r["target"])]
    return model


CHANGE_RECEIPT = {
    "from": "arb", "date": "2026-12-12",
    "change_requests": [
        {"title": "Add sanctions screening to KYC", "kind": "incremental", "status": "approved", "rationale": "New regulator guidance.",
         "driver": "drv-churn", "work_package": "wp-kyc", "applies_to": ["app-kyc", "cap-kyc"]},
        {"id": "CR Portal Rebuild", "title": "Rebuild the customer portal", "kind": "re-architecting", "rationale": "The portal cannot scale.",
         "driver": ["drv-churn"], "applies_to": "app-portal"},
    ],
}


def relationships_on_disk(repo: Path) -> list[dict]:
    return [r for d in on_disk(repo).values() for r in d.get("relationships") or []]


class ChangeRequestIntakeTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(principled_model())

    def decide(self, data, *extra, code=0):
        return self.ingest(data, *extra, name="receipt.yaml", code=code, command="ingest-decision")

    def refuse(self, data):
        return "\n".join(self.refused(data, name="receipt.yaml", command="ingest-decision"))

    def test_dry_run_numbers_records_after_those_recorded_and_writes_nothing(self):
        before = model_bytes(self.repo)
        result = self.decide(CHANGE_RECEIPT, "--dry-run")
        self.assertEqual([(r["id"], r["section"], r["ref"], r["status"]) for r in result["records_added"]],
                         [("req-cr-add-sanctions-screening-to-kyc", "Change requests", "CR2", "approved"),  # CR1 is in the fixture
                          ("cr-portal-rebuild", "Change requests", "CR3", "raised")])
        self.assertEqual(result["summary"]["records_added"], 2)
        self.assertEqual(result["summary"]["relationships_added"], 6)
        self.assertTrue(result["check"]["ok"])
        self.assertIn("model/motivation.yaml", result["preview"])
        self.assertEqual(model_bytes(self.repo), before)

    def test_numbering_starts_at_cr1_in_a_model_without_change_requests(self):
        self.write(without_recorded_change_requests(principled_model()))
        result = self.decide(CHANGE_RECEIPT)
        self.assertEqual([r["ref"] for r in result["records_added"]], ["CR1", "CR2"])
        later = self.decide({"from": "po", "change_requests": [{"title": "Retire the paper form", "applies_to": ["app-portal"]}]})
        self.assertEqual(later["records_added"][0]["ref"], "CR3")

    def test_apply_writes_change_management_records_with_links(self):
        result = self.decide(CHANGE_RECEIPT)
        self.assertIn("snapshot", result)
        cr = element_on_disk(self.repo, "req-cr-add-sanctions-screening-to-kyc")
        self.assertEqual((cr["type"], cr["source"], cr["description"]), ("Requirement", "Change Management, Change requests, CR2", "New regulator guidance."))
        self.assertEqual(cr["attributes"], {"kind": "incremental", "status": "approved", "rationale": "New regulator guidance.",
                                            "decided_by": "Architecture Review Board", "decided_on": "2026-12-12"})
        rels = relationships_on_disk(self.repo)
        for target, label in (("drv-churn", "driven by"), ("wp-kyc", "implemented by"), ("app-kyc", "applies to"), ("cap-kyc", "applies to")):
            self.assertIn({"source": cr["id"], "type": "association", "target": target, "label": label}, rels)
        rebuild = element_on_disk(self.repo, "cr-portal-rebuild")
        self.assertEqual(rebuild["attributes"]["kind"], "new_cycle")  # TOGAF's re-architecting class is a new ADM cycle
        self.assertEqual((rebuild["attributes"]["status"], rebuild["attributes"]["raised_by"], rebuild["attributes"]["raised_on"]),
                         ("raised", "Architecture Review Board", "2026-12-12"))
        self.assertNotIn("decided_by", rebuild["attributes"])
        self.assertIn({"source": "cr-portal-rebuild", "type": "association", "target": "app-portal", "label": "applies to"}, rels)
        self.assertFalse(any(r["source"] == "cr-portal-rebuild" and r["label"] == "implemented by" for r in rels))
        code, result = self.run_cli("check", "--repository", str(self.repo), "--phase", "h")
        self.assertEqual([f for f in result["findings"] if f["severity"] == "error"], [])

    def test_gate_check_reads_the_undecided_change_request(self):
        self.decide(CHANGE_RECEIPT)
        _, gates = self.run_cli("gate-check", "--repository", str(self.repo), "--gate", "gh")
        item = next(i for g in gates["gates"] for i in g["items"] if i["check"] == "change-requests")
        self.assertEqual(item["status"], "warn")
        self.assertIn("cr-portal-rebuild", item["elements"])  # raised: no decision yet (req-cm-hr1 in the fixture is undecided too)
        self.assertNotIn("req-cr-add-sanctions-screening-to-kyc", item["elements"])  # approved
        self.decide({"from": "arb", "change_requests": [{"id": "cr-portal-rebuild", "title": "Rebuild the customer portal", "status": "under review"}]})
        _, gates = self.run_cli("gate-check", "--repository", str(self.repo), "--gate", "gh")
        item = next(i for g in gates["gates"] for i in g["items"] if i["check"] == "change-requests")
        self.assertIn("cr-portal-rebuild", item["elements"])  # under_review is still undecided

    def test_top_level_work_package_is_the_default(self):
        result = self.decide({"from": "sa", "work_package": "wp-platform", "change_requests": [{"title": "Patch the base image", "applies_to": ["app-kyc"]}]})
        self.assertIn({"relationship": "req-cr-patch-the-base-image -[association:implemented by]-> wp-platform", "layer": "motivation"}, result["relationships_added"])

    def test_reapplying_is_unchanged_and_a_decision_updates_the_record(self):
        raised = {"from": "po", "change_requests": [{"title": "Retire the paper form", "applies_to": ["app-portal"], "driver": "drv-churn"}]}
        first = self.decide(raised)
        eid = first["records_added"][0]["id"]
        self.assertEqual(element_on_disk(self.repo, eid)["attributes"]["raised_by"], "Sofia (Product Owner)")
        again = self.decide(raised)
        self.assertEqual((again["unchanged"], again["records_added"]), ([eid], []))
        self.assertIn("nothing to change", again["notice"])
        decided = {"from": "arb", "date": "2027-01-05", "change_requests": [{"title": "Retire the paper form", "status": "approved", "kind": "targeted update", "work_package": "wp-kyc"}]}
        result = self.decide(decided)
        changes = result["records_updated"][0]["changes"]
        self.assertEqual(changes["attributes.status"], {"from": "raised", "to": "approved"})
        self.assertEqual(changes["attributes.kind"], {"from": None, "to": "targeted_update"})
        attrs = element_on_disk(self.repo, eid)["attributes"]
        self.assertEqual((attrs["decided_by"], attrs["decided_on"], attrs["raised_by"]), ("Architecture Review Board", "2027-01-05", "Sofia (Product Owner)"))
        self.assertEqual(element_on_disk(self.repo, eid)["source"], f"Change Management, Change requests, {first['records_added'][0]['ref']}")
        self.assertIn({"source": eid, "type": "association", "target": "wp-kyc", "label": "implemented by"}, relationships_on_disk(self.repo))

    def test_change_requests_alone_make_a_receipt_and_mix_with_decisions(self):
        result = self.decide({"from": "arb", "decisions": [{"title": "Event-driven KYC verdicts", "applies_to": ["app-kyc"]}],
                              "change_requests": [{"title": "Add sanctions screening", "applies_to": ["app-kyc"]}]})
        self.assertEqual([r["section"] for r in result["records_added"]], ["Architecture decisions", "Change requests"])

    def test_strict_validation_lists_every_problem_and_writes_nothing(self):
        before = model_bytes(self.repo)
        text = self.refuse({"from": "arb", "change_requests": [
            {"title": "a", "kind": "big", "applies_to": ["app-kyc"]},
            {"title": "b", "status": "maybe"},
            {"title": "c", "driver": "wp-kyc"},
            {"title": "d", "work_package": "app-kyc"},
            {"title": "e", "applies_to": ["nope"]},
            {"title": "f", "owner": "CIO"},
            {"kind": "incremental"},
            "not a mapping",
            {"title": "g", "applies_to": 7},
        ]})
        for expected in ("change_requests[0]: `kind` is 'big'", "change_requests[1]: `status` is 'maybe'",
                         "change_requests[2]: `driver` names 'wp-kyc', a Work Package, not a Driver",
                         "change_requests[3]: `work_package` names 'app-kyc', a Logical Application Component, not a Work Package",
                         "change_requests[4]: `applies_to` names 'nope', which is not an element in the model",
                         "change_requests[5]: key 'owner' is not allowed here", "change_requests[6]: `title` is required",
                         "change_requests[7]: must be a mapping", "change_requests[8]: `applies_to` must be a list of element ids"):
            self.assertIn(expected, text)
        self.assertEqual(model_bytes(self.repo), before)

    def test_a_non_record_with_the_same_id_is_refused(self):
        text = self.refuse({"from": "arb", "change_requests": [{"id": "req-mr-cutover", "title": "Cut over early"}]})
        self.assertIn("is already a Requirement in the model that is not a governance record", text)

    def test_change_requests_must_be_a_list(self):
        self.assertIn("`change_requests` must be a list", self.refuse({"from": "arb", "change_requests": {"title": "x"}}))

    def test_empty_receipt_names_change_requests(self):
        self.assertIn("change_requests", self.refuse({"from": "arb"}))


# ---------------------------------------------------------------- open / active change requests in work-package handoffs


def handoff_change_request_model() -> dict:
    """The principled model (less its fixture CR1) with five Phase H change requests: tied to wp-kyc directly (`implemented by`)
    and open or implemented; tied through `applies to` the KYC Engine in its scope and open or rejected; and one open but tied
    only to the platform work package."""
    model = without_recorded_change_requests(principled_model())
    cm = "Change Management, Change requests"
    model["motivation"]["elements"] += [
        {"id": "cr-direct", "type": "Requirement", "name": "Add sanctions screening", "source": f"{cm}, CR1", "attributes": {"status": "approved", "kind": "incremental"}},
        {"id": "cr-direct-done", "type": "Requirement", "name": "Drop the fax channel", "source": f"{cm}, CR2", "attributes": {"status": "implemented"}},
        {"id": "cr-applies", "type": "Requirement", "name": "Score fraud in the engine", "source": f"{cm}, CR3", "attributes": {"status": "under_review"}},
        {"id": "cr-applies-no", "type": "Requirement", "name": "Replace the engine", "source": f"{cm}, CR4", "attributes": {"status": "Rejected"}},
        {"id": "cr-elsewhere", "type": "Requirement", "name": "Patch the base image", "source": f"{cm}, CR5", "attributes": {"status": "raised"}},
    ]
    model["motivation"]["relationships"] += [
        {"source": "cr-direct", "type": "association", "target": "drv-churn", "label": "driven by"},
        {"source": "cr-direct", "type": "association", "target": "wp-kyc", "label": "implemented by"},
        {"source": "cr-direct-done", "type": "association", "target": "wp-kyc", "label": "implemented by"},
        {"source": "cr-applies", "type": "association", "target": "app-kyc", "label": "applies to"},
        {"source": "cr-applies-no", "type": "association", "target": "app-kyc", "label": "applies to"},
        {"source": "cr-elsewhere", "type": "association", "target": "wp-platform", "label": "implemented by"},
    ]
    return model


class HandoffChangeRequestTest(PublishTestCase):
    def test_scope_holds_open_change_requests_tied_directly_or_through_applies_to(self):
        r = self.reader(handoff_change_request_model())
        scope = publisher.work_package_scope(r, "wp-kyc")
        crs = {c["id"]: c for c in scope.change_requests}
        self.assertEqual(list(crs), ["cr-direct", "cr-applies"])
        self.assertTrue(crs["cr-direct"]["direct"])
        self.assertEqual((crs["cr-applies"]["direct"], crs["cr-applies"]["via"]), (False, ["app-kyc"]))
        self.assertIn("cr-applies", scope.governance)
        platform = [c["id"] for c in publisher.work_package_scope(r, "wp-platform").change_requests]
        self.assertIn("cr-elsewhere", platform)
        self.assertNotIn("cr-direct", platform)  # implemented by wp-kyc, and applies to nothing

    def test_handoff_markdown_lists_open_change_requests_only(self):
        result = self.handoff("--work-package", "wp-kyc", "--markdown-only", model=handoff_change_request_model())
        self.assertEqual(result["handoffs"]["wp-kyc"]["change_requests"], ["cr-direct", "cr-applies"])
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        section = text.split("## Open / active change requests", 1)[1].split("\n## ", 1)[0]
        self.assertIn("| CR1 | Add sanctions screening `cr-direct` | incremental | approved | Customer churn `drv-churn` | implemented by this work package |", section)
        self.assertIn("| CR3 | Score fraud in the engine `cr-applies` |  | under_review |  | applies to KYC Engine `app-kyc` |", section)
        for closed in ("cr-direct-done", "cr-applies-no", "cr-elsewhere"):
            self.assertNotIn(closed, section)
        self.assertIn("change_requests: [cr-direct, cr-applies]", text.split("## Scope manifest", 1)[1])

    def test_handoff_without_open_change_requests_says_so(self):
        model = without_recorded_change_requests(principled_model())
        result = self.handoff("--work-package", "wp-kyc", "--markdown-only", model=model)
        self.assertEqual(result["handoffs"]["wp-kyc"]["change_requests"], [])
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        self.assertIn("No open or active change request is tied to this work package.", text)
        self.assertNotIn("change_requests:", text.split("## Scope manifest", 1)[1])

    @needs_docx
    def test_handoff_docx_carries_the_change_requests(self):
        self.handoff("--work-package", "wp-kyc", model=handoff_change_request_model())
        text = docx_text(self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.docx")
        self.assertIn("Open / active change requests", text)
        self.assertIn("implemented by this work package", text)
        self.assertIn("applies to KYC Engine app-kyc", text)


# ---------------------------------------------------------------- legacy rule pack fallback


class LegacyRulePackFallbackTest(RepoTest):
    def setUp(self):
        super().setUp()
        self.write(base.valid_model())
        self.legacy = self.root / "pack" / aea_model.LEGACY_RULE_PACK_NAME
        self.legacy.parent.mkdir()

    def stale(self, path: Path):
        data = yaml.safe_load(PACK.read_text(encoding="utf-8"))
        data["elements"][0]["citation"] = "TOGAF 10, Content Metamodel"  # the v0.1 key the engine rejects
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def load_quietly(self, rule_pack):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            pack = aea_model.load_pack(str(rule_pack))
        return pack, json.loads(err.getvalue())

    def test_missing_legacy_pack_falls_back_to_the_bundled_pack_with_a_structured_warning(self):
        pack, emitted = self.load_quietly(self.legacy)
        self.assertEqual(pack.path, PACK)
        w = pack.warning
        self.assertEqual((w["code"], w["severity"], w["requested"], w["used"], w["bundled"], w["skipped"]),
                         ("legacy-rule-pack", "warning", str(self.legacy), str(PACK), True, []))
        self.assertIn("not found", w["reason"])
        self.assertIn("modules.aea.rule_pack", w["action"])
        self.assertEqual(emitted, {"warning": w, "notice": pack.notice})

    def test_stale_legacy_pack_and_stale_sibling_fall_back_to_the_bundled_pack(self):
        self.stale(self.legacy)
        sibling = self.legacy.with_name("aea-rules.yaml")
        self.stale(sibling)
        pack, _ = self.load_quietly(self.legacy)
        self.assertEqual(pack.path, PACK)
        self.assertIn("citation", pack.warning["reason"])
        self.assertEqual([s["path"] for s in pack.warning["skipped"]], [str(sibling)])
        self.assertIn("citation", pack.warning["skipped"][0]["reason"])

    def test_sibling_that_loads_is_preferred_and_not_bundled(self):
        self.stale(self.legacy)
        sibling = self.legacy.with_name("aea-rules.yaml")
        shutil.copy(PACK, sibling)
        pack, _ = self.load_quietly(self.legacy)
        self.assertEqual((pack.path, pack.warning["used"], pack.warning["bundled"]), (sibling, str(sibling), False))

    def test_unparseable_or_malformed_legacy_pack_falls_back(self):
        self.legacy.write_text("elements: [unclosed\n", encoding="utf-8")
        pack, _ = self.load_quietly(self.legacy)
        self.assertEqual(pack.path, PACK)
        self.assertIn("invalid YAML", pack.warning["reason"])
        self.legacy.write_text("- just\n- a list\n", encoding="utf-8")
        pack, _ = self.load_quietly(self.legacy)
        self.assertEqual(pack.path, PACK)
        self.assertIn("not a mapping", pack.warning["reason"])

    def test_commands_carry_the_warning_in_their_results(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, check = self.check("b", "--rule-pack", str(self.legacy))
            _, rules = self.run_cli("rules", "--rule-pack", str(self.legacy))
            _, gates = self.run_cli("gate-check", "--repository", str(self.repo), "--rule-pack", str(self.legacy))
        self.assertEqual(code, 0, check["findings"])
        for result in (check, rules, gates):
            self.assertEqual(result["warnings"][0]["code"], "legacy-rule-pack")
            self.assertIn("not found", result["notice"])
        self.assertEqual(rules["rule_pack"], str(PACK))

    def test_ingest_decision_carries_the_warning(self):
        self.write(principled_model())
        source = self.root / "receipt.yaml"
        source.write_text(yaml.safe_dump({"from": "arb", "change_requests": [{"title": "Add sanctions screening", "applies_to": ["app-kyc"]}]}), encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            code, result = self.run_cli("ingest-decision", "--repository", str(self.repo), "--rule-pack", str(self.legacy), "--source", str(source), "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["warnings"][0]["used"], str(PACK))
        self.assertEqual(result["records_added"][0]["ref"], "CR2")

    def test_clean_loads_carry_no_warning(self):
        _, check = self.check("b")
        self.assertNotIn("warnings", check)
        shutil.copy(PACK, self.legacy)
        pack = aea_model.load_pack(str(self.legacy))  # a migrated pack under the old name still counts
        self.assertEqual((pack.path, pack.warning, pack.notice), (self.legacy, None, None))

    def test_other_broken_packs_still_refuse(self):
        broken = self.root / "pack" / "my-rules.yaml"
        self.stale(broken)
        code, err = stderr_json("check", "--repository", str(self.repo), "--phase", "b", "--rule-pack", str(broken))
        self.assertEqual(code, 2)
        self.assertIn("citation", err["error"])

    def test_a_broken_bundled_pack_is_still_an_input_error(self):
        broken = self.root / "bundled" / "aea-rules.yaml"
        broken.parent.mkdir()
        self.stale(broken)
        original = aea_model.DEFAULT_RULE_PACK
        aea_model.DEFAULT_RULE_PACK = broken
        self.addCleanup(setattr, aea_model, "DEFAULT_RULE_PACK", original)
        with self.assertRaises(aea_model.InputError) as raised:
            aea_model.load_pack(str(self.legacy))
        self.assertIn("no aea-rules.yaml loads in its place", str(raised.exception))


# ---------------------------------------------------------------- migrate-rules


CONFIG = """# BMad configuration
[core]
output_folder = "{project-root}/_bmad-output"

[modules.aea]
architecture_repository = "{project-root}/architecture"
rule_pack = "{project-root}/_bmad/aea/scripts/togaf-archimate-rules.yaml"  # set at install
"""

MANIFEST = """# Architecture repository manifest
name: Northbridge
rule_pack: ../_bmad/aea/scripts/togaf-archimate-rules.yaml
initiatives:
  - {id: kyc, name: KYC uplift, status: active, owner: CIO}
"""


class MigrateRulesTest(unittest.TestCase):
    run_cli = base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workspace = Path(self.tmp.name)
        self.config = self.workspace / "_bmad" / "config.toml"
        self.manifest = self.workspace / "architecture" / "manifest.yaml"
        self.scripts = self.workspace / "_bmad" / "aea" / "scripts"
        self.scripts.mkdir(parents=True)
        shutil.copy(PACK, self.scripts / "aea-rules.yaml")  # the installed pack
        self.manifest.parent.mkdir()
        self.config.write_text(CONFIG, encoding="utf-8")
        self.manifest.write_text(MANIFEST, encoding="utf-8")

    def migrate(self, *extra):
        code, result = self.run_cli("migrate-rules", "--workspace", str(self.workspace), *extra)
        self.assertEqual(code, 0, result)
        return result

    def test_rewrites_both_files_and_reports_them(self):
        result = self.migrate()
        self.assertEqual([u["file"] for u in result["updated"]], [str(self.config), str(self.manifest)])
        self.assertEqual(result["summary"], {"files_updated": 2, "references_rewritten": 2})
        self.assertEqual((result["unchanged"], result["missing"], result["dry_run"]), ([], [], False))
        self.assertNotIn("warnings", result)
        config_change = result["updated"][0]["changes"][0]
        self.assertEqual((config_change["line"], config_change["rule_pack"], config_change["target_exists"]),
                         (7, "{project-root}/_bmad/aea/scripts/aea-rules.yaml", True))
        self.assertEqual(config_change["to"], 'rule_pack = "{project-root}/_bmad/aea/scripts/aea-rules.yaml"  # set at install')
        self.assertEqual(self.config.read_text(encoding="utf-8"), CONFIG.replace("togaf-archimate-rules.yaml", "aea-rules.yaml"))  # comments kept
        self.assertEqual(self.manifest.read_text(encoding="utf-8"), MANIFEST.replace("togaf-archimate-rules.yaml", "aea-rules.yaml"))
        self.assertTrue(result["updated"][1]["changes"][0]["target_exists"])  # relative to the repository, where manifest.yaml is

    def test_dry_run_reports_and_writes_nothing(self):
        result = self.migrate("--dry-run")
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["summary"]["files_updated"], 2)
        self.assertEqual(self.config.read_text(encoding="utf-8"), CONFIG)
        self.assertEqual(self.manifest.read_text(encoding="utf-8"), MANIFEST)

    def test_second_run_changes_nothing(self):
        self.migrate()
        result = self.migrate()
        self.assertEqual((result["updated"], result["unchanged"]), ([], [str(self.config), str(self.manifest)]))
        self.assertEqual(result["summary"], {"files_updated": 0, "references_rewritten": 0})

    def test_only_rule_pack_keys_are_rewritten(self):
        text = '# was togaf-archimate-rules.yaml before v0.2\nnote = "togaf-archimate-rules.yaml"\n"modules.aea.rule_pack" = \'C:/packs/togaf-archimate-rules.yaml\'\r\n'
        self.config.write_bytes(text.encode("utf-8"))
        result = self.migrate("--dry-run")
        changes = result["updated"][0]["changes"]
        self.assertEqual([c["line"] for c in changes], [3])
        self.assertEqual(changes[0]["rule_pack"], "C:/packs/aea-rules.yaml")
        self.migrate()
        self.assertEqual(self.config.read_bytes(), text.replace("C:/packs/togaf-archimate-rules.yaml", "C:/packs/aea-rules.yaml").encode("utf-8"))  # CRLF kept

    def test_missing_target_warns_and_names_a_tailored_copy(self):
        tailored = self.workspace / "packs"
        tailored.mkdir()
        shutil.copy(PACK, tailored / aea_model.LEGACY_RULE_PACK_NAME)
        self.manifest.write_text(f"rule_pack: {tailored.as_posix()}/togaf-archimate-rules.yaml\n", encoding="utf-8")
        result = self.migrate()
        (warning,) = result["warnings"]
        self.assertEqual((warning["code"], warning["file"], warning["line"]), ("rule-pack-target-missing", str(self.manifest), 1))
        self.assertIn("rename your tailored copy", warning["action"])
        self.assertFalse(result["updated"][1]["changes"][0]["target_exists"])

    def test_absent_files_are_reported_missing_and_repository_can_be_named(self):
        self.manifest.unlink()
        other = self.workspace / "ea"
        other.mkdir()
        (other / "manifest.yaml").write_text(MANIFEST, encoding="utf-8")
        result = self.migrate("--repository", str(other))
        self.assertEqual([u["file"] for u in result["updated"]], [str(self.config), str(other / "manifest.yaml")])
        self.config.unlink()
        result = self.migrate()
        self.assertEqual(result["missing"], [str(self.config), str(self.manifest)])
        self.assertEqual(result["scanned"], [])

    def test_missing_workspace_is_a_usage_error(self):
        code, err = stderr_json("migrate-rules", "--workspace", str(self.workspace / "nope"))
        self.assertEqual(code, 2)
        self.assertIn("no workspace folder", err["error"])

    def test_migrated_config_loads_without_a_warning(self):
        self.migrate()
        reference = (self.scripts / "aea-rules.yaml")
        pack = aea_model.load_pack(str(reference))
        self.assertEqual((pack.path, pack.warning), (reference, None))


class ReleaseDocsTest(unittest.TestCase):
    def test_release_docs_describe_v160(self):
        root = Path(__file__).resolve().parents[3]
        read = lambda *parts: (root.joinpath(*parts)).read_text(encoding="utf-8")
        readme_only, changelog = read("README.md"), read("CHANGELOG.md")
        readme = readme_only + "\n" + read("docs", "cli-reference.md")  # the CLI reference moved to docs/ in v3.0.0
        self.assertIn("## 1.6.0 - 2026-12-14", changelog)  # kept below the newer releases
        self.assertIn("## 1.7.0 - 2026-12-14", changelog)
        self.assertIn("## 1.8.0 - 2026-12-14", changelog)
        self.assertIn("## 1.9.0 - 2026-12-14", changelog)
        self.assertIn("## 2.0.0 - 2026-12-14", changelog)
        self.assertLess(changelog.index("## 1.9.0"), changelog.index("## 1.8.0"))  # newest release first
        self.assertLess(changelog.index("## 2.0.0"), changelog.index("## 1.9.0"))
        self.assertIn("## 2.1.0 - 2026-12-14", changelog)
        self.assertLess(changelog.index("## 2.1.0"), changelog.index("## 2.0.0"))
        self.assertIn("## 2.2.0 - 2026-12-15", changelog)
        self.assertLess(changelog.index("## 2.2.0"), changelog.index("## 2.1.0"))
        self.assertIn("## 2.3.0 - 2026-12-15", changelog)
        self.assertLess(changelog.index("## 2.3.0"), changelog.index("## 2.2.0"))
        self.assertIn("## 2.4.0 - 2026-12-16", changelog)
        self.assertLess(changelog.index("## 2.4.0"), changelog.index("## 2.3.0"))
        self.assertIn("## 2.5.0 - 2026-12-17", changelog)
        self.assertLess(changelog.index("## 2.5.0"), changelog.index("## 2.4.0"))
        self.assertIn("## 2.6.0 - 2026-12-19", changelog)
        self.assertLess(changelog.index("## 2.6.0"), changelog.index("## 2.5.0"))
        self.assertIn("## 2.7.0 - 2026-12-19", changelog)
        self.assertLess(changelog.index("## 2.7.0"), changelog.index("## 2.6.0"))
        self.assertIn("## 3.0.0 - 2026-12-19", changelog)
        self.assertLess(changelog.index("## 3.0.0"), changelog.index("## 2.7.0"))
        self.assertIn("## 3.0.1 - 2026-12-19", changelog)
        self.assertLess(changelog.index("## 3.0.1"), changelog.index("## 3.0.0"))
        self.assertIn("## 3.1.0 - 2026-12-19", changelog)
        self.assertLess(changelog.index("## 3.1.0"), changelog.index("## 3.0.1"))
        self.assertIn("## 3.1.1 - 2026-12-20", changelog)
        self.assertLess(changelog.index("## 3.1.1"), changelog.index("## 3.1.0"))
        self.assertIn("## 3.1.2 - 2026-12-21", changelog)
        self.assertLess(changelog.index("## 3.1.2"), changelog.index("## 3.1.1"))
        self.assertIn("## 3.1.3 - 2026-12-20", changelog)
        self.assertLess(changelog.index("## 3.1.3"), changelog.index("## 3.1.2"))
        self.assertIn("## 3.1.4 - 2026-12-21", changelog)
        self.assertLess(changelog.index("## 3.1.4"), changelog.index("## 3.1.3"))
        self.assertIn("## 3.1.5 - 2026-12-21", changelog)
        self.assertLess(changelog.index("## 3.1.5"), changelog.index("## 3.1.4"))
        self.assertEqual(base.MODULE_VERSION, "3.1.5")
        toml = read("skills", "aea", "bmod-aea", "bmod.toml")
        self.assertIn('version = "3.1.5"', toml)
        self.assertIn('"scripts/aea_xml.py"', toml)  # aea_model.py loads it at start-up, so the module must ship it
        for script in ("aea_evidence.py", "aea_adr.py", "aea_ci.py", "aea_process.py", "aea_tier.py", "aea_impact.py", "aea_decision.py",
                       "aea_preflight.py", "aea_explorer.py", "aea_audit.py", "aea_rulepack.py", "aea_gates.py", "aea_handoffs.py",
                       "aea_bootstrap.py", "aea_ingest.py", "aea_receipts.py", "aea_lifecycle.py", "aea_portfolio.py", "aea_opmodel.py",
                       "aea_views.py", "aea_checks.py", "aea_contradictions.py", "aea_includes.py", "aea_dispensations.py"):
            self.assertIn(f'"scripts/{script}"', toml)
        self.assertIn("Known limits (v3.1.5)", read("docs", "cli-reference.md"))
        # v3.1.0: baseline includes, git sync and time-bound local dispensations, with their E2E scenario
        for text, where in ((readme, "README"), (changelog, "CHANGELOG")):
            for phrase in ("dispensations:", "include-ref-eliminated", "sync", "baseline_dispensations", "suppressions"):
                self.assertIn(phrase, text, (where, phrase))
        # v2.4.0: decision review packs, the pre-flight linter, the offline explorer and their E2E scenario
        for text, where in ((readme, "README"), (changelog, "CHANGELOG")):
            for phrase in ("decision-pack --target", "preflight", "--proposal", "explore", "--as-of", "decision_preflight_explorer"):
                self.assertIn(phrase, text, (where, phrase))
        # v2.3.0: multi-hop typed-graph impact analysis and the sensitivity keys
        for text, where in ((readme, "README"), (changelog, "CHANGELOG")):
            for phrase in ("impact --target", "--direction", "--max-depth", "trust_zone", "data_classification", "pii",
                           "sensitivity-attribute", "impact_trust_lineage"):
                self.assertIn(phrase, text, (where, phrase))
        # v2.2.0: process architecture, tier routing and the E2E benchmark suite
        for text, where in ((readme, "README"), (changelog, "CHANGELOG")):
            for phrase in ("processes:", "process-hierarchy", "tier:", "tier-invalid", "evals/run_evals.py"):
                self.assertIn(phrase, text, (where, phrase))
        # v2.1.0: evidence and provenance, ADRn records, principle conflicts and material-change review, pr-check and query
        skill = read("skills", "aea", "aea-agent-chief-architect", "SKILL.md")
        for text, where in ((readme, "README"), (changelog, "CHANGELOG"), (skill, "Chief Architect skill")):
            for phrase in ("pr-check", "--baseline", "query --touches", "adrs:", "options_considered", "evidence"):
                self.assertIn(phrase, text, (where, phrase))
        for phrase in ("SARIF 2.1.0", "evidence-stale", "adr-principle-conflict", "adr-review-required", "review_required",
                       "max_evidence_age_days", "--strict"):
            self.assertIn(phrase, changelog, ("CHANGELOG", phrase))
        self.assertIn("Trademarks & Non-Affiliation", readme_only)
        self.assertIn("not affiliated with, endorsed by, sponsored by or certified by The Open Group", " ".join(readme_only.split()))
        self.assertRegex(readme_only, r"The suite holds \d+ tests\.")
        # v2.0.0: tailoring, viewpoints, the exchange round trip, poly-repo includes and the manifest schema version
        for text, where in ((readme, "README"), (changelog, "CHANGELOG")):
            for phrase in ("tailoring:", "includes:", "schema_version", "upstream_findings", "include-cycle", "include-missing"):
                self.assertIn(phrase, text, (where, phrase))
        for phrase in ("aea_xml.py", "--extract-custom", "s2e_state", "heatmap", "readonly"):
            self.assertIn(phrase, changelog, ("CHANGELOG", phrase))
        self.assertIn("includes:", read("skills", "aea", "aea-agent-chief-architect", "SKILL.md"))
        for text, where in ((readme, "README"), (changelog, "CHANGELOG"), (aea_model.__doc__, "aea_model docstring")):
            for phrase in ("change_requests" if where != "aea_model docstring" else "change requests", "under_review", "legacy-rule-pack", "migrate-rules"):
                self.assertIn(phrase, text, (where, phrase))
        # v1.9.0: audit, typed flow attributes and hop budgets, first-class dispensations, change_ref and diff --phase h
        for text, where in ((readme, "README"), (changelog, "CHANGELOG")):
            for phrase in ("`audit", "unmodeled-service", "trust-zone-violation", "stale-work-package", "message_key", "contract_id",
                           "latency_budget", "flow-hop-budget", "DSn", "dispensation-expired", "dispensation-unratified", "change_ref",
                           "diff --phase h", "change_attribution"):
                self.assertIn(phrase, text, (where, phrase))
        for phrase in ("audit", "change_attribution", "change_ref"):
            self.assertIn(phrase, aea_model.__doc__, ("aea_model docstring", phrase))
        for skill in ("aea-agent-chief-architect", "aea-phase-h-change-mgmt"):
            self.assertIn("change_requests", read("skills", "aea", skill, "SKILL.md"), skill)
        for skill in ("aea-agent-chief-architect", "aea-phase-g-governance", "aea-phase-h-change-mgmt"):
            text = read("skills", "aea", skill, "SKILL.md")
            for phrase in ("audit", "flow-hop-budget", "dispensation-expired", "change_ref", "diff --phase h"):
                self.assertIn(phrase, text, (skill, phrase))


if __name__ == "__main__":
    unittest.main()

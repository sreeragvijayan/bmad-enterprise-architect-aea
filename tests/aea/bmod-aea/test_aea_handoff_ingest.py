# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.5.0: role-targeted handoffs (`handoff --target ba | pm | sa`: the EA Guardrails & Capability Context Pack
and the Phase G must-pass conformance checklist), discovery intake (`ingest`), return-receipt and ARB decision intake
(`ingest-decision`) and the Architecture-First Routing Rule (`init --with-routing-rule`).
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_handoff_ingest.py"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import element  # noqa: E402
from test_aea_publish import PublishTestCase, governed_model, publisher  # noqa: E402

aea_model = base.aea_model


def principled_model() -> dict:
    """The governed Phase H model with two principles (one tied to the KYC slice), both KYC Engine ends of the verdict flow
    in different trust zones, and an open question about the KYC capability."""
    model = governed_model()
    model["motivation"]["elements"] += [
        {"id": "pr-reuse", "type": "Principle", "name": "Reuse before build", "description": "Prefer shared services.", "source": "Architecture Principles, Application principles, PR1"},
        {"id": "pr-cloud", "type": "Principle", "name": "Cloud first", "source": "Architecture Principles, Technology principles, PR2"},
    ]
    model["motivation"].setdefault("relationships", []).append({"source": "pr-reuse", "type": "influence", "target": "req-mr-cutover"})
    element(model, "app-kyc")["attributes"] = {"trust_zone": "restricted"}
    element(model, "app-portal")["attributes"] = {"trust_zone": "dmz"}
    return model


def stderr_json(*argv):
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = aea_model.main(list(argv))
    return code, json.loads(err.getvalue())


def on_disk(repo: Path) -> dict:
    return {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted((repo / "model").glob("*.yaml"))}


def element_on_disk(repo: Path, eid: str) -> dict | None:
    return next((e for d in on_disk(repo).values() for e in d.get("elements") or [] if e["id"] == eid), None)


def model_bytes(repo: Path) -> dict:
    return {p.name: p.read_bytes() for p in sorted((repo / "model").glob("*.yaml"))}


# ---------------------------------------------------------------- handoff --target ba | pm


class GuardrailsPackTest(PublishTestCase):
    def test_ba_pack_is_written_to_the_named_file_with_every_section(self):
        out = Path(self.tmp.name) / "_bmad-output" / "planning-artifacts" / "ea-guardrails.md"
        result = self.handoff("--target", "ba", "--out", str(out), model=principled_model())
        self.assertEqual(result["target"], "ba")
        self.assertEqual(result["for"]["skill"], "bmad-agent-analyst")
        self.assertEqual(result["written"], [str(out)])
        text = out.read_text(encoding="utf-8")
        for heading in ("# EA Guardrails & Capability Context Pack", "## Strategic drivers and outcomes", "## Target capability boundaries and gaps",
                        "## Value streams", "## Enterprise principles", "## Active constraints", "## Open decisions", "## Boundary", "## Guardrail manifest"):
            self.assertIn(heading, text)
        self.assertIn("Mary, the Business Analyst", text)
        self.assertIn("product brief", text)
        self.assertIn("Customer churn `drv-churn`", text)
        self.assertIn("Identity Verification `cap-kyc`", text)
        self.assertIn("Acquire Customer `vs-acquire`: Apply → Verify", text)
        self.assertIn("Reuse before build `pr-reuse`: Prefer shared services.", text)
        self.assertEqual(result["counts"]["principles"], 2)

    def test_pm_pack_goes_into_an_out_folder_and_speaks_to_the_prd(self):
        out = Path(self.tmp.name) / "planning"
        result = self.handoff("--target", "pm", "--out", str(out), model=principled_model())
        path = out / "ea-guardrails.md"
        self.assertEqual(result["written"], [str(path)])
        text = path.read_text(encoding="utf-8")
        self.assertIn("John, the Product Manager (`bmad-agent-pm`)", text)
        self.assertIn("PRD", text)
        self.assertIn("target: pm", text)

    def test_default_location_is_the_handoff_folder(self):
        result = self.handoff("--target", "ba", model=principled_model())
        self.assertEqual(result["written"], [str(self.repo / "handoff" / "ea-guardrails.md")])

    def test_only_active_dispensations_and_non_record_constraints_are_guardrails(self):
        self.write(principled_model())
        pack, model, _ = aea_model.load(str(self.repo), None)
        g = aea_model.guardrails(model, pack)
        self.assertEqual([d["id"] for d in g["dispensations"]], ["con-ig-ds1"])  # ds2 expired, ds3 revoked
        self.assertEqual(g["dispensations"][0]["expires"], "2999-09-30")
        self.assertEqual(g["constraints"], ["con-tc-residency"])
        caps = {c["id"]: c for c in g["capabilities"]}
        self.assertEqual(caps["cap-kyc"]["owners"], ["ou-ops"])
        self.assertEqual(caps["cap-kyc"]["parent"], "cap-onboarding")
        self.assertEqual(g["value_streams"][0]["stages"], ["vs-acquire-apply", "vs-acquire-verify"])

    def test_ba_takes_no_work_package(self):  # --target pm with a work package is the PM/PO handoff (test_aea_handoff_views)
        self.handoff("--target", "ba", "--work-package", "wp-kyc", model=principled_model(), code=2)
        self.handoff("--target", "ba", "--list", code=2)
        self.handoff("--target", "ba", "--all", code=2)

    def test_initiative_scope_writes_under_its_folder(self):
        model = principled_model()
        element(model, "wp-kyc")["initiative"] = "kyc-uplift"
        self.write(model)
        result = self.handoff("--target", "ba", "--initiative", "kyc-uplift")
        self.assertEqual(result["written"], [str(self.repo / "handoff" / "initiatives" / "kyc-uplift" / "ea-guardrails.md")])
        self.assertIn("Initiative scope:", Path(result["written"][0]).read_text(encoding="utf-8"))

    def test_schema_errors_refuse_the_pack(self):
        model = principled_model()
        model["strategy"]["elements"].append({"id": "Bad Id", "type": "Business Capability", "name": "x"})
        self.handoff("--target", "ba", model=model, code=1)


# ---------------------------------------------------------------- handoff --target sa


class ConformanceChecklistTest(PublishTestCase):
    def test_sa_handoff_carries_the_phase_g_checklist(self):
        result = self.handoff("--target", "sa", "--work-package", "wp-kyc", "--markdown-only", model=principled_model())
        self.assertEqual(result["target"], "sa")
        counts = result["handoffs"]["wp-kyc"]["conformance"]
        self.assertEqual(counts["principles"], 2)
        self.assertGreaterEqual(counts["trust_zone_boundaries"], 1)
        self.assertGreaterEqual(counts["non_functional"], 3)
        self.assertEqual(counts["dispensations"], 2)  # con-ig-ds1 active, con-ig-ds3 revoked
        self.assertEqual(counts["items"], sum(v for k, v in counts.items() if k != "items"))
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        section = text.split("## Phase G must-pass conformance checklist", 1)[1].split("\n## ", 1)[0]
        self.assertIn("| [ ] | PG-01 | Principle | The design conforms to the principle Reuse before build `pr-reuse`", section)
        self.assertIn("(restricted)", section)
        self.assertIn("(dmz)", section)
        self.assertIn("`latency_ms`: 200", section)
        self.assertIn("active, expires 2999-09-30", section)
        self.assertIn("does not rely on the lapsed dispensation", section)
        self.assertLess(text.index("## Phase G must-pass"), text.index("## Boundary"))

    def test_default_handoff_is_unchanged(self):
        result = self.handoff("--work-package", "wp-kyc", "--markdown-only", model=principled_model())
        self.assertNotIn("target", result)
        self.assertNotIn("conformance", result["handoffs"]["wp-kyc"])
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        self.assertNotIn("conformance checklist", text)

    def test_checklist_items_are_numbered_and_ordered_by_area(self):
        r = self.reader(principled_model())
        items = publisher.conformance_checklist(r, publisher.work_package_scope(r, "wp-kyc"))
        self.assertEqual([i["id"] for i in items], [f"PG-{n:02d}" for n in range(1, len(items) + 1)])
        order = list(publisher.CONFORMANCE_AREAS)
        self.assertEqual([i["area"] for i in items], sorted((i["area"] for i in items), key=order.index))
        self.assertEqual(items[0]["on"], "tied to this scope")
        self.assertEqual(items[1]["on"], "enterprise-wide")

    def test_crossings_outside_the_scope_are_left_out(self):
        model = principled_model()
        element(model, "app-kyc")["attributes"] = {}
        r = self.reader(model)
        items = publisher.conformance_checklist(r, publisher.work_package_scope(r, "wp-kyc"))
        self.assertFalse([i for i in items if i["area"] == "Trust-zone boundary"])

    def test_sa_still_needs_a_work_package(self):
        self.write(principled_model())
        with self.assertRaises(SystemExit):
            self.run_cli("handoff", "--repository", str(self.repo), "--target", "sa")


# ---------------------------------------------------------------- ingest


class IntakeMixin:
    """Writes an intake source beside the repository and runs `ingest` or `ingest-decision` on it."""

    def source(self, data, name="intake.json") -> Path:
        folder = Path(self.tmp.name) / "intake"
        folder.mkdir(exist_ok=True)
        path = folder / name
        text = data if isinstance(data, str) else json.dumps(data) if name.endswith(".json") else yaml.safe_dump(data)
        path.write_text(text, encoding="utf-8")
        return path

    def ingest(self, data, *extra, name="intake.json", code=0, command="ingest"):
        rc, result = self.run_cli(command, "--repository", str(self.repo), "--source", str(self.source(data, name)), *extra)
        self.assertEqual(rc, code, result)
        return result

    def refused(self, data, name="intake.json", command="ingest"):
        code, err = stderr_json(command, "--repository", str(self.repo), "--source", str(self.source(data, name)))
        self.assertEqual(code, 2, err)
        return err["problems"]


DISCOVERY = {
    "source": "Product brief, Mary",
    "elements": [
        {"type": "Business Capability", "name": "Fraud Screening", "gap": "new", "description": "Score applications for fraud."},
        {"id": "Customer Onboarding", "type": "Business Capability", "name": "Customer Onboarding", "attributes": {"target_maturity": 4}},
        {"type": "Organization Unit", "name": "Fraud Office"},
    ],
    "relationships": [
        {"from": "Customer Onboarding", "type": "composition", "to": "cap-fraud-screening"},
        {"source": "ou-fraud-office", "type": "association", "target": "Fraud Screening", "label": "owns"},
    ],
    "open_questions": [{"about": "cap-fraud-screening", "question": "Is fraud screening bought or built?", "owner": "CIO"}],
}


class IngestTest(IntakeMixin, unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "architecture"
        self.repo.mkdir()
        self.write(base.valid_model())

    def test_dry_run_previews_and_writes_nothing(self):
        before = model_bytes(self.repo)
        result = self.ingest(DISCOVERY, "--dry-run")
        self.assertTrue(result["ok"] and result["dry_run"])
        self.assertEqual([e["id"] for e in result["added"]], ["cap-fraud-screening", "ou-fraud-office"])
        self.assertEqual(result["updated"][0]["id"], "cap-onboarding")
        self.assertEqual(result["updated"][0]["changes"], {"attributes.target_maturity": {"from": None, "to": 4}})
        self.assertEqual(result["duplicates"][0]["existing"], "cap-onboarding")
        self.assertEqual(result["normalized"], [{"from": "Customer Onboarding", "to": "customer-onboarding"}])
        self.assertEqual(result["summary"]["relationships_added"], 2)
        self.assertEqual(result["changed_files"], ["model/business.yaml", "model/strategy.yaml"])
        self.assertTrue(result["check"]["ok"])
        self.assertIn("+  - id: cap-fraud-screening", result["preview"]["model/strategy.yaml"])
        self.assertEqual(model_bytes(self.repo), before)
        self.assertFalse((self.repo / "history").exists())

    def test_apply_merges_snapshots_and_still_checks_clean(self):
        before = model_bytes(self.repo)
        result = self.ingest(DISCOVERY)
        self.assertFalse(result["dry_run"])
        snapshot = Path(result["snapshot"])
        self.assertEqual({p.name: p.read_bytes() for p in (snapshot / "model").glob("*.yaml")}, before)
        added = element_on_disk(self.repo, "cap-fraud-screening")
        self.assertEqual(added["source"], "Product brief, Mary")
        self.assertEqual(added["gap"], "new")
        self.assertEqual(element_on_disk(self.repo, "cap-onboarding")["attributes"], {"target_maturity": 4})
        rels = on_disk(self.repo)["business"]["relationships"]
        self.assertIn({"source": "ou-fraud-office", "type": "association", "target": "cap-fraud-screening", "label": "owns"}, rels)
        self.assertIn({"about": "cap-fraud-screening", "question": "Is fraud screening bought or built?", "owner": "CIO"}, on_disk(self.repo)["strategy"]["open_questions"])
        code, check = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, check)

    def test_second_run_is_idempotent(self):
        self.ingest(DISCOVERY)
        after = model_bytes(self.repo)
        result = self.ingest(DISCOVERY)
        self.assertEqual(result["summary"]["elements_added"], 0)
        self.assertEqual(result["summary"]["elements_updated"], 0)
        self.assertEqual(result["summary"]["relationships_skipped"], 2)
        self.assertEqual(result["summary"]["open_questions_skipped"], 1)
        self.assertEqual(result["changed_files"], [])
        self.assertIn("nothing to change", result["notice"])
        self.assertEqual(model_bytes(self.repo), after)

    def test_duplicates_within_the_source_keep_the_first(self):
        data = {"elements": [{"type": "Business Capability", "name": "Fraud Screening"}, {"type": "Business Capability", "name": "Fraud  Screening!"}]}
        result = self.ingest(data, "--dry-run")
        self.assertEqual(len(result["added"]), 1)
        self.assertEqual(result["duplicates"], [{"id": "cap-fraud-screening", "existing": "cap-fraud-screening", "reason": "listed more than once in the source; the first entry is kept"}])

    def test_derived_id_that_clashes_with_another_type_gets_a_suffix(self):
        model = base.valid_model()
        model["business"]["elements"].append({"id": "cap-fraud", "type": "Process", "name": "Fraud handling", "source": "x"})
        self.write(model)
        result = self.ingest({"elements": [{"type": "Business Capability", "name": "Fraud"}]}, "--dry-run")
        self.assertEqual(result["added"][0]["id"], "cap-fraud-2")

    def test_csv_inventory_with_attribute_columns(self):
        csv_text = ("record,type,name,gap,attr.owner_team,attr.users,from,relationship,to\n"
                    ",Physical Application Component,Fraud Scoring Engine,new,Risk IT,1200,,,\n"
                    ",,,,,,ou-ops,association,Fraud Scoring Engine\n")
        result = self.ingest(csv_text, name="inventory.csv")
        self.assertEqual(result["added"][0]["id"], "app-fraud-scoring-engine")
        app = element_on_disk(self.repo, "app-fraud-scoring-engine")
        self.assertEqual(app["attributes"], {"owner_team": "Risk IT", "users": 1200})
        self.assertEqual(result["relationships_added"][0]["relationship"], "ou-ops -[association]-> app-fraud-scoring-engine")

    def test_invalid_sources_list_every_problem_and_write_nothing(self):
        before = model_bytes(self.repo)
        problems = self.refused({"elements": [{"type": "Widget", "name": "x"}, {"type": "Business Capability"}, {"type": "Business Capability", "name": "y", "gap": "maybe", "colour": "red"}],
                                 "relationships": [{"source": "cap-onboarding", "type": "likes", "target": "nowhere"}], "extra": 1})
        text = "\n".join(problems)
        for expected in ("top-level key 'extra'", "'Widget' is not a TOGAF", "`name` is required", "`gap` is 'maybe'", "key 'colour'",
                         "relationship type 'likes'", "target 'nowhere'"):
            self.assertIn(expected, text)
        self.assertIn("column 'colour'", "\n".join(self.refused("type,colour\nProcess,red\n", name="bad.csv")))
        self.assertIn("model it as", "\n".join(self.refused({"elements": [{"type": next(iter(aea_model.load_pack(None).unmapped)), "name": "x"}]})))
        self.assertEqual(model_bytes(self.repo), before)

    def test_rule_pack_violation_after_merge_is_refused(self):
        before = model_bytes(self.repo)
        result = self.ingest({"relationships": [{"source": "drv-churn", "type": "composition", "target": "cap-kyc"}]}, code=1)
        self.assertFalse(result["ok"])
        self.assertIn("nothing was written", result["reason"])
        self.assertEqual({f["rule"] for f in result["findings"]}, {"not-in-rule-pack"})
        self.assertEqual(model_bytes(self.repo), before)

    def test_model_failing_check_first_is_refused(self):
        model = base.valid_model()
        model["strategy"]["relationships"].append({"source": "cap-kyc", "type": "serving", "target": "ghost"})
        self.write(model)
        self.assertIn("before ingest", self.ingest(DISCOVERY, code=1)["reason"])

    def test_wrong_source_format_is_a_usage_error(self):
        code, err = stderr_json("ingest", "--repository", str(self.repo), "--source", str(self.source("x", "notes.txt")))
        self.assertEqual(code, 2)
        self.assertIn("use a .json or .csv", err["error"])


# ---------------------------------------------------------------- ingest-decision


RECEIPT = {
    "from": "sa", "by": "Winston", "date": "2026-12-12", "work_package": "wp-kyc",
    "decisions": [
        {"title": "Event-driven KYC verdicts", "decision": "Publish verdicts on an event bus.", "rationale": "Decouples the portal.", "principles": ["pr-reuse"]},
        {"kind": "sbb", "title": "Identity provider selection", "product": "Keycloak 26", "applies_to": ["app-kyc"]},
    ],
    "waivers": [{"title": "Manual KYC fallback", "status": "approved", "expires": "2027-06-30", "principles": ["pr-cloud"], "rationale": "Vendor SLA not met yet."}],
    "work_packages": [{"id": "wp-kyc", "status": "in_progress"}],
    "questions_closed": [{"about": "cap-kyc", "question": "Is KYC owned centrally?", "answer": "Yes, by Group Operations."}],
}


class IngestDecisionTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(principled_model())

    def decide(self, data, *extra, code=0):
        return self.ingest(data, *extra, name="receipt.yaml", code=code, command="ingest-decision")

    def test_dry_run_previews_records_and_gate_readiness(self):
        before = model_bytes(self.repo)
        result = self.decide(RECEIPT, "--dry-run")
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["receipt"], {"from": "sa", "by": "Winston", "date": "2026-12-12"})
        self.assertEqual([(r["id"], r["ref"]) for r in result["records_added"]],
                         [("ADR1", "ADR1"), ("con-sbb-identity-provider-selection", "SBB1"), ("con-waiver-manual-kyc-fallback", "DS4")])  # DS1-DS3 are in the fixture
        self.assertEqual(result["records_added"][0]["form"], "adrs")  # v2.6.0: a first-class `adrs:` record
        self.assertEqual(result["work_packages"], [{"id": "wp-kyc", "from": None, "to": "in_progress"}])
        self.assertEqual(result["questions_closed"][0]["answer"], "Yes, by Group Operations.")
        self.assertTrue(result["check"]["ok"])
        self.assertEqual(result["gate_readiness"]["current_gate"], "gh")
        self.assertIn("model/motivation.yaml", result["preview"])
        self.assertEqual(model_bytes(self.repo), before)

    def test_apply_writes_governance_records_gate_check_reads(self):
        result = self.decide(RECEIPT)
        self.assertIn("snapshot", result)
        self.assertIsNone(element_on_disk(self.repo, "con-adr-event-driven-kyc-verdicts"))  # v2.6.0: no con-adr-* duplicate
        adr = on_disk(self.repo)["motivation"]["adrs"][0]
        self.assertEqual((adr["id"], adr["title"], adr["status"]), ("ADR1", "Event-driven KYC verdicts", "accepted"))
        self.assertEqual((adr["decision"], adr["context"], adr["date"]), ("Publish verdicts on an event bus.", "Decouples the portal.", "2026-12-12"))
        self.assertEqual((adr["governs"], adr["principles"]), (["wp-kyc"], ["pr-reuse"]))
        self.assertEqual(adr["history"], [{"to": "accepted", "date": "2026-12-12", "by": "Winston"}])
        waiver = element_on_disk(self.repo, "con-waiver-manual-kyc-fallback")
        self.assertEqual(waiver["source"], "Implementation Governance, Dispensations, DS4")
        self.assertEqual(waiver["attributes"]["expires"], "2027-06-30")
        self.assertEqual(element_on_disk(self.repo, "wp-kyc")["attributes"]["status"], "in_progress")
        rels = on_disk(self.repo)["motivation"]["relationships"]
        self.assertIn({"source": "con-waiver-manual-kyc-fallback", "type": "association", "target": "pr-cloud", "label": "waives"}, rels)
        self.assertFalse(any(r["source"] == "con-adr-event-driven-kyc-verdicts" for r in rels))
        self.assertNotIn("Is KYC owned centrally?", json.dumps(on_disk(self.repo)))
        code, gates = self.run_cli("gate-check", "--repository", str(self.repo), "--gate", "gh")
        item = next(i for g in gates["gates"] for i in g["items"] if i["check"] == "dispensations")
        self.assertIn("con-waiver-manual-kyc-fallback", item["elements"])
        handoff = self.handoff("--target", "sa", "--work-package", "wp-kyc", "--markdown-only")
        self.assertEqual(handoff["handoffs"]["wp-kyc"]["conformance"]["dispensations"], 3)

    def test_reapplying_is_unchanged_and_a_waiver_can_be_approved_later(self):
        requested = {"from": "po", "waivers": [{"title": "Manual KYC fallback", "status": "requested", "applies_to": ["wp-kyc"]}]}
        first = self.decide(requested)
        self.assertEqual(element_on_disk(self.repo, "con-waiver-manual-kyc-fallback")["attributes"]["requested_by"], "Sofia (Product Owner)")
        self.assertEqual(self.decide(requested)["unchanged"], [first["records_added"][0]["id"]])
        approved = {"from": "arb", "waivers": [{"title": "Manual KYC fallback", "status": "approved", "expires": "2027-03-31", "applies_to": ["wp-kyc"]}]}
        result = self.decide(approved)
        self.assertEqual(result["records_updated"][0]["changes"]["attributes.status"], {"from": "requested", "to": "approved"})
        attrs = element_on_disk(self.repo, "con-waiver-manual-kyc-fallback")["attributes"]
        self.assertEqual((attrs["status"], attrs["expires"], attrs["decided_by"]), ("approved", "2027-03-31", "Architecture Review Board"))

    def test_work_package_status_moves_forward_only(self):
        self.decide({"from": "po", "work_packages": [{"id": "wp-kyc", "status": "completed"}]})
        problems = self.refused({"from": "po", "work_packages": [{"id": "wp-kyc", "status": "in progress"}]}, name="receipt.yaml", command="ingest-decision")
        self.assertIn("cannot go back to in_progress", problems[0])
        self.assertEqual(self.decide({"from": "po", "work_packages": [{"id": "wp-kyc", "status": "completed"}]})["unchanged"], ["wp-kyc"])

    def test_strict_validation_lists_every_problem(self):
        before = model_bytes(self.repo)
        bad = {"from": "qa", "date": "13/12/2026", "extra": True,
               "decisions": [{"kind": "rfc", "title": "x"}, {"title": "y", "status": "maybe"}, {"kind": "sbb", "title": "z"}, {"title": "w", "principles": ["cap-kyc"]}],
               "waivers": [{"title": "a", "status": "approved", "applies_to": ["wp-kyc"]}, {"title": "b", "status": "requested"}, {"status": "approved", "expires": "2027-01-01"}],
               "work_packages": [{"id": "app-kyc", "status": "completed"}, {"id": "wp-kyc", "status": "done"}],
               "questions_closed": [{"about": "cap-kyc", "question": "Who pays?"}]}
        text = "\n".join(self.refused(bad, name="receipt.yaml", command="ingest-decision"))
        for expected in ("`from` is 'qa'", "`date` is '13/12/2026'", "top-level key 'extra'", "`kind` is 'rfc'", "`status` is 'maybe'", "needs `product`",
                         "'cap-kyc', a Business Capability, not a Principle", "approved waiver needs `expires`", "a waiver needs `principles`",
                         "waivers[2]: `title` is required", "'app-kyc' is not a Work Package", "`status` is 'done'", "no open question about 'cap-kyc' reads 'Who pays?'",
                         "open about it: Is KYC owned centrally?"):
            self.assertIn(expected, text)
        self.assertEqual(model_bytes(self.repo), before)

    def test_empty_receipt_is_refused(self):
        self.assertIn("holds no decisions", self.refused({"from": "arb"}, name="receipt.yaml", command="ingest-decision")[0])

    def test_json_receipt_and_csv_refused(self):
        result = self.ingest({"from": "arb", "work_packages": [{"id": "wp-platform", "status": "planned"}]}, name="receipt.json", command="ingest-decision")
        self.assertEqual(result["work_packages"][0]["to"], "planned")
        code, err = stderr_json("ingest-decision", "--repository", str(self.repo), "--source", str(self.source("a,b\n", "receipt.csv")))
        self.assertEqual(code, 2)
        self.assertIn("use a .json or .yaml or .yml file", err["error"])


# ---------------------------------------------------------------- init --with-routing-rule


class RoutingRuleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workspace = Path(self.tmp.name)
        self.repo = self.workspace / "architecture"

    def init(self, *extra):
        code, result = base.AeaModelTest.run_cli(self, "init", "--repository", str(self.repo), *extra)
        self.assertEqual(code, 0, result)
        return result

    def test_without_the_flag_no_workspace_file_is_touched(self):
        result = self.init()
        self.assertNotIn("routing_rule", result)
        self.assertFalse((self.workspace / "CLAUDE.md").exists() or (self.workspace / "AGENTS.md").exists())

    def test_appends_to_an_existing_file_without_changing_it(self):
        original = "# Project\n\nKeep tests green.\n"
        (self.workspace / "CLAUDE.md").write_text(original, encoding="utf-8")
        result = self.init("--with-routing-rule")
        self.assertEqual(result["routing_rule"]["appended"], [str(self.workspace / "CLAUDE.md")])
        self.assertEqual(result["routing_rule"]["created"], [])
        text = (self.workspace / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(original))
        self.assertIn(aea_model.ROUTING_START, text)
        self.assertIn("`aea-agent-chief-architect`", text)
        self.assertIn("`architecture/manifest.yaml` exists", text)
        self.assertIn("--target ba", text)
        self.assertFalse((self.workspace / "AGENTS.md").exists())

    def test_second_run_keeps_the_block_once(self):
        self.init("--with-routing-rule", "both")
        again = self.init("--with-routing-rule", "both")
        self.assertEqual(len(again["routing_rule"]["kept"]), 2)
        for name in ("CLAUDE.md", "AGENTS.md"):
            self.assertEqual((self.workspace / name).read_text(encoding="utf-8").count(aea_model.ROUTING_START), 1)

    def test_neither_file_creates_both(self):
        result = self.init("--with-routing-rule")
        self.assertEqual(sorted(Path(p).name for p in result["routing_rule"]["created"]), ["AGENTS.md", "CLAUDE.md"])

    def test_choice_and_workspace(self):
        other = self.workspace / "elsewhere"
        result = self.init("--with-routing-rule", "agents", "--workspace", str(other))
        self.assertEqual(result["routing_rule"]["created"], [str(other / "AGENTS.md")])
        self.assertFalse((other / "CLAUDE.md").exists())



class DocsTest(unittest.TestCase):
    def test_release_docs_describe_v150(self):
        root = Path(__file__).resolve().parents[3]
        readme = (root / "README.md").read_text(encoding="utf-8") + (root / "docs" / "cli-reference.md").read_text(encoding="utf-8")
        changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        skill = (root / "skills" / "aea" / "aea-agent-chief-architect" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("## 1.5.0 - 2026-12-13", changelog)
        for text, where in ((readme, "README"), (changelog, "CHANGELOG"), (skill, "Chief Architect skill"), (aea_model.__doc__, "aea_model docstring")):
            for phrase in ("--target sa", "ingest-decision", "--with-routing-rule", "ea-guardrails.md"):
                self.assertIn(phrase, text, (where, phrase))

if __name__ == "__main__":
    unittest.main()

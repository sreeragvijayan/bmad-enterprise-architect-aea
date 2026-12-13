# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.2 Milestone 2: target-to-baseline promotion (`promote`, with --dry-run, --initiative, --plateau and
--snapshot-dir) and the baseline-against-target operating model (views/operating-model.md and the Executive Pack
section), whole-repository and initiative-scoped.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import json
import sys
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import element  # noqa: E402
from test_aea_initiatives import REGISTRY, InitiativeTestCase, mid_plateau, rel, tagged  # noqa: E402
from test_aea_publish import docx_text, needs_docx  # noqa: E402

aea_model = base.aea_model


def model_files(repo: Path) -> dict:
    return {p.name: p.read_bytes() for p in sorted((repo / "model").glob("*.yaml"))}


def loaded(repo: Path) -> dict:
    """Element id -> element dict, as written to disk."""
    return {el["id"]: el for p in (repo / "model").glob("*.yaml") for el in (yaml.safe_load(p.read_text(encoding="utf-8")).get("elements") or [])}


def relationships(repo: Path) -> list[dict]:
    return [r for p in (repo / "model").glob("*.yaml") for r in (yaml.safe_load(p.read_text(encoding="utf-8")).get("relationships") or [])]


def promotable(model: dict | None = None) -> dict:
    """The tagged Phase E/F model with a tagged relationship, maturity on the enhanced capability and an open
    question about the process being eliminated."""
    model = model or tagged()
    rel(model, "app-kyc", "realization", "cap-kyc")["initiative"] = "kyc-uplift"
    rel(model, "tsvc-hosting", "serving", "app-kyc")["initiative"] = "cloud-move"
    element(model, "cap-kyc")["attributes"] = {"baseline_maturity": 2, "target_maturity": 4}
    model["business"].setdefault("open_questions", []).append({"about": "proc-check-id", "question": "Who keeps the manual fallback?", "owner": "COO"})
    return model


class PromoteTestCase(InitiativeTestCase):
    def promote(self, *extra, code=0):
        rc, result = self.run_cli("promote", "--repository", str(self.repo), *extra)
        self.assertEqual(rc, code, result)
        return result

    def history(self) -> list[Path]:
        folder = self.repo / "history"
        return sorted(folder.iterdir()) if folder.is_dir() else []


class PromoteDryRunTest(PromoteTestCase):
    def test_dry_run_reports_the_plan_and_writes_nothing(self):
        self.write(promotable())
        before = model_files(self.repo)
        manifest = (self.repo / "manifest.yaml").read_bytes()
        result = self.promote("--dry-run")
        self.assertTrue(result["ok"])
        self.assertTrue(result["dry_run"])
        self.assertEqual(sorted(e["id"] for e in result["baseline"]), ["app-kyc", "cap-kyc", "tsvc-hosting"])
        self.assertEqual([e["id"] for e in result["retired"]], ["proc-check-id"])
        self.assertEqual(result["check"]["error"], 0)
        self.assertNotIn("snapshot", result)
        self.assertEqual(model_files(self.repo), before)
        self.assertEqual((self.repo / "manifest.yaml").read_bytes(), manifest)
        self.assertEqual(self.history(), [])

    def test_dry_run_report_writes_markdown_only(self):
        self.write(promotable())
        report = self.repo / "out" / "promotion.md"
        result = self.promote("--dry-run", "--initiative", "kyc-uplift", "--report", str(report))
        text = report.read_text(encoding="utf-8")
        self.assertEqual(result["report"], str(report))
        self.assertIn("# Target-to-baseline promotion", text)
        self.assertIn("dry run (nothing written)", text)
        self.assertIn("initiative `kyc-uplift`", text)
        self.assertIn("`app-kyc`", text)
        self.assertIn("maturity 2 → 4", text)
        self.assertEqual(self.history(), [])

    def test_nothing_to_promote_writes_nothing(self):
        model = tagged()
        for layer in model.values():
            for el in layer.get("elements", []):
                el.pop("gap", None)
        self.write(model)
        result = self.promote()
        self.assertIn("nothing to promote", result["notice"])
        self.assertEqual(result["changed_files"], [])
        self.assertEqual(self.history(), [])


class PromoteApplyTest(PromoteTestCase):
    def test_whole_repository_promotion_clears_gaps_and_retires_cleanly(self):
        self.write(promotable())
        result = self.promote()
        els = loaded(self.repo)
        for eid in ("app-kyc", "cap-kyc", "tsvc-hosting"):
            self.assertNotIn("gap", els[eid], eid)
            self.assertNotIn("initiative", els[eid], eid)
        self.assertEqual(els["app-portal"]["gap"], "unchanged")  # an unchanged element is already baseline
        self.assertNotIn("proc-check-id", els)
        rels = relationships(self.repo)
        self.assertFalse([r for r in rels if "proc-check-id" in (r["source"], r["target"])])
        self.assertEqual(result["summary"]["relationships_removed"], len(result["relationships_removed"]))
        self.assertGreaterEqual(result["summary"]["relationships_removed"], 2)
        questions = [q for p in (self.repo / "model").glob("*.yaml") for q in (yaml.safe_load(p.read_text(encoding="utf-8")).get("open_questions") or [])]
        self.assertFalse([q for q in questions if q.get("about") == "proc-check-id"])
        self.assertEqual(len(result["open_questions_removed"]), 1)
        # Both tagged relationships between now-shared elements are made shared too.
        self.assertNotIn("initiative", rel({"m": {"relationships": rels}}, "app-kyc", "realization", "cap-kyc"))
        self.assertNotIn("initiative", rel({"m": {"relationships": rels}}, "tsvc-hosting", "serving", "app-kyc"))
        # Implementation elements keep their initiative: they record who delivered the change.
        self.assertEqual(els["wp-kyc"]["initiative"], "kyc-uplift")
        # The manifest is untouched without --initiative.
        self.assertEqual(yaml.safe_load((self.repo / "manifest.yaml").read_text(encoding="utf-8")), REGISTRY)

    def test_promoted_model_passes_check(self):
        self.write(promotable())
        self.promote()
        code, result = self.run_cli("check", "--repository", str(self.repo), "--phase", "ef")
        self.assertEqual(code, 0, [f for f in result["findings"] if f["severity"] == "error"])
        self.assertEqual(result["counts"]["error"], 0)

    def test_target_maturity_becomes_baseline_maturity(self):
        self.write(promotable())
        result = self.promote()
        self.assertEqual(loaded(self.repo)["cap-kyc"]["attributes"], {"baseline_maturity": 4})
        self.assertEqual(next(e for e in result["baseline"] if e["id"] == "cap-kyc")["maturity"], {"from": 2, "to": 4})

    def test_snapshot_archives_model_manifest_state_and_summary(self):
        self.write(promotable())
        before = model_files(self.repo)
        manifest = (self.repo / "manifest.yaml").read_bytes()
        result = self.promote()
        [folder] = self.history()
        self.assertEqual(Path(result["snapshot"]), folder)
        self.assertTrue(folder.name.startswith("pre-promote-"))
        self.assertEqual(model_files(folder), before)
        self.assertEqual((folder / "manifest.yaml").read_bytes(), manifest)
        summary = json.loads((folder / "promotion-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["summary"], result["summary"])
        self.assertIn("## Retired and removed", (folder / "promotion-summary.md").read_text(encoding="utf-8"))
        # model-state.json is a snapshot `diff --since` reads: the retirement shows as a removal.
        code, diff = self.run_cli("diff", "--repository", str(self.repo), "--since", str(folder / "model-state.json"))
        self.assertEqual(code, 0)
        self.assertEqual([e["id"] for e in diff["removed"]], ["proc-check-id"])
        self.assertIn({"id": "app-kyc", "from": "new", "to": None}, diff["gap_changes"])

    def test_snapshot_dir_option_and_second_run_does_not_overwrite(self):
        self.write(promotable())
        target = self.repo.parent / "archive" / "before"
        result = self.promote("--snapshot-dir", str(target))
        self.assertEqual(Path(result["snapshot"]), target)
        self.assertTrue((target / "model" / "business.yaml").is_file())
        self.write(promotable())  # a second promotion into the same folder keeps the first
        second = self.promote("--snapshot-dir", str(target))
        self.assertNotEqual(Path(second["snapshot"]), target)
        self.assertTrue(Path(second["snapshot"]).name.startswith("before-"))


class PromoteInitiativeTest(PromoteTestCase):
    def test_initiative_promotes_only_its_changes_and_completes_it(self):
        self.write(promotable())
        result = self.promote("--initiative", "kyc-uplift")
        els = loaded(self.repo)
        self.assertEqual(sorted(e["id"] for e in result["baseline"]), ["app-kyc", "cap-kyc"])
        self.assertNotIn("proc-check-id", els)  # shared, but kyc-uplift's Gap retires it
        self.assertEqual(els["tsvc-hosting"]["gap"], "new")  # cloud-move's change stays a change
        self.assertEqual(els["tsvc-hosting"]["initiative"], "cloud-move")
        self.assertNotIn("initiative", els["app-kyc"])  # shared enterprise baseline from now on
        rels = {"m": {"relationships": relationships(self.repo)}}
        self.assertNotIn("initiative", rel(rels, "app-kyc", "realization", "cap-kyc"))
        self.assertEqual(rel(rels, "tsvc-hosting", "serving", "app-kyc")["initiative"], "cloud-move")
        statuses = {i["id"]: i["status"] for i in yaml.safe_load((self.repo / "manifest.yaml").read_text(encoding="utf-8"))["initiatives"]}
        self.assertEqual(statuses, {"kyc-uplift": "completed", "cloud-move": "active", "legacy-exit": "completed"})
        self.assertEqual(result["initiative"], {"id": "kyc-uplift", "status_before": "active", "status_after": "completed"})
        self.assertIn("manifest.yaml", result["changed_files"])

    def test_promoted_initiative_elements_enter_every_other_scope(self):
        self.write(promotable())
        self.promote("--initiative", "kyc-uplift")
        code, result = self.run_cli("check", "--repository", str(self.repo), "--initiative", "cloud-move")
        self.assertEqual(code, 0, result["findings"])
        scoped = aea_model.scope_to_initiative(aea_model.load(str(self.repo), None)[1], "cloud-move")
        self.assertIn("app-kyc", scoped.elements)
        self.assertNotIn("wp-kyc", scoped.elements)

    def test_unknown_initiative_is_refused(self):
        self.write(promotable())
        code, error = self.errors_of("promote", "--repository", str(self.repo), "--initiative", "no-such-thing")
        self.assertEqual(code, 2)
        self.assertIn("not in the `initiatives` registry", error["error"])
        self.assertEqual(self.history(), [])

    def test_initiative_without_registry_promotes_but_reports_no_status(self):
        self.write(promotable(), manifest=None)
        result = self.promote("--initiative", "kyc-uplift")
        self.assertIn("no status to update", result["initiative"]["notice"])
        self.assertNotIn("manifest.yaml", result["changed_files"])
        self.assertFalse((self.repo / "manifest.yaml").exists())

    def test_proposed_initiative_is_held_back_from_a_whole_promotion(self):
        registry = {"initiatives": [dict(i, status="proposed") if i["id"] == "cloud-move" else i for i in REGISTRY["initiatives"]]}
        self.write(promotable(), manifest=registry)
        result = self.promote()
        self.assertEqual(loaded(self.repo)["tsvc-hosting"]["gap"], "new")
        self.assertEqual([h["id"] for h in result["held_back"]], ["tsvc-hosting"])
        self.assertIn("proposed", result["held_back"][0]["reason"])


class PromotePlateauTest(PromoteTestCase):
    def test_plateau_promotes_only_changes_landing_on_or_before_it(self):
        self.write(mid_plateau(promotable()))
        result = self.promote("--plateau", "pl-mid")
        els = loaded(self.repo)
        self.assertEqual([e["id"] for e in result["baseline"]], ["app-kyc"])
        self.assertEqual([e["id"] for e in result["retired"]], ["proc-check-id"])  # gone by the Plateau after the baseline
        self.assertEqual(els["cap-kyc"]["gap"], "enhanced")
        self.assertEqual(els["tsvc-hosting"]["gap"], "new")
        self.assertEqual(sorted(h["id"] for h in result["held_back"]), ["cap-kyc", "tsvc-hosting"])
        self.assertTrue(all("pl-target" in h["reason"] for h in result["held_back"]))
        code, check = self.run_cli("check", "--repository", str(self.repo), "--phase", "ef")
        self.assertEqual(code, 0, [f for f in check["findings"] if f["severity"] == "error"])

    def test_last_plateau_promotes_everything(self):
        self.write(mid_plateau(promotable()))
        result = self.promote("--plateau", "pl-target", "--dry-run")
        self.assertEqual(result["held_back"], [])
        self.assertEqual(result["summary"]["baseline"], 3)

    def test_initiative_and_plateau_partial_keeps_initiative_active(self):
        self.write(mid_plateau(promotable()))
        result = self.promote("--initiative", "kyc-uplift", "--plateau", "pl-mid")
        self.assertEqual([h["id"] for h in result["held_back"]], ["cap-kyc"])
        self.assertEqual(result["initiative"]["status_after"], "active")
        self.assertIn("land after Plateau `pl-mid`", result["initiative"]["notice"])
        statuses = {i["id"]: i["status"] for i in yaml.safe_load((self.repo / "manifest.yaml").read_text(encoding="utf-8"))["initiatives"]}
        self.assertEqual(statuses["kyc-uplift"], "active")

    def test_unknown_plateau_is_refused(self):
        self.write(promotable())
        code, error = self.errors_of("promote", "--repository", str(self.repo), "--plateau", "wp-kyc")
        self.assertEqual(code, 2)
        self.assertIn("is not a Plateau", error["error"])


class PromoteValidationTest(PromoteTestCase):
    def test_model_failing_check_is_refused_before_anything(self):
        model = promotable()
        model["application"]["relationships"].append({"source": "app-kyc", "type": "serving", "target": "no-such-element"})
        self.write(model)
        before = model_files(self.repo)
        result = self.promote(code=1)
        self.assertIn("before promotion", result["reason"])
        self.assertEqual(model_files(self.repo), before)
        self.assertEqual(self.history(), [])

    def test_promotion_that_would_fail_check_writes_nothing(self):
        self.write(promotable())
        before = model_files(self.repo)
        real = aea_model.plan_promotion

        def broken(*args, **kwargs):
            plan = real(*args, **kwargs)
            plan["files"]["application"]["relationships"].append({"source": "app-kyc", "type": "serving", "target": "gone"})
            return plan

        with mock.patch.object(aea_model, "plan_promotion", broken):
            result = self.promote(code=1)
        self.assertFalse(result["ok"])
        self.assertIn("nothing was written", result["reason"])
        self.assertTrue(any(f["rule"] == "dangling" for f in result["findings"]))
        self.assertEqual(model_files(self.repo), before)
        self.assertEqual(self.history(), [])


# ---------------------------------------------------------------- operating model


def operating_model_fixture() -> dict:
    model = promotable()
    element(model, "node-platform")["attributes"] = {"trust_zone": "internal"}
    element(model, "node-platform")["gap"] = "enhanced"
    return model


class OperatingModelViewTest(PromoteTestCase):
    def render(self, *extra):
        code, result = self.run_cli("render", "--repository", str(self.repo), "--no-diagrams", *extra)
        self.assertEqual(code, 0, result)
        return result

    def test_render_writes_operating_model_with_nine_dimensions(self):
        self.write(operating_model_fixture())
        result = self.render()
        path = self.repo / "views" / "operating-model.md"
        self.assertIn(str(path), result["written"])
        text = path.read_text(encoding="utf-8")
        for i, title in enumerate(("Capabilities and maturity uplift", "Value streams and business services", "Processes and functions", "Channels",
                                   "Locations and trust zones", "Enabler: organization and people", "Enabler: technology, applications and platforms",
                                   "Enabler: data", "Enabler: governance"), 1):
            self.assertIn(f"## {i}. {title}", text)
        self.assertIn("| Identity Verification `cap-kyc` | Business Capability | maturity 2 | maturity 4 | enhanced | uplift +2; owner: Group Operations |", text)
        self.assertIn("| KYC Engine `app-kyc` | Logical Application Component | — | present | new |", text)
        self.assertIn("| Check Identity `proc-check-id` | Process | present | retired | eliminated |", text)
        self.assertIn("trust zone: internal", text)
        self.assertIn("Trust zones: baseline internal; target internal.", text)
        self.assertIn("owns: Identity Verification", text)
        self.assertNotIn("wp-kyc", text)  # implementation and migration elements plan change; they are not the operating model

    def test_retired_element_reads_retired_in_target(self):
        model = operating_model_fixture()
        element(model, "app-portal")["gap"] = "eliminated"
        self.write(model)
        self.render()
        text = (self.repo / "views" / "operating-model.md").read_text(encoding="utf-8")
        self.assertIn("| Onboarding Portal `app-portal` | Logical Application Component | present | retired | eliminated |", text)

    def test_summary_counts_come_from_gaps(self):
        self.write(operating_model_fixture())
        pack, model, _ = aea_model.load(str(self.repo), None)
        dims = aea_model.operating_model(model, pack)
        backbone = next(d for d in dims if d["key"] == "enabler-technology")
        self.assertEqual(backbone["counts"]["new"], 2)  # app-kyc and tsvc-hosting
        self.assertEqual(backbone["counts"]["unchanged"], 1)
        self.assertEqual(backbone["counts"]["baseline"] + backbone["counts"]["new"], backbone["counts"]["target"] + backbone["counts"]["eliminated"])

    def test_not_written_when_nothing_is_assessed(self):
        self.write(base.valid_model(), manifest=None)
        result = self.render()
        self.assertFalse((self.repo / "views" / "operating-model.md").exists())
        self.assertFalse(any(p.endswith("operating-model.md") for p in result["written"]))

    def test_initiative_scoped_operating_model(self):
        self.write(operating_model_fixture())
        self.render("--initiative", "cloud-move")
        text = (self.repo / "views" / "initiatives" / "cloud-move" / "operating-model.md").read_text(encoding="utf-8")
        self.assertIn("_Initiative scope: Cloud move (`cloud-move`)", text)
        self.assertNotIn("app-kyc", text)  # kyc-uplift's application is out of cloud-move's scope
        self.assertIn("cap-kyc", text)  # shared
        self.render("--initiative", "kyc-uplift")
        text = (self.repo / "views" / "initiatives" / "kyc-uplift" / "operating-model.md").read_text(encoding="utf-8")
        self.assertIn("| KYC Engine `app-kyc` |", text)
        self.assertFalse((self.repo / "views" / "operating-model.md").exists())

    def test_operating_model_after_promotion_shows_no_new_or_retired(self):
        self.write(operating_model_fixture())
        self.promote()
        self.render()
        text = (self.repo / "views" / "operating-model.md").read_text(encoding="utf-8")
        self.assertNotIn("| new |", text)
        self.assertNotIn("| eliminated |", text)
        self.assertIn("| Identity Verification `cap-kyc` | Business Capability | maturity 4 | maturity 4 | not assessed |", text)


@needs_docx
class OperatingModelPackTest(PromoteTestCase):
    def test_executive_pack_has_operating_model_section(self):
        self.write(operating_model_fixture())
        self.publish("--pack", "executive")
        text = docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx")
        self.assertIn("Baseline and target operating model", text)
        self.assertIn("Capabilities and maturity uplift", text)
        self.assertIn("Enabler: technology, applications and platforms", text)
        self.assertIn("Not modelled yet: Channels, Locations and trust zones.", text)
        self.assertIn("maturity 4", text)

    def test_executive_pack_scoped_to_initiative(self):
        self.write(operating_model_fixture())
        self.publish("--pack", "executive", "--initiative", "cloud-move")
        text = docx_text(self.repo / "publish" / "initiatives" / "cloud-move" / "Architecture-Definition-and-Roadmap.docx")
        self.assertIn("Baseline and target operating model", text)
        self.assertNotIn("KYC Engine (app-kyc)", text.split("Baseline and target operating model", 1)[1].split("Motivation and principles", 1)[0])

    def test_no_section_without_assessed_gaps(self):
        self.write(base.valid_model(), manifest=None)
        self.publish("--pack", "executive")
        self.assertNotIn("Baseline and target operating model", docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx"))

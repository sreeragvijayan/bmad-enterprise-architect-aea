# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.2 Milestone 3: ARB gate readiness checklists (`aea_model.py gate-check` and the pack sections), the
optional business case metadata with business-case.md, the requirements and motivation traceability matrix
(traceability.md), trust zone label wrapping in the deployment diagram, and repository-relative cover paths.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import copy
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import TRADEMARK_MISUSE, element  # noqa: E402
from test_aea_initiatives import REGISTRY, InitiativeTestCase, competing, mid_plateau, tagged  # noqa: E402
from test_aea_model_phase_d import phase_d_model  # noqa: E402
from test_aea_model_phase_ef import MP, phase_ef_model  # noqa: E402
from test_aea_publish import docx, docx_text, governed_model, needs_docx  # noqa: E402

aea_model = base.aea_model
diagrams = aea_model.load_diagrams_module()
publisher = aea_model.load_publish_module()

CASE = {
    "strategic_intent": "Make onboarding digital and verify every customer once.",
    "sponsor": "Chief Operating Officer",
    "currency": "GBP",
    "outcomes": ["Onboarding in one day", "One KYC record per customer"],
    "risks": ["Core banking vendor capacity"],
}


def gate(result: dict, gate_id: str) -> dict:
    return next(g for g in result["gates"] if g["gate"] == gate_id)


def item(result: dict, gate_id: str, check: str) -> dict:
    return next(i for i in gate(result, gate_id)["items"] if i["check"] == check)


def priced(model: dict) -> dict:
    """The Phase E/F model with costs, benefits and readiness on its Work Packages and Goal."""
    element(model, "wp-platform").update({"cost_estimate": 250000, "readiness": "ready"})
    element(model, "wp-kyc").update({"cost_estimate": "GBP 1.2m", "benefit_summary": "Cuts manual checks by 80%", "readiness": "conditional"})
    element(model, "goal-growth")["benefit_summary"] = "10% more retail customers by FY27"
    return model


class GateTestCase(InitiativeTestCase):
    def gate_check(self, *extra, model=None, manifest=None, code=None):
        if model is not None:
            self.write(model, manifest)
        rc, result = self.run_cli("gate-check", "--repository", str(self.repo), *extra)
        if code is not None:
            self.assertEqual(rc, code, result)
        return rc, result


# ---------------------------------------------------------------- gate-check


class GateCheckTest(GateTestCase):
    def test_governed_model_reaches_every_gate_with_the_rule_check_at_the_current_one(self):
        code, result = self.gate_check(model=governed_model(), code=0)
        self.assertTrue(result["ok"])
        self.assertEqual([g["gate"] for g in result["gates"]], ["a", "bcd", "ef", "gh"])
        self.assertEqual(result["current_gate"], "gh")
        self.assertTrue(all(g["reached"] for g in result["gates"]))
        for g in result["gates"]:
            self.assertIn(g["status"], ("pass", "warn", "fail"))
            self.assertEqual(g["status"], "fail" if g["counts"]["fail"] else "warn" if g["counts"]["warn"] else "pass")
            self.assertEqual(any(i["check"] == "rule-check" for i in g["items"]), g["gate"] == "gh", g["gate"])
        # v1.9.0: con-ig-ds2 has expired and con-ig-ds1 names no approver, so `check` warns (no error)
        self.assertEqual(item(result, "gh", "rule-check")["status"], "warn")
        self.assertIn("check --phase h", item(result, "gh", "rule-check")["detail"])
        self.assertIn("dispensation-expired", item(result, "gh", "rule-check")["detail"])
        self.assertIn("dispensation-unratified", item(result, "gh", "rule-check")["detail"])
        self.assertEqual(result["summary"]["fail"], 0)

    def test_gh_gate_reads_dispensations_compliance_and_change_requests(self):
        _, result = self.gate_check(model=governed_model())
        disp = item(result, "gh", "dispensations")
        self.assertEqual((disp["status"], disp["elements"]), ("warn", ["con-ig-ds1"]))  # ds2 expired, ds3 revoked
        self.assertIn("expires 2999-09-30", disp["detail"])
        self.assertEqual(item(result, "gh", "compliance")["status"], "warn")  # compliant with conditions
        changes = item(result, "gh", "change-requests")
        self.assertEqual((changes["status"], changes["elements"]), ("warn", ["req-cm-hr1"]))  # req-ig-cr1 is approved

    def test_non_compliant_assessment_fails_the_gh_gate(self):
        model = governed_model()
        element(model, "req-ig-ca1")["attributes"] = {"compliance": "non-compliant"}
        code, result = self.gate_check(model=model, code=1)
        self.assertFalse(result["ok"])
        self.assertEqual(item(result, "gh", "compliance")["status"], "fail")
        self.assertEqual(gate(result, "gh")["status"], "fail")

    def test_gates_not_reached_are_not_started_unless_asked_for(self):
        code, result = self.gate_check(model=phase_d_model(), code=0)
        self.assertEqual(result["current_gate"], "bcd")
        self.assertEqual([gate(result, g)["status"] for g in ("ef", "gh")], ["not-started", "not-started"])
        self.assertEqual(gate(result, "ef")["items"], [])
        self.assertEqual(result["summary"]["not-started"], 2)
        code, result = self.gate_check("--gate", "ef", code=1)
        self.assertEqual([g["gate"] for g in result["gates"]], ["ef"])
        self.assertFalse(gate(result, "ef")["reached"])
        self.assertEqual(item(result, "ef", "work-packages")["status"], "fail")

    def test_unowned_open_decision_fails_its_gate(self):
        model = phase_ef_model()
        model["implementation"]["open_questions"] = [{"about": "wp-kyc", "question": "Who funds the KYC automation?"}]
        code, result = self.gate_check("--gate", "ef", model=model, code=1)
        decisions = item(result, "ef", "open-decisions")
        self.assertEqual((decisions["status"], decisions["elements"]), ("fail", ["wp-kyc"]))
        self.assertIn("name no owner", decisions["detail"])
        model["implementation"]["open_questions"][0]["owner"] = "Chief Financial Officer"
        code, result = self.gate_check("--gate", "ef", model=model)
        self.assertEqual(item(result, "ef", "open-decisions")["status"], "warn")
        self.assertIn("Chief Financial Officer", item(result, "ef", "open-decisions")["detail"])

    def test_unscheduled_change_and_unaddressed_requirement_at_the_ef_gate(self):
        model = phase_ef_model()
        element(model, "app-portal")["gap"] = "enhanced"  # nothing delivers it
        model["motivation"]["elements"].append({"id": "req-mr-audit", "type": "Requirement", "name": "Audit every cutover step", "source": f"{MP}, Requirements and constraints, MR2"})
        code, result = self.gate_check("--gate", "ef", model=model, code=1)
        self.assertEqual((item(result, "ef", "changes-scheduled")["status"], item(result, "ef", "changes-scheduled")["elements"]), ("fail", ["app-portal"]))
        addressed = item(result, "ef", "requirements-addressed")
        self.assertEqual(addressed["status"], "warn")
        self.assertIn("req-mr-audit", addressed["elements"])
        self.assertNotIn("req-mr-cutover", addressed["elements"])  # wp-kyc realizes it

    def test_plateau_sequence_and_collisions_fail_the_ef_gate(self):
        _, result = self.gate_check("--gate", "ef", model=mid_plateau(tagged()), manifest=REGISTRY)
        self.assertEqual(item(result, "ef", "plateau-sequence")["status"], "fail")
        self.assertEqual(item(result, "ef", "plateau-sequence")["elements"], ["wp-platform"])
        _, result = self.gate_check("--gate", "ef", model=competing(tagged()), manifest=REGISTRY)
        collision = item(result, "ef", "initiative-collision")
        self.assertEqual((collision["status"], collision["elements"]), ("fail", ["cap-kyc"]))
        registry = copy.deepcopy(REGISTRY)
        registry["initiatives"][1]["status"] = "proposed"
        _, result = self.gate_check("--gate", "ef", model=competing(tagged()), manifest=registry)
        self.assertEqual(item(result, "ef", "initiative-collision")["status"], "warn")

    def test_initiative_scope_and_markdown_report(self):
        report = Path(self.tmp.name) / "gates.md"
        code, result = self.gate_check("--initiative", "kyc-uplift", "--report", str(report), model=tagged(), manifest=REGISTRY)
        self.assertEqual(result["initiative"]["id"], "kyc-uplift")
        self.assertEqual(result["report"], str(report))
        text = report.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# ARB gate readiness"))
        self.assertIn("Initiative scope: KYC uplift (`kyc-uplift`)", text)
        self.assertIn("## Implementation and Migration Plan approval (`ef`)", text)
        self.assertEqual(TRADEMARK_MISUSE.findall(text), [])
        self.assertIn("initiative `kyc-uplift`, owner Head of Onboarding", item(result, "a", "scope-charter")["detail"])

    def test_business_case_item_at_the_vision_gate(self):
        _, result = self.gate_check("--gate", "a", model=phase_ef_model())
        self.assertEqual(item(result, "a", "business-case")["status"], "warn")
        _, result = self.gate_check("--gate", "a", model=phase_ef_model(), manifest={"business_case": CASE})
        self.assertEqual(item(result, "a", "business-case")["status"], "pass")
        self.assertIn("sponsor Chief Operating Officer", item(result, "a", "business-case")["detail"])

    def test_missing_goal_fails_scope_and_charter(self):
        model = phase_d_model()
        model["motivation"]["elements"] = [e for e in model["motivation"]["elements"] if e["type"] != "Goal"]
        model["motivation"]["relationships"] = [r for r in model["motivation"].get("relationships", []) if "goal-growth" not in (r["source"], r["target"])]
        model["strategy"]["relationships"] = [r for r in model["strategy"]["relationships"] if r["target"] != "obj-faster"]
        self.write(model, None)
        pack, loaded, _ = aea_model.load(str(self.repo), None)
        result = aea_model.gate_readiness(loaded, pack, ["a"])
        self.assertEqual(item(result, "a", "scope-charter")["status"], "fail")

    def test_readiness_items_at_the_ef_gate_with_a_business_case(self):
        _, result = self.gate_check("--gate", "ef", model=priced(phase_ef_model()))
        readiness = item(result, "ef", "business-case-readiness")
        self.assertEqual((readiness["status"], readiness["elements"]), ("warn", ["wp-kyc"]))  # conditional
        model = priced(phase_ef_model())
        element(model, "wp-kyc")["readiness"] = "blocked"
        _, result = self.gate_check("--gate", "ef", model=model)
        self.assertEqual(item(result, "ef", "business-case-readiness")["status"], "fail")
        _, result = self.gate_check("--gate", "ef", model=phase_ef_model())
        self.assertNotIn("business-case-readiness", [i["check"] for i in gate(result, "ef")["items"]])  # zero bloat

    def test_schema_errors_refuse_the_gate_check(self):
        model = phase_ef_model()
        element(model, "wp-kyc")["cost_estimate"] = [1, 2]
        code, result = self.gate_check(model=model, code=1)
        self.assertFalse(result["ok"])
        self.assertIn("cost_estimate", result["findings"][0]["message"])


# ---------------------------------------------------------------- publish: gate readiness and business case sections


@needs_docx
class PackSectionTest(GateTestCase):
    def test_publish_carries_the_gate_readiness_summary(self):
        self.write(governed_model(), None)
        rc, result = self.run_cli("publish", "--repository", str(self.repo))
        self.assertEqual(rc, 0, result)
        self.assertEqual(result["gate_readiness"], {"ok": True, "current_gate": "gh", "a": "warn", "bcd": "warn", "ef": "warn", "gh": "warn"})
        self.assertIn("ARB gate readiness summary", result["packs"]["executive"]["sections"])
        self.assertNotIn("Business case and value realization", result["packs"]["executive"]["sections"])
        self.assertIn("Gate readiness: implementation governance and change", result["packs"]["governance"]["sections"])
        text = docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx")
        for expected in ("TOGAF® ADM governance gate", "Implementation and Migration Plan approval (ef)", "Active dispensations and waivers", "ready with warnings"):
            self.assertIn(expected, text)
        self.assertEqual(TRADEMARK_MISUSE.findall(text.replace("TOGAF® and ArchiMate® are registered trademarks", "")), [])

    def test_business_case_section_when_metadata_is_present(self):
        self.write(priced(tagged()), {**REGISTRY, "business_case": CASE})
        rc, result = self.run_cli("publish", "--repository", str(self.repo), "--pack", "executive")
        self.assertEqual(rc, 0, result)
        sections = result["packs"]["executive"]["sections"]
        self.assertEqual(sections[2:4], ["ARB gate readiness summary", "Business case and value realization"])
        text = docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx")
        for expected in ("Make onboarding digital", "Investment by plateau", "GBP 1,450,000", "Investment by initiative", "KYC uplift (kyc-uplift)",
                         "Benefits by goal", "10% more retail customers by FY27", "Core banking vendor capacity", "conditional"):
            self.assertIn(expected, text)

    def test_cover_shows_a_relative_repository_path(self):
        (self.repo.parent / ".git").mkdir(exist_ok=True)
        self.write(phase_d_model(), None)
        rc, result = self.run_cli("publish", "--repository", str(self.repo))
        self.assertEqual(rc, 0, result)
        document = docx.Document(str(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx"))
        rows = {row.cells[0].text: row.cells[1].text for row in document.tables[0].rows}
        self.assertEqual(rows["Repository"], publisher.display_path(self.repo))
        self.assertNotIn(str(self.repo.resolve().parent), rows["Repository"])
        self.assertTrue(rows["Repository"].endswith("architecture"))


# ---------------------------------------------------------------- business case


class BusinessCaseTest(GateTestCase):
    def render(self, *extra):
        rc, result = self.run_cli("render", "--repository", str(self.repo), "--no-diagrams", *extra)
        self.assertEqual(rc, 0, result)
        return result

    def test_models_without_metadata_get_no_business_case_view_and_no_new_findings(self):
        self.write(phase_ef_model(), None)
        rc, before = self.run_cli("check", "--repository", str(self.repo), "--phase", "ef")
        self.render()
        self.assertFalse((self.repo / "views" / "business-case.md").exists())
        self.write(priced(phase_ef_model()), {"business_case": CASE})
        rc, after = self.run_cli("check", "--repository", str(self.repo), "--phase", "ef")
        self.assertEqual(rc, 0, after)
        self.assertEqual(before["counts"], after["counts"])

    def test_business_case_view_rolls_up_by_plateau_and_initiative(self):
        registry = copy.deepcopy(REGISTRY)
        registry["initiatives"][0]["business_case"] = {"investment": "GBP 1.5m", "benefits": ["Fewer manual checks"], "risks": ["Vendor lock-in"]}
        self.write(priced(tagged()), {**registry, "business_case": CASE})
        self.render()
        text = (self.repo / "views" / "business-case.md").read_text(encoding="utf-8")
        for expected in ("# Business case and value realization", "- **Strategic intent:** Make onboarding digital", "- **Outcome:** Onboarding in one day",
                         "| Target `pl-target` | 2 | GBP 1,450,000 | 0 | 1 |", "| **Total** | 2 | GBP 1,450,000 | 0 | 1 |",
                         "| KYC uplift `kyc-uplift` | active | 1 | GBP 1,200,000 | GBP 1.5m | Fewer manual checks |",
                         "| Cloud move `cloud-move` | active | 1 | GBP 250,000 |  |  |",
                         "| KYC automation `wp-kyc` | Target `pl-target` | kyc-uplift | GBP 1.2m | Cuts manual checks by 80% | conditional |",
                         "10% more retail customers by FY27", "- Risk (enterprise): Core banking vendor capacity", "- Risk (kyc-uplift): Vendor lock-in",
                         "- `wp-kyc` is at risk (conditional)"):
            self.assertIn(expected, text)
        self.assertNotIn("\r", text)
        self.assertEqual(TRADEMARK_MISUSE.findall(text), [])

    def test_initiative_scope_shows_only_its_own_case(self):
        registry = copy.deepcopy(REGISTRY)
        registry["initiatives"][0]["business_case"] = {"strategic_intent": "Automate KYC"}
        registry["initiatives"][1]["business_case"] = {"strategic_intent": "Move to the cloud"}
        self.write(priced(tagged()), registry)
        self.render("--initiative", "kyc-uplift")
        text = (self.repo / "views" / "initiatives" / "kyc-uplift" / "business-case.md").read_text(encoding="utf-8")
        self.assertIn("Automate KYC", text)
        self.assertNotIn("Move to the cloud", text)
        self.assertNotIn("wp-platform", text)
        self.assertIn("_Initiative scope: KYC uplift", text)

    def test_attributes_are_a_fallback_for_the_business_fields(self):
        model = phase_ef_model()
        element(model, "wp-kyc")["attributes"] = {"cost_estimate": "450k", "readiness": "not ready"}
        self.write(model, None)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertTrue(aea_model.has_business_case(loaded))
        bc = aea_model.business_case(loaded, pack)
        kyc = next(w for w in bc["work_packages"] if w["id"] == "wp-kyc")
        self.assertEqual((kyc["cost_value"], kyc["readiness_class"]), (450000.0, "not ready"))
        self.assertIn("1 Work Package carry no cost estimate: `wp-platform`", bc["concerns"])

    def test_amounts_and_readiness_words(self):
        for value, expected in ((1200, 1200.0), ("GBP 1.2m", 1.2e6), ("450k", 450000.0), ("$2,500", 2500.0), ("EUR 3bn", 3e9), ("tbd", None), (True, None)):
            self.assertEqual(aea_model.amount_value(value), expected, value)
        for value, expected in (("Ready", "ready"), ("conditional on funding", "at risk"), ("Blocked by vendor", "not ready"), ("in discovery", "stated"), (None, None)):
            self.assertEqual(aea_model.readiness_class(value), expected, value)
        self.assertEqual(aea_model.money(1450000, "GBP"), "GBP 1,450,000")

    def test_bad_business_case_metadata_is_a_schema_error(self):
        for manifest, words in (({"business_case": "big"}, "`business_case` must be a mapping"),
                                ({"business_case": {"outcomes": "one"}}, "`business_case.outcomes` must be a list of text"),
                                ({"business_case": {"investment": True}}, "`business_case.investment` must be a number or text"),
                                ({"initiatives": [{"id": "kyc-uplift", "business_case": {"sponsor": 3}}]}, "`business_case.sponsor` must be text")):
            self.write(phase_ef_model(), manifest)
            rc, result = self.run_cli("check", "--repository", str(self.repo))
            self.assertEqual(rc, 1, manifest)
            self.assertTrue(any(words in f["message"] for f in result["findings"]), (words, result["findings"]))
        model = phase_ef_model()
        element(model, "wp-kyc")["readiness"] = 3
        self.write(model, None)
        rc, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(rc, 1)
        self.assertIn("`readiness` must be text", result["findings"][0]["message"])

    def test_export_carries_top_level_business_fields_as_properties(self):
        self.write(priced(phase_ef_model()), None)
        out = Path(self.tmp.name) / "model.xml"
        rc, _ = self.run_cli("export", "--repository", str(self.repo), "--format", "archimate-xml", "--out", str(out))
        self.assertEqual(rc, 0)
        ns = {"a": aea_model.ARCHIMATE_NS}
        root = ET.parse(out).getroot()
        names = {d.get("identifier"): d.find("a:name", ns).text for d in root.iterfind("a:propertyDefinitions/a:propertyDefinition", ns)}
        self.assertIn("cost_estimate", names.values())
        wp = next(e for e in root.iterfind("a:elements/a:element", ns) if e.get("identifier") == "id-wp-kyc")
        values = {names[p.get("propertyDefinitionRef")]: p.find("a:value", ns).text for p in wp.iterfind("a:properties/a:property", ns)}
        self.assertEqual((values["cost_estimate"], values["readiness"]), ("GBP 1.2m", "conditional"))


# ---------------------------------------------------------------- traceability


class TraceabilityTest(GateTestCase):
    def rows(self, model):
        self.write(model, None)
        pack, loaded, _ = aea_model.load(str(self.repo), None)
        return {r["id"]: r for r in aea_model.traceability(loaded, pack)}

    def test_rows_trace_motivation_down_to_work_packages_and_plateaus(self):
        model = phase_ef_model()
        model["motivation"]["elements"].append({"id": "req-mr-audit", "type": "Requirement", "name": "Audit every cutover step", "source": f"{MP}, Requirements and constraints, MR2"})
        rows = self.rows(model)
        cutover = rows["req-mr-cutover"]
        self.assertEqual((cutover["status"], cutover["work_packages"], cutover["plateaus"]), ("work package", ["wp-kyc"], ["pl-target"]))
        self.assertEqual(rows["req-mr-audit"]["status"], "not addressed")
        driver = rows["drv-churn"]
        self.assertIn("goal-growth", driver["through"])
        self.assertEqual(set(rows), {e for e, r in rows.items() if r["kind"] in aea_model.TRACE_ROWS})
        self.assertLess(list(rows).index("drv-churn"), list(rows).index("goal-growth"))  # drivers, then goals, then requirements

    def test_gap_only_and_realized_not_scheduled(self):
        model = phase_ef_model()
        model["motivation"]["elements"] += [
            {"id": "req-mr-gap", "type": "Requirement", "name": "Retire manual checks", "source": f"{MP}, Requirements and constraints, MR3"},
            {"id": "con-mr-portal", "type": "Constraint", "name": "Keep the portal", "source": f"{MP}, Requirements and constraints, MC1"},
        ]
        model["implementation"]["elements"].append({"id": "gap-manual", "type": "Gap", "name": "Manual checks out", "source": f"{MP}, Gaps, GAP2"})
        model["implementation"]["relationships"].append({"source": "gap-manual", "type": "association", "target": "req-mr-gap"})
        model["application"]["relationships"].append({"source": "app-portal", "type": "realization", "target": "con-mr-portal"})
        self.write(model, None)
        rc, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual([f for f in result["findings"] if f["severity"] == "error"], [])
        rows = self.rows(model)
        self.assertEqual((rows["req-mr-gap"]["status"], rows["req-mr-gap"]["gaps"]), ("gap only", ["gap-manual"]))
        self.assertEqual((rows["con-mr-portal"]["status"], rows["con-mr-portal"]["realized_by"]), ("realized, not scheduled", ["app-portal"]))

    def test_render_writes_traceability_and_highlights_unaddressed_requirements(self):
        model = phase_ef_model()
        model["motivation"]["elements"].append({"id": "req-mr-audit", "type": "Requirement", "name": "Audit every cutover step", "source": f"{MP}, Requirements and constraints, MR2"})
        self.write(model, None)
        rc, result = self.run_cli("render", "--repository", str(self.repo), "--no-diagrams")
        self.assertEqual(rc, 0, result)
        text = (self.repo / "views" / "traceability.md").read_text(encoding="utf-8")
        self.assertIn("# Requirements and motivation traceability", text)
        self.assertIn("| No onboarding outage at cutover `req-mr-cutover` | Requirement |", text)
        self.assertIn("KYC automation `wp-kyc` | Target `pl-target` | work package |", text)
        self.assertIn("| Audit every cutover step `req-mr-audit` | Requirement |  |  |  |  |  | **not addressed** |", text)
        section = text.split("## Requirements with no work package or gap", 1)[1]
        self.assertIn("- Audit every cutover step `req-mr-audit`", section)
        self.assertNotIn("req-mr-cutover", section)
        self.assertEqual(TRADEMARK_MISUSE.findall(text), [])

    def test_render_respects_initiative_scope(self):
        model = tagged()
        model["implementation"]["relationships"].append({"source": "wp-platform", "type": "realization", "target": "req-mr-cutover"})
        self.write(model, REGISTRY)
        rc, result = self.run_cli("render", "--repository", str(self.repo), "--no-diagrams", "--initiative", "kyc-uplift")
        self.assertEqual(rc, 0, result)
        text = (self.repo / "views" / "initiatives" / "kyc-uplift" / "traceability.md").read_text(encoding="utf-8")
        self.assertIn("`wp-kyc`", text)
        self.assertNotIn("wp-platform", text)
        self.assertIn("_Initiative scope: KYC uplift", text)

    def test_no_view_without_motivation_rows(self):
        model = {"business": phase_d_model()["business"]}
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if r["type"] != "association"]
        model["business"]["open_questions"] = []
        self.write(model, None)
        pack, loaded, _ = aea_model.load(str(self.repo), None)
        self.assertFalse(aea_model.has_traceability(loaded, pack))


# ---------------------------------------------------------------- diagram and cover polish


class TrustZoneLabelTest(unittest.TestCase):
    def build(self, zone: str):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            model = phase_d_model()
            element(model, "node-platform")["attributes"] = {"trust_zone": zone, "tier": "gold"}
            (repo / "model").mkdir()
            for layer, data in model.items():
                (repo / "model" / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
            pack, loaded, _ = aea_model.load(str(repo), None)
            return {d.slug: d for d in aea_model.build_diagrams(loaded, pack)}["deployment-and-trust-zones"]

    def test_long_trust_zone_wraps_without_an_ellipsis(self):
        d = self.build("PCI cardholder data environment (segmented)")
        heads = re.findall(r'<text class="h"[^>]*>(?:<title>[^<]*</title>)?([^<]*)</text>', d.svg)
        self.assertEqual(heads[:3], ["Zone: PCI cardholder data", "environment (segmented)", "Networks and paths"])
        self.assertTrue(all(len(h) <= diagrams.ZONE_HEAD_CHARS for h in heads[:2]))
        self.assertNotIn("…", "".join(heads))
        self.assertNotIn("trust_zone:", d.svg)  # the zone is the heading, not repeated on the card
        self.assertIn("tier: gold", d.svg)
        self.assertIn("PCI cardholder data environment (segmented)", d.mermaid)

    def test_a_zone_past_four_lines_ends_in_an_ellipsis_with_the_full_name_as_tooltip(self):
        zone = "Regulated payments processing enclave for cardholder data and settlement services, segmented and monitored around the clock"
        d = self.build(zone)
        self.assertIn(f"<title>Zone: {zone}</title>", d.svg)
        heads = re.findall(r'<text class="h"[^>]*>(?:<title>[^<]*</title>)?([^<]*)</text>', d.svg)
        self.assertEqual(len([h for h in heads if h != "Networks and paths"]), diagrams.ZONE_HEAD_LINES)
        self.assertTrue(heads[diagrams.ZONE_HEAD_LINES - 1].endswith("…"))

    def test_other_boards_keep_their_heading_layout(self):
        self.assertEqual((diagrams.Column("x", []).head_chars, diagrams.Column("x", []).head_lines), (30, 2))


class CoverPathTest(unittest.TestCase):
    def test_relative_paths_are_kept(self):
        self.assertEqual(publisher.display_path(Path("examples") / "messy-memo" / "architecture"), "examples/messy-memo/architecture")

    def test_paths_under_the_working_folder_are_relative(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "arch").mkdir()
            self.assertEqual(publisher.display_path(root / "arch", cwd=root), "arch")
            self.assertEqual(publisher.display_path(root, cwd=root), root.resolve().name)

    def test_paths_in_a_project_are_project_relative(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as elsewhere:
            project = Path(tmp) / "bank-ea"
            (project / ".git").mkdir(parents=True)
            (project / "docs" / "architecture").mkdir(parents=True)
            shown = publisher.display_path(project / "docs" / "architecture", cwd=Path(elsewhere))
            self.assertEqual(shown, "bank-ea/docs/architecture")
            self.assertNotIn(tmp, shown)

    def test_paths_under_home_are_shortened(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as elsewhere:
            home = Path(tmp)
            (home / "work" / "architecture").mkdir(parents=True)
            shown = publisher.display_path(home / "work" / "architecture", cwd=Path(elsewhere), home=home)
            if shown.startswith("~/"):
                self.assertEqual(shown, "~/work/architecture")
            else:  # a project marker above the temporary folder wins
                self.assertTrue(shown.endswith("work/architecture"), shown)

    def test_handoff_cover_uses_the_relative_path(self):
        r_meta = publisher.cover_meta("Model", Path("examples") / "x" / "architecture", __import__("datetime").date(2026, 12, 13))
        self.assertIn(("Repository", "examples/x/architecture"), r_meta)


class Milestone3DocsTest(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[3]

    def test_docs_describe_the_milestone(self):
        readme = (self.ROOT / "README.md").read_text(encoding="utf-8") + (self.ROOT / "docs" / "cli-reference.md").read_text(encoding="utf-8")
        changelog = (self.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        for text in (readme, changelog):
            for word in ("gate-check", "business-case.md", "traceability.md"):
                self.assertIn(word, text)
        self.assertIn("gate-check", aea_model.__doc__)
        self.assertEqual(TRADEMARK_MISUSE.findall(aea_model.__doc__.replace("TOGAF® and ArchiMate® are registered trademarks", "")), [])


if __name__ == "__main__":
    unittest.main()

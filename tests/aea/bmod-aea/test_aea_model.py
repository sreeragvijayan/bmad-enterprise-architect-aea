# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for aea_model.py. Run: uv run tests/aea/bmod-aea/test_aea_model.py"""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "aea" / "bmod-aea" / "scripts" / "aea_model.py"
spec = importlib.util.spec_from_file_location("aea_model", SCRIPT)
aea_model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aea_model)

# The shipped rule pack's version and rule counts by status; every phase's tests read them from here.
PACK_VERSION = "0.9.0"
MODULE_VERSION = "3.1.4"
PACK_STATUS = {"unverified": 0, "verified": 103, "house-rule": 64}


def valid_model():
    return {
        "strategy": {
            "layer": "strategy",
            "elements": [
                {"id": "cap-onboarding", "type": "Business Capability", "name": "Customer Onboarding", "source": "vision 2.1"},
                {"id": "cap-kyc", "type": "Business Capability", "name": "Identity Verification", "source": "vision 2.1"},
                {"id": "vs-acquire", "type": "Value Stream", "name": "Acquire Customer", "source": "vision 3"},
                {"id": "vs-acquire-apply", "type": "Value Stream", "name": "Apply", "order": 1, "source": "vision 3"},
                {"id": "vs-acquire-verify", "type": "Value Stream", "name": "Verify", "order": 2, "source": "vision 3"},
            ],
            "relationships": [
                {"source": "cap-onboarding", "type": "composition", "target": "cap-kyc"},
                {"source": "vs-acquire", "type": "composition", "target": "vs-acquire-apply"},
                {"source": "vs-acquire", "type": "composition", "target": "vs-acquire-verify"},
                {"source": "vs-acquire-apply", "type": "flow", "target": "vs-acquire-verify"},
                {"source": "cap-onboarding", "type": "serving", "target": "vs-acquire-apply"},
                {"source": "cap-kyc", "type": "serving", "target": "vs-acquire-verify"},
                {"source": "cap-onboarding", "type": "realization", "target": "obj-faster"},
            ],
        },
        "motivation": {
            "layer": "motivation",
            "elements": [
                {"id": "drv-churn", "type": "Driver", "name": "Customer churn", "source": "vision 1"},
                {"id": "goal-growth", "type": "Goal", "name": "Grow retail customers", "source": "vision 1"},
                {"id": "obj-faster", "type": "Objective", "name": "Onboard in one day", "source": "vision 1", "attributes": {"measures": ["90% within 24h"]}},
            ],
            "relationships": [
                {"source": "drv-churn", "type": "influence", "target": "goal-growth"},
                {"source": "obj-faster", "type": "realization", "target": "goal-growth"},
            ],
        },
        "business": {
            "layer": "business",
            "elements": [
                {"id": "ou-retail", "type": "Organization Unit", "name": "Retail Banking", "source": "vision 4"},
                {"id": "ou-ops", "type": "Organization Unit", "name": "Group Operations", "source": "vision 4"},
                {"id": "proc-open-account", "type": "Process", "name": "Open Account", "source": "vision 3"},
                {"id": "proc-check-id", "type": "Process", "name": "Check Identity", "source": "vision 3"},
            ],
            "relationships": [
                {"source": "ou-retail", "type": "association", "target": "cap-onboarding", "label": "owns"},
                {"source": "ou-ops", "type": "association", "target": "cap-kyc", "label": "owns"},
                {"source": "ou-retail", "type": "assignment", "target": "proc-open-account"},
                {"source": "proc-open-account", "type": "realization", "target": "cap-onboarding"},
            ],
            "open_questions": [{"about": "cap-kyc", "question": "Is KYC owned centrally?"}],
        },
    }


class AeaModelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.write(valid_model())

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, model):
        folder = self.repo / "model"
        folder.mkdir(exist_ok=True)
        for old in folder.glob("*.yaml"):
            old.unlink()
        for layer, data in model.items():
            (folder / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(list(argv))
        return code, (json.loads(out.getvalue()) if out.getvalue() else None)

    def check(self, phase="b"):
        return self.run_cli("check", "--repository", str(self.repo), "--phase", phase)

    def rules_hit(self, result):
        return {f["rule"] for f in result["findings"] if f["severity"] == "error"}

    def test_valid_model_passes_phase_b(self):
        code, result = self.check()
        self.assertEqual(code, 0, result["findings"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["counts"]["open_questions"], 1)
        self.assertEqual(result["counts"]["unverified_rules_in_pack"], 0)
        self.assertEqual(result["rules_by_status"], PACK_STATUS)

    def test_capability_without_owner_fails(self):
        model = valid_model()
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if r["target"] != "cap-kyc"]
        model["business"]["open_questions"] = []
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertIn("capability-owned", self.rules_hit(result))

    def test_owner_must_be_organization_unit(self):
        model = valid_model()
        model["business"]["elements"].append({"id": "actor-clerk", "type": "Actor", "name": "Clerk", "source": "x"})
        for rel in model["business"]["relationships"]:
            if rel["target"] == "cap-kyc":
                rel["source"] = "actor-clerk"
        model["business"]["open_questions"] = []
        self.write(model)
        _, result = self.check()
        self.assertIn("capability-owned", self.rules_hit(result))

    def test_stage_without_capability_fails(self):
        model = valid_model()
        model["strategy"]["relationships"] = [r for r in model["strategy"]["relationships"] if r["target"] != "vs-acquire-verify" or r["type"] != "serving"]
        self.write(model)
        _, result = self.check()
        self.assertIn("stage-served", self.rules_hit(result))

    def test_untraced_capability_fails(self):
        model = valid_model()
        model["strategy"]["elements"].append({"id": "cap-orphan", "type": "Business Capability", "name": "Orphan", "source": "x"})
        model["business"]["relationships"].append({"source": "ou-ops", "type": "association", "target": "cap-orphan", "label": "owns"})
        model["motivation"]["relationships"] = []
        model["strategy"]["relationships"] = [r for r in model["strategy"]["relationships"] if r["type"] != "realization"]
        self.write(model)
        _, result = self.check()
        self.assertIn("motivation-trace", self.rules_hit(result))

    def test_process_sequencing_forbidden_in_phase_b_only(self):
        model = valid_model()
        model["business"]["relationships"].append({"source": "proc-open-account", "type": "triggering", "target": "proc-check-id"})
        self.write(model)
        _, result = self.check("b")
        self.assertIn("phase-b-forbidden", self.rules_hit(result))
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertNotIn("phase-b-forbidden", self.rules_hit(result))

    def test_relationship_not_in_rule_pack(self):
        model = valid_model()
        model["motivation"]["relationships"].append({"source": "goal-growth", "type": "serving", "target": "drv-churn"})
        self.write(model)
        _, result = self.check()
        self.assertIn("not-in-rule-pack", self.rules_hit(result))

    def test_unmapped_and_unknown_types(self):
        model = valid_model()
        model["motivation"]["elements"].append({"id": "m-nps", "type": "Measure", "name": "NPS", "source": "x"})
        model["motivation"]["elements"].append({"id": "x-policy", "type": "Policy", "name": "KYC policy", "source": "x"})
        self.write(model)
        _, result = self.check()
        self.assertTrue({"unmapped-entity", "unknown-type"} <= self.rules_hit(result))

    def test_wrong_layer_and_dangling(self):
        model = valid_model()
        model["business"]["elements"].append({"id": "cap-misplaced", "type": "Business Capability", "name": "Misplaced", "source": "x"})
        model["business"]["relationships"].append({"source": "ou-retail", "type": "association", "target": "cap-missing"})
        self.write(model)
        _, result = self.check()
        self.assertTrue({"wrong-layer", "dangling"} <= self.rules_hit(result))

    def test_duplicate_id_and_layer_mismatch(self):
        model = valid_model()
        model["business"]["elements"].append({"id": "ou-retail", "type": "Organization Unit", "name": "Dup", "source": "x"})
        model["business"]["layer"] = "busines"
        self.write(model)
        _, result = self.check()
        messages = " ".join(f["message"] for f in result["findings"])
        self.assertIn("duplicate element id", messages)
        self.assertIn("to match the file name", messages)

    def test_report_written(self):
        report = self.repo / "views" / "check-report.md"
        code, result = self.run_cli("check", "--repository", str(self.repo), "--phase", "b", "--report", str(report))
        self.assertEqual(code, 0)
        text = report.read_text(encoding="utf-8")
        self.assertIn("Result: pass", text)
        self.assertIn("Is KYC owned centrally?", text)

    def test_render_views(self):
        code, result = self.run_cli("render", "--repository", str(self.repo))
        self.assertEqual(code, 0)
        views = self.repo / "views"
        cap_map = (views / "capability-map.md").read_text(encoding="utf-8")
        self.assertIn("**Customer Onboarding**", cap_map)
        self.assertIn("  - **Identity Verification**", cap_map)
        self.assertIn("owner: Retail Banking", cap_map)
        streams = (views / "value-streams.md").read_text(encoding="utf-8")
        self.assertLess(streams.index("Apply"), streams.index("Verify"))
        self.assertIn("Group Operations", (views / "ownership.md").read_text(encoding="utf-8"))
        self.assertIn("Onboard in one day", (views / "motivation-trace.md").read_text(encoding="utf-8"))

    def test_rules_unverified_lists_entries(self):
        code, result = self.run_cli("rules", "--unverified")
        self.assertEqual((code, result["count"]), (0, 0))
        _, everything = self.run_cli("rules")
        self.assertEqual(everything["count"], sum(PACK_STATUS.values()))
        ids = [e["id"] for e in everything["entries"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn("R32", ids)
        self.assertTrue(all(e["status"] in ("verified", "house-rule") and e["verified_on"] in ("2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-07") for e in everything["entries"]))
        _, house = self.run_cli("rules", "--status", "house-rule")
        self.assertEqual(sorted(e["id"] for e in house["entries"]), sorted(["E30", "E31"] + [f"E{i}" for i in range(32, 43)] + ["E45", "E46", "E47"] + [f"G0{i}" for i in range(1, 10)] + [f"G{i}" for i in range(10, 49)]))

    def test_two_owners_fail(self):
        model = valid_model()
        model["business"]["relationships"].append({"source": "ou-ops", "type": "association", "target": "cap-onboarding", "label": "owns"})
        self.write(model)
        _, result = self.check()
        messages = [f["message"] for f in result["findings"] if f["rule"] == "capability-owned"]
        self.assertTrue(any("2 owners" in m for m in messages), messages)

    def test_trace_does_not_pass_through_shared_owner(self):
        model = valid_model()
        model["strategy"]["elements"].append({"id": "cap-side", "type": "Business Capability", "name": "Side", "source": "x"})
        model["business"]["relationships"].append({"source": "ou-retail", "type": "association", "target": "cap-side", "label": "owns"})
        self.write(model)
        _, result = self.check()
        untraced = {f.get("element") for f in result["findings"] if f["rule"] == "motivation-trace"}
        self.assertEqual(untraced, {"cap-side"})

    def test_completeness_follows_rule_pack(self):
        pack = yaml.safe_load(aea_model.DEFAULT_RULE_PACK.read_text(encoding="utf-8"))
        pack["phases"]["b"]["completeness"] = [c for c in pack["phases"]["b"]["completeness"] if c["check"] != "capability-owned"]
        pack_file = self.repo / "pack.yaml"
        pack_file.write_text(yaml.safe_dump(pack), encoding="utf-8")
        model = valid_model()
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if r.get("label") != "owns"]
        self.write(model)
        code, result = self.run_cli("check", "--repository", str(self.repo), "--phase", "b", "--rule-pack", str(pack_file))
        self.assertNotIn("capability-owned", self.rules_hit(result))

    def test_assumptions_listed(self):
        model = valid_model()
        model["business"]["elements"][1]["source"] = "assumption"
        self.write(model)
        _, result = self.check()
        self.assertEqual([a["id"] for a in result["assumptions"]], ["ou-ops"])
        self.assertEqual(result["open_questions"][0]["about"], "cap-kyc")

    def test_render_refuses_schema_errors(self):
        model = valid_model()
        model["business"]["elements"].append({"id": "Bad Id", "type": "Organization Unit", "name": "Bad"})
        self.write(model)
        code, result = self.run_cli("render", "--repository", str(self.repo))
        self.assertEqual(code, 1)
        self.assertFalse(result["ok"])
        self.assertTrue(result["findings"])
        self.assertFalse((self.repo / "views").exists())

    def test_scalar_element_is_schema_finding(self):
        model = valid_model()
        model["business"]["elements"].append("just a string")
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(any("must be a mapping" in f["message"] for f in result["findings"]))

    def test_broken_rule_pack_is_usage_error(self):
        pack_file = self.repo / "pack.yaml"
        pack_file.write_text(yaml.safe_dump({"layers": ["business"], "elements": [{"togaf": "Actor", "layer": "business"}]}), encoding="utf-8")
        code, _ = self.run_cli("check", "--repository", str(self.repo), "--rule-pack", str(pack_file))
        self.assertEqual(code, 2)

    def test_rules_entities(self):
        code, result = self.run_cli("rules", "--entities")
        self.assertEqual(code, 0)
        togaf = {e["togaf"] for e in result["entities"]}
        self.assertIn("Organization Unit", togaf)
        self.assertIn("Measure", {u["togaf"] for u in result["unmapped"]})

    def test_snapshot_and_diff(self):
        snap = self.repo / "snap.json"
        code, _ = self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(snap))
        self.assertEqual(code, 0)
        model = valid_model()
        model["business"]["elements"][0]["name"] = "Retail & Business Banking"
        model["business"]["elements"].pop(3)  # proc-check-id
        model["business"]["elements"].append({"id": "ou-digital", "type": "Organization Unit", "name": "Digital", "source": "x"})
        model["business"]["open_questions"] = []
        self.write(model)
        code, result = self.run_cli("diff", "--repository", str(self.repo), "--since", str(snap))
        self.assertEqual(code, 0)
        self.assertEqual([e["id"] for e in result["added"]], ["ou-digital"])
        self.assertEqual([e["id"] for e in result["removed"]], ["proc-check-id"])
        self.assertEqual(result["renamed"], [{"id": "ou-retail", "from": "Retail Banking", "to": "Retail & Business Banking"}])
        self.assertEqual(len(result["open_questions_resolved"]), 1)

    def test_wrong_scalar_types_are_schema_findings(self):
        model = valid_model()
        model["business"]["relationships"].append({"source": ["ou-retail"], "type": "association", "target": "cap-kyc"})
        model["strategy"]["elements"][4]["order"] = "two"
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 1)
        messages = " ".join(f["message"] for f in result["findings"] if f["rule"] == "schema")
        self.assertIn("`source` must be text", messages)
        self.assertIn("`order` must be a whole number", messages)
        code, result = self.run_cli("render", "--repository", str(self.repo))
        self.assertEqual(code, 1)

    def test_missing_source_is_error_in_phase_b_only(self):
        model = valid_model()
        del model["business"]["elements"][0]["source"]
        self.write(model)
        _, result = self.check()
        self.assertIn("source-traced", self.rules_hit(result))
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertNotIn("source-traced", self.rules_hit(result))

    def test_stage_order_missing_or_shared(self):
        model = valid_model()
        model["strategy"]["elements"][4]["order"] = 1
        self.write(model)
        _, result = self.check()
        self.assertIn("stage-ordered", self.rules_hit(result))
        del model["strategy"]["elements"][4]["order"]
        self.write(model)
        _, result = self.check()
        self.assertIn("no `order`", " ".join(f["message"] for f in result["findings"]))

    def test_snapshot_of_new_repository_and_outside_phase(self):
        empty = self.repo / "fresh"
        empty.mkdir()
        snap = self.repo / "fresh.json"
        code, result = self.run_cli("snapshot", "--repository", str(empty), "--out", str(snap))
        self.assertEqual((code, result["elements"]), (0, 0))
        model = valid_model()
        model["application"] = {"layer": "application", "elements": [{"id": "app-crm", "type": "Logical Application Component", "name": "CRM", "source": "x"}]}
        (empty / "model").mkdir()
        for layer, data in model.items():
            (empty / "model" / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        code, result = self.run_cli("diff", "--repository", str(empty), "--since", str(snap), "--phase", "b")
        self.assertEqual(code, 0)
        self.assertEqual([e["id"] for e in result["added_outside_phase"]], ["app-crm"])

    def test_owner_pending_with_open_question_is_warning(self):
        model = valid_model()
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if r["target"] != "cap-kyc"]
        self.write(model)  # valid_model already has an open question about cap-kyc
        code, result = self.check()
        self.assertEqual(code, 0, result["findings"])
        pending = [f for f in result["findings"] if f["rule"] == "owner-pending"]
        self.assertEqual([(f["severity"], f["element"]) for f in pending], [("warning", "cap-kyc")])

    def test_unowned_without_question_is_error_even_with_other_questions(self):
        model = valid_model()
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if r["target"] != "cap-onboarding" or r.get("label") != "owns"]
        model["business"]["open_questions"].append({"about": "model", "question": "General scope question"})
        self.write(model)
        _, result = self.check()
        owned = [f for f in result["findings"] if f["rule"] == "capability-owned"]
        self.assertEqual([(f["severity"], f["element"]) for f in owned], [("error", "cap-onboarding")])

    def test_two_owners_still_error_with_open_question(self):
        model = valid_model()
        model["business"]["relationships"].append({"source": "ou-retail", "type": "association", "target": "cap-kyc", "label": "owns"})
        self.write(model)
        _, result = self.check()
        self.assertIn("capability-owned", self.rules_hit(result))

    def test_relationship_basis(self):
        model = valid_model()
        model["business"]["relationships"][0]["basis"] = "inferred"
        model["business"]["relationships"][1]["basis"] = "assumed"
        model["business"]["relationships"][2]["basis"] = "stated"
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual([r["basis"] for r in result["relationship_assumptions"]], ["inferred", "assumed"])
        self.assertIn("ou-retail -[association:owns]-> cap-onboarding", result["relationship_assumptions"][0]["relationship"])
        model["business"]["relationships"][0]["basis"] = "guessed"
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(any("`basis` is 'guessed'" in f["message"] for f in result["findings"]))

    def test_report_lists_relationship_assumptions(self):
        model = valid_model()
        model["business"]["relationships"][0]["basis"] = "assumed"
        self.write(model)
        report = self.repo / "views" / "check-report.md"
        self.run_cli("check", "--repository", str(self.repo), "--phase", "b", "--report", str(report))
        self.assertIn("## Relationships not stated in the input", report.read_text(encoding="utf-8"))

    def test_objective_decision_recorded_in_pack(self):
        pack = yaml.safe_load(aea_model.DEFAULT_RULE_PACK.read_text(encoding="utf-8"))
        objective = next(e for e in pack["elements"] if e["togaf"] == "Objective")
        self.assertEqual((objective["id"], objective["archimate"], objective["status"]), ("E07", "Outcome", "verified"))
        self.assertIn("preserves measurability", objective["note"])
        self.assertEqual((objective["verified_by"], objective["verified_on"]), ("Chief Architect / project owner", "2026-11-30"))
        self.assertNotIn("decision", objective)

    # ------------------------------------------------------------ gap analysis

    def with_gaps(self):
        model = valid_model()
        gaps = {"cap-onboarding": "enhanced", "cap-kyc": "new", "proc-open-account": "unchanged", "proc-check-id": "eliminated", "ou-retail": "unchanged"}
        for layer in model.values():
            for el in layer["elements"]:
                if el["id"] in gaps:
                    el["gap"] = gaps[el["id"]]
        model["business"]["relationships"].append({"source": "proc-check-id", "type": "realization", "target": "cap-kyc"})
        return model

    def test_gap_status_is_validated_and_counted(self):
        model = self.with_gaps()
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["gaps"], {"unchanged": 2, "enhanced": 1, "new": 1, "eliminated": 1, "not_assessed": 4})
        model["strategy"]["elements"][0]["gap"] = "retired"
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(any("`gap` is 'retired'" in f["message"] for f in result["findings"]))

    def test_eliminated_elements_skip_completeness(self):
        model = self.with_gaps()
        model["strategy"]["elements"].append({"id": "cap-legacy", "type": "Business Capability", "name": "Paper Filing", "source": "x", "gap": "eliminated"})
        self.write(model)  # no owner, no trace: fine because it is being retired
        code, result = self.check()
        self.assertEqual(code, 0, result["findings"])

    def test_gap_consistency_warnings(self):
        model = self.with_gaps()
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if r["source"] != "proc-open-account" or r["target"] != "cap-onboarding"]
        model["business"]["relationships"].append({"source": "proc-check-id", "type": "realization", "target": "cap-onboarding"})
        model["strategy"]["elements"][0]["gap"] = "eliminated"  # cap-onboarding, parent of cap-kyc
        self.write(model)
        _, result = self.check()
        messages = {(f["element"], f["message"]) for f in result["findings"] if f["rule"] == "gap-consistency"}
        self.assertIn(("cap-kyc", "its parent capability cap-onboarding is eliminated"), messages)
        self.assertIn(("vs-acquire-apply", "every capability serving this stage is eliminated"), messages)
        model["strategy"]["elements"][0]["gap"] = "enhanced"
        self.write(model)
        _, result = self.check()
        self.assertIn(("cap-onboarding", "every element realizing this capability is eliminated"), {(f["element"], f["message"]) for f in result["findings"] if f["rule"] == "gap-consistency"})

    def test_gap_analysis_view(self):
        self.write(self.with_gaps())
        code, _ = self.run_cli("render", "--repository", str(self.repo))
        self.assertEqual(code, 0)
        text = (self.repo / "views" / "gap-analysis.md").read_text(encoding="utf-8")
        self.assertIn("## Business Capability", text)
        self.assertIn("| Baseline \\ Target | Customer Onboarding | Identity Verification | Eliminated |", text)
        self.assertIn("| Customer Onboarding | Enhanced |  |  |", text)
        self.assertIn("| New |  | New |  |", text)
        self.assertIn("| Check Identity |  | Eliminated |", text)
        self.assertIn("Not assessed: Group Operations.", text)
        self.assertIn("Not assessed yet: Acquire Customer, Apply, Verify.", text)
        roadmap = text[text.index("## Candidate roadmap components"):]
        self.assertIn("### Customer Onboarding `cap-onboarding`", roadmap)
        self.assertLess(roadmap.index("**new** Business Capability Identity Verification"), roadmap.index("**enhanced** Business Capability Customer Onboarding"))
        self.assertIn("**eliminated** Process Check Identity", roadmap)
        self.assertNotIn("Open Account", roadmap)

    # ------------------------------------------------------------ export

    def export(self, *extra):
        out = self.repo / "exports" / "archimate-model.xml"
        code, result = self.run_cli("export", "--repository", str(self.repo), "--format", "archimate-xml", *extra)
        return code, result, out

    def test_export_structure(self):
        import xml.etree.ElementTree as ET
        model = self.with_gaps()
        model["business"]["relationships"][0]["basis"] = "inferred"
        self.write(model)
        code, result, out = self.export()
        self.assertEqual(code, 0, result)
        ns = {"a": aea_model.ARCHIMATE_NS}
        xsi_type = f"{{{aea_model.XSI_NS}}}type"
        root = ET.parse(out).getroot()
        self.assertEqual(root.tag, f"{{{aea_model.ARCHIMATE_NS}}}model")
        # v3.1.1: the model's open questions travel in <properties> on <model>
        self.assertEqual([c.tag.split("}")[1] for c in root], ["name", "documentation", "properties", "elements", "relationships", "propertyDefinitions"])
        elements = root.findall("a:elements/a:element", ns)
        ids = [e.get("identifier") for e in elements]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(elements), result["elements"])
        pack = yaml.safe_load(aea_model.DEFAULT_RULE_PACK.read_text(encoding="utf-8"))
        known = {e["archimate"].replace(" ", "") for e in pack["elements"] if "archimate" in e}
        self.assertTrue({e.get(xsi_type) for e in elements} <= known)
        by_id = {e.get("identifier"): e for e in elements}
        self.assertEqual(by_id["id-ou-retail"].get(xsi_type), "BusinessActor")
        self.assertEqual(by_id["id-obj-faster"].get(xsi_type), "Outcome")
        relationships = root.findall("a:relationships/a:relationship", ns)
        rel_ids = [r.get("identifier") for r in relationships]
        self.assertEqual(len(rel_ids), len(set(rel_ids)))
        self.assertTrue(set(rel_ids).isdisjoint(ids))
        for r in relationships:
            self.assertIn(r.get("source"), by_id)
            self.assertIn(r.get("target"), by_id)
            self.assertIn(r.get(xsi_type), {t.capitalize() for t in aea_model.RELATIONSHIP_TYPES})
        owns = [r for r in relationships if r.findtext("a:name", namespaces=ns) == "owns"]
        self.assertEqual(len(owns), 2)
        definitions = {d.get("identifier") for d in root.findall("a:propertyDefinitions/a:propertyDefinition", ns)}
        refs = {p.get("propertyDefinitionRef") for p in root.iter(f"{{{aea_model.ARCHIMATE_NS}}}property")}
        self.assertTrue(refs <= definitions)
        props = {p.get("propertyDefinitionRef"): p.findtext("a:value", namespaces=ns) for p in by_id["id-cap-onboarding"].iter(f"{{{aea_model.ARCHIMATE_NS}}}property")}
        self.assertEqual(props["pd-togaf-entity"], "Business Capability")
        self.assertEqual(props["pd-gap"], "enhanced")

    def test_export_is_deterministic(self):
        self.write(self.with_gaps())
        _, _, out = self.export()
        first = out.read_bytes()
        model = self.with_gaps()
        for layer in model.values():  # same model, different file order
            layer["elements"].reverse()
            layer.get("relationships", []).reverse()
        self.write(model)
        self.export()
        self.assertEqual(first, out.read_bytes())
        self.assertTrue(first.startswith(b"<?xml version='1.0' encoding='utf-8'?>"))

    def test_export_refuses_a_failing_model(self):
        model = valid_model()
        model["motivation"]["relationships"].append({"source": "goal-growth", "type": "serving", "target": "drv-churn"})
        self.write(model)
        code, result, out = self.export()
        self.assertEqual(code, 1)
        self.assertFalse(result["ok"])
        self.assertFalse(out.exists())

    def test_export_custom_path_and_name(self):
        import xml.etree.ElementTree as ET
        self.write(valid_model())
        target = self.repo / "elsewhere" / "m.xml"
        code, result, _ = self.export("--out", str(target), "--name", "Northbridge")
        self.assertEqual(code, 0)
        name = ET.parse(target).getroot().find(f"{{{aea_model.ARCHIMATE_NS}}}name")
        self.assertEqual(name.text, "Northbridge")
        self.assertEqual(name.get("{http://www.w3.org/XML/1998/namespace}lang"), "en")

    def test_diff_reports_gap_changes(self):
        snap = self.repo / "snap.json"
        self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(snap))
        self.write(self.with_gaps())
        code, result = self.run_cli("diff", "--repository", str(self.repo), "--since", str(snap))
        self.assertEqual(code, 0)
        self.assertIn({"id": "cap-kyc", "from": None, "to": "new"}, result["gap_changes"])
        self.assertEqual(len(result["gap_changes"]), 5)
        self.assertEqual((result["added"], result["renamed"]), ([], []))

    # ------------------------------------------------------------ rule pack audit (2026-11-30)

    def allowed(self, source, rel, target):
        pack = aea_model.RulePack(yaml.safe_load(aea_model.DEFAULT_RULE_PACK.read_text(encoding="utf-8")), aea_model.DEFAULT_RULE_PACK)
        src = next(e for e in pack.elements.values() if e["archimate"] == source)
        return pack.allowing_rule(source, rel, target, src["layer"])

    def test_r05_influence_targets_motivation_elements(self):
        self.assertEqual(self.allowed("Capability", "influence", "Goal")["id"], "R05")
        self.assertEqual(self.allowed("Driver", "influence", "Goal")["id"], "R05")
        self.assertIsNone(self.allowed("Goal", "influence", "Business Process"))
        self.assertIsNone(self.allowed("Stakeholder", "influence", "Goal"))
        self.assertIsNone(self.allowed("Goal", "influence", "Stakeholder"))

    def test_r32_deleted_contract_specialization_rejected(self):
        self.assertIsNone(self.allowed("Contract", "specialization", "Business Object"))
        model = valid_model()
        model["business"]["elements"].append({"id": "ctr-terms", "type": "Contract", "name": "Account terms", "source": "x"})
        model["business"]["elements"].append({"id": "bi-agreement", "type": "Business Information", "name": "Agreement", "source": "x"})
        model["business"]["relationships"].append({"source": "ctr-terms", "type": "specialization", "target": "bi-agreement"})
        self.write(model)
        _, result = self.check()
        self.assertIn("not-in-rule-pack", self.rules_hit(result))

    def test_r38_node_composes_system_software(self):
        self.assertEqual(self.allowed("Node", "composition", "System Software")["id"], "R38")
        self.assertEqual(self.allowed("Node", "aggregation", "System Software")["id"], "R38")
        self.assertIsNone(self.allowed("Node", "assignment", "System Software"))

    def test_r14_principle_realizes_outcome(self):
        self.assertEqual(self.allowed("Principle", "realization", "Outcome")["id"], "R14")

    def test_e22_location_lives_in_other_layer(self):
        model = valid_model()
        model["other"] = {"layer": "other", "elements": [{"id": "loc-hq", "type": "Location", "name": "Head office", "source": "x"}],
                          "relationships": [{"source": "loc-hq", "type": "aggregation", "target": "ou-retail"}]}
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 0, result["findings"])
        model["business"]["elements"].append(model.pop("other")["elements"][0])
        self.write(model)
        _, result = self.check()
        self.assertIn("wrong-layer", self.rules_hit(result))

    def test_findings_name_the_rule(self):
        pack = yaml.safe_load(aea_model.DEFAULT_RULE_PACK.read_text(encoding="utf-8"))
        r06 = next(r for r in pack["relationships"] if r["id"] == "R06")
        r06.update(status="unverified")
        for key in ("verified_by", "verified_on"):
            r06.pop(key)
        pack_file = self.repo / "pack.yaml"
        pack_file.write_text(yaml.safe_dump(pack), encoding="utf-8")
        _, result = self.run_cli("check", "--repository", str(self.repo), "--phase", "b", "--rule-pack", str(pack_file))
        notes = [f for f in result["findings"] if f["rule"] == "unverified-rule"]
        self.assertTrue(notes and all(f["rule_id"] == "R06" for f in notes))
        self.assertEqual(result["counts"]["unverified_rules_in_pack"], 1)

    def broken_pack(self, mutate):
        pack = yaml.safe_load(aea_model.DEFAULT_RULE_PACK.read_text(encoding="utf-8"))
        mutate(pack)
        pack_file = self.repo / "pack.yaml"
        pack_file.write_text(yaml.safe_dump(pack), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(out):
            code = aea_model.main(["rules", "--rule-pack", str(pack_file)])
        return code, out.getvalue()

    def test_pack_validation(self):
        cases = {
            "used twice": lambda p: p["relationships"][1].update(id="R01"),
            "needs `verified_via`: practitioner-review or archi-import": lambda p: p["relationships"][0].update(verified_via="house-rule"),
            "needs `verified_via`: house-rule": lambda p: p["phases"]["b"]["forbidden"][0].pop("verified_via"),
            "`rationale` must be": lambda p: p["relationships"][3].update(rationale=" "),
            "needs `verified_by`": lambda p: p["elements"][0].pop("verified_by"),
            "YYYY-MM-DD": lambda p: p["phases"]["b"]["completeness"][0].update(verified_on="30/11/2026"),
            "`status` is 'rejected'": lambda p: p["elements"][1].update(status="rejected"),
            "earlier rule pack schema": lambda p: p["elements"][2].update(verified=True),
            "`citation` is an earlier rule pack schema": lambda p: p["elements"][3].update(citation=[{"spec": "x", "edition": "1", "section": "1"}]),
            "`id` must be": lambda p: p["elements"][4].update(id="cap-1"),
        }
        for expected, mutate in cases.items():
            code, err = self.broken_pack(mutate)
            self.assertEqual(code, 2, expected)
            self.assertIn(expected, err)

    def test_unverified_rule_needs_rationale_but_no_signoff(self):
        def mutate(p):
            p["relationships"][2].update(status="unverified")
            for key in ("verified_by", "verified_on", "verified_via"):
                p["relationships"][2].pop(key)
        code, err = self.broken_pack(mutate)
        self.assertEqual(code, 0, err)

    # ------------------------------------------------------------ Phase A

    def phase_a_model(self):
        return {
            "motivation": {
                "layer": "motivation",
                "elements": [
                    {"id": "stk-ceo", "type": "Stakeholder", "name": "Chief Executive", "source": "Architecture Vision, Stakeholders, S1"},
                    {"id": "drv-churn", "type": "Driver", "name": "Customer churn", "source": "Architecture Vision, Drivers, D1"},
                    {"id": "drv-reg", "type": "Driver", "name": "Regulatory review", "source": "Architecture Vision, Drivers, D2"},
                    {"id": "asm-kyc-gaps", "type": "Assessment", "name": "KYC evidence inconsistent", "source": "Architecture Vision, Drivers, D2"},
                    {"id": "goal-growth", "type": "Goal", "name": "Grow customers", "source": "Architecture Vision, Goals, G1"},
                    {"id": "goal-compliant", "type": "Goal", "name": "Compliant by design", "source": "Architecture Vision, Goals, G2"},
                    {"id": "obj-complete", "type": "Objective", "name": "85% completion by FY27", "source": "Architecture Vision, Objectives, O1.1", "attributes": {"measures": ["completion rate 85% by end FY27"]}},
                    {"id": "obj-inspection", "type": "Objective", "name": "Pass KYC re-inspection", "source": "Architecture Vision, Objectives, O2.1"},
                    {"id": "con-core", "type": "Constraint", "name": "No core banking change", "source": "Architecture Vision, Constraints, C1"},
                ],
                "relationships": [
                    {"source": "stk-ceo", "type": "association", "target": "drv-churn"},
                    {"source": "drv-churn", "type": "influence", "target": "goal-growth"},
                    {"source": "asm-kyc-gaps", "type": "association", "target": "drv-reg"},
                    {"source": "asm-kyc-gaps", "type": "influence", "target": "goal-compliant"},
                    {"source": "obj-complete", "type": "realization", "target": "goal-growth"},
                    {"source": "obj-inspection", "type": "realization", "target": "goal-compliant"},
                    {"source": "con-core", "type": "realization", "target": "goal-growth"},
                ],
                "open_questions": [{"about": "obj-inspection", "question": "What measure defines passing?", "owner": "Chief Risk Officer"}],
            },
            "strategy": {
                "layer": "strategy",
                "elements": [{"id": "cap-onboarding", "type": "Business Capability", "name": "Customer Onboarding", "source": "Architecture Vision, Capabilities in scope, CAP1"}],
                "relationships": [{"source": "cap-onboarding", "type": "realization", "target": "obj-complete"}],
            },
        }

    def check_a(self):
        return self.run_cli("check", "--repository", str(self.repo), "--phase", "a")

    def test_phase_a_model_passes_with_measure_pending(self):
        self.write(self.phase_a_model())
        code, result = self.check_a()
        self.assertEqual(code, 0, result["findings"])
        pending = [(f["severity"], f["element"]) for f in result["findings"] if f["rule"] == "measure-pending"]
        self.assertEqual(pending, [("warning", "obj-inspection")])
        self.assertEqual(result["open_questions"][0]["owner"], "Chief Risk Officer")

    def test_g11_unmeasured_without_owned_question_is_error(self):
        model = self.phase_a_model()
        model["motivation"]["open_questions"][0].pop("owner")
        self.write(model)
        _, result = self.check_a()
        self.assertIn("objective-measured", self.rules_hit(result))
        model["motivation"]["open_questions"] = []
        self.write(model)
        _, result = self.check_a()
        self.assertIn("objective-measured", self.rules_hit(result))

    def test_g12_goal_needs_a_driver(self):
        model = self.phase_a_model()
        model["motivation"]["relationships"] = [r for r in model["motivation"]["relationships"] if r["source"] != "asm-kyc-gaps" or r["type"] != "association"]
        self.write(model)  # the assessment no longer ties goal-compliant to a driver
        _, result = self.check_a()
        self.assertEqual({f["element"] for f in result["findings"] if f["rule"] == "goal-driven"}, {"goal-compliant"})
        model = self.phase_a_model()
        model["motivation"]["relationships"] = [r for r in model["motivation"]["relationships"] if r["target"] != "goal-growth" or r["type"] != "influence"]
        self.write(model)
        _, result = self.check_a()
        self.assertEqual({f["element"] for f in result["findings"] if f["rule"] == "goal-driven"}, {"goal-growth"})

    def test_g13_objective_realizes_goal_and_capability_traces(self):
        model = self.phase_a_model()
        model["motivation"]["relationships"] = [r for r in model["motivation"]["relationships"] if r["source"] != "obj-inspection"]
        model["strategy"]["relationships"] = []
        self.write(model)
        _, result = self.check_a()
        self.assertEqual({f["element"] for f in result["findings"] if f["rule"] == "vision-traced"}, {"obj-inspection", "cap-onboarding"})

    def test_g14_every_open_question_has_an_owner(self):
        model = self.phase_a_model()
        model["motivation"]["open_questions"].append({"about": "model", "question": "Is wealth in scope?"})
        self.write(model)
        code, result = self.check_a()
        self.assertEqual(code, 1)
        self.assertEqual([f["element"] for f in result["findings"] if f["rule"] == "question-owned"], ["model"])
        self.write(self.phase_a_model())
        code, result = self.run_cli("check", "--repository", str(self.repo), "--phase", "b")
        self.assertNotIn("question-owned", self.rules_hit(result))

    def test_g15_no_decomposition_or_value_streams_before_phase_b(self):
        model = self.phase_a_model()
        model["strategy"]["elements"] += [
            {"id": "cap-kyc", "type": "Business Capability", "name": "Identity Verification", "source": "Architecture Vision, Capabilities in scope, CAP1"},
            {"id": "vs-onboard", "type": "Value Stream", "name": "Onboard Customer", "source": "Architecture Vision, Capabilities in scope, CAP1"},
        ]
        model["strategy"]["relationships"].append({"source": "cap-onboarding", "type": "composition", "target": "cap-kyc"})
        self.write(model)
        _, result = self.check_a()
        scope = [f for f in result["findings"] if f["rule"] == "phase-a-scope"]
        self.assertEqual(({f.get("element") for f in scope} - {None}, len(scope)), ({"vs-onboard"}, 2))
        model["business"] = {"layer": "business", "elements": [{"id": "ou-retail", "type": "Organization Unit", "name": "Retail", "source": "Architecture Vision, Stakeholders, S1"}]}
        self.write(model)  # Phase B has run: its checks judge decomposition and value streams
        _, result = self.check_a()
        self.assertNotIn("phase-a-scope", self.rules_hit(result))

    def test_g10_source_traced_in_phase_a(self):
        model = self.phase_a_model()
        del model["motivation"]["elements"][1]["source"]
        self.write(model)
        _, result = self.check_a()
        self.assertIn("source-traced", self.rules_hit(result))

    def test_phase_a_does_not_run_phase_b_checks_and_diff_flags_layers(self):
        self.write(self.phase_a_model())
        _, result = self.check_a()
        self.assertTrue(self.rules_hit(result).isdisjoint({"capability-owned", "stage-served", "motivation-trace"}))
        empty = self.repo / "fresh"
        empty.mkdir()
        snap = self.repo / "fresh.json"
        self.run_cli("snapshot", "--repository", str(empty), "--out", str(snap))
        (empty / "model").mkdir()
        model = self.phase_a_model()
        model["business"] = {"layer": "business", "elements": [{"id": "ou-retail", "type": "Organization Unit", "name": "Retail", "source": "x"}]}
        for layer, data in model.items():
            (empty / "model" / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        _, result = self.run_cli("diff", "--repository", str(empty), "--since", str(snap), "--phase", "a")
        self.assertEqual([e["id"] for e in result["added_outside_phase"]], ["ou-retail"])

    def test_open_question_owner_must_be_text(self):
        model = self.phase_a_model()
        model["motivation"]["open_questions"][0]["owner"] = ["CRO"]
        self.write(model)
        code, result = self.check_a()
        self.assertEqual(code, 1)
        self.assertTrue(any("`owner` must be text" in f["message"] for f in result["findings"]))

    VISION = """# Architecture Vision: Onboarding

## Stakeholders
- **S1 Chief Executive**: sponsor.

## Drivers
- **D1 Customer churn**: a third of applicants abandon.
- **D2 Regulatory review**: KYC evidence inconsistent.

## Goals
- **G1 Grow customers** (D1)
- **G2 Compliant by design** (D2)

## Objectives
- **O1.1 85% completion by FY27** under G1.
- **O2.1 Pass KYC re-inspection** under G2, unmeasured.

## Constraints
- **C1 No core banking change**

## Capabilities in scope
| Capability | Goals |
|---|---|
| **CAP1 Customer Onboarding** | G1 |

## Open decisions
- O2.1: what measure defines passing? Decides: Chief Risk Officer.

## Target vision
| Goal | Objectives | Capabilities |
|---|---|---|
| **G1** | O1.1 | CAP1 |
"""

    def write_vision(self, text=None):
        path = self.repo / "vision.md"
        path.write_text(text or self.VISION, encoding="utf-8")
        return path

    def test_trace_vision_lines_up(self):
        self.write(self.phase_a_model())
        code, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision()))
        self.assertEqual(code, 0, result)
        self.assertEqual(result["vision_labels"], 9)
        self.assertEqual((result["missing_in_model"], result["unknown_citations"], result["unmatched_open_decisions"]), ([], [], []))

    def test_trace_reports_gaps(self):
        model = self.phase_a_model()
        model["motivation"]["elements"] = [e for e in model["motivation"]["elements"] if e["id"] != "stk-ceo"]
        model["motivation"]["elements"].append({"id": "prn-x", "type": "Principle", "name": "Ghost", "source": "Architecture Vision, Principles, P9"})
        model["motivation"]["open_questions"] = []
        self.write(model)
        code, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision()))
        self.assertEqual(code, 1)
        self.assertEqual(result["missing_in_model"], [{"label": "S1", "section": "stakeholders"}])
        self.assertEqual([u["element"] for u in result["unknown_citations"]], ["prn-x"])
        self.assertEqual(len(result["unmatched_open_decisions"]), 1)

    def test_g10_source_must_cite_the_vision_in_phase_a(self):
        model = self.phase_a_model()
        model["motivation"]["elements"][1]["source"] = "the memo"
        model["motivation"]["elements"][2]["source"] = "assumption"
        self.write(model)
        _, result = self.check_a()
        flagged = {f["element"] for f in result["findings"] if f["rule"] == "source-traced"}
        self.assertEqual(flagged, {"drv-churn"})
        _, result = self.check()  # Phase B keeps free-text sources
        self.assertNotIn("drv-churn", {f.get("element") for f in result["findings"] if f["rule"] == "source-traced"})

    def test_snapshot_keeps_question_owner(self):
        self.write(self.phase_a_model())
        snap = self.repo / "snap.json"
        self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(snap))
        self.assertEqual(json.loads(snap.read_text(encoding="utf-8"))["open_questions"][0]["owner"], "Chief Risk Officer")

    def test_trace_nested_decisions_tables_and_duplicates(self):
        vision = self.VISION.replace(
            "- O2.1: what measure defines passing? Decides: Chief Risk Officer.",
            "- O2.1: what measure defines passing?\n  - Decides: Chief Risk Officer\n  - Why: the letter gives no threshold",
        ).replace("- **O1.1 85% completion by FY27** under G1.", "| **G1** | **O1.1** 85% completion by FY27 |")
        vision = vision.replace("- **D2 Regulatory review**", "- **D2 Regulatory review**\n- **D2 Duplicate**")
        self.write(self.phase_a_model())
        code, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision(vision)))
        self.assertEqual(result["open_decisions"], 1)
        self.assertEqual(result["unmatched_open_decisions"], [])
        self.assertNotIn({"label": "O1.1", "section": "objectives"}, result["missing_in_model"])
        self.assertNotIn("obj-complete", [u["element"] for u in result["unknown_citations"]])
        self.assertEqual(result["duplicate_labels"], ["D2"])
        self.assertEqual(code, 1)

    def test_trace_misfiled_citations_and_label_case(self):
        model = self.phase_a_model()
        model["motivation"]["elements"][4]["source"] = "Architecture Vision, Drivers, G1"  # goal-growth filed under Drivers
        model["motivation"]["elements"][1]["source"] = "Architecture Vision, Drivers, d1"  # lower-case label
        self.write(model)
        code, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision()))
        self.assertEqual([m["element"] for m in result["misfiled_citations"]], ["goal-growth"])
        self.assertEqual(result["unknown_citations"], [])
        self.assertNotIn({"label": "D1", "section": "drivers"}, result["missing_in_model"])

    def test_trace_reports_missing_sections_and_schema_errors(self):
        model = self.phase_a_model()
        model["motivation"]["elements"].append({"id": "Bad Id", "type": "Goal", "name": "x"})
        self.write(model)
        vision = self.VISION.replace("## Stakeholders", "## People")
        code, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision(vision)))
        self.assertEqual(code, 1)
        self.assertIn("stakeholders", result["sections_not_found"])
        self.assertTrue(result["schema_errors"])

    def test_diff_reports_owner_changes(self):
        self.write(self.phase_a_model())
        snap = self.repo / "snap.json"
        self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(snap))
        model = self.phase_a_model()
        model["motivation"]["open_questions"][0]["owner"] = "Chief Executive"
        self.write(model)
        _, result = self.run_cli("diff", "--repository", str(self.repo), "--since", str(snap))
        self.assertEqual(result["open_question_owner_changes"], [{"about": "obj-inspection", "question": "What measure defines passing?", "from": "Chief Risk Officer", "to": "Chief Executive"}])

    def test_schema_command_prints_the_shape(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = aea_model.main(["schema"])
        self.assertEqual(code, 0)
        self.assertIn("open_questions:", out.getvalue())
        self.assertIn("owner:", out.getvalue())

    def test_trace_reads_open_decisions_tables_and_flags_unreadable(self):
        table = "| Concerns | Question | Decides |"+"\n"+"|---|---|---|"+"\n"+"| O2.1 | What measure defines passing? | Chief Risk Officer |"
        vision = self.VISION.replace("- O2.1: what measure defines passing? Decides: Chief Risk Officer.", table)
        self.write(self.phase_a_model())
        code, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision(vision)))
        self.assertEqual((code, result["open_decisions"], result["open_decisions_unreadable"]), (0, 1, False), result)
        prose = self.VISION.replace("- O2.1: what measure defines passing? Decides: Chief Risk Officer.", "The CRO must say what passing means.")
        code, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision(prose)))
        self.assertEqual((code, result["open_decisions_unreadable"]), (1, True))

    def test_trace_allows_later_phases_to_derive_other_types(self):
        model = self.phase_a_model()
        model["business"] = {"layer": "business", "elements": [{"id": "ou-ceo-office", "type": "Organization Unit", "name": "CEO office", "source": "Architecture Vision, Stakeholders, S1"}]}
        self.write(model)
        _, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision()))
        self.assertEqual(result["misfiled_citations"], [])
        model["business"]["elements"][0]["source"] = "Architecture Vision, Goals, S1"
        self.write(model)
        _, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(self.write_vision()))
        self.assertEqual([m["element"] for m in result["misfiled_citations"]], ["ou-ceo-office"])

    def test_missing_model_folder_is_usage_error(self):
        code, _ = self.run_cli("check", "--repository", str(self.repo / "nowhere"))
        self.assertEqual(code, 2)


class ImportArchimateTest(unittest.TestCase):
    """`import-archimate`: Model Exchange XML merged into model/*.yaml, and the export -> import -> check round trip."""

    write = AeaModelTest.write
    run_cli = AeaModelTest.run_cli
    NS = aea_model.ARCHIMATE_NS
    XSI = aea_model.XSI_NS

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "a"
        self.repo.mkdir()
        self.write(self.rich_model())

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def rich_model():
        model = valid_model()
        cap = model["strategy"]["elements"][0]
        cap.update({"gap": "enhanced", "gap_note": "self-service", "cost_estimate": 1200000})
        cap["attributes"] = {"source": "attribute named like a reserved property", "owner": "Jane Doe", "tags": ["digital", "retail"], "critical": True}
        rel = model["business"]["relationships"][0]
        rel.update({"basis": "inferred", "attributes": {"criticality": "high"}})
        model["business"]["elements"][0]["attributes"] = {"readiness": "conditional"}  # a business field kept under `attributes`
        return model

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = aea_model.main(list(argv))
        text = out.getvalue() or err.getvalue()
        return code, (json.loads(text) if text.strip() else None)

    def export(self, repo=None) -> Path:
        repo = repo or self.repo
        code, result = self.run_cli("export", "--repository", str(repo), "--format", "archimate-xml")
        self.assertEqual(code, 0, result)
        return repo / "exports" / "archimate-model.xml"

    def import_xml(self, xml, *extra, repo=None):
        path = xml if isinstance(xml, Path) else Path(self.tmp.name) / "in.xml"
        if not isinstance(xml, Path):
            path.write_text(xml, encoding="utf-8")
        return self.cli("import-archimate", str(path), "--repository", str(repo or self.repo), *extra)

    def fresh_repo(self) -> Path:
        repo = Path(self.tmp.name) / "b"
        code, result = self.run_cli("init", "--repository", str(repo))
        self.assertEqual(code, 0, result)
        return repo

    def layers(self, repo=None) -> dict:
        return {p.stem: p.read_text(encoding="utf-8") for p in sorted(((repo or self.repo) / "model").glob("*.yaml"))}

    def element(self, eid, repo=None) -> dict:
        for p in ((repo or self.repo) / "model").glob("*.yaml"):
            for el in (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("elements") or []:
                if el["id"] == eid:
                    return el
        return None

    def exchange(self, elements="", relationships="", definitions="", ns=None) -> str:
        return (f'<?xml version="1.0" encoding="utf-8"?>\n<model xmlns="{ns or self.NS}" xmlns:xsi="{self.XSI}" identifier="id-m">'
                f"<name>m</name><elements>{elements}</elements><relationships>{relationships}</relationships>"
                f"<propertyDefinitions>{definitions}</propertyDefinitions></model>")

    # ------------------------------------------------------------ unit

    def test_cli_is_wired(self):
        code, result = self.import_xml(self.exchange(), "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["summary"]["elements_added"], 0)
        self.assertIs(aea_model.main.__globals__["run_import_archimate"], aea_model.run_import_archimate)

    def test_malformed_xml_is_an_input_error(self):
        code, result = self.import_xml("<model><elements>")
        self.assertEqual(code, 2)
        self.assertIn("malformed XML", result["error"])

    def test_wrong_root_or_namespace_is_an_input_error(self):
        code, result = self.import_xml(self.exchange(ns="http://example.com/not-archimate"))
        self.assertEqual(code, 2)
        self.assertIn("Model Exchange", result["error"])

    def test_doctype_is_refused(self):
        code, result = self.import_xml('<?xml version="1.0"?><!DOCTYPE model [<!ENTITY x "y">]>' + self.exchange()[self.exchange().index("<model"):])
        self.assertEqual(code, 2)
        self.assertIn("document type declaration", result["error"])

    def test_missing_required_attributes_are_listed(self):
        xml = self.exchange(
            elements='<element xsi:type="Goal"><name>No id</name></element><element identifier="id-x"><name>No type</name></element>',
            relationships='<relationship identifier="r1" xsi:type="Serving" target="id-cap-kyc"/><relationship source="id-cap-kyc" target="id-cap-kyc"/>')
        before = self.layers()
        code, result = self.import_xml(xml)
        self.assertEqual(code, 2)
        problems = "\n".join(result["problems"])
        self.assertIn("elements[0]: lacks the required `identifier` attribute", problems)
        self.assertIn("elements[1] (id-x): lacks the required `xsi:type` attribute", problems)
        self.assertIn("relationships[0] (r1): lacks the required `source` attribute", problems)
        self.assertIn("lacks the required `identifier` and `xsi:type` attributes", problems)
        self.assertEqual(before, self.layers())

    def test_unknown_property_definition_is_an_input_error(self):
        xml = self.exchange(elements=f'<element identifier="id-goal-new" xsi:type="Goal"><name>G</name><properties><property propertyDefinitionRef="nope"><value>v</value></property></properties></element>')
        code, result = self.import_xml(xml)
        self.assertEqual(code, 2)
        self.assertIn("'nope'", result["problems"][0])

    def test_type_mapped_from_archimate_when_togaf_entity_missing_or_invalid(self):
        defs = '<propertyDefinition identifier="p1" type="string"><name>togaf_entity</name></propertyDefinition>'
        xml = self.exchange(definitions=defs, elements=(
            '<element identifier="id-ou-risk" xsi:type="BusinessActor"><name>Risk</name></element>'
            '<element identifier="id-ou-audit" xsi:type="BusinessActor"><name>Audit</name><properties>'
            '<property propertyDefinitionRef="p1"><value>Goal</value></property></properties></element>'
            '<element identifier="id-actor-clerk" xsi:type="BusinessActor"><name>Clerk</name><properties>'
            '<property propertyDefinitionRef="p1"><value>Actor</value></property></properties></element>'))
        code, result = self.import_xml(xml)
        self.assertEqual(code, 0, result)
        self.assertEqual(self.element("ou-risk")["type"], "Organization Unit")  # first TOGAF® entity the pack maps to Business Actor
        self.assertEqual(self.element("ou-audit")["type"], "Organization Unit")  # Goal is not a Business Actor: mapped instead
        self.assertEqual(self.element("actor-clerk")["type"], "Actor")  # valid togaf_entity restored
        mapped = {m["element"]: m for m in result["types_mapped"]}
        self.assertEqual(set(mapped), {"id-ou-risk", "id-ou-audit"})
        self.assertEqual(mapped["id-ou-audit"]["togaf_entity"], "Goal")
        self.assertEqual(self.element("ou-risk")["source"], "ArchiMate® exchange import, in.xml")
        self.assertTrue(all(a["layer"] == "business" for a in result["added"]))

    def test_matched_by_type_and_name_and_relationships_by_name(self):
        xml = self.exchange(
            elements='<element identifier="id-9f1E" xsi:type="Capability"><name>identity verification</name><documentation>Checks who the customer is</documentation></element>',
            relationships='<relationship identifier="r1" xsi:type="Association" source="Group Operations" target="id-9f1E"><name>owns</name></relationship>'
                          '<relationship identifier="r2" xsi:type="Serving" source="id-9f1E" target="vs-acquire-apply"/>')
        code, result = self.import_xml(xml)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["duplicates"][0]["existing"], "cap-kyc")
        self.assertEqual(result["summary"]["elements_added"], 0)
        self.assertEqual(result["updated"][0]["changes"]["description"]["to"], "Checks who the customer is")
        self.assertEqual(result["relationships_skipped"][0]["reason"], "already in the model, unchanged")
        self.assertEqual(result["relationships_added"], [{"relationship": "cap-kyc -[serving]-> vs-acquire-apply", "layer": "strategy"}])

    def test_unsupported_types_are_skipped_with_their_relationships(self):
        xml = self.exchange(
            elements='<element identifier="j1" xsi:type="AndJunction"/>',
            relationships='<relationship identifier="r1" xsi:type="Flow" source="j1" target="id-proc-check-id"/>'
                          '<relationship identifier="r2" xsi:type="Association" source="r1" target="id-proc-check-id"/>')
        code, result = self.import_xml(xml)
        self.assertEqual(code, 0, result)
        self.assertEqual([s["element"] for s in result["skipped"]], ["j1"])
        self.assertEqual([s["relationship"] for s in result["relationships_skipped"]], ["r1", "r2"])

    def test_dangling_relationship_end_is_an_input_error(self):
        code, result = self.import_xml(self.exchange(relationships='<relationship identifier="r1" xsi:type="Flow" source="id-nowhere" target="id-cap-kyc"/>'))
        self.assertEqual(code, 2)
        self.assertIn("source 'id-nowhere'", result["problems"][0])

    def test_merged_model_failing_check_writes_nothing(self):
        before = self.layers()
        xml = self.exchange(relationships='<relationship identifier="r1" xsi:type="Assignment" source="id-drv-churn" target="id-proc-check-id"/>')
        code, result = self.import_xml(xml)
        self.assertEqual(code, 1)
        self.assertFalse(result["ok"])
        self.assertIn("nothing was written", result["reason"])
        self.assertIn("not-in-rule-pack", {f["rule"] for f in result["findings"]})
        self.assertEqual(before, self.layers())
        self.assertFalse((self.repo / "history").exists())

    def test_refuses_a_model_that_already_fails_check(self):
        model = self.rich_model()
        model["business"]["elements"][0]["type"] = "Nonsense"
        self.write(model)
        code, result = self.import_xml(self.exchange())
        self.assertEqual(code, 1)
        self.assertIn("before import-archimate", result["reason"])

    # ------------------------------------------------------------ round trip

    def test_round_trip_into_the_same_repository_changes_nothing(self):
        before = self.layers()
        code, result = self.import_xml(self.export())
        self.assertEqual(code, 0, result)
        self.assertEqual(result["summary"]["elements_unchanged"], 12)
        self.assertEqual((result["summary"]["elements_updated"], result["summary"]["relationships_updated"], result["summary"]["relationships_added"]), (0, 0, 0))
        self.assertEqual(result["changed_files"], [])
        self.assertIn("nothing to change", result["notice"])
        self.assertEqual(before, self.layers())
        self.assertFalse((self.repo / "history").exists())

    def test_round_trip_into_a_fresh_repository_restores_fields_and_attributes(self):
        xml = self.export()
        fresh = self.fresh_repo()
        code, result = self.import_xml(xml, repo=fresh)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["summary"]["elements_added"], 12)
        self.assertEqual(result["summary"]["relationships_added"], 13)
        self.assertTrue(result["check"]["ok"])
        cap = self.element("cap-onboarding", fresh)
        self.assertEqual((cap["type"], cap["source"], cap["gap"], cap["gap_note"], cap["cost_estimate"]),
                         ("Business Capability", "vision 2.1", "enhanced", "self-service", 1200000))
        self.assertEqual(cap["attributes"], {"source": "attribute named like a reserved property", "owner": "Jane Doe", "tags": "digital; retail", "critical": True})
        self.assertEqual(self.element("ou-retail", fresh)["readiness"], "conditional")
        rel = next(r for r in yaml.safe_load((fresh / "model" / "business.yaml").read_text(encoding="utf-8"))["relationships"] if r["source"] == "ou-retail" and r["target"] == "cap-onboarding")
        self.assertEqual((rel["label"], rel["basis"], rel["attributes"]), ("owns", "inferred", {"criticality": "high"}))
        code, check = self.run_cli("check", "--repository", str(fresh))
        self.assertEqual(code, 0, check["findings"])
        self.assertEqual(xml.read_bytes(), self.export(fresh).read_bytes())  # the import loses nothing the export carries
        import xml.etree.ElementTree as ET
        names = [d.findtext(f"{{{self.NS}}}name") for d in ET.parse(fresh / "exports" / "archimate-model.xml").getroot().iter(f"{{{self.NS}}}propertyDefinition")]
        self.assertEqual(len(names), len(set(names)))  # no duplicate property definitions
        self.assertIn("attributes.source", names)

    def test_round_trip_dry_run_writes_nothing(self):
        xml = self.export()
        text = xml.read_text(encoding="utf-8").replace("<value xml:lang=\"en\">enhanced</value>", "<value xml:lang=\"en\">new</value>").replace("Jane Doe", "Sam Roe")
        before = self.layers()
        code, result = self.import_xml(text, "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertTrue(result["dry_run"])
        changes = result["updated"][0]["changes"]
        self.assertEqual(result["updated"][0]["id"], "cap-onboarding")
        self.assertEqual(changes["gap"], {"from": "enhanced", "to": "new"})
        self.assertEqual(changes["attributes.owner"], {"from": "Jane Doe", "to": "Sam Roe"})
        self.assertNotIn("attributes.tags", changes)  # a list exported as "a; b" is the model's own value
        self.assertEqual(result["changed_files"], ["model/strategy.yaml"])
        self.assertIn("+      owner: Sam Roe", result["preview"]["model/strategy.yaml"])
        self.assertEqual(result["check"], {"ok": True, "error": 0, "warning": 0, "info": 0})
        self.assertEqual(before, self.layers())
        self.assertFalse((self.repo / "history").exists())

    def test_round_trip_apply_archives_then_writes_and_checks(self):
        xml = self.export().read_text(encoding="utf-8")
        defs_end = xml.index("</propertyDefinitions>")
        xml = (xml[:defs_end] + '<propertyDefinition identifier="pd-x-lifecycle" type="string"><name>lifecycle</name></propertyDefinition>' + xml[defs_end:])
        xml = xml.replace("http://www.opengroup.org/xsd/archimate/3.0/", "http://www.opengroup.org/xsd/archimate/3.1/")
        xml = xml.replace("</elements>", '<element identifier="id-app-crm" xsi:type="ApplicationComponent"><name>CRM</name><properties>'
                                         '<property propertyDefinitionRef="pd-togaf-entity"><value>Physical Application Component</value></property>'
                                         '<property propertyDefinitionRef="pd-x-lifecycle"><value>retiring</value></property></properties></element></elements>')
        xml = xml.replace("</relationships>", '<relationship identifier="r-new" xsi:type="Realization" source="id-app-crm" target="id-cap-kyc">'
                                              '<properties><property propertyDefinitionRef="pd-x-lifecycle"><value>2027</value></property></properties></relationship></relationships>')
        before = (self.repo / "model" / "strategy.yaml").read_text(encoding="utf-8")
        code, result = self.import_xml(xml)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["namespace"], "http://www.opengroup.org/xsd/archimate/3.1/")
        self.assertEqual(result["added"], [{"id": "app-crm", "type": "Physical Application Component", "name": "CRM", "layer": "application"}])
        snapshot = Path(result["snapshot"])
        self.assertTrue(snapshot.name.startswith("pre-import-archimate-"))
        self.assertEqual((snapshot / "model" / "strategy.yaml").read_text(encoding="utf-8"), before)
        self.assertFalse((snapshot / "model" / "application.yaml").exists())
        self.assertEqual(self.element("app-crm")["attributes"], {"lifecycle": "retiring"})
        rels = yaml.safe_load((self.repo / "model" / "application.yaml").read_text(encoding="utf-8"))["relationships"]
        self.assertEqual(rels, [{"source": "app-crm", "type": "realization", "target": "cap-kyc", "attributes": {"lifecycle": 2027}}])
        code, check = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, check["findings"])


# ---------------------------------------------------------------- open / active change requests in the guardrails pack


def change_request_model():
    """The valid model with four Phase H change requests: CR1 raised and CR4 deferred (both open), CR2 implemented and CR3
    rejected (both closed, in upper case to prove the match ignores case)."""
    model = valid_model()
    cm = "Change Management, Change requests"
    model["motivation"]["elements"] += [
        {"id": "req-cr-open", "type": "Requirement", "name": "Add sanctions screening", "source": f"{cm}, CR1", "attributes": {"status": "raised", "kind": "incremental"}},
        {"id": "req-cr-done", "type": "Requirement", "name": "Retire paper forms", "source": f"{cm}, CR2", "attributes": {"status": "Implemented"}},
        {"id": "req-cr-no", "type": "Requirement", "name": "Rebuild everything", "source": f"{cm}, CR3", "attributes": {"status": "REJECTED"}},
        {"id": "req-cr-later", "type": "Requirement", "name": "Second identity provider", "source": f"{cm}, CR4",
         "attributes": {"status": "deferred", "applies_to": ["cap-onboarding"]}},
    ]
    model["motivation"]["relationships"] += [
        {"source": "req-cr-open", "type": "association", "target": "drv-churn", "label": "driven by"},
        {"source": "req-cr-open", "type": "association", "target": "cap-kyc", "label": "applies to"},
        {"source": "req-cr-done", "type": "association", "target": "cap-kyc", "label": "applies to"},
        {"source": "req-cr-no", "type": "association", "target": "cap-kyc", "label": "applies to"},
    ]
    return model


class ChangeRequestGuardrailsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)

    write = AeaModelTest.write

    def loaded(self, model):
        self.write(model)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertFalse([f for f in findings if f["severity"] == "error"], findings)
        return pack, loaded

    def test_change_requests_read_status_kind_and_links(self):
        _, model = self.loaded(change_request_model())
        crs = {c["id"]: c for c in aea_model.change_requests(model)}
        self.assertEqual(list(crs), ["req-cr-open", "req-cr-done", "req-cr-no", "req-cr-later"])  # in CR order
        self.assertEqual((crs["req-cr-open"]["ref"], crs["req-cr-open"]["status"], crs["req-cr-open"]["kind"]), ("CR1", "raised", "incremental"))
        self.assertEqual(crs["req-cr-open"]["drivers"], ["drv-churn"])
        self.assertEqual(crs["req-cr-open"]["applies_to"], ["cap-kyc"])
        self.assertEqual(crs["req-cr-later"]["applies_to"], ["cap-onboarding"])  # from the attribute
        self.assertEqual({e: c["open"] for e, c in crs.items()}, {"req-cr-open": True, "req-cr-done": False, "req-cr-no": False, "req-cr-later": True})
        self.assertEqual([c["id"] for c in aea_model.change_requests(model, open_only=True)], ["req-cr-open", "req-cr-later"])

    def test_cr_label_in_source_marks_a_change_request(self):
        self.assertTrue(aea_model.is_change_request({"source": "Implementation Governance, Change requests, CR7"}))
        self.assertTrue(aea_model.is_change_request({"source": "Change Management, Change requests"}))
        self.assertFalse(aea_model.is_change_request({"source": "Change Management, Change requirements, HR1"}))
        self.assertFalse(aea_model.is_change_request({"source": "vision 2.1"}))

    def test_guardrails_markdown_lists_only_open_change_requests(self):
        pack, model = self.loaded(change_request_model())
        g = aea_model.guardrails(model, pack)
        self.assertEqual([c["id"] for c in g["change_requests"]], ["req-cr-open", "req-cr-later"])
        text = aea_model.guardrails_markdown(model, g, "ba", "test model")
        section = text.split("## Open / active change requests", 1)[1].split("\n## ", 1)[0]
        self.assertIn("| CR1 | Add sanctions screening `req-cr-open` | incremental | raised | Customer churn `drv-churn` |  | Identity Verification `cap-kyc` |", section)
        self.assertIn("| CR4 | Second identity provider `req-cr-later` |  | deferred |", section)
        for closed in ("req-cr-done", "req-cr-no"):
            self.assertNotIn(closed, text)
        self.assertLess(text.index("## Open / active change requests"), text.index("## Boundary"))
        self.assertIn("change_requests: [req-cr-open, req-cr-later]", text.split("## Guardrail manifest", 1)[1])

    def test_guardrails_markdown_has_no_section_without_open_change_requests(self):
        model = change_request_model()
        model["motivation"]["elements"] = [e for e in model["motivation"]["elements"] if e["id"] not in ("req-cr-open", "req-cr-later")]
        model["motivation"]["relationships"] = [r for r in model["motivation"]["relationships"] if r["source"] != "req-cr-open"]
        pack, loaded = self.loaded(model)
        g = aea_model.guardrails(loaded, pack)
        self.assertEqual(g["change_requests"], [])
        text = aea_model.guardrails_markdown(loaded, g, "pm", "test model")
        self.assertNotIn("## Open / active change requests", text)
        self.assertNotIn("change_requests:", text.split("## Guardrail manifest", 1)[1])  # the manifest stays as it was (the return receipt block shows the key)


if __name__ == "__main__":
    unittest.main()

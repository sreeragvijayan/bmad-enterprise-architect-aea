# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v1.1 Milestone 1, the pilot's engine fixes: `init`, the stale rule pack name, Phase A `VS` labels,
prior-phase warnings in `check --phase`, roadmap Plateau placement, and `attributes` on elements and relationships
in views and the ArchiMate export.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import copy
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_model_phase_ef import MP, phase_ef_model  # noqa: E402

aea_model = base.aea_model
PACK = Path(aea_model.DEFAULT_RULE_PACK)
NS = {"a": aea_model.ARCHIMATE_NS}
AV = "Architecture Vision"


class RepoTest(unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)  # per call, so a test that runs setUp() again leaks no directory
        self.root = Path(self.tmp.name)
        self.repo = self.root / "architecture"
        self.repo.mkdir()

    def check(self, phase=None, *extra):
        return self.run_cli("check", "--repository", str(self.repo), *(("--phase", phase) if phase else ()), *extra)

    def render(self):
        code, result = self.run_cli("render", "--repository", str(self.repo))
        self.assertEqual(code, 0, result)
        return self.repo / "views"

    def export(self):
        out = self.root / "model.xml"
        code, result = self.run_cli("export", "--format", "archimate-xml", "--repository", str(self.repo), "--out", str(out))
        self.assertEqual(code, 0, result)
        return out


# ---------------------------------------------------------------- init


class InitTest(RepoTest):
    def init(self, *extra):
        return self.run_cli("init", "--repository", str(self.repo), *extra)

    def test_scaffolds_every_layer_and_folder(self):
        code, result = self.init()
        self.assertEqual(code, 0, result)
        pack = aea_model.load_pack(None)
        self.assertEqual(sorted(Path(p).stem for p in result["created"]), sorted(pack.layers))
        self.assertEqual(result["kept"], [])
        for folder in ("model", "views", "docs"):
            self.assertTrue((self.repo / folder).is_dir(), folder)
        for layer in pack.layers:
            data = yaml.safe_load((self.repo / "model" / f"{layer}.yaml").read_text(encoding="utf-8"))
            self.assertEqual(data, {"layer": layer, "elements": [], "relationships": [], "open_questions": []})
        self.assertIn("# Written by phases preliminary, a, b, c, d, ef, g, h of the rule pack.", (self.repo / "model" / "motivation.yaml").read_text(encoding="utf-8"))
        self.assertIn("# Written by phase c of the rule pack.", (self.repo / "model" / "application.yaml").read_text(encoding="utf-8"))
        self.assertNotIn(b"\r\n", (self.repo / "model" / "motivation.yaml").read_bytes())

    def test_scaffold_checks_clean_in_every_phase(self):
        self.init()
        code, result = self.check()
        self.assertEqual((code, result["findings"]), (0, []))
        for phase in aea_model.load_pack(None).phases:
            code, result = self.check(phase)
            self.assertEqual((code, result["findings"], result["prior_phase_findings"]), (0, [], []), phase)

    def test_scaffold_renders_and_exports(self):
        self.init()
        views = self.render()
        self.assertIn("No capabilities modelled yet.", (views / "capability-map.md").read_text(encoding="utf-8"))
        self.assertFalse((views / "attributes.md").exists())
        ET.parse(self.export())

    def test_never_overwrites_a_model_file(self):
        (self.repo / "model").mkdir()
        mine = "layer: strategy\nelements:\n  - {id: cap-x, type: Business Capability, name: X, source: assumption}\n"
        (self.repo / "model" / "strategy.yaml").write_text(mine, encoding="utf-8")
        code, result = self.init()
        self.assertEqual(code, 0)
        self.assertEqual([Path(p).name for p in result["kept"]], ["strategy.yaml"])
        self.assertEqual((self.repo / "model" / "strategy.yaml").read_text(encoding="utf-8"), mine)
        code, again = self.init()
        self.assertEqual((code, again["created"]), (0, []))

    def test_layers_narrows_the_scaffold(self):
        code, result = self.init("--layers", "motivation, strategy")
        self.assertEqual(code, 0)
        self.assertEqual(sorted(Path(p).name for p in result["created"]), ["motivation.yaml", "strategy.yaml"])

    def test_unknown_layer_and_file_repository_are_usage_errors(self):
        code, _ = self.init("--layers", "motivation,nonsense")
        self.assertEqual(code, 2)
        self.assertFalse((self.repo / "model").exists())
        target = self.root / "a-file"
        target.write_text("x", encoding="utf-8")
        self.assertEqual(self.run_cli("init", "--repository", str(target))[0], 2)


# ---------------------------------------------------------------- rule pack alignment


class RulePackAlignmentTest(RepoTest):
    def setUp(self):
        super().setUp()
        self.write(base.valid_model())
        self.legacy = self.root / "pack" / aea_model.LEGACY_RULE_PACK_NAME
        self.legacy.parent.mkdir()

    def legacy_pack(self):
        data = yaml.safe_load(PACK.read_text(encoding="utf-8"))
        data["elements"][0]["citation"] = "TOGAF 10, Content Metamodel"  # the v0.1 key the engine rejects
        self.legacy.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def test_default_pack_loads_cleanly(self):
        pack = aea_model.load_pack(None)
        self.assertEqual((pack.path, pack.notice), (PACK, None))
        self.assertEqual(PACK.name, "aea-rules.yaml")
        self.assertEqual(list(pack.phases), ["preliminary", "a", "b", "c", "d", "ef", "g", "h"])
        code, result = self.run_cli("rules")
        self.assertEqual((code, result["rule_pack"]), (0, str(PACK)))
        code, result = self.check("b")
        self.assertEqual(code, 0, result["findings"])
        self.assertNotIn("notice", result)

    def test_stale_legacy_pack_falls_back_to_the_sibling(self):
        self.legacy_pack()
        sibling = self.legacy.with_name("aea-rules.yaml")
        shutil.copy(PACK, sibling)
        code, result = self.check("b", "--rule-pack", str(self.legacy))
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["rule_pack"], str(sibling))
        self.assertIn("citation", result["notice"])
        self.assertIn("modules.aea.rule_pack", result["notice"])

    def test_missing_legacy_pack_falls_back_to_the_default(self):
        code, result = self.check("b", "--rule-pack", str(self.legacy))
        self.assertEqual((code, result["rule_pack"]), (0, str(PACK)))
        self.assertIn("not found", result["notice"])
        code, result = self.run_cli("rules", "--rule-pack", str(self.legacy))
        self.assertEqual((code, result["rule_pack"]), (0, str(PACK)))

    def test_migrated_pack_under_the_old_name_is_used(self):
        shutil.copy(PACK, self.legacy)
        code, result = self.check("b", "--rule-pack", str(self.legacy))
        self.assertEqual((code, result["rule_pack"]), (0, str(self.legacy)))
        self.assertNotIn("notice", result)

    def test_other_broken_packs_still_refuse(self):
        broken = self.root / "pack" / "my-rules.yaml"
        self.legacy_pack()
        shutil.copy(self.legacy, broken)
        code, _ = self.check("b", "--rule-pack", str(broken))
        self.assertEqual(code, 2)


# ---------------------------------------------------------------- Phase A value stream labels


def vision_cited_model():
    """valid_model with every element citing a vision label; value streams cite VS labels."""
    model = base.valid_model()
    labels = {"cap-onboarding": ("Capabilities in scope", "CAP1"), "cap-kyc": ("Capabilities in scope", "CAP2"),
              "vs-acquire": ("Value streams", "VS1"), "vs-acquire-apply": ("Value streams", "VS1.1"),
              "vs-acquire-verify": ("Value streams", "VS1.2"), "drv-churn": ("Drivers", "D1"),
              "goal-growth": ("Goals", "G1"), "obj-faster": ("Objectives", "O1.1")}
    for layer in model.values():
        for el in layer["elements"]:
            if el["id"] in labels:
                el["source"] = f"{AV}, {labels[el['id']][0]}, {labels[el['id']][1]}"
    model["business"]["open_questions"][0]["owner"] = "Chief Operating Officer"
    return model


VISION = """# Vision

## Stakeholders
- **S1** Sponsor.
## Drivers
- **D1** Churn.
## Goals
- **G1** Grow.
## Objectives
- **O1.1** Onboard in a day.
## Constraints
- **C1** Budget.
## Capabilities in scope
- **CAP1** Customer Onboarding.
- **CAP2** Identity Verification.
## Value stream (handover to Phase B)
- **VS1** Acquire Customer.
  - **VS1.1** Apply.
  - **VS1.2** Verify.
## Open decisions
- CAP2: Is KYC owned centrally? (Chief Operating Officer)
"""


class ValueStreamLabelTest(RepoTest):
    def setUp(self):
        super().setUp()
        self.write(vision_cited_model())

    def source_errors(self, result):
        return [f["element"] for f in result["findings"] if f["rule"] == "source-traced"]

    def test_phase_a_accepts_vs_citations(self):
        _, result = self.check("a")
        self.assertEqual(self.source_errors(result), [])

    def test_phase_a_still_rejects_unknown_labels(self):
        model = vision_cited_model()
        model["strategy"]["elements"][2]["source"] = f"{AV}, Value streams, XY1"
        self.write(model)
        _, result = self.check("a")
        self.assertEqual(self.source_errors(result), ["vs-acquire"])

    def test_trace_reads_the_value_stream_section(self):
        vision = self.root / "vision.md"
        vision.write_text(VISION, encoding="utf-8")
        code, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(vision))
        self.assertEqual((result["unknown_citations"], result["misfiled_citations"], result["missing_in_model"]), ([], [], [{"label": "S1", "section": "stakeholders"}, {"label": "C1", "section": "constraints"}]))
        self.assertEqual(result["vision_labels"], 10)
        self.assertNotIn("value streams", result["sections_not_found"])

    def test_value_stream_section_is_optional_and_typed(self):
        vision = self.root / "vision.md"
        vision.write_text(VISION.split("## Value stream")[0] + "## Open decisions\n- CAP2: owner?\n", encoding="utf-8")
        _, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(vision))
        self.assertNotIn("value streams", result["sections_not_found"])
        self.assertEqual(sorted(u["element"] for u in result["unknown_citations"]), ["vs-acquire", "vs-acquire-apply", "vs-acquire-verify"])
        vision.write_text(VISION, encoding="utf-8")
        model = vision_cited_model()
        model["strategy"]["elements"][0]["source"] = f"{AV}, Value streams, VS1"  # a capability citing a value stream label
        self.write(model)
        _, result = self.run_cli("trace", "--repository", str(self.repo), "--vision", str(vision))
        self.assertEqual([m["element"] for m in result["misfiled_citations"]], ["cap-onboarding"])


# ---------------------------------------------------------------- prior-phase warnings


class PriorPhaseRollUpTest(RepoTest):
    def setUp(self):
        super().setUp()
        model = phase_ef_model()
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if not (r["target"] == "cap-kyc" and r.get("label") == "owns")]
        self.write(model)  # cap-kyc has no owner; the open question about it makes that a Phase B `owner-pending` warning

    def test_later_phase_rolls_up_earlier_warnings(self):
        _, own = self.check("b")
        self.assertIn(("owner-pending", "cap-kyc"), {(f["rule"], f.get("element")) for f in own["findings"]})
        self.assertEqual([f for f in own["prior_phase_findings"] if f["rule"] == "owner-pending"], [])  # never doubled up
        _, later = self.check("ef")
        self.assertNotIn("owner-pending", {f["rule"] for f in later["findings"]})
        rolled = [f for f in later["prior_phase_findings"] if f["rule"] == "owner-pending"]
        self.assertEqual([(f["phase"], f["element"], f["severity"]) for f in rolled], [("b", "cap-kyc", "warning")])
        self.assertEqual(later["counts"]["prior_phase_warnings"], len(later["prior_phase_findings"]))
        self.assertTrue(all(f["severity"] == "warning" for f in later["prior_phase_findings"]))

    def test_roll_up_does_not_change_the_result(self):
        model = phase_ef_model()
        self.write(model)
        code_before, before = self.check("ef")
        self.setUp()
        code_after, after = self.check("ef")
        self.assertEqual((code_before, before["counts"]["error"]), (code_after, after["counts"]["error"]))
        self.assertGreater(after["counts"]["prior_phase_warnings"], before["counts"]["prior_phase_warnings"])

    def test_report_lists_earlier_warnings(self):
        report = self.repo / "views" / "check-report.md"
        self.check("ef", "--report", str(report))
        text = report.read_text(encoding="utf-8")
        self.assertIn("## Open warnings from earlier phases", text)
        self.assertIn("| b | owner-pending | `cap-kyc` |", text)
        self.assertIn("open warnings from earlier phases", text.splitlines()[5])

    def test_no_phase_no_roll_up(self):
        _, result = self.check()
        self.assertEqual((result["prior_phase_findings"], result["counts"]["prior_phase_warnings"]), ([], 0))


# ---------------------------------------------------------------- roadmap placement


class RoadmapPlacementTest(RepoTest):
    def impl(self, model):
        return model["implementation"]

    def placed(self, model):
        self.write(model)
        pack, m, _ = aea_model.load(str(self.repo), None)
        return aea_model.work_package_plateaus(m, pack, aea_model.plateau_sequence(m, pack))

    def with_transition(self, model):
        """Baseline -> Transition -> Target."""
        self.impl(model)["elements"].append({"id": "pl-transition", "type": "Plateau", "name": "Transition", "order": 2, "source": f"{MP}, Plateaus, PL3"})
        for el in self.impl(model)["elements"]:
            if el["id"] == "pl-target":
                el["order"] = 3
        rels = self.impl(model)["relationships"]
        rels.remove({"source": "pl-baseline", "type": "triggering", "target": "pl-target"})
        rels += [{"source": "pl-baseline", "type": "triggering", "target": "pl-transition"},
                 {"source": "pl-transition", "type": "triggering", "target": "pl-target"}]
        return model

    def test_enhanced_element_in_the_baseline_is_not_towards_baseline(self):
        """The pilot's bug: an enhanced element sits in the baseline too, which pulled its Work Package there."""
        model = phase_ef_model()
        self.impl(model)["relationships"] += [{"source": "pl-baseline", "type": "aggregation", "target": "cap-kyc"},
                                              {"source": "dlv-kyc", "type": "realization", "target": "cap-kyc"}]
        self.assertEqual(self.placed(model), {"wp-platform": "pl-target", "wp-kyc": "pl-target"})
        roadmap = (self.render() / "roadmap.md").read_text(encoding="utf-8")
        self.assertNotIn("Towards Baseline", roadmap)
        self.assertIn("### Towards Target `pl-target`", roadmap)

    def test_enhanced_only_in_the_baseline_is_not_placed(self):
        """An enhanced element the plan forgot to put in any later Plateau: honestly unplaced, not towards the baseline."""
        model = phase_ef_model()
        drop = ({"source": "pl-target", "type": "aggregation", "target": "cap-kyc"}, {"source": "dlv-kyc", "type": "realization", "target": "app-kyc"})
        self.impl(model)["relationships"] = [r for r in self.impl(model)["relationships"] if r not in drop]
        self.impl(model)["relationships"] += [{"source": "pl-baseline", "type": "aggregation", "target": "cap-kyc"},
                                              {"source": "dlv-kyc", "type": "realization", "target": "cap-kyc"}]
        self.assertIsNone(self.placed(model)["wp-kyc"])

    def test_eliminated_element_lands_where_it_is_gone(self):
        model = phase_ef_model()
        self.impl(model)["relationships"] = [r for r in self.impl(model)["relationships"] if r != {"source": "dlv-kyc", "type": "realization", "target": "app-kyc"}]
        self.impl(model)["relationships"].append({"source": "dlv-kyc", "type": "realization", "target": "proc-check-id"})  # held by the baseline only
        self.assertEqual(self.placed(model)["wp-kyc"], "pl-target")
        model = self.with_transition(model)
        self.impl(model)["relationships"].append({"source": "pl-transition", "type": "aggregation", "target": "proc-check-id"})
        self.assertEqual(self.placed(model)["wp-kyc"], "pl-target")  # still held in the transition, gone in the target

    def test_carried_forward_element_does_not_pull_earlier(self):
        model = self.with_transition(phase_ef_model())
        self.impl(model)["relationships"] += [{"source": "pl-transition", "type": "aggregation", "target": "tsvc-hosting"},
                                              {"source": "dlv-kyc", "type": "realization", "target": "tsvc-hosting"}]
        placed = self.placed(model)
        self.assertEqual((placed["wp-platform"], placed["wp-kyc"]), ("pl-transition", "pl-target"))

    def test_direct_deliverable_realization_of_a_plateau_wins(self):
        model = self.with_transition(phase_ef_model())
        self.impl(model)["relationships"].append({"source": "dlv-kyc", "type": "realization", "target": "pl-transition"})
        self.assertEqual(self.placed(model)["wp-kyc"], "pl-transition")

    def test_single_plateau_is_not_a_baseline(self):
        model = phase_ef_model()
        self.impl(model)["elements"] = [e for e in self.impl(model)["elements"] if e["id"] not in ("pl-baseline", "gap-kyc")]
        self.impl(model)["relationships"] = [r for r in self.impl(model)["relationships"] if "pl-baseline" not in (r["source"], r["target"]) and "gap-kyc" not in (r["source"], r["target"])]
        self.assertEqual(self.placed(model), {"wp-platform": "pl-target", "wp-kyc": "pl-target"})

    def test_first_plateau_holding_new_elements_is_not_a_baseline(self):
        model = phase_ef_model()
        self.impl(model)["relationships"].append({"source": "pl-baseline", "type": "aggregation", "target": "tsvc-hosting"})  # a `new` element
        self.assertEqual(self.placed(model)["wp-platform"], "pl-baseline")


# ---------------------------------------------------------------- attributes


def attributed_model():
    model = base.valid_model()
    strategy = model["strategy"]
    strategy["elements"][0]["attributes"] = {"baseline_maturity": 2, "target_maturity": 4, "l2_candidates": ["Application capture", "Account setup"]}
    strategy["elements"][3]["attributes"] = {"stakeholders": ["Applicant"], "value_items": ["Completed application"]}
    for rel in strategy["relationships"]:
        if rel["type"] == "flow":
            rel["label"] = "application submitted"
            rel["attributes"] = {"key": "application_id", "latency_budget_ms": 500, "contract": ["asyncapi/application.yaml", "v2"],
                                 "ordered": True, "hops": {"edge": 300, "core": 200}, "source": "Stage 4, D4", "empty": ""}
    model["business"]["elements"][0]["attributes"] = {"owner": "Head of Retail", "a b": 1, "a-b": 2}
    return model


class AttributesTest(RepoTest):
    def setUp(self):
        super().setUp()
        self.write(attributed_model())

    def test_attributed_model_checks_clean(self):
        code, result = self.check("b")
        self.assertEqual(code, 0, result["findings"])

    def test_attributes_must_be_mappings(self):
        model = attributed_model()
        model["strategy"]["elements"][1]["attributes"] = ["not", "a", "map"]
        model["strategy"]["relationships"][0]["attributes"] = "fast"
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 1)
        errors = [f["message"] for f in result["findings"] if f["rule"] == "schema"]
        self.assertEqual(len([m for m in errors if "`attributes` must be a mapping" in m]), 2, errors)

    def test_export_writes_attributes_as_properties(self):
        out = self.export()
        root = ET.parse(out).getroot()
        definitions = {d.get("identifier"): d.find("a:name", NS).text for d in root.findall("a:propertyDefinitions/a:propertyDefinition", NS)}
        values = lambda node: {definitions[p.get("propertyDefinitionRef")]: p.find("a:value", NS).text for p in node.findall("a:properties/a:property", NS)}
        cap = root.find("a:elements/a:element[@identifier='id-cap-onboarding']", NS)
        self.assertEqual(values(cap)["l2_candidates"], "Application capture; Account setup")
        self.assertEqual((values(cap)["baseline_maturity"], values(cap)["target_maturity"]), ("2", "4"))
        self.assertEqual(values(cap)["togaf_entity"], "Business Capability")  # the built-in properties stay
        flow = next(r for r in root.findall("a:relationships/a:relationship", NS) if r.get(f"{{{aea_model.XSI_NS}}}type") == "Flow")
        props = values(flow)
        self.assertEqual(props["key"], "application_id")
        self.assertEqual(props["latency_budget_ms"], "500")
        self.assertEqual(props["contract"], "asyncapi/application.yaml; v2")
        self.assertEqual(props["ordered"], "true")
        self.assertEqual(props["hops"], '{"edge": 300, "core": 200}')
        self.assertEqual(props["attributes.source"], "Stage 4, D4")  # never confused with the built-in `source`
        self.assertNotIn("empty", props)
        ids = [i for i, n in definitions.items() if n in ("a b", "a-b")]
        self.assertEqual(len(set(ids)), 2)  # same kebab-case, still two definitions
        self.assertEqual(len(definitions), len(set(definitions.values())))

    def test_export_is_deterministic(self):
        first = self.export().read_bytes()
        self.assertEqual(self.export().read_bytes(), first)

    def test_capability_map_shows_maturity_and_candidates(self):
        text = (self.render() / "capability-map.md").read_text(encoding="utf-8")
        self.assertIn("**Customer Onboarding** `cap-onboarding` (owner: Retail Banking; realized by: Open Account; maturity: 2 → 4; l2_candidates: Application capture, Account setup)", text)
        self.assertIn("**Identity Verification** `cap-kyc` (owner: Group Operations)", text)

    def test_value_stream_stage_attributes_column(self):
        text = (self.render() / "value-streams.md").read_text(encoding="utf-8")
        self.assertIn("| # | Stage | Enabling capabilities | Stage attributes |", text)
        self.assertIn("| 1 | Apply `vs-acquire-apply` | Customer Onboarding | stakeholders: Applicant; value_items: Completed application |", text)
        self.assertIn("| 2 | Verify `vs-acquire-verify` | Identity Verification |  |", text)
        self.write(base.valid_model())
        self.assertIn("| # | Stage | Enabling capabilities |\n", (self.render() / "value-streams.md").read_text(encoding="utf-8"))

    def test_attributes_view_lists_elements_and_relationships(self):
        text = (self.render() / "attributes.md").read_text(encoding="utf-8")
        self.assertIn("### Business Capability", text)
        self.assertIn("| Customer Onboarding `cap-onboarding` | l2_candidates | Application capture, Account setup |", text)
        self.assertIn("## Relationships", text)
        self.assertIn("| Apply `vs-acquire-apply` -[flow: application submitted]-> Verify `vs-acquire-verify` | latency_budget_ms | 500 |", text)
        self.assertIn("| Retail Banking `ou-retail` | owner | Head of Retail |", text)
        self.write(base.valid_model())
        self.assertIn("| Onboard in one day `obj-faster` | measures | 90% within 24h |", (self.render() / "attributes.md").read_text(encoding="utf-8"))

    def test_no_attributes_view_without_attributes(self):
        model = base.valid_model()
        del model["motivation"]["elements"][2]["attributes"]
        self.write(model)
        self.assertFalse((self.render() / "attributes.md").exists())

    def test_pack_views_take_attribute_columns(self):
        data = yaml.safe_load(PACK.read_text(encoding="utf-8"))
        data["views"].append({"file": "capability-maturity.md", "kind": "catalog", "title": "Capability maturity", "rows": ["Capability"],
                              "columns": [{"heading": "Capability", "field": "name"}, {"heading": "Target", "attribute": "target_maturity"},
                                          {"heading": "All", "field": "attributes"}]})
        pack = self.root / "custom-rules.yaml"
        pack.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        code, result = self.run_cli("render", "--repository", str(self.repo), "--rule-pack", str(pack))
        self.assertEqual(code, 0, result)
        text = (self.repo / "views" / "capability-maturity.md").read_text(encoding="utf-8")
        self.assertIn("| Customer Onboarding `cap-onboarding` | 4 | maturity: 2 → 4; l2_candidates: Application capture, Account setup |", text)
        self.assertIn("| Identity Verification `cap-kyc` |  |  |", text)
        bad = copy.deepcopy(data)
        bad["views"][-1]["columns"][1]["attribute"] = ""
        pack.write_text(yaml.safe_dump(bad, sort_keys=False), encoding="utf-8")
        self.assertEqual(self.run_cli("render", "--repository", str(self.repo), "--rule-pack", str(pack))[0], 2)

    def test_attributes_md_is_a_reserved_view_name(self):
        self.assertIn("attributes.md", aea_model.BUILT_IN_VIEWS)


if __name__ == "__main__":
    unittest.main()

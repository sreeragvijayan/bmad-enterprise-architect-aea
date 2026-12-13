# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v0.4 Preliminary Phase: rule pack 0.6.0, principles-only phase, source widening, checks, diff, view and export.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import copy
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
PACK = Path(aea_model.DEFAULT_RULE_PACK)
ROOT = Path(__file__).resolve().parents[3]
AP = "Architecture Principles"
NS = {"a": aea_model.ARCHIMATE_NS}
XSI_TYPE = f"{{{aea_model.XSI_NS}}}type"


def preliminary_model():
    """Principles only, as the Preliminary Phase writes them before any vision exists."""
    return {
        "motivation": {
            "layer": "motivation",
            "elements": [
                {"id": "pr-data-asset", "type": "Principle", "name": "Data is an asset", "description": "Enterprise data is managed as a shared asset with a named owner.", "source": f"{AP}, Data principles, PR1"},
                {"id": "pr-reuse", "type": "Principle", "name": "Reuse before buy before build", "description": "A new need is met by an existing capability first.", "source": f"{AP}, Application principles, PR2"},
                {"id": "pr-reuse-platforms", "type": "Principle", "name": "Shared platforms first", "description": "Applications run on the shared platforms unless a dispensation says otherwise.", "source": f"{AP}, Technology principles, PR3"},
                {"id": "pr-model-first", "type": "Principle", "name": "Decisions live in the model", "description": "Every architecture decision is recorded in the enterprise model.", "source": f"{AP}, Architecture practice principles, PR4", "attributes": {"principle_scope": "architecture"}},
            ],
            "relationships": [
                {"source": "pr-reuse-platforms", "type": "specialization", "target": "pr-reuse"},
            ],
            "open_questions": [{"about": "model", "question": "Who may grant a dispensation from a principle?", "owner": "Architecture Board chair"}],
        },
    }


def with_phase_a(model):
    """Phase A's model with the Preliminary principles added to its motivation layer."""
    a = base.AeaModelTest.phase_a_model(None)
    a["motivation"]["elements"] += model["motivation"]["elements"]
    a["motivation"]["relationships"] += model["motivation"]["relationships"]
    a["motivation"]["relationships"].append({"source": "pr-data-asset", "type": "realization", "target": "goal-compliant"})
    a["motivation"]["open_questions"] += model["motivation"]["open_questions"]
    return a


class RulePackV06Test(unittest.TestCase):
    def setUp(self):
        self.data = yaml.safe_load(PACK.read_text(encoding="utf-8"))
        self.pack = aea_model.RulePack(self.data, PACK)

    def test_pack_is_060_with_nothing_unverified(self):
        self.assertEqual(self.data["version"], base.PACK_VERSION)
        statuses = [e["status"] for _, e in self.pack.entries()]
        self.assertEqual((len(statuses), statuses.count("unverified"), statuses.count("verified"), statuses.count("house-rule")), (sum(base.PACK_STATUS.values()), *base.PACK_STATUS.values()))

    def test_preliminary_configuration(self):
        p = self.pack.phases["preliminary"]
        self.assertEqual((p["layers"], p["types"], p["append_only"], p["append_relationships"], p["gap_types"], p["forbidden"]),
                         (["motivation"], {"motivation": ["Principle"]}, [], [], [], []))
        self.assertEqual([c["id"] for c in p["completeness"]], ["G35", "G36"])
        self.assertEqual([c["check"] for c in p["completeness"]], ["source-traced", "question-owned"])
        for check in p["completeness"]:
            self.assertEqual((check["status"], check["verified_via"], check["verified_on"]), ("house-rule", "house-rule", "2026-12-03"), check["id"])

    def test_no_new_element_or_relationship_rule(self):
        ids = [e["id"] for _, e in self.pack.entries()]
        # E43 onward belong to Phase E/F (v0.5.0) and map only implementation-layer types.
        self.assertTrue(all(e["layer"] == "implementation" for e in self.pack.elements.values() if e["id"] >= "E43"))
        self.assertNotIn("Capability Instance", self.pack.elements)
        self.assertNotIn("Policy", self.pack.elements)
        self.assertEqual((self.pack.elements["Principle"]["id"], self.pack.elements["Principle"]["layer"]), ("E08", "motivation"))

    def test_principle_links_use_existing_rules(self):
        expected = [("Principle", "specialization", "Principle", "R02"), ("Principle", "aggregation", "Principle", "R04"),
                    ("Principle", "realization", "Goal", "R14"), ("Requirement", "realization", "Principle", "R15"),
                    ("Constraint", "realization", "Principle", "R16"), ("Principle", "association", "Principle", "R01")]
        for source, kind, target, rule_id in expected:
            rule = self.pack.allowing_rule(source, kind, target, "motivation")
            self.assertIsNotNone(rule, (source, kind, target))
            self.assertEqual(rule["id"], rule_id, (source, kind, target))

    def test_source_patterns(self):
        pre = self.pack.phases["preliminary"]["source_pattern"]
        for ok in (f"{AP}, Data principles, PR1", f"{AP}, Architecture practice principles, PR12.1", "Architecture Vision, Principles, P2", "assumption"):
            self.assertTrue(pre.match(ok), ok)
        for bad in (f"{AP}, Data principles, P1", f"{AP}, PR1", "Architecture Vision, Goals, G1", "board minutes", f"{AP} section 2"):
            self.assertFalse(pre.match(bad), bad)
        a = self.pack.phases["a"]
        self.assertTrue(a["source_pattern"].match(f"{AP}, Data principles, PR1"))
        self.assertFalse(a["source_pattern"].match(f"{AP}, Data principles, D1"))
        self.assertIn(AP, a["source_hint"])
        self.assertIn(AP, self.pack.completeness("a")["source-traced"]["rule"])

    def test_principles_view(self):
        view = next(v for v in self.pack.views if v["file"] == "principles.md")
        self.assertEqual((view["file"], view["kind"], view["rows"]), ("principles.md", "catalog", ["Principle"]))

    def test_pack_without_preliminary_still_loads(self):
        data = copy.deepcopy(self.data)
        data["phases"].pop("preliminary")
        self.assertNotIn("preliminary", aea_model.RulePack(data, PACK).phases)


class PreliminaryTest(unittest.TestCase):
    write, run_cli, check = base.AeaModelTest.write, base.AeaModelTest.run_cli, base.AeaModelTest.check

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.write(preliminary_model())

    def tearDown(self):
        self.tmp.cleanup()

    def findings(self, result, rule):
        return [f for f in result["findings"] if f["rule"] == rule]

    # ------------------------------------------------------------ check

    def test_principles_only_model_passes(self):
        code, result = self.check("preliminary")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["phase"], "preliminary")
        self.assertEqual(result["counts"]["unverified_rules_in_pack"], 0)
        self.assertEqual(result["rules_by_status"], base.PACK_STATUS)

    def test_source_form_is_enforced(self):
        model = preliminary_model()
        model["motivation"]["elements"][0]["source"] = "board minutes, March"
        model["motivation"]["elements"][1]["source"] = f"{AP}, Application principles, AP2"
        self.write(model)
        code, result = self.check("preliminary")
        self.assertEqual(code, 1)
        self.assertEqual(sorted(f["element"] for f in self.findings(result, "source-traced")), ["pr-data-asset", "pr-reuse"])

    def test_missing_source_is_an_error(self):
        model = preliminary_model()
        model["motivation"]["elements"][0].pop("source")
        self.write(model)
        code, result = self.check("preliminary")
        self.assertEqual(code, 1)
        self.assertEqual([(f["severity"], f["element"]) for f in self.findings(result, "source-traced")], [("error", "pr-data-asset")])

    def test_unowned_question_fails_g36(self):
        model = preliminary_model()
        model["motivation"]["open_questions"][0].pop("owner")
        self.write(model)
        code, result = self.check("preliminary")
        self.assertEqual(code, 1)
        self.assertEqual(len(self.findings(result, "question-owned")), 1)

    def test_non_principle_types_are_outside_the_phase(self):
        """Only Principles are held to the Preliminary source form; a vision Goal is Phase A's, judged by Phase A."""
        model = with_phase_a(preliminary_model())
        self.write(model)
        code, result = self.check("preliminary")
        self.assertEqual(code, 0, result["findings"])

    def test_unknown_link_is_not_in_rule_pack(self):
        model = preliminary_model()
        model["motivation"]["relationships"].append({"source": "pr-reuse", "type": "triggering", "target": "pr-data-asset"})
        self.write(model)
        code, result = self.check("preliminary")
        self.assertEqual(code, 1)
        self.assertEqual(len(self.findings(result, "not-in-rule-pack")), 1)

    def test_phase_a_check_accepts_preliminary_principles(self):
        self.write(with_phase_a(preliminary_model()))
        code, result = self.check("a")
        self.assertEqual(code, 0, result["findings"])
        code, result = self.check("preliminary")
        self.assertEqual(code, 0, result["findings"])

    def test_unknown_phase_names_preliminary(self):
        with self.assertRaises(aea_model.InputError) as ctx:
            aea_model.require_phase(aea_model.RulePack(yaml.safe_load(PACK.read_text(encoding="utf-8")), PACK), "e")
        self.assertIn("preliminary", str(ctx.exception))

    # ------------------------------------------------------------ diff

    def diff_after(self, before, change):
        snap = self.repo / "snap.json"
        self.write(before)
        self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(snap))
        model = copy.deepcopy(before)
        change(model)
        self.write(model)
        return self.run_cli("diff", "--repository", str(self.repo), "--since", str(snap), "--phase", "preliminary")[1]

    def test_diff_allows_principles(self):
        def change(model):
            model["motivation"]["elements"].append({"id": "pr-secure", "type": "Principle", "name": "Secure by default", "source": f"{AP}, Technology principles, PR5"})
            model["motivation"]["elements"][0]["description"] = "Reworded."
        result = self.diff_after(preliminary_model(), change)
        self.assertEqual([e["id"] for e in result["added"]], ["pr-secure"])
        self.assertEqual((result["added_outside_phase"], result["changed_outside_phase"], result["relationships_outside_phase"]), ([], [], []))

    def test_diff_flags_other_motivation_types_and_layers(self):
        def change(model):
            model["motivation"]["elements"].append({"id": "goal-new", "type": "Goal", "name": "New goal", "source": "assumption"})
            next(e for e in model["motivation"]["elements"] if e["id"] == "obj-complete")["name"] = "Renamed objective"  # Phase A's
            model["strategy"]["elements"].append({"id": "cap-new", "type": "Business Capability", "name": "New", "source": "assumption"})
        result = self.diff_after(with_phase_a(preliminary_model()), change)
        self.assertEqual(sorted(e["id"] for e in result["added_outside_phase"]), ["cap-new", "goal-new"])
        self.assertEqual([e["id"] for e in result["changed_outside_phase"]], ["obj-complete"])

    # ------------------------------------------------------------ render and export

    def test_render_writes_principles_view(self):
        code, result = self.run_cli("render", "--repository", str(self.repo))
        self.assertEqual(code, 0, result)
        view = (self.repo / "views" / "principles.md").read_text(encoding="utf-8")
        for name in ("Data is an asset", "Reuse before buy before build", "Decisions live in the model", f"{AP}, Data principles, PR1"):
            self.assertIn(name, view)

    def test_render_skips_principles_view_without_principles(self):
        model = preliminary_model()
        model["motivation"]["elements"] = [{"id": "drv-x", "type": "Driver", "name": "X", "source": "assumption"}]
        model["motivation"]["relationships"] = []
        self.write(model)
        self.run_cli("render", "--repository", str(self.repo))
        self.assertFalse((self.repo / "views" / "principles.md").exists())

    def test_export_writes_principles(self):
        out = self.repo / "exports" / "model.xml"
        code, result = self.run_cli("export", "--format", "archimate-xml", "--repository", str(self.repo), "--out", str(out))
        self.assertEqual(code, 0, result)
        root = ET.parse(out).getroot()
        elements = root.findall("a:elements/a:element", NS)
        self.assertEqual(sorted(e.get("identifier") for e in elements), ["id-pr-data-asset", "id-pr-model-first", "id-pr-reuse", "id-pr-reuse-platforms"])
        self.assertEqual({e.get(XSI_TYPE) for e in elements}, {"Principle"})
        rels = root.findall("a:relationships/a:relationship", NS)
        self.assertEqual([(r.get("source"), r.get(XSI_TYPE), r.get("target")) for r in rels], [("id-pr-reuse-platforms", "Specialization", "id-pr-reuse")])
        scoped = root.find("a:elements/a:element[@identifier='id-pr-model-first']/a:properties/a:property[@propertyDefinitionRef='pd-attr-principle-scope']/a:value", NS)
        self.assertEqual(scoped.text, "architecture")  # attributes are exported as properties since v1.1

    def test_export_refuses_failing_model(self):
        model = preliminary_model()
        model["motivation"]["relationships"].append({"source": "pr-reuse", "type": "triggering", "target": "pr-data-asset"})
        self.write(model)
        code, _ = self.run_cli("export", "--format", "archimate-xml", "--repository", str(self.repo), "--out", str(self.repo / "x.xml"))
        self.assertEqual(code, 1)


class PreliminarySkillTest(unittest.TestCase):
    """The skill, template and wiring the module ships for the Preliminary Phase."""

    def read(self, *parts):
        return (ROOT.joinpath(*parts)).read_text(encoding="utf-8")

    def test_skill_and_template_exist_and_name_each_other(self):
        skill = self.read("skills", "aea", "aea-preliminary", "SKILL.md")
        self.assertTrue(skill.startswith("---\nname: aea-preliminary\n"))
        self.assertIn("aea-architecture-principles", skill)
        self.assertIn("--phase preliminary", skill)
        self.assertIn("bmad-agent-architect", skill)
        template = self.read("skills", "aea", "bmod-aea", "doc-templates", "template-aea-architecture-principles.md")
        self.assertIn("template: aea-architecture-principles", template)
        self.assertIn("agents: [aea-preliminary]", template)

    def test_module_and_menu_register_it(self):
        self.assertIn('"aea-preliminary"', self.read("skills", "aea", "bmod-aea", "bmod.toml"))
        self.assertIn(f'version = "{base.MODULE_VERSION}"', self.read("skills", "aea", "bmod-aea", "bmod.toml"))
        menu = self.read("skills", "aea", "aea-agent-chief-architect", "customize.toml")
        self.assertIn('code = "PR"\ndescription = ', menu)
        self.assertIn('skill = "aea-preliminary"', menu)
        routing = self.read("skills", "aea", "bmod-aea", "help", "routing.toml")
        self.assertIn('recommend = "aea-preliminary"', routing)
        self.assertNotIn("Preliminary is planned", routing)


if __name__ == "__main__":
    unittest.main()

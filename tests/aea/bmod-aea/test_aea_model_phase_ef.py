# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v0.5 Phases E and F: rule pack 0.7.0, the implementation layer, Migration Plan source widening,
G37-G44, subject_gap and max_steps, roadmap.md and gaps.md, export and diff.
Run: uv run --with pytest --with pyyaml pytest tests/aea

The implementation relationships (F1-F8 in docs/design/aea-phase-ef-model-contract.md) passed the Archi import on
2026-12-07 and ship as R63-R73; CANDIDATES keeps their smoke-test labels for `smoke_model` and the mapping test."""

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
from test_aea_model_phase_d import phase_d_model  # noqa: E402

aea_model = base.aea_model
PACK = Path(aea_model.DEFAULT_RULE_PACK)
MP = "Migration Plan"
CORE_TARGETS = ["Capability", "Business Service", "Business Process", "Application Component", "Application Service",
                "Data Object", "Technology Service", "Node", "System Software", "Artifact"]

# Implementation relationships by smoke-test label: (label, source, type, target), each now a shipped rule.
CANDIDATES = (
    [("F1", "Work Package", "realization", "Deliverable")]
    + [(f"F2{chr(97 + i)}", "Deliverable", "realization", t) for i, t in enumerate(CORE_TARGETS)]
    + [("F2k", "Deliverable", "realization", "Plateau")]
    + [(f"F3{chr(97 + i)}", "Plateau", "aggregation", t) for i, t in enumerate(CORE_TARGETS)]
    + [(f"F3{chr(107 + i)}", "Plateau", "composition", t) for i, t in enumerate(CORE_TARGETS)]
    + [("F4", "Plateau", "triggering", "Plateau"),
       ("F5a", "Work Package", "triggering", "Work Package"), ("F5b", "Implementation Event", "triggering", "Work Package"),
       ("F5c", "Work Package", "triggering", "Implementation Event"), ("F5d", "Implementation Event", "triggering", "Plateau"),
       ("F6a", "Business Actor", "assignment", "Work Package"), ("F6b", "Business Role", "assignment", "Work Package"),
       ("F7a", "Work Package", "realization", "Requirement"), ("F7b", "Work Package", "realization", "Constraint"),
       ("F7c", "Deliverable", "realization", "Requirement"), ("F7d", "Deliverable", "realization", "Constraint")]
)


def phase_ef_model():
    model = phase_d_model()
    for eid, gap in {"app-kyc": "new", "tsvc-hosting": "new", "cap-kyc": "enhanced", "proc-check-id": "eliminated", "app-portal": "unchanged"}.items():
        for layer in model.values():
            for el in layer.get("elements", []):
                if el["id"] == eid:
                    el["gap"] = gap
    model["motivation"]["elements"].append({"id": "req-mr-cutover", "type": "Requirement", "name": "No onboarding outage at cutover", "source": f"{MP}, Requirements and constraints, MR1"})
    model["business"]["relationships"] += [
        {"source": "ou-ops", "type": "assignment", "target": "wp-kyc"},
        {"source": "ou-retail", "type": "assignment", "target": "wp-platform"},
    ]
    model["implementation"] = {
        "layer": "implementation",
        "elements": [
            {"id": "pl-target", "type": "Plateau", "name": "Target", "order": 2, "source": f"{MP}, Plateaus, PL2"},
            {"id": "pl-baseline", "type": "Plateau", "name": "Baseline", "order": 1, "source": f"{MP}, Plateaus, PL1"},
            {"id": "wp-platform", "type": "Work Package", "name": "Hosting platform", "source": f"{MP}, Work packages, WP1"},
            {"id": "wp-kyc", "type": "Work Package", "name": "KYC automation", "source": f"{MP}, Work packages, WP2"},
            {"id": "dlv-platform", "type": "Deliverable", "name": "Hosting live", "source": f"{MP}, Work packages, DL1"},
            {"id": "dlv-kyc", "type": "Deliverable", "name": "KYC Engine live", "source": f"{MP}, Work packages, DL2"},
            {"id": "iev-contract", "type": "Implementation Event", "name": "Hosting contract signed", "source": f"{MP}, Events, IE1"},
            {"id": "gap-kyc", "type": "Gap", "name": "Manual to automated KYC", "description": "Identity checks move from staff to the KYC Engine.", "source": f"{MP}, Gaps, GAP1"},
        ],
        "relationships": [
            {"source": "pl-baseline", "type": "triggering", "target": "pl-target"},
            {"source": "pl-baseline", "type": "aggregation", "target": "proc-check-id"},
            {"source": "pl-target", "type": "aggregation", "target": "app-kyc"},
            {"source": "pl-target", "type": "aggregation", "target": "tsvc-hosting"},
            {"source": "pl-target", "type": "aggregation", "target": "cap-kyc"},
            {"source": "wp-platform", "type": "realization", "target": "dlv-platform"},
            {"source": "wp-kyc", "type": "realization", "target": "dlv-kyc"},
            {"source": "dlv-platform", "type": "realization", "target": "tsvc-hosting"},
            {"source": "dlv-kyc", "type": "realization", "target": "app-kyc"},
            {"source": "iev-contract", "type": "triggering", "target": "wp-platform"},
            {"source": "wp-platform", "type": "triggering", "target": "wp-kyc"},
            {"source": "wp-kyc", "type": "realization", "target": "req-mr-cutover"},
            {"source": "gap-kyc", "type": "association", "target": "pl-baseline"},
            {"source": "gap-kyc", "type": "association", "target": "pl-target"},
            {"source": "gap-kyc", "type": "association", "target": "cap-kyc"},
            {"source": "gap-kyc", "type": "association", "target": "proc-check-id"},
            {"source": "wp-kyc", "type": "association", "target": "gap-kyc"},
        ],
    }
    return model


def smoke_model():
    """One element per type and one relationship per candidate, each named by its label, for the Archi import."""
    els = {
        "Capability": ("cap-smoke", "Business Capability", "strategy"), "Business Service": ("bsvc-smoke", "Business Service", "business"),
        "Business Process": ("proc-smoke", "Process", "business"), "Application Component": ("app-smoke", "Physical Application Component", "application"),
        "Application Service": ("asvc-smoke", "Information System Service", "application"), "Data Object": ("data-smoke", "Data Entity", "application"),
        "Technology Service": ("tsvc-smoke", "Technology Service", "technology"), "Node": ("node-smoke", "Physical Technology Component", "technology"),
        "System Software": ("sys-smoke", "Logical Technology Component", "technology"), "Artifact": ("art-smoke", "Artifact", "technology"),
        "Business Actor": ("ou-smoke", "Organization Unit", "business"), "Business Role": ("role-smoke", "Role", "business"),
        "Requirement": ("req-smoke", "Requirement", "motivation"), "Constraint": ("con-smoke", "Constraint", "motivation"),
        "Work Package": ("wp-smoke-a", "Work Package", "implementation"), "Deliverable": ("dlv-smoke", "Deliverable", "implementation"),
        "Implementation Event": ("iev-smoke", "Implementation Event", "implementation"), "Plateau": ("pl-smoke-a", "Plateau", "implementation"),
        "Gap": ("gap-smoke", "Gap", "implementation"),
    }
    second = {"Work Package": "wp-smoke-b", "Plateau": "pl-smoke-b"}  # a type related to itself gets a second element
    model = {}
    def add(eid, togaf, layer, label):
        model.setdefault(layer, {"layer": layer, "elements": [], "relationships": []})["elements"].append(
            {"id": eid, "type": togaf, "name": eid.replace("-", " ").title(), "description": f"{label} smoke subject; fixture only, not a real architecture.", "source": "assumption"})
    for kind, (eid, togaf, layer) in els.items():
        add(eid, togaf, layer, kind)
    for kind, eid in second.items():
        add(eid, els[kind][1], els[kind][2], kind)
    for label, source, rel, target in CANDIDATES + [("F8a", "Gap", "association", "Plateau"), ("F8b", "Gap", "association", "Capability")]:
        s, t = els[source][0], (second.get(target) if source == target else None) or els[target][0]
        if label.startswith("F3") and label >= "F3k":
            s = second["Plateau"]  # composition from the other plateau
            if t == second["Plateau"]:
                t = els["Plateau"][0]
        model[els[source][2]]["relationships"].append({"source": s, "type": rel, "target": t, "label": label})
    return model


class RulePackV07Test(unittest.TestCase):
    def setUp(self):
        self.data = yaml.safe_load(PACK.read_text(encoding="utf-8"))
        self.pack = aea_model.RulePack(self.data, PACK)

    def test_pack_has_implementation_layer_with_nothing_unverified(self):
        self.assertEqual(self.data["version"], base.PACK_VERSION)
        self.assertIn("implementation", self.pack.layers)
        self.assertEqual([e["id"] for _, e in self.pack.entries() if e["status"] == "unverified"], [])

    def test_implementation_element_mappings(self):
        expected = {"Work Package": ("E43", "verified"), "Gap": ("E44", "verified"), "Plateau": ("E45", "house-rule"),
                    "Deliverable": ("E46", "house-rule"), "Implementation Event": ("E47", "house-rule")}
        for togaf, (rule_id, status) in expected.items():
            entry = self.pack.elements[togaf]
            self.assertEqual((entry["id"], entry["archimate"], entry["layer"], entry["status"]), (rule_id, togaf, "implementation", status), togaf)

    def test_phase_ef_configuration(self):
        p = self.pack.phases["ef"]
        self.assertEqual((p["layers"], p["types"], p["append_only"], p["append_relationships"], p["gap_types"]),
                         (["implementation", "motivation"], {"motivation": ["Requirement", "Constraint"]}, ["motivation"], [{"layer": "business", "type": "assignment"}], []))
        checks = {c["id"]: c["check"] for c in p["completeness"]}
        self.assertEqual(checks, {"G37": "source-traced", "G38": "question-owned", "G39": "work-package-delivers", "G40": "deliverable-produced",
                                  "G41": "deliverable-realizes", "G42": "gap-between-plateaus", "G43": "work-package-owned", "G44": "change-delivered"})
        g44 = next(c for c in p["completeness"] if c["id"] == "G44")
        self.assertEqual((g44["subject_gap"], g44["max_steps"], g44["pending"]), (["new", "enhanced"], 2, True))

    def test_migration_plan_source_widening(self):
        source = f"{MP}, Requirements and constraints, MR1"
        for phase in ("a", "c", "d", "ef"):
            self.assertTrue(self.pack.phases[phase]["source_pattern"].match(source), phase)
            self.assertIn("Migration Plan", self.pack.phases[phase]["source_hint"], phase)
        self.assertFalse(self.pack.phases["preliminary"]["source_pattern"].match(source))

    def test_archi_verified_implementation_relationships(self):
        """R63-R73: every candidate F1-F7 passed practitioner review and the local Archi import."""
        expected = {"F1": "R63", "F2k": "R65", "F4": "R67", "F5a": "R68", "F5c": "R68", "F5b": "R69", "F5d": "R69",
                    "F6a": "R70", "F6b": "R71", "F7a": "R72", "F7b": "R72", "F7c": "R73", "F7d": "R73"}
        for label, source, kind, target in CANDIDATES:
            rule = self.pack.allowing_rule(source, kind, target, "implementation")
            want = expected.get(label) or ("R64" if label.startswith("F2") else "R66")
            self.assertEqual(rule["id"], want, label)
            self.assertEqual((rule["status"], rule["verified_via"], rule["verified_on"]), ("verified", ["practitioner-review", "archi-import"], "2026-12-07"), label)
        self.assertEqual(sorted(r["id"] for r in self.pack.relationships if int(r["id"][1:]) > 62), [f"R{i}" for i in range(63, 74)])

    def test_bad_subject_gap_and_max_steps_are_rejected(self):
        for key, value in (("subject_gap", ["planned"]), ("subject_gap", []), ("max_steps", 0), ("max_steps", True)):
            data = copy.deepcopy(self.data)
            check = next(c for c in data["phases"]["ef"]["completeness"] if c["id"] == "G44")
            check[key] = value
            with self.assertRaises(aea_model.InputError, msg=(key, value)):
                aea_model.RulePack(data, PACK)

    def test_roadmap_and_gaps_are_built_in_views(self):
        self.assertIn("roadmap.md", aea_model.BUILT_IN_VIEWS)
        self.assertIn("gaps.md", aea_model.BUILT_IN_VIEWS)
        self.assertEqual(self.pack.views[-1]["file"], "work-packages.md")


class PhaseEFTest(unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        self.pack = str(PACK)
        self.write(phase_ef_model())

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, phase="ef", pack=None):
        return self.run_cli("check", "--repository", str(self.repo), "--rule-pack", pack or self.pack, "--phase", phase)

    def findings(self, result, rule):
        return [f for f in result["findings"] if f["rule"] == rule]

    def impl(self, model):
        return model["implementation"]

    def drop(self, model, **match):
        rels = self.impl(model)["relationships"]
        self.impl(model)["relationships"] = [r for r in rels if any(r.get(k) != v for k, v in match.items())]

    # ------------------------------------------------------------ check

    def test_phase_ef_model_passes(self):
        code, result = self.check()
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["counts"]["error"], 0)

    def test_earlier_phases_accept_phase_ef_appends(self):
        for phase in ("a", "c", "d"):
            _, result = self.check(phase)
            self.assertEqual([f for f in self.findings(result, "source-traced") if f.get("element") == "req-mr-cutover"], [], phase)
        for phase in ("c", "d"):
            code, result = self.check(phase)
            self.assertEqual(code, 0, (phase, result["findings"]))

    def test_shipped_pack_needs_no_extra_rule(self):
        _, result = self.check()
        self.assertEqual((self.findings(result, "not-in-rule-pack"), result["counts"]["unverified_rules_in_pack"]), ([], 0))

    def test_phase_ef_source_form_is_enforced(self):
        model = phase_ef_model()
        self.impl(model)["elements"][2]["source"] = "roadmap slide 4"
        self.write(model)
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertEqual([f["element"] for f in self.findings(result, "source-traced")], ["wp-platform"])

    def test_work_package_without_deliverable_fails_g39(self):
        model = phase_ef_model()
        self.drop(model, source="wp-platform", type="realization", target="dlv-platform")
        self.write(model)
        _, result = self.check()
        self.assertEqual([(f["element"], f["rule_id"]) for f in self.findings(result, "work-package-delivers")], [("wp-platform", "G39")])
        self.assertEqual([(f["element"], f["rule_id"]) for f in self.findings(result, "deliverable-produced")], [("dlv-platform", "G40")])

    def test_deliverable_of_two_work_packages_fails_g40(self):
        model = phase_ef_model()
        self.impl(model)["relationships"].append({"source": "wp-kyc", "type": "realization", "target": "dlv-platform"})
        self.write(model)
        _, result = self.check()
        self.assertEqual([f["element"] for f in self.findings(result, "deliverable-produced")], ["dlv-platform"])

    def test_deliverable_realizing_nothing_is_pending_with_a_question(self):
        model = phase_ef_model()
        self.drop(model, source="dlv-platform", type="realization")
        self.write(model)
        _, result = self.check()
        self.assertEqual([f["element"] for f in self.findings(result, "deliverable-realizes")], ["dlv-platform"])
        self.impl(model)["open_questions"] = [{"about": "dlv-platform", "question": "What does hosting deliver?", "owner": "Head of Infrastructure"}]
        self.write(model)
        _, result = self.check()
        self.assertEqual([f["severity"] for f in self.findings(result, "deliverable-realizes-pending")], ["warning"])

    def test_gap_needs_two_plateaus_g42(self):
        model = phase_ef_model()
        self.drop(model, source="gap-kyc", target="pl-baseline")
        self.write(model)
        _, result = self.check()
        self.assertEqual([(f["element"], f["rule_id"]) for f in self.findings(result, "gap-between-plateaus")], [("gap-kyc", "G42")])

    def test_unowned_work_package_g43(self):
        model = phase_ef_model()
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if r.get("target") != "wp-platform"]
        self.write(model)
        _, result = self.check()
        self.assertEqual([f["element"] for f in self.findings(result, "work-package-owned")], ["wp-platform"])

    def test_undelivered_change_fails_g44_and_eliminated_is_skipped(self):
        model = phase_ef_model()
        self.drop(model, source="dlv-platform", target="tsvc-hosting")
        self.impl(model)["relationships"].append({"source": "dlv-platform", "type": "realization", "target": "req-mr-cutover"})
        self.write(model)
        _, result = self.check()
        self.assertEqual([(f["element"], f["rule_id"]) for f in self.findings(result, "change-delivered")], [("tsvc-hosting", "G44")])
        # cap-kyc (enhanced) is reached only through the Gap; proc-check-id (eliminated) and app-portal (unchanged) are not subjects.
        self.impl(model)["open_questions"] = [{"about": "tsvc-hosting", "question": "Which package builds hosting?", "owner": "CIO"}]
        self.write(model)
        code, result = self.check()
        self.assertEqual((code, [f["severity"] for f in self.findings(result, "change-delivered-pending")]), (0, ["warning"]))

    def test_g44_does_not_wander_past_two_steps(self):
        model = phase_ef_model()
        self.drop(model, source="wp-kyc", target="gap-kyc")
        self.drop(model, source="dlv-kyc", target="app-kyc")
        self.impl(model)["relationships"].append({"source": "dlv-kyc", "type": "realization", "target": "pl-target"})
        self.write(model)
        _, result = self.check()
        # Each is three or more steps from a Work Package now (through the Gap and a Plateau, or a Plateau).
        self.assertEqual([f["element"] for f in self.findings(result, "change-delivered")], ["app-kyc"])
        self.assertEqual([f["element"] for f in self.findings(result, "change-delivered-pending")], ["cap-kyc"])  # the base model asks who owns it

    # ------------------------------------------------------------ render, export, diff

    def test_roadmap_and_gaps_views(self):
        code, result = self.run_cli("render", "--repository", str(self.repo), "--rule-pack", self.pack)
        self.assertEqual(code, 0, result)
        views = self.repo / "views"
        roadmap = (views / "roadmap.md").read_text(encoding="utf-8")
        self.assertLess(roadmap.index("| 1 | Baseline `pl-baseline`"), roadmap.index("| 2 | Target `pl-target`"))
        self.assertIn("### Towards Target `pl-target`", roadmap)
        self.assertIn("| 1 | Baseline `pl-baseline` | 1 element |", roadmap)
        self.assertLess(roadmap.index("| Hosting platform `wp-platform`"), roadmap.index("| KYC automation `wp-kyc`"))  # triggering, not name
        self.assertIn("| KYC automation `wp-kyc` | Group Operations `ou-ops` | KYC Engine live `dlv-kyc` | KYC Engine `app-kyc` | Hosting platform `wp-platform` |  |", roadmap)
        self.assertIn("| Hosting contract signed `iev-contract` |  | Hosting platform `wp-platform` |", roadmap)
        self.assertIn("Every new or enhanced element is reached by a Work Package.", roadmap)
        gaps = (views / "gaps.md").read_text(encoding="utf-8")
        self.assertIn("| Manual to automated KYC `gap-kyc` | Baseline `pl-baseline` | Target `pl-target` |", gaps)
        self.assertIn("KYC automation `wp-kyc`", gaps)
        self.assertTrue((views / "work-packages.md").exists())
        self.assertNotIn(b"\r\n", (views / "roadmap.md").read_bytes())

    def test_earlier_views_ignore_the_implementation_layer(self):
        """Plateau aggregation and Deliverable realization plan change; they must not show up as structure."""
        def views(model):
            self.write(model)
            self.run_cli("render", "--repository", str(self.repo), "--rule-pack", self.pack)
            return {f: (self.repo / "views" / f).read_text(encoding="utf-8") for f in ("capability-map.md", "motivation-trace.md", "gap-analysis.md")}
        with_plan = views(phase_ef_model())
        model = phase_ef_model()
        del model["implementation"]
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if not r["target"].startswith("wp-")]
        model["motivation"]["elements"] = [e for e in model["motivation"]["elements"] if e["id"] != "req-mr-cutover"]
        self.assertEqual(with_plan, views(model))

    def test_plateau_sequence_follows_triggering_without_order(self):
        model = phase_ef_model()
        for el in self.impl(model)["elements"]:
            el.pop("order", None)
        self.impl(model)["elements"].append({"id": "pl-a-transition", "type": "Plateau", "name": "A transition", "source": f"{MP}, Plateaus, PL3"})
        self.drop(model, source="pl-baseline", type="triggering")
        self.impl(model)["relationships"] += [{"source": "pl-baseline", "type": "triggering", "target": "pl-a-transition"},
                                              {"source": "pl-a-transition", "type": "triggering", "target": "pl-target"}]
        self.write(model)
        pack, m, _ = aea_model.load(str(self.repo), self.pack)
        self.assertEqual(aea_model.plateau_sequence(m, pack), ["pl-baseline", "pl-a-transition", "pl-target"])

    def test_work_packages_follow_triggering_not_name(self):
        model = phase_ef_model()
        self.drop(model, source="wp-platform", type="triggering")
        self.impl(model)["relationships"].append({"source": "wp-kyc", "type": "triggering", "target": "wp-platform"})
        self.write(model)
        self.run_cli("render", "--repository", str(self.repo), "--rule-pack", self.pack)
        roadmap = (self.repo / "views" / "roadmap.md").read_text(encoding="utf-8")
        self.assertLess(roadmap.index("| KYC automation `wp-kyc`"), roadmap.index("| Hosting platform `wp-platform`"))

    def test_no_implementation_views_without_phase_ef(self):
        self.write(phase_d_model())
        code, _ = self.run_cli("render", "--repository", str(self.repo), "--rule-pack", self.pack)
        self.assertEqual(code, 0)
        self.assertFalse((self.repo / "views" / "roadmap.md").exists())
        self.assertFalse((self.repo / "views" / "gaps.md").exists())

    def test_export_writes_implementation_types(self):
        out = Path(self.tmp.name) / "model.xml"
        code, result = self.run_cli("export", "--format", "archimate-xml", "--repository", str(self.repo), "--rule-pack", self.pack, "--out", str(out))
        self.assertEqual(code, 0, result)
        ns = {"a": aea_model.ARCHIMATE_NS}
        xsi = f"{{{aea_model.XSI_NS}}}type"
        root = ET.parse(out).getroot()
        kinds = {e.get(xsi) for e in root.findall("a:elements/a:element", ns)}
        self.assertTrue({"WorkPackage", "Deliverable", "ImplementationEvent", "Plateau", "Gap"} <= kinds)
        self.assertIn("Triggering", {r.get(xsi) for r in root.findall("a:relationships/a:relationship", ns)})
        names = [d.find("a:name", ns).text for d in root.findall("a:propertyDefinitions/a:propertyDefinition", ns)]
        self.assertEqual(names, ["togaf_entity", "source", "gap", "gap_note", "basis", "measures", "aea.open_questions"])  # v0.1's five, one per attribute key, then v3.1.1's model sections
        first = out.read_bytes()
        self.run_cli("export", "--format", "archimate-xml", "--repository", str(self.repo), "--rule-pack", self.pack, "--out", str(out))
        self.assertEqual(out.read_bytes(), first)

    def test_diff_phase_ef_allows_business_assignment_only(self):
        snap = Path(self.tmp.name) / "snap.json"
        model = phase_ef_model()
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if r.get("target") not in ("wp-kyc", "wp-platform")]
        self.write(model)
        self.run_cli("snapshot", "--repository", str(self.repo), "--rule-pack", self.pack, "--out", str(snap))
        model = phase_ef_model()
        model["application"]["elements"][0]["name"] = "Renamed portal"
        self.write(model)
        code, result = self.run_cli("diff", "--repository", str(self.repo), "--rule-pack", self.pack, "--since", str(snap), "--phase", "ef")
        self.assertEqual(code, 0)
        self.assertEqual(result["relationships_outside_phase"], [])
        self.assertEqual([e["id"] for e in result["changed_outside_phase"]], ["app-portal"])

    def test_smoke_model_exports_every_candidate(self):
        repo = Path(self.tmp.name) / "smoke"
        repo.mkdir()
        self.repo = repo
        self.write(smoke_model())
        out = Path(self.tmp.name) / "smoke.xml"
        code, result = self.run_cli("export", "--format", "archimate-xml", "--repository", str(repo), "--rule-pack", self.pack, "--out", str(out))
        self.assertEqual(code, 0, result)
        names = [n.text for n in ET.parse(out).getroot().findall("a:relationships/a:relationship/a:name", {"a": aea_model.ARCHIMATE_NS})]
        self.assertEqual(sorted(names), sorted([c[0] for c in CANDIDATES] + ["F8a", "F8b"]))



class NorthbridgeRoadmapExampleTest(unittest.TestCase):
    """The business-only roadmap: Phase E/F holds on the implementation layer; Phase B is untouched."""
    run_cli = base.AeaModelTest.run_cli
    REPO = Path(__file__).resolve().parents[3] / "examples" / "northbridge-business-architecture" / "architecture"

    def test_phase_b_still_passes_and_ef_errors_are_only_legacy_sources(self):
        code, _ = self.run_cli("check", "--repository", str(self.REPO), "--phase", "b")
        self.assertEqual(code, 0)
        _, result = self.run_cli("check", "--repository", str(self.REPO), "--phase", "ef")
        errors = [f for f in result["findings"] if f["severity"] == "error"]
        self.assertEqual({f["rule"] for f in errors}, {"source-traced"})
        self.assertTrue(all(f["file"] == "model/motivation.yaml" and "Architecture Vision §" in f["message"] for f in errors))
        self.assertEqual([f["element"] for f in result["findings"] if f["rule"] == "change-delivered"], [])

    def test_committed_export_and_views_are_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "architecture"
            shutil.copytree(self.REPO, repo)
            out = Path(tmp) / "fresh.xml"
            self.run_cli("export", "--repository", str(repo), "--format", "archimate-xml", "--out", str(out))
            self.assertEqual(out.read_bytes(), (self.REPO / "exports" / "archimate-model.xml").read_bytes())
            self.run_cli("render", "--repository", str(repo))
            for file in ("capability-map.md", "gap-analysis.md", "roadmap.md", "gaps.md", "work-packages.md"):
                self.assertEqual((repo / "views" / file).read_bytes(), (self.REPO / "views" / file).read_bytes(), file)


class PhaseEFSkillTest(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[3]

    def read(self, *parts):
        return (self.ROOT.joinpath(*parts)).read_text(encoding="utf-8")

    def test_skill_files_exist(self):
        skill = self.ROOT / "skills" / "aea" / "aea-phase-ef-migration"
        for f in ("SKILL.md", "bmod.toml", "customize.toml", "references/update.md"):
            self.assertTrue((skill / f).is_file(), f)
        self.assertIn("name: aea-phase-ef-migration", self.read("skills", "aea", "aea-phase-ef-migration", "SKILL.md"))
        template = self.read("skills", "aea", "bmod-aea", "doc-templates", "template-aea-migration-plan.md")
        self.assertIn("template: aea-migration-plan", template)
        self.assertIn("agents: [aea-phase-ef-migration]", template)

    def test_module_menu_and_routing_register_it(self):
        module = self.read("skills", "aea", "bmod-aea", "bmod.toml")
        self.assertIn('"aea-phase-ef-migration"', module)
        self.assertIn(f'version = "{base.MODULE_VERSION}"', module)
        menu = self.read("skills", "aea", "aea-agent-chief-architect", "customize.toml")
        self.assertIn('code = "MP"', menu)
        self.assertIn('skill = "aea-phase-ef-migration"', menu)
        routing = self.read("skills", "aea", "bmod-aea", "help", "routing.toml")
        self.assertIn('recommend = "aea-phase-ef-migration"', routing)
        self.assertIn("Phase G (aea-phase-g-governance)", routing)
        self.assertIn("Phase H (aea-phase-h-change-mgmt)", routing)
        self.assertNotIn("Phases E to H are not built", routing)

    def test_messy_memo_plan_cites_only_its_labels(self):
        doc = self.read("examples", "messy-memo", "docs", "aea-migration-plan-northbridge-onboarding", "aea-migration-plan-northbridge-onboarding.md")
        model = yaml.safe_load(self.read("examples", "messy-memo", "architecture", "model", "implementation.yaml"))
        for el in model["elements"]:
            label = el["source"].rsplit(", ", 1)[1]
            self.assertIn(f"**{label}**", doc, el["id"])


if __name__ == "__main__":
    unittest.main()

# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v3.1.4 slice 1, three preflight gaps seen in Experiments 3A and 1: a proposal with no recognized key (an
intake-shaped `elements:` / `relationships:` file) is refused instead of passing with only PF-0; the Markdown report
folds PF-40 / PF-41 into one row per (rule, reason) and qualifies a PASS that still routes to a board, while the JSON
findings stay one per element; and an element with no `trust_zone` inherits its hosting node's, so preflight sees the
real cross-zone flow and no longer warns PF-41 `missing-trust-zone` for hosted applications.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_decision import decision_model  # noqa: E402

aea_model = base.aea_model
aea_preflight = aea_model.aea_preflight
aea_decision = aea_model.aea_decision
aea_impact = aea_model.aea_impact
TODAY = "2026-12-16"


def run(model, targets="app-a", proposal=None, **kw):
    kw.setdefault("today", TODAY)
    return aea_preflight.preflight(model, targets, proposal, **kw)


def hits(result, rule) -> list[dict]:
    return [f for f in result["findings"] if f["rule"] == rule]


def finding_rows(text: str) -> list[str]:
    body = text.split("## Findings", 1)[1].split("## Principles", 1)[0]
    return [line for line in body.splitlines() if line.startswith("| ") and not line.startswith("| Severity")]


# ---------------------------------------------------------------- 1. an unrecognized proposal schema fails loudly


class UnrecognizedProposalTest(unittest.TestCase):
    INTAKE = {"elements": [{"id": "app-x", "type": "Application Component"}],
              "relationships": [{"source": "app-x", "type": "serving", "target": "app-a"}]}

    def test_intake_shaped_proposal_is_refused_with_a_clear_message(self):
        result = run(decision_model(), (), self.INTAKE)
        self.assertFalse(result["ok"])
        self.assertNotIn("verdict", result)
        for needle in ("`elements`", "`relationships`", "`targets`", "`new_elements`", "`add_relationships`", "`changes`"):
            self.assertIn(needle, result["error"])
        self.assertEqual(result["unrecognized_keys"], ["elements", "relationships"])
        self.assertEqual(result["expected_keys"], list(aea_preflight.PROPOSAL_KEYS))

    def test_also_refused_with_explicit_targets_and_by_apply_proposal(self):
        self.assertFalse(run(decision_model(), "app-a", self.INTAKE)["ok"])
        self.assertFalse(aea_preflight.normalize_proposal({"notes": "x"})["ok"])
        with self.assertRaises(ValueError):
            aea_preflight.apply_proposal(decision_model(), self.INTAKE)

    def test_markdown_of_the_refusal_names_the_error(self):
        self.assertIn("no recognized proposal key", aea_preflight.format_preflight_markdown(run(decision_model(), (), self.INTAKE)))

    def test_pf_0_is_kept_when_a_recognized_key_is_present(self):
        result = run(decision_model(), (), {"targets": ["app-a"], "elements": []})
        self.assertTrue(result["ok"], result)
        self.assertEqual([(f["key"], f["severity"]) for f in hits(result, "PF-0")], [("elements", "info")])

    def test_empty_and_absent_proposals_are_unchanged(self):
        self.assertTrue(aea_preflight.normalize_proposal({})["ok"])
        self.assertTrue(aea_preflight.normalize_proposal(None)["ok"])
        self.assertTrue(run(decision_model(), "app-a", {})["ok"])


# ---------------------------------------------------------------- 2. Markdown grouping and the qualified verdict


def fan_out_model(n: int) -> dict:
    """app-a (internal) serves app-1..app-n, none of which declares a trust zone: n PF-41 `missing-trust-zone`."""
    model = decision_model()
    model["elements"] = [e for e in model["elements"] if e["id"] in ("app-a",)]
    model["relationships"], model["adrs"] = [], []
    for i in range(1, n + 1):
        model["elements"].append({"id": f"app-{i}", "name": f"App {i}", "type": "Application Component"})
        model["relationships"].append({"source": "app-a", "type": "serving", "target": f"app-{i}"})
    return model


class MarkdownGroupingTest(unittest.TestCase):
    def test_json_findings_stay_one_per_element(self):
        result = run(fan_out_model(7))
        self.assertEqual([f["element"] for f in hits(result, "PF-41")], [f"app-{i}" for i in range(1, 8)])
        self.assertTrue(all(f["reasons"] == ["missing-trust-zone"] for f in hits(result, "PF-41")))

    def test_pf_41_rows_fold_into_one_with_count_and_sample(self):
        text = aea_preflight.format_preflight_markdown(run(fan_out_model(7)))
        rows = [r for r in finding_rows(text) if "PF-41" in r]
        self.assertEqual(len(rows), 1, rows)
        row = rows[0]
        self.assertIn("PF-41 (x7)", row)
        self.assertIn("missing-trust-zone", row)
        for i in range(1, 6):
            self.assertIn(f"`app-{i}`", row)
        self.assertNotIn("`app-6`", row)
        self.assertIn("+2 more", row)

    def test_small_groups_list_every_id_and_a_single_finding_keeps_its_row(self):
        rows = [r for r in finding_rows(aea_preflight.format_preflight_markdown(run(fan_out_model(3)))) if "PF-41" in r]
        self.assertEqual(len(rows), 1)
        self.assertNotIn("more", rows[0])
        self.assertTrue(all(f"`app-{i}`" in rows[0] for i in (1, 2, 3)))
        single = [r for r in finding_rows(aea_preflight.format_preflight_markdown(run(fan_out_model(1)))) if "PF-41" in r]
        self.assertEqual(len(single), 1)
        self.assertIn("`app-1` cannot be fully assessed", single[0])

    def test_different_reasons_make_different_groups_and_real_findings_stay_visible(self):
        model = fan_out_model(6)
        model["elements"].append({"id": "data-1", "name": "Ledger", "type": "Data Object"})
        model["elements"].append({"id": "data-2", "name": "Orders", "type": "Data Object", "data_classification": "restricted"})
        model["relationships"] += [{"source": "app-a", "type": "access", "target": "data-1"},
                                   {"source": "app-a", "type": "access", "target": "data-2"}]
        result = run(model)
        rows = finding_rows(aea_preflight.format_preflight_markdown(result))
        grouped = [r for r in rows if "PF-41" in r]
        self.assertEqual(len(grouped), 2, grouped)
        self.assertEqual(len(rows), len({(f["rule"], tuple(f.get("reasons") or ())) if f["rule"] in ("PF-40", "PF-41") else id(f)
                                         for f in result["findings"]}))
        self.assertTrue(any("PF-21" in r and "`data-2`" in r for r in rows))

    def test_pass_on_a_board_route_is_qualified(self):
        result = run(fan_out_model(2))
        self.assertEqual(result["verdict"], "pass")
        for route in ("full-board", "design-authority"):
            routed = copy.deepcopy(result)
            routed["risk"]["route"] = route
            text = aea_preflight.format_preflight_markdown(routed)
            self.assertIn(f"**Verdict: PASS (review required: {route})**", text)
            self.assertEqual(routed["verdict"], "pass")

    def test_other_verdicts_are_unqualified(self):
        result = run(fan_out_model(2))
        light = copy.deepcopy(result)
        light["risk"]["route"] = "self-attest"
        self.assertIn("**Verdict: PASS**", aea_preflight.format_preflight_markdown(light))
        failed = copy.deepcopy(result)
        failed["verdict"], failed["risk"]["route"] = "fail", "full-board"
        self.assertIn("**Verdict: FAIL**", aea_preflight.format_preflight_markdown(failed))


# ---------------------------------------------------------------- 3. trust zones inherited from hosting nodes


def hosted_model(host_type="Node", extra_hosts=(), via_service=False) -> dict:
    """app-a (internal) serves app-x, which declares no zone but is realized by a dmz host (or, `via_service`, served by
    a Technology Service that the dmz host realizes). `extra_hosts` adds (id, zone) hosts that also realize app-x."""
    elements = [{"id": "app-a", "name": "Alpha", "type": "Application Component", "trust_zone": "internal"},
                {"id": "app-x", "name": "Partner API", "type": "Application Component"},
                {"id": "node-1", "name": "Edge host", "type": host_type, "trust_zone": "dmz"}]
    relationships = [{"source": "app-a", "type": "serving", "target": "app-x"}]
    if via_service:
        elements.append({"id": "tsvc-1", "name": "Edge hosting", "type": "Technology Service"})
        relationships += [{"source": "node-1", "type": "realization", "target": "tsvc-1"},
                          {"source": "tsvc-1", "type": "serving", "target": "app-x"}]
    else:
        relationships.append({"source": "node-1", "type": "realization", "target": "app-x"})
    for hid, zone in extra_hosts:
        elements.append({"id": hid, "name": hid, "type": "Node", "trust_zone": zone})
        relationships.append({"source": hid, "type": "realization", "target": "app-x"})
    return {"elements": elements, "relationships": relationships, "adrs": []}


class InheritedTrustZoneTest(unittest.TestCase):
    def test_hosted_app_inherits_its_nodes_zone(self):
        self.assertEqual(aea_impact.inherited_trust_zones(hosted_model()), {"app-x": {"zone": "dmz", "via": "node-1"}})

    def test_preflight_sees_the_crossing_and_drops_the_false_pf_41(self):
        result = run(hosted_model())
        crossings = [(c["from_id"], c["to_id"], c["from_zone"], c["to_zone"]) for c in result["boundaries"]["trust_zone_crossings"]]
        self.assertIn(("app-a", "app-x", "internal", "dmz"), crossings)
        self.assertTrue(any(f["element"] == "app-x" for f in hits(result, "PF-20")))
        self.assertFalse([f for f in hits(result, "PF-41") if "missing-trust-zone" in f.get("reasons", [])])
        self.assertNotIn("missing-trust-zone", [r["code"] for r in result["assessment"]["reasons"]])

    def test_togaf_physical_technology_component_and_technology_service_hosts(self):
        for model in (hosted_model("Physical Technology Component"), hosted_model(via_service=True)):
            result = run(model)
            self.assertIn(("app-a", "app-x"), [(c["from_id"], c["to_id"]) for c in result["boundaries"]["trust_zone_crossings"]])
            self.assertFalse(hits(result, "PF-41"))

    def test_an_explicit_zone_wins_over_the_host(self):
        model = hosted_model()
        model["elements"][1]["trust_zone"] = "internal"
        self.assertEqual(aea_impact.inherited_trust_zones(model), {})
        crossings = run(model)["boundaries"]["trust_zone_crossings"]
        self.assertNotIn(("app-a", "app-x"), [(c["from_id"], c["to_id"]) for c in crossings])

    def test_ambiguous_hosts_inherit_nothing(self):
        model = hosted_model(extra_hosts=[("node-2", "internal")])
        self.assertEqual(aea_impact.inherited_trust_zones(model), {})
        result = run(model)
        self.assertEqual([f["element"] for f in hits(result, "PF-41")], ["app-x"])
        agreeing = hosted_model(extra_hosts=[("node-2", "dmz")])
        self.assertEqual(aea_impact.inherited_trust_zones(agreeing)["app-x"]["zone"], "dmz")

    def test_analysis_reports_inherited_zones_only_when_present(self):
        analysis = aea_impact.analyze_impact(hosted_model(), "app-a", today=TODAY)
        self.assertEqual(analysis["inherited_trust_zones"], {"app-x": {"zone": "dmz", "via": "node-1"}})
        self.assertNotIn("inherited_trust_zones", aea_impact.analyze_impact(decision_model(), "app-a", today=TODAY))

    def test_inheritance_is_pure_and_deterministic(self):
        model = hosted_model(extra_hosts=[("node-2", "dmz")])
        before = copy.deepcopy(model)
        first = run(model)
        self.assertEqual(model, before)
        self.assertNotIn("trust_zone", model["elements"][1])
        self.assertEqual(first, run(copy.deepcopy(model)))
        self.assertFalse(first["drift"]["proposed"])

    def test_preflight_and_decision_pack_agree(self):
        for model in (hosted_model(), hosted_model(via_service=True), hosted_model(extra_hosts=[("node-2", "internal")])):
            pack = aea_decision.synthesize_decision(model, "app-a", today=TODAY)
            self.assertEqual(run(model)["assessment"], pack["assessment"])


if __name__ == "__main__":
    unittest.main()

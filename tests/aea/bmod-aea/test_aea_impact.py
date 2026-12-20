# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.4: `aea_model.py impact <element-id>` (upstream and downstream traversal, --depth, --initiative,
--format text | json | md, --out, unknown ids) and the de-duplicated element ids of gate-check items; and v2.3
`aea_impact.py`: facade parity, `analyze_impact` (direct / indirect / potential / unknown, depth, direction, cycles,
processes and ADRs, trust zone crossings, data lineage and PII), `format_impact_markdown` and `impact --target`; and
v2.3 slice 2: `impact --help` contrasting the two direction rules, exit codes for unknown and mixed-form arguments, the
--target JSON contract, and `check` validation of the optional trust_zone, data_classification and pii properties; and
v2.6 slice 1: the one dependency direction contract (`dependency_ends`, both engines agreeing) and the evidence summary
on each impact row (status, flags, staleness), orthogonal to its bucket.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import contextlib
import copy
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import element  # noqa: E402
from test_aea_initiatives import REGISTRY, InitiativeTestCase, tagged  # noqa: E402
from test_aea_model_phase_ef import phase_ef_model  # noqa: E402

aea_model = base.aea_model
EXAMPLE = base.ROOT / "examples" / "messy-memo" / "architecture"


def ids(items) -> list[str]:
    return [i["id"] for i in items]


def category(result: dict, key: str) -> dict:
    return next(c for c in result["summary"] if c["key"] == key)


class ImpactTestCase(InitiativeTestCase):
    def impact(self, eid, *extra, model=None, manifest=None, code=0):
        if model is not None:
            self.write(model, manifest)
        rc, result = self.run_cli("impact", eid, "--repository", str(self.repo), *extra)
        self.assertEqual(rc, code, result)
        return result

    def raw(self, *argv) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(list(argv))
        return code, out.getvalue()


# ---------------------------------------------------------------- unit: the traversal


class ImpactAnalysisTest(unittest.TestCase):
    """impact_analysis on an indexed model, without the CLI."""

    def analyse(self, model, eid, depth=None):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "model").mkdir()
            for layer, data in model.items():
                (repo / "model" / f"{layer}.yaml").write_text(aea_model.dump_yaml(data), encoding="utf-8")
            pack, loaded, findings = aea_model.load(str(repo), None)
            self.assertFalse([f for f in findings if f["severity"] == "error"], findings)
            return aea_model.impact_analysis(loaded, pack, eid, depth)

    def test_direct_dependencies_in_both_directions(self):
        result = self.analyse(phase_ef_model(), "app-kyc", depth=1)
        up = {i["id"]: i for i in result["upstream"]}
        down = {i["id"]: i for i in result["downstream"]}
        # serving and realization into the element, its access to data and its owner are what it depends on
        self.assertEqual(set(up), {"tsvc-hosting", "data-customer", "ou-ops", "dlv-kyc"})
        # what it realizes and the Plateau that holds it depend on it
        self.assertEqual(set(down), {"cap-kyc", "pl-target"})
        self.assertTrue(all(i["distance"] == 1 for i in result["upstream"] + result["downstream"]))
        self.assertEqual(up["data-customer"]["path"], [{"source": "app-kyc", "type": "access", "target": "data-customer"}])
        self.assertEqual(up["ou-ops"]["path"][0]["label"], "owns")
        self.assertEqual(result["element"], {"id": "app-kyc", "name": "KYC Engine", "type": "Logical Application Component",
                                             "archimate": "Application Component", "layer": "application", "category": "applications", "gap": "new"})

    def test_transitive_dependencies_carry_their_shortest_path(self):
        result = self.analyse(phase_ef_model(), "app-kyc")
        up = {i["id"]: i for i in result["upstream"]}
        down = {i["id"]: i for i in result["downstream"]}
        self.assertEqual(up["wp-kyc"]["distance"], 2)
        self.assertEqual([s["source"] for s in up["wp-kyc"]["path"]], ["dlv-kyc", "wp-kyc"])
        self.assertEqual(up["node-platform"]["distance"], 3)  # node -> technology function -> hosting service -> app
        self.assertIn("dev-server", up)
        self.assertEqual(down["vs-acquire"]["distance"], 3)  # app -> capability -> value stream stage -> its parent
        self.assertEqual(down["goal-growth"]["distance"], 4)
        self.assertEqual(ids(category(result, "capabilities")["elements"]), ["cap-kyc", "cap-onboarding"])
        self.assertEqual(ids(category(result, "data")["elements"]), ["data-customer"])
        self.assertEqual(set(ids(category(result, "work-packages")["elements"])), {"dlv-kyc", "dlv-platform", "wp-kyc", "wp-platform"})
        self.assertEqual(ids(category(result, "plateaus")["elements"]), ["pl-target"])
        self.assertIn("tsvc-hosting", ids(category(result, "technology")["elements"]))
        self.assertEqual(result["counts"], {"upstream": len(up), "downstream": len(down), "affected": len(set(up) | set(down))})

    def test_depth_limits_the_walk(self):
        full = self.analyse(phase_ef_model(), "app-kyc")
        two = self.analyse(phase_ef_model(), "app-kyc", depth=2)
        self.assertTrue(all(i["distance"] <= 2 for i in two["upstream"] + two["downstream"]))
        self.assertLess(two["counts"]["affected"], full["counts"]["affected"])
        self.assertEqual(two["depth"], 2)

    def test_actors_and_plateaus_are_reported_but_not_walked_through(self):
        result = self.analyse(phase_ef_model(), "proc-check-id")
        down = ids(result["downstream"])
        self.assertIn("pl-baseline", down)
        self.assertNotIn("pl-target", down)  # only through the Plateau's triggering
        # the intake service serves Retail Banking, which is assigned to wp-platform; walking on through it would pull that in
        model = phase_ef_model()
        model["application"]["relationships"].append({"source": "asvc-intake", "type": "serving", "target": "ou-retail"})
        result = self.analyse(model, "asvc-intake")
        self.assertIn("ou-retail", ids(result["downstream"]))
        self.assertNotIn("wp-platform", ids(result["downstream"]))

    def test_trust_zones_channels_and_work_package_plateaus(self):
        model = phase_ef_model()
        element(model, "tsvc-hosting")["attributes"] = {"trust_zone": "Internal"}
        element(model, "app-portal")["channel"] = "Web"
        element(model, "app-kyc")["channels"] = ["Branch", "Web"]
        result = self.analyse(model, "app-kyc")
        self.assertEqual(result["trust_zones"], {"Internal": ["tsvc-hosting"]})
        self.assertEqual(result["channels"], {"Branch": ["app-kyc"], "Web": ["app-kyc"]})
        # wp-kyc completes towards pl-target, which the walk reaches anyway; from the Work Package alone it is a roadmap entry
        result = self.analyse(phase_ef_model(), "dlv-kyc", depth=1)
        roadmap = [r for r in category(result, "plateaus")["elements"] if r["direction"] == "roadmap"]
        self.assertEqual([(r["id"], r["work_packages"]) for r in roadmap], [("pl-target", ["wp-kyc"])])

    def test_output_is_deterministic(self):
        first = self.analyse(phase_ef_model(), "cap-kyc")
        model = phase_ef_model()
        for layer in model.values():
            layer.get("relationships", []).reverse()
        self.assertEqual(self.analyse(model, "cap-kyc"), first)


# ---------------------------------------------------------------- integration: the CLI


class ImpactCliTest(ImpactTestCase):
    def test_json_is_the_default_format(self):
        result = self.impact("app-kyc", model=phase_ef_model())
        self.assertTrue(result["ok"])
        self.assertEqual(result["element"]["id"], "app-kyc")
        self.assertIsNone(result["depth"])
        self.assertNotIn("initiative", result)
        self.assertEqual([c["key"] for c in result["summary"]], [c[0] for c in aea_model.IMPACT_CATEGORIES])

    def test_missing_id_exits_2_with_a_suggestion(self):
        self.write(phase_ef_model(), None)
        code, error = self.errors_of("impact", "app-kcy", "--repository", str(self.repo))
        self.assertEqual(code, 2)
        self.assertIn("'app-kcy' is not in the model", error["error"])
        self.assertIn("app-kyc", error["error"])
        code, error = self.errors_of("impact", "zzz-nothing-like-it", "--repository", str(self.repo))
        self.assertEqual(code, 2)
        self.assertNotIn("did you mean", error["error"])

    def test_bad_depth_exits_2(self):
        self.write(phase_ef_model(), None)
        code, error = self.errors_of("impact", "app-kyc", "--repository", str(self.repo), "--depth", "0")
        self.assertEqual(code, 2)
        self.assertIn("--depth", error["error"])

    def test_schema_errors_refuse_the_analysis(self):
        model = phase_ef_model()
        element(model, "app-kyc")["gap"] = "sideways"
        result = self.impact("app-kyc", model=model, code=1)
        self.assertFalse(result["ok"])
        self.assertIn("schema errors", result["reason"])

    def test_initiative_scope_leaves_out_other_initiatives_elements(self):
        model = tagged()  # app-kyc, wp-kyc, dlv-kyc and gap-kyc are kyc-uplift's; wp-platform, dlv-platform and hosting cloud-move's
        whole = self.impact("cap-kyc", model=model, manifest=REGISTRY)
        self.assertIn("app-kyc", ids(whole["upstream"]))
        scoped = self.impact("cap-kyc", "--initiative", "cloud-move")
        self.assertEqual(scoped["initiative"]["id"], "cloud-move")
        self.assertNotIn("app-kyc", ids(scoped["upstream"]))
        self.assertNotIn("gap-kyc", ids(scoped["upstream"]))
        kyc = self.impact("cap-kyc", "--initiative", "kyc-uplift")
        self.assertIn("app-kyc", ids(kyc["upstream"]))
        self.assertNotIn("tsvc-hosting", ids(kyc["upstream"]))

    def test_element_outside_the_initiative_scope_exits_2(self):
        self.write(tagged(), REGISTRY)
        code, error = self.errors_of("impact", "app-kyc", "--repository", str(self.repo), "--initiative", "cloud-move")
        self.assertEqual(code, 2)
        self.assertIn("not in the scope of initiative 'cloud-move'", error["error"])
        self.assertIn("kyc-uplift", error["error"])
        code, error = self.errors_of("impact", "app-kyc", "--repository", str(self.repo), "--initiative", "no-such-thing")
        self.assertEqual(code, 2)

    def test_text_and_markdown_formats(self):
        self.write(phase_ef_model(), None)
        code, text = self.raw("impact", "app-kyc", "--repository", str(self.repo), "--format", "text")
        self.assertEqual(code, 0)
        self.assertTrue(text.startswith("Impact of KYC Engine (app-kyc)"))
        self.assertIn("[upstream] data-customer", text)
        self.assertIn("app-kyc -realization-> cap-kyc", text)
        code, md = self.raw("impact", "app-kyc", "--repository", str(self.repo), "--format", "md", "--depth", "1")
        self.assertEqual(code, 0)
        self.assertTrue(md.startswith("# Impact of KYC Engine (`app-kyc`)"))
        self.assertIn("| Capabilities | — | Identity Verification `cap-kyc` |", md)
        self.assertIn("## Downstream: what depends on it", md)

    def test_out_writes_the_file_and_prints_a_summary(self):
        self.write(phase_ef_model(), None)
        for fmt, start in (("md", "# Impact of"), ("json", "{"), ("text", "Impact of")):
            out = self.repo / "views" / f"impact.{fmt}"
            code, summary = self.run_cli("impact", "app-kyc", "--repository", str(self.repo), "--format", fmt, "--out", str(out))
            self.assertEqual(code, 0)
            self.assertEqual((summary["out"], summary["format"]), (str(out), fmt))
            self.assertTrue(out.read_text(encoding="utf-8").startswith(start))
        self.assertEqual(json.loads((self.repo / "views" / "impact.json").read_text(encoding="utf-8"))["element"]["id"], "app-kyc")

    def test_example_repository(self):
        code, result = self.run_cli("impact", "app-idv-product", "--repository", str(EXAMPLE))
        self.assertEqual(code, 0)
        self.assertIn("wp-single-identity-verification", ids(result["upstream"]))
        self.assertIn("cap-identity-verification", ids(category(result, "capabilities")["elements"]))
        self.assertEqual(set(ids(category(result, "plateaus")["elements"])), {"pl-baseline", "pl-one-kyc-record", "pl-digital-onboarding"})


# ---------------------------------------------------------------- gate-check: element ids once each


class GateElementIdsTest(ImpactTestCase):
    def gate(self, model, *extra):
        self.write(model, None)
        _, result = self.run_cli("gate-check", "--repository", str(self.repo), *extra)
        return result

    def decisions(self, result, gate):
        g = next(g for g in result["gates"] if g["gate"] == gate)
        return next(i for i in g["items"] if i["check"] == "open-decisions")

    def test_unowned_decisions_about_one_element_name_it_once(self):
        model = phase_ef_model()
        model["implementation"]["open_questions"] = [
            {"about": "wp-kyc", "question": "Who funds the KYC automation?"},
            {"about": "wp-platform", "question": "Which hosting vendor?"},
            {"about": "wp-kyc", "question": "When does the KYC automation start?"},
        ]
        item = self.decisions(self.gate(model, "--gate", "ef"), "ef")
        self.assertEqual(item["status"], "fail")
        self.assertEqual(item["elements"], ["wp-kyc", "wp-platform"])
        self.assertIn("3 of 3 open decisions", item["detail"])  # the count is still of decisions, not of elements

    def test_owned_decisions_about_one_element_name_it_once(self):
        model = phase_ef_model()
        model["implementation"]["open_questions"] = [
            {"about": "wp-kyc", "question": "Who funds the KYC automation?", "owner": "CFO"},
            {"about": "wp-kyc", "question": "When does it start?", "owner": "COO"},
        ]
        item = self.decisions(self.gate(model, "--gate", "ef"), "ef")
        self.assertEqual((item["status"], item["elements"]), ("warn", ["wp-kyc"]))

    def test_gate_item_keeps_first_seen_order(self):
        item = aea_model.gate_item("x", "X", "warn", "d", ["b", "a", "b", "c", "a"])
        self.assertEqual(item["elements"], ["b", "a", "c"])
        self.assertNotIn("elements", aea_model.gate_item("x", "X", "pass", "d", []))


# ---------------------------------------------------------------- v2.3: aea_impact.py multi-hop typed-graph impact

aea_impact = aea_model.aea_impact
IMPACT_PUBLIC = ("analyze_impact", "format_impact_markdown", "impact_analysis", "impact_category", "impact_graph", "impact_walk",
                 "impact_markdown", "impact_text", "impact_path_text", "trust_zone", "data_classification", "is_pii",
                 "element_property", "IMPACT_CATEGORIES", "IMPACT_PROVIDER_END", "IMPACT_TERMINAL_TYPES", "IMPACT_FORMATS",
                 "IMPACT_CLASSIFICATIONS", "IMPACT_DIRECTIONS", "STRONG_RELATIONSHIPS", "WEAK_RELATIONSHIPS", "DEFAULT_MAX_DEPTH",
                 "dependency_ends", "evidence_status_of", "IMPACT_DIRECTION_SEMANTICS", "EVIDENCE_STATUSES")


def graph_model() -> dict:
    """A plain mapping: A serves B, B flows to C, C triggers A (a cycle), A is associated with D, D and C serve E, F realizes
    A, and B accesses a data object the model lacks (so, by dependency, that dangling end is upstream of B). Zones: A internal, B and C dmz, E restricted (under attributes)."""
    return {
        "elements": [
            {"id": "A", "name": "Alpha", "type": "Application Component", "_layer": "application", "trust_zone": "internal"},
            {"id": "B", "name": "Beta", "type": "Application Service", "_layer": "application", "trust_zone": "dmz"},
            {"id": "C", "name": "Gamma", "type": "Business Process", "_layer": "business", "trust_zone": "dmz"},
            {"id": "D", "name": "Delta", "type": "Capability", "_layer": "strategy", "evidence": "unknown"},
            {"id": "E", "name": "Customer record", "type": "Data Object", "_layer": "application", "pii": True,
             "attributes": {"data_classification": "Confidential", "trust_zone": "restricted"}},
            {"id": "F", "name": "Host", "type": "Node", "_layer": "technology"},
            {"id": "G", "name": "Ledger", "type": "Business Object", "_layer": "business"},
        ],
        "relationships": [
            {"source": "A", "type": "serving", "target": "B"},
            {"source": "B", "type": "flow", "target": "C", "evidence": "unknown"},
            {"source": "C", "type": "triggering", "target": "A"},
            {"source": "A", "type": "association", "target": "D"},
            {"source": "D", "type": "serving", "target": "E"},
            {"source": "C", "type": "serving", "target": "E"},
            {"source": "F", "type": "realization", "target": "A"},
            {"source": "B", "type": "access", "target": "GHOST"},
        ],
        "processes": [
            {"id": "PR10", "name": "Plan", "level": "L1", "capabilities": ["D"]},
            {"id": "PR2", "name": "Run", "level": "L1", "applications": ["A", "G"]},
            {"id": "PR3", "name": "Host", "level": "L1", "capabilities": ["F"]},
        ],
        "adrs": [
            {"id": "ADR10", "title": "Encrypt records", "status": "accepted", "governs": ["E"]},
            {"id": "ADR2", "title": "Alpha stays", "status": "accepted", "affects": "A"},
            {"id": "ADR3", "title": "Host choice", "status": "proposed", "governs": ["F"]},
        ],
    }


def by_id(result) -> dict:
    return {r["id"]: r for bucket in result["impacted"].values() for r in bucket}


class ImpactFacadeTest(unittest.TestCase):
    def test_public_names_are_re_exported_by_identity(self):
        for public in IMPACT_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_impact, public), public)

    def test_module_never_imports_aea_model(self):
        source = Path(aea_impact.__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertNotIn("\r\n", source)

    def test_registered_in_bmod_toml_at_2_4_0(self):
        toml = (base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml").read_text(encoding="utf-8")
        self.assertIn('"scripts/aea_impact.py"', toml)
        self.assertIn('version = "3.1.1"', toml)


class AnalyzeImpactTest(unittest.TestCase):
    def test_downstream_classification_and_paths(self):
        result = aea_impact.analyze_impact(graph_model(), "A", direction="downstream", include_processes=False, include_adrs=False)
        self.assertTrue(result["ok"])
        self.assertEqual(ids(result["impacted"]["direct"]), ["B"])
        self.assertEqual(ids(result["impacted"]["indirect"]), ["C", "E"])  # E: strong hop 3 beats weak hop 2
        self.assertEqual(ids(result["impacted"]["potential"]), ["D"])
        self.assertEqual(ids(result["impacted"]["unknown"]), [])  # B -access-> GHOST: GHOST is B's provider, upstream
        found = by_id(result)
        self.assertEqual((found["E"]["hop"], [s["to"] for s in found["E"]["path"]]), (3, ["B", "C", "E"]))
        self.assertEqual(found["B"]["path"], [{"from": "A", "to": "B", "relationship_type": "serving", "direction": "downstream"}])
        self.assertEqual((found["B"]["name"], found["B"]["type"], found["B"]["layer"]), ("Beta", "Application Service", "application"))
        self.assertNotIn("F", found)  # F realizes A: incoming, so upstream only
        self.assertNotIn("A", found)  # a target is never its own impact, even round the cycle
        self.assertEqual(result["counts"], {"direct": 1, "indirect": 2, "potential": 1, "unknown": 0, "total": 4})
        self.assertEqual(result["direction_semantics"], "dependency")

    def test_unverified_flags_unknown_evidence_on_element_or_path(self):
        found = by_id(aea_impact.analyze_impact(graph_model(), ["A"], direction="downstream"))
        self.assertTrue(found["D"]["unverified"])  # the element says evidence: unknown
        self.assertTrue(found["C"]["unverified"])  # the B -flow-> C hop says evidence: unknown
        self.assertFalse(found["B"]["unverified"])
        self.assertTrue(by_id(aea_impact.analyze_impact(graph_model(), ["A"], direction="both"))["GHOST"]["unverified"])

    def test_upstream_and_both(self):
        up = aea_impact.analyze_impact(graph_model(), "A", direction="upstream")
        self.assertEqual(ids(up["impacted"]["direct"]), ["C", "F"])
        self.assertEqual(ids(up["impacted"]["indirect"]), ["B"])
        self.assertEqual(ids(up["impacted"]["unknown"]), ["GHOST"])  # A <- C <- B <- GHOST (B accesses it): 3 hops up
        self.assertEqual(by_id(up)["C"]["path"][0]["direction"], "upstream")
        both = aea_impact.analyze_impact(graph_model(), "A", direction="both")
        self.assertEqual(ids(both["impacted"]["direct"]), ["B", "C", "F"])  # C now one hop away over triggering

    def test_max_depth_cuts_off(self):
        result = aea_impact.analyze_impact(graph_model(), "A", max_depth=1, direction="downstream")
        self.assertEqual(sorted(by_id(result)), ["B", "D", "G"])  # G: a potential cross-reference through process PR2
        self.assertEqual(result["max_depth"], 1)
        two = by_id(aea_impact.analyze_impact(graph_model(), "A", max_depth=2, direction="downstream"))
        self.assertEqual(two["E"]["classification"], "potential")  # only the weak A -association-> D -serving-> E fits

    def test_cycle_terminates_at_any_depth(self):
        model = {"elements": [{"id": x, "name": x, "type": "Node"} for x in "ABC"],
                 "relationships": [{"source": "A", "type": "flow", "target": "B"}, {"source": "B", "type": "flow", "target": "C"},
                                   {"source": "C", "type": "flow", "target": "A"}]}
        result = aea_impact.analyze_impact(model, "A", max_depth=500)
        self.assertEqual(sorted(by_id(result)), ["B", "C"])
        self.assertEqual(by_id(result)["C"]["hop"], 1)  # upstream over C -flow-> A

    def test_cross_layer_processes_and_adrs_sorted_naturally(self):
        result = aea_impact.analyze_impact(graph_model(), "A", direction="downstream")
        self.assertEqual(ids(result["affected_processes"]), ["PR2", "PR10"])
        self.assertEqual(result["affected_processes"][1]["matched"], ["D"])
        self.assertEqual(ids(result["affected_adrs"]), ["ADR2", "ADR10"])
        self.assertEqual(result["affected_adrs"][0]["status"], "accepted")
        g = by_id(result)["G"]
        self.assertEqual((g["classification"], g["path"][0]["via"], g["path"][0]["relationship_type"]), ("potential", "PR2", "process-reference"))
        off = aea_impact.analyze_impact(graph_model(), "A", direction="downstream", include_processes=False, include_adrs=False)
        self.assertEqual((off["affected_processes"], off["affected_adrs"]), ([], []))
        self.assertNotIn("G", by_id(off))

    def test_trust_zone_crossings(self):
        result = aea_impact.analyze_impact(graph_model(), "A", direction="downstream")
        crossings = [(c["from_id"], c["to_id"], c["from_zone"], c["to_zone"], c["relationship_type"], c["hop"]) for c in result["trust_zone_crossings"]]
        # B -flow-> C stays in dmz; D -serving-> E has no zone on D: neither is a crossing. C -triggering-> A leads back
        # into the target, but the edge is still traversed and still crosses from dmz to internal.
        self.assertEqual(crossings, [("A", "B", "internal", "dmz", "serving", 1), ("C", "A", "dmz", "internal", "triggering", 3),
                                     ("C", "E", "dmz", "restricted", "serving", 3)])
        model = graph_model()
        for el in model["elements"]:
            el.pop("trust_zone", None)
            el.pop("attributes", None)
        self.assertEqual(aea_impact.analyze_impact(model, "A")["trust_zone_crossings"], [])

    def test_data_lineage_and_pii(self):
        model = graph_model()
        model["elements"].append({"id": "H", "name": "Vault", "type": "Node", "data_classification": "restricted"})
        model["relationships"].append({"source": "A", "type": "assignment", "target": "H"})
        lineage = aea_impact.analyze_impact(model, "A", direction="downstream")["data_lineage"]
        self.assertEqual(ids(lineage), ["H", "E"])  # by hop, then id
        e = lineage[1]
        self.assertEqual((e["pii"], e["data_classification"], e["trust_zone"], e["hop"]), (True, "confidential", "restricted", 3))
        self.assertEqual([s["to"] for s in e["path"]], ["B", "C", "E"])
        self.assertEqual((lineage[0]["pii"], lineage[0]["data_classification"]), (False, "restricted"))
        # a public, non-PII node is not lineage; a target holding data is, at hop 0
        self.assertEqual(ids(aea_impact.analyze_impact(model, "E", max_depth=1)["data_lineage"]), ["E"])

    def test_deterministic_and_input_untouched(self):
        model = graph_model()
        before = json.dumps(model, sort_keys=True)
        first = aea_impact.analyze_impact(model, ["B", "A", "A"])
        self.assertEqual(json.dumps(model, sort_keys=True), before)
        self.assertEqual(json.dumps(aea_impact.analyze_impact(model, ["A", "B"])), json.dumps(first))
        self.assertEqual(first["targets"], ["A", "B"])
        first["impacted"]["direct"][0]["path"].append("x")  # results share nothing with each other or the input
        self.assertEqual(json.dumps(model, sort_keys=True), before)

    def test_unknown_targets_and_empty_models(self):
        result = aea_impact.analyze_impact(graph_model(), ["NOPE", "A"])
        self.assertTrue(result["ok"])
        self.assertEqual((result["targets"], result["unknown_targets"]), (["A"], ["NOPE"]))
        nope = by_id(result)["NOPE"]
        self.assertEqual((nope["classification"], nope["hop"], nope["path"], nope["name"]), ("unknown", 0, [], None))
        for empty in ({}, {"elements": [], "relationships": []}, {"elements": None, "processes": "x"}):
            result = aea_impact.analyze_impact(empty, ["X"])
            self.assertTrue(result["ok"])
            self.assertEqual((result["unknown_targets"], result["counts"]["total"], result["data_lineage"]), (["X"], 1, []))
        self.assertEqual(aea_impact.analyze_impact({}, [])["counts"]["total"], 0)

    def test_bad_arguments_return_structured_errors(self):
        for depth in (0, -1, "3", True, 1.5):
            result = aea_impact.analyze_impact(graph_model(), "A", max_depth=depth)
            self.assertEqual(result["ok"], False, depth)
            self.assertIn("max_depth", result["error"])
        self.assertIn("direction", aea_impact.analyze_impact(graph_model(), "A", direction="sideways")["error"])
        self.assertIn("Error:", aea_impact.format_impact_markdown({"ok": False, "error": "bad"}))

    def test_markdown_sections(self):
        text = aea_impact.format_impact_markdown(aea_impact.analyze_impact(graph_model(), ["A", "NOPE"], direction="downstream"))
        for heading in ("# Impact analysis", "## Direct (1)", "## Indirect (2)", "## Potential (2)", "## Unknown (1)",
                        "## Trust zone crossings", "## Data lineage and PII exposure", "## Affected processes", "## Affected ADRs"):
            self.assertIn(heading, text)
        self.assertIn("Not in the model: `NOPE`", text)
        self.assertIn("`D` (unverified)", text)
        self.assertLess(text.index("`PR2`"), text.index("`PR10`"))
        self.assertTrue(text.endswith("\n") and "\r" not in text)


# ---------------------------------------------------------------- v2.6 slice 1: one direction contract


def contract_model() -> dict:
    """The four types whose provider is the target, one each: app accesses data, whole is composed of part, special
    specializes general, whole aggregates bit."""
    return {"elements": [{"id": i, "name": i, "type": "Node"} for i in ("app", "data", "whole", "part", "special", "general", "bit")],
            "relationships": [{"source": "app", "type": "access", "target": "data"},
                              {"source": "whole", "type": "composition", "target": "part"},
                              {"source": "special", "type": "specialization", "target": "general"},
                              {"source": "whole", "type": "aggregation", "target": "bit"}]}


class DirectionContractTest(unittest.TestCase):
    def test_dependency_ends_for_every_listed_type(self):
        for kind in ("serving", "realization", "assignment", "triggering", "flow", "influence", "association"):
            self.assertEqual(aea_impact.dependency_ends({"source": "s", "type": kind, "target": "t"}), ("s", "t"), kind)
        for kind in ("access", "composition", "aggregation", "specialization"):
            self.assertEqual(aea_impact.dependency_ends({"source": "s", "type": kind, "target": "t"}), ("t", "s"), kind)
        self.assertEqual(aea_impact.dependency_ends({"source": "s", "type": "made-up", "target": "t"}), ("s", "t"))
        self.assertEqual(aea_impact.dependency_ends({"source": "s", "target": "t"}), ("s", "t"))
        self.assertEqual(aea_impact.IMPACT_DIRECTION_SEMANTICS, "dependency")

    def test_table_covers_every_strong_and_weak_type(self):
        for kind in aea_impact.STRONG_RELATIONSHIPS + aea_impact.WEAK_RELATIONSHIPS:
            self.assertIn(kind, aea_impact.IMPACT_PROVIDER_END, kind)

    def test_reversed_types_run_from_provider_to_dependent(self):
        def reached(start, direction):
            return sorted(by_id(aea_impact.analyze_impact(contract_model(), start, direction=direction)))
        self.assertEqual(reached("data", "downstream"), ["app"])  # the accessor depends on the data
        self.assertEqual(reached("app", "downstream"), [])
        self.assertEqual(reached("app", "upstream"), ["data"])
        self.assertEqual(reached("part", "downstream"), ["whole"])
        self.assertEqual(reached("bit", "downstream"), ["whole"])
        self.assertEqual(reached("whole", "upstream"), ["bit", "part"])
        self.assertEqual(reached("general", "downstream"), ["special"])
        self.assertEqual(reached("special", "downstream"), [])
        step = by_id(aea_impact.analyze_impact(contract_model(), "data", direction="downstream"))["app"]["path"]
        self.assertEqual(step, [{"from": "data", "to": "app", "relationship_type": "access", "direction": "downstream"}])

    def test_both_keeps_its_result_sets(self):
        # `both` lets each hop go either way, so the dependency contract only relabels steps over reversed types.
        both = aea_impact.analyze_impact(graph_model(), "A", direction="both", include_processes=False, include_adrs=False)
        self.assertEqual({b: [(r["id"], r["hop"]) for r in rows] for b, rows in both["impacted"].items()},
                         {"direct": [("B", 1), ("C", 1), ("F", 1)], "indirect": [("E", 2), ("D", 3)], "potential": [],
                          "unknown": [("GHOST", 2)]})
        self.assertEqual([s["direction"] for s in by_id(both)["GHOST"]["path"]], ["downstream", "upstream"])

    def test_both_engines_agree_one_hop_out(self):
        pack, model, _ = aea_model.load(str(EXAMPLE), None)
        for eid in sorted(model.elements):
            single = aea_model.impact_analysis(model, pack, eid, 1)
            for direction in ("upstream", "downstream"):
                multi = aea_impact.analyze_impact(model, [eid], 1, direction, include_processes=False, include_adrs=False)
                walked = {r["id"] for c in ("direct", "indirect", "potential") for r in multi["impacted"][c]}
                self.assertEqual({i["id"] for i in single[direction]}, walked, (eid, direction))


# ---------------------------------------------------------------- v2.6 slice 1: evidence on impact rows

EVIDENCE_TODAY = "2026-12-16"


def evidence_model() -> dict:
    """T serves V, I, M, X and O; V serves S. Element evidence: V verified (current), I inferred, S assumed, M none, X an
    invalid value, O verified but gathered 2025-01-01 (stale at a 365-day window); the T -serving-> M hop is assumed."""
    return {
        "elements": [
            {"id": "T", "name": "Target", "type": "Application Component", "evidence": "verified"},
            {"id": "V", "name": "Verified", "type": "Application Service", "evidence": "verified", "evidence_as_of": "2026-01-01"},
            {"id": "I", "name": "Inferred", "type": "Application Service", "evidence": "inferred"},
            {"id": "S", "name": "Assumed", "type": "Business Process", "evidence": "assumed"},
            {"id": "M", "name": "Missing", "type": "Business Process"},
            {"id": "X", "name": "Odd", "type": "Business Process", "evidence": "guess"},
            {"id": "O", "name": "Old", "type": "Business Process", "evidence": "verified", "evidence_as_of": "2025-01-01"},
        ],
        "relationships": [
            {"source": "T", "type": "serving", "target": "V", "evidence": "verified"},
            {"source": "T", "type": "serving", "target": "I", "evidence": "verified"},
            {"source": "V", "type": "serving", "target": "S", "evidence": "verified"},
            {"source": "T", "type": "serving", "target": "M", "evidence": "assumed"},
            {"source": "T", "type": "serving", "target": "X", "evidence": "verified"},
            {"source": "T", "type": "serving", "target": "O", "evidence": "verified", "evidence_as_of": "2026-06-01"},
        ],
        "manifest": {"max_evidence_age_days": 365},
    }


def strip_evidence(model: dict) -> dict:
    model = copy.deepcopy(model)
    for item in model.get("elements", []) + model.get("relationships", []):
        for key in ("evidence", "evidence_as_of", "validation", "verified_by", "verified_date"):
            item.pop(key, None)
    return model


class ImpactEvidenceTest(unittest.TestCase):
    def found(self, model=None, **kw):
        kw.setdefault("today", EVIDENCE_TODAY)
        kw.setdefault("direction", "downstream")
        return by_id(aea_impact.analyze_impact(evidence_model() if model is None else model, "T", **kw))

    def test_status_of_one_item(self):
        for value, status in (("verified", "verified"), ("inferred", "inferred"), ("assumed", "assumed"), ("unknown", "unknown"),
                              (None, "missing"), ("guess", "unknown"), ("missing", "unknown"), (3, "unknown")):
            item = {} if value is None else {"evidence": value}
            self.assertEqual(aea_impact.evidence_status_of(item), status, value)
        self.assertEqual(aea_impact.evidence_status_of(None), "unknown")
        self.assertEqual(aea_impact.EVIDENCE_STATUSES, ("verified", "inferred", "assumed", "missing", "unknown"))

    def test_weakest_status_and_flags_across_element_and_path(self):
        rows = self.found()
        got = {eid: (r["evidence_status"], r["evidence_flags"]) for eid, r in rows.items()}
        self.assertEqual(got, {"V": ("verified", []), "I": ("inferred", ["inferred"]), "S": ("assumed", ["assumed"]),
                               "M": ("missing", ["assumed", "missing"]), "X": ("unknown", ["unknown"]),
                               "O": ("verified", ["stale"])})
        self.assertEqual(rows["S"]["path_evidence"], [{"status": "verified", "stale": False}, {"status": "verified", "stale": False}])
        self.assertEqual(rows["O"]["element_evidence"], {"status": "verified", "stale": True, "as_of": "2025-01-01"})
        self.assertEqual(rows["V"]["element_evidence"], {"status": "verified", "stale": False, "as_of": "2026-01-01"})
        self.assertEqual(rows["M"]["element_evidence"], {"status": "missing", "stale": False, "as_of": None})

    def test_evidence_never_changes_the_bucket_or_unverified(self):
        rows = self.found()
        plain = self.found(strip_evidence(evidence_model()))
        for eid, row in rows.items():
            self.assertEqual((row["classification"], row["hop"], row["path"]), (plain[eid]["classification"], plain[eid]["hop"], plain[eid]["path"]), eid)
        # `unverified` keeps its pre-v2.6 meaning: a literal `evidence: unknown` (or a dangling end), nothing else
        self.assertEqual({eid: r["unverified"] for eid, r in rows.items()}, {e: False for e in rows})
        self.assertEqual({r["evidence_status"] for r in plain.values()}, {"missing"})

    def test_staleness_window(self):
        self.assertEqual(self.found(max_evidence_age=1000)["O"]["evidence_flags"], [])
        model = evidence_model()
        model["manifest"] = {"max_evidence_age_days": 1000}
        self.assertEqual(self.found(model)["O"]["evidence_flags"], [])
        model["manifest"] = {}
        self.assertEqual(self.found(model)["O"]["evidence_flags"], ["stale"])  # the default window, 365 days
        model = evidence_model()
        model["elements"][1]["evidence_as_of"] = "2026-12-06"  # ten days before EVIDENCE_TODAY
        self.assertFalse(self.found(model, max_evidence_age=10)["V"]["element_evidence"]["stale"])  # exactly the limit
        self.assertTrue(self.found(model, max_evidence_age=9)["V"]["element_evidence"]["stale"])
        model["relationships"][0]["evidence_as_of"] = "2020-01-01"  # a stale hop flags the row too
        v = self.found(model)["V"]
        self.assertEqual((v["evidence_status"], v["evidence_flags"], v["path_evidence"]), ("verified", ["stale"], [{"status": "verified", "stale": True}]))

    def test_dangling_ends_unknown_targets_and_cross_references(self):
        up = by_id(aea_impact.analyze_impact(graph_model(), "A", direction="upstream", today=EVIDENCE_TODAY))
        ghost = up["GHOST"]
        self.assertEqual((ghost["evidence_status"], ghost["element_evidence"]), ("unknown", None))
        self.assertEqual(ghost["evidence_flags"], ["missing", "unknown"])  # the B -flow-> C hop says unknown, the rest nothing
        self.assertEqual(len(ghost["path_evidence"]), len(ghost["path"]))
        found = by_id(aea_impact.analyze_impact(graph_model(), ["A", "NOPE"], today=EVIDENCE_TODAY))
        self.assertEqual((found["NOPE"]["evidence_status"], found["NOPE"]["element_evidence"], found["NOPE"]["path_evidence"]),
                         ("unknown", None, []))
        g = found["G"]  # a co-mention in process PR2: the step is not a relationship
        self.assertEqual((g["path_evidence"], g["evidence_status"], g["evidence_flags"]), ([{"status": None, "stale": False}], "missing", ["missing"]))

    def test_bad_today_and_window_are_structured_errors(self):
        for kw in ({"today": "yesterday"}, {"today": "2026-02-30"}, {"max_evidence_age": 0}, {"max_evidence_age": True},
                   {"max_evidence_age": "30"}):
            result = aea_impact.analyze_impact(evidence_model(), "T", **kw)
            self.assertEqual(result["ok"], False, kw)

    def test_deterministic_for_a_fixed_date_and_input_untouched(self):
        model = evidence_model()
        before = json.dumps(model, sort_keys=True)
        first = aea_impact.analyze_impact(model, "T", today=EVIDENCE_TODAY)
        self.assertEqual(json.dumps(aea_impact.analyze_impact(model, "T", today=EVIDENCE_TODAY)), json.dumps(first))
        self.assertEqual(json.dumps(model, sort_keys=True), before)

    def test_markdown_evidence_column_only_when_evidence_is_used(self):
        text = aea_impact.format_impact_markdown(aea_impact.analyze_impact(evidence_model(), "T", today=EVIDENCE_TODAY))
        self.assertIn("| Hop | Element | Type | Evidence | Path |", text)
        self.assertIn("| assumed, missing |", text)
        self.assertIn("| stale |", text)
        plain = aea_impact.format_impact_markdown(aea_impact.analyze_impact(strip_evidence(evidence_model()), "T", today=EVIDENCE_TODAY))
        self.assertNotIn("Evidence", plain)
        self.assertIn("| Hop | Element | Type | Path |", plain)

    def test_evidence_module_never_imports_impact(self):
        source = (Path(aea_impact.__file__).resolve().parent / "aea_evidence.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_impact\b", source, re.MULTILINE))
        self.assertNotIn("aea_impact", source)


class ImpactTargetCliTest(ImpactTestCase):
    def test_json_target_on_a_checked_model(self):
        self.write(phase_ef_model(), None)
        rc, result = self.run_cli("impact", "--repository", str(self.repo), "--target", "app-kyc,nope", "--direction", "downstream", "--max-depth", "1")
        self.assertEqual(rc, 0, result)
        self.assertEqual((result["targets"], result["unknown_targets"], result["direction"], result["max_depth"]), (["app-kyc"], ["nope"], "downstream", 1))
        self.assertEqual(ids(result["impacted"]["direct"]), ["cap-kyc", "pl-target"])  # what depends on app-kyc
        self.assertNotIn("data-customer", ids(result["data_lineage"]))  # app-kyc accesses it: a provider, so upstream
        self.assertTrue(all(r["hop"] == 1 for r in result["impacted"]["direct"]))
        rc, up = self.run_cli("impact", "--repository", str(self.repo), "--target", "app-kyc", "--direction", "upstream", "--max-depth", "1")
        self.assertEqual(rc, 0, up)
        self.assertIn("data-customer", ids(up["impacted"]["direct"]))
        self.assertIn("data-customer", ids(up["data_lineage"]))  # a Data Entity, a Data Object by the rule pack

    def test_md_target_and_out(self):
        self.write(phase_ef_model(), None)
        rc, text = self.raw("impact", "--repository", str(self.repo), "--target", "app-kyc", "--format", "md")
        self.assertEqual(rc, 0, text)
        self.assertTrue(text.startswith("# Impact analysis"))
        self.assertIn("## Direct", text)
        out = self.repo / "views" / "impact.md"
        rc, summary = self.run_cli("impact", "--repository", str(self.repo), "--target", "app-kyc", "--format", "md", "--out", str(out))
        self.assertEqual((rc, summary["targets"], summary["out"]), (0, ["app-kyc"], str(out)))
        self.assertEqual(out.read_text(encoding="utf-8"), text)

    def test_refusals_exit_2(self):
        self.write(phase_ef_model(), None)
        for argv in (("impact", "--repository", str(self.repo)),
                     ("impact", "app-kyc", "--repository", str(self.repo), "--target", "app-kyc"),
                     ("impact", "--repository", str(self.repo), "--target", "app-kyc", "--format", "text"),
                     ("impact", "--repository", str(self.repo), "--target", "app-kyc", "--max-depth", "0")):
            code, err = self.errors_of(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("error", json.dumps(err).lower())

    def test_optional_sensitivity_fields_add_no_findings(self):
        self.write(phase_ef_model(), None)
        _, plain = self.run_cli("check", "--repository", str(self.repo))
        model = phase_ef_model()
        for layer in model.values():
            for el in layer.get("elements", []):
                el.update({"trust_zone": "internal", "data_classification": "confidential", "pii": True})
        self.write(model, None)
        _, tagged_result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(tagged_result["findings"], plain["findings"])


# ---------------------------------------------------------------- v2.3 slice 2: help, exit codes, JSON, validation


def with_props(model: dict, eid: str, **props) -> dict:
    """`model` with `props` set on element `eid` (an `attributes` key merges into its attributes)."""
    for layer in model.values():
        for el in layer.get("elements", []):
            if el["id"] == eid:
                attributes = props.pop("attributes", None)
                el.update(props)
                if attributes is not None:
                    el["attributes"] = {**(el.get("attributes") or {}), **attributes}
                return model
    raise KeyError(eid)


class ImpactHelpTest(unittest.TestCase):
    def help_text(self) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as exited:
            aea_model.main(["impact", "--help"])
        self.assertEqual(exited.exception.code, 0)
        return " ".join(out.getvalue().split())  # argparse wraps option help to the terminal width (COLUMNS)

    def test_help_states_one_dependency_direction_rule(self):
        text = self.help_text()
        self.assertIn("Both forms follow one dependency direction rule (v2.6), not the arrow as written", text)
        self.assertNotIn("Follows each relationship as written", text)
        self.assertIn("access, composition, aggregation and specialization run target -> source", text)
        self.assertIn("list data UPSTREAM", text)
        self.assertNotIn("lists data DOWNSTREAM", text)
        self.assertIn("the same dependency direction as the single-element form", text)  # --direction agrees with it
        self.assertIn("direction_semantics: dependency", text)
        self.assertIn("--as-of", text)

    def test_help_documents_exit_codes_and_examples(self):
        text = self.help_text()
        self.assertIn("exit codes:", text)
        self.assertIn("no --target id in the model", text)
        self.assertIn("--target app-kyc,data-customer --direction downstream", text)

    def test_module_docstring_points_to_the_help(self):
        self.assertIn("if none is in the model it exits 2", aea_model.__doc__)


class ImpactTargetEdgeCaseTest(ImpactTestCase):
    def test_all_targets_unknown_exits_2_with_suggestions(self):
        self.write(phase_ef_model(), None)
        code, err = self.errors_of("impact", "--repository", str(self.repo), "--target", "app-kycc,zzz-nothing")
        self.assertEqual(code, 2)
        self.assertIn("no --target id is in the model", err["error"])
        self.assertIn("'app-kycc' (did you mean app-kyc", err["error"])
        self.assertIn("'zzz-nothing'", err["error"])

    def test_one_known_target_is_enough_for_exit_0(self):
        self.write(phase_ef_model(), None)
        rc, result = self.run_cli("impact", "--repository", str(self.repo), "--target", "nope,app-kyc,nope")
        self.assertEqual(rc, 0, result)
        self.assertEqual((result["ok"], result["targets"], result["unknown_targets"]), (True, ["app-kyc"], ["nope"]))
        self.assertEqual(ids(result["impacted"]["unknown"]), ["nope"])

    def test_targets_outside_the_initiative_scope_exit_2(self):
        self.write(tagged(), REGISTRY)
        code, err = self.errors_of("impact", "--repository", str(self.repo), "--initiative", "kyc-uplift", "--target", "tsvc-hosting")
        self.assertEqual(code, 2)
        self.assertIn("'tsvc-hosting' is not in the scope of initiative 'kyc-uplift'", err["error"])

    def test_mixed_form_flags_exit_2(self):
        self.write(phase_ef_model(), None)
        for argv, message in ((("--target", "app-kyc", "--depth", "2"), "--depth is for the single-element form"),
                              (("app-kyc", "--direction", "upstream"), "go with --target"),
                              (("app-kyc", "--max-depth", "2"), "go with --target"),
                              (("app-kyc", "--as-of", "2026-12-16"), "--as-of goes with --target"),
                              (("--target", "app-kyc", "--as-of", "yesterday"), "--as-of must be a YYYY-MM-DD date"),
                              (("--target", " , "), "name an element id")):
            code, err = self.errors_of("impact", "--repository", str(self.repo), *argv)
            self.assertEqual(code, 2, argv)
            self.assertIn(message, err["error"], argv)

    def test_single_element_form_unchanged_by_the_new_defaults(self):
        self.write(phase_ef_model(), None)
        rc, result = self.run_cli("impact", "app-kyc", "--repository", str(self.repo), "--depth", "1")
        self.assertEqual(rc, 0, result)
        self.assertIn("data-customer", ids(result["upstream"]))  # dependency rule: the accessor depends on the data
        self.assertNotIn("evidence_status", json.dumps(result))  # the evidence summary is a --target addition only

    def test_as_of_fixes_evidence_staleness(self):
        model = phase_ef_model()
        for layer in model.values():
            for el in layer.get("elements", []):
                if el["id"] == "cap-kyc":
                    el.update({"evidence": "inferred", "evidence_as_of": "2025-01-01"})
        self.write(model, None)
        argv = ("impact", "--repository", str(self.repo), "--target", "app-kyc", "--direction", "downstream", "--max-depth", "1")
        rc, early = self.run_cli(*argv, "--as-of", "2025-06-01")
        self.assertEqual(rc, 0, early)
        rc, late = self.run_cli(*argv, "--as-of", "2026-12-16")
        self.assertEqual(rc, 0, late)
        # the app-kyc -> cap-kyc relationship states no evidence, so the path adds `missing` on both dates
        self.assertEqual(by_id(early)["cap-kyc"]["evidence_flags"], ["inferred", "missing"])
        self.assertEqual(by_id(late)["cap-kyc"]["evidence_flags"], ["inferred", "missing", "stale"])
        self.assertEqual((by_id(early)["cap-kyc"]["element_evidence"]["stale"], by_id(late)["cap-kyc"]["element_evidence"]["stale"]), (False, True))
        self.assertEqual(by_id(late)["cap-kyc"]["classification"], by_id(early)["cap-kyc"]["classification"])
        self.assertEqual(self.raw(*argv, "--as-of", "2026-12-16"), self.raw(*argv, "--as-of", "2026-12-16"))

    def test_json_is_the_default_and_matches_explicit_json(self):
        self.write(phase_ef_model(), None)
        argv = ("impact", "--repository", str(self.repo), "--target", "app-kyc,data-customer", "--direction", "downstream", "--max-depth", "2")
        _, default_text = self.raw(*argv)
        rc, explicit_text = self.raw(*argv, "--format", "json")
        self.assertEqual(rc, 0)
        self.assertEqual(default_text, explicit_text)
        result = json.loads(explicit_text)
        self.assertEqual(set(result), {"ok", "repository", "targets", "unknown_targets", "max_depth", "direction", "direction_semantics",
                                       "counts", "impacted", "trust_zone_crossings", "data_lineage", "affected_processes", "affected_adrs"})
        self.assertEqual(result["direction_semantics"], "dependency")
        self.assertEqual(set(result["impacted"]), set(aea_model.IMPACT_CLASSIFICATIONS))
        self.assertEqual(result["counts"]["total"], sum(len(v) for v in result["impacted"].values()))
        self.assertEqual(result["targets"], ["app-kyc", "data-customer"])
        self.assertNotIn("data-customer", by_id(result))  # a target is never listed as impacted by another target
        self.assertIn("info-customer", ids(result["impacted"]["direct"]))

    def test_out_summary_lists_unknown_targets(self):
        self.write(phase_ef_model(), None)
        out = self.repo / "views" / "impact.json"
        rc, summary = self.run_cli("impact", "--repository", str(self.repo), "--target", "app-kyc,nope", "--out", str(out))
        self.assertEqual((rc, summary["targets"], summary["unknown_targets"], summary["format"]), (0, ["app-kyc"], ["nope"], "json"))
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["unknown_targets"], ["nope"])
        self.assertNotIn(b"\r\n", out.read_bytes())


class SensitivityValidationTest(ImpactTestCase):
    def test_valid_values_anywhere_are_silent(self):
        for element in ({"trust_zone": "Public cloud (non-CDE)", "data_classification": "Confidential", "pii": True},
                        {"attributes": {"zone": "dmz", "data_classification": "public", "pii": False}},
                        {"trust_zone": "internal", "attributes": {"trust_zone": "internal"}},
                        {"trust_zone": "", "data_classification": None, "pii": None}, {}):
            self.assertEqual(aea_model.sensitivity_problems(element), ([], []), element)

    def test_type_errors(self):
        errors, warnings = aea_model.sensitivity_problems({"trust_zone": 3, "attributes": {"zone": ["a"]}, "data_classification": {"x": 1}, "pii": "maybe"})
        self.assertEqual(warnings, [])
        self.assertEqual(len(errors), 4, errors)
        self.assertTrue(errors[0].startswith("`trust_zone` must be text"))
        self.assertTrue(any(e.startswith("`attributes.zone` must be text") for e in errors))
        self.assertTrue(any(e.startswith("`data_classification` must be text") for e in errors))
        self.assertTrue(any(e.startswith("`pii` must be true or false") for e in errors))
        self.assertEqual(aea_model.sensitivity_problems({"pii": 1})[0], ["`pii` must be true or false, not 1"])

    def test_value_warnings(self):
        _, warnings = aea_model.sensitivity_problems({"data_classification": "secret", "attributes": {"pii": "yes"}})
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("`data_classification` is 'secret'", warnings[0])
        self.assertIn("`attributes.pii` is the text 'yes'; write it unquoted as true", warnings[1])
        _, warnings = aea_model.sensitivity_problems({"trust_zone": "dmz", "attributes": {"zone": "internal"}})
        self.assertEqual(len(warnings), 1)
        self.assertIn("trust zone declared differently", warnings[0])

    def test_check_reports_errors_and_warnings_per_element(self):
        model = with_props(phase_ef_model(), "app-kyc", pii="maybe")
        model = with_props(model, "data-customer", data_classification="secret", attributes={"pii": "no"})
        self.write(model, None)
        rc, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(rc, 1, result)
        errors = [f for f in result["findings"] if f["severity"] == "error" and f.get("element") == "app-kyc"]
        self.assertEqual([f["rule"] for f in errors], ["schema"])
        self.assertIn("`pii` must be true or false", errors[0]["message"])
        warnings = [f for f in result["findings"] if f["rule"] == "sensitivity-attribute"]
        self.assertEqual([f["element"] for f in warnings], ["data-customer", "data-customer"])
        self.assertEqual({f["severity"] for f in warnings}, {"warning"})

    def test_check_warns_but_passes_on_value_warnings_only(self):
        self.write(phase_ef_model(), None)
        _, plain = self.run_cli("check", "--repository", str(self.repo))
        self.write(with_props(phase_ef_model(), "data-customer", data_classification="secret"), None)
        rc, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(rc, 0, result)
        added = [f for f in result["findings"] if f not in plain["findings"]]
        self.assertEqual([(f["rule"], f["element"]) for f in added], [("sensitivity-attribute", "data-customer")])

    def test_schema_file_documents_the_checks(self):
        schema = (base.ROOT / "skills" / "aea" / "bmod-aea" / "scripts" / "model-schema.yaml").read_text(encoding="utf-8")
        self.assertIn("`sensitivity-attribute` warning", schema)


if __name__ == "__main__":
    unittest.main()

# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.4: `aea_model.py impact <element-id>` (upstream and downstream traversal, --depth, --initiative,
--format text | json | md, --out, unknown ids) and the de-duplicated element ids of gate-check items.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import contextlib
import io
import json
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


if __name__ == "__main__":
    unittest.main()

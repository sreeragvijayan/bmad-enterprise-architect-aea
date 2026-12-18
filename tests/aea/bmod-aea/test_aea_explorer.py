# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v2.3 slice 4, `aea_explorer.py`: facade parity and packaging, purity and byte-identical output, safe JSON
embedding (no script breakout, no network, no innerHTML), the `aea-explorer/1` data contract (facets, TIME and sunset,
processes, ADRs, principles, dispensation states), parity of the `explorer_reach` walk with aea_impact.analyze_impact,
models with no processes, ADRs or trust zones, and the `explore` CLI (default path, --out, --as-of, --initiative, exit
codes 0, 1 and 2).
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import contextlib
import copy
import importlib.util
import io
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_decision import decision_model  # noqa: E402
from test_aea_impact import ImpactTestCase, contract_model, graph_model, with_props  # noqa: E402
from test_aea_initiatives import REGISTRY, tagged  # noqa: E402
from test_aea_model_phase_ef import phase_ef_model  # noqa: E402

aea_model = base.aea_model
aea_explorer = aea_model.aea_explorer
aea_impact = aea_model.aea_impact
aea_decision = aea_model.aea_decision
aea_process = aea_model.aea_process
TODAY = "2026-12-16"
EXPLORER_PUBLIC = ("build_explorer_data", "embed_json", "explorer_html", "explorer_reach", "render_explorer",
                   "EXPLORER_SCHEMA", "EXPLORER_VIEWS")
DATA_KEYS = {"schema", "module_version", "as_of", "horizon_days", "max_depth", "scope", "facets", "elements", "relationships",
             "strong_types", "processes", "adrs", "reviews", "principles", "dispensations", "counts"}
DATA_BLOCK = re.compile(r'<script type="application/json" id="aea-data">(.*?)</script>', re.DOTALL)


def data_of(model, **kw) -> dict:
    kw.setdefault("today", TODAY)
    built = aea_explorer.build_explorer_data(model, **kw)
    assert built["ok"], built
    return built["data"]


def page(model, **kw) -> str:
    kw.setdefault("today", TODAY)
    result = aea_explorer.render_explorer(model, **kw)
    assert result["ok"], result
    return result["html"]


def embedded(html: str) -> dict:
    blocks = DATA_BLOCK.findall(html)
    assert len(blocks) == 1, len(blocks)
    return json.loads(blocks[0])


# ---------------------------------------------------------------- packaging and facade


class ExplorerFacadeTest(unittest.TestCase):
    def test_public_names_are_re_exported_by_identity(self):
        for public in EXPLORER_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_explorer, public), public)
        assert aea_model.render_explorer is aea_explorer.render_explorer
        assert aea_model.build_explorer_data is aea_explorer.build_explorer_data
        assert aea_model.explorer_html is aea_explorer.explorer_html
        assert aea_model.explorer_reach is aea_explorer.explorer_reach
        assert aea_model.embed_json is aea_explorer.embed_json
        self.assertIs(aea_model.aea_explorer, sys.modules["aea_explorer"])

    def test_module_never_imports_aea_model_and_is_lf(self):
        source = Path(aea_explorer.__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        for path in (aea_explorer.__file__, aea_model.__file__, Path(__file__)):
            self.assertNotIn(b"\r\n", Path(path).read_bytes(), path)
        self.assertNotIn("print(", source)
        self.assertNotIn("sys.exit", source)
        self.assertNotIn(".write_text(", source)
        self.assertNotRegex(source.lower(), r"certif|compliant with")
        self.assertLess(len(source.splitlines()), 800)

    def test_registered_in_bmod_toml_at_2_4_0(self):
        toml = (base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml").read_text(encoding="utf-8")
        self.assertIn('"scripts/aea_preflight.py", "scripts/aea_explorer.py"', toml)
        self.assertIn('version = "2.6.0"', toml)
        self.assertIn("`explore` (v2.4)", toml)
        self.assertEqual(aea_model.aea_ci.SARIF_VERSION, "2.1.0")

    def test_works_unbound_on_a_plain_mapping(self):
        spec = importlib.util.spec_from_file_location("aea_explorer_unbound", aea_explorer.__file__)
        unbound = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(unbound)
        self.assertIsNone(unbound.core)
        built = unbound.build_explorer_data(decision_model(), today=TODAY)
        self.assertTrue(built["ok"], built)
        self.assertIsNone(built["data"]["module_version"])
        bound = data_of(decision_model())
        self.assertEqual({k: v for k, v in built["data"].items() if k != "module_version"},
                         {k: v for k, v in bound.items() if k != "module_version"})


# ---------------------------------------------------------------- purity and determinism


class ExplorerPurityTest(unittest.TestCase):
    def test_no_output_no_mutation_and_byte_identical(self):
        model = graph_model()
        before = copy.deepcopy(model)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            first = page(model)
            second = page(model)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(model, before)
        self.assertEqual(first.encode("utf-8"), second.encode("utf-8"))
        self.assertTrue(first.startswith("<!DOCTYPE html>\n"))
        self.assertTrue(first.endswith("</html>\n"))
        self.assertNotIn("\r", first)
        self.assertNotEqual(page(model, today="2027-06-01"), first)  # the as-of date is the only date in the page

    def test_natural_order(self):
        model = {"elements": [{"id": f"x{n}", "name": f"X{n}", "type": "Node"} for n in (10, 2, 1)]}
        self.assertEqual([e["id"] for e in data_of(model)["elements"]], ["x1", "x2", "x10"])
        extra = [{"id": f"ADR{n}", "title": f"Decision {n}", "status": "proposed", "governs": ["app-b"]} for n in (10, 2)]
        self.assertEqual([a["id"] for a in data_of(decision_model("DS1", {"expires": "2027-12-31"}, extra_adrs=extra))["adrs"]],
                         ["ADR1", "ADR2", "ADR10"])
        self.assertEqual([p["id"] for p in data_of(graph_model())["processes"]["baseline"]["roots"]], ["PR2", "PR3", "PR10"])

    def test_bad_arguments_return_errors(self):
        for kw in ({"today": "16/12/2026"}, {"horizon_days": -1}, {"horizon_days": True}, {"max_depth": 0}, {"max_depth": "3"}):
            self.assertFalse(aea_explorer.build_explorer_data(graph_model(), **kw)["ok"], kw)
            self.assertFalse(aea_explorer.render_explorer(graph_model(), **kw)["ok"], kw)


# ---------------------------------------------------------------- safety


HOSTILE = "</script><img src=x onerror=alert(1)><!-- &     \"quoted\" 'single'"


class ExplorerSafetyTest(unittest.TestCase):
    def test_hostile_strings_cannot_break_out(self):
        model = graph_model()
        model["elements"][0]["name"] = HOSTILE
        model["processes"][0]["name"] = HOSTILE
        html = page(model, title="</script><img src=x onerror=alert(1)><!-- & \"t\"")  # the title is HTML-escaped
        self.assertEqual(html.count("</script>"), 2)  # the data block and the script, nothing else
        self.assertNotIn("<img", html)
        self.assertNotIn("<!--", html)
        self.assertNotIn(" ", html)
        self.assertNotIn(" ", html)
        data = embedded(html)
        self.assertEqual(data, json.loads(json.dumps(data_of(model))))
        self.assertEqual(next(e for e in data["elements"] if e["id"] == "A")["name"], HOSTILE)

    def test_embed_json_round_trips(self):
        value = {"a": HOSTILE, "b": [1, None, True], "c": "&<>"}
        text = aea_explorer.embed_json(value)
        self.assertFalse(set("<>&  ") & set(text))
        self.assertEqual(json.loads(text), value)

    def test_no_network_and_no_html_injection_sinks(self):
        html = page(graph_model())
        self.assertIn('http-equiv="Content-Security-Policy"', html)
        self.assertIn("default-src 'none'", html)
        for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "http://",
                       "https://", "<link", " src=", "src=\"", "fetch(", "XMLHttpRequest", "import("):
            self.assertNotIn(banned, html, banned)
        self.assertIn("textContent", html)

    def test_footer_marks_and_non_affiliation(self):
        html = page(graph_model())
        self.assertIn("TOGAF® and ArchiMate® are registered trademarks of The Open Group", html)
        self.assertIn("not affiliated with The Open Group", html)
        self.assertNotRegex(html.lower(), r"certif")


# ---------------------------------------------------------------- data contract


class ExplorerDataTest(unittest.TestCase):
    def test_keys_schema_and_facets(self):
        data = data_of(decision_model("DS1", {"expires": "2027-12-31"}))
        self.assertEqual(set(data), DATA_KEYS)
        self.assertEqual((data["schema"], data["as_of"], data["horizon_days"], data["max_depth"], data["scope"]),
                         ("aea-explorer/1", TODAY, 90, 3, None))
        self.assertEqual(data["facets"]["zones"], ["dmz", "internal"])
        self.assertEqual(data["facets"]["sunset_states"], ["past", "within-horizon", "future"])
        self.assertEqual(data["strong_types"], list(aea_impact.STRONG_RELATIONSHIPS))
        customer = next(e for e in data["elements"] if e["id"] == "data-c")
        self.assertEqual((customer["pii"], customer["sensitive"], customer["is_data"]), (True, True, True))
        self.assertEqual(data["counts"], {"elements": 5, "relationships": 2, "processes": 0, "adrs": 1, "principles": 1, "dispensations": 1})
        self.assertEqual(data_of(decision_model(), scope={"initiative": "kyc-uplift"})["scope"], {"initiative": "kyc-uplift"})

    def test_time_and_sunset_match_the_decision_module(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        model["elements"][1].update({"sunset": "2027-02-01", "attributes": {"time_disposition": "E"}})
        model["elements"][0]["sunset"] = "2026-06-01"
        data = data_of(model)
        rows = {e["id"]: e for e in data["elements"]}
        self.assertEqual(rows["app-b"]["time"], {"disposition": "Eliminate", "rule": "TIME-1"})
        self.assertEqual(rows["app-b"]["sunset"], {"date": "2027-02-01", "state": "within-horizon"})
        self.assertEqual(rows["app-a"]["sunset"], {"date": "2026-06-01", "state": "past"})
        self.assertIsNone(rows["data-c"]["sunset"])
        self.assertEqual(data["facets"]["time"], ["Eliminate"])

    def test_processes_match_the_process_module(self):
        model = graph_model()
        model["processes"].append({"id": "PR11", "name": "Plan better", "level": "L1", "state": "target"})
        data = data_of(model)
        for state in ("baseline", "target"):
            self.assertEqual(data["processes"][state], aea_process.build_process_tree(model, state))
        self.assertEqual(data["processes"]["summary"], aea_process.summarize_process_states(model))
        self.assertEqual(data["counts"]["processes"], 4)

    def test_adrs_match_the_governance_view(self):
        overdue = {"id": "ADR2", "title": "Beta stays", "status": "accepted", "governs": ["app-b"], "review_date": "2026-01-01"}
        model = decision_model("DS1", {"expires": "2027-12-31"}, extra_adrs=[overdue])
        data = data_of(model)
        self.assertEqual(data["adrs"], aea_decision.governance_view(model, ["ADR1", "ADR2"], TODAY)["adrs"])
        self.assertEqual([(r["adr"], r["trigger"]) for r in data["reviews"]], [("ADR2", "review-date")])
        self.assertEqual(data["principles"], [{"id": "pr-p", "type": "Principle", "name": "Real-time first", "code": None,
                                               "adrs": ["ADR1"], "departed_by": ["ADR1"]}])

    def test_dispensation_states(self):
        for fields, state in (({"expires": "2027-12-31"}, "active"), ({"expires": "2027-01-10"}, "expiring"),
                              ({"expires": "2026-01-01"}, "expired"), ({"status": "revoked"}, "closed")):
            data = data_of(decision_model("DS1", fields))
            self.assertEqual([(d["id"], d["state"], d["cited_by"]) for d in data["dispensations"]], [("ds-1", state, ["ADR1"])], fields)
            self.assertEqual(data["adrs"][0]["dispensation"]["state"], state)
        self.assertEqual(data_of(decision_model("DS9"))["adrs"][0]["dispensation"]["state"], "missing")

    def test_a_model_with_nothing_optional(self):
        model = {"elements": [{"id": "a", "name": "A", "type": "Node"}, {"id": "b", "name": "B", "type": "Node"}],
                 "relationships": [{"source": "a", "type": "serving", "target": "b"}]}
        data = data_of(model)
        self.assertEqual(data["counts"], {"elements": 2, "relationships": 1, "processes": 0, "adrs": 0, "principles": 0, "dispensations": 0})
        self.assertEqual((data["processes"]["baseline"]["roots"], data["adrs"], data["reviews"], data["facets"]["zones"]), ([], [], [], []))
        empty = data_of({"elements": []})
        self.assertEqual(empty["counts"]["elements"], 0)
        self.assertIn("The model records no ADRs.", page({"elements": []}))


# ---------------------------------------------------------------- the walk: explorer_reach against analyze_impact


def sensitive_of(analysis) -> list[tuple]:
    keys = {(c["from_id"], c["to_id"], c["relationship_type"]) for c in analysis["trust_zone_crossings"]}
    return [(d["id"], d["hop"], any((s["from"], s["to"], s["relationship_type"]) in keys for s in d["path"]))
            for d in analysis["data_lineage"] if d["pii"] or d["data_classification"] in aea_impact.SENSITIVE_CLASSIFICATIONS]


class ExplorerReachTest(unittest.TestCase):
    def test_matches_analyze_impact(self):
        for model in (graph_model(), decision_model("DS1", {"expires": "2027-12-31"})):
            data = data_of(model)
            for start in [e["id"] for e in data["elements"]]:
                for direction in ("both", "downstream", "upstream"):
                    for depth in (1, 2, 3):
                        twin = aea_explorer.explorer_reach(data, start, direction, depth)
                        ref = aea_impact.analyze_impact(model, [start], depth, direction, include_processes=False, include_adrs=False)
                        where = (start, direction, depth)
                        for bucket in ("direct", "indirect", "potential", "unknown"):
                            self.assertEqual([(r["id"], r["hop"], r["unverified"], r["path"]) for r in twin["reached"][bucket]],
                                             [(r["id"], r["hop"], r["unverified"], r["path"]) for r in ref["impacted"][bucket]], (where, bucket))
                        self.assertEqual(twin["crossings"], ref["trust_zone_crossings"], where)
                        self.assertEqual([(s["id"], s["hop"], s["crosses_zone"]) for s in twin["sensitive"]], sensitive_of(ref), where)

    def test_crossing_into_personal_data(self):
        # app-b accesses data-c, so data-c is app-b's provider: reached from app-a only when hops may run either way
        self.assertEqual(aea_explorer.explorer_reach(data_of(decision_model()), "app-a", "downstream", 3)["reached"]["indirect"], [])
        twin = aea_explorer.explorer_reach(data_of(decision_model()), "app-a", "both", 3)
        self.assertEqual([r["id"] for r in twin["reached"]["direct"]], ["app-b"])
        self.assertEqual([r["id"] for r in twin["reached"]["indirect"]], ["data-c"])
        self.assertEqual(twin["sensitive"], [{"id": "data-c", "hop": 2, "crosses_zone": True}])

    def test_errors(self):
        data = data_of(graph_model())
        for args in (("A", "sideways", 3), ("A", "both", 0), ("nope", "both", 3)):
            self.assertFalse(aea_explorer.explorer_reach(data, *args)["ok"], args)

    def test_page_carries_the_same_walk(self):
        html = page(graph_model())
        for marker in ("function reach(", "D.strong_types", '"potential"', '"indirect"', '"direct"'):
            self.assertIn(marker, html)
        self.assertEqual(embedded(html)["strong_types"], list(aea_impact.STRONG_RELATIONSHIPS))
        self.assertIn('r.provider==="target"', html)  # the page walks by the shared dependency direction contract

    def test_relationship_rows_carry_their_provider_end(self):
        rows = data_of(contract_model())["relationships"]
        self.assertEqual({(r["source"], r["type"], r["provider"]) for r in rows},
                         {("app", "access", "target"), ("whole", "composition", "target"), ("special", "specialization", "target"),
                          ("whole", "aggregation", "target")})
        self.assertEqual([r["provider"] for r in data_of(graph_model())["relationships"] if r["type"] == "serving"], ["source"] * 3)
        for start, direction, expected in (("data", "downstream", ["app"]), ("app", "upstream", ["data"]), ("app", "downstream", [])):
            reach = aea_explorer.explorer_reach(data_of(contract_model()), start, direction, 3)
            self.assertEqual(sorted(r["id"] for b in reach["reached"].values() for r in b), expected, (start, direction))


# ---------------------------------------------------------------- CLI


class ExploreCliTest(ImpactTestCase):
    def cli(self, *extra):
        return self.run_cli("explore", "--repository", str(self.repo), *extra)

    def test_writes_the_default_page(self):
        self.write(phase_ef_model(), None)
        rc, summary = self.cli("--as-of", TODAY)
        self.assertEqual(rc, 0, summary)
        out = self.repo / "views" / "explorer.html"
        self.assertEqual((summary["ok"], summary["written"], summary["as_of"]), (True, str(out), TODAY))
        html = out.read_text(encoding="utf-8")
        self.assertEqual(summary["bytes"], len(html.encode("utf-8")))
        self.assertNotIn(b"\r\n", out.read_bytes())
        data = embedded(html)
        self.assertEqual(data["counts"], summary["counts"])
        self.assertEqual(data["module_version"], aea_model.module_version())
        kyc = next(e for e in data["elements"] if e["id"] == "app-kyc")
        self.assertEqual(kyc["time"], {"disposition": "Invest", "rule": "TIME-5"})  # derived by aea_model, as in decision-pack

    def test_same_as_of_same_bytes_and_out(self):
        self.write(phase_ef_model(), None)
        first, second = self.repo / "a.html", self.repo / "b.html"
        self.assertEqual(self.cli("--as-of", TODAY, "--out", str(first))[0], 0)
        self.assertEqual(self.cli("--as-of", TODAY, "--out", str(second))[0], 0)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_initiative_scope(self):
        self.write(tagged(), REGISTRY)
        rc, summary = self.cli("--as-of", TODAY, "--initiative", "kyc-uplift")
        self.assertEqual(rc, 0, summary)
        out = self.repo / "views" / "initiatives" / "kyc-uplift" / "explorer.html"
        self.assertEqual(summary["written"], str(out))
        data = embedded(out.read_text(encoding="utf-8"))
        self.assertEqual(data["scope"], {"initiative": "kyc-uplift"})
        self.assertNotIn("wp-platform", [e["id"] for e in data["elements"]])

    def test_check_unchanged(self):
        self.write(phase_ef_model(), None)
        _, before = self.run_cli("check", "--repository", str(self.repo))
        self.cli("--as-of", TODAY)
        _, after = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(before["findings"], after["findings"])

    def test_schema_errors_exit_1(self):
        self.write(with_props(phase_ef_model(), "app-kyc", pii="maybe"), None)
        rc, result = self.cli()
        self.assertEqual(rc, 1, result)
        self.assertFalse(result["ok"])
        self.assertFalse((self.repo / "views" / "explorer.html").exists())

    def test_refusals_exit_2(self):
        self.write(phase_ef_model(), None)
        for extra in (("--as-of", "16/12/2026"), ("--as-of", "2026-02-30"), ("--max-depth", "0"), ("--horizon-days", "-1"),
                      ("--initiative", "no-such-initiative")):
            code, err = self.errors_of("explore", "--repository", str(self.repo), *extra)
            self.assertEqual(code, 2, extra)
            self.assertIn("error", err)

    def test_help_lists_the_flags(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as exited:
            aea_model.main(["explore", "--help"])
        self.assertEqual(exited.exception.code, 0)
        text = " ".join(out.getvalue().split())
        for flag in ("--repository", "--rule-pack", "--initiative", "--out", "--as-of", "--horizon-days", "--max-depth", "--title"):
            self.assertIn(flag, text)


if __name__ == "__main__":
    unittest.main()

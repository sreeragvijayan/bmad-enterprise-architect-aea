# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.1.0 slice 4 (aea_ci.py, re-exported by aea_model.py): SARIF 2.1.0 output (`findings_to_sarif`), the
deterministic PR gate (`run_pr_check_core`, `pr-check`) and the size-capped agent context slice (`query_touches`,
`query --touches`).
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_ci_v21.py"""

import contextlib
import copy
import io
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
TODAY = "2026-12-14"
CI_SCRIPT = base.SCRIPT.with_name("aea_ci.py")
OPTIONS = [{"name": "Shared KYC", "status": "selected", "rationale": "one service"}, {"name": "Per channel", "status": "rejected", "rationale": "duplication"}]


def ci_module():
    return sys.modules["aea_ci"]


def compact(data) -> str:
    return json.dumps(data, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def rich_model():
    """valid_model plus a Principle, a Constraint, two dispensations, evidence fields and three ADRs on cap-onboarding."""
    model = base.valid_model()
    model["motivation"]["elements"] += [
        {"id": "pr-reuse", "type": "Principle", "name": "Reuse before buy before build", "source": "vision 5", "attributes": {"code": "P-07"}},
        {"id": "con-eu-data", "type": "Constraint", "name": "EU data residency", "source": "vision 6"},
        {"id": "con-ds3", "type": "Constraint", "name": "Legacy batch waiver", "source": "Implementation Governance, Dispensations, DS3",
         "attributes": {"granted_by": "ARB", "status": "active", "expires": "2027-06-30"}},
        {"id": "con-ds4", "type": "Constraint", "name": "Expired waiver", "source": "Implementation Governance, Dispensations, DS4",
         "attributes": {"granted_by": "ARB", "expires": "2026-01-31"}},
    ]
    model["motivation"]["relationships"].append({"source": "pr-reuse", "type": "influence", "target": "goal-growth"})
    onboarding = model["strategy"]["elements"][0]
    onboarding.update(gap="enhanced", evidence="unknown", validation="confirmed", attributes={"trust_zone": "internal"})
    model["strategy"]["relationships"].append({"source": "con-eu-data", "type": "influence", "target": "cap-onboarding"})
    model["strategy"]["adrs"] = [
        {"id": "ADR1", "title": "One onboarding capability", "status": "accepted", "governs": ["cap-onboarding"], "principles": ["pr-reuse"], "options_considered": OPTIONS},
        {"id": "ADR2", "title": "Batch KYC for now", "status": "proposed", "governs": ["cap-onboarding", "cap-kyc"], "conflicts_with": ["pr-reuse"], "dispensation": "DS3"},
        {"id": "ADR3", "title": "Old exception", "status": "proposed", "governs": ["cap-kyc"], "conflicts_with": ["pr-reuse"], "dispensation": "DS4"},
        {"id": "ADR4", "title": "Unrelated", "status": "accepted", "governs": ["ou-ops"]},
    ]
    return model


class CliCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root / "arch"
        self.repo.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    write = base.AeaModelTest.write

    def cli(self, *argv):
        """(exit code, stdout text)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(list(argv))
        return code, out.getvalue()

    def cli_json(self, *argv):
        code, text = self.cli(*argv)
        return code, json.loads(text)

    def snapshot(self, model) -> Path:
        self.write(model)
        snap = self.root / "base.json"
        code, _ = self.cli("snapshot", "--repository", str(self.repo), "--out", str(snap))
        self.assertEqual(code, 0)
        return snap


# ---------------------------------------------------------------- facade parity and packaging


class ReExportTest(unittest.TestCase):
    def test_facade_parity(self):
        self.assertIs(aea_model.aea_ci, ci_module())
        self.assertIs(aea_model.findings_to_sarif, ci_module().findings_to_sarif)
        self.assertIs(aea_model.run_pr_check_core, ci_module().run_pr_check_core)
        self.assertIs(aea_model.query_touches, ci_module().query_touches)
        self.assertEqual(Path(ci_module().__file__), CI_SCRIPT)

    def test_module_never_imports_aea_model(self):
        text = CI_SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("import aea_model", text)
        self.assertNotIn("from aea_model", text)
        self.assertIsNotNone(ci_module().core)

    def test_bmod_toml_ships_the_script(self):
        bmod = tomllib.loads((base.SCRIPT.parent.parent / "bmod.toml").read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_ci.py", bmod["scripts"])
        self.assertEqual(bmod["version"], base.MODULE_VERSION)

    def test_trademark_wording(self):
        text = CI_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            for i in range(len(text)):
                if text.startswith(mark, i):
                    self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_ci.py")


# ---------------------------------------------------------------- SARIF


class SarifTest(unittest.TestCase):
    FINDINGS = [
        {"severity": "warning", "rule": "evidence-stale", "message": "old", "file": "model\\strategy.yaml", "element": "cap-kyc"},
        {"severity": "error", "rule": "schema", "message": "bad id", "file": "model/business.yaml"},
        {"severity": "info", "rule": "plateau-transition", "message": "straight to target", "file": "model/implementation.yaml", "element": "pl-target"},
        {"severity": "error", "rule": "schema", "message": "another", "file": "model/business.yaml"},
        {"severity": "warning", "rule": "adr-review-required", "message": "review", "adr": "ADR1", "changed_elements": ["cap-kyc"], "reasons": {"cap-kyc": ["gap"]}},
    ]

    def sarif(self, findings=None, **kw):
        return aea_model.findings_to_sarif(self.FINDINGS if findings is None else findings, **kw)

    def test_structure(self):
        log = self.sarif()
        self.assertEqual(log["version"], "2.1.0")
        self.assertIn("sarif-2.1.0", log["$schema"])
        self.assertEqual(len(log["runs"]), 1)
        driver = log["runs"][0]["tool"]["driver"]
        self.assertEqual((driver["name"], driver["version"]), ("bmad-aea", "2.1.0"))
        self.assertEqual(len(log["runs"][0]["results"]), 5)
        for result in log["runs"][0]["results"]:
            self.assertEqual(driver["rules"][result["ruleIndex"]]["id"], result["ruleId"])
            self.assertIsInstance(result["message"]["text"], str)
        json.dumps(log)  # serialisable as is

    def test_tool_version(self):
        self.assertEqual(self.sarif(tool_version="2.1.0")["runs"][0]["tool"]["driver"]["version"], "2.1.0")

    def test_severity_mapping(self):
        levels = {r["message"]["text"]: r["level"] for r in self.sarif()["runs"][0]["results"]}
        self.assertEqual(levels, {"old": "warning", "bad id": "error", "another": "error", "straight to target": "note", "review": "warning"})

    def test_rules_deduplicated_and_sorted(self):
        rules = self.sarif()["runs"][0]["tool"]["driver"]["rules"]
        ids = [r["id"] for r in rules]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual(ids, ["adr-review-required", "evidence-stale", "plateau-transition", "schema"])
        self.assertEqual({r["id"]: r["defaultConfiguration"]["level"] for r in rules}["plateau-transition"], "note")

    def test_forward_slash_uris_and_properties(self):
        results = self.sarif()["runs"][0]["results"]
        uris = [r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for r in results if "physicalLocation" in r.get("locations", [{}])[0]]
        self.assertIn("model/strategy.yaml", uris)
        self.assertTrue(all("\\" not in u for u in uris))
        review = next(r for r in results if r["ruleId"] == "adr-review-required")
        self.assertNotIn("physicalLocation", review["locations"][0])
        self.assertEqual(review["locations"][0]["logicalLocations"], [{"name": "ADR1", "kind": "adr"}])
        self.assertEqual(review["properties"]["changed_elements"], ["cap-kyc"])

    def test_repo_root_makes_uris_relative(self):
        findings = [{"severity": "error", "rule": "schema", "message": "x", "file": "C:\\work\\arch\\model\\business.yaml"}]
        run = self.sarif(findings, repo_root="C:\\work\\arch")["runs"][0]
        location = run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]
        self.assertEqual(location, {"uri": "model/business.yaml", "uriBaseId": "%SRCROOT%"})
        self.assertEqual(run["originalUriBaseIds"]["%SRCROOT%"]["uri"], "file:///C:/work/arch/")

    def test_deterministic_whatever_the_input_order(self):
        self.assertEqual(compact(self.sarif()), compact(self.sarif(list(reversed(self.FINDINGS)))))

    def test_no_findings(self):
        run = self.sarif([])["runs"][0]
        self.assertEqual((run["results"], run["tool"]["driver"]["rules"]), ([], []))


# ---------------------------------------------------------------- pr-check


class PrCheckCoreTest(CliCase):
    def core(self, model, **kw):
        self.write(model)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        return aea_model.run_pr_check_core(loaded, pack, findings=findings, today=TODAY, **kw)

    def test_clean_model(self):
        result = self.core(base.valid_model())
        self.assertEqual(result, {"ok": True, "strict": False, "counts": {"error": 0, "warning": 0, "info": 0}, "findings": []})

    def test_warning_passes_unless_strict(self):
        model = base.valid_model()
        model["strategy"]["adrs"] = [{"id": "ADR1", "title": "T", "status": "accepted", "governs": ["cap-onboarding"], "review_date": "2020-01-01"}]
        self.assertTrue(self.core(model)["ok"])
        strict = self.core(model, strict=True)
        self.assertFalse(strict["ok"])
        self.assertTrue(strict["strict"])
        self.assertEqual(strict["counts"]["warning"], 1)

    def test_today_is_honoured(self):
        model = base.valid_model()
        model["strategy"]["adrs"] = [{"id": "ADR1", "title": "T", "status": "accepted", "review_date": "2026-06-01"}]
        self.write(model)
        pack, loaded, _ = aea_model.load(str(self.repo), None)
        self.assertEqual(aea_model.run_pr_check_core(loaded, pack, today="2026-05-01")["counts"]["warning"], 0)
        self.assertEqual(aea_model.run_pr_check_core(loaded, pack, today="2026-07-01")["counts"]["warning"], 1)

    def test_load_findings_are_kept(self):
        self.write(base.valid_model())
        pack, loaded, _ = aea_model.load(str(self.repo), None)
        load_error = {"severity": "error", "rule": "schema", "message": "broken", "file": "model/x.yaml"}
        result = aea_model.run_pr_check_core(loaded, pack, findings=[load_error], today=TODAY)
        self.assertFalse(result["ok"])
        self.assertIn(load_error, result["findings"])

    def test_baseline_without_change(self):
        model = rich_model()
        snap = json.loads(self.snapshot(model).read_text(encoding="utf-8"))
        result = self.core(model, baseline_state=snap)
        self.assertEqual(result["material_changes"], {})
        self.assertEqual(result["adrs_requiring_review"], [])

    def test_baseline_material_change_flags_governing_adr_once(self):
        model = rich_model()
        model["strategy"]["adrs"][0]["review_date"] = "2020-01-01"  # also overdue: both triggers, neither duplicated
        snap = json.loads(self.snapshot(model).read_text(encoding="utf-8"))
        model["strategy"]["elements"][0]["attributes"]["trust_zone"] = "dmz"
        result = self.core(model, baseline_state=snap)
        self.assertEqual(result["material_changes"], {"cap-onboarding": ["trust_zone"]})
        triggers = sorted((f["adr"], f["trigger"]) for f in result["findings"] if f["rule"] == "adr-review-required")
        self.assertEqual(triggers, [("ADR1", "material-change"), ("ADR1", "review-date")])
        self.assertEqual(sorted((f["adr"], f["trigger"]) for f in result["adrs_requiring_review"]), triggers)

    def test_findings_sorted_errors_first(self):
        result = self.core(rich_model())
        ranks = [{"error": 0, "warning": 1, "info": 2}[f["severity"]] for f in result["findings"]]
        self.assertEqual(ranks, sorted(ranks))
        self.assertGreater(result["counts"]["error"], 0)  # ADR3 relies on an expired dispensation


class PrCheckCliTest(CliCase):
    def pr_check(self, *extra):
        return self.cli_json("pr-check", "--repository", str(self.repo), *extra)

    def test_clean_repo_exits_0(self):
        self.write(base.valid_model())
        code, result = self.pr_check()
        self.assertEqual(code, 0)
        self.assertTrue(result["ok"])

    def test_error_exits_1(self):
        model = base.valid_model()
        model["motivation"]["elements"].append({"id": "pr-reuse", "type": "Principle", "name": "Reuse", "source": "vision 5"})
        model["strategy"]["adrs"] = [{"id": "ADR1", "title": "T", "status": "proposed", "conflicts_with": ["pr-reuse"]}]
        self.write(model)
        code, result = self.pr_check()
        self.assertEqual(code, 1)
        self.assertFalse(result["ok"])
        self.assertIn("adr-principle-conflict", {f["rule"] for f in result["findings"] if f["severity"] == "error"})

    def test_warning_only_exits_0_and_1_with_strict(self):
        model = base.valid_model()
        model["strategy"]["adrs"] = [{"id": "ADR1", "title": "T", "status": "accepted", "governs": ["cap-onboarding"], "review_date": "2020-01-01"}]
        self.write(model)
        code, result = self.pr_check()
        self.assertEqual((code, result["ok"], result["counts"]["warning"]), (0, True, 1))
        code, result = self.pr_check("--strict")
        self.assertEqual((code, result["ok"], result["strict"]), (1, False, True))

    def test_baseline_sarif_out(self):
        model = base.valid_model()
        model["strategy"]["adrs"] = [{"id": "ADR1", "title": "Onboarding stays one capability", "status": "accepted", "governs": ["cap-onboarding"]}]
        snap = self.snapshot(model)
        model["strategy"]["elements"][0]["gap"] = "enhanced"
        self.write(model)
        code, result = self.pr_check("--baseline", str(snap))
        self.assertEqual(code, 0)
        self.assertEqual(result["material_changes"], {"cap-onboarding": ["gap"]})
        self.assertEqual([(f["adr"], f["rule"], f["severity"]) for f in result["adrs_requiring_review"]], [("ADR1", "adr-review-required", "warning")])
        out = self.root / "reports" / "aea.sarif"
        code, summary = self.pr_check("--baseline", str(snap), "--format", "sarif", "--out", str(out), "--strict")
        self.assertEqual(code, 1)
        self.assertEqual((summary["ok"], summary["format"], summary["counts"]["warning"]), (False, "sarif", 1))
        log = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(log["version"], "2.1.0")
        self.assertEqual(log["runs"][0]["tool"]["driver"]["version"], base.MODULE_VERSION)
        result = log["runs"][0]["results"][0]
        self.assertEqual((result["ruleId"], result["level"]), ("adr-review-required", "warning"))
        self.assertEqual(result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"], "model/strategy.yaml")

    def test_sarif_to_stdout_and_text_format(self):
        self.write(base.valid_model())
        code, log = self.pr_check("--format", "sarif")
        self.assertEqual((code, log["version"]), (0, "2.1.0"))
        code, text = self.cli("pr-check", "--repository", str(self.repo), "--format", "text")
        self.assertEqual(code, 0)
        self.assertTrue(text.startswith("aea pr-check: PASS"))

    def test_unreadable_baseline_is_an_input_error(self):
        self.write(base.valid_model())
        bad = self.root / "bad.json"
        bad.write_text("[1, 2]", encoding="utf-8")
        self.assertEqual(self.cli("pr-check", "--repository", str(self.repo), "--baseline", str(bad))[0], 2)
        self.assertEqual(self.cli("pr-check", "--repository", str(self.repo), "--baseline", str(self.root / "none.json"))[0], 2)


# ---------------------------------------------------------------- query --touches


class QueryTouchesTest(CliCase):
    def setUp(self):
        super().setUp()
        self.write(rich_model())
        _, self.model, _ = aea_model.load(str(self.repo), None)

    def query(self, ids, **kw):
        return aea_model.query_touches(self.model, ids, today=TODAY, **kw)

    def test_slice_contents(self):
        result = self.query(["cap-onboarding"], max_bytes=100_000)
        self.assertTrue(result["ok"])
        self.assertFalse(result["truncated"])
        self.assertEqual(result["missing_ids"], [])
        (el,) = result["elements"]
        self.assertEqual({k: el[k] for k in ("id", "type", "layer", "gap", "trust_zone", "evidence", "validation")},
                         {"id": "cap-onboarding", "type": "Business Capability", "layer": "strategy", "gap": "enhanced",
                          "trust_zone": "internal", "evidence": "unknown", "validation": "confirmed"})
        self.assertIn({"id": "cap-kyc", "rel": "composition", "dir": "out"}, el["neighbors"])
        self.assertIn({"id": "ou-retail", "rel": "association", "dir": "in"}, el["neighbors"])
        self.assertIn({"id": "con-eu-data", "rel": "influence", "dir": "in"}, el["neighbors"])
        self.assertEqual(el["neighbors"], sorted(el["neighbors"], key=lambda n: (n["id"], n["rel"], n["dir"])))
        self.assertEqual([a["id"] for a in result["adrs"]], ["ADR1", "ADR2"])  # ADR3 governs cap-kyc only, ADR4 ou-ops
        adr2 = result["adrs"][1]
        self.assertEqual((adr2["dispensation"], adr2["dispensation_state"], adr2["conflicts_with"]), ("DS3", "active", ["pr-reuse"]))
        self.assertNotIn("dispensation", result["adrs"][0])
        principles = {p["id"]: p for p in result["constraints_and_principles"]}
        self.assertEqual(sorted(principles), ["con-eu-data", "pr-reuse"])  # 1-hop link and ADR reference
        self.assertEqual(principles["pr-reuse"]["code"], "P-07")
        self.assertEqual({(a["rule"], a["element"]) for a in result["evidence_alerts"]},
                         {("evidence-contradiction", "cap-onboarding"), ("evidence-accountability", "cap-onboarding")})
        self.assertEqual(result["bytes"], len(compact(result).encode("utf-8")))

    def test_no_prose_or_history(self):
        result = self.query(["cap-onboarding"], max_bytes=100_000)
        text = compact(result)
        for word in ("options_considered", "history", "rationale", "description", "source", "_file"):
            self.assertNotIn(word, text)

    def test_expired_dispensation_state(self):
        result = self.query(["cap-kyc"], max_bytes=100_000)
        self.assertEqual([(a["id"], a.get("dispensation_state")) for a in result["adrs"]], [("ADR2", "active"), ("ADR3", "expired")])
        self.assertEqual(result["evidence_alerts"], [])

    def test_unknown_ids(self):
        result = self.query(["nope", "cap-kyc", "also-missing", "cap-kyc"])
        self.assertFalse(result["ok"])
        self.assertEqual(result["missing_ids"], ["also-missing", "nope"])
        self.assertEqual(result["touched"], ["also-missing", "cap-kyc", "nope"])
        self.assertEqual([e["id"] for e in result["elements"]], ["cap-kyc"])
        only_missing = self.query(["ghost"])
        self.assertEqual((only_missing["elements"], only_missing["adrs"], only_missing["missing_ids"]), ([], [], ["ghost"]))

    def test_default_budget(self):
        result = self.query(["cap-onboarding", "cap-kyc"])
        self.assertLessEqual(len(compact(result).encode("utf-8")), 2048)
        self.assertEqual(result["bytes"], len(compact(result).encode("utf-8")))

    def test_small_budget_truncates_and_fits(self):
        full = self.query(["cap-onboarding", "cap-kyc"], max_bytes=100_000)
        self.assertGreater(full["bytes"], 512)
        result = self.query(["cap-onboarding", "cap-kyc"], max_bytes=512)
        self.assertTrue(result["truncated"])
        size = len(compact(result).encode("utf-8"))
        self.assertLessEqual(size, 512)
        self.assertEqual(result["bytes"], size)
        self.assertEqual(result["touched"], ["cap-kyc", "cap-onboarding"])

    def test_trim_order_neighbors_first(self):
        full = self.query(["cap-onboarding"], max_bytes=100_000)
        budget = full["bytes"] - 40  # just over: dropping a neighbour or two is enough
        result = self.query(["cap-onboarding"], max_bytes=budget)
        self.assertTrue(result["truncated"])
        self.assertLessEqual(result["bytes"], budget)
        self.assertGreater(result["elements"][0]["neighbors_omitted"], 0)
        self.assertEqual(result["evidence_alerts"], full["evidence_alerts"])  # untouched at this stage
        self.assertEqual(result["constraints_and_principles"], full["constraints_and_principles"])

    def test_every_budget_fits(self):
        for budget in range(120, 1600, 37):
            result = self.query(["cap-onboarding", "cap-kyc", "ou-retail"], max_bytes=budget)
            self.assertLessEqual(len(compact(result).encode("utf-8")), budget, budget)

    def test_absurdly_tiny_budget_is_minimal(self):
        result = self.query(["cap-onboarding"], max_bytes=10)
        self.assertEqual(set(result), {"ok", "truncated", "touched", "bytes"})
        self.assertTrue(result["truncated"])

    def test_deterministic(self):
        one = compact(self.query(["cap-onboarding", "cap-kyc"], max_bytes=700))
        two = compact(self.query(["cap-kyc", "cap-onboarding", "cap-kyc"], max_bytes=700))
        self.assertEqual(one, two)
        self.assertEqual(compact(self.query(["cap-onboarding"])), compact(self.query(["cap-onboarding"])))

    def test_model_unchanged(self):
        before = copy.deepcopy((self.model.elements, self.model.relationships, self.model.adrs))
        self.query(["cap-onboarding"], max_bytes=200)
        self.assertEqual(before, (self.model.elements, self.model.relationships, self.model.adrs))


class QueryCliTest(CliCase):
    def setUp(self):
        super().setUp()
        self.write(rich_model())

    def test_json(self):
        code, text = self.cli("query", "--repository", str(self.repo), "--touches", "cap-onboarding,cap-kyc")
        self.assertEqual(code, 0)
        line = text.strip()
        self.assertNotIn("\n", line)  # compact: one line
        result = json.loads(line)
        self.assertEqual([e["id"] for e in result["elements"]], ["cap-kyc", "cap-onboarding"])
        self.assertLessEqual(len(line.encode("utf-8")), 2048)
        self.assertEqual(result["bytes"], len(line.encode("utf-8")))

    def test_repeatable_touches_and_max_bytes(self):
        code, text = self.cli("query", "--repository", str(self.repo), "--touches", "cap-onboarding", "--touches", "cap-kyc", "--max-bytes", "512")
        self.assertEqual(code, 0)
        result = json.loads(text)
        self.assertTrue(result["truncated"])
        self.assertLessEqual(len(text.strip().encode("utf-8")), 512)

    def test_unknown_id_exits_1_without_crashing(self):
        code, text = self.cli("query", "--repository", str(self.repo), "--touches", "cap-kyc,ghost")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(text)["missing_ids"], ["ghost"])

    def test_markdown(self):
        code, text = self.cli("query", "--repository", str(self.repo), "--touches", "cap-onboarding", "--format", "md")
        self.assertEqual(code, 0)
        self.assertTrue(text.startswith("# aea context: cap-onboarding"))
        for part in ("## cap-onboarding (Business Capability)", "## ADRs", "ADR2 [proposed]", "dispensation DS3 (active)", "## Principles and constraints", "## Evidence alerts"):
            self.assertIn(part, text)

    def test_bad_arguments(self):
        self.assertEqual(self.cli("query", "--repository", str(self.repo), "--touches", " , ")[0], 2)
        self.assertEqual(self.cli("query", "--repository", str(self.repo), "--touches", "cap-kyc", "--max-bytes", "0")[0], 2)


if __name__ == "__main__":
    unittest.main()

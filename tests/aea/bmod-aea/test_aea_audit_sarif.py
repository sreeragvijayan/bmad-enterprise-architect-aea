# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for `aea_model.py audit --sarif`: SARIF 2.1.0 results from Semgrep, CodeQL or any analyzer, mapped by file path
to model elements and trust zones (explicit path attributes, then folder and file names), suppression handling, the
`sarif` summary block, markdown and text rendering, zero regression without --sarif, and input errors (exit 2).
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_audit as audit_tests  # noqa: E402

aea_model = audit_tests.aea_model


def sarif_model():
    """audit_model() with explicit code paths: Customer Portal owns repos/web-frontend, Reports owns analytics/reporting."""
    model = audit_tests.audit_model()
    elements = {el["id"]: el for el in model["application"]["elements"]}
    elements["app-portal"]["attributes"]["repo_path"] = "./repos/web-frontend/"
    elements["app-reports"]["attributes"]["paths"] = ["jobs/report-runner", "analytics\\reporting"]
    return model


def sarif_log(tool, results, artifacts=None):
    run = {"tool": {"driver": {"name": tool, "rules": []}}, "results": results}
    if artifacts is not None:
        run["artifacts"] = artifacts
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0", "runs": [run]}


def result(rule, uri=None, level=None, line=None, text="problem", **extra):
    item = {"ruleId": rule, "message": {"text": text}, **extra}
    if level is not None:
        item["level"] = level
    if uri is not None:
        region = {"region": {"startLine": line}} if line else {}
        item["locations"] = [{"physicalLocation": {"artifactLocation": {"uri": uri}, **region}}]
    return item


class Workspace:
    """A workspace with an architecture repository holding sarif_model(), inside a TemporaryDirectory."""

    def __init__(self, tmp: str):
        self.root = Path(tmp)
        self.workspace = self.root / "workspace"
        self.repo = self.workspace / "architecture"
        (self.repo / "model").mkdir(parents=True)
        for layer, data in sarif_model().items():
            (self.repo / "model" / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def sarif(self, name, log):
        path = self.root / name
        path.write_text(log if isinstance(log, str) else json.dumps(log), encoding="utf-8")
        return str(path)

    def run(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = aea_model.main(["audit", "--repository", str(self.repo), "--workspace", str(self.workspace), *extra])
        return code, out.getvalue(), err.getvalue()

    def semgrep(self):
        return self.sarif("semgrep.sarif", sarif_log("Semgrep OSS", [
            result("python.lang.security.sql-injection", "services/payments/src/charge.py", "error", 42, "SQL built from user input"),
            result("python.lang.security.hardcoded-secret", "services/payments/src/skip.py", "error", 3, suppressions=[{"kind": "inSource"}]),
            result("python.lang.best-practice.open-never-closed", "analytics/reporting/export.py", "note", 7,
                   suppressions=[{"kind": "external", "status": "rejected"}]),
        ]))

    def codeql(self):
        absolute = (self.workspace / "repos" / "web-frontend" / "src" / "app.ts").as_uri()
        return self.sarif("codeql.sarif", sarif_log("CodeQL", [
            result("js/xss", absolute, "warning", 12, "Cross-site scripting"),
            {"ruleId": "js/prototype-pollution", "message": {"text": "Prototype pollution"},
             "locations": [{"physicalLocation": {"artifactLocation": {"index": 0}}}]},
        ], artifacts=[{"location": {"uri": "vendor/thirdparty/lib.js"}}]))


class SarifTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Workspace(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def audit(self, *extra, code=None):
        rc, out, err = self.ws.run(*extra)
        if code is not None:
            self.assertEqual(rc, code, out + err)
        return json.loads(out)

    def sarif_items(self, result):
        return [f for f in result["findings"] if f["category"] in aea_model.SARIF_CATEGORIES]


class SarifZeroRegressionTest(SarifTestCase):
    def test_without_sarif_nothing_changes(self):
        result = self.audit(code=0)
        self.assertNotIn("sarif", result)
        self.assertEqual(self.sarif_items(result), [])
        self.assertEqual(list(result), ["ok", "repository", "workspace", "counts", "summary", "findings"])
        for fmt in ("md", "text"):
            _, out, _ = self.ws.run("--format", fmt)
            self.assertNotIn("SARIF", out)
            self.assertIn("No drift found", out)

    def test_empty_sarif_only_adds_the_summary_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = Workspace(tmp).run()
        self.assertEqual(plain[0], 0)
        empty = self.ws.sarif("empty.sarif", {"version": "2.1.0", "runs": []})
        result = self.audit("--sarif", empty, code=0)
        self.assertEqual(result.pop("sarif"), {"files": 1, "findings": 0, "mapped": 0, "unmapped": 0, "restricted_zone_hits": 0})
        baseline = json.loads(plain[1])
        for key in ("repository", "workspace"):
            result.pop(key), baseline.pop(key)
        self.assertEqual(result, baseline)

    def test_default_is_none(self):
        parsed = []
        original = aea_model.run_audit
        try:
            aea_model.main.__globals__["run_audit"] = lambda args: parsed.append(args.sarif) or 0
            with contextlib.redirect_stdout(io.StringIO()):
                aea_model.main(["audit", "--repository", str(self.ws.repo)])
        finally:
            aea_model.main.__globals__["run_audit"] = original
        self.assertEqual(parsed, [None])


class SarifMappingTest(SarifTestCase):
    def findings(self):
        result = self.audit("--sarif", self.ws.semgrep(), "--sarif", self.ws.codeql(), code=1)
        return result, {f["rule_id"]: f for f in self.sarif_items(result)}

    def test_semgrep_and_codeql_together(self):
        result, by_rule = self.findings()
        self.assertEqual(result["sarif"], {"files": 2, "findings": 4, "mapped": 3, "unmapped": 1, "restricted_zone_hits": 1})
        self.assertEqual({f["tool"] for f in by_rule.values()}, {"Semgrep OSS", "CodeQL"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["counts"]["findings"], 4)
        self.assertEqual((result["counts"]["error"], result["counts"]["warning"], result["counts"]["info"]), (1, 2, 1))
        # the drift summary keeps its five categories
        self.assertEqual([s["category"] for s in result["summary"]], list(aea_model.AUDIT_CATEGORIES))

    def test_zero_config_segment_mapping_and_restricted_zone(self):
        _, by_rule = self.findings()
        f = by_rule["python.lang.security.sql-injection"]
        self.assertEqual((f["severity"], f["category"], f["element"], f["trust_zone"], f["restricted_zone"]),
                         ("error", "sarif-restricted-zone", "app-payments", "cde", True))
        self.assertEqual((f["file"], f["line"], f["path"]), ("services/payments/src/charge.py", 42, "services/payments/src/charge.py"))
        self.assertIn("a restricted zone", f["message"])

    def test_explicit_path_attributes(self):
        _, by_rule = self.findings()
        portal = by_rule["js/xss"]  # an absolute file:// URI inside the workspace, under repo_path
        self.assertEqual((portal["file"], portal["element"], portal["trust_zone"], portal["restricted_zone"], portal["category"]),
                         ("repos/web-frontend/src/app.ts", "app-portal", "dmz", False, "sarif-finding"))
        reports = by_rule["python.lang.best-practice.open-never-closed"]  # `paths` list, backslash spelling
        self.assertEqual((reports["element"], reports["severity"]), ("app-reports", "info"))

    def test_explicit_prefix_beats_segment_match(self):
        model = sarif_model()
        model["application"]["elements"][2]["attributes"]["code_paths"] = ["services/payments/ledger"]  # app-ledger
        for layer, data in model.items():
            (self.ws.repo / "model" / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        log = self.ws.sarif("one.sarif", sarif_log("Semgrep", [result("r1", "services/payments/ledger/book.py", "warning", 1)]))
        [f] = self.sarif_items(self.audit("--sarif", log))
        self.assertEqual(f["element"], "app-ledger")

    def test_suppressed_skipped_and_rejected_surfaced(self):
        _, by_rule = self.findings()
        self.assertNotIn("python.lang.security.hardcoded-secret", by_rule)
        self.assertIn("python.lang.best-practice.open-never-closed", by_rule)

    def test_unmapped_path_surfaces_with_element_none(self):
        _, by_rule = self.findings()
        f = by_rule["js/prototype-pollution"]  # located through run.artifacts[index]; no level means warning
        self.assertEqual((f["file"], f["severity"], f["category"], f["restricted_zone"]), ("vendor/thirdparty/lib.js", "warning", "sarif-finding", False))
        self.assertIn("element", f)
        self.assertIsNone(f["element"])
        self.assertNotIn("trust_zone", f)
        self.assertNotIn("line", f)
        self.assertIn("maps to no modeled element", f["message"])

    def test_deterministic_order_and_unknown_tool(self):
        first, _ = self.findings()
        keys = [(f["severity"], f["file"]) for f in self.sarif_items(first)]
        self.assertEqual(keys, [("error", "services/payments/src/charge.py"), ("warning", "repos/web-frontend/src/app.ts"),
                                ("warning", "vendor/thirdparty/lib.js"), ("info", "analytics/reporting/export.py")])
        nameless = self.ws.sarif("nameless.sarif", {"version": "2.1.0", "runs": [{"results": [result("x", "a/b.c")]}]})
        [f] = self.sarif_items(self.audit("--sarif", nameless))
        self.assertEqual(f["tool"], "unknown")
        again = self.audit("--sarif", self.ws.semgrep(), "--sarif", self.ws.codeql())
        self.assertEqual(again, first)


class SarifOutputTest(SarifTestCase):
    def test_markdown(self):
        code, md, _ = self.ws.run("--sarif", self.ws.semgrep(), "--sarif", self.ws.codeql(), "--format", "md")
        self.assertEqual(code, 1)
        self.assertIn("- SARIF: 2 files, 4 findings (3 mapped, 1 unmapped, 1 in restricted zones)", md)
        self.assertIn("## SARIF findings (4)", md)
        self.assertIn("| error (restricted zone) | Semgrep OSS | python.lang.security.sql-injection | `services/payments/src/charge.py:42` | app-payments | cde |", md)
        self.assertIn("`vendor/thirdparty/lib.js` |  |", md)

    def test_text(self):
        code, text, _ = self.ws.run("--sarif", self.ws.semgrep(), "--sarif", self.ws.codeql(), "--format", "text")
        self.assertEqual(code, 1)
        self.assertIn("SARIF: 2 files, 4 findings", text)
        self.assertIn("SARIF findings (4):", text)
        self.assertIn("[error] Semgrep OSS python.lang.security.sql-injection at services/payments/src/charge.py:42", text)
        self.assertNotIn("|", text)

    def test_out_summary_carries_the_sarif_block(self):
        target = Path(self._tmp.name) / "out" / "audit.md"
        summary = self.audit("--sarif", self.ws.semgrep(), "--format", "md", "--out", str(target), code=1)
        self.assertEqual(summary["sarif"]["findings"], 2)
        self.assertIn("## SARIF findings (2)", target.read_text(encoding="utf-8"))


class SarifInputErrorTest(SarifTestCase):
    def assert_input_error(self, path, words):
        code, out, err = self.ws.run("--sarif", path)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(out, "")
        error = json.loads(err)
        self.assertFalse(error["ok"])
        self.assertIn(words, error["error"])
        self.assertNotIn("Traceback", err)

    def test_missing_file(self):
        self.assert_input_error(str(Path(self._tmp.name) / "nope.sarif"), "cannot read SARIF file")

    def test_folder_instead_of_a_file(self):
        self.assert_input_error(self._tmp.name, "cannot read SARIF file")

    def test_malformed_json(self):
        self.assert_input_error(self.ws.sarif("bad.sarif", "{not json"), "is not valid JSON")

    def test_no_runs_list(self):
        self.assert_input_error(self.ws.sarif("noruns.sarif", {"version": "2.1.0"}), "holds no `runs` list")
        self.assert_input_error(self.ws.sarif("runsdict.sarif", {"version": "2.1.0", "runs": {}}), "holds no `runs` list")
        self.assert_input_error(self.ws.sarif("list.sarif", "[]"), "holds no `runs` list")

    def test_one_bad_file_among_good_ones_fails_cleanly(self):
        code, out, err = self.ws.run("--sarif", self.ws.semgrep(), "--sarif", self.ws.sarif("bad.sarif", "nope"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("bad.sarif", json.loads(err)["error"])

    def test_malformed_results_are_skipped_not_fatal(self):
        log = {"version": "2.1.0", "runs": [None, {"tool": "x", "results": [None, 3, {"level": "bogus", "locations": "x"}]}, {"results": {}}]}
        result = self.audit("--sarif", self.ws.sarif("odd.sarif", log), code=0)
        [f] = self.sarif_items(result)
        self.assertEqual((f["tool"], f["rule_id"], f["severity"], f["element"]), ("unknown", "unknown", "warning", None))
        self.assertIn("no location", f["message"])


if __name__ == "__main__":
    unittest.main()

"""Tests for v2.7.0 slice 2: expanded routing evals and quota-safe reporting.

Checks that evals/suites/aea-routing/trigger-matrix.json is valid, duplicate-free and carries the new decision-pack,
preflight, explore and do-not-over-govern queries; and that evals/summarize_routing.py splits bmad-eval matrix and
triggers results into passed / routing_misses / quota_or_infra_errors without ever counting a quota or infrastructure
failure as a routing miss, with deterministic json and md output and exit code 2 on a missing or invalid file.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_routing_evals.py"""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MATRIX = ROOT / "evals" / "suites" / "aea-routing" / "trigger-matrix.json"
SUMMARIZER = ROOT / "evals" / "summarize_routing.py"
SKILLS = ROOT / "skills" / "aea"
BMOD_TOML = SKILLS / "bmod-aea" / "bmod.toml"
CHIEF, GOV = "aea-agent-chief-architect", "aea-phase-g-governance"

spec = importlib.util.spec_from_file_location("summarize_routing", SUMMARIZER)
summarize_routing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summarize_routing)


def matrix_rows() -> list:
    return json.loads(MATRIX.read_bytes().decode("utf-8"))


def run_cli(*argv) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, str(SUMMARIZER), *argv], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=120, check=False)


def write_json(directory: str, name: str, data) -> Path:
    path = Path(directory) / name
    path.write_bytes(json.dumps(data, indent=2).encode("utf-8"))
    return path


def matrix_row(query, expect, *, loaded=None, runs=3, passed=True, stolen_by=(), errors=(), also_ok=()):
    return {"query": query, "expect": expect, "also_ok": list(also_ok), "loaded": loaded or {}, "runs": runs, "pass": passed,
            "stolen_by": list(stolen_by), "errors": list(errors)}


# The shape bmad-eval writes for a trigger matrix: pass true/false when measured, pass null with errors when not.
MATRIX_RESULT = {
    "run_id": "20261218-000000-trigger-matrix",
    "completed_at": "2026-12-18T00:00:00Z",
    "skills": 39,
    "results": [
        matrix_row("Give me a decision pack for replacing the core ledger", CHIEF, loaded={CHIEF: 1.0}),
        matrix_row("pre-flight this change across the trust boundary", CHIEF, loaded={GOV: 1.0}, also_ok=[GOV]),
        matrix_row("Generate an interactive HTML explorer of the model", CHIEF, loaded={"aea-phase-b-biz-arch": 1.0}, passed=False,
                   stolen_by=["aea-phase-b-biz-arch"]),
        matrix_row("rename the parseDate helper", None, loaded={CHIEF: 1.0}, passed=False, stolen_by=[CHIEF]),
        matrix_row("Run governance preflight on WP2", GOV, runs=0, passed=None, errors=["error: 429 Too Many Requests"] * 3),
        matrix_row("tweak the CSS padding on the login button", None, runs=0, passed=None, errors=["error: "] * 3),
        matrix_row("Visualise governance status", CHIEF, runs=2, passed=None, errors=["timeout: TIMEOUT after 180s"]),
        matrix_row("check the proposal against sunset rules", CHIEF, runs=1, passed=False, errors=["error: overloaded_error"]),
    ],
    "confusion": {},
    "summary": {"total": 8, "passed": 2, "failed": 2, "unmeasured": 4},
}

TRIGGERS_RESULT = {
    "run_id": "20261218-000000-aea-agent-chief-architect-triggers",
    "skill_name": CHIEF,
    "description": "synthetic",
    "results": [
        {"query": "Vijay, what review does this change need?", "should_trigger": True, "trigger_rate": 1.0, "triggers": 3, "runs": 3,
         "errors": [], "pass": True},
        {"query": "Write a PRD for digital onboarding", "should_trigger": False, "trigger_rate": 0.0, "triggers": 0, "runs": 3,
         "errors": [], "pass": True},
        {"query": "Generate the architecture explorer", "should_trigger": True, "trigger_rate": 0.0, "triggers": 0, "runs": 3,
         "errors": [], "pass": False},
        {"query": "fix the null pointer in the unit test", "should_trigger": False, "trigger_rate": 0.67, "triggers": 2, "runs": 3,
         "errors": [], "pass": False},
        {"query": "pre-flight this change", "should_trigger": True, "trigger_rate": 0.0, "triggers": 0, "runs": 0,
         "errors": ["harness-missing: command not found"], "pass": None},
        {"query": "decision pack for the payments gateway", "should_trigger": True, "trigger_rate": 0.0, "triggers": 0, "runs": 0,
         "errors": ["error: You have exceeded your usage quota"] * 3, "pass": None},
    ],
    "summary": {"total": 6, "passed": 2, "failed": 2, "unmeasured": 2},
}


class TriggerMatrixTest(unittest.TestCase):
    def test_valid_json_lf_and_required_keys(self):
        raw = MATRIX.read_bytes()
        self.assertNotIn(b"\r", raw)
        rows = matrix_rows()
        self.assertIsInstance(rows, list)
        for row in rows:
            self.assertEqual({"query", "expect", "also_ok"}, set(row), row)
            self.assertIsInstance(row["query"], str)
            self.assertTrue(row["query"].strip())
            self.assertTrue(row["expect"] is None or isinstance(row["expect"], str), row)
            self.assertIsInstance(row["also_ok"], list, row)
            self.assertNotIn(row["expect"], row["also_ok"], row)

    def test_no_duplicate_queries(self):
        queries = [row["query"].strip().casefold() for row in matrix_rows()]
        duplicates = sorted({q for q in queries if queries.count(q) > 1})
        self.assertEqual([], duplicates)

    def test_aea_skill_names_exist(self):
        for row in matrix_rows():
            for name in [row["expect"], *row["also_ok"]]:
                if name and name.startswith("aea-"):
                    self.assertTrue((SKILLS / name / "SKILL.md").is_file(), name)

    def test_decision_pack_queries(self):
        rows = [r for r in matrix_rows() if "decision pack" in r["query"].lower() or "decision review pack" in r["query"].lower()
                or "board brief" in r["query"].lower() or "what review does this change" in r["query"].lower()]
        self.assertGreaterEqual(len(rows), 3)
        for row in rows:
            self.assertIn(row["expect"], (CHIEF, GOV), row)
        self.assertTrue(any(r["expect"] == CHIEF and GOV in r["also_ok"] for r in rows))

    def test_preflight_queries(self):
        rows = [r for r in matrix_rows() if "pre-flight" in r["query"].lower() or "preflight" in r["query"].lower()
                or "sunset" in r["query"].lower() or "trust boundar" in r["query"].lower()]
        self.assertGreaterEqual(len(rows), 3)
        for row in rows:
            self.assertIn(row["expect"], (CHIEF, GOV), row)
            self.assertTrue({CHIEF, GOV} & ({row["expect"]} | set(row["also_ok"])), row)
        self.assertTrue(any("sarif" in r["query"].lower() for r in rows))

    def test_explore_queries(self):
        rows = [r for r in matrix_rows() if "explorer" in r["query"].lower() or "browsable" in r["query"].lower()
                or "clickable view" in r["query"].lower()]
        self.assertGreaterEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(CHIEF, row["expect"], row)

    def test_do_not_over_govern_negatives(self):
        markers = ("rename the parseDate helper", "null pointer", "CSS padding", "informal brainstorm", "retry loop")
        rows = [r for r in matrix_rows() if any(m.lower() in r["query"].lower() for m in markers)]
        self.assertGreaterEqual(len(rows), 4)
        for row in rows:
            self.assertIsNone(row["expect"], row)
            self.assertFalse(any(name.startswith("aea-") for name in row["also_ok"]), row)

    def test_module_version_stays_pinned(self):
        self.assertEqual("3.0.1", tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]["version"])


class ClassifyTest(unittest.TestCase):
    def bucket(self, row) -> str:
        return summarize_routing.classify(row)[0]

    def test_matrix_rows(self):
        rows = MATRIX_RESULT["results"]
        self.assertEqual(["passed", "passed", "routing_misses", "routing_misses", "quota_or_infra_errors", "quota_or_infra_errors",
                          "quota_or_infra_errors", "quota_or_infra_errors"], [self.bucket(r) for r in rows])

    def test_generic_shapes(self):
        self.assertEqual("quota_or_infra_errors", self.bucket({"query": "a", "is_error": True, "passed": False}))
        self.assertEqual("quota_or_infra_errors", self.bucket({"query": "a", "error": "rate_limit_error", "ok": False}))
        self.assertEqual("quota_or_infra_errors", self.bucket({"query": "a", "status": "error"}))
        self.assertEqual("quota_or_infra_errors", self.bucket({"query": "a", "status": "HTTP 429 rate limited"}))
        self.assertEqual("quota_or_infra_errors", self.bucket({"query": "a", "pass": None}))
        self.assertEqual("quota_or_infra_errors", self.bucket("not a row"))
        self.assertEqual("passed", self.bucket({"query": "a", "status": "passed"}))
        self.assertEqual("passed", self.bucket({"query": "a", "ok": True}))
        self.assertEqual("routing_misses", self.bucket({"query": "a", "status": "failed"}))
        self.assertEqual("routing_misses", self.bucket({"query": "a", "passed": False, "error": ""}))
        self.assertEqual("passed", self.bucket({"query": "a", "expect": CHIEF, "also_ok": [GOV], "actual": GOV}))
        self.assertEqual("routing_misses", self.bucket({"query": "a", "expect": None, "also_ok": [], "actual": CHIEF}))

    def test_errors_are_never_routing_misses(self):
        for row in (*MATRIX_RESULT["results"], *TRIGGERS_RESULT["results"]):
            if row["errors"]:
                self.assertEqual("quota_or_infra_errors", self.bucket(row), row["query"])


class SummarizeTest(unittest.TestCase):
    def test_matrix_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows, meta = summarize_routing.load_rows(write_json(tmp, "matrix-result.json", MATRIX_RESULT))
        summary = summarize_routing.summarize(rows, meta, source="matrix-result.json")
        self.assertEqual((8, 2, 2, 4), (summary["total_rows"], summary["passed"], summary["routing_misses"],
                                        summary["quota_or_infra_errors"]))
        self.assertEqual(0.5, summary["error_free_pass_rate"])
        self.assertEqual("matrix", summary["kind"])
        self.assertEqual("20261218-000000-trigger-matrix", summary["run_id"])
        misses = summary["rows"]["routing_misses"]
        self.assertEqual(sorted(m["query"] for m in misses), [m["query"] for m in misses])
        self.assertIn("aea-phase-b-biz-arch", next(m["reason"] for m in misses if "explorer" in m["query"]))
        self.assertIn("no skill", next(m["reason"] for m in misses if "parseDate" in m["query"]))
        self.assertIn("429", next(e["reason"] for e in summary["rows"]["quota_or_infra_errors"] if "WP2" in e["query"]))

    def test_triggers_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows, meta = summarize_routing.load_rows(write_json(tmp, "triggers-result.json", TRIGGERS_RESULT))
        summary = summarize_routing.summarize(rows, meta, source="triggers-result.json")
        self.assertEqual((6, 2, 2, 2), (summary["total_rows"], summary["passed"], summary["routing_misses"],
                                        summary["quota_or_infra_errors"]))
        self.assertEqual(0.5, summary["error_free_pass_rate"])
        self.assertEqual(f"triggers:{CHIEF}", summary["kind"])
        reasons = {m["query"]: m["reason"] for m in summary["rows"]["routing_misses"]}
        self.assertIn("should trigger", reasons["Generate the architecture explorer"])
        self.assertIn("should not trigger", reasons["fix the null pointer in the unit test"])

    def test_all_rows_quota_errored(self):
        rows = [matrix_row(f"query {i}", CHIEF, runs=0, passed=None, errors=["error: 429 rate_limit_error"]) for i in range(5)]
        summary = summarize_routing.summarize(rows, {}, source="matrix-result.json")
        self.assertEqual((5, 0, 0, 5), (summary["total_rows"], summary["passed"], summary["routing_misses"],
                                        summary["quota_or_infra_errors"]))
        self.assertIsNone(summary["error_free_pass_rate"])
        md = summarize_routing.render_md(summary)
        self.assertIn("| error_free_pass_rate | n/a |", md)
        self.assertIn("says nothing about routing", md)
        self.assertIn("## Routing misses (0)", md)

    def test_accepted_container_shapes(self):
        row = {"query": "a", "status": "passed"}
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in (("list.json", [row]), ("rows.json", {"rows": [row]}), ("queries.json", {"queries": [row]}),
                               ("results.json", {"results": [row]})):
                rows, _ = summarize_routing.load_rows(write_json(tmp, name, data))
                self.assertEqual([row], rows, name)
            empty = summarize_routing.summarize(summarize_routing.load_rows(write_json(tmp, "empty.json", []))[0])
            self.assertEqual(0, empty["total_rows"])
            self.assertIsNone(empty["error_free_pass_rate"])
            for name, data in (("scalar.json", 3), ("norows.json", {"summary": {}})):
                with self.assertRaises(summarize_routing.ResultError):
                    summarize_routing.load_rows(write_json(tmp, name, data))

    def test_summary_is_deterministic(self):
        rows = list(MATRIX_RESULT["results"])
        first = summarize_routing.summarize(rows, MATRIX_RESULT, source="m.json")
        second = summarize_routing.summarize(list(reversed(rows)), MATRIX_RESULT, source="m.json")
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual(summarize_routing.render_md(first), summarize_routing.render_md(second))

    def test_main_in_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_json(tmp, "matrix-result.json", MATRIX_RESULT)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = summarize_routing.main([str(path), "--format", "json"])
        self.assertEqual(0, code)
        self.assertEqual(4, json.loads(out.getvalue())["quota_or_infra_errors"])


class CliTest(unittest.TestCase):
    def test_format_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_json(tmp, "triggers-result.json", TRIGGERS_RESULT)
            first, second = run_cli(str(path), "--format", "json"), run_cli(str(path), "--format", "json")
        self.assertEqual(0, first.returncode, first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        data = json.loads(first.stdout)
        self.assertEqual({"passed": 2, "routing_misses": 2, "quota_or_infra_errors": 2, "total_rows": 6, "error_free_pass_rate": 0.5},
                         {k: data[k] for k in ("passed", "routing_misses", "quota_or_infra_errors", "total_rows", "error_free_pass_rate")})
        self.assertEqual("triggers-result.json", data["source"])

    def test_format_md_is_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_json(tmp, "matrix-result.json", MATRIX_RESULT)
            default, md = run_cli(str(path)), run_cli(str(path), "--format", "md")
        self.assertEqual(0, md.returncode, md.stderr)
        self.assertEqual(default.stdout, md.stdout)
        self.assertIn("# Routing eval summary", md.stdout)
        self.assertIn("| routing_misses | 2 |", md.stdout)
        self.assertIn("| quota_or_infra_errors | 4 |", md.stdout)
        self.assertIn("| error_free_pass_rate | 50.00% |", md.stdout)
        self.assertIn("## Quota or infrastructure errors (4)", md.stdout)
        self.assertNotIn("\r", md.stdout)

    def test_missing_and_invalid_files_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "broken.json"
            bad.write_bytes(b"{not json")
            missing = run_cli(str(Path(tmp) / "nope.json"))
            invalid = run_cli(str(bad))
            unrecognised = run_cli(str(write_json(tmp, "scalar.json", 42)))
        for result in (missing, invalid, unrecognised):
            self.assertEqual(2, result.returncode, result.stderr)
            self.assertIn("summarize_routing:", result.stderr)
            self.assertEqual("", result.stdout)

    def test_summarizer_hygiene(self):
        text = SUMMARIZER.read_bytes().decode("utf-8")
        self.assertNotIn("\r", text)
        self.assertTrue(text.endswith("\n"))
        self.assertNotRegex(text, r"(?m)^\s*(import|from)\s+(?!__future__|argparse|json|re|sys|pathlib)\w+", "stdlib only")
        for mark in ("TOGAF", "ArchiMate"):
            self.assertNotIn(mark, text.replace(f"{mark}®", ""))


if __name__ == "__main__":
    unittest.main()

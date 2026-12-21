# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.2.0 slice 3: the end-to-end benchmark suite (evals/run_evals.py and evals/fixtures/): every scenario
passes (v2.3 adds `impact_trust_lineage`, v2.4 `decision_preflight_explorer`), the report is deterministic, the CLI's json and md output, a broken fixture is caught, the fixtures are never
changed, and LF line endings and trademark wording across evals/.
Run: .venv/Scripts/python.exe -W error -m unittest tests/aea/bmod-aea/test_aea_evals.py"""

import contextlib
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
EVALS = ROOT / "evals"
RUNNER = EVALS / "run_evals.py"
FIXTURES = EVALS / "fixtures"
BMOD_TOML = ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
SCENARIOS = ["greenfield", "brownfield_modernization", "regulated_organization", "negative_evidence_unknown", "impact_trust_lineage",
             "decision_preflight_explorer", "baseline_dispensations"]
TIERS = {"greenfield": "lite", "brownfield_modernization": "initiative", "regulated_organization": "enterprise", "negative_evidence_unknown": "lite",
         "impact_trust_lineage": "initiative", "decision_preflight_explorer": "initiative", "baseline_dispensations": "lite"}

spec = importlib.util.spec_from_file_location("run_evals", RUNNER)
run_evals = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_evals)


def fixture_digest() -> dict:
    """{relative path: sha256} of every file under evals/fixtures/."""
    return {p.relative_to(FIXTURES).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(FIXTURES.rglob("*")) if p.is_file()}


def run_cli(*argv) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, str(RUNNER), *argv], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=600, check=False)


class FullRunTest(unittest.TestCase):
    """One programmatic run of every scenario, shared by the tests below."""

    @classmethod
    def setUpClass(cls):
        cls.before = fixture_digest()
        cls.report = run_evals.run_evals()
        cls.after = fixture_digest()

    def scenario(self, name):
        return next(s for s in self.report["scenarios"] if s["name"] == name)

    def test_every_scenario_passes(self):
        failed = [(s["name"], a) for s in self.report["scenarios"] for a in s["assertions"] if not a["ok"]]
        self.assertEqual(failed, [])
        self.assertTrue(self.report["ok"])
        self.assertEqual(self.report["counts"]["scenarios"], 7)
        self.assertEqual((self.report["counts"]["passed"], self.report["counts"]["failed"], self.report["counts"]["assertions_failed"]), (7, 0, 0))

    def test_scenarios_in_fixed_order_with_tiers(self):
        self.assertEqual([s["name"] for s in self.report["scenarios"]], SCENARIOS)
        self.assertEqual({s["name"]: s["tier"] for s in self.report["scenarios"]}, TIERS)
        for s in self.report["scenarios"]:
            self.assertGreaterEqual(len(s["assertions"]), 10, s["name"])

    def test_required_assertions_present(self):
        names = {s["name"]: {a["name"] for a in s["assertions"]} for s in self.report["scenarios"]}
        self.assertTrue({"check ok with 0 errors and 0 warnings", "tier resolves lite", "SARIF is version 2.1.0 with 0 results",
                         "query slice fits 2048 bytes", "import adds every exported element and relationship"} <= names["greenfield"])
        self.assertTrue({"tier resolves initiative", "process ok with baseline and target processes", "process tree roots are L1 with no parent",
                         "query returns the governing accepted ADR, not the superseded one", "pr-check --format json --strict exits 0"} <= names["brownfield_modernization"])
        self.assertTrue({"tier resolves enterprise", "query carries dispensation_state active for the dispensed ADR",
                         "pr-check --format sarif --strict exits 0", "exchange round trip keeps every evidence field"} <= names["regulated_organization"])
        self.assertTrue({"check does not crash", "check flags exactly the expected evidence findings", "pr-check --format json --strict exits 1",
                         "pr-check --format sarif --strict exits 1", "gate ef warns on every `evidence: unknown` item"} <= names["negative_evidence_unknown"])
        self.assertTrue({"check ok with 0 errors and 0 warnings", "impact direct bucket is exact", "both: trust zone crossings dmz -> internal -> restricted",
                         "both: data lineage lists both Data Entities, the patient profile as restricted PII",
                         "potential impact names its weak edge or its process and ADR co-mention",
                         "lineage Data Entities map to ArchiMate® Data Objects through the rule pack",
                         "an all-unknown --target exits 2 with a suggestion",
                         "check flags the bad pii as an error and the unknown classification as a warning"} <= names["impact_trust_lineage"])
        self.assertTrue({"check has 0 errors and flags the overdue ADR review", "tier resolves initiative",
                         "decision-pack is critical with a full-board review route (score 15)",
                         "decision-pack raises exactly the expected DEC signals",
                         "decision-pack: ADR1's dispensation DS1 is expiring within the horizon, covering its departure",
                         "decision-pack TIME: stated Migrate, derived Eliminate and Invest",
                         "decision-pack sunset: the fare engine reaches its sunset within the horizon",
                         "decision-pack --format md carries the tier, signals, dispensation, TIME, checklist and trademark notice",
                         "preflight of a warnings-only proposal exits 0 (lenient)", "preflight --strict of the same proposal exits 1",
                         "preflight of a blocking proposal exits 1 even when lenient",
                         "blocking preflight: PF-12 on the eliminated gateway, PF-22 on rider data across a zone boundary",
                         "blocking preflight drift: PF-11 for a material change with no gap declared",
                         "preflight SARIF is 2.1.0 from bmad-aea at the module version, PF-12 and PF-22 as errors",
                         "preflight never writes a proposal into the model",
                         "explorer page is self-contained: a CSP meta tag and no external resource",
                         "explorer embeds aea-explorer/1 JSON at the module version and the --as-of date",
                         "explore with the same --as-of writes a byte-identical file"} <= names["decision_preflight_explorer"])

    def test_report_holds_no_paths_or_wall_clock(self):
        text = json.dumps(self.report)
        self.assertNotIn(tempfile.gettempdir().replace("\\", "\\\\"), text)
        self.assertNotIn(str(ROOT).replace("\\", "\\\\"), text)
        if dt.date.today() != run_evals.REFERENCE_DATE:
            self.assertNotIn(dt.date.today().isoformat(), text)
        self.assertEqual(self.report["reference_date"], "2026-12-01")

    def test_fixtures_untouched_by_the_run(self):
        self.assertEqual(self.before, self.after)
        self.assertEqual(sorted(p.name for p in FIXTURES.iterdir() if p.is_dir()), sorted(SCENARIOS))
        self.assertFalse(any(p.name in ("views", "exports", "publish") for p in FIXTURES.rglob("*")))


class CliTest(unittest.TestCase):
    def test_json_output_is_deterministic_and_matches_the_api(self):
        before = fixture_digest()
        first, second = run_cli("--format", "json", "--scenario", "greenfield"), run_cli("--scenario", "greenfield")
        self.assertEqual((first.returncode, second.returncode), (0, 0), first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertNotIn("\r", first.stdout)
        data = json.loads(first.stdout)
        self.assertEqual(data, run_evals.run_evals(["greenfield"]))
        self.assertEqual([s["name"] for s in data["scenarios"]], ["greenfield"])
        self.assertEqual(fixture_digest(), before)

    def test_markdown_output(self):
        done = run_cli("--format", "md", "--scenario", "negative_evidence_unknown")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(done.stdout.startswith("# aea end-to-end benchmark\n"))
        self.assertIn("**PASS**: 1 of 1 scenarios passed", done.stdout)
        self.assertIn("| negative_evidence_unknown | lite | PASS |", done.stdout)
        self.assertIn("- [x] check flags exactly the expected evidence findings", done.stdout)
        self.assertNotIn("- [ ]", done.stdout)

    def test_unknown_scenario_is_rejected(self):
        done = run_cli("--scenario", "nope")
        self.assertEqual(done.returncode, 2)
        with self.assertRaises(ValueError):
            run_evals.run_evals(["nope"])


class FailureDetectionTest(unittest.TestCase):
    def test_a_broken_fixture_fails_the_scenario_and_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixtures = Path(tmp) / "fixtures"
            shutil.copytree(FIXTURES / "greenfield", fixtures / "greenfield")
            app = fixtures / "greenfield" / "model" / "application.yaml"
            app.write_text(app.read_text(encoding="utf-8").replace("type: Logical Application Component", "type: Spaceship"), encoding="utf-8", newline="\n")
            out = io.StringIO()
            with mock.patch.object(run_evals, "FIXTURES", fixtures), contextlib.redirect_stdout(out):
                code = run_evals.main(["--scenario", "greenfield", "--format", "md"])
        self.assertEqual(code, 1)
        self.assertIn("**FAIL**", out.getvalue())
        self.assertIn("- [ ] check exits 0 with JSON", out.getvalue())

    def test_a_silent_pass_on_the_negative_fixture_is_caught(self):
        """Removing the evidence problems makes the negative scenario fail: it demands the findings, not just no crash."""
        with tempfile.TemporaryDirectory() as tmp:
            fixtures = Path(tmp) / "fixtures"
            shutil.copytree(FIXTURES / "greenfield", fixtures / "negative_evidence_unknown")
            with mock.patch.object(run_evals, "FIXTURES", fixtures):
                report = run_evals.run_evals(["negative_evidence_unknown"])
        self.assertFalse(report["ok"])
        failed = {a["name"] for a in report["scenarios"][0]["assertions"] if not a["ok"]}
        self.assertIn("check flags exactly the expected evidence findings", failed)
        self.assertIn("pr-check --format json --strict exits 1", failed)


class ShiftDatesTest(unittest.TestCase):
    def test_moves_real_dates_by_the_days_past_the_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "model").mkdir()
            path = folder / "model" / "x.yaml"
            path.write_text("a: 2026-11-21\nb: '2027-01-31'\nc: 2026-02-30\nd: 12026-01-01\nid: v-2026-01-01x\n", encoding="utf-8", newline="\n")
            moved = run_evals.shift_dates(folder, run_evals.REFERENCE_DATE + dt.timedelta(days=10))
            text = path.read_bytes().decode("utf-8")
        self.assertEqual(moved, 2)
        self.assertEqual(text, "a: 2026-12-01\nb: '2027-02-10'\nc: 2026-02-30\nd: 12026-01-01\nid: v-2026-01-01x\n")

    def test_no_shift_on_the_reference_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.yaml"
            path.write_text("when: 2026-09-15\n", encoding="utf-8", newline="\n")
            run_evals.shift_dates(Path(tmp), run_evals.REFERENCE_DATE)
            self.assertEqual(path.read_text(encoding="utf-8"), "when: 2026-09-15\n")


class HygieneTest(unittest.TestCase):
    NEW_FILES = [EVALS / "README.md", RUNNER, *sorted(FIXTURES.rglob("*.yaml"))]

    def test_lf_line_endings_across_evals(self):
        files = [p for p in sorted(EVALS.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
        self.assertGreater(len(files), 20)
        for path in files + [Path(__file__)]:
            self.assertNotIn(b"\r", path.read_bytes(), path)
        for path in self.NEW_FILES + [Path(__file__)]:
            self.assertTrue(path.read_bytes().endswith(b"\n"), path)  # the benchmark's own files end with a newline

    def test_trademark_wording_in_the_benchmark(self):
        for path in self.NEW_FILES:
            text = path.read_text(encoding="utf-8")
            for mark in ("TOGAF", "ArchiMate"):
                start = 0
                while (i := text.find(mark, start)) != -1:
                    self.assertEqual(text[i + len(mark):i + len(mark) + 1], "®", f"{mark} without ® in {path.name}")
                    start = i + 1
        self.assertIn("TOGAF®", (EVALS / "README.md").read_text(encoding="utf-8"))
        self.assertIn("ArchiMate®", (EVALS / "README.md").read_text(encoding="utf-8"))

    def test_fixtures_are_original_synthetic_content(self):
        banned = ("APQC", "ITIL", "COBIT", "ISO ", "The Open Group", "Copyright")
        for path in sorted(FIXTURES.rglob("*")):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                for word in banned:
                    self.assertNotIn(word, text, f"{word} in {path}")
        for name in SCENARIOS:
            self.assertIn("Synthetic", (FIXTURES / name / "manifest.yaml").read_text(encoding="utf-8"), name)

    def test_no_hardcoded_absolute_paths(self):
        for path in (RUNNER, Path(__file__), EVALS / "README.md"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"[A-Za-z]:\\\\?[A-Za-z]", path.name)
            self.assertNotIn("/" + "Users/", text, path.name)

    def test_module_version_stays_pinned(self):
        self.assertEqual(tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]["version"], "3.1.5")


if __name__ == "__main__":
    unittest.main()

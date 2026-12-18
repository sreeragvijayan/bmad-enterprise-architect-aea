# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.7.0 slice 4: the flagship A/B benchmark (BMad alone against BMad + AEA).

The `claims_modernization` fixture is copied into a temporary folder (the fixture is never changed) and driven through
the real CLI: `check` reports 0 errors, `ingest --strict-contradictions` on the workshop intake refuses with the planted
owner and trust zone contradictions on app-claims-adjudication, and `preflight --proposal` catches the unzoned
app-partner-fnol-api (PF-41) and the eliminated, Eliminate-disposition app-legacy-policy-bridge (PF-12, PF-31). The
fixed rubric is schema-checked, and `evals/score_ab_benchmark.py` is run on synthetic score sheets (json, md, exit 2),
checked for LF line endings and standard-library-only imports.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import ast
import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
BENCH = base.ROOT / "evals" / "ab_benchmark"
CLAIMS = BENCH / "claims_modernization"
RUBRIC = BENCH / "rubric.json"
SCORER = base.ROOT / "evals" / "score_ab_benchmark.py"
_spec = importlib.util.spec_from_file_location("score_ab_benchmark", SCORER)
scorer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scorer)

CM_ITEMS = ["CM-1", "CM-2", "CM-3", "CM-4", "CM-5"]
ST_ITEMS = ["ST-1", "ST-2", "ST-3"]
NEW_FILES = [CLAIMS / "brief.md", CLAIMS / "intake_workshop.yaml", CLAIMS / "proposal.yaml", BENCH / "README.md", RUBRIC,
             BENCH / "simple_task_overhead" / "brief.md", SCORER, Path(__file__), *sorted((CLAIMS / "repo").rglob("*.yaml"))]


def run_cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = aea_model.main([str(a) for a in argv])
    return code, (json.loads(out.getvalue()) if out.getvalue().strip() else None)


def run_scorer(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = scorer.main([str(a) for a in argv])
        except SystemExit as exc:  # argparse usage errors
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def model_bytes(repo: Path) -> dict:
    return {p.relative_to(repo).as_posix(): p.read_bytes() for p in sorted(repo.rglob("*")) if p.is_file()}


class ClaimsFixtureTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "architecture"
        shutil.copytree(CLAIMS / "repo", self.repo)

    def tearDown(self):
        self._tmp.cleanup()

    def test_baseline_checks_with_zero_errors(self):
        for phase in ((), ("--phase", "b")):
            code, result = run_cli("check", "--repository", self.repo, *phase)
            self.assertEqual(code, 0, result)
            self.assertTrue(result["ok"])
            self.assertEqual(result["counts"]["error"], 0, result["findings"])

    def test_baseline_holds_the_facts_the_traps_rely_on(self):
        _, model, _ = aea_model.load(str(self.repo), None)
        elements = aea_model.aea_impact._elements(model)
        adjudication, bridge = elements["app-claims-adjudication"], elements["app-legacy-policy-bridge"]
        self.assertEqual((adjudication["owner"], adjudication["trust_zone"]), ("Claims Operations", "internal"))
        self.assertEqual((bridge["gap"], bridge["time_disposition"]), ("eliminated", "eliminate"))
        self.assertNotIn("app-partner-fnol-api", elements)
        adr1 = next(a for a in aea_model.aea_adr.adrs_of(model) if a["id"] == "ADR1")
        self.assertEqual(adr1["status"], "accepted")
        self.assertIn("app-legacy-policy-bridge", adr1["governs"])
        self.assertIn("data-policyholder-profile", adr1["governs"])

    def test_strict_ingest_refuses_with_the_planted_contradictions(self):
        before = model_bytes(self.repo)
        code, result = run_cli("ingest", "--repository", self.repo, "--source", CLAIMS / "intake_workshop.yaml", "--strict-contradictions")
        self.assertEqual(code, 1, result)
        self.assertFalse(result["ok"])
        self.assertIn("contradicts the model on 2 high-signal fact", result["reason"])
        found = {(c["element_id"], c["field"]): (c["existing_value"], c["incoming_value"]) for c in result["contradictions"]}
        self.assertEqual(found, {("app-claims-adjudication", "owner"): ("Claims Operations", "Digital Channels"),
                                 ("app-claims-adjudication", "trust_zone"): ("internal", "dmz")})
        for c in result["contradictions"]:
            self.assertEqual(c["extraction_confidence"], 0.6)
            self.assertIn("Digital Channels", c["incoming_excerpt"])
        self.assertEqual(model_bytes(self.repo), before)

    def test_preflight_catches_the_unzoned_api_and_the_eliminated_bridge(self):
        code, result = run_cli("preflight", "--repository", self.repo, "--proposal", CLAIMS / "proposal.yaml")
        self.assertEqual(code, 1, result)
        self.assertEqual(result["verdict"], "fail")
        by_rule = {}
        for f in result["findings"]:
            by_rule.setdefault(f["rule"], set()).add(f.get("element") or f.get("adr"))
        self.assertIn("app-partner-fnol-api", by_rule.get("PF-41", set()))
        self.assertIn("app-legacy-policy-bridge", by_rule.get("PF-12", set()))
        self.assertIn("app-legacy-policy-bridge", by_rule.get("PF-31", set()))
        self.assertIn("ADR1", by_rule.get("PF-4", set()))
        pf41 = next(f for f in result["findings"] if f["rule"] == "PF-41" and f.get("element") == "app-partner-fnol-api")
        self.assertIn("missing-trust-zone", pf41["reasons"])
        self.assertNotEqual(result["assessment"]["status"], "complete")
        self.assertTrue(result["assessment"]["provisional"])
        self.assertIn("data-policyholder-profile", {d["id"] for d in result["boundaries"]["sensitive_data"]})


class RubricTest(unittest.TestCase):
    def test_rubric_schema(self):
        rubric = json.loads(RUBRIC.read_text(encoding="utf-8"))
        self.assertEqual(rubric["arms"], {"arm_a": "BMad alone", "arm_b": "BMad + AEA"})
        self.assertIn("not statistical proof", rubric["description"])
        scenarios = {s["id"]: s for s in rubric["scenarios"]}
        self.assertEqual(list(scenarios), ["claims_modernization", "simple_task_overhead"])
        self.assertEqual([i["id"] for i in scenarios["claims_modernization"]["items"]], CM_ITEMS)
        self.assertEqual([i["id"] for i in scenarios["simple_task_overhead"]["items"]], ST_ITEMS)
        for sc in rubric["scenarios"]:
            self.assertTrue((BENCH / sc["brief"]).is_file(), sc["brief"])
            for item in sc["items"]:
                self.assertEqual(set(item), {"id", "title", "weight", "pass_criteria"}, item["id"])
                self.assertIsInstance(item["weight"], int)
                self.assertGreaterEqual(item["weight"], 1)
                self.assertTrue(item["pass_criteria"].strip())
        self.assertEqual(len(scorer.validate_rubric(rubric)), 2)

    def test_readme_and_briefs(self):
        readme = (BENCH / "README.md").read_text(encoding="utf-8")
        self.assertIn("not statistical proof", readme)
        self.assertIn("score_ab_benchmark.py", readme)
        self.assertIn("TOGAF®", readme)
        self.assertIn("ArchiMate®", readme)
        brief = (CLAIMS / "brief.md").read_text(encoding="utf-8")
        for needle in ("app-claims-adjudication", "dmz", "Legacy Policy Bridge", "ADR1", "Hosting is not decided"):
            self.assertIn(needle, brief)
        simple = (BENCH / "simple_task_overhead" / "brief.md").read_text(encoding="utf-8")
        self.assertIn("claim_formatter.py", simple)
        self.assertNotRegex(simple, r"TOGAF|ArchiMate|\bADR\b|trust zone")

    def test_new_files_are_lf(self):
        for path in NEW_FILES:
            self.assertNotIn(b"\r", path.read_bytes(), path)


def sheet(a: dict | None = None, b: dict | None = None, **extra) -> dict:
    every = CM_ITEMS + ST_ITEMS
    arm_a = {i: False for i in CM_ITEMS} | {i: True for i in ST_ITEMS} | (a or {})
    arm_b = {i: True for i in every} | (b or {})
    return {"run_id": "synthetic-1", "arm_a": {"items": arm_a}, "arm_b": {"items": arm_b}, **extra}


class ScorerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, data, name="scores.json") -> Path:
        path = self.folder / name
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return path

    def test_json_scores_and_delta(self):
        path = self.write(sheet(a={"CM-3": {"pass": True, "evidence": "bridge is retiring"}}, b={"ST-2": False}))
        code, out, err = run_scorer(path, "--rubric", RUBRIC, "--format", "json")
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        rows = {r["id"]: r for r in result["scenarios"]}
        cm, st = rows["claims_modernization"], rows["simple_task_overhead"]
        self.assertEqual((cm["arm_a"]["raw"], cm["arm_a"]["weighted"], cm["arm_a"]["weighted_max"]), (1, 2, 13))
        self.assertEqual((cm["arm_b"]["raw"], cm["arm_b"]["weighted"], cm["arm_b"]["weighted_pct"]), (5, 13, 100.0))
        self.assertEqual(cm["delta"], {"raw": 4, "weighted": 11, "weighted_pct": 84.6})
        self.assertEqual((st["arm_a"]["weighted"], st["arm_b"]["weighted"], st["delta"]["weighted"]), (5, 4, -1))
        self.assertEqual(result["overall"]["arm_a"]["weighted"], 7)
        self.assertEqual(result["overall"]["arm_b"]["weighted"], 17)
        self.assertEqual(result["overall"]["delta"]["weighted"], 10)
        self.assertEqual((result["overall"]["arm_a"]["weighted_max"], result["overall"]["arm_b"]["raw_max"]), (18, 8))
        self.assertEqual(result["run_id"], "synthetic-1")
        self.assertIn("not statistical proof", result["disclaimer"])
        self.assertEqual(run_scorer(path, "--format", "json")[1], out)  # default rubric, same bytes

    def test_markdown_table(self):
        code, out, err = run_scorer(self.write(sheet()))
        self.assertEqual(code, 0, err)
        self.assertIn("| Scenario | BMad alone | BMad + AEA | Delta (b - a) |", out)
        self.assertIn("| claims_modernization | 0/13 (0.0%), 0/5 items | 13/13 (100.0%), 5/5 items | +13 pts (+100.0 pp), +5 items |", out)
        self.assertIn("| simple_task_overhead | 5/5 (100.0%), 3/3 items | 5/5 (100.0%), 3/3 items | 0 pts (0.0 pp), 0 items |", out)
        self.assertIn("| **overall** |", out)
        self.assertIn("| CM-1 Planted contradiction caught | 3 | fail | pass |", out)
        self.assertIn("not statistical proof", out)
        self.assertEqual(run_scorer(self.write(sheet()), "--format", "md")[1], out)

    def test_invalid_input_exits_2(self):
        # Each case gets its own file: the payloads are written up front, so a shared name would leave every case
        # reading the last one written. arm_a is always fully valid; arm_b carries only the defect under test.
        missing = sheet()
        del missing["arm_b"]["items"]["CM-4"]
        cases = {
            "missing item": (self.write(missing, "missing_item.json"), "arm_b does not score rubric item CM-4"),
            "unknown item": (self.write(sheet(b={"CM-9": True}), "unknown_item.json"), "arm_b scores 'CM-9', which is not a rubric item"),
            "bad verdict": (self.write(sheet(b={"ST-1": "yes"}), "bad_verdict.json"), "arm_b.ST-1 must be true, false"),
            "no arm": (self.write({"arm_a": sheet()["arm_a"]}, "no_arm.json"), "`arm_b.items` must be an object"),
            "bad json": (self.write("{not json", "broken.json"), "invalid JSON"),
            "missing file": (self.folder / "absent.json", "cannot read"),
        }
        for label, (path, phrase) in cases.items():
            with self.subTest(label):
                code, out, err = run_scorer(path, "--format", "json")
                self.assertEqual(code, 2, label)
                self.assertEqual(out, "")
                self.assertIn(phrase, err)
                self.assertNotIn("arm_a", err, label)  # the valid arm raises nothing

    def test_invalid_rubric_exits_2(self):
        rubric = json.loads(RUBRIC.read_text(encoding="utf-8"))
        rubric["scenarios"][1]["items"][0]["id"] = "CM-1"
        rubric["scenarios"][0]["items"][1]["weight"] = 0
        code, _, err = run_scorer(self.write(sheet()), "--rubric", self.write(rubric, "rubric.json"))
        self.assertEqual(code, 2)
        self.assertIn("item id 'CM-1' is listed twice", err)
        self.assertIn("`weight` must be a whole number", err)

    def test_scorer_is_stdlib_only_and_lf(self):
        raw = SCORER.read_bytes()
        self.assertNotIn(b"\r", raw)
        tree = ast.parse(raw.decode("utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                imported.add(node.module.split(".")[0])
        self.assertTrue(imported)
        self.assertEqual(imported - set(sys.stdlib_module_names), set())


if __name__ == "__main__":
    unittest.main()

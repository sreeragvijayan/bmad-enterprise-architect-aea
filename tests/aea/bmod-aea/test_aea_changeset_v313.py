# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v3.1.3 slices 1 and 2: `--changeset-out <file.md>` on `ingest-decision` and `import-archimate`, and the runnable `examples/bmad-loop/`.

1. `ingest-decision --changeset-out` (dry run or applied) writes the Markdown change-set with a `## Receipt changes`
   section above `## YAML diff`, naming the ADRs, waivers, building block selections, work package status changes,
   relationships and closed questions of the receipt.
2. `import-archimate --changeset-out` (dry run or applied) writes the Markdown change-set, with no `## Receipt changes`.
3. Without `--changeset-out` stdout, stderr and the exit code are as before: the only difference the flag makes to
   stdout is the added `changeset_markdown` key.
4. LF line endings on the files changed and the size guards of aea_ingest.py and aea_receipts.py.
5. Slice 2: the examples/bmad-loop/ walkthrough (init, ingest, snapshot, handoff, ingest-decision, diff) runs end to end.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_changeset_v313.py"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_handoff_ingest import RECEIPT, IntakeMixin, model_bytes, principled_model  # noqa: E402
from test_aea_publish import PublishTestCase  # noqa: E402

aea_model = base.aea_model
SCRIPTS = Path(aea_model.__file__).resolve().parent


def raw_cli(*argv):
    """Runs the CLI and returns (exit code, raw stdout, raw stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = aea_model.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def section(text: str, heading: str) -> str:
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end != -1 else len(text)]


class DecisionChangesetMarkdownTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(principled_model())

    def decide(self, *extra):
        return self.ingest(RECEIPT, *extra, name="receipt.yaml", command="ingest-decision")

    def test_dry_run_writes_markdown_with_receipt_changes_and_nothing_to_the_model(self):
        before_bytes = model_bytes(self.repo)
        _, model, _ = aea_model.load(str(self.repo), None)
        before = aea_model.model_fingerprint(model)
        out = Path(self.tmp.name) / "review" / "receipt.md"
        result = self.decide("--dry-run", "--changeset-out", str(out))
        self.assertEqual(Path(result["changeset_markdown"]), out)
        self.assertEqual(model_bytes(self.repo), before_bytes)
        self.assertFalse((self.repo / "history").exists())
        text = out.read_text(encoding="utf-8")
        self.assertNotIn("\r", out.read_bytes().decode("utf-8"))
        self.assertIn("dry run (nothing written)", text)
        self.assertIn("- **Command:** pre-decision", text)
        self.assertIn(f"**Model fingerprint before:** `{before}`", text)
        self.assertRegex(text, r"\*\*Model fingerprint after:\*\* `[0-9a-f]{12}`")
        self.assertIn("## Summary", text)
        self.assertIn("| records added | 3 |", text)
        self.assertIn("## YAML diff", text)
        self.assertIn("```diff", text)
        self.assertLess(text.index("## Summary"), text.index("## Receipt changes"))
        self.assertLess(text.index("## Receipt changes"), text.index("## YAML diff"))
        changes = section(text, "## Receipt changes")
        self.assertIn("### Records added", changes)
        self.assertIn("- `ADR1` (Architecture decisions): Event-driven KYC verdicts", changes)
        self.assertIn("`con-sbb-identity-provider-selection` (", changes)
        self.assertIn(", SBB1): Identity provider selection", changes)
        self.assertIn("`con-waiver-manual-kyc-fallback` (", changes)
        self.assertIn(", DS4): Manual KYC fallback [approved]", changes)
        self.assertIn("### Relationships added", changes)
        self.assertIn("-[association:", changes)
        self.assertIn("### Work package status", changes)
        self.assertIn("- `wp-kyc`: unset -> in_progress", changes)
        self.assertIn("### Questions closed", changes)
        self.assertIn("- `cap-kyc`: Is KYC owned centrally? - Yes, by Group Operations.", changes)

    def test_applied_run_writes_markdown_in_applied_mode(self):
        out = Path(self.tmp.name) / "receipt.md"
        result = self.decide("--changeset-out", str(out))
        self.assertIn("snapshot", result)
        changeset = json.loads(Path(result["changeset"]).read_text(encoding="utf-8"))
        text = out.read_text(encoding="utf-8")
        self.assertIn("- **Mode:** applied", text)
        self.assertIn(f"`{changeset['before_fingerprint']}`", text)
        self.assertIn(f"`{changeset['after_fingerprint']}`", text)
        self.assertIn("## Receipt changes", text)
        self.assertIn("`ADR1`", section(text, "## Receipt changes"))
        self.assertEqual(on_disk_adr_ids(self.repo), ["ADR1"])

    def test_receipt_with_no_changes_omits_the_section(self):
        self.decide()
        out = Path(self.tmp.name) / "again.md"
        noop = {"from": "sa", "by": "Winston", "date": "2026-12-12", "work_packages": [{"id": "wp-kyc", "status": "in_progress"}]}
        result = self.ingest(noop, "--dry-run", "--changeset-out", str(out), name="noop.yaml", command="ingest-decision")
        self.assertEqual(result["summary"], {"records_added": 0, "records_updated": 0, "relationships_added": 0, "work_packages": 0,
                                             "questions_closed": 0, "unchanged": 1})
        text = out.read_text(encoding="utf-8")
        self.assertNotIn("## Receipt changes", text)
        self.assertIn("## YAML diff", text)

    def test_without_changeset_out_stdout_stderr_and_exit_code_are_unchanged(self):
        args = ["ingest-decision", "--repository", str(self.repo), "--source", str(self.source(RECEIPT, "receipt.yaml")), "--dry-run"]
        code, out, err = raw_cli(*args)
        self.assertEqual(code, 0)
        plain = json.loads(out)
        self.assertNotIn("changeset_markdown", plain)
        self.assertEqual(out, json.dumps(plain, indent=2, default=str) + "\n")
        md = Path(self.tmp.name) / "receipt.md"
        code2, out2, err2 = raw_cli(*args, "--changeset-out", str(md))
        self.assertEqual((code2, err2), (code, err))
        flagged = json.loads(out2)
        self.assertEqual(flagged.pop("changeset_markdown"), str(md))
        self.assertEqual(json.dumps(flagged, indent=2, default=str) + "\n", out)


def on_disk_adr_ids(repo: Path) -> list:
    from test_aea_handoff_ingest import on_disk
    return [a["id"] for a in on_disk(repo)["motivation"].get("adrs") or []]


class ImportArchimateChangesetMarkdownTest(unittest.TestCase):
    write = base.AeaModelTest.write
    run_cli = base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "a"
        self.repo.mkdir()
        self.write(base.valid_model())
        code, result = self.run_cli("export", "--repository", str(self.repo), "--format", "archimate-xml")
        self.assertEqual(code, 0, result)
        exported = self.repo / "exports" / "archimate-model.xml"
        text = exported.read_text(encoding="utf-8")
        self.assertIn(">Identity Verification<", text)
        self.xml = Path(self.tmp.name) / "renamed.xml"
        self.xml.write_text(text.replace(">Identity Verification<", ">Identity Verification Service<"), encoding="utf-8", newline="\n")

    def test_dry_run_writes_markdown_and_nothing_to_the_model(self):
        before = model_bytes(self.repo)
        out = Path(self.tmp.name) / "review" / "import.md"
        code, result = self.run_cli("import-archimate", str(self.xml), "--repository", str(self.repo), "--dry-run", "--changeset-out", str(out))
        self.assertEqual(code, 0, result)
        self.assertEqual(Path(result["changeset_markdown"]), out)
        self.assertEqual(model_bytes(self.repo), before)
        self.assertFalse((self.repo / "history").exists())
        text = out.read_text(encoding="utf-8")
        self.assertIn("dry run (nothing written)", text)
        self.assertIn("- **Command:** pre-import-archimate", text)
        self.assertIn("## Summary", text)
        self.assertIn("| elements updated | 1 |", text)
        self.assertIn("+    name: Identity Verification Service", text)
        self.assertNotIn("## Receipt changes", text)

    def test_applied_run_writes_markdown_in_applied_mode(self):
        out = Path(self.tmp.name) / "import.md"
        code, result = self.run_cli("import-archimate", str(self.xml), "--repository", str(self.repo), "--changeset-out", str(out))
        self.assertEqual(code, 0, result)
        self.assertIn("snapshot", result)
        text = out.read_text(encoding="utf-8")
        self.assertIn("- **Mode:** applied", text)
        self.assertIn("## YAML diff", text)
        self.assertNotIn("## Receipt changes", text)
        changeset = json.loads(Path(result["changeset"]).read_text(encoding="utf-8"))
        self.assertIn(f"`{changeset['after_fingerprint']}`", text)

    def test_without_changeset_out_stdout_stderr_and_exit_code_are_unchanged(self):
        args = ["import-archimate", str(self.xml), "--repository", str(self.repo), "--dry-run"]
        code, out, err = raw_cli(*args)
        self.assertEqual(code, 0)
        plain = json.loads(out)
        self.assertNotIn("changeset_markdown", plain)
        md = Path(self.tmp.name) / "import.md"
        code2, out2, err2 = raw_cli(*args, "--changeset-out", str(md))
        self.assertEqual((code2, err2), (code, err))
        flagged = json.loads(out2)
        self.assertEqual(flagged.pop("changeset_markdown"), str(md))
        self.assertEqual(json.dumps(flagged, indent=2, default=str) + "\n", out)


class IngestChangesetUnaffectedTest(unittest.TestCase):
    def test_ingest_markdown_has_no_receipt_changes(self):
        md = aea_model.aea_ingest._changeset_markdown({"source": "x", "summary": {"elements_added": 1}}, {}, True)
        self.assertNotIn("## Receipt changes", md)
        self.assertEqual(md, aea_model.aea_ingest._changeset_markdown({"source": "x", "summary": {"elements_added": 1}}, {}, True, None))


EXAMPLE = Path(__file__).resolve().parents[3] / "examples" / "bmad-loop"
EXAMPLE_WP = "wp-fraud-screening-rollout"


class BmadLoopExampleTest(unittest.TestCase):
    """Slice 2: runs every step of examples/bmad-loop/README.md, so the onboarding example cannot rot."""

    def step(self, *argv):
        code, out, err = raw_cli(*argv)
        self.assertEqual(code, 0, (argv[0], out, err))
        return out

    def test_readme_walkthrough_runs_end_to_end(self):
        intake, receipt = EXAMPLE / "intake.yaml", EXAMPLE / "receipt.yaml"
        readme = (EXAMPLE / "README.md").read_text(encoding="utf-8")
        for command in ("init", "ingest --", "--dry-run --changeset-out", "snapshot", f"handoff --repository $OUT/architecture --target sa --work-package {EXAMPLE_WP}",
                        "ingest-decision", "diff --repository $OUT/architecture --since", "--format md"):
            self.assertIn(command, readme, command)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            repo = str(out_dir / "architecture")
            intake_md, receipt_md = out_dir / "review" / "intake.md", out_dir / "review" / "receipt.md"
            snap = out_dir / "snapshots" / "after-intake.json"
            self.step("init", "--repository", repo)
            dry = json.loads(self.step("ingest", "--repository", repo, "--source", str(intake), "--dry-run", "--changeset-out", str(intake_md)))
            self.assertTrue(dry["dry_run"])
            self.assertEqual(Path(dry["changeset_markdown"]), intake_md)
            self.assertFalse((out_dir / "architecture" / "history").exists())
            self.step("ingest", "--repository", repo, "--source", str(intake))
            check = json.loads(self.step("check", "--repository", repo))
            self.assertTrue(check["ok"])
            self.assertEqual((check["counts"]["error"], check["counts"]["warning"]), (0, 0))
            self.assertGreaterEqual(check["counts"]["elements"], 9)
            self.step("snapshot", "--repository", repo, "--out", str(snap))
            self.step("handoff", "--repository", repo, "--target", "sa", "--work-package", EXAMPLE_WP, "--markdown-only")
            handoff_md = out_dir / "architecture" / "handoff" / EXAMPLE_WP / f"Handoff-{EXAMPLE_WP}.md"
            self.assertIn("Return receipt (`ingest-decision`)", handoff_md.read_text(encoding="utf-8"))
            decided = json.loads(self.step("ingest-decision", "--repository", repo, "--source", str(receipt), "--dry-run", "--changeset-out", str(receipt_md)))
            self.assertTrue(decided["dry_run"])
            self.assertEqual(Path(decided["changeset_markdown"]), receipt_md)
            self.step("ingest-decision", "--repository", repo, "--source", str(receipt))
            self.assertEqual(on_disk_adr_ids(out_dir / "architecture"), ["ADR1"])
            check = json.loads(self.step("check", "--repository", repo))
            self.assertEqual((check["counts"]["error"], check["counts"]["warning"]), (0, 0))
            diff = self.step("diff", "--repository", repo, "--since", str(snap), "--format", "md")
            for path in (intake_md, receipt_md):
                self.assertNotIn(b"\r", path.read_bytes(), path)
            intake_text, receipt_text = intake_md.read_text(encoding="utf-8"), receipt_md.read_text(encoding="utf-8")
        self.assertIn("## YAML diff", intake_text)
        self.assertIn("cap-fraud-screening", intake_text)
        self.assertNotIn("## Receipt changes", intake_text)
        changes = section(receipt_text, "## Receipt changes")
        self.assertIn("`ADR1`", changes)
        self.assertIn(f"- `{EXAMPLE_WP}`: unset -> in_progress", changes)
        self.assertIn("- `cap-fraud-screening`: Buy or build fraud scoring?", changes)
        self.assertIn("# Model diff", diff)
        self.assertIn("| changed | 1 |", diff)
        self.assertIn("| open questions resolved | 1 |", diff)
        self.assertIn(f"- {EXAMPLE_WP}", section(diff, "## Changed"))
        self.assertIn("- cap-fraud-screening: Buy or build fraud scoring?", section(diff, "## Open questions resolved"))

    def test_example_files_use_lf_and_carry_the_sample_data_notice(self):
        for name in ("intake.yaml", "receipt.yaml", "README.md"):
            raw = (EXAMPLE / name).read_bytes()
            self.assertNotIn(b"\r", raw, name)
            self.assertIn(b"llustrative sample data only", raw, name)
        self.assertIn("from: sa", (EXAMPLE / "receipt.yaml").read_text(encoding="utf-8"))


class FilesTest(unittest.TestCase):
    def test_line_endings_and_size_guards(self):
        for name in ("aea_model.py", "aea_ingest.py", "aea_receipts.py", "aea_xml.py"):
            self.assertNotIn(b"\r", (SCRIPTS / name).read_bytes(), name)
        self.assertNotIn(b"\r", Path(__file__).read_bytes())
        self.assertLessEqual((SCRIPTS / "aea_ingest.py").read_bytes().count(b"\n"), 950)
        self.assertLessEqual((SCRIPTS / "aea_receipts.py").read_bytes().count(b"\n"), 720)  # v3.1.4 flow_controls

    def test_cli_parsers_accept_changeset_out(self):
        for command in ("ingest", "ingest-decision", "import-archimate"):
            self.assertIn("--changeset-out", aea_model.__doc__.split(f"  {command} ", 1)[1].split("\n", 1)[0], command)


if __name__ == "__main__":
    unittest.main()

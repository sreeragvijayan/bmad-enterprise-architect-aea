# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v2.0.0 slice 4: poly-repo `includes:` in manifest.yaml (shared enterprise baselines read as read-only
upstream context, followed transitively, cycles skipped) and the optional manifest `schema_version` (1.0 when absent,
surfaced by check and gate-check when stated).
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_polyrepo_v2.py"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
UPSTREAM_LAYERS = ("strategy", "motivation")  # the shared enterprise baseline: capabilities, value streams, drivers


def write_model(repo: Path, model: dict):
    folder = repo / "model"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.yaml"):
        old.unlink()
    for layer, data in model.items():
        (folder / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def write_manifest(repo: Path, manifest: dict | None):
    path = repo / "manifest.yaml"
    if manifest is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")


def split_model() -> tuple[dict, dict]:
    """valid_model() cut in two: the strategy and motivation layers as the enterprise baseline, the business layer as
    the initiative repository that relates to the baseline's capabilities by id."""
    model = base.valid_model()
    upstream = {layer: model.pop(layer) for layer in UPSTREAM_LAYERS}
    return upstream, model


class PolyRepoTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.baseline = self.root / "enterprise-baseline" / "architecture"
        self.repo = self.root / "initiative" / "architecture"
        upstream, local = split_model()
        write_model(self.baseline, upstream)
        write_model(self.repo, local)

    def manifest(self, manifest: dict | None, repo: Path | None = None):
        write_manifest(repo or self.repo, manifest)

    def include(self, **extra) -> dict:
        return {"schema_version": "2.0", "includes": [{"path": "../../enterprise-baseline/architecture", **extra}]}

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(list(argv))
        return code, (json.loads(out.getvalue()) if out.getvalue() else None)

    def check(self, *extra, repo: Path | None = None):
        return self.run_cli("check", "--repository", str(repo or self.repo), *extra)

    @staticmethod
    def rules(result, severity=None):
        return {f["rule"] for f in result["findings"] if severity is None or f["severity"] == severity}


# ---------------------------------------------------------------- schema_version


class SchemaVersionTest(PolyRepoTestCase):
    def test_v1_repository_without_manifest_is_unchanged(self):
        write_model(self.repo, base.valid_model())
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        for key in ("schema_version", "includes", "upstream_findings"):
            self.assertNotIn(key, result)
        self.assertNotIn("upstream_elements", result["counts"])

    def test_v1_manifest_without_schema_version_is_unchanged(self):
        write_model(self.repo, base.valid_model())
        self.manifest({"initiatives": [{"id": "growth", "status": "active"}]})
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertNotIn("schema_version", result)

    def test_declared_schema_version_is_surfaced_and_normalized(self):
        write_model(self.repo, base.valid_model())
        for raw, expected in (("2.0", "2.0"), (2, "2.0"), (2.0, "2.0"), ("1.0", "1.0"), (" 1.0 ", "1.0")):
            self.manifest({"schema_version": raw})
            code, result = self.check("--phase", "b")
            self.assertEqual(code, 0, (raw, result["findings"]))
            self.assertEqual(result["schema_version"], expected, raw)

    def test_newer_major_and_malformed_versions_are_errors(self):
        write_model(self.repo, base.valid_model())
        for raw in ("3.0", "abc", "2", "v2.0", True, [2], "0.9"):
            self.manifest({"schema_version": raw})
            code, result = self.check()
            # "2" as text is accepted only as a number; a bare string must be MAJOR.MINOR
            self.assertEqual(code, 1, raw)
            message = " ".join(f["message"] for f in result["findings"] if f["severity"] == "error")
            self.assertIn("schema_version", message, raw)

    def test_newer_minor_version_warns_but_passes(self):
        write_model(self.repo, base.valid_model())
        self.manifest({"schema_version": "2.7"})
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertIn("schema-version", self.rules(result, "warning"))
        self.assertEqual(result["schema_version"], "2.7")

    def test_check_report_states_the_schema_version(self):
        write_model(self.repo, base.valid_model())
        self.manifest({"schema_version": "2.0"})
        report = self.root / "report.md"
        self.check("--report", str(report))
        self.assertIn("- Manifest schema version: 2.0", report.read_text(encoding="utf-8"))

    def test_gate_check_surfaces_schema_version_and_includes(self):
        self.manifest(self.include(alias="enterprise"))
        code, result = self.run_cli("gate-check", "--repository", str(self.repo), "--gate", "a")
        self.assertIsNotNone(result)
        self.assertEqual(result["schema_version"], "2.0")
        self.assertEqual([i["alias"] for i in result["includes"]], ["enterprise"])


# ---------------------------------------------------------------- includes


class IncludesTest(PolyRepoTestCase):
    def test_initiative_without_its_baseline_has_dangling_relationships(self):
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        self.assertTrue(any("cap-onboarding" in f["message"] for f in result["findings"] if f["severity"] == "error"))

    def test_included_baseline_resolves_references_and_passes(self):
        self.manifest(self.include(alias="enterprise"))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["schema_version"], "2.0")
        (inc,) = result["includes"]
        self.assertEqual(inc["alias"], "enterprise")
        self.assertTrue(inc["readonly"])
        self.assertEqual(inc["declared"], "../../enterprise-baseline/architecture")
        self.assertEqual(Path(inc["path"]), self.baseline.resolve())
        self.assertEqual(inc["elements"], 8)  # 5 strategy + 3 motivation
        self.assertEqual(inc["relationships"], 9)
        self.assertEqual(result["counts"]["upstream_elements"], 8)
        self.assertEqual(result["counts"]["elements"], 12)

    def test_includes_work_without_schema_version(self):
        self.manifest({"includes": [{"path": str(self.baseline)}]})  # an absolute path; no schema_version stated
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertNotIn("schema_version", result)
        self.assertEqual(result["includes"][0]["alias"], "enterprise-baseline")  # folder `architecture` -> its parent's name

    def test_a_bare_path_string_is_an_include(self):
        self.manifest({"includes": ["../../enterprise-baseline/architecture"]})
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["includes"][0]["alias"], "enterprise-baseline")

    def test_includes_need_schema_version_2_when_one_is_stated(self):
        self.manifest({"schema_version": "1.0", "includes": [{"path": "../../enterprise-baseline/architecture"}]})
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(any("needs schema_version 2.0" in f["message"] for f in result["findings"]))
        self.assertNotIn("includes", result)

    def test_missing_include_is_an_error(self):
        self.manifest({"schema_version": "2.0", "includes": [{"path": "../nowhere", "alias": "gone"}]})
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertIn("include-missing", self.rules(result, "error"))

    def test_malformed_include_entries_are_schema_errors(self):
        for entries in ("../x", [{"alias": "a"}], [{"path": "../x", "alias": "Not Kebab"}], [{"path": "../x", "readonly": "yes"}],
                        [{"path": "../x", "branch": "main"}], [42]):
            self.manifest({"schema_version": "2.0", "includes": entries})
            code, result = self.check()
            self.assertEqual(code, 1, entries)
            self.assertIn("schema", self.rules(result, "error"), entries)

    def test_duplicate_alias_is_an_error(self):
        other = self.root / "other" / "architecture"
        write_model(other, {"motivation": {"layer": "motivation", "elements": [{"id": "drv-x", "type": "Driver", "name": "X", "source": "memo"}]}})
        self.manifest({"includes": [{"path": str(self.baseline), "alias": "shared"}, {"path": str(other), "alias": "shared"}]})
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(any("alias `shared`" in f["message"] for f in result["findings"]))

    def test_redefining_an_upstream_element_is_refused(self):
        self.manifest(self.include(alias="enterprise"))
        local = split_model()[1]
        local["business"]["elements"].append({"id": "cap-kyc", "type": "Business Capability", "name": "KYC (local copy)", "source": "prd"})
        write_model(self.repo, local)
        code, result = self.check()
        self.assertEqual(code, 1)
        error = next(f for f in result["findings"] if f.get("element") == "cap-kyc" and f["severity"] == "error")
        self.assertIn("already defined upstream in enterprise:model/strategy.yaml", error["message"])
        self.assertEqual(error["file"], "model/business.yaml")

    def test_readonly_upstream_warnings_are_reported_apart(self):
        upstream = split_model()[0]
        del upstream["motivation"]["elements"][0]["source"]  # drv-churn untraced: a warning without --phase
        write_model(self.baseline, upstream)
        self.manifest(self.include(alias="enterprise"))
        code, result = self.check()
        self.assertEqual(code, 0, result["findings"])
        self.assertFalse(any(str(f.get("file", "")).startswith("enterprise:") for f in result["findings"]))
        moved = [f for f in result["upstream_findings"] if f.get("element") == "drv-churn"]
        self.assertEqual(moved[0]["file"], "enterprise:model/motivation.yaml")
        self.assertEqual(result["counts"]["warning"], sum(1 for f in result["findings"] if f["severity"] == "warning"))

    def test_readonly_false_keeps_upstream_findings_and_questions(self):
        upstream = split_model()[0]
        del upstream["motivation"]["elements"][0]["source"]
        upstream["strategy"]["open_questions"] = [{"about": "cap-kyc", "question": "Group-wide KYC?"}]
        write_model(self.baseline, upstream)
        self.manifest(self.include(alias="enterprise", readonly=False))
        _, result = self.check()
        self.assertTrue(any(f.get("element") == "drv-churn" and f["file"] == "enterprise:model/motivation.yaml" for f in result["findings"]))
        self.assertEqual(result["upstream_findings"], [])
        self.assertIn("Group-wide KYC?", [q["question"] for q in result["open_questions"]])
        self.manifest(self.include(alias="enterprise"))
        _, result = self.check()
        self.assertNotIn("Group-wide KYC?", [q["question"] for q in result["open_questions"]])

    def test_upstream_schema_errors_still_fail(self):
        upstream = split_model()[0]
        upstream["strategy"]["elements"][0]["id"] = "Not Kebab"
        write_model(self.baseline, upstream)
        self.manifest(self.include(alias="enterprise"))
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(any(f["file"] == "enterprise:model/strategy.yaml" for f in result["findings"] if f["severity"] == "error"))

    def test_nested_includes_are_followed_and_cycles_skipped(self):
        # enterprise-baseline holds strategy and includes a group repository holding motivation, which includes the
        # enterprise baseline back: a cycle.
        upstream = split_model()[0]
        group = self.root / "group" / "architecture"
        write_model(group, {"motivation": upstream.pop("motivation")})
        write_model(self.baseline, upstream)
        self.manifest({"includes": [{"path": "../../group/architecture", "alias": "group"}]}, repo=self.baseline)
        self.manifest({"includes": [{"path": "../../enterprise-baseline/architecture", "alias": "back"}]}, repo=group)
        self.manifest(self.include(alias="enterprise"))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        aliases = {i["alias"]: i for i in result["includes"]}
        self.assertEqual(set(aliases), {"enterprise", "group"})
        self.assertEqual(aliases["group"]["via"], "enterprise")
        self.assertIn("include-cycle", {f["rule"] for f in result["findings"] + result["upstream_findings"]})

    def test_including_itself_is_a_cycle(self):
        write_model(self.repo, base.valid_model())
        self.manifest({"includes": [{"path": "."}]})
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertIn("include-cycle", self.rules(result, "warning"))
        self.assertNotIn("includes", result)

    def test_initiative_scope_keeps_upstream_elements(self):
        self.manifest({**self.include(alias="enterprise"), "initiatives": [{"id": "growth", "status": "active"}]})
        code, result = self.check("--phase", "b", "--initiative", "growth")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["includes"][0]["elements"], 8)


# ---------------------------------------------------------------- read-only: nothing is written upstream


class ReadOnlyWritesTest(PolyRepoTestCase):
    def snapshot(self) -> dict:
        return {p: p.read_bytes() for p in self.baseline.rglob("*") if p.is_file()}

    def test_render_writes_only_the_local_repository(self):
        self.manifest(self.include(alias="enterprise"))
        before = self.snapshot()
        code, result = self.run_cli("render", "--repository", str(self.repo), "--no-diagrams")
        self.assertEqual(code, 0, result)
        self.assertTrue((self.repo / "views" / "capability-map.md").is_file())
        self.assertIn("Customer Onboarding", (self.repo / "views" / "capability-map.md").read_text(encoding="utf-8"))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.baseline / "views").exists())

    def test_promote_holds_back_upstream_changes(self):
        upstream = split_model()[0]
        upstream["strategy"]["elements"][1]["gap"] = "new"  # cap-kyc, an upstream target element
        write_model(self.baseline, upstream)
        local = split_model()[1]
        local["business"]["elements"][3]["gap"] = "new"  # proc-check-id, the initiative's own
        write_model(self.repo, local)
        self.manifest(self.include(alias="enterprise"))
        before = self.snapshot()
        code, result = self.run_cli("promote", "--repository", str(self.repo))
        self.assertEqual(code, 0, result)
        self.assertEqual([e["id"] for e in result["baseline"]], ["proc-check-id"])
        held = {h["id"]: h["reason"] for h in result["held_back"]}
        self.assertIn("read-only upstream element", held["cap-kyc"])
        self.assertEqual(self.snapshot(), before)


class SchemaDocsTest(unittest.TestCase):
    def test_model_schema_documents_includes_and_schema_version(self):
        text = aea_model.MODEL_SCHEMA.read_text(encoding="utf-8")
        for phrase in ("schema_version:", "includes:", "alias:", "readonly:", "include-missing", "include-cycle", "upstream_findings"):
            self.assertIn(phrase, text, phrase)
        self.assertEqual(aea_model.SCHEMA_VERSION, "2.0")
        self.assertIn("includes", aea_model.__doc__)
        self.assertIn("schema_version", aea_model.__doc__)


if __name__ == "__main__":
    unittest.main()

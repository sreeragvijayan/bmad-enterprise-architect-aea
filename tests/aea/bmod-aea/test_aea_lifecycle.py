# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 8: the `aea_lifecycle.py` extraction (`snapshot`, the target-to-baseline promotion helpers and
`diff`): facade parity, one-way imports, `run_promote` kept in aea_model.py (so `aea_model.plan_promotion` can be patched),
the CLI dispatch, the moved helpers aea_ci.py and aea_ingest.py read through `core`, packaging, line endings and trademark
wording. Behaviour is covered by the existing snapshot, diff, promote, publish and ingest tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_lifecycle = aea_model.aea_lifecycle
LIFECYCLE_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_lifecycle.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 8 moved from aea_model.py to aea_lifecycle.py, each still re-exported by aea_model
LIFECYCLE_PUBLIC = (
    "CHANGE_GAPS", "PROMOTE_HISTORY", "DIFF_FORMATS", "DIFF_SECTIONS", "OUTSIDE_SECTIONS",
    "element_digest", "model_state", "scoped_state", "change_ref_of", "with_change_ref", "state_of", "relationship_key",
    "relationship_text", "run_snapshot", "model_from_files", "change_plateau", "promotion_scope", "plan_promotion",
    "PromoteDumper", "dump_yaml", "promotion_markdown", "change_attribution", "diff_counts", "diff_item_text", "diff_text",
    "diff_markdown", "state_changes", "run_diff",
)
# the moved names the sibling modules read through `core`
CI_READS = ("state_of",)
INGEST_READS = ("dump_yaml", "model_from_files")
# the aea_model helpers aea_lifecycle.py reads through `core`
BOUND_HELPERS = (
    "GENERATED_NOTE", "IMPLEMENTATION_TYPES", "INITIATIVE_KEYS", "InputError", "LEGACY_SCHEMA_VERSION", "MANIFEST_FILE", "Model",
    "RulePack", "aea_adr", "archimate_type", "arrival_plateau", "attributes_of", "baseline_plateau", "cell_text",
    "default_tailoring", "detect_material_changes", "flag_adrs_for_review", "initiative_status", "initiative_touches",
    "initiatives_of", "load", "load_pack", "name", "of_type", "plateau_sequence", "realized_by_work_package", "require_phase",
    "targets", "work_package_plateaus",
)


class LifecycleFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(LIFECYCLE_PUBLIC), 28)
        for public in LIFECYCLE_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_lifecycle, public), public)
        self.assertIs(aea_model.aea_lifecycle, sys.modules["aea_lifecycle"])
        self.assertEqual(Path(aea_lifecycle.__file__).resolve(), LIFECYCLE_SCRIPT)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_lifecycle).items() if not n.startswith("_") and getattr(v, "__module__", "aea_lifecycle") == "aea_lifecycle"
               and n not in ("core", "bind", "annotations", "hashlib", "json", "sys", "yaml")}
        self.assertEqual(own - set(LIFECYCLE_PUBLIC), set())

    def test_run_promote_stays_in_aea_model(self):
        self.assertEqual(aea_model.run_promote.__module__, aea_model.__name__)
        self.assertFalse(hasattr(aea_lifecycle, "run_promote"))
        self.assertIs(aea_model.run_promote.__globals__, vars(aea_model))
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        self.assertIn("\ndef run_promote(args) -> int:\n", source)
        self.assertNotIn("def run_promote", LIFECYCLE_SCRIPT.read_text(encoding="utf-8"))

    def test_patching_plan_promotion_on_aea_model_reaches_run_promote(self):
        sentinel = object()
        with mock.patch.object(aea_model, "plan_promotion", sentinel):
            self.assertIs(aea_model.run_promote.__globals__["plan_promotion"], sentinel)
        self.assertIs(aea_model.run_promote.__globals__["plan_promotion"], aea_lifecycle.plan_promotion)

    def test_main_dispatches_the_lifecycle_commands(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        for command, handler in (("snapshot", "run_snapshot"), ("diff", "run_diff"), ("promote", "run_promote")):
            self.assertIn(f'"{command}": {handler}', source)
        self.assertIs(aea_model.main.__globals__["run_diff"], aea_lifecycle.run_diff)
        self.assertIs(aea_model.main.__globals__["run_snapshot"], aea_lifecycle.run_snapshot)
        self.assertIs(aea_model.main.__globals__["run_promote"], aea_model.run_promote)

    def test_ci_and_ingest_read_the_moved_helpers(self):
        for name in CI_READS:
            self.assertIs(getattr(aea_model.aea_ci.core, name), getattr(aea_lifecycle, name), name)
        for name in INGEST_READS:
            self.assertIs(getattr(aea_model.aea_ingest.core, name), getattr(aea_lifecycle, name), name)
        self.assertEqual(aea_model.dump_yaml({"elements": [{"id": "a"}]}), "elements:\n  - id: a\n")
        self.assertEqual(aea_model.relationship_text({"source": "a", "type": "serving", "target": "b"}), "a -[serving]-> b")
        self.assertEqual(aea_model.DIFF_FORMATS, ("json", "text", "md"))
        self.assertEqual(aea_model.CHANGE_GAPS, ("new", "enhanced", "eliminated"))

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = LIFECYCLE_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_lifecycle.core)
        for name in BOUND_HELPERS:
            self.assertIs(getattr(aea_lifecycle.core, name), getattr(aea_model, name), name)

    def test_module_size_and_line_endings(self):
        raw = LIFECYCLE_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(450 <= raw.count(b"\n") <= 560, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_lifecycle.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_lifecycle.py"), bmod["scripts"].index("scripts/aea_receipts.py") + 1)
        self.assertEqual(bmod["version"], "2.5.0")

    def test_trademark_wording(self):
        text = LIFECYCLE_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_lifecycle.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

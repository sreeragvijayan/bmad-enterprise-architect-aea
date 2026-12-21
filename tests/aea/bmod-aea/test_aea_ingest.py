# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 6: the `aea_ingest.py` extraction (the `ingest` discovery intake and the intake helpers
`ingest-decision` and `import-archimate` share): facade parity, one-way imports, `IntakeError` kept in aea_model.py,
the CLI dispatch, the bound helpers aea_xml.py reads through `core`, packaging, line endings and trademark wording.
Behaviour is covered by the existing ingest, ingest-decision and import-archimate tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_ingest = aea_model.aea_ingest
INGEST_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_ingest.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 6 moved from aea_model.py to aea_ingest.py, each still re-exported by aea_model
INGEST_PUBLIC = (
    "INTAKE_TOP_KEYS", "INTAKE_ELEMENT_KEYS", "INTAKE_RELATIONSHIP_KEYS", "INTAKE_QUESTION_KEYS", "INTAKE_CSV_COLUMNS",
    "INTAKE_RECORDS", "INTAKE_HISTORY", "TYPE_PREFIXES",
    "slug", "derived_id", "read_intake", "csv_cell", "csv_intake", "model_index", "layer_data", "relationship_signature",
    "existing_relationships", "where", "merge_fields", "Resolver", "plan_ingest", "require_clean_model", "yaml_preview",
    "archive_model", "apply_intake", "run_ingest",
    # v2.6.0 slice 4 (brownfield reconciliation): entity-alias types, element `aliases`, identity matching and ambiguity
    "CSV_ALIAS_SEPARATOR", "IDENTITY_AMBIGUITY_KINDS", "ALIAS_CONFLICT_RULE", "ident_key", "norm_type", "type_resolver",
    "alias_list", "alias_problems", "IdentityIndex", "identity_index", "merge_aliases", "alias_conflicts",
)
# the intake helpers aea_xml.py (import-archimate) reads through `core`
XML_INTAKE_HELPERS = ("Resolver", "apply_intake", "slug", "derived_id", "layer_data", "merge_fields", "model_index",
                      "relationship_signature", "require_clean_model")


class IngestFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(INGEST_PUBLIC), 38)
        for public in INGEST_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_ingest, public), public)
        self.assertIs(aea_model.aea_ingest, sys.modules["aea_ingest"])
        self.assertEqual(Path(aea_ingest.__file__).resolve(), INGEST_SCRIPT)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_ingest).items() if not n.startswith("_") and getattr(v, "__module__", "aea_ingest") == "aea_ingest"
               and n not in ("core", "bind", "annotations", "json", "re")}
        self.assertEqual(own - set(INGEST_PUBLIC), set())

    def test_intake_error_stays_in_aea_model(self):
        self.assertTrue(issubclass(aea_model.IntakeError, aea_model.InputError))
        self.assertEqual(aea_model.IntakeError.__module__, aea_model.__name__)
        self.assertFalse(hasattr(aea_ingest, "IntakeError"))
        self.assertIs(aea_ingest.core.IntakeError, aea_model.IntakeError)
        with self.assertRaises(aea_model.IntakeError) as caught:
            aea_model.csv_intake("bogus\nx\n", Path("intake.csv"))
        self.assertEqual(len(caught.exception.problems), 1)

    def test_main_dispatches_ingest_to_the_module(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        self.assertIn('"ingest": run_ingest', source)
        self.assertIs(aea_model.main.__globals__["run_ingest"], aea_ingest.run_ingest)
        self.assertIs(aea_model.aea_receipts.core.apply_intake, aea_ingest.apply_intake)  # ingest-decision (aea_receipts.py)
        self.assertIs(aea_model.aea_receipts.core.read_intake, aea_ingest.read_intake)

    def test_xml_reads_the_moved_intake_helpers(self):
        for name in XML_INTAKE_HELPERS:
            self.assertIs(getattr(aea_model.aea_xml.core, name), getattr(aea_ingest, name), name)
        self.assertEqual(aea_model.slug("  Order -- Management! "), "order-management")
        self.assertEqual(aea_model.derived_id("Business Capability", "Order Management"), "cap-order-management")
        self.assertEqual(aea_model.INTAKE_HISTORY, "history")

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = INGEST_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_ingest.core)
        for name in ("load", "run_checks", "dump_yaml", "model_from_files", "gate_readiness", "with_pack_warning",
                     "bad_fields", "InputError", "RulePack", "Model", "yaml"):
            self.assertIs(getattr(aea_ingest.core, name), getattr(aea_model, name), name)

    def test_module_size_and_line_endings(self):
        raw = INGEST_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(650 <= raw.count(b"\n") <= 950, raw.count(b"\n"))  # v2.6.0 slice 4 adds the reconciliation helpers; Stage 2.2 single-home merge and confirmed_by; Stage 2.3 change-sets
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_ingest.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_ingest.py"), bmod["scripts"].index("scripts/aea_bootstrap.py") + 1)
        self.assertEqual(bmod["version"], "3.1.5")

    def test_trademark_wording(self):
        text = INGEST_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_ingest.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

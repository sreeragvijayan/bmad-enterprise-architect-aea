# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 2: the `aea_rulepack.py` extraction (`rules`, `schema`, `migrate-rules` and its
`--extract-custom` house-rule extraction and rule overlay merge): facade parity, one-way imports, the bound
RULE_BOOKKEEPING, packaging, line endings and trademark wording. Behaviour is covered by the existing rule pack tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_rulepack = aea_model.aea_rulepack
RULEPACK_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_rulepack.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 2 moved from aea_model.py to aea_rulepack.py, each still re-exported by aea_model
RULEPACK_PUBLIC = (
    "MIGRATION_CONFIG", "RULE_PACK_LINE", "ENTITY_ALIASES_KEY", "ENTRY_ALIAS_KEYS", "LEGACY_ALIAS_SECTIONS", "RULE_SERIES", "RULE_BOOKKEEPING",
    "run_rules", "resolve_reference", "migrate_file", "run_migrate_rules", "parse_entity_aliases", "legacy_pack_sources", "raw_rule_entries",
    "rule_body", "is_house_rule", "entry_aliases", "legacy_aliases", "current_schema_rule", "extract_custom_rules", "merge_rule_overlay", "run_schema",
)


class RulePackFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(RULEPACK_PUBLIC), 22)
        for public in RULEPACK_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_rulepack, public), public)
        self.assertIs(aea_model.aea_rulepack, sys.modules["aea_rulepack"])
        self.assertEqual(Path(aea_rulepack.__file__).resolve(), RULEPACK_SCRIPT)
        for command in ("run_rules", "run_schema", "run_migrate_rules"):
            self.assertIs(aea_model.main.__globals__[command], getattr(aea_rulepack, command), command)

    def test_rule_pack_loading_reads_the_moved_alias_parser(self):
        self.assertIs(aea_model.RulePack.__init__.__globals__["parse_entity_aliases"], aea_rulepack.parse_entity_aliases)
        self.assertIs(aea_model.RulePack.__init__.__globals__["ENTITY_ALIASES_KEY"], aea_rulepack.ENTITY_ALIASES_KEY)
        self.assertIsInstance(aea_model.load_pack(None).entity_aliases, dict)

    def test_rule_bookkeeping_is_built_by_bind(self):
        self.assertEqual(aea_model.RULE_BOOKKEEPING,
                         ("id", "status", "rationale", "verified_via", "verified_by", "verified_on", "house_rule")
                         + aea_model.LEGACY_RULE_KEYS + aea_model.ENTRY_ALIAS_KEYS)
        self.assertNotIn("decision", aea_rulepack.rule_body({"id": "E01", "decision": "house rule", "togaf": "Actor"}))

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = RULEPACK_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_rulepack.core)
        self.assertIs(aea_rulepack.core.load_pack, aea_model.load_pack)
        self.assertIs(aea_rulepack.core.RulePack, aea_model.RulePack)

    def test_module_size_and_line_endings(self):
        raw = RULEPACK_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(300 <= raw.count(b"\n") <= 500, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__)):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_rulepack.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_rulepack.py"), bmod["scripts"].index("scripts/aea_audit.py") + 1)
        self.assertEqual(bmod["version"], "2.7.0")

    def test_trademark_wording(self):
        text = RULEPACK_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_rulepack.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

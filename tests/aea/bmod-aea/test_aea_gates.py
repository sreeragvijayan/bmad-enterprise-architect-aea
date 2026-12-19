# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 3: the `aea_gates.py` extraction (ARB gate readiness, `gate-check`, `GATES`, first-class
dispensations and `check_dispensations`): facade parity, one-way imports, the bound helpers aea_adr.py reads through
`core`, packaging, line endings and trademark wording. Behaviour is covered by the existing gate readiness tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_gates = aea_model.aea_gates
GATES_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_gates.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 3 moved from aea_model.py to aea_gates.py, each still re-exported by aea_model
GATES_PUBLIC = (
    "GATES", "GATE_IDS", "GATE_STATUSES", "GOVERNANCE_SOURCES", "RECORD_INACTIVE", "RECORD_EXPIRY_KEYS", "RECORD_STATUS_KEYS",
    "NON_COMPLIANT", "UNDECIDED", "DISPENSATION_FIELDS", "DISPENSATION_APPROVER_KEYS", "DISPENSATION_UNRATIFIED",
    "DISPENSATION_CLOSED", "DISPENSATION_REF",
    "governance_section", "record_words", "record_expiry", "record_active", "is_dispensation", "dispensation_fields",
    "check_dispensations", "dispensation_in_force", "gate_item", "id_list", "every", "worst", "gate_reached", "current_gate", "gate_check_phase",
    "decisions_item", "collision_item", "sequence_item", "rule_check_item", "gate_a_items", "gate_bcd_items", "gate_ef_items",
    "evidence_item", "s2e_item", "change_request_status", "change_request_undecided", "gate_gh_items", "gate_readiness",
    "gate_report_markdown", "run_gate_check",
)


class GatesFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(GATES_PUBLIC), 44)  # v2.6.0 slice 3 adds dispensation_in_force
        for public in GATES_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_gates, public), public)
        self.assertIs(aea_model.aea_gates, sys.modules["aea_gates"])
        self.assertEqual(Path(aea_gates.__file__).resolve(), GATES_SCRIPT)
        self.assertIs(aea_model.main.__globals__["run_gate_check"], aea_gates.run_gate_check)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_gates).items() if not n.startswith("_") and getattr(v, "__module__", "aea_gates") == "aea_gates"
               and n not in ("core", "bind", "annotations", "json", "re")}
        self.assertEqual(own - set(GATES_PUBLIC), set())

    def test_model_callers_and_adr_read_the_moved_helpers(self):
        self.assertIs(aea_model.aea_checks.core.check_dispensations, aea_gates.check_dispensations)  # run_checks moved to aea_checks.py (slice 12)
        self.assertIs(aea_model.run_publish.__globals__["gate_readiness"], aea_gates.gate_readiness)
        self.assertIs(aea_model.aea_adr.core.is_dispensation, aea_gates.is_dispensation)
        self.assertIs(aea_model.aea_adr.core.dispensation_fields, aea_gates.dispensation_fields)
        self.assertEqual(aea_model.DISPENSATION_CLOSED, aea_model.RECORD_INACTIVE - {"expired"})
        self.assertEqual(aea_model.GATE_IDS, ("a", "bcd", "ef", "gh"))

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = GATES_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_gates.core)
        self.assertIs(aea_gates.core.run_checks, aea_model.run_checks)
        self.assertIs(aea_gates.core.RulePack, aea_model.RulePack)

    def test_module_size_and_line_endings(self):
        raw = GATES_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(450 <= raw.count(b"\n") <= 550, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_gates.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_gates.py"), bmod["scripts"].index("scripts/aea_rulepack.py") + 1)
        self.assertEqual(bmod["version"], "3.0.0")

    def test_trademark_wording(self):
        text = GATES_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_gates.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

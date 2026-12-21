# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 7: the `aea_receipts.py` extraction (the `ingest-decision` return receipts): facade parity,
one-way imports, `IntakeError` kept in aea_model.py, the CLI dispatch, the moved constants aea_gates.py and
aea_handoffs.py read through `core`, packaging, line endings and trademark wording.
Behaviour is covered by the existing ingest-decision, change request and handoff receipt tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_receipts = aea_model.aea_receipts
RECEIPTS_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_receipts.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 7 moved from aea_model.py to aea_receipts.py, each still re-exported by aea_model
RECEIPTS_PUBLIC = (
    "DECISION_ORIGINS", "DECISION_TOP_KEYS", "DECISION_SECTIONS", "DECISION_KEYS", "WAIVER_KEYS", "WP_STATUS_KEYS",
    "QUESTION_CLOSE_KEYS", "CHANGE_REQUEST_KEYS", "CHANGE_REQUEST_KINDS", "CHANGE_REQUEST_KIND_ALIASES",
    "CHANGE_REQUEST_STATUSES", "CHANGE_REQUEST_UNDECIDED", "CHANGE_REQUEST_TRANSITIONS", "DECISION_KINDS",
    "DECISION_STATUSES", "WAIVER_STATUSES", "WORK_PACKAGE_STATUSES",
    "iso_date", "status_word", "record_label", "plan_decisions", "run_ingest_decision",
    "adr_records", "ADR_RECORD_LAYER",  # v2.6.0 slice 3: first-class ADR write path
    "receipt_fingerprint", "stale_receipt_check",  # v2.7.1 Stage 2.1: version-pinned receipts
)
# the moved names the sibling modules read through `core`
GATES_READS = ("CHANGE_REQUEST_STATUSES", "CHANGE_REQUEST_UNDECIDED", "status_word")
HANDOFFS_READS = ("DECISION_ORIGINS", "status_word")
# the aea_model helpers aea_receipts.py reads through `core`
BOUND_HELPERS = (
    "CHANGE_REQUEST_DECIDED", "DATE", "IntakeError", "Model", "RulePack", "apply_intake", "attributes_of", "bad_fields",
    "change_request_index", "change_request_ref", "change_request_status", "existing_relationships", "governance_section",
    "layer_data", "load", "merge_fields", "model_index", "question_change_request", "read_intake", "relationship_signature",
    "require_clean_model", "slug",
)


class ReceiptsFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(RECEIPTS_PUBLIC), 26)
        for public in RECEIPTS_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_receipts, public), public)
        self.assertIs(aea_model.aea_receipts, sys.modules["aea_receipts"])
        self.assertEqual(Path(aea_receipts.__file__).resolve(), RECEIPTS_SCRIPT)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_receipts).items() if not n.startswith("_") and getattr(v, "__module__", "aea_receipts") == "aea_receipts"
               and n not in ("core", "bind", "annotations", "json", "re")}
        self.assertEqual(own - set(RECEIPTS_PUBLIC), set())

    def test_intake_error_stays_in_aea_model(self):
        self.assertEqual(aea_model.IntakeError.__module__, aea_model.__name__)
        self.assertFalse(hasattr(aea_receipts, "IntakeError"))
        self.assertIs(aea_receipts.core.IntakeError, aea_model.IntakeError)
        with self.assertRaises(aea_model.IntakeError) as caught:
            aea_model.plan_decisions(None, None, ["not", "a", "mapping"], "receipt.yaml", "2026-12-17")
        self.assertEqual(len(caught.exception.problems), 1)

    def test_main_dispatches_ingest_decision_to_the_module(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        self.assertIn('"ingest-decision": run_ingest_decision', source)
        self.assertIs(aea_model.main.__globals__["run_ingest_decision"], aea_receipts.run_ingest_decision)

    def test_gates_and_handoffs_read_the_moved_names(self):
        for name in GATES_READS:
            self.assertIs(getattr(aea_model.aea_gates.core, name), getattr(aea_receipts, name), name)
        for name in HANDOFFS_READS:
            self.assertIs(getattr(aea_model.aea_handoffs.core, name), getattr(aea_receipts, name), name)
        self.assertEqual(aea_model.status_word(" In-Progress "), "in_progress")
        self.assertEqual(aea_model.iso_date("2026-12-17"), "2026-12-17")
        self.assertIsNone(aea_model.iso_date("2026-13-01"))
        self.assertEqual(aea_model.WORK_PACKAGE_STATUSES, ("planned", "in_progress", "completed"))

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = RECEIPTS_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_receipts.core)
        for name in BOUND_HELPERS:
            self.assertIs(getattr(aea_receipts.core, name), getattr(aea_model, name), name)

    def test_module_size_and_line_endings(self):
        raw = RECEIPTS_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(480 <= raw.count(b"\n") <= 720, raw.count(b"\n"))  # v2.6.0 slice 3 adds the first-class ADR write path; v3.1.3 the receipt-changes Markdown; v3.1.4 flow_controls
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_receipts.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_receipts.py"), bmod["scripts"].index("scripts/aea_ingest.py") + 1)
        self.assertEqual(bmod["version"], "3.1.3")

    def test_trademark_wording(self):
        text = RECEIPTS_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_receipts.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

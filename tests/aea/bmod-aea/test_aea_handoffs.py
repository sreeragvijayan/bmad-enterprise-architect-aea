# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 4: the `aea_handoffs.py` extraction (role-targeted handoffs, the EA guardrails pack, Phase H
change requests and the `ingest-decision` return receipt template): facade parity, one-way imports, the bound helpers
aea_gates.py and aea_publish.py read through `core`, packaging, line endings and trademark wording. Behaviour is covered
by the existing handoff and change request tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_handoffs = aea_model.aea_handoffs
HANDOFFS_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_handoffs.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 4 moved from aea_model.py to aea_handoffs.py, each still re-exported by aea_model
HANDOFFS_PUBLIC = (
    "HANDOFF_TARGETS", "GUARDRAILS_FILE", "TARGET_AGENTS", "DRIVER_TYPES", "OUTCOME_TYPES", "CHANGE_REQUEST_CLOSED",
    "CHANGE_REQUEST_LABEL", "CHANGE_REQUEST_STATUS_KEYS", "CHANGE_REQUEST_LINKS", "CHANGE_REQUEST_FIELDS",
    "CHANGE_REQUEST_CITATION", "CHANGE_REQUEST_DECIDED", "RETURN_RECEIPT_ORIGIN", "RETURN_RECEIPT_STEPS",
    "governance_kind", "change_request_ref", "is_change_request", "change_request_key", "change_request_index",
    "question_change_request", "change_request_questions", "change_requests", "change_request_qa", "change_request_rows",
    "render_change_requests", "ordered_by_name", "ids_of_types", "guardrails", "return_receipt_template", "return_receipt_markdown",
    "guardrails_markdown", "guardrails_path", "run_guardrails",
)


class HandoffsFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(HANDOFFS_PUBLIC), 33)
        for public in HANDOFFS_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_handoffs, public), public)
        self.assertIs(aea_model.aea_handoffs, sys.modules["aea_handoffs"])
        self.assertEqual(Path(aea_handoffs.__file__).resolve(), HANDOFFS_SCRIPT)
        self.assertIs(aea_model.run_handoff.__globals__["run_guardrails"], aea_handoffs.run_guardrails)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_handoffs).items() if not n.startswith("_") and getattr(v, "__module__", "aea_handoffs") == "aea_handoffs"
               and n not in ("core", "bind", "annotations", "json", "re")}
        self.assertEqual(own - set(HANDOFFS_PUBLIC), set())

    def test_gates_publish_and_model_callers_read_the_moved_helpers(self):
        self.assertIs(aea_model.aea_gates.core.governance_kind, aea_handoffs.governance_kind)
        self.assertIs(aea_model.aea_gates.core.CHANGE_REQUEST_DECIDED, aea_handoffs.CHANGE_REQUEST_DECIDED)
        publish_core = aea_model.diagram_core()  # the `core` aea_publish.py is handed on each publish and handoff
        for public in ("change_request_qa", "change_request_questions", "change_requests", "is_change_request",
                       "return_receipt_template", "RETURN_RECEIPT_STEPS"):
            self.assertIs(getattr(publish_core, public), getattr(aea_handoffs, public), public)
        self.assertIs(aea_model.run_render.__globals__["render_change_requests"], aea_handoffs.render_change_requests)
        self.assertEqual(aea_model.HANDOFF_TARGETS, ("ba", "pm", "sa"))
        self.assertEqual(aea_model.CHANGE_REQUEST_CLOSED, ("implemented", "rejected"))
        self.assertEqual(aea_model.change_request_key("CR-2"), "cr2")

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = HANDOFFS_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_handoffs.core)
        self.assertIs(aea_handoffs.core.scoped_load, aea_model.scoped_load)
        self.assertIs(aea_handoffs.core.governance_section, aea_model.aea_gates.governance_section)
        self.assertIs(aea_handoffs.core.Model, aea_model.Model)

    def test_module_size_and_line_endings(self):
        raw = HANDOFFS_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(350 <= raw.count(b"\n") <= 450, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_handoffs.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_handoffs.py"), bmod["scripts"].index("scripts/aea_gates.py") + 1)
        self.assertEqual(bmod["version"], "3.1.4")

    def test_trademark_wording(self):
        text = HANDOFFS_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_handoffs.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 5: the `aea_bootstrap.py` extraction (the Phase A trace, init scaffolding and the
architecture-first routing rule): facade parity, one-way imports, the CLI dispatch, the bound helpers aea_xml.py reads
through `core`, packaging, line endings and trademark wording. Behaviour is covered by the existing trace, init and
routing rule tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_bootstrap = aea_model.aea_bootstrap
BOOTSTRAP_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_bootstrap.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 5 moved from aea_model.py to aea_bootstrap.py, each still re-exported by aea_model
BOOTSTRAP_PUBLIC = (
    "LABEL", "VISION_SOURCE", "VISION_SECTIONS", "OPTIONAL_SECTIONS", "SECTION_TYPES", "PHASE_A_TYPES", "BOLD_LABEL", "ANY_LABEL",
    "SOURCE_LABEL", "TOP_ITEM", "ROUTING_START", "ROUTING_END", "ROUTING_FILES",
    "vision_section", "label_prefix_fits", "vision_items", "run_trace", "layer_file", "run_init", "routing_rule", "install_routing_rule",
)


class BootstrapFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(BOOTSTRAP_PUBLIC), 21)
        for public in BOOTSTRAP_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_bootstrap, public), public)
        self.assertIs(aea_model.aea_bootstrap, sys.modules["aea_bootstrap"])
        self.assertEqual(Path(aea_bootstrap.__file__).resolve(), BOOTSTRAP_SCRIPT)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_bootstrap).items() if not n.startswith("_") and getattr(v, "__module__", "aea_bootstrap") == "aea_bootstrap"
               and n not in ("core", "bind", "annotations", "json", "re")}
        self.assertEqual(own - set(BOOTSTRAP_PUBLIC), set())

    def test_main_dispatches_init_and_trace_to_the_module(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        self.assertIn('"init": run_init', source)
        self.assertIn('"trace": run_trace', source)
        self.assertIs(aea_model.main.__globals__["run_init"], aea_bootstrap.run_init)
        self.assertIs(aea_model.main.__globals__["run_trace"], aea_bootstrap.run_trace)

    def test_xml_and_model_callers_read_the_moved_helpers(self):
        self.assertIs(aea_model.aea_xml.core.layer_file, aea_bootstrap.layer_file)
        self.assertIs(aea_bootstrap.run_init.__globals__["install_routing_rule"], aea_bootstrap.install_routing_rule)
        self.assertEqual(aea_model.ROUTING_START, "<!-- aea:architecture-first-routing:start -->")
        self.assertEqual(aea_model.ROUTING_FILES["both"], ("CLAUDE.md", "AGENTS.md"))
        self.assertEqual(aea_model.vision_section("Value stream (handover to Phase B)"), "value streams")
        self.assertFalse(aea_model.label_prefix_fits("CAP1", "C"))

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = BOOTSTRAP_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_bootstrap.core)
        self.assertIs(aea_bootstrap.core.load, aea_model.load)
        self.assertIs(aea_bootstrap.core.load_pack, aea_model.load_pack)
        self.assertIs(aea_bootstrap.core.with_pack_warning, aea_model.with_pack_warning)
        self.assertIs(aea_bootstrap.core.InputError, aea_model.InputError)
        self.assertIs(aea_bootstrap.core.RulePack, aea_model.RulePack)

    def test_module_size_and_line_endings(self):
        raw = BOOTSTRAP_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(250 <= raw.count(b"\n") <= 320, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_bootstrap.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_bootstrap.py"), bmod["scripts"].index("scripts/aea_handoffs.py") + 1)
        self.assertEqual(bmod["version"], "3.0.1")

    def test_trademark_wording(self):
        text = BOOTSTRAP_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_bootstrap.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

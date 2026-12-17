# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 10: the `aea_opmodel.py` extraction (the baseline and target operating model and its four-tier
interaction graph): facade parity, one-way imports, the moved helpers aea_diagrams.py and aea_publish.py read through
`diagram_core()` and aea_impact.py reads through `core`, packaging, line endings and trademark wording. Behaviour is
covered by the existing operating model, operating interactions, diagram, impact and publish tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_opmodel = aea_model.aea_opmodel
OPMODEL_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_opmodel.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 10 moved from aea_model.py to aea_opmodel.py, each still re-exported by aea_model
OPMODEL_PUBLIC = (
    "OPERATING_MODEL_DIMENSIONS", "OPERATING_MODEL_GROUPS", "OPERATING_MODEL_CHANGES", "IN_BASELINE", "IN_TARGET",
    "CHANNEL_KEYS", "ZONE_ATTRIBUTES", "has_assessed_gaps", "maturity_text", "channel_tags", "trust_zone_of",
    "operating_model", "INTERACTION_TIERS", "TOUCHPOINT_KINDS", "INTERACTION_TYPES", "STRUCTURE_TYPES", "BRIDGE_KINDS",
    "TIER_FLOW_RANK", "CHANGE_WORD", "operating_interactions", "change_suffix", "interaction_matrix", "render_interactions",
    "dimension_types_text", "OPERATING_MODEL_DIAGRAM", "operating_model_notes", "render_operating_model",
)
# the moved names the sibling modules read: aea_diagrams.py and aea_publish.py through diagram_core(), aea_impact.py through `core`
DIAGRAMS_READS = ("operating_interactions", "has_assessed_gaps")
PUBLISH_READS = ("operating_model", "has_assessed_gaps", "OPERATING_MODEL_GROUPS", "operating_model_notes")
IMPACT_READS = ("channel_tags", "trust_zone_of")
# the aea_model helpers aea_opmodel.py reads through `core`
BOUND_HELPERS = (
    "GENERATED_NOTE", "IMPLEMENTATION_TYPES", "Model", "RulePack", "archimate_type", "attribute_value", "attributes_of",
    "capability_parents", "cell_text", "name", "owners", "value_stream_parents",
)


class OpmodelFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(OPMODEL_PUBLIC), 27)
        for public in OPMODEL_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_opmodel, public), public)
        self.assertIs(aea_model.aea_opmodel, sys.modules["aea_opmodel"])
        self.assertEqual(Path(aea_opmodel.__file__).resolve(), OPMODEL_SCRIPT)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_opmodel).items() if not n.startswith("_") and getattr(v, "__module__", "aea_opmodel") == "aea_opmodel"
               and n not in ("core", "bind", "annotations", "Counter", "defaultdict", "deque")}
        self.assertEqual(own - set(OPMODEL_PUBLIC), set())

    def test_moved_definitions_left_aea_model(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        for public in OPMODEL_PUBLIC:
            self.assertIsNone(re.search(rf"^(def {public}\(|{public} = )", source, re.MULTILINE), public)
        self.assertIs(aea_model.run_render.__globals__["render_operating_model"], aea_opmodel.render_operating_model)
        self.assertIs(aea_model.run_render.__globals__["OPERATING_MODEL_DIAGRAM"], aea_opmodel.OPERATING_MODEL_DIAGRAM)

    def test_sibling_modules_read_the_moved_helpers(self):
        core = aea_model.diagram_core()  # what render, publish and handoff hand aea_diagrams.py and aea_publish.py
        for name in DIAGRAMS_READS + PUBLISH_READS:
            self.assertIs(getattr(core, name), getattr(aea_opmodel, name), f"diagram_core().{name}")
        for name in IMPACT_READS:
            self.assertIs(getattr(aea_model.aea_impact.core, name), getattr(aea_opmodel, name), f"aea_impact.core.{name}")

    def test_pure_helpers_behave_as_before(self):
        self.assertEqual(aea_model.channel_tags({"channel": " web ", "attributes": {"channels": ["mobile", "web", 3, ""]}}), ["web", "mobile"])
        self.assertEqual(aea_model.channel_tags({"channels": 3, "attributes": {"channel": 5}}), [])
        self.assertEqual(aea_model.trust_zone_of({"attributes": {"zone": "dmz"}}), "dmz")
        self.assertIsNone(aea_model.trust_zone_of({}))
        self.assertEqual(aea_model.maturity_text(3), "maturity 3")
        self.assertEqual(aea_model.dimension_types_text({"types": ["Capability"]}), "Capability")
        self.assertEqual(aea_model.dimension_types_text({"types": ["Node", "Device", "Path"]}), "Node, Device or Path")
        self.assertEqual(aea_model.operating_model_notes({"rows": [], "unowned": {"baseline": [], "target": []}}), [])
        self.assertEqual(aea_model.operating_model_notes({"rows": [], "channels": {"baseline": [], "target": ["web"]}}),
                         ["Channels named: baseline none; target web."])
        self.assertEqual(len(aea_model.OPERATING_MODEL_DIMENSIONS), 9)
        self.assertEqual([t[0] for t in aea_model.INTERACTION_TIERS], ["channels", "processes", "capabilities", "enablers"])
        self.assertEqual(aea_model.OPERATING_MODEL_DIAGRAM, "operating-model-transition")
        self.assertEqual(aea_model.CHANGE_WORD["eliminated"], "retiring")

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = OPMODEL_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_opmodel.core)
        for name in BOUND_HELPERS:
            self.assertIs(getattr(aea_opmodel.core, name), getattr(aea_model, name), name)

    def test_module_size_and_line_endings(self):
        raw = OPMODEL_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(450 <= raw.count(b"\n") <= 550, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_opmodel.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_opmodel.py"), bmod["scripts"].index("scripts/aea_portfolio.py") + 1)
        self.assertEqual(bmod["version"], "2.4.0")

    def test_trademark_wording(self):
        text = OPMODEL_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_opmodel.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

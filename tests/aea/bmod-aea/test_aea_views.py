# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 11: the `aea_views.py` extraction (the rendered Markdown views and the Phase E/F migration
views): facade parity, one-way imports, the moved helpers aea_diagrams.py and aea_publish.py read through
`diagram_core()` and the other sibling modules read through `core`, packaging, line endings and trademark wording.
Behaviour is covered by the existing render, Phase E/F, diagram, gates, portfolio, operating model and publish tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_views = aea_model.aea_views
VIEWS_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_views.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 11 moved from aea_model.py to aea_views.py, each still re-exported by aea_model
VIEWS_PUBLIC = (
    "name", "attribute_parts", "render_capability_map", "render_value_streams", "render_ownership", "render_motivation_trace",
    "capability_parents", "roadmap_groups", "gap_matrix", "render_gap_analysis", "cell_text", "linked_ids", "render_pack_view",
    "has_attributes", "render_attributes", "of_type", "plateau_sequence", "triggering_order", "targets", "names_of",
    "baseline_plateau", "arrival_plateau", "work_package_plateaus", "delivered", "render_roadmap", "render_gaps",
)
# the moved names aea_diagrams.py and aea_publish.py read through diagram_core()
DIAGRAM_CORE_READS = ("attribute_parts", "capability_parents", "delivered", "plateau_sequence", "targets", "triggering_order",
                      "work_package_plateaus", "name", "cell_text")
# the moved names the sibling modules bound with aea_model's globals read through `core`
SIBLING_READS = {
    "aea_opmodel": ("capability_parents", "cell_text", "name"),
    "aea_portfolio": ("cell_text", "name", "names_of", "plateau_sequence", "targets", "triggering_order", "work_package_plateaus"),
    "aea_gates": ("cell_text", "delivered", "plateau_sequence", "targets", "work_package_plateaus"),
    "aea_lifecycle": ("arrival_plateau", "baseline_plateau", "cell_text", "name", "of_type", "plateau_sequence", "targets",
                      "work_package_plateaus"),
    "aea_impact": ("cell_text", "name", "of_type", "plateau_sequence", "work_package_plateaus"),
    "aea_handoffs": ("capability_parents", "cell_text", "name"),
}
# the aea_model helpers aea_views.py reads through `core`
BOUND_HELPERS = (
    "ACCESS_TYPES", "GAP_MATRIX_MAX", "GENERATED_NOTE", "Model", "RulePack", "archimate_type", "attribute_value",
    "attributes_of", "ends", "matches", "nearest_motivation", "owners", "plans_change", "repair_text", "trace_anchors",
    "trace_edges", "value_stream_parents",
)


class ViewsFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(VIEWS_PUBLIC), 26)
        for public in VIEWS_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_views, public), public)
        self.assertIs(aea_model.aea_views, sys.modules["aea_views"])
        self.assertEqual(Path(aea_views.__file__).resolve(), VIEWS_SCRIPT)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_views).items() if not n.startswith("_") and getattr(v, "__module__", "aea_views") == "aea_views"
               and n not in ("core", "bind", "annotations", "defaultdict", "deque")}
        self.assertEqual(own - set(VIEWS_PUBLIC), set())

    def test_moved_definitions_left_aea_model(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        for public in VIEWS_PUBLIC:
            self.assertIsNone(re.search(rf"^(def {public}\(|{public} = )", source, re.MULTILINE), public)
        self.assertIs(aea_model.aea_checks.core.cell_text, aea_views.cell_text)  # report_markdown moved to aea_checks.py (slice 12)
        self.assertIs(aea_model.run_render.__globals__["render_roadmap"], aea_views.render_roadmap)
        self.assertIs(aea_model.run_render.__globals__["render_pack_view"], aea_views.render_pack_view)

    def test_re_exports_precede_the_sibling_loaders(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        views_at = source.index("aea_views.bind(globals())")
        for sibling in ("aea_opmodel", "aea_portfolio", "aea_gates", "aea_impact", "aea_lifecycle", "aea_handoffs"):
            self.assertLess(views_at, source.index(f"{sibling}.bind(globals())"), sibling)

    def test_sibling_modules_read_the_moved_helpers(self):
        core = aea_model.diagram_core()  # what render, publish and handoff hand aea_diagrams.py and aea_publish.py
        for name in DIAGRAM_CORE_READS:
            self.assertIs(getattr(core, name), getattr(aea_views, name), f"diagram_core().{name}")
        for module, names in SIBLING_READS.items():
            bound = getattr(aea_model, module).core
            for name in names:
                self.assertIs(getattr(bound, name), getattr(aea_views, name), f"{module}.core.{name}")

    def test_pure_helpers_behave_as_before(self):
        self.assertEqual(aea_model.cell_text("a|b\nc"), "a\\|b c")
        self.assertEqual(aea_model.attribute_parts({"attributes": {"baseline_maturity": 1, "target_maturity": 3, "owner": "ops"}}),
                         ["maturity: 1 → 3", "owner: ops"])
        self.assertEqual(aea_model.attribute_parts({}), [])

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = VIEWS_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_views.core)
        for name in BOUND_HELPERS:
            self.assertIs(getattr(aea_views.core, name), getattr(aea_model, name), name)

    def test_module_size_and_line_endings(self):
        raw = VIEWS_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(450 <= raw.count(b"\n") <= 550, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_views.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_views.py"), bmod["scripts"].index("scripts/aea_opmodel.py") + 1)
        self.assertEqual(bmod["version"], "3.1.0")

    def test_trademark_wording(self):
        text = VIEWS_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_views.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 12: the `aea_checks.py` extraction (the `check` command and its check engine): facade parity,
one-way imports, `main`'s `check` dispatch, the moved helpers the sibling modules read through `core` and aea_diagrams.py
and aea_publish.py read through `diagram_core()`, packaging, line endings and trademark wording. Behaviour is covered by
the existing check, phase, flow budget, initiative, tailoring, gates, CI and publish tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_checks = aea_model.aea_checks
CHECKS_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_checks.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 12 moved from aea_model.py to aea_checks.py, each still re-exported by aea_model
CHECKS_PUBLIC = (
    "check_elements", "check_relationships", "value_stream_parents", "owners", "trace_edges", "nearest_motivation",
    "trace_anchors", "eliminated", "check_gaps", "check_initiative_tags", "realized_by_work_package", "initiative_touches",
    "check_initiative_collisions", "work_package_dependencies", "check_plateau_sequence", "FLOW_ATTRIBUTE_ALIASES",
    "HOP_LATENCY_KEYS", "BUDGET_KEYS", "CONTRACT_PREFIX", "HOP_WALK_LIMIT", "duration_ms", "first_present",
    "flow_attributes", "hop_ms", "budget_of", "rel_label", "known_identifiers", "longest_hop_chain", "scope_members",
    "check_flow_relationships", "matches", "is_subject", "pending_or_error", "check_related", "check_reaches",
    "MOTIVATION_CHECKS", "check_completeness", "completeness_checks", "finding_key", "prior_phase_findings", "run_checks",
    "check_plateau_transitions", "check_s2e_state", "latest_phase", "scoped_load", "run_check", "report_markdown",
)
CHECKS_PRIVATE = ("_DURATION",)  # moved and re-exported too, for full facade parity
# the moved names aea_diagrams.py and aea_publish.py read through diagram_core()
DIAGRAM_CORE_READS = ("owners", "value_stream_parents")
# the moved names the sibling modules bound with aea_model's globals read through `core`
SIBLING_READS = {
    "aea_views": ("matches", "nearest_motivation", "owners", "trace_anchors", "trace_edges", "value_stream_parents"),
    "aea_opmodel": ("owners", "value_stream_parents"),
    "aea_portfolio": ("owners", "realized_by_work_package"),
    "aea_gates": ("check_initiative_collisions", "check_plateau_sequence", "latest_phase", "owners", "run_checks", "scoped_load"),
    "aea_ci": ("run_checks",),
    "aea_lifecycle": ("initiative_touches", "realized_by_work_package"),
    "aea_handoffs": ("owners", "scoped_load", "value_stream_parents"),
    "aea_ingest": ("run_checks",),
    "aea_audit": ("realized_by_work_package", "scoped_load"),
    "aea_xml": ("check_elements", "check_relationships"),
}
# the aea_model helpers aea_checks.py reads through `core`
BOUND_HELPERS = (
    "CHANGE_LABELS", "COLLISION_TYPES", "GAP_STATUSES", "GENERATED_NOTE", "IMPLEMENTATION_TYPES", "InputError",
    "LATEST_PHASE_LAYERS", "MANIFEST_FILE", "Model", "RELATIONSHIP_TYPES", "RULE_STATUSES", "RulePack", "S2E_LATE_PHASES",
    "archimate_type", "as_list", "attributes_of", "cell_text", "check_dispensations", "check_out_of_scope", "draft_elements",
    "ends", "finding", "in_phase", "initiative_label", "initiative_status", "initiatives_of", "lite_omitted_layers", "load",
    "manifest_summary", "of_type", "out_of_domain", "plans_change", "plateau_sequence", "require_phase",
    "scope_to_initiative", "settled", "split_upstream_findings", "tailoring_of", "tailoring_summary", "targets",
    "validate_adrs", "validate_decision_fields", "validate_evidence", "validate_processes", "validate_tier_config",
    "with_pack_warning", "work_package_plateaus",
)


class ChecksFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(CHECKS_PUBLIC), 47)
        for public in CHECKS_PUBLIC + CHECKS_PRIVATE:
            self.assertIs(getattr(aea_model, public), getattr(aea_checks, public), public)
        self.assertIs(aea_model.aea_checks, sys.modules["aea_checks"])
        self.assertEqual(Path(aea_checks.__file__).resolve(), CHECKS_SCRIPT)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_checks).items() if not n.startswith("_") and getattr(v, "__module__", "aea_checks") == "aea_checks"
               and n not in ("core", "bind", "annotations", "json", "re")}
        self.assertEqual(own - set(CHECKS_PUBLIC), set())

    def test_moved_definitions_left_aea_model(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        for public in CHECKS_PUBLIC + CHECKS_PRIVATE:
            self.assertIsNone(re.search(rf"^(def {public}\(|{public} = )", source, re.MULTILINE), public)

    def test_main_dispatches_check_to_the_module(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        self.assertIn('"check": run_check', source)
        self.assertIs(aea_model.main.__globals__["run_check"], aea_checks.run_check)

    def test_re_exports_precede_the_sibling_loaders(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        checks_at = source.index("aea_checks.bind(globals())")
        for sibling in ("aea_views", "aea_opmodel", "aea_portfolio", "aea_gates", "aea_impact", "aea_lifecycle", "aea_handoffs"):
            self.assertLess(checks_at, source.index(f"{sibling}.bind(globals())"), sibling)

    def test_sibling_modules_read_the_moved_helpers(self):
        core = aea_model.diagram_core()  # what render, publish and handoff hand aea_diagrams.py and aea_publish.py
        for name in DIAGRAM_CORE_READS:
            self.assertIs(getattr(core, name), getattr(aea_checks, name), f"diagram_core().{name}")
        for module, names in SIBLING_READS.items():
            bound = getattr(aea_model, module).core
            for name in names:
                self.assertIs(getattr(bound, name), getattr(aea_checks, name), f"{module}.core.{name}")

    def test_pure_helpers_behave_as_before(self):
        self.assertEqual(aea_model.duration_ms(250), 250.0)
        self.assertEqual(aea_model.duration_ms("250 ms"), 250.0)
        self.assertEqual(aea_model.duration_ms("1.5s"), 1500.0)
        self.assertIsNone(aea_model.duration_ms(True))
        self.assertIsNone(aea_model.duration_ms("2 min"))
        self.assertEqual(aea_model.first_present({"b": 2, "c": 3}, ("a", "b", "c")), ("b", 2))
        self.assertEqual(aea_model.first_present({}, ("a",)), (None, None))
        self.assertEqual(aea_model.rel_label({"source": "a", "type": "flow", "target": "b"}), "a -[flow]-> b")
        self.assertEqual(aea_model.flow_attributes({"type": "serving", "attributes": {"topic": "x"}}), {})
        self.assertEqual(aea_model.hop_ms({"type": "flow", "attributes": {"latency_ms": "-5"}}), 0.0)
        self.assertEqual(aea_model.finding_key({"rule": "r", "message": "m", "element": "e"}), ("r", "e", None, "m"))

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = CHECKS_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_checks.core)
        for name in BOUND_HELPERS:
            self.assertIs(getattr(aea_checks.core, name), getattr(aea_model, name), name)

    def test_module_size_and_line_endings(self):
        raw = CHECKS_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(820 <= raw.count(b"\n") <= 940, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md", base.ROOT / "docs" / "cli-reference.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_checks.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_checks.py"), bmod["scripts"].index("scripts/aea_views.py") + 1)
        self.assertEqual(bmod["version"], "3.1.5")

    def test_cli_reference_lists_the_module(self):
        # the sibling module table moved from README.md to docs/cli-reference.md in v3.0.0
        reference = (base.ROOT / "docs" / "cli-reference.md").read_text(encoding="utf-8")
        self.assertIn("| `aea_checks.py` |", reference)
        self.assertLess(reference.index("| `aea_views.py` |"), reference.index("| `aea_checks.py` |"))

    def test_trademark_wording(self):
        text = CHECKS_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_checks.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

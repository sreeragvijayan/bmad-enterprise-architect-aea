# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.5.0 slice 9: the `aea_portfolio.py` extraction (application TIME disposition, trust-zone crossings,
requirements traceability, the business case and the gap analysis matrix sizes): facade parity, one-way imports, the
moved helpers aea_audit.py, aea_gates.py and aea_decision.py read through `core`, packaging, line endings and trademark
wording. Behaviour is covered by the existing portfolio, traceability, business case, gate, audit and publish tests.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import re
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_portfolio = aea_model.aea_portfolio
PORTFOLIO_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_portfolio.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 9 moved from aea_model.py to aea_portfolio.py, each still re-exported by aea_model
PORTFOLIO_PUBLIC = (
    "GAP_MATRIX_TYPES", "GAP_MATRIX_MAX", "TIME_DISPOSITIONS", "TIME_OVERRIDE_KEY", "TIME_OVERRIDE_WORDS", "LIFECYCLE_KEYS",
    "RETIRING_WORDS", "SUCCEEDS_LABELS", "SUCCEEDED_BY_LABELS", "TIME_RULES", "TRUST_ZONE_KEYS", "CROSSING_TYPES",
    "ENCRYPTION_KEYS", "REVIEW_KEYS", "CLASSIFICATION_KEYS", "YES_WORDS", "NO_WORDS", "SENSITIVE_WORDS", "CROSSING_RISKS",
    "INFRA_TYPES", "is_application", "stated_value", "retiring_signal", "application_successors", "number_or_none",
    "time_disposition", "time_counts", "own_zone", "element_zones", "word_state", "first_attribute", "sensitivity",
    "trust_zone_crossings", "has_applications", "time_rules_markdown", "render_portfolio_time", "trust_zone_markdown",
    "MOTIVATION_RANK", "TRACE_ROWS", "TRACE_LINKS", "TRACE_STATUSES", "has_traceability", "traceability",
    "render_traceability", "READY_WORDS", "AT_RISK_WORDS", "NOT_READY_WORDS", "AMOUNT", "AMOUNT_SCALE", "amount_value",
    "money", "readiness_class", "manifest_entries", "initiative_cases", "enterprise_case", "has_business_case",
    "business_case", "case_text", "render_business_case",
)
# the moved names the sibling modules read through `core`
AUDIT_READS = ("element_zones", "sensitivity", "trust_zone_crossings")
GATES_READS = ("business_case", "enterprise_case", "has_business_case", "has_traceability", "traceability", "initiative_cases",
               "money", "readiness_class")
DECISION_READS = ("time_disposition",)
# the aea_model helpers aea_portfolio.py reads through `core`
BOUND_HELPERS = (
    "GENERATED_NOTE", "IMPLEMENTATION_TYPES", "Model", "RulePack", "archimate_type", "attribute_value", "attributes_of",
    "business_values", "cell_text", "initiatives_of", "name", "names_of", "owners", "plateau_sequence",
    "realized_by_work_package", "targets", "triggering_order", "work_package_plateaus",
)


class PortfolioFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(PORTFOLIO_PUBLIC), 59)
        for public in PORTFOLIO_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_portfolio, public), public)
        self.assertIs(aea_model.aea_portfolio, sys.modules["aea_portfolio"])
        self.assertEqual(Path(aea_portfolio.__file__).resolve(), PORTFOLIO_SCRIPT)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_portfolio).items() if not n.startswith("_") and getattr(v, "__module__", "aea_portfolio") == "aea_portfolio"
               and n not in ("core", "bind", "annotations", "re", "defaultdict", "deque")}
        self.assertEqual(own - set(PORTFOLIO_PUBLIC), set())

    def test_moved_definitions_left_aea_model(self):
        source = Path(aea_model.__file__).read_text(encoding="utf-8")
        for public in PORTFOLIO_PUBLIC:
            self.assertIsNone(re.search(rf"^(def {public}\(|{public} = )", source, re.MULTILINE), public)
        self.assertIs(aea_model.render_gap_analysis.__globals__["GAP_MATRIX_MAX"], aea_portfolio.GAP_MATRIX_MAX)
        self.assertIs(aea_model.RulePack.gap_types.__globals__["GAP_MATRIX_TYPES"], aea_portfolio.GAP_MATRIX_TYPES)

    def test_sibling_modules_read_the_moved_helpers(self):
        for module, names in ((aea_model.aea_audit, AUDIT_READS), (aea_model.aea_gates, GATES_READS), (aea_model.aea_decision, DECISION_READS)):
            for name in names:
                self.assertIs(getattr(module.core, name), getattr(aea_portfolio, name), f"{module.__name__}.core.{name}")

    def test_pure_helpers_behave_as_before(self):
        self.assertEqual(aea_model.amount_value("GBP 1.2m"), 1.2e6)
        self.assertEqual(aea_model.amount_value("450k"), 450000.0)
        self.assertIsNone(aea_model.amount_value(True))
        self.assertEqual(aea_model.money(1250000, "GBP"), "GBP 1,250,000")
        self.assertEqual(aea_model.money(12.5, None), "12.50")
        self.assertEqual(aea_model.readiness_class("Not ready yet"), "not ready")
        self.assertEqual(aea_model.readiness_class("amber"), "at risk")
        self.assertEqual(aea_model.readiness_class("ready"), "ready")
        self.assertEqual(aea_model.readiness_class("tbc"), "stated")
        self.assertIsNone(aea_model.readiness_class(""))
        self.assertEqual(aea_model.time_counts([{"disposition": "Invest"}, {"disposition": "Invest"}]),
                         {"Tolerate": 0, "Invest": 2, "Migrate": 0, "Eliminate": 0})
        self.assertEqual(aea_model.word_state(False), "no")
        self.assertEqual(aea_model.word_state("TLS 1.3"), "yes")
        self.assertEqual(aea_model.TRACE_ROWS, ("Driver", "Goal", "Requirement", "Constraint"))
        self.assertEqual(aea_model.GAP_MATRIX_TYPES[0], "Business Capability")

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = PORTFOLIO_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_portfolio.core)
        for name in BOUND_HELPERS:
            self.assertIs(getattr(aea_portfolio.core, name), getattr(aea_model, name), name)

    def test_module_size_and_line_endings(self):
        raw = PORTFOLIO_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(650 <= raw.count(b"\n") <= 760, raw.count(b"\n"))
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__), base.ROOT / "README.md"):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_portfolio.py", bmod["scripts"])
        self.assertEqual(bmod["scripts"].index("scripts/aea_portfolio.py"), bmod["scripts"].index("scripts/aea_lifecycle.py") + 1)
        self.assertEqual(bmod["version"], "2.4.0")

    def test_trademark_wording(self):
        text = PORTFOLIO_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_portfolio.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()

# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.2.0 slice 2: adaptive intent-led discovery and tier routing (aea_tier.py, re-exported by aea_model.py):
the tier profiles, the deterministic tier router, the optional manifest.yaml `tier:` and its `tier-invalid` rule, the
Markdown view, the `tier` subcommand, `check` integration and the Chief Architect SKILL.md guidance.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_tier.py"""

import contextlib
import copy
import io
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
TIER_SCRIPT = base.SCRIPT.with_name("aea_tier.py")
SCHEMA = base.SCRIPT.with_name("model-schema.yaml")
BMOD_TOML = base.SCRIPT.parent.parent / "bmod.toml"
SKILL_MD = base.ROOT / "skills" / "aea" / "aea-agent-chief-architect" / "SKILL.md"
SKILL_SECTION = "## Adaptive Intent-Led Discovery & Tier Routing"
RE_EXPORTS = ("get_tier_profile", "classify_tier", "validate_tier_config", "format_tier_markdown")
TIERS = ("lite", "initiative", "enterprise")


def tier_module():
    return sys.modules["aea_tier"]


def skill_section() -> str:
    text = SKILL_MD.read_text(encoding="utf-8")
    start = text.index(SKILL_SECTION)
    return text[start:text.index("\n## ", start + 1)]


def tier_findings(findings):
    return [f for f in findings if f["rule"] == "tier-invalid"]


# ---------------------------------------------------------------- facade parity and packaging


class FacadeTest(unittest.TestCase):
    def test_aea_model_re_exports_the_same_functions(self):
        for name in RE_EXPORTS:
            self.assertIs(getattr(aea_model, name), getattr(tier_module(), name), name)
        self.assertEqual(Path(tier_module().__file__), TIER_SCRIPT)

    def test_module_never_imports_aea_model(self):
        text = TIER_SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("import aea_model", text)
        self.assertNotIn("from aea_model", text)
        self.assertIsNotNone(tier_module().core)

    def test_module_size_and_line_endings(self):
        raw = TIER_SCRIPT.read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertTrue(250 <= raw.count(b"\n") <= 450, raw.count(b"\n"))

    def test_bmod_toml_ships_the_script_at_2_1_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_tier.py", bmod["scripts"])
        self.assertEqual(bmod["version"], "3.1.4")

    def test_schema_documents_tier(self):
        text = SCHEMA.read_text(encoding="utf-8")
        self.assertIn("# tier: initiative", text)
        for word in (*TIERS, "tier-invalid"):
            self.assertIn(word, text)

    def test_trademark_and_ip_hygiene(self):
        for name, text in (("aea_tier.py", TIER_SCRIPT.read_text(encoding="utf-8")), ("SKILL.md section", skill_section())):
            for mark in ("TOGAF", "ArchiMate"):
                start = 0
                while (i := text.find(mark, start)) != -1:
                    self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in {name}")
                    start = i + 1
            for borrowed in ("ITIL", "COBIT", "APQC", "ISO/IEC", "Copyright ©", "The Open Group"):
                self.assertNotIn(borrowed, text, f"{borrowed} in {name}")

    def test_skill_section_is_concise_and_points_at_the_cli(self):
        section = skill_section()
        self.assertLess(len(section.split()), 400)
        self.assertIn("aea_model.py\" tier", section)
        for word in (*TIERS, "--explicit", "manifest.yaml", "own words"):
            self.assertIn(word, section)


# ---------------------------------------------------------------- profiles


class ProfileTest(unittest.TestCase):
    def test_three_profiles_with_their_layers(self):
        layers = {t: aea_model.get_tier_profile(t)["layers"] for t in TIERS}
        self.assertEqual(layers["lite"], {"required": ["motivation", "application"], "optional": ["technology"]})
        self.assertEqual(layers["initiative"]["required"], ["motivation", "strategy", "business", "application", "technology", "implementation"])
        self.assertEqual(layers["enterprise"]["required"], list(tier_module().ALL_LAYERS))
        self.assertTrue(aea_model.get_tier_profile("enterprise")["governance"]["dispensations"])
        self.assertIn("ADRs", aea_model.get_tier_profile("initiative")["artifacts"])
        self.assertEqual(aea_model.get_tier_profile("lite")["discovery"]["questions"], "3-5")

    def test_profile_is_a_fresh_copy(self):
        first = aea_model.get_tier_profile("lite")
        first["layers"]["required"].append("business")
        first["label"] = "changed"
        again = aea_model.get_tier_profile("lite")
        self.assertEqual(again["layers"]["required"], ["motivation", "application"])
        self.assertEqual(again["label"], "Lite")
        self.assertIsNot(again["layers"], tier_module().TIER_PROFILES["lite"]["layers"])

    def test_unknown_tier_raises_value_error(self):
        for bad in ("huge", "", None, 3, "Lite"):
            with self.assertRaises(ValueError):
                aea_model.get_tier_profile(bad)


# ---------------------------------------------------------------- classify_tier


class ClassifyTest(unittest.TestCase):
    def test_greenfield_single_team_is_lite(self):
        for signals in (None, {}, {"domains": 1, "stakeholder_groups": 1, "horizon_months": 3}):
            result = aea_model.classify_tier(signals)
            self.assertEqual((result["ok"], result["tier"], result["source"], result["score"]), (True, "lite", "classified", 0))
            self.assertEqual(result["profile"], aea_model.get_tier_profile("lite"))
            self.assertNotIn("classified_tier", result)

    def test_initiative_signals(self):
        for signals in ({"brownfield": True}, {"multi_team": True}, {"domains": 2}, {"stakeholder_groups": 2},
                        {"stakeholder_groups": 3}, {"horizon_months": 6}, {"brownfield": True, "multi_team": True}):
            result = aea_model.classify_tier(signals)
            self.assertEqual(result["tier"], "initiative", signals)
        result = aea_model.classify_tier({"brownfield": True, "multi_team": True})
        self.assertEqual(result["score"], 2)
        self.assertEqual(result["reasons"], sorted(result["reasons"]))

    def test_enterprise_signals(self):
        for signals in ({"regulated": True}, {"compliance_frameworks": ["SOC2"]}, {"domains": 3}, {"stakeholder_groups": 4},
                        {"regulated": True, "brownfield": True, "domains": 5}):
            self.assertEqual(aea_model.classify_tier(signals)["tier"], "enterprise", signals)
        result = aea_model.classify_tier({"regulated": True, "compliance_frameworks": ["SOC2", "PCI-DSS"], "brownfield": True})
        self.assertEqual(result["score"], 3 + 3 + 1)
        self.assertIn("compliance frameworks in scope: PCI-DSS, SOC2", result["reasons"])
        self.assertTrue(any(r.startswith("also: brownfield") for r in result["reasons"]))
        self.assertEqual(result["signals"]["compliance_frameworks"], ["PCI-DSS", "SOC2"])

    def test_boundaries(self):
        self.assertEqual(aea_model.classify_tier({"horizon_months": 5})["tier"], "lite")
        self.assertEqual(aea_model.classify_tier({"domains": 2, "stakeholder_groups": 3})["tier"], "initiative")
        self.assertEqual(aea_model.classify_tier({"compliance_frameworks": []})["tier"], "lite")
        self.assertEqual(aea_model.classify_tier({"compliance_frameworks": ["  "]})["tier"], "lite")

    def test_explicit_override(self):
        result = aea_model.classify_tier({"explicit_tier": "lite", "regulated": True})
        self.assertEqual((result["ok"], result["tier"], result["source"], result["classified_tier"]), (True, "lite", "explicit", "enterprise"))
        self.assertIn("overrides the signals", result["reasons"][0])
        self.assertIn("suggest enterprise", result["reasons"][0])
        self.assertEqual(result["profile"]["tier"], "lite")
        agree = aea_model.classify_tier({"explicit_tier": " Enterprise ", "regulated": True})
        self.assertEqual((agree["tier"], agree["source"]), ("enterprise", "explicit"))
        self.assertIn("signals agree", agree["reasons"][0])
        self.assertEqual(aea_model.classify_tier({"explicit_tier": ""})["source"], "classified")

    def test_invalid_input_is_a_structured_error(self):
        for signals in ({"explicit_tier": "huge"}, {"explicit_tier": 3}, {"domains": "two"}, {"domains": 0}, {"domains": True},
                        {"regulated": "yes"}, {"horizon_months": -1}, {"compliance_frameworks": "SOC2"}, ["lite"]):
            result = aea_model.classify_tier(signals)
            self.assertFalse(result["ok"], signals)
            self.assertIsInstance(result["error"], str)
            self.assertEqual(result["valid_tiers"], list(TIERS))
            self.assertNotIn("tier", result)

    def test_unknown_signals_are_listed_not_fatal(self):
        result = aea_model.classify_tier({"zeta": 1, "alpha": 2, "brownfield": True})
        self.assertEqual((result["ok"], result["tier"], result["ignored_signals"]), (True, "initiative", ["alpha", "zeta"]))

    def test_pure_and_deterministic(self):
        signals = {"regulated": True, "compliance_frameworks": ["SOC2", "PCI-DSS"], "domains": 3, "explicit_tier": "initiative"}
        before = copy.deepcopy(signals)
        first = aea_model.classify_tier(signals)
        self.assertEqual(signals, before)
        self.assertEqual(json.dumps(first, sort_keys=False), json.dumps(aea_model.classify_tier(signals), sort_keys=False))
        first["profile"]["layers"]["required"].clear()
        first["signals"]["compliance_frameworks"].append("X")
        self.assertEqual(signals, before)
        again = aea_model.classify_tier(signals)
        self.assertTrue(again["profile"]["layers"]["required"])
        self.assertEqual(again["signals"]["compliance_frameworks"], ["PCI-DSS", "SOC2"])
        self.assertEqual(tier_module().TIER_PROFILES["initiative"]["layers"]["required"][0], "motivation")


# ---------------------------------------------------------------- validate_tier_config


class ValidateTest(unittest.TestCase):
    def test_absent_or_none_tier_has_no_finding(self):
        for model in (SimpleNamespace(manifest=None, full=None), SimpleNamespace(manifest={}, full=None),
                      SimpleNamespace(manifest={"tier": None}, full=None), {"manifest": None}, {}, SimpleNamespace(full=None)):
            self.assertEqual(aea_model.validate_tier_config(model), [])

    def test_valid_tiers_pass(self):
        for tier in TIERS:
            self.assertEqual(aea_model.validate_tier_config(SimpleNamespace(manifest={"tier": tier}, full=None)), [])

    def test_invalid_tier_is_an_error(self):
        for bad in ("huge", "Lite", "", 3, ["lite"]):
            findings = aea_model.validate_tier_config({"manifest": {"tier": bad}})
            self.assertEqual([(f["severity"], f["rule"], f["file"]) for f in findings], [("error", "tier-invalid", "manifest.yaml")], bad)
        self.assertIn("did you mean 'lite'", aea_model.validate_tier_config({"tier": "Lite"})[0]["message"])

    def test_reads_full_model_and_does_not_mutate(self):
        manifest = {"tier": "huge", "initiatives": []}
        full = SimpleNamespace(manifest=manifest)
        before = copy.deepcopy(manifest)
        self.assertEqual(len(aea_model.validate_tier_config(SimpleNamespace(manifest=None, full=full))), 1)
        self.assertEqual(manifest, before)


# ---------------------------------------------------------------- Markdown


class MarkdownTest(unittest.TestCase):
    def test_deterministic_and_complete(self):
        result = aea_model.classify_tier({"brownfield": True, "multi_team": True})
        text = aea_model.format_tier_markdown(result)
        self.assertEqual(text, aea_model.format_tier_markdown(copy.deepcopy(result)))
        self.assertTrue(text.startswith("# Engagement tier\n"))
        self.assertTrue(text.endswith("\n"))
        for part in ("**Tier:** initiative (classified, score 2)", "## Why", "Required layers: motivation, strategy", "## Discovery focus", "## Artifacts"):
            self.assertIn(part, text)

    def test_explicit_and_error_views(self):
        text = aea_model.format_tier_markdown(aea_model.classify_tier({"explicit_tier": "lite", "regulated": True}))
        self.assertIn("**Signals alone suggest:** enterprise", text)
        error = aea_model.format_tier_markdown(aea_model.classify_tier({"explicit_tier": "huge"}))
        self.assertIn("**Not classified:**", error)
        self.assertIn("Not classified", aea_model.format_tier_markdown(None))


# ---------------------------------------------------------------- repository, check and CLI


class RepositoryTest(unittest.TestCase):
    write = base.AeaModelTest.write

    def cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(list(argv))
        return code, out.getvalue()

    def write_manifest(self, manifest):
        (self.repo / "manifest.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8", newline="\n")

    def run_checks(self, manifest=None):
        with tempfile.TemporaryDirectory() as tmp:
            self.repo = Path(tmp)
            self.write(base.valid_model())
            if manifest is not None:
                self.write_manifest(manifest)
            pack, model, findings = aea_model.load(str(self.repo), None)
            aea_model.run_checks(model, pack, None, findings)
            code, text = self.cli("check", "--repository", str(self.repo))
            return findings, code, json.loads(text)

    def test_backward_compatible_without_tier(self):
        findings, code, result = self.run_checks()
        self.assertEqual(tier_findings(findings), [])
        _, _, with_manifest = self.run_checks({"initiatives": []})
        self.assertEqual(tier_findings(with_manifest["findings"]), [])
        self.assertEqual(with_manifest["findings"], result["findings"])

    def test_valid_tier_adds_no_findings(self):
        _, code, without = self.run_checks({"initiatives": []})
        for tier in TIERS:
            findings, tier_code, result = self.run_checks({"tier": tier})
            self.assertEqual(tier_findings(findings), [])
            self.assertEqual((tier_code, result["findings"]), (code, without["findings"]))

    def test_invalid_tier_fails_check(self):
        findings, code, result = self.run_checks({"tier": "galactic"})
        self.assertEqual(code, 1)
        self.assertEqual([(f["severity"], f["file"]) for f in tier_findings(result["findings"])], [("error", "manifest.yaml")])
        self.assertEqual(len(tier_findings(findings)), 1)

    def test_cli_standalone_flags(self):
        code, text = self.cli("tier")
        self.assertEqual((code, json.loads(text)["tier"]), (0, "lite"))
        code, text = self.cli("tier", "--brownfield", "--multi-team", "--horizon-months", "9")
        self.assertEqual((code, json.loads(text)["tier"], json.loads(text)["score"]), (0, "initiative", 3))
        code, text = self.cli("tier", "--compliance", "SOC2, PCI-DSS,", "--domains", "2", "--stakeholder-groups", "2")
        result = json.loads(text)
        self.assertEqual((code, result["tier"], result["signals"]["compliance_frameworks"]), (0, "enterprise", ["PCI-DSS", "SOC2"]))
        code, text = self.cli("tier", "--regulated", "--explicit", "lite")
        self.assertEqual((code, json.loads(text)["tier"], json.loads(text)["source"]), (0, "lite", "explicit"))

    def test_cli_markdown(self):
        code, text = self.cli("tier", "--regulated", "--format", "md")
        self.assertEqual(code, 0)
        self.assertTrue(text.startswith("# Engagement tier\n"))
        self.assertEqual(text, self.cli("tier", "--regulated", "--format", "md")[1])

    def test_cli_exit_codes(self):
        code, text = self.cli("tier", "--explicit", "huge")
        self.assertEqual((code, json.loads(text)["ok"]), (1, False))
        code, _ = self.cli("tier", "--domains", "0")
        self.assertEqual(code, 1)
        code, text = self.cli("tier", "--explicit", "huge", "--format", "md")
        self.assertEqual(code, 1)
        self.assertIn("Not classified", text)
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self.cli("tier", "--repository", str(Path(tmp) / "missing"))
            self.assertEqual((code, text), (2, ""))

    def test_cli_with_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.repo = Path(tmp)
            code, text = self.cli("tier", "--repository", tmp, "--brownfield")
            result = json.loads(text)
            self.assertEqual((code, result["tier"], result["source"], result["repository"]), (0, "initiative", "classified", str(self.repo)))
            self.write_manifest({"tier": "enterprise"})
            code, text = self.cli("tier", "--repository", tmp)
            self.assertEqual((code, json.loads(text)["tier"], json.loads(text)["source"]), (0, "enterprise", "explicit"))
            code, text = self.cli("tier", "--repository", tmp, "--explicit", "lite")
            self.assertEqual((code, json.loads(text)["tier"]), (0, "lite"))
            self.write_manifest({"tier": "galactic"})
            code, text = self.cli("tier", "--repository", tmp)
            self.assertEqual((code, json.loads(text)["ok"]), (1, False))
            (self.repo / "manifest.yaml").write_text("tier: [unclosed\n", encoding="utf-8", newline="\n")
            self.assertEqual(self.cli("tier", "--repository", tmp)[0], 2)


if __name__ == "__main__":
    unittest.main()

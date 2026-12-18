"""Tests for v2.7.0 slice 1: the problem-first / lite workflow in the AEA skill prompts and CLI parity of the guidance.

Checks that the Chief Architect SKILL.md leads with the user's problem, keeps ADM ceremony proportional on the lite
tier, says when not to govern, and covers the v2.6 `--as-of` flags of `impact --target` and `explore`; that the Phase G
and Phase H skills point at `decision-pack`, `preflight`, `impact --target --as-of` and `explore --as-of` and carry a
lite note; and that trademark hygiene, LF line endings, the SKILL.md size budget and routing descriptions hold.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_skill_problem_first.py"""

import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKILLS = ROOT / "skills" / "aea"
CHIEF = SKILLS / "aea-agent-chief-architect"
PHASE_G = SKILLS / "aea-phase-g-governance" / "SKILL.md"
PHASE_H = SKILLS / "aea-phase-h-change-mgmt" / "SKILL.md"
CHIEF_SKILL = CHIEF / "SKILL.md"
CHIEF_CUSTOMIZE = CHIEF / "customize.toml"
PROBLEM_FIRST = "## Problem-First / Lite Workflow"
TIER_SECTION = "## Adaptive Intent-Led Discovery & Tier Routing"
CHIEF_SKILL_BUDGET = 28694  # bytes: the v2.6.0 size, which v2.7.0 slice 1 must not exceed


def read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def section(text: str, heading: str) -> str:
    start = text.index(heading)
    end = text.find("\n## ", start + 1)
    return text[start:] if end == -1 else text[start:end]


def description(text: str) -> str:
    match = re.search(r"^description: '(.*)'$", text, re.M)
    assert match, "frontmatter description missing"
    return match.group(1).replace("''", "'")


class ChiefArchitectProblemFirstTest(unittest.TestCase):
    def setUp(self):
        self.text = read(CHIEF_SKILL)

    def test_problem_first_section_precedes_tier_routing(self):
        self.assertIn(PROBLEM_FIRST, self.text)
        self.assertLess(self.text.index(PROBLEM_FIRST), self.text.index(TIER_SECTION))
        self.assertIn("problem-first", section(self.text, TIER_SECTION))

    def test_problem_first_section_keeps_lite_work_light(self):
        body = section(self.text, PROBLEM_FIRST)
        for phrase in ("decision, change or architecture problem", "`lite`", "Phases A–H", "`enterprise`", "proportional",
                       "impact --target", "preflight", "lightweight ADR"):
            self.assertIn(phrase, body, phrase)
        self.assertLess(len(body.split()), 200)

    def test_problem_first_section_says_when_not_to_govern(self):
        body = section(self.text, PROBLEM_FIRST)
        for phrase in ("refactor", "bug fix", "brainstorming", "`bmad-agent-dev`", "`bmad-agent-architect`", "`bmad-brainstorming`"):
            self.assertIn(phrase, body, phrase)

    def test_v26_as_of_flags_are_documented(self):
        self.assertRegex(self.text, r"impact --target <id\[,id\.\.\.\]>`[^`]*\(v2\.3;[^)]*--as-of YYYY-MM-DD")
        self.assertRegex(self.text, r"explore --repository[^\n]*--as-of YYYY-MM-DD")
        ia = {m["code"]: m for m in tomllib.loads(read(CHIEF_CUSTOMIZE))["agent"]["menu"]}["IA"]["prompt"]
        self.assertIn("--as-of YYYY-MM-DD", ia)

    def test_customize_carries_a_proportional_governance_principle(self):
        principles = tomllib.loads(read(CHIEF_CUSTOMIZE))["agent"]["principles"]
        self.assertTrue(any("Problem first" in p and "proportion" in p for p in principles))

    def test_skill_stays_within_its_size_budget(self):
        self.assertLessEqual(len(CHIEF_SKILL.read_bytes()), CHIEF_SKILL_BUDGET)

    def test_description_is_problem_first_and_keeps_its_triggers(self):
        desc = description(self.text)
        self.assertLessEqual(len(desc), 1024)
        for phrase in ("architecture decisions", "change impact", "governance preflight", "enterprise context", "TOGAF® ADM",
                       "ArchiMate® 3.2"):
            self.assertIn(phrase, desc, phrase)
        for trigger in ("talk to Vijay", "which ADM phase is next", "ready for the review board", "challenge this strategy",
                        "run the architecture rule check", "export the architecture to ArchiMate®", "what does changing this touch",
                        "blast radius", "where does personal data flow", "what review does this change need",
                        "pre-flight this change", "audit the model against the code", "solution architect"):
            self.assertIn(trigger, desc, trigger)


class PhaseGHGuidanceTest(unittest.TestCase):
    def test_phase_g_and_h_point_at_the_decision_cli(self):
        for path in (PHASE_G, PHASE_H):
            text = read(path)
            for phrase in ("decision-pack --target", "preflight --proposal", "--format sarif", "--strict", "impact --target",
                           "--as-of YYYY-MM-DD", "explore"):
                self.assertIn(phrase, text, (path.parent.name, phrase))
            self.assertRegex(text, r"explore[^\n]{0,40}--as-of|--as-of[^\n]{0,80}explore", path.parent.name)

    def test_phase_g_and_h_carry_a_lite_note(self):
        for path in (PHASE_G, PHASE_H):
            text = read(path)
            self.assertIn("**Lite / problem-first.**", text, path.parent.name)
            note = text.split("**Lite / problem-first.**", 1)[1].split("\n\n", 1)[0]
            self.assertLess(len(note.split()), 70, path.parent.name)
            self.assertLess(text.index("**Lite / problem-first.**"), text.index("## On activation"), path.parent.name)

    def test_phase_descriptions_keep_their_shape_and_triggers(self):
        g, h = description(read(PHASE_G)), description(read(PHASE_H))
        self.assertTrue(g.startswith("Governs TOGAF® Phase G"))
        self.assertTrue(h.startswith("Manages TOGAF® Phase H"))
        self.assertIn("governance preflight", g)
        self.assertIn("change impact", h)
        for trigger in ("run phase G", "check implementation compliance", "draft an architecture contract", "log a dispensation"):
            self.assertIn(trigger, g, trigger)
        for trigger in ("run phase H", "architecture change management", "review architecture drift", "assess value realization",
                        "triage an architecture change request"):
            self.assertIn(trigger, h, trigger)
        for desc in (g, h):
            self.assertLessEqual(len(desc), 1024)


class HygieneTest(unittest.TestCase):
    FILES = (CHIEF_SKILL, CHIEF_CUSTOMIZE, PHASE_G, PHASE_H)

    def test_trademarks_carry_the_registered_mark(self):
        for path in self.FILES:
            text = read(path)
            for match in re.finditer(r"TOGAF|ArchiMate", text):
                self.assertEqual(text[match.end():match.end() + 1], "®", (path.name, path.parent.name, match.start()))
            for borrowed in ("The Open Group", "Copyright ©"):
                self.assertNotIn(borrowed, text, (path.parent.name, borrowed))

    def test_files_use_lf_line_endings(self):
        for path in self.FILES:
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_new_test_file_uses_lf_line_endings(self):
        self.assertNotIn(b"\r", Path(__file__).read_bytes())


if __name__ == "__main__":
    unittest.main()

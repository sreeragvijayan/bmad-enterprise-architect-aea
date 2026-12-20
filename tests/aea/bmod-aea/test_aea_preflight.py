# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v2.3 slice 3, `aea_preflight.py` and the `aea_decision.decision_signals` extraction: facade parity and
packaging, purity and determinism of `preflight`, proposal normalization and `apply_proposal`, one positive and one
negative case for each PF rule, the verdict and --strict, the shared risk score, backward compatibility (decision-pack
signals identical to the pre-extraction code, no PF finding in `check`), and the `preflight` CLI (json, md, sarif, --out,
JSON and YAML proposals, exit codes 0, 1 and 2).
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import contextlib
import copy
import importlib.util
import io
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_decision import decision_model  # noqa: E402
from test_aea_impact import ImpactTestCase, graph_model, with_props  # noqa: E402
from test_aea_model_phase_ef import phase_ef_model  # noqa: E402

aea_model = base.aea_model
aea_preflight = aea_model.aea_preflight
aea_decision = aea_model.aea_decision
aea_impact = aea_model.aea_impact
TODAY = "2026-12-16"
PREFLIGHT_PUBLIC = ("preflight", "normalize_proposal", "apply_proposal", "format_preflight_markdown", "PREFLIGHT_FORMATS",
                    "PREFLIGHT_RULES", "PREFLIGHT_SECTIONS", "PROPOSAL_KEYS", "CHANGE_KEYS")
ACTIVE = ("DS1", {"expires": "2027-12-31"})


def model_of(dispensation=ACTIVE[0], ds_fields=ACTIVE[1], **kw) -> dict:
    """decision_model: app-a (internal) serves app-b (dmz), which accesses data-c (PII); ADR1 governs app-a and departs
    from pr-p, covered by an active DS1 unless told otherwise."""
    return decision_model(dispensation, ds_fields, **kw)


def element(model: dict, eid: str) -> dict:
    return next(e for e in model["elements"] if e["id"] == eid)


def run(model, targets="app-a", proposal=None, **kw):
    kw.setdefault("today", TODAY)
    return aea_preflight.preflight(model, targets, proposal, **kw)


def hits(result, rule) -> list[dict]:
    return [f for f in result["findings"] if f["rule"] == rule]


def rules(result) -> set[str]:
    return {f["rule"] for f in result["findings"]}


# ---------------------------------------------------------------- packaging and facade


class PreflightFacadeTest(unittest.TestCase):
    def test_public_names_are_re_exported_by_identity(self):
        for public in PREFLIGHT_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_preflight, public), public)
        assert aea_model.preflight is aea_preflight.preflight
        assert aea_model.normalize_proposal is aea_preflight.normalize_proposal
        assert aea_model.apply_proposal is aea_preflight.apply_proposal
        assert aea_model.format_preflight_markdown is aea_preflight.format_preflight_markdown
        assert aea_model.decision_signals is aea_decision.decision_signals
        self.assertIs(aea_model.aea_preflight, sys.modules["aea_preflight"])

    def test_module_never_imports_aea_model_and_is_lf(self):
        source = Path(aea_preflight.__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        for path in (aea_preflight.__file__, aea_decision.__file__, aea_model.__file__, Path(__file__)):
            self.assertNotIn(b"\r\n", Path(path).read_bytes(), path)
        self.assertNotIn("print(", source)
        self.assertNotIn("sys.exit", source)
        self.assertNotRegex(source.lower(), r"certif|compliant with")

    def test_registered_in_bmod_toml_at_2_4_0(self):
        toml = (base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml").read_text(encoding="utf-8")
        self.assertIn('"scripts/aea_decision.py", "scripts/aea_preflight.py"', toml)
        self.assertIn('version = "3.1.1"', toml)
        self.assertIn("`preflight --target", toml)
        self.assertIn("TOGAF®", toml)
        self.assertIn("not affiliated with The Open Group", toml)
        self.assertEqual(aea_model.aea_ci.SARIF_VERSION, "2.1.0")

    def test_rules_are_well_formed(self):
        ids = [r for r, _, _, _, _ in aea_preflight.PREFLIGHT_RULES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, sorted(ids, key=aea_preflight._natural))
        signals = {r for r, _, _ in aea_decision.DECISION_SIGNALS}
        for rule, severity, section, signal, basis in aea_preflight.PREFLIGHT_RULES:
            self.assertIn(severity, ("error", "warning", "info"), rule)
            self.assertIn(section, (None, *aea_preflight.PREFLIGHT_SECTIONS), rule)
            self.assertTrue(signal is None or signal in signals, rule)
            self.assertTrue(basis, rule)

    def test_works_unbound_on_a_plain_mapping(self):
        spec = importlib.util.spec_from_file_location("aea_preflight_unbound", aea_preflight.__file__)
        unbound = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(unbound)
        self.assertIsNone(unbound.core)
        model = model_of()
        self.assertEqual(unbound.preflight(model, "app-a", today=TODAY), run(model))


# ---------------------------------------------------------------- purity and determinism


class PreflightPurityTest(unittest.TestCase):
    PROPOSAL = {"id": "CR-42", "title": "Expose Alpha to partners", "targets": ["app-a"],
                "changes": {"app-a": {"trust_zone": "dmz", "gap": "enhanced"}},
                "new_elements": [{"id": "app-x", "type": "Application Component", "name": "Partner API", "trust_zone": "dmz", "gap": "new"}],
                "add_relationships": [{"source": "app-x", "type": "serving", "target": "app-a"}], "cites_adrs": ["ADR1"]}

    def test_no_output_no_mutation_and_deterministic(self):
        model, proposal = model_of(), copy.deepcopy(self.PROPOSAL)
        before, proposal_before = copy.deepcopy(model), copy.deepcopy(proposal)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            first = run(model, proposal=proposal)
            second = run(model, proposal=proposal)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(model, before)
        self.assertEqual(proposal, proposal_before)
        self.assertTrue(first["ok"], first)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual(json.loads(json.dumps(first)), first)  # plain JSON data
        self.assertEqual(first["proposal"], {"id": "CR-42", "title": "Expose Alpha to partners"})

    def test_findings_sort_naturally(self):
        extra = [{"id": f"ADR{n}", "title": f"Decision {n}", "status": "accepted", "governs": ["app-b"], "review_date": "2026-01-01"}
                 for n in (10, 2)]
        result = run(model_of(extra_adrs=extra))
        self.assertEqual([f["adr"] for f in hits(result, "PF-4")], ["ADR2", "ADR10"])
        key = aea_preflight._finding_key
        pf2 = {"severity": "error", "rule": "PF-2", "section": "principles", "message": "b"}
        pf10 = {"severity": "error", "rule": "PF-10", "section": "principles", "message": "a"}
        self.assertEqual(sorted([pf10, pf2], key=key), [pf2, pf10])
        ranks = [aea_preflight.SEVERITY_RANK[f["severity"]] for f in result["findings"]]
        self.assertEqual(ranks, sorted(ranks))

    def test_bad_arguments_return_errors(self):
        self.assertFalse(run(model_of(), horizon_days=-1)["ok"])
        self.assertFalse(run(model_of(), horizon_days=True)["ok"])
        self.assertFalse(run(model_of(), max_depth=0)["ok"])
        self.assertFalse(run(model_of(), direction="sideways")["ok"])
        self.assertFalse(run(model_of(), today="16/12/2026")["ok"])
        self.assertFalse(run(model_of(), targets=())["ok"])
        missing = run(model_of(), targets=["zzz"])
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["unknown_targets"], ["zzz"])

    def test_unknown_targets_are_reported(self):
        result = run(model_of(), ["nope", "app-a"])
        self.assertEqual((result["targets"], result["unknown_targets"]), (["app-a"], ["nope"]))


# ---------------------------------------------------------------- the proposal


class ProposalTest(unittest.TestCase):
    def test_none_is_an_empty_proposal(self):
        result = aea_preflight.normalize_proposal(None)
        self.assertTrue(result["ok"])
        self.assertEqual(set(result["proposal"]), set(aea_preflight.PROPOSAL_KEYS))
        self.assertEqual(result["ignored_keys"], [])

    def test_good_payload_normalizes(self):
        result = aea_preflight.normalize_proposal({"id": 42, "targets": "app-a", "cites_adrs": "ADR1",
                                                   "changes": {"app-a": {"pii": False, "sunset": "2027-06-30"}}})
        self.assertTrue(result["ok"], result)
        p = result["proposal"]
        self.assertEqual((p["id"], p["targets"], p["cites_adrs"]), ("42", ["app-a"], ["ADR1"]))
        self.assertEqual(p["changes"], {"app-a": {"pii": False, "sunset": "2027-06-30"}})

    def test_unknown_keys_are_ignored_and_reported_as_pf_0(self):
        proposal = {"targets": ["app-a"], "notes": "later", "changes": {"app-a": {"colour": "blue", "gap": "enhanced"}}}
        normalized = aea_preflight.normalize_proposal(proposal)
        self.assertEqual(normalized["ignored_keys"], ["changes.app-a.colour", "notes"])
        self.assertEqual(normalized["proposal"]["changes"], {"app-a": {"gap": "enhanced"}})
        result = run(model_of(), (), proposal)
        self.assertEqual([(f["key"], f["severity"]) for f in hits(result, "PF-0")], [("changes.app-a.colour", "info"), ("notes", "info")])
        self.assertNotIn("PF-0", rules(run(model_of(), (), {"targets": ["app-a"]})))

    def test_bad_shapes_are_refused(self):
        for bad in (["app-a"], {"targets": 5}, {"targets": [""]}, {"changes": ["app-a"]}, {"changes": {"app-a": "dmz"}},
                    {"changes": {"app-a": {"pii": "yes"}}}, {"changes": {"app-a": {"gap": None}}}, {"id": True},
                    {"new_elements": [{"id": "app-x"}]}, {"new_elements": {"id": "app-x"}},
                    {"new_elements": [{"id": "x", "type": "Node"}, {"id": "x", "type": "Node"}]},
                    {"add_relationships": [{"source": "app-a", "type": "serving"}]}):
            self.assertFalse(aea_preflight.normalize_proposal(bad)["ok"], bad)
            self.assertFalse(run(model_of(), "app-a", bad)["ok"], bad)

    def test_references_the_model_lacks_are_refused(self):
        for bad in ({"add_relationships": [{"source": "app-a", "type": "serving", "target": "ghost"}]},
                    {"changes": {"ghost": {"gap": "new"}}},
                    {"new_elements": [{"id": "app-a", "type": "Application Component"}]},
                    {"cites_adrs": ["ADR99"]}):
            result = run(model_of(), "app-a", bad)
            self.assertFalse(result["ok"], bad)
            self.assertIn("invalid proposal", result["error"])
            with self.assertRaises(ValueError):
                aea_preflight.apply_proposal(model_of(), bad)

    def test_apply_proposal_overlays_a_copy(self):
        model = model_of()
        element(model, "app-b")["attributes"] = {"trust_zone": "dmz"}
        del element(model, "app-b")["trust_zone"]
        proposal = {"changes": {"app-a": {"trust_zone": "dmz"}, "app-b": {"trust_zone": "internal"}},
                    "new_elements": [{"id": "app-x", "type": "Application Component"}],
                    "add_relationships": [{"source": "app-x", "type": "serving", "target": "app-a"}]}
        before, proposal_before = copy.deepcopy(model), copy.deepcopy(proposal)
        overlay = aea_preflight.apply_proposal(model, proposal)
        self.assertEqual((model, proposal), (before, proposal_before))
        self.assertEqual(overlay["elements"]["app-a"]["trust_zone"], "dmz")
        self.assertEqual(overlay["elements"]["app-b"]["attributes"], {"trust_zone": "internal"})  # written where it was
        self.assertNotIn("trust_zone", overlay["elements"]["app-b"])
        self.assertIn("app-x", overlay["elements"])
        self.assertIn({"source": "app-x", "type": "serving", "target": "app-a"}, overlay["relationships"])
        self.assertEqual(len(overlay["relationships"]), len(model["relationships"]) + 1)
        self.assertEqual([a["id"] for a in overlay["adrs"]], ["ADR1"])

    def test_proposal_without_targets_uses_what_it_changes(self):
        result = run(model_of(), (), {"changes": {"app-b": {"gap": "enhanced"}}})
        self.assertEqual(result["targets"], ["app-b"])


# ---------------------------------------------------------------- principles: PF-1 to PF-5


class PrinciplesRulesTest(unittest.TestCase):
    def test_pf_1_departure_without_a_live_dispensation(self):
        for dispensation in (None, "DS9"):
            found = hits(run(model_of(dispensation, None)), "PF-1")
            self.assertEqual([(f["adr"], f["severity"], f["signal"]) for f in found], [("ADR1", "error", "DEC-1")], dispensation)
        self.assertNotIn("PF-1", rules(run(model_of())))
        self.assertNotIn("PF-1", rules(run(model_of(None, None, conflicts=False))))

    def test_pf_2_expired_or_closed_dispensation(self):
        for fields in ({"expires": "2026-01-01"}, {"status": "revoked"}):
            result = run(model_of("DS1", fields))
            self.assertEqual([(f["adr"], f["dispensations"]) for f in hits(result, "PF-2")], [("ADR1", ["ds-1"])], fields)
            self.assertIn("PF-1", rules(result))
            self.assertEqual((result["sections"]["principles"], result["verdict"]), ("fail", "fail"))
        self.assertNotIn("PF-2", rules(run(model_of())))

    def test_pf_3_dispensation_expiring_within_the_horizon(self):
        result = run(model_of("DS1", {"expires": "2027-01-10"}))
        self.assertEqual([(f["adr"], f["severity"]) for f in hits(result, "PF-3")], [("ADR1", "warning")])
        self.assertNotIn("PF-1", rules(result))
        self.assertNotIn("PF-3", rules(run(model_of("DS1", {"expires": "2027-01-10"}), horizon_days=7)))

    def test_pf_4_review_required_status(self):
        model = model_of()
        model["adrs"][0]["status"] = "review_required"
        self.assertEqual([(f["adr"], f["trigger"]) for f in hits(run(model), "PF-4")], [("ADR1", "status")])
        self.assertNotIn("PF-4", rules(run(model_of())))

    def test_pf_4_overdue_review_date(self):
        overdue = {"id": "ADR2", "title": "Beta stays", "status": "accepted", "governs": ["app-b"], "review_date": "2026-01-01"}
        result = run(model_of(extra_adrs=[overdue]))
        self.assertEqual([(f["adr"], f["trigger"], f["signal"]) for f in hits(result, "PF-4")], [("ADR2", "review-date", "DEC-6")])
        self.assertIn("DEC-6", result["risk"]["signals"])

    def test_pf_4_review_the_proposal_would_cause(self):
        result = run(model_of(), (), {"targets": ["app-a"], "changes": {"app-a": {"trust_zone": "dmz"}}})
        found = hits(result, "PF-4")
        self.assertEqual([(f["adr"], f["trigger"], f["changed_elements"]) for f in found], [("ADR1", "proposed-change", ["app-a"])])
        self.assertIn("would need review", found[0]["message"])
        cosmetic = run(model_of(), (), {"targets": ["app-a"], "changes": {"app-a": {"trust_zone": "internal"}}})
        self.assertNotIn("PF-4", rules(cosmetic))

    def test_pf_5_decision_not_yet_taken(self):
        pending = {"id": "ADR3", "title": "Maybe split Beta", "status": "under_review", "governs": ["app-b"]}
        found = hits(run(model_of(extra_adrs=[pending])), "PF-5")
        self.assertEqual([(f["adr"], f["severity"]) for f in found], [("ADR3", "info")])
        self.assertNotIn("PF-5", rules(run(model_of())))

    def test_impact_reads_today_and_the_model_evidence_window(self):
        real, seen = aea_impact.analyze_impact, []

        def spy(*args, **kw):
            seen.append(kw)
            return real(*args, **kw)

        model = model_of()
        model["manifest"] = {"max_evidence_age_days": 30}
        with mock.patch.object(aea_impact, "analyze_impact", spy):
            run(model)
        self.assertEqual([(str(kw.get("today")), kw.get("max_evidence_age")) for kw in seen], [(TODAY, 30)])

    def test_cited_adrs_are_governing(self):
        other = {"id": "ADR4", "title": "Unrelated", "status": "proposed", "governs": ["pr-p"]}
        model = model_of(extra_adrs=[other])
        self.assertNotIn("PF-5", rules(run(model, "app-b", direction="downstream")))
        self.assertIn("PF-5", rules(run(model, "app-b", {"cites_adrs": ["ADR4"]}, direction="downstream")))


# ---------------------------------------------------------------- drift: PF-10 to PF-12


class DriftRulesTest(unittest.TestCase):
    def test_pf_10_change_since_the_baseline(self):
        baseline = model_of()
        element(baseline, "app-b")["trust_zone"] = "internal"
        result = run(model_of(), baseline=baseline)
        self.assertEqual(result["drift"]["since_baseline"], {"app-b": ["trust_zone"]})
        self.assertEqual([(f["element"], f["reasons"]) for f in hits(result, "PF-10")], [("app-b", ["trust_zone"])])
        plain = run(model_of())
        self.assertIsNone(plain["drift"]["since_baseline"])
        self.assertNotIn("PF-10", rules(plain))
        self.assertNotIn("PF-10", rules(run(model_of(), baseline=model_of())))

    def test_pf_11_undeclared_gap(self):
        result = run(model_of(), (), {"targets": ["app-a"], "changes": {"app-a": {"trust_zone": "dmz"}}})
        self.assertEqual(result["drift"]["proposed"], {"app-a": ["trust_zone"]})
        self.assertEqual([(f["element"], f["reasons"]) for f in hits(result, "PF-11")], [("app-a", ["trust_zone"])])
        declared = run(model_of(), (), {"targets": ["app-a"], "changes": {"app-a": {"trust_zone": "dmz", "gap": "enhanced"}}})
        self.assertNotIn("PF-11", rules(declared))

    def test_pf_12_reliance_on_an_eliminated_element(self):
        model = model_of()
        element(model, "app-b")["gap"] = "eliminated"
        targeted = hits(run(model, "app-b"), "PF-12")
        self.assertEqual([(f["element"], f["severity"]) for f in targeted], [("app-b", "error")])
        self.assertNotIn("PF-12", rules(run(model, "app-a")))
        proposal = {"targets": ["app-x"], "new_elements": [{"id": "app-x", "type": "Application Component", "name": "X"}],
                    "add_relationships": [{"source": "app-x", "type": "serving", "target": "app-b"}]}
        related = hits(run(model, (), proposal), "PF-12")
        self.assertEqual([(f["element"], f["relationship"]) for f in related], [("app-b", "app-x -[serving]-> app-b")])
        self.assertNotIn("PF-12", rules(run(model_of(), (), proposal)))


# ---------------------------------------------------------------- boundaries: PF-20 to PF-23


class BoundaryRulesTest(unittest.TestCase):
    def test_pf_20_to_22_crossing_into_personal_data(self):
        result = run(model_of())
        self.assertTrue(hits(result, "PF-20"))
        self.assertTrue(all(f["signal"] == "DEC-4" for f in hits(result, "PF-20")))
        self.assertEqual([f["element"] for f in hits(result, "PF-21")], ["data-c"])
        self.assertEqual([(f["element"], f["severity"]) for f in hits(result, "PF-22")], [("data-c", "error")])
        self.assertEqual([(d["id"], d["crosses_zone"]) for d in result["boundaries"]["sensitive_data"]], [("data-c", True)])
        self.assertEqual(result["sections"]["boundaries"], "fail")

    def test_pf_22_only_when_the_sensitive_path_crosses_a_zone(self):
        model = model_of()
        element(model, "app-b")["trust_zone"] = "internal"
        result = run(model)
        self.assertNotIn("PF-20", rules(result))
        self.assertEqual([f["element"] for f in hits(result, "PF-21")], ["data-c"])
        self.assertNotIn("PF-22", rules(result))
        self.assertEqual(result["sections"]["boundaries"], "warn")
        element(model, "data-c")["pii"] = False
        self.assertFalse({"PF-21", "PF-22"} & rules(run(model)))

    def test_pf_23_boundary_property_changes(self):
        result = run(model_of(), (), {"targets": ["app-a"], "changes": {"app-a": {"trust_zone": "dmz", "gap": "enhanced"},
                                                                         "data-c": {"data_classification": "restricted"}}})
        self.assertEqual(sorted((f["element"], f["key"]) for f in hits(result, "PF-23")),
                         [("app-a", "trust_zone"), ("data-c", "data_classification")])
        same = run(model_of(), (), {"targets": ["app-a"], "changes": {"app-a": {"trust_zone": "internal"}}})
        self.assertNotIn("PF-23", rules(same))


# ---------------------------------------------------------------- sunset: PF-30 to PF-33


class SunsetRulesTest(unittest.TestCase):
    def test_pf_30_past_sunset(self):
        model = model_of()
        element(model, "app-b")["sunset"] = "2026-06-01"
        self.assertEqual([(f["element"], f["severity"], f["signal"]) for f in hits(run(model), "PF-30")], [("app-b", "error", "DEC-8")])
        element(model, "app-b")["gap"] = "eliminated"
        self.assertNotIn("PF-30", rules(run(model)))

    def test_pf_31_and_32_time_disposition(self):
        model = model_of()
        element(model, "app-b")["attributes"] = {"time_disposition": "E"}
        self.assertEqual([(f["element"], f["severity"]) for f in hits(run(model), "PF-31")], [("app-b", "warning")])
        element(model, "app-b")["attributes"] = {"time_disposition": "M"}
        result = run(model)
        self.assertEqual([(f["element"], f["severity"]) for f in hits(result, "PF-32")], [("app-b", "info")])
        self.assertNotIn("PF-31", rules(result))
        self.assertFalse({"PF-31", "PF-32"} & rules(run(model_of())))

    def test_pf_31_from_a_proposed_disposition(self):
        result = run(model_of(), (), {"targets": ["app-a"], "changes": {"app-b": {"time_disposition": "eliminate"}}})
        self.assertEqual([f["element"] for f in hits(result, "PF-31")], ["app-b"])

    def test_pf_33_sunset_within_the_horizon(self):
        model = model_of()
        element(model, "app-b")["sunset"] = "2027-02-01"
        self.assertEqual([(f["element"], f["severity"]) for f in hits(run(model), "PF-33")], [("app-b", "warning")])
        self.assertNotIn("PF-33", rules(run(model, horizon_days=30)))
        element(model, "app-b")["sunset"] = "2028-01-01"
        self.assertFalse({"PF-30", "PF-33"} & rules(run(model)))


# ---------------------------------------------------------------- verdict and risk


class VerdictTest(unittest.TestCase):
    def quiet_model(self) -> dict:
        model = model_of()
        element(model, "app-b")["trust_zone"] = "internal"  # only PF-21 (a warning) remains
        return model

    def test_errors_fail_warnings_pass_unless_strict(self):
        self.assertEqual(run(model_of())["verdict"], "fail")
        quiet = run(self.quiet_model())
        self.assertEqual((quiet["counts"]["error"], quiet["verdict"], quiet["strict"]), (0, "pass", False))
        self.assertGreater(quiet["counts"]["warning"], 0)
        strict = run(self.quiet_model(), strict=True)
        self.assertEqual((strict["verdict"], strict["strict"]), ("fail", True))
        self.assertEqual(set(quiet["sections"]), set(aea_preflight.PREFLIGHT_SECTIONS))

    def test_risk_matches_the_decision_pack(self):
        for model in (model_of(), model_of(None, None), self.quiet_model()):
            pack = aea_decision.synthesize_decision(model, "app-a", today=TODAY)
            risk = run(model)["risk"]
            self.assertEqual((risk["tier"], risk["score"], risk["route"], risk["floor_applied"]),
                             (pack["risk"]["tier"], pack["risk"]["score"], pack["risk"]["route"], pack["risk"]["floor_applied"]))
            self.assertEqual(risk["signals"], [s["rule"] for s in pack["risk"]["signals"]])

    def test_principles_in_play(self):
        result = run(model_of())
        self.assertEqual(result["principles_in_play"], [{"id": "pr-p", "type": "Principle", "name": "Real-time first"}])

    def test_markdown(self):
        text = aea_preflight.format_preflight_markdown(run(model_of(), (), {"id": "CR-42", "title": "Alpha to partners", "targets": ["app-a"]}))
        self.assertTrue(text.startswith("# Pre-flight: CR-42 Alpha to partners"))
        for heading in ("**Verdict: FAIL**", "## Sections", "## Findings", "## Principles and constraints in play", "PF-22"):
            self.assertIn(heading, text)
        self.assertIn("TOGAF® and ArchiMate®", text)
        self.assertIn("not affiliated with The Open Group", text)
        self.assertNotRegex(text.lower(), r"certif")
        self.assertIn("Error:", aea_preflight.format_preflight_markdown({"ok": False, "error": "x"}))


# ---------------------------------------------------------------- backward compatibility


def legacy_signals(analysis, governance, time_rows, sunset_rows, elements, touched) -> list[dict]:
    """The DEC signal block exactly as `synthesize_decision` built it inline before `decision_signals` was extracted."""
    d, impact_module, impacted = aea_decision, aea_impact, analysis["impacted"]
    signals = []
    uncovered = [a["id"] for a in governance["adrs"] if a["departs_without_cover"]]
    if uncovered:
        signals.append(d._signal("DEC-1", adr_ids=uncovered))
    for rule, states in (("DEC-2", ("expired", "closed")), ("DEC-3", ("expiring",))):
        hits_ = [a for a in governance["adrs"] if a["dispensation"] and a["dispensation"]["state"] in states]
        if hits_:
            signals.append(d._signal(rule, element_ids=[c for a in hits_ for c in a["dispensation"]["cited"]], adr_ids=[a["id"] for a in hits_]))
    crossings = analysis["trust_zone_crossings"]
    if crossings:
        signals.append(d._signal("DEC-4", element_ids=[e for c in crossings for e in (c["from_id"], c["to_id"])]))
    sensitive = [x["id"] for x in analysis["data_lineage"]
                 if x["pii"] or str(x["data_classification"] or "").lower() in impact_module.SENSITIVE_CLASSIFICATIONS]
    if sensitive:
        signals.append(d._signal("DEC-5", element_ids=sensitive))
    if governance["review_required"]:
        signals.append(d._signal("DEC-6", adr_ids=[f.get("adr_id") for f in governance["review_required"] if f.get("adr_id")]))
    leaving = [r["id"] for r in time_rows if r["disposition"] in d.LEAVING_DISPOSITIONS]
    if leaving:
        signals.append(d._signal("DEC-7", element_ids=leaving))
    overdue = [r["id"] for r in sunset_rows if r["state"] == "past" and r["gap"] != "eliminated"]
    if overdue:
        signals.append(d._signal("DEC-8", element_ids=overdue))
    soon = [r["id"] for r in sunset_rows if r["state"] == "within-horizon"]
    if soon:
        signals.append(d._signal("DEC-9", element_ids=soon))
    breadth = analysis["counts"]["direct"] + analysis["counts"]["indirect"]
    if breadth >= 4:
        signals.append(d._signal("DEC-10", element_ids=[r["id"] for c in ("direct", "indirect") for r in impacted[c]],
                                 points=d.SIGNAL_POINTS["DEC-10"] if breadth >= 10 else 1))
    critical = [e for e in touched if str(impact_module.element_property(elements[e], "criticality") or "").strip().lower() in d.CRITICAL_WORDS]
    if critical:
        signals.append(d._signal("DEC-11", element_ids=critical))
    unverified = [r["id"] for bucket in impacted.values() for r in bucket if r["classification"] == "unknown" or r["unverified"]]
    if unverified:
        signals.append(d._signal("DEC-12", element_ids=unverified))
    return signals


def signal_cases():
    sunset = model_of()
    element(sunset, "app-b").update({"sunset": "2026-06-01", "criticality": "high", "attributes": {"time_disposition": "M"}})
    overdue = {"id": "ADR2", "title": "Beta stays", "status": "accepted", "governs": ["app-b"], "review_date": "2026-01-01"}
    return [(model_of(), ["app-a"]), (model_of(None, None), ["app-a"]), (model_of("DS1", {"expires": "2026-01-01"}), ["app-a"]),
            (model_of("DS1", {"expires": "2027-01-10"}), ["app-a", "nope"]), (model_of(extra_adrs=[overdue]), ["app-a"]),
            (sunset, ["app-a"]), (graph_model(), ["A"]), (graph_model(), ["E", "F"])]


class DecisionSignalsExtractionTest(unittest.TestCase):
    def test_decision_signals_equal_the_pre_extraction_code(self):
        for model, targets in signal_cases():
            analysis = aea_impact.analyze_impact(model, targets, aea_impact.DEFAULT_MAX_DEPTH, "both")
            elements = aea_impact._elements(model)
            reached = [r["id"] for bucket in analysis["impacted"].values() for r in bucket if r["id"] in elements]
            touched = sorted(set(analysis["targets"]) | set(reached), key=aea_impact.natural_key)
            governance = aea_decision.governance_view(model, [a["id"] for a in analysis["affected_adrs"]], TODAY)
            time_rows = aea_decision.time_flags(model, None, touched)
            sunset_rows = aea_decision.sunset_flags(elements, touched, TODAY)
            args = (analysis, governance, time_rows, sunset_rows, elements, touched)
            self.assertEqual(aea_decision.decision_signals(*args), legacy_signals(*args), targets)
            pack = aea_decision.synthesize_decision(model, targets, today=TODAY)
            self.assertEqual(pack["risk"], aea_decision.score_risk(legacy_signals(*args)), targets)

    def test_synthesize_decision_golden_risk(self):
        risk = aea_decision.synthesize_decision(model_of(), "app-a", today=TODAY)["risk"]
        self.assertEqual(risk, {"tier": "high", "score": 6, "route": "board", "floor_applied": None, "signals": [
            {"rule": "DEC-4", "points": 3, "basis": "the change crosses between declared trust zones",
             "element_ids": ["app-a", "app-b"], "adr_ids": []},
            {"rule": "DEC-5", "points": 3, "basis": "the change reaches personal data, or data classified confidential or restricted",
             "element_ids": ["data-c"], "adr_ids": []}]})

    def test_synthesize_decision_keys_unchanged(self):
        pack = aea_decision.synthesize_decision(model_of(), "app-a", today=TODAY)
        self.assertEqual(list(pack), ["ok", "as_of", "horizon_days", "targets", "unknown_targets", "risk", "impact", "governance",
                                      "portfolio", "review_pack", "findings", "assessment"])  # v2.6 appends `assessment`
        self.assertEqual(list(pack["impact"]), ["max_depth", "direction", "counts", "direct", "indirect", "potential", "unknown",
                                                "trust_zone_crossings", "data_lineage", "affected_processes"])


# ---------------------------------------------------------------- CLI


PROPOSAL = {"id": "CR-7", "title": "Zone the KYC engine", "targets": ["app-kyc"], "changes": {"app-kyc": {"trust_zone": "internal"}}}


class PreflightCliTest(ImpactTestCase):
    def cli(self, *extra):
        return self.run_cli("preflight", "--repository", str(self.repo), *extra)

    def proposal_file(self, name: str, data) -> str:
        path = self.repo / name
        path.write_text(json.dumps(data) if name.endswith(".json") else yaml.safe_dump(data, sort_keys=False), encoding="utf-8", newline="\n")
        return str(path)

    def test_json_result_and_exit_0(self):
        self.write(phase_ef_model(), None)
        rc, result = self.cli("--target", "app-kyc,nope")
        self.assertEqual(rc, 0, result)
        self.assertEqual((result["ok"], result["verdict"], result["targets"], result["unknown_targets"]), (True, "pass", ["app-kyc"], ["nope"]))
        for key in ("repository", "as_of", "horizon_days", "counts", "risk", "sections", "principles_in_play", "drift", "boundaries", "findings"):
            self.assertIn(key, result)
        self.assertIn(result["risk"]["tier"], aea_decision.RISK_TIERS)
        self.assertEqual(result["counts"]["error"], 0)

    def test_check_gets_no_pf_finding(self):
        self.write(phase_ef_model(), None)
        _, before = self.run_cli("check", "--repository", str(self.repo))
        self.cli("--target", "app-kyc")
        _, after = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(before["findings"], after["findings"])
        self.assertFalse([f for f in after["findings"] if str(f["rule"]).startswith("PF-")])

    def test_error_finding_exits_1(self):
        self.write(with_props(phase_ef_model(), "app-kyc", sunset="2020-01-01"), None)
        rc, result = self.cli("--target", "app-kyc")
        self.assertEqual(rc, 1, result)
        self.assertEqual((result["verdict"], [f["element"] for f in hits(result, "PF-30")]), ("fail", ["app-kyc"]))

    def model_files(self) -> dict:
        return {p.name: p.read_bytes() for p in sorted((self.repo / "model").glob("*.yaml"))}

    def test_yaml_and_json_proposals_and_strict(self):
        self.write(phase_ef_model(), None)
        before = self.model_files()
        for name in ("proposal.yaml", "proposal.json"):
            path = self.proposal_file(name, PROPOSAL)
            rc, result = self.cli("--proposal", path)
            self.assertEqual(rc, 0, result)
            self.assertEqual(result["proposal"], {"id": "CR-7", "title": "Zone the KYC engine"})
            self.assertEqual([(f["element"], f["key"]) for f in hits(result, "PF-23")], [("app-kyc", "trust_zone")])
            rc, strict = self.cli("--proposal", path, "--strict")
            self.assertEqual((rc, strict["verdict"], strict["strict"]), (1, "fail", True))
        self.assertEqual(self.model_files(), before)  # the proposal is never written into the model

    def test_md_sarif_and_out(self):
        self.write(phase_ef_model(), None)
        path = self.proposal_file("proposal.yaml", PROPOSAL)
        rc, text = self.raw("preflight", "--repository", str(self.repo), "--proposal", path, "--format", "md")
        self.assertEqual(rc, 0, text)
        self.assertTrue(text.startswith("# Pre-flight: CR-7 Zone the KYC engine"))
        rc, sarif = self.cli("--proposal", path, "--format", "sarif")
        self.assertEqual(rc, 0, sarif)
        self.assertEqual((sarif["$schema"], sarif["version"]), (aea_model.aea_ci.SARIF_SCHEMA, "2.1.0"))
        driver = sarif["runs"][0]["tool"]["driver"]
        self.assertEqual(driver["version"], aea_model.module_version())
        self.assertIn("PF-23", [r["id"] for r in driver["rules"]])
        out = self.repo / "views" / "preflight.md"
        rc, summary = self.cli("--proposal", path, "--format", "md", "--out", str(out))
        self.assertEqual((rc, summary["verdict"], summary["format"], summary["out"]), (0, "pass", "md", str(out)))
        self.assertIn(summary["tier"], aea_decision.RISK_TIERS)
        self.assertEqual(out.read_text(encoding="utf-8"), text)

    def test_refusals_exit_2(self):
        self.write(phase_ef_model(), None)
        bad_rel = self.proposal_file("bad.yaml", {"add_relationships": [{"source": "app-kyc", "type": "serving", "target": "ghost"}]})
        listed = self.proposal_file("list.yaml", ["app-kyc"])
        for extra in ((), ("--target", " , "), ("--target", "zzz-nothing"), ("--target", "app-kyc", "--max-depth", "0"),
                      ("--target", "app-kyc", "--horizon-days", "-1"), ("--proposal", str(self.repo / "missing.json")),
                      ("--proposal", str(self.repo / "missing.yaml")), ("--proposal", bad_rel), ("--proposal", listed),
                      ("--target", "app-kyc", "--baseline", str(self.repo / "missing.json"))):
            code, err = self.errors_of("preflight", "--repository", str(self.repo), *extra)
            self.assertEqual(code, 2, extra)
            self.assertIn("error", err)

    def test_schema_errors_exit_1(self):
        self.write(with_props(phase_ef_model(), "app-kyc", pii="maybe"), None)
        rc, result = self.cli("--target", "app-kyc")
        self.assertEqual(rc, 1, result)
        self.assertFalse(result["ok"])

    def test_help_lists_the_flags(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as exited:
            aea_model.main(["preflight", "--help"])
        self.assertEqual(exited.exception.code, 0)
        text = " ".join(out.getvalue().split())
        for flag in ("--target", "--proposal", "--baseline", "--max-depth", "--direction", "--horizon-days", "--format", "--out",
                     "--strict", "--initiative"):
            self.assertIn(flag, text)


# ---------------------------------------------------------------- assessment integrity (v2.6)


def unzoned_model() -> dict:
    """model_of with no trust zone on either application and no `pii` on the data object."""
    model = model_of()
    for eid in ("app-a", "app-b"):
        del element(model, eid)["trust_zone"]
    del element(model, "data-c")["pii"]
    return model


def quiet() -> dict:
    model = model_of()
    element(model, "app-b")["trust_zone"] = "internal"
    return model


class AssessmentPreflightTest(unittest.TestCase):
    def test_rules_follow_pf_33_with_no_section(self):
        ids = [r for r, _, _, _, _ in aea_preflight.PREFLIGHT_RULES]
        self.assertEqual(ids[-2:], ["PF-40", "PF-41"])
        for rule in ("PF-40", "PF-41"):
            self.assertEqual((aea_preflight.RULE_SEVERITY[rule], aea_preflight.RULE_SECTION[rule], aea_preflight.RULE_SIGNAL[rule]),
                             ("warning", None, None), rule)
        self.assertEqual(aea_preflight.ASSESSMENT_RULES, {"discovery_required": "PF-40", "assessment_incomplete": "PF-41"})

    def test_a_complete_assessment_adds_no_finding(self):
        result = run(quiet())
        self.assertEqual((result["assessment"]["status"], result["assessment"]["provisional"]), ("complete", False))
        self.assertFalse({"PF-40", "PF-41"} & rules(result))

    def test_unannotated_change_warns_and_fails_strict(self):
        result = run(unzoned_model())
        self.assertEqual(result["assessment"]["status"], "discovery_required")
        self.assertEqual([(f["element"], f["reasons"], f["assessment_status"]) for f in hits(result, "PF-40")],
                         [("app-a", ["no-trust-zone-in-scope"], "discovery_required"),
                          ("app-b", ["no-trust-zone-in-scope"], "discovery_required"),
                          ("data-c", ["no-data-classification-in-scope"], "discovery_required")])
        self.assertTrue(all("section" not in f for f in hits(result, "PF-40")))
        self.assertEqual((result["counts"]["error"], result["verdict"]), (0, "pass"))
        self.assertEqual(run(unzoned_model(), strict=True)["verdict"], "fail")
        self.assertEqual(set(result["sections"]), set(aea_preflight.PREFLIGHT_SECTIONS))
        self.assertEqual((result["risk"]["tier"], result["risk"]["route"]), ("low", "self-attest"))

    def test_a_new_element_without_a_zone_is_incomplete(self):
        new = {"id": "app-x", "type": "Application Component", "name": "Partner API", "gap": "new"}
        proposal = {"targets": ["app-a"], "new_elements": [new], "add_relationships": [{"source": "app-x", "type": "serving", "target": "app-a"}]}
        result = run(quiet(), (), proposal)
        self.assertEqual(result["assessment"]["status"], "assessment_incomplete")
        self.assertEqual([(f["element"], f["reasons"]) for f in hits(result, "PF-41")], [("app-x", ["missing-trust-zone"])])
        zoned = copy.deepcopy(proposal)
        zoned["new_elements"][0]["trust_zone"] = "dmz"
        self.assertFalse({"PF-40", "PF-41"} & rules(run(quiet(), (), zoned)))

    def test_a_proposal_that_declares_the_zone_clears_the_warning(self):
        model = quiet()
        del element(model, "app-b")["trust_zone"]
        self.assertEqual([f["element"] for f in hits(run(model), "PF-41")], ["app-b"])
        fixed = run(model, (), {"targets": ["app-a"], "changes": {"app-b": {"trust_zone": "internal", "gap": "enhanced"}}})
        self.assertFalse({"PF-40", "PF-41"} & rules(fixed))

    def test_assessment_matches_the_decision_pack(self):
        for model in (model_of(), quiet(), unzoned_model(), graph_model()):
            target = "A" if "A" in aea_impact._elements(model) else "app-a"
            pack = aea_decision.synthesize_decision(model, target, today=TODAY)
            self.assertEqual(run(model, target)["assessment"], pack["assessment"], target)

    def test_dec_12_always_means_discovery_required(self):
        for model, targets in signal_cases():
            pack = aea_decision.synthesize_decision(model, targets, today=TODAY)
            if "DEC-12" in [s["rule"] for s in pack["risk"]["signals"]]:
                self.assertEqual(pack["assessment"]["status"], "discovery_required", targets)

    def test_markdown_shows_the_assessment(self):
        text = aea_preflight.format_preflight_markdown(run(unzoned_model()))
        self.assertIn("- Assessment **discovery_required**: the risk tier and review route are provisional", text)
        self.assertLess(text.index("## Sections"), text.index("## Assessment integrity"))
        self.assertIn("PF-40", text)
        self.assertIn("- Assessment **complete**", aea_preflight.format_preflight_markdown(run(quiet())))

    def test_sarif_run_properties_are_optional(self):
        findings = run(unzoned_model())["findings"]
        plain = aea_model.aea_ci.findings_to_sarif(findings, tool_version="3.1.0")
        self.assertNotIn("properties", plain["runs"][0])
        bag = {"aea": {"assessment": {"status": "discovery_required", "provisional": True, "reasons": ["no-trust-zone-in-scope"]}}}
        tagged = aea_model.aea_ci.findings_to_sarif(findings, tool_version="3.1.0", run_properties=bag)
        self.assertEqual(tagged["runs"][0]["properties"], bag)
        self.assertEqual(tagged["runs"][0]["results"], plain["runs"][0]["results"])
        self.assertEqual(tagged["version"], "2.1.0")
        pf40 = [r for r in plain["runs"][0]["results"] if r["ruleId"] == "PF-40"]
        self.assertEqual(sorted(r["locations"][0]["logicalLocations"][0]["name"] for r in pf40), ["app-a", "app-b", "data-c"])
        self.assertTrue(all(r["properties"]["reasons"] for r in pf40))


class AssessmentPreflightCliTest(ImpactTestCase):
    def test_json_md_and_sarif_carry_the_assessment(self):
        self.write(phase_ef_model(), None)
        argv = ("preflight", "--repository", str(self.repo), "--target", "app-kyc,nope")
        rc, result = self.run_cli(*argv)
        self.assertEqual((rc, result["verdict"]), (0, "pass"))
        self.assertEqual(result["assessment"]["status"], "discovery_required")
        self.assertIn(("PF-40", "nope"), [(f["rule"], f.get("element")) for f in result["findings"]])
        rc, strict = self.run_cli(*argv, "--strict")
        self.assertEqual((rc, strict["verdict"]), (1, "fail"))
        rc, sarif = self.run_cli(*argv, "--format", "sarif")
        self.assertEqual((rc, sarif["version"]), (0, "2.1.0"))
        run_props = sarif["runs"][0]["properties"]["aea"]["assessment"]
        self.assertEqual((run_props["status"], run_props["provisional"]), ("discovery_required", True))
        self.assertIn("unknown-target", run_props["reasons"])
        nope = next(r for r in sarif["runs"][0]["results"] if r["ruleId"] == "PF-40"
                    and r["locations"][0]["logicalLocations"][0]["name"] == "nope")
        self.assertEqual(nope["properties"]["reasons"], ["unknown-target"])
        rc, text = self.raw(*argv, "--format", "md")
        self.assertEqual(rc, 0, text)
        self.assertIn("## Assessment integrity", text)

    def test_pr_check_sarif_has_no_run_properties(self):
        self.write(phase_ef_model(), None)
        rc, sarif = self.run_cli("pr-check", "--repository", str(self.repo), "--format", "sarif")
        self.assertNotIn("properties", sarif["runs"][0])


if __name__ == "__main__":
    unittest.main()

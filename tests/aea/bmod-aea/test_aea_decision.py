# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v2.3 slice 2, `aea_decision.py`: facade parity and packaging, purity and determinism of
`synthesize_decision`, `score_risk` thresholds and floors, dispensation states, TIME and sunset flags,
`validate_decision_fields` (and that a model without the optional fields checks exactly as before), and the
`decision-pack` CLI (json, md, --out, --baseline, refusals).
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_impact import ImpactTestCase, graph_model, with_props  # noqa: E402
from test_aea_model_phase_ef import phase_ef_model  # noqa: E402

aea_model = base.aea_model
aea_decision = aea_model.aea_decision
TODAY = "2026-12-16"
DECISION_PUBLIC = ("synthesize_decision", "format_decision_markdown", "governance_view", "score_risk", "sunset_flags", "time_flags",
                   "validate_decision_fields", "DECISION_FORMATS", "DECISION_SIGNALS", "DEFAULT_HORIZON_DAYS", "REVIEW_ROUTES",
                   "RISK_TIERS", "TIER_FLOORS", "TIER_THRESHOLDS", "assess_completeness", "ASSESSMENT_REASONS", "ASSESSMENT_STATUSES")


def decision_model(dispensation=None, ds_fields=None, conflicts=True, extra_adrs=()) -> dict:
    """A plain mapping: app-a (internal) serves app-b (dmz), which accesses data-c (PII); ADR1 governs app-a and departs
    from principle pr-p, relying on `dispensation`; ds-1 is dispensation DS1 with `ds_fields`."""
    adr = {"id": "ADR1", "title": "Keep the batch feed", "status": "accepted", "governs": ["app-a"]}
    if conflicts:
        adr["conflicts_with"] = ["pr-p"]
    if dispensation is not None:
        adr["dispensation"] = dispensation
    return {
        "elements": [
            {"id": "app-a", "name": "Alpha", "type": "Application Component", "trust_zone": "internal"},
            {"id": "app-b", "name": "Beta", "type": "Application Component", "trust_zone": "dmz"},
            {"id": "data-c", "name": "Customer", "type": "Data Object", "pii": True},
            {"id": "pr-p", "name": "Real-time first", "type": "Principle"},
            {"id": "ds-1", "name": "Batch feed waiver", "type": "Assessment", "source": "DS1", "granted_by": "ARB", **(ds_fields or {})},
        ],
        "relationships": [
            {"source": "app-a", "type": "serving", "target": "app-b"},
            {"source": "app-b", "type": "access", "target": "data-c"},
        ],
        "adrs": [adr, *extra_adrs],
    }


def rules(result) -> list[str]:
    return [s["rule"] for s in result["risk"]["signals"]]


def synth(model, targets="app-a", **kw):
    kw.setdefault("today", TODAY)
    return aea_decision.synthesize_decision(model, targets, **kw)


# ---------------------------------------------------------------- packaging and facade


class DecisionFacadeTest(unittest.TestCase):
    def test_public_names_are_re_exported_by_identity(self):
        for public in DECISION_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_decision, public), public)
        assert aea_model.synthesize_decision is aea_decision.synthesize_decision
        assert aea_model.validate_decision_fields is aea_decision.validate_decision_fields
        self.assertIs(aea_model.aea_decision, sys.modules["aea_decision"])

    def test_module_never_imports_aea_model_and_is_lf(self):
        source = Path(aea_decision.__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertNotIn("\r\n", Path(aea_decision.__file__).read_bytes().decode("utf-8"))
        self.assertNotIn("print(", source)
        self.assertNotIn("sys.exit", source)
        self.assertNotRegex(source.lower(), r"certif|compliant with")

    def test_registered_in_bmod_toml_at_2_4_0(self):
        toml = (base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml").read_text(encoding="utf-8")
        self.assertIn('"scripts/aea_decision.py"', toml)
        self.assertIn('version = "2.6.0"', toml)
        self.assertIn("`decision-pack --target", toml)

    def test_schema_documents_signals_and_checks(self):
        schema = (base.ROOT / "skills" / "aea" / "bmod-aea" / "scripts" / "model-schema.yaml").read_text(encoding="utf-8")
        for text in ("decision review packs (v2.3", "DEC-12", "`sunset-passed`", "`time-sunset-mismatch`", "`sunset-date`"):
            self.assertIn(text, schema)


# ---------------------------------------------------------------- purity and determinism


class DecisionPurityTest(unittest.TestCase):
    def test_no_output_no_mutation_and_deterministic(self):
        model = decision_model("DS1", {"expires": "2027-06-30"})
        before = copy.deepcopy(model)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            first = synth(model)
            second = synth(model)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(model, before)
        self.assertEqual(first, second)
        self.assertEqual(json.loads(json.dumps(first)), first)  # plain JSON data

    def test_natural_sort_of_adr_ids(self):
        extra = [{"id": f"ADR{n}", "title": f"Decision {n}", "status": "proposed", "governs": ["app-b"]} for n in (10, 2)]
        result = synth(decision_model("DS1", {"expires": "2027-06-30"}, extra_adrs=extra))
        self.assertEqual([a["id"] for a in result["governance"]["adrs"]], ["ADR1", "ADR2", "ADR10"])

    def test_bad_arguments_return_errors(self):
        self.assertFalse(synth(decision_model(), horizon_days=-1)["ok"])
        self.assertFalse(synth(decision_model(), horizon_days=True)["ok"])
        self.assertFalse(synth(decision_model(), max_depth=0)["ok"])
        self.assertFalse(synth(decision_model(), direction="sideways")["ok"])
        self.assertFalse(synth(decision_model(), today="16/12/2026")["ok"])

    def test_unknown_targets_are_reported(self):
        result = synth(decision_model("DS1", {"expires": "2027-06-30"}), ["nope", "app-a"])
        self.assertEqual((result["targets"], result["unknown_targets"]), (["app-a"], ["nope"]))
        self.assertIn("DEC-12", rules(result))

    def test_today_reaches_the_impact_analysis_and_signals_hold(self):
        impact_module = aea_model.aea_impact
        real, seen = impact_module.analyze_impact, []

        def spy(*args, **kw):
            seen.append(kw)
            return real(*args, **kw)

        model = decision_model("DS1", {"expires": "2027-06-30"})
        before = synth(model)
        with mock.patch.object(impact_module, "analyze_impact", spy):
            during = synth(model)
        self.assertEqual([str(kw.get("today")) for kw in seen], [TODAY])
        self.assertEqual((rules(during), during["impact"]), (rules(before), before["impact"]))
        # the default `both` walk reaches the same elements under the v2.6 dependency contract
        self.assertEqual((during["impact"]["direct"], during["impact"]["indirect"]), (["app-b"], ["data-c"]))


# ---------------------------------------------------------------- scoring


class ScoreRiskTest(unittest.TestCase):
    def test_thresholds(self):
        for score, tier in ((0, "low"), (1, "low"), (2, "moderate"), (4, "moderate"), (5, "high"), (7, "high"), (8, "critical"), (15, "critical")):
            result = aea_decision.score_risk([{"rule": "DEC-10", "points": score}] if score else [])
            self.assertEqual((result["score"], result["tier"], result["route"]), (score, tier, aea_decision.REVIEW_ROUTES[tier]), score)

    def test_floors(self):
        alone = aea_decision.score_risk([{"rule": "DEC-1", "points": 4}])
        self.assertEqual((alone["tier"], alone["floor_applied"]), ("high", "DEC-1"))
        both = aea_decision.score_risk([{"rule": "DEC-5", "points": 1}, {"rule": "DEC-4", "points": 1}])
        self.assertEqual((both["tier"], both["floor_applied"]), ("high", "DEC-4+DEC-5"))
        self.assertEqual([s["rule"] for s in both["signals"]], ["DEC-4", "DEC-5"])
        one = aea_decision.score_risk([{"rule": "DEC-4", "points": 1}])
        self.assertEqual((one["tier"], one["floor_applied"]), ("low", None))
        above = aea_decision.score_risk([{"rule": "DEC-1", "points": 4}, {"rule": "DEC-8", "points": 4}])
        self.assertEqual((above["tier"], above["floor_applied"]), ("critical", None))

    def test_every_signal_has_a_checklist_item(self):
        self.assertEqual([r for r, _, _ in aea_decision.DECISION_SIGNALS], [r for r, _ in aea_decision.CHECKLIST_ITEMS])


# ---------------------------------------------------------------- governance: dispensations and ADRs


class DispensationStateTest(unittest.TestCase):
    def state(self, dispensation, ds_fields=None, **kw):
        result = synth(decision_model(dispensation, ds_fields, **kw))
        adr = result["governance"]["adrs"][0]
        return adr, rules(result), result

    def test_active_dispensation_covers_the_departure(self):
        adr, raised, _ = self.state("DS1", {"expires": "2027-12-31"})
        self.assertEqual((adr["dispensation"]["state"], adr["dispensation"]["cited"], adr["departs_without_cover"]), ("active", ["ds-1"], False))
        self.assertFalse({"DEC-1", "DEC-2", "DEC-3"} & set(raised))

    def test_expiring_within_the_horizon(self):
        adr, raised, result = self.state("DS1", {"expires": "2027-01-10"})
        self.assertEqual((adr["dispensation"]["state"], adr["dispensation"]["expires"]), ("expiring", "2027-01-10"))
        self.assertIn("DEC-3", raised)
        self.assertNotIn("DEC-1", raised)
        self.assertNotIn("DEC-3", rules(synth(decision_model("DS1", {"expires": "2027-01-10"}), horizon_days=7)))

    def test_expired_and_closed(self):
        for fields, state in (({"expires": "2026-01-01"}, "expired"), ({"status": "revoked"}, "closed")):
            adr, raised, result = self.state("DS1", fields)
            self.assertEqual(adr["dispensation"]["state"], state)
            self.assertTrue({"DEC-1", "DEC-2"} <= set(raised), raised)
            self.assertIn(result["risk"]["tier"], ("high", "critical"))
            checklist = {c["rule"]: c["status"] for c in result["review_pack"]["checklist"]}
            self.assertEqual((checklist["DEC-1"], checklist["DEC-2"], checklist["DEC-3"]), ("fail", "fail", "pass"))

    def test_missing_dispensation(self):
        adr, raised, _ = self.state(None)
        self.assertIsNone(adr["dispensation"])
        self.assertIn("DEC-1", raised)
        adr, raised, _ = self.state("DS9")
        self.assertEqual(adr["dispensation"]["state"], "missing")
        self.assertEqual(raised.count("DEC-1"), 1)

    def test_no_conflict_no_dec_1(self):
        _, raised, _ = self.state(None, conflicts=False)
        self.assertNotIn("DEC-1", raised)

    def test_review_date_passed_raises_dec_6(self):
        overdue = {"id": "ADR2", "title": "Beta stays", "status": "accepted", "governs": ["app-b"], "review_date": "2026-01-01"}
        result = synth(decision_model("DS1", {"expires": "2027-12-31"}, extra_adrs=[overdue]))
        self.assertIn("DEC-6", rules(result))
        self.assertEqual([f["adr_id"] for f in result["governance"]["review_required"]], ["ADR2"])
        self.assertTrue(next(a for a in result["governance"]["adrs"] if a["id"] == "ADR2")["review_required"])


# ---------------------------------------------------------------- portfolio: TIME and sunset


class PortfolioFlagsTest(unittest.TestCase):
    def test_stated_time_disposition_on_a_plain_mapping(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        model["elements"][1]["attributes"] = {"time_disposition": "E"}
        result = synth(model)
        self.assertEqual(result["portfolio"]["time"], [{"id": "app-b", "name": "Beta", "disposition": "Eliminate", "rule": "TIME-1",
                                                        "basis": "stated `time_disposition`", "stated": True}])
        self.assertIn("DEC-7", rules(result))

    def test_sunset_states(self):
        elements = {"a": {"name": "A", "sunset": "2026-06-01"}, "b": {"name": "B", "attributes": {"sunset": "2027-01-31"}},
                    "c": {"name": "C", "sunset": "2028-01-01"}, "d": {"name": "D", "sunset": "retiring"}, "e": {"name": "E"}}
        rows = aea_decision.sunset_flags(elements, ["e", "d", "c", "b", "a"], TODAY)
        self.assertEqual([(r["id"], r["state"]) for r in rows], [("a", "past"), ("b", "within-horizon"), ("c", "future")])

    def test_sunset_signals(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        model["elements"][1]["sunset"] = "2026-06-01"
        self.assertIn("DEC-8", rules(synth(model)))
        model["elements"][1]["gap"] = "eliminated"
        self.assertNotIn("DEC-8", rules(synth(model)))
        model["elements"][1]["sunset"] = "2027-02-01"
        self.assertIn("DEC-9", rules(synth(model)))

    def test_criticality_and_breadth(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        model["elements"][1]["criticality"] = "Critical"
        self.assertIn("DEC-11", rules(synth(model)))
        self.assertNotIn("DEC-10", rules(synth(model)))
        wide = synth(graph_model(), "A")
        dec10 = next(s for s in wide["risk"]["signals"] if s["rule"] == "DEC-10")
        self.assertEqual(dec10["points"], 1)  # 5 direct and indirect: 1 point from 4, 2 from 10


# ---------------------------------------------------------------- check: validate_decision_fields


class DecisionValidationTest(ImpactTestCase):
    def found(self, model):
        return [(f["rule"], f["element"]) for f in aea_decision.validate_decision_fields(model, today=TODAY)]

    def test_silent_without_the_optional_fields(self):
        self.assertEqual(self.found(graph_model()), [])
        self.assertEqual(self.found(decision_model()), [])
        self.assertEqual(self.found({"elements": [{"id": "x", "sunset": "retiring", "time_disposition": "invest"}]}), [])

    def test_warnings(self):
        model = {"elements": [
            {"id": "x10", "sunset": "2026-02-30"},
            {"id": "x2", "sunset": "2026-01-01", "gap": "new"},
            {"id": "x3", "sunset": "2026-01-01", "gap": "eliminated"},
            {"id": "x4", "attributes": {"sunset": "2027-01-15", "time_disposition": "invest"}},
            {"id": "x5", "sunset": "2030-01-01", "time_disposition": "invest"},
        ]}
        self.assertEqual(self.found(model), [("sunset-passed", "x2"), ("time-sunset-mismatch", "x4"), ("sunset-date", "x10")])
        severities = {f["severity"] for f in aea_decision.validate_decision_fields(model, today=TODAY)}
        self.assertEqual(severities, {"warning"})

    def test_check_findings_unchanged_without_the_fields(self):
        self.write(phase_ef_model(), None)
        _, plain = self.run_cli("check", "--repository", str(self.repo))
        self.assertFalse([f for f in plain["findings"] if f["rule"] in ("sunset-date", "sunset-passed", "time-sunset-mismatch")])
        self.write(with_props(phase_ef_model(), "app-kyc", sunset="retiring"), None)
        _, worded = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(worded["findings"], plain["findings"])

    def test_check_reports_a_passed_sunset(self):
        self.write(phase_ef_model(), None)
        _, plain = self.run_cli("check", "--repository", str(self.repo))
        self.write(with_props(phase_ef_model(), "app-kyc", sunset="2020-01-01"), None)
        rc, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(rc, 0, result)
        added = [f for f in result["findings"] if f not in plain["findings"]]
        self.assertEqual([(f["rule"], f["element"], f["severity"]) for f in added], [("sunset-passed", "app-kyc", "warning")])


# ---------------------------------------------------------------- CLI


def with_adr(model: dict, eid: str, adr: dict) -> dict:
    """`model` with `adr` in the layer file that holds element `eid`."""
    for layer in model.values():
        if any(el["id"] == eid for el in layer.get("elements", [])):
            layer.setdefault("adrs", []).append(adr)
            return model
    raise KeyError(eid)


GOVERNING_ADR = {"id": "ADR1", "title": "KYC engine in house", "status": "accepted", "governs": ["app-kyc"],
                 "options_considered": [{"name": "Build", "status": "selected", "rationale": "Fits the platform"}]}


class DecisionPackCliTest(ImpactTestCase):
    def test_json_pack(self):
        self.write(phase_ef_model(), None)
        rc, result = self.run_cli("decision-pack", "--repository", str(self.repo), "--target", "app-kyc,nope")
        self.assertEqual(rc, 0, result)
        self.assertEqual((result["targets"], result["unknown_targets"]), (["app-kyc"], ["nope"]))
        self.assertIn(result["risk"]["tier"], aea_decision.RISK_TIERS)
        self.assertEqual(result["review_pack"]["route"], aea_decision.REVIEW_ROUTES[result["risk"]["tier"]])
        self.assertEqual(len(result["review_pack"]["checklist"]), len(aea_decision.DECISION_SIGNALS))
        kyc = next(r for r in result["portfolio"]["time"] if r["id"] == "app-kyc")
        self.assertEqual((kyc["disposition"], kyc["rule"], kyc["stated"]), ("Invest", "TIME-5", False))  # derived by aea_model
        self.assertEqual(result["findings"], [])
        assessment = result["assessment"]
        self.assertEqual((assessment["status"], assessment["provisional"]), ("discovery_required", True))  # `nope` is not in the model
        self.assertEqual(next(r for r in assessment["reasons"] if r["code"] == "unknown-target")["element_ids"], ["nope"])
        self.assertEqual(result["review_pack"]["provisional"], True)

    def test_md_pack_and_out(self):
        self.write(phase_ef_model(), None)
        rc, text = self.raw("decision-pack", "--repository", str(self.repo), "--target", "app-kyc", "--format", "md")
        self.assertEqual(rc, 0, text)
        self.assertTrue(text.startswith("# Decision review pack: app-kyc"))
        for heading in ("## Why this tier", "## Impact summary", "## Governing ADRs and dispensations", "## Portfolio: TIME and sunset", "## Review checklist"):
            self.assertIn(heading, text)
        self.assertIn("TOGAF® and ArchiMate®", text)
        self.assertIn("not affiliated with The Open Group", text)
        self.assertNotRegex(text.lower(), r"certif")
        out = self.repo / "views" / "decision.md"
        rc, summary = self.run_cli("decision-pack", "--repository", str(self.repo), "--target", "app-kyc", "--format", "md", "--out", str(out))
        self.assertEqual((rc, summary["targets"], summary["out"]), (0, ["app-kyc"], str(out)))
        self.assertIn(summary["tier"], aea_decision.RISK_TIERS)
        self.assertEqual(out.read_text(encoding="utf-8"), text)

    def test_baseline_material_change_raises_dec_6(self):
        self.write(with_adr(phase_ef_model(), "app-kyc", dict(GOVERNING_ADR)), None)
        snapshot = self.repo / "baseline.json"
        rc, _ = self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(snapshot))
        self.assertEqual(rc, 0)
        rc, unchanged = self.run_cli("decision-pack", "--repository", str(self.repo), "--target", "app-kyc", "--baseline", str(snapshot))
        self.assertEqual(rc, 0, unchanged)
        self.assertNotIn("DEC-6", rules(unchanged))
        self.write(with_adr(with_props(phase_ef_model(), "app-kyc", trust_zone="dmz"), "app-kyc", dict(GOVERNING_ADR)), None)
        rc, changed = self.run_cli("decision-pack", "--repository", str(self.repo), "--target", "app-kyc", "--baseline", str(snapshot))
        self.assertEqual(rc, 0, changed)
        self.assertIn("DEC-6", rules(changed))
        self.assertEqual([f["adr_id"] for f in changed["governance"]["review_required"]], ["ADR1"])

    def test_refusals_exit_2(self):
        self.write(phase_ef_model(), None)
        for argv in (("decision-pack", "--repository", str(self.repo), "--target", "zzz-nothing"),
                     ("decision-pack", "--repository", str(self.repo), "--target", " , "),
                     ("decision-pack", "--repository", str(self.repo), "--target", "app-kyc", "--max-depth", "0"),
                     ("decision-pack", "--repository", str(self.repo), "--target", "app-kyc", "--horizon-days", "-1"),
                     ("decision-pack", "--repository", str(self.repo), "--target", "app-kyc", "--baseline", str(self.repo / "missing.json"))):
            code, err = self.errors_of(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("error", err)

    def test_schema_errors_exit_1(self):
        self.write(with_props(phase_ef_model(), "app-kyc", pii="maybe"), None)
        rc, result = self.run_cli("decision-pack", "--repository", str(self.repo), "--target", "app-kyc")
        self.assertEqual(rc, 1, result)
        self.assertFalse(result["ok"])

    def test_help_lists_the_flags(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as exited:
            aea_model.main(["decision-pack", "--help"])
        self.assertEqual(exited.exception.code, 0)
        text = " ".join(out.getvalue().split())
        for flag in ("--target", "--max-depth", "--direction", "--baseline", "--horizon-days", "--format", "--out", "--initiative"):
            self.assertIn(flag, text)


# ---------------------------------------------------------------- assessment integrity (v2.6)


def element_of(model: dict, eid: str) -> dict:
    return next(e for e in model["elements"] if e["id"] == eid)


def unannotated_model() -> dict:
    """decision_model with no trust zone on either application and no `pii` on the data object, and no departure."""
    model = decision_model(conflicts=False)
    for eid in ("app-a", "app-b"):
        del element_of(model, eid)["trust_zone"]
    del element_of(model, "data-c")["pii"]
    return model


def reason_codes(assessment, effect=None) -> dict:
    return {r["code"]: r["element_ids"] for r in assessment["reasons"] if effect is None or r["effect"] == effect}


def evidenced(model: dict, value="verified") -> dict:
    """`model` with `evidence: <value>` on every element and relationship."""
    for item in model["elements"] + model["relationships"]:
        item["evidence"] = value
    return model


class AssessmentTest(unittest.TestCase):
    def test_annotated_model_is_complete(self):
        pack = synth(decision_model("DS1", {"expires": "2027-12-31"}))
        a = pack["assessment"]
        self.assertEqual((a["status"], a["provisional"], a["evidence_in_use"]), ("complete", False, False))
        self.assertEqual((pack["review_pack"]["assessment_status"], pack["review_pack"]["provisional"]), ("complete", False))
        self.assertEqual({r["effect"] for r in a["reasons"]}, {"advisory"})
        self.assertEqual(a["scope"], {"elements": 4, "zone_candidates": 2, "data_candidates": 1})
        self.assertEqual(a["missing_fields"], {"trust_zone": [], "data_classification": [], "criticality": ["app-a", "app-b"]})
        # no evidence anywhere in the model: missing evidence is listed but stays advisory
        self.assertEqual(reason_codes(a, "advisory")["missing-evidence"], ["app-a", "app-b", "data-c", "pr-p"])
        self.assertEqual(a["evidence"]["counts"]["missing"], 4)
        self.assertEqual(aea_decision.assessment_by_element(a), {})

    def test_unannotated_model_is_discovery_required_not_a_clean_self_attest(self):
        pack = synth(unannotated_model())
        self.assertEqual((pack["risk"]["tier"], pack["risk"]["route"], pack["risk"]["signals"]), ("low", "self-attest", []))
        a = pack["assessment"]
        self.assertEqual((a["status"], a["provisional"]), ("discovery_required", True))
        self.assertEqual((pack["review_pack"]["route"], pack["review_pack"]["provisional"]), ("self-attest", True))
        codes = reason_codes(a, "discovery_required")
        self.assertEqual(codes, {"no-trust-zone-in-scope": ["app-a", "app-b"], "no-data-classification-in-scope": ["data-c"]})
        self.assertEqual(a["missing_fields"]["trust_zone"], ["app-a", "app-b"])
        text = aea_decision.format_decision_markdown(pack)
        self.assertIn("**Risk tier: low** (score 0); review route: **self-attest**", text)
        self.assertIn("**Assessment: DISCOVERY REQUIRED**: the risk tier and review route are provisional", text)
        self.assertIn("## Assessment integrity", text)
        self.assertIn("| no-trust-zone-in-scope | discovery_required |", text)

    def test_risk_is_never_changed_by_the_assessment(self):
        for model in (decision_model("DS1", {"expires": "2027-12-31"}), unannotated_model()):
            pack = synth(model)
            analysis = aea_model.aea_impact.analyze_impact(model, ["app-a"], today=TODAY)
            elements = aea_model.aea_impact._elements(model)
            touched = sorted(set(pack["targets"]) | {r["id"] for b in analysis["impacted"].values() for r in b if r["id"] in elements},
                             key=aea_decision._natural)
            governance = aea_decision.governance_view(model, [x["id"] for x in analysis["affected_adrs"]], TODAY)
            signals = aea_decision.decision_signals(analysis, governance, aea_decision.time_flags(model, None, touched),
                                                    aea_decision.sunset_flags(elements, touched, TODAY), elements, touched)
            self.assertEqual(pack["risk"], aea_decision.score_risk(signals))

    def test_a_partly_zoned_scope_is_incomplete(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        del element_of(model, "app-b")["trust_zone"]
        a = synth(model)["assessment"]
        self.assertEqual(a["status"], "assessment_incomplete")
        self.assertEqual(reason_codes(a, "assessment_incomplete"), {"missing-trust-zone": ["app-b"]})
        self.assertEqual(aea_decision.assessment_by_element(a), {"app-b": ["missing-trust-zone"]})
        self.assertIn("**Assessment: ASSESSMENT INCOMPLETE**", aea_decision.format_decision_markdown(synth(model)))

    def test_a_partly_classified_scope_is_incomplete(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        model["elements"].append({"id": "data-d", "name": "Notes", "type": "Data Object"})
        model["relationships"].append({"source": "app-b", "type": "access", "target": "data-d"})
        a = synth(model)["assessment"]
        self.assertEqual((a["status"], a["missing_fields"]["data_classification"]), ("assessment_incomplete", ["data-d"]))
        self.assertEqual(reason_codes(a, "assessment_incomplete"), {"missing-data-classification": ["data-d"]})
        element_of(model, "data-d")["pii"] = False  # an explicit `pii: false` is a declared fact
        self.assertEqual(synth(model)["assessment"]["status"], "complete")

    def test_unknown_targets_and_dangling_impact_need_discovery(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        a = synth(model, ["app-a", "app10", "app2"])["assessment"]
        self.assertEqual((a["status"], reason_codes(a)["unknown-target"]), ("discovery_required", ["app2", "app10"]))
        model["relationships"].append({"source": "app-b", "type": "serving", "target": "nowhere"})
        pack = synth(model)
        self.assertIn("DEC-12", rules(pack))
        self.assertEqual((pack["assessment"]["status"], reason_codes(pack["assessment"])["dangling-impact"]), ("discovery_required", ["nowhere"]))

    def test_unverified_evidence_needs_discovery(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        element_of(model, "app-b")["evidence"] = "unknown"
        pack = synth(model)
        self.assertIn("DEC-12", rules(pack))
        a = pack["assessment"]
        self.assertEqual((a["status"], a["evidence_in_use"]), ("discovery_required", True))
        self.assertEqual(reason_codes(a, "discovery_required")["unverified-evidence"], ["app-b"])  # the element's own evidence
        self.assertEqual(a["evidence"]["unknown"], ["app-b"])

    def test_evidence_counts_once_the_model_records_it(self):
        model = evidenced(decision_model("DS1", {"expires": "2027-12-31"}))
        self.assertEqual(synth(model)["assessment"]["status"], "complete")
        cases = (({"evidence": "assumed"}, "assumed-evidence"), ({"evidence_as_of": "2020-01-01"}, "stale-evidence"))
        for fields, code in cases:
            changed = copy.deepcopy(model)
            element_of(changed, "app-b").update(fields)
            a = synth(changed)["assessment"]
            self.assertEqual(a["status"], "assessment_incomplete", code)
            self.assertIn("app-b", reason_codes(a, "assessment_incomplete")[code], code)
        missing = copy.deepcopy(model)
        del missing["relationships"][0]["evidence"]  # app-a -> app-b, on the path to app-b and data-c
        a = synth(missing)["assessment"]
        self.assertEqual((a["status"], reason_codes(a, "assessment_incomplete")), ("assessment_incomplete", {"missing-evidence": ["app-b", "data-c"]}))
        inferred = copy.deepcopy(model)
        element_of(inferred, "app-b")["evidence"] = "inferred"
        a = synth(inferred)["assessment"]
        self.assertEqual((a["status"], reason_codes(a, "advisory")["inferred-evidence"]), ("complete", ["app-b"]))

    def test_criticality_is_advisory(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        self.assertEqual(reason_codes(synth(model)["assessment"], "advisory")["missing-criticality"], ["app-a", "app-b"])
        for eid in ("app-a", "app-b"):
            element_of(model, eid)["criticality"] = "low"
        a = synth(model)["assessment"]
        self.assertNotIn("missing-criticality", reason_codes(a))
        self.assertEqual(a["status"], "complete")

    def test_complete_markdown_and_reason_table(self):
        text = aea_decision.format_decision_markdown(synth(decision_model("DS1", {"expires": "2027-12-31"})))
        self.assertIn("**Assessment: complete**", text)
        self.assertLess(text.index("## Assessment integrity"), text.index("## Review checklist"))
        self.assertIn("| missing-criticality | advisory |", text)

    def test_reasons_are_well_formed(self):
        codes = [c for c, _, _ in aea_decision.ASSESSMENT_REASONS]
        self.assertEqual(len(codes), len(set(codes)))
        for code, effect, basis in aea_decision.ASSESSMENT_REASONS:
            self.assertIn(effect, aea_decision.ASSESSMENT_EFFECTS, code)
            self.assertTrue(basis, code)
        self.assertTrue(set(aea_decision.EVIDENCE_GATED_REASONS) <= set(codes))
        a = synth(unannotated_model())["assessment"]
        ranks = [aea_decision.ASSESSMENT_EFFECTS.index(r["effect"]) for r in a["reasons"]]
        self.assertEqual(ranks, sorted(ranks))

    def test_unbound_module_gives_the_same_assessment(self):
        spec = importlib.util.spec_from_file_location("aea_decision_unbound", aea_decision.__file__)
        unbound = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(unbound)
        self.assertIsNone(unbound.core)
        for model in (decision_model("DS1", {"expires": "2027-12-31"}), unannotated_model()):
            self.assertEqual(unbound.synthesize_decision(model, "app-a", today=TODAY)["assessment"], synth(model)["assessment"])



if __name__ == "__main__":
    unittest.main()

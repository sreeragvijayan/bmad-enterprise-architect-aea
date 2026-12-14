# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v2.0.0 Slice 1: tailored TOGAF® profiles (`tailoring:` in manifest.yaml: presets lite | standard | enterprise
and overrides of domains, depth, plateaus, breadth and deliverables), 4D ADM scoping in check, gate-check and handoff,
`single_target` plateau roadmaps, and the progressive S2E state (`s2e_state` / `readiness_state`: draft | confirmed).
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_tailoring_v2.py"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import element  # noqa: E402
from test_aea_model_phase_c import phase_c_model  # noqa: E402
from test_aea_model_phase_ef import phase_ef_model  # noqa: E402
from test_aea_publish import PublishTestCase  # noqa: E402

aea_model = base.aea_model
STANDARD = {"domains": ["business", "data", "application", "technology"], "depth": "capability", "plateaus": "multi_transition", "breadth": "enterprise"}
LITE = {"domains": ["business", "application"], "depth": "strategic", "plateaus": "single_target", "breadth": "initiative"}


def lite_model() -> dict:
    """A business + application model with no motivation or strategy layer, as a `lite` team writes it."""
    model = phase_c_model()
    del model["motivation"], model["strategy"]
    business = model["business"]
    business["relationships"] = [r for r in business["relationships"] if r["target"] not in ("cap-onboarding", "cap-kyc")]
    business["open_questions"] = []
    app = model["application"]
    app["relationships"] = [r for r in app["relationships"] if r["target"] != "cap-kyc"]
    app["relationships"].append({"source": "app-kyc", "type": "realization", "target": "asvc-intake"})
    return model


def without_data_access(model: dict) -> dict:
    """The model with the Data Entity left unaccessed and unmapped: Phase C's data checks fail on it."""
    app = model["application"]
    app["relationships"] = [r for r in app["relationships"] if "data-customer" not in (r["source"], r["target"])]
    return model


class TailoringTestCase(PublishTestCase):
    def write(self, model, tailoring=None, manifest=None):
        base.AeaModelTest.write(self, model)
        path = self.repo / "manifest.yaml"
        data = dict(manifest or {})
        if tailoring is not None:
            data["tailoring"] = tailoring
        if data or manifest is not None:
            path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        else:
            path.unlink(missing_ok=True)

    def check(self, model, phase=None, tailoring=None, manifest=None):
        self.write(model, tailoring, manifest)
        return self.run_cli("check", "--repository", str(self.repo), *(["--phase", phase] if phase else []))

    def gates(self, model, *extra, tailoring=None):
        self.write(model, tailoring)
        return self.run_cli("gate-check", "--repository", str(self.repo), *extra)

    @staticmethod
    def rules(result, severity=None):
        return {f["rule"] for f in result["findings"] if severity is None or f["severity"] == severity}

    @staticmethod
    def item(result, gate_id, check):
        gate = next(g for g in result["gates"] if g["gate"] == gate_id)
        return next((i for i in gate["items"] if i["check"] == check), None)


# ---------------------------------------------------------------- resolution and schema


class ResolveTailoringTest(unittest.TestCase):
    def test_absent_is_standard_and_unconfigured(self):
        t = aea_model.default_tailoring()
        self.assertEqual({k: t[k] for k in STANDARD}, STANDARD)
        self.assertFalse(t["configured"])
        self.assertIsNone(t["deliverables"])

    def test_empty_block_defaults_to_standard(self):
        t, problems = aea_model.resolve_tailoring({})
        self.assertEqual(problems, [])
        self.assertEqual(t["preset"], "standard")
        self.assertTrue(t["configured"])
        self.assertEqual({k: t[k] for k in STANDARD}, STANDARD)

    def test_presets(self):
        for preset, expected in (("lite", LITE), ("standard", STANDARD), ("enterprise", STANDARD)):
            with self.subTest(preset=preset):
                t, problems = aea_model.resolve_tailoring({"preset": preset})
                self.assertEqual(problems, [])
                self.assertEqual(t["preset"], preset)
                self.assertEqual({k: t[k] for k in expected}, expected)
                self.assertEqual(t["overrides"], [])

    def test_partial_overrides_keep_the_rest_of_the_preset(self):
        t, problems = aea_model.resolve_tailoring({"preset": "lite", "domains": ["application", "business", "technology"], "plateaus": "multi_transition",
                                                    "deliverables": ["architecture-vision", " roadmap ", "roadmap"]})
        self.assertEqual(problems, [])
        self.assertEqual(t["domains"], ["business", "application", "technology"])  # canonical BDAT order
        self.assertEqual((t["depth"], t["plateaus"], t["breadth"]), ("strategic", "multi_transition", "initiative"))
        self.assertEqual(t["deliverables"], ["architecture-vision", "roadmap"])
        self.assertEqual(t["overrides"], ["domains", "plateaus", "deliverables"])
        t, _ = aea_model.resolve_tailoring({"depth": "segment", "breadth": "domain"})
        self.assertEqual((t["preset"], t["depth"], t["breadth"], t["plateaus"]), ("standard", "segment", "domain", "multi_transition"))

    def test_invalid_values_are_reported_and_fall_back(self):
        cases = {
            "preset": ({"preset": "huge"}, "`preset` is 'huge'"),
            "domains-empty": ({"domains": []}, "`domains` must be a non-empty list"),
            "domains-unknown": ({"domains": ["business", "security"]}, "`domains` must be a non-empty list"),
            "domains-scalar": ({"domains": "business"}, "`domains` must be a non-empty list"),
            "depth": ({"depth": "deep"}, "`depth` is 'deep'"),
            "plateaus": ({"plateaus": "three"}, "`plateaus` is 'three'"),
            "breadth": ({"breadth": "global"}, "`breadth` is 'global'"),
            "deliverables": ({"deliverables": ["roadmap", ""]}, "`deliverables` must be a list of non-empty"),
            "unknown-key": ({"scope": "all"}, "`scope` is not a tailoring key"),
            "not-mapping": (["lite"], "`tailoring` must be a mapping"),
        }
        for label, (raw, message) in cases.items():
            with self.subTest(label):
                t, problems = aea_model.resolve_tailoring(raw)
                self.assertTrue(any(message in p for p in problems), problems)
                self.assertEqual(t["domains"], STANDARD["domains"])


class ManifestTailoringTest(TailoringTestCase):
    def test_no_manifest_matches_v19_and_prints_no_tailoring(self):
        code, plain = self.check(phase_ef_model(), "ef")
        self.assertNotIn("tailoring", plain)
        code2, empty_manifest = self.check(phase_ef_model(), "ef", manifest={"business_case": {"summary": "x"}})
        self.assertEqual(code, code2)
        self.assertNotIn("tailoring", empty_manifest)
        self.assertEqual(plain["findings"], empty_manifest["findings"])

    def test_standard_and_enterprise_match_untailored_findings(self):
        _, plain = self.check(phase_ef_model(), "ef")
        for raw in ({}, {"preset": "standard"}, {"preset": "enterprise"}):
            with self.subTest(raw=raw):
                _, tailored = self.check(phase_ef_model(), "ef", tailoring=raw)
                self.assertEqual([f for f in tailored["findings"] if f["rule"] != "plateau-transition"], plain["findings"])
                self.assertEqual(tailored["tailoring"]["excluded_domains"], [])
                self.assertEqual(tailored["tailoring"]["preset"], raw.get("preset", "standard"))

    def test_invalid_tailoring_is_a_schema_error(self):
        code, result = self.check(base.valid_model(), "b", tailoring={"preset": "lite", "depth": "deep", "domains": ["business", "security"]})
        self.assertEqual(code, 1)
        errors = [f for f in result["findings"] if f["rule"] == "schema" and f.get("file") == "manifest.yaml"]
        self.assertEqual(len(errors), 1, result["findings"])
        self.assertIn("`depth` is 'deep'", errors[0]["message"])
        self.assertIn("`domains` must be a non-empty list", errors[0]["message"])
        rc, gates = self.gates(base.valid_model(), tailoring={"plateaus": 2})
        self.assertEqual(rc, 1)
        self.assertIn("schema errors", gates["reason"])

    def test_tailoring_beside_initiatives_registry(self):
        manifest = {"initiatives": [{"id": "kyc-uplift", "name": "KYC uplift", "status": "active"}]}
        code, result = self.check(base.valid_model(), "b", tailoring={"preset": "enterprise", "breadth": "domain"}, manifest=manifest)
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["tailoring"]["breadth"], "domain")


# ---------------------------------------------------------------- domain scoping in check and gate-check


class DomainScopingTest(TailoringTestCase):
    def test_excluded_data_domain_suppresses_data_completeness(self):
        code, plain = self.check(without_data_access(phase_c_model()), "c")
        self.assertEqual(code, 1)
        self.assertTrue({"data-entity-accessed", "data-entity-mapped"} <= self.rules(plain, "error"), plain["findings"])
        code, tailored = self.check(without_data_access(phase_c_model()), "c", tailoring={"domains": ["business", "application", "technology"]})
        self.assertEqual(code, 0, tailored["findings"])
        self.assertEqual(tailored["tailoring"]["excluded_domains"], ["data"])

    def test_excluded_domain_keeps_schema_checks(self):
        model = phase_c_model()
        element(model, "data-customer").pop("source")
        element(model, "data-customer")["type"] = "Data Blob"
        _, result = self.check(model, "c", tailoring={"domains": ["business", "application"]})
        self.assertIn("unknown-type", self.rules(result, "error"))
        model = phase_c_model()
        element(model, "data-customer").pop("source")
        model["application"]["elements"].append({"id": "data-bad", "type": "Data Entity", "name": "Bad", "source": "x", "gap": "maybe"})
        code, result = self.check(model, "c", tailoring={"domains": ["business", "application"]})
        self.assertEqual(code, 1)
        self.assertIn("schema", self.rules(result, "error"))
        self.assertFalse([f for f in result["findings"] if f["rule"] == "source-traced" and f.get("element") == "data-customer"])

    def test_excluded_technology_skips_checks_needing_it(self):
        code, plain = self.check(phase_c_model(), "d")
        self.assertIn("application-served", self.rules(plain, "error"))
        code, tailored = self.check(phase_c_model(), "d", tailoring={"domains": ["business", "data", "application"]})
        self.assertNotIn("application-served", self.rules(tailored))
        self.assertEqual(code, 0, tailored["findings"])

    def test_bcd_coverage_respects_domains(self):
        _, plain = self.gates(phase_c_model(), "--gate", "bcd")
        self.assertEqual(self.item(plain, "bcd", "architecture-coverage")["status"], "warn")
        _, tailored = self.gates(phase_c_model(), "--gate", "bcd", tailoring={"domains": ["business", "data", "application"]})
        coverage = self.item(tailored, "bcd", "architecture-coverage")
        self.assertEqual(coverage["status"], "pass", coverage)
        self.assertIn("technology out of the tailored scope", coverage["detail"])
        self.assertEqual(tailored["tailoring"]["excluded_domains"], ["technology"])
        _, unscoped = self.gates(phase_c_model(), "--gate", "bcd", tailoring={"preset": "standard"})
        self.assertEqual(self.item(unscoped, "bcd", "architecture-coverage"), self.item(plain, "bcd", "architecture-coverage"))

    def test_excluded_domain_not_unscheduled_or_drifting(self):
        model = phase_ef_model()
        model["technology"]["elements"].append({"id": "tsvc-backup", "type": "Technology Service", "name": "Backup", "source": "TA, TS2", "gap": "new"})
        _, plain = self.gates(model, "--gate", "ef")
        self.assertIn("tsvc-backup", self.item(plain, "ef", "changes-scheduled").get("elements", []))
        _, tailored = self.gates(model, "--gate", "ef", tailoring={"domains": ["business", "data", "application"]})
        self.assertNotIn("tsvc-backup", self.item(tailored, "ef", "changes-scheduled").get("elements", []))


class LiteProfileTest(TailoringTestCase):
    def test_lite_model_without_motivation_or_strategy_is_clean(self):
        for phase in ("b", "c", "d"):
            with self.subTest(phase=phase):
                code, lite = self.check(lite_model(), phase, tailoring={"preset": "lite"})
                self.assertEqual(code, 0, lite["findings"])
                self.assertFalse([f for f in lite["findings"] + lite["prior_phase_findings"] if f["severity"] in ("error", "warning")],
                                 lite["findings"] + lite["prior_phase_findings"])
                self.assertEqual(lite["tailoring"]["domains"], ["business", "application"])
        code, plain = self.check(lite_model(), "d")
        self.assertEqual(code, 1, "untailored, Phase D asks for technology services the lite model never holds")

    def test_lite_motivation_trace_skipped_only_when_motivation_is_empty(self):
        model = base.valid_model()
        model["strategy"]["relationships"] = [r for r in model["strategy"]["relationships"] if r["target"] != "obj-faster"]
        del model["motivation"]
        _, plain = self.check(model, "b")
        self.assertIn("motivation-trace", self.rules(plain, "error"))
        _, lite = self.check(model, "b", tailoring={"preset": "lite"})
        self.assertNotIn("motivation-trace", self.rules(lite))
        model = base.valid_model()
        model["strategy"]["relationships"] = [r for r in model["strategy"]["relationships"] if r["target"] != "obj-faster"]
        _, held = self.check(model, "b", tailoring={"preset": "lite"})
        self.assertIn("motivation-trace", self.rules(held, "error"))  # motivation is modelled, so it is still traced

    def test_lite_gate_check(self):
        rc, plain = self.gates(lite_model())
        self.assertEqual(self.item(plain, "bcd", "architecture-coverage")["status"], "warn")
        rc, lite = self.gates(lite_model(), tailoring={"preset": "lite"})
        self.assertEqual(self.item(lite, "bcd", "architecture-coverage")["status"], "pass")
        self.assertEqual(self.item(lite, "bcd", "rule-check")["status"], "pass", self.item(lite, "bcd", "rule-check"))
        self.assertEqual(rc, 0, lite)
        self.assertEqual(lite["tailoring"]["excluded_domains"], ["data", "technology"])
        rc, asked = self.gates(lite_model(), "--gate", "a", tailoring={"preset": "lite"})
        self.assertEqual(self.item(asked, "a", "scope-charter")["status"], "pass")
        rc, untailored = self.gates(lite_model(), "--gate", "a")
        self.assertEqual(self.item(untailored, "a", "scope-charter")["status"], "fail")


# ---------------------------------------------------------------- plateaus


class PlateauTailoringTest(TailoringTestCase):
    def transitions(self, tailoring):
        _, result = self.check(phase_ef_model(), "ef", tailoring=tailoring)
        return [f for f in result["findings"] if f["rule"] == "plateau-transition"]

    def test_single_target_allows_direct_baseline_to_target(self):
        self.assertEqual(self.transitions(None), [])
        self.assertEqual(self.transitions({"plateaus": "single_target"}), [])
        self.assertEqual(self.transitions({"preset": "lite", "domains": list(aea_model.TAILORING_DOMAINS)}), [])
        noted = self.transitions({"plateaus": "multi_transition"})
        self.assertEqual(len(noted), 1)
        self.assertEqual(noted[0]["severity"], "info")
        self.assertEqual(noted[0]["element"], "pl-target")

    def test_single_target_roadmap_passes_check_and_ef_gate_sequence(self):
        code, result = self.check(phase_ef_model(), "ef", tailoring={"plateaus": "single_target"})
        self.assertEqual(code, 0, result["findings"])
        self.assertNotIn("plateau-sequence", self.rules(result))
        _, gates = self.gates(phase_ef_model(), "--gate", "ef", tailoring={"plateaus": "single_target"})
        self.assertEqual(self.item(gates, "ef", "plateau-sequence")["status"], "pass")

    def test_transition_plateau_silences_the_note(self):
        model = phase_ef_model()
        model["implementation"]["elements"].append({"id": "pl-mid", "type": "Plateau", "name": "Transition 1", "order": 2, "source": "Migration Plan, Plateaus, PL3"})
        element(model, "pl-target")["order"] = 3
        _, result = self.check(model, "ef", tailoring={"plateaus": "multi_transition"})
        self.assertNotIn("plateau-transition", self.rules(result))


# ---------------------------------------------------------------- progressive S2E state


class S2EStateTest(TailoringTestCase):
    def test_invalid_state_is_a_schema_error(self):
        model = base.valid_model()
        element(model, "cap-kyc")["s2e_state"] = "pending"
        code, result = self.check(model, "b")
        self.assertEqual(code, 1)
        self.assertTrue(any("`s2e_state` is 'pending'" in f["message"] for f in result["findings"] if f["rule"] == "schema"), result["findings"])
        model = base.valid_model()
        element(model, "cap-kyc").update({"s2e_state": "draft", "readiness_state": "confirmed"})
        _, result = self.check(model, "b")
        self.assertTrue(any("disagree" in f["message"] for f in result["findings"]), result["findings"])
        model = base.valid_model()
        model["strategy"]["s2e_state"] = "maybe"
        _, result = self.check(model, "b")
        self.assertTrue(any(f["rule"] == "schema" and f.get("file") == "model/strategy.yaml" and "s2e_state" in f["message"] for f in result["findings"]))

    def test_default_is_confirmed(self):
        model = phase_ef_model()
        self.assertIsNone(aea_model.s2e_state(SimpleNamespace(files={}), {"_layer": "business"}))
        code, result = self.check(model, "ef")
        self.assertNotIn("s2e-draft", self.rules(result))
        _, gates = self.gates(model, "--gate", "ef")
        self.assertIsNone(self.item(gates, "ef", "s2e-confirmed"))  # untracked models get no new item

    def test_draft_allowed_early(self):
        model = base.valid_model()
        element(model, "cap-kyc")["s2e_state"] = "draft"
        model["motivation"]["s2e_state"] = "draft"
        for phase in ("preliminary", "a", "b"):
            with self.subTest(phase=phase):
                _, result = self.check(model, phase)
                self.assertNotIn("s2e-draft", self.rules(result))
        _, gates = self.gates(model, "--gate", "a")
        self.assertIsNone(self.item(gates, "a", "s2e-confirmed"))
        self.assertNotEqual(self.item(gates, "a", "scope-charter")["status"], "fail")

    def test_draft_warns_at_late_phases_and_gates(self):
        model = phase_ef_model()
        element(model, "app-kyc")["readiness_state"] = "draft"
        element(model, "proc-check-id")["s2e_state"] = "draft"  # eliminated: not judged
        element(model, "wp-kyc")["s2e_state"] = "confirmed"
        _, result = self.check(model, "ef")
        drafts = [f for f in result["findings"] if f["rule"] == "s2e-draft"]
        self.assertEqual([(f["element"], f["severity"]) for f in drafts], [("app-kyc", "warning")])
        self.assertNotEqual(self.item(self.gates(model, "--gate", "ef")[1], "ef", "rule-check")["status"], "fail")
        _, gates = self.gates(model, "--gate", "ef")
        item = self.item(gates, "ef", "s2e-confirmed")
        self.assertEqual(item["status"], "warn")
        self.assertEqual(item["elements"], ["app-kyc"])
        rule_check = self.item(gates, "ef", "rule-check")
        self.assertNotIn("s2e-draft", rule_check["detail"])  # carried by its own item, not counted twice

    def test_layer_file_default_and_override(self):
        model = phase_ef_model()
        model["application"]["s2e_state"] = "draft"
        element(model, "app-portal")["s2e_state"] = "confirmed"
        _, result = self.check(model, "ef")
        drafted = sorted(f["element"] for f in result["findings"] if f["rule"] == "s2e-draft")
        self.assertIn("app-kyc", drafted)
        self.assertNotIn("app-portal", drafted)

    def test_confirmed_tracked_model_passes_the_item_and_gh_gate_warns(self):
        model = phase_ef_model()
        element(model, "app-kyc")["s2e_state"] = "confirmed"
        _, gates = self.gates(model, "--gate", "ef")
        self.assertEqual(self.item(gates, "ef", "s2e-confirmed")["status"], "pass")
        element(model, "app-kyc")["s2e_state"] = "draft"
        _, gh = self.gates(model, "--gate", "gh")
        self.assertEqual(self.item(gh, "gh", "s2e-confirmed")["status"], "warn")

    def test_draft_in_excluded_domain_is_not_judged(self):
        model = phase_ef_model()
        element(model, "tsvc-hosting")["s2e_state"] = "draft"
        _, result = self.check(model, "ef", tailoring={"domains": ["business", "data", "application"]})
        self.assertNotIn("s2e-draft", self.rules(result))


# ---------------------------------------------------------------- handoff


class HandoffTailoringTest(TailoringTestCase):
    def handoff_text(self, tailoring):
        self.write(phase_ef_model(), tailoring)
        rc, result = self.run_cli("handoff", "--repository", str(self.repo), "--work-package", "wp-kyc", "--markdown-only")
        self.assertEqual(rc, 0, result)
        return result, (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")

    def test_handoff_omits_excluded_domains(self):
        plain, text = self.handoff_text(None)
        self.assertNotIn("tailoring", plain)
        self.assertIn("tsvc-hosting", text)
        tailored, text = self.handoff_text({"domains": ["business", "data", "application"]})
        self.assertEqual(tailored["tailoring"]["excluded_domains"], ["technology"])
        self.assertNotIn("tsvc-hosting", text)
        self.assertIn("app-kyc", text)

    def test_standard_handoff_is_unchanged(self):
        _, plain = self.handoff_text(None)
        _, standard = self.handoff_text({"preset": "standard"})
        self.assertEqual(plain, standard)

    def test_guardrails_and_list_respect_domains(self):
        model = phase_ef_model()
        model["technology"]["open_questions"] = [{"about": "tsvc-hosting", "question": "Which region hosts it?", "owner": "CTO"}]
        self.write(model, {"domains": ["business", "data", "application"]})
        rc, result = self.run_cli("handoff", "--repository", str(self.repo), "--target", "ba")
        self.assertEqual(rc, 0, result)
        self.assertEqual(result["tailoring"]["excluded_domains"], ["technology"])
        text = Path(result["written"][0]).read_text(encoding="utf-8")
        self.assertNotIn("Which region hosts it?", text)
        self.write(model, None)
        rc, plain = self.run_cli("handoff", "--repository", str(self.repo), "--target", "ba")
        self.assertIn("Which region hosts it?", Path(plain["written"][0]).read_text(encoding="utf-8"))
        self.write(model, {"domains": ["business", "data", "application"]})
        rc, listed = self.run_cli("handoff", "--repository", str(self.repo), "--list")
        self.assertEqual(rc, 0, listed)
        self.assertEqual(listed["tailoring"]["domains"], ["business", "data", "application"])


class SchemaDocTest(unittest.TestCase):
    def test_schema_documents_tailoring_and_s2e(self):
        text = Path(aea_model.MODEL_SCHEMA).read_text(encoding="utf-8")
        for needle in ("tailoring:", "preset: lite", "single_target", "multi_transition", "deliverables:", "s2e_state: draft", "readiness_state"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()

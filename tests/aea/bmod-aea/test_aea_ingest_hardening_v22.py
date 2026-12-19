# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for Stage 2.2: ingest and contradiction hardening.

1. No dual-field drift: when `ingest` merges an incoming `attributes.<k>` into a model element that already states `k`
   at the top level, `merge_fields(..., single_home=True)` updates the top-level field in place (recorded under `k`)
   and removes any stale `attributes.<k>`, so no element holds one fact in two places. `--strict-contradictions` still
   refuses the conflict and writes nothing. Other callers (`import-archimate`, the receipts) merge as before.
2. `confirmed_by`: intake elements and relationships (YAML, JSON, CSV) may name who confirmed a fact; it must be
   non-empty text and is written into the model beside `evidence`, `evidence_as_of` and `validation`. An element left
   `validation: confirmed` with nobody named is a plan / result warning (not a refusal: earlier sources still ingest),
   and either `confirmed_by` or `verified_by` satisfies `check`'s `evidence-accountability`.
Run: .venv/Scripts/python.exe -m unittest tests/aea/bmod-aea/test_aea_ingest_hardening_v22.py"""

import contextlib
import datetime as dt
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_handoff_ingest import IntakeMixin, element_on_disk, model_bytes, on_disk  # noqa: E402

aea_model = base.aea_model
merge_fields = aea_model.merge_fields
KYC = {"id": "cap-kyc", "type": "Business Capability", "name": "Identity Verification"}


def sensitive_model() -> dict:
    """The valid test model with cap-kyc stating `owner` and `trust_zone` at the top level and other facts under attributes."""
    model = base.valid_model()
    for el in model["strategy"]["elements"]:
        if el["id"] == "cap-kyc":
            el.update({"owner": "Group Operations", "trust_zone": "internal", "attributes": {"lifecycle": "active"}})
    return model


def dual_fields(repo: Path) -> list[tuple]:
    """(element id, key) for every element on disk that holds a key both at the top level and under `attributes`."""
    return sorted((e["id"], k) for d in on_disk(repo).values() for e in d.get("elements") or []
                  if isinstance(e.get("attributes"), dict) for k in e["attributes"] if k in e)


def relationship_on_disk(repo: Path, source: str, type_: str, target: str) -> dict | None:
    return next((r for d in on_disk(repo).values() for r in d.get("relationships") or []
                 if (r.get("source"), r.get("type"), r.get("target")) == (source, type_, target)), None)


class Case(IntakeMixin, unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    @contextlib.contextmanager
    def repository(self, model=None):
        with tempfile.TemporaryDirectory() as name:
            self.tmp = types.SimpleNamespace(name=name)
            self.repo = Path(name) / "architecture"
            self.repo.mkdir()
            self.write(model or sensitive_model())
            yield self.repo

    def plan(self, data) -> dict:
        pack, model, _ = aea_model.load(str(self.repo), None)
        return aea_model.plan_ingest(model, pack, data, "intake")


# ---------------------------------------------------------------- merge_fields, unit level


class MergeFieldsSingleHomeTest(unittest.TestCase):
    def test_attribute_updates_the_top_level_field_in_place(self):
        target = {"id": "x", "owner": "a", "attributes": {"lifecycle": "active"}}
        changes = merge_fields(target, {"attributes": {"owner": "b", "criticality": "high"}}, ("attributes",), single_home=True)
        self.assertEqual(target, {"id": "x", "owner": "b", "attributes": {"lifecycle": "active", "criticality": "high"}})
        self.assertEqual(changes, {"owner": {"from": "a", "to": "b"}, "attributes.criticality": {"from": None, "to": "high"}})

    def test_a_stale_attribute_beside_the_top_level_field_is_removed(self):
        target = {"id": "x", "trust_zone": "internal", "attributes": {"trust_zone": "dmz"}}
        changes = merge_fields(target, {"attributes": {"trust_zone": "restricted"}}, ("attributes",), single_home=True)
        self.assertEqual(target, {"id": "x", "trust_zone": "restricted"})
        self.assertEqual(changes, {"trust_zone": {"from": "internal", "to": "restricted"}, "attributes.trust_zone": {"from": "dmz", "to": None}})

    def test_equal_value_only_drops_the_stale_duplicate(self):
        target = {"id": "x", "owner": "a", "attributes": {"owner": "a"}}
        self.assertEqual(merge_fields(target, {"attributes": {"owner": "a"}}, ("attributes",), single_home=True),
                         {"attributes.owner": {"from": "a", "to": None}})
        self.assertEqual(target, {"id": "x", "owner": "a"})
        self.assertEqual(merge_fields(target, {"attributes": {"owner": "a"}}, ("attributes",), single_home=True), {})

    def test_setting_a_top_level_field_drops_a_stale_attribute(self):
        target = {"id": "x", "attributes": {"validation": "pending", "note": "n"}}
        changes = merge_fields(target, {"validation": "confirmed"}, ("validation",), single_home=True)
        self.assertEqual(target, {"id": "x", "validation": "confirmed", "attributes": {"note": "n"}})
        self.assertEqual(changes, {"validation": {"from": None, "to": "confirmed"}, "attributes.validation": {"from": "pending", "to": None}})

    def test_structural_keys_are_never_set_from_attributes(self):
        element = {"id": "x", "type": "Business Capability", "name": "X"}
        merge_fields(element, {"attributes": {"id": "y", "type": "Goal"}}, ("attributes",), single_home=True)
        self.assertEqual((element["id"], element["type"], element["attributes"]), ("x", "Business Capability", {"id": "y", "type": "Goal"}))
        rel = {"source": "a", "type": "serving", "target": "b", "label": "l"}
        merge_fields(rel, {"attributes": {"source": "z", "target": "z", "label": "z"}}, ("attributes",), single_home=True)
        self.assertEqual((rel["source"], rel["target"], rel["label"]), ("a", "b", "l"))
        self.assertEqual(rel["attributes"], {"source": "z", "target": "z", "label": "z"})

    def test_without_single_home_the_merge_is_as_before(self):
        target = {"id": "x", "code": "CAP-01", "attributes": {"code": "LEGACY"}}
        changes = merge_fields(target, {"code": "CAP-02", "attributes": {"code": "LEGACY-2"}}, ("code", "attributes"))
        self.assertEqual(target, {"id": "x", "code": "CAP-02", "attributes": {"code": "LEGACY-2"}})
        self.assertEqual(set(changes), {"code", "attributes.code"})


# ---------------------------------------------------------------- (a) and (b): ingest without drift; strict still refuses


class IngestDualFieldDriftTest(Case):
    SOURCE = {"source": "CMDB 2026", "elements": [{**KYC, "attributes": {"owner": "Retail Banking", "trust_zone": "restricted"}}]}

    def test_non_strict_updates_top_level_fields_in_place(self):
        with self.repository():
            result = self.ingest(self.SOURCE)
            self.assertTrue(result["ok"], result)
            self.assertTrue(result["check"]["ok"])
            self.assertEqual(sorted(c["field"] for c in result["contradictions"]), ["owner", "trust_zone"])
            (update,) = result["updated"]
            self.assertEqual(update["changes"], {"owner": {"from": "Group Operations", "to": "Retail Banking"},
                                                 "trust_zone": {"from": "internal", "to": "restricted"}})
            kyc = element_on_disk(self.repo, "cap-kyc")
            self.assertEqual((kyc["owner"], kyc["trust_zone"], kyc["attributes"]), ("Retail Banking", "restricted", {"lifecycle": "active"}))
            self.assertEqual(dual_fields(self.repo), [])

    def test_pre_existing_drift_on_the_merged_key_is_cleaned_up(self):
        model = sensitive_model()
        next(e for e in model["strategy"]["elements"] if e["id"] == "cap-kyc")["attributes"]["owner"] = "Stale Team"
        with self.repository(model):
            self.assertEqual(dual_fields(self.repo), [("cap-kyc", "owner")])
            result = self.ingest(self.SOURCE)
            self.assertIn("attributes.owner", result["updated"][0]["changes"])
            self.assertEqual(element_on_disk(self.repo, "cap-kyc")["owner"], "Retail Banking")
            self.assertEqual(dual_fields(self.repo), [])

    def test_a_new_element_keeps_one_home_per_fact(self):
        with self.repository():
            self.ingest({"elements": [{"type": "Business Capability", "name": "Fraud Screening", "validation": "pending",
                                       "attributes": {"validation": "confirmed", "owner": "Fraud Office"}}]})
            fraud = element_on_disk(self.repo, "cap-fraud-screening")
            self.assertEqual((fraud["validation"], fraud["attributes"]), ("pending", {"owner": "Fraud Office"}))
            self.assertEqual(dual_fields(self.repo), [])

    def test_strict_refuses_the_conflict_and_writes_nothing(self):
        with self.repository():
            before = model_bytes(self.repo)
            result = self.ingest(self.SOURCE, "--strict-contradictions", code=1)
            self.assertFalse(result["ok"])
            self.assertIn("contradicts the model on 2 high-signal fact", result["reason"])
            self.assertEqual(model_bytes(self.repo), before)
            self.assertFalse((self.repo / "history").exists())
            self.assertEqual(dual_fields(self.repo), [])

    def test_strict_without_conflict_writes_without_drift(self):
        with self.repository():
            result = self.ingest({"elements": [{**KYC, "attributes": {"owner": "group operations", "data_classification": "internal"}}]},
                                 "--strict-contradictions")
            self.assertTrue(result["ok"], result)
            kyc = element_on_disk(self.repo, "cap-kyc")
            self.assertEqual((kyc["owner"], kyc["attributes"]["data_classification"]), ("group operations", "internal"))
            self.assertEqual(dual_fields(self.repo), [])


# ---------------------------------------------------------------- (c), (d), (e): confirmed_by


class ConfirmedByTest(Case):
    def test_constants_carry_confirmed_by(self):
        self.assertIn("confirmed_by", aea_model.INTAKE_EVIDENCE_KEYS)
        self.assertIn("confirmed_by", aea_model.INTAKE_RELATIONSHIP_EVIDENCE_KEYS)
        for keys in (aea_model.INTAKE_ELEMENT_KEYS, aea_model.INTAKE_RELATIONSHIP_KEYS, aea_model.INTAKE_CSV_COLUMNS):
            self.assertIn("confirmed_by", keys)

    def confirmed_source(self) -> dict:
        return {"source": "Workshop 2026-11", "elements": [
                    {**KYC, "evidence": "verified", "validation": "confirmed", "evidence_as_of": "2026-11-02", "confirmed_by": "Head of Onboarding"},
                    {"type": "Business Capability", "name": "Fraud Screening", "evidence": "assumed", "validation": "confirmed",
                     "confirmed_by": "Chief Risk Officer"}],
                "relationships": [{"from": "cap-kyc", "type": "serving", "to": "vs-acquire-apply", "evidence": "verified",
                                   "evidence_as_of": "2026-11-02", "confirmed_by": "Platform Lead"}]}

    def assert_persisted(self, result):
        self.assertTrue(result["ok"], result)
        self.assertNotIn("warnings", result)
        kyc = element_on_disk(self.repo, "cap-kyc")
        self.assertEqual({k: kyc.get(k) for k in ("evidence", "validation", "evidence_as_of", "confirmed_by")},
                         {"evidence": "verified", "validation": "confirmed", "evidence_as_of": dt.date(2026, 11, 2), "confirmed_by": "Head of Onboarding"})
        self.assertEqual(element_on_disk(self.repo, "cap-fraud-screening")["confirmed_by"], "Chief Risk Officer")
        rel = relationship_on_disk(self.repo, "cap-kyc", "serving", "vs-acquire-apply")
        self.assertEqual((rel["evidence"], rel["confirmed_by"]), ("verified", "Platform Lead"))
        code, check = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, check)
        self.assertFalse([f for f in check["findings"] if f["rule"] == "evidence-accountability"])  # confirmed_by names the confirmer

    def test_json_source_persists_confirmed_by(self):
        with self.repository():
            self.assert_persisted(self.ingest(self.confirmed_source()))

    def test_yaml_source_persists_confirmed_by(self):
        with self.repository():
            self.assert_persisted(self.ingest(self.confirmed_source(), name="intake.yaml"))

    def test_csv_source_persists_confirmed_by(self):
        csv = ("record,id,type,name,evidence,validation,evidence_as_of,confirmed_by,from,relationship,to\n"
               "element,cap-kyc,Business Capability,Identity Verification,verified,confirmed,2026-11-02,Head of Onboarding,,,\n"
               "element,,Business Capability,Fraud Screening,assumed,confirmed,,Chief Risk Officer,,,\n"
               "relationship,,,,verified,,2026-11-02,Platform Lead,cap-kyc,serving,vs-acquire-apply\n")
        with self.repository():
            self.assert_persisted(self.ingest(csv, name="intake.csv"))

    def test_confirmed_without_confirmed_by_is_a_warning_not_a_refusal(self):
        with self.repository():
            plan = self.plan({"elements": [{**KYC, "validation": "confirmed"}, {"type": "Goal", "name": "Faster Onboarding", "validation": "confirmed"},
                                           {"type": "Goal", "name": "Lower Fraud", "validation": "pending"}]})
            self.assertEqual(len(plan["warnings"]), 2)
            self.assertIn("cap-kyc is `validation: confirmed` but names no `confirmed_by`", plan["warnings"][0])
            self.assertIn("goal-faster-onboarding", plan["warnings"][1])
            result = self.ingest({"elements": [{**KYC, "validation": "confirmed"}]})
            self.assertTrue(result["ok"], result)
            (warning,) = result["warnings"]
            self.assertIn("elements[0]: cap-kyc is `validation: confirmed` but names no `confirmed_by`", warning)
            self.assertEqual(element_on_disk(self.repo, "cap-kyc")["validation"], "confirmed")

    def test_a_confirmer_already_in_the_model_silences_the_warning(self):
        model = sensitive_model()
        next(e for e in model["strategy"]["elements"] if e["id"] == "cap-kyc")["verified_by"] = "Chief Architect"
        with self.repository(model):
            self.assertEqual(self.plan({"elements": [{**KYC, "validation": "confirmed"}]})["warnings"], [])

    def test_strict_refusal_still_reports_the_warning(self):
        with self.repository():
            result = self.ingest({"elements": [{**KYC, "validation": "confirmed", "attributes": {"owner": "Retail"}}]},
                                 "--strict-contradictions", code=1)
            self.assertEqual(len(result["warnings"]), 1)

    def test_invalid_confirmed_by_is_rejected(self):
        with self.repository():
            for bad in ("   ", "", 7, ["Jo"], True):
                with self.subTest(bad=bad):
                    with self.assertRaises(aea_model.IntakeError) as caught:
                        self.plan({"elements": [{**KYC, "validation": "confirmed", "confirmed_by": bad}]})
                    self.assertIn("`confirmed_by` is", "\n".join(caught.exception.problems))
            with self.assertRaises(aea_model.IntakeError) as caught:
                self.plan({"relationships": [{"from": "cap-kyc", "type": "serving", "to": "vs-acquire-apply", "confirmed_by": 3}]})
            self.assertIn("`confirmed_by` is 3", "\n".join(caught.exception.problems))
            before = model_bytes(self.repo)
            problems = self.refused({"elements": [{**KYC, "confirmed_by": " "}]})
            self.assertTrue(any("`confirmed_by` is ' '" in p for p in problems), problems)
            self.assertEqual(model_bytes(self.repo), before)

    def test_model_check_validates_confirmed_by(self):
        model = sensitive_model()
        next(e for e in model["strategy"]["elements"] if e["id"] == "cap-kyc").update({"validation": "confirmed", "confirmed_by": " "})
        with self.repository(model):
            _, check = self.run_cli("check", "--repository", str(self.repo))
            rules = {(f["rule"], f["severity"]) for f in check["findings"] if f.get("element") == "cap-kyc"}
            self.assertIn(("schema", "error"), rules)
            self.assertIn(("evidence-accountability", "warning"), rules)


if __name__ == "__main__":
    unittest.main()

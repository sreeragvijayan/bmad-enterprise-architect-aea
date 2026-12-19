# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.7.0 slice 3: evidence-aware structured intake and contradiction detection.

`aea_contradictions.py` names the disagreements between an intake source and the model on high-signal facts (element
owner, lifecycle, trust zone, criticality, data classification, PII, sunset date, TIME quadrant, read at the top level or
under `attributes`; relationship basis, access, evidence and shared attributes). `plan_ingest` always lists them in
`contradictions`; `ingest` reports them and, with `--strict-contradictions` (`apply_intake(fail_on_contradictions=True)`),
refuses to write. Intake elements and relationships may carry `evidence`, `evidence_as_of` (and, for elements,
`validation`), written into the model, and `source_excerpt` / `extraction_confidence`, reported only.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import contextlib
import datetime as dt
import re
import sys
import tempfile
import tomllib
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_handoff_ingest import IntakeMixin, element_on_disk, model_bytes  # noqa: E402

aea_model = base.aea_model
aea_contradictions = aea_model.aea_contradictions
aea_ingest = aea_model.aea_ingest
SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_contradictions.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
PUBLIC = (
    "HIGH_SIGNAL_ELEMENT_FIELDS", "RELATIONSHIP_COMPARED_FIELDS", "INTAKE_EVIDENCE_KEYS", "INTAKE_PROVENANCE_KEYS", "CONTRADICTION_KINDS",
    "provenance_problems", "provenance_of", "detect_element_contradictions", "detect_relationship_contradictions", "contradiction_key",
    "sort_contradictions", "contradiction_subject", "summarize_contradictions", "contradictions_markdown",
)
detect_element = aea_contradictions.detect_element_contradictions
detect_relationship = aea_contradictions.detect_relationship_contradictions


def governed_model() -> dict:
    """The valid test model with high-signal facts on cap-kyc (top level and attributes) and a basis on one relationship."""
    model = base.valid_model()
    for el in model["strategy"]["elements"]:
        if el["id"] == "cap-kyc":
            el["owner"] = "Group Operations"
            el["attributes"] = {"lifecycle": "active", "criticality": "high", "trust_zone": "internal"}
    for rel in model["strategy"]["relationships"]:
        if (rel["source"], rel["type"], rel["target"]) == ("cap-onboarding", "composition", "cap-kyc"):
            rel["basis"] = "stated"
            rel["attributes"] = {"evidence_ref": "workshop-1"}
    return model


KYC = {"id": "cap-kyc", "type": "Business Capability", "name": "Identity Verification"}


class FacadeAndPackagingTest(unittest.TestCase):
    def test_public_names_are_re_exported_by_identity(self):
        for name in PUBLIC:
            self.assertIs(getattr(aea_model, name), getattr(aea_contradictions, name), name)
        self.assertIs(aea_model.detect_element_contradictions, aea_contradictions.detect_element_contradictions)
        self.assertIs(aea_model.detect_relationship_contradictions, aea_contradictions.detect_relationship_contradictions)
        self.assertIs(aea_model.summarize_contradictions, aea_contradictions.summarize_contradictions)
        self.assertIs(aea_model.aea_contradictions, sys.modules["aea_contradictions"])
        self.assertIs(aea_ingest.core.detect_element_contradictions, aea_contradictions.detect_element_contradictions)

    def test_every_public_name_of_the_module_is_re_exported(self):
        own = {n for n, v in vars(aea_contradictions).items() if not n.startswith("_") and callable(v)
               and getattr(v, "__module__", None) == "aea_contradictions"}
        self.assertEqual(own - set(PUBLIC), {"is_empty", "plain", "normalize", "effective_value"})

    def test_high_signal_fields(self):
        self.assertEqual(set(aea_model.HIGH_SIGNAL_ELEMENT_FIELDS),
                         {"owner", "lifecycle", "trust_zone", "criticality", "data_classification", "pii", "sunset_date", "time_quadrant"})

    def test_module_is_pure_lf_and_shipped(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_\w+", source, re.MULTILINE))
        raw = SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(150 <= raw.count(b"\n") <= 350, raw.count(b"\n"))
        for path in (Path(aea_ingest.__file__), Path(aea_model.__file__), BMOD_TOML, Path(__file__)):
            self.assertNotIn(b"\r", path.read_bytes(), path)
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_contradictions.py", bmod["scripts"])
        self.assertEqual(bmod["version"], "3.0.1")


class ElementContradictionTest(unittest.TestCase):
    def test_top_level_owner_against_incoming_attribute_owner(self):
        existing = {"id": "cap-kyc", "name": "Identity Verification", "owner": "Group Operations", "source": "vision 2.1"}
        found = detect_element(existing, {"attributes": {"owner": "Retail Banking"}}, source_label="Inventory 2026")
        self.assertEqual(found, [{"kind": "attribute_conflict", "element_id": "cap-kyc", "element_name": "Identity Verification",
                                  "field": "owner", "existing_value": "Group Operations", "incoming_value": "Retail Banking",
                                  "existing_field": "owner", "incoming_field": "attributes.owner", "existing_source": "vision 2.1",
                                  "incoming_source": "Inventory 2026"}])

    def test_every_drifting_high_signal_field_sorted(self):
        existing = {"id": "x", "name": "X", "owner": "a", "trust_zone": "internal",
                    "attributes": {"lifecycle": "active", "criticality": "high", "pii": False}}
        incoming = {"attributes": {"pii": True, "trust_zone": "dmz", "owner": "b", "criticality": "low", "lifecycle": "retiring"}}
        found = detect_element(existing, incoming)
        self.assertEqual([c["field"] for c in found], ["criticality", "lifecycle", "owner", "pii", "trust_zone"])
        self.assertEqual(detect_element(existing, dict(reversed(list(incoming.items())))), found)

    def test_no_false_positive_when_silent_or_equal(self):
        existing = {"id": "x", "owner": "Group Operations", "attributes": {"pii": True, "lifecycle": "Active"}}
        self.assertEqual(detect_element(existing, {"attributes": {"owner": " group  operations ", "pii": "true", "lifecycle": "active"}}), [])
        self.assertEqual(detect_element({"id": "x"}, {"attributes": {"owner": "b", "trust_zone": "dmz"}}), [])
        self.assertEqual(detect_element({"id": "x", "owner": ""}, {"attributes": {"owner": "b"}}), [])
        self.assertEqual(detect_element(existing, {"attributes": {"owner": None, "description": "other"}}), [])
        self.assertEqual(detect_element({"id": "x", "attributes": {"note": "a"}}, {"attributes": {"note": "b"}}), [])  # not high-signal

    def test_incoming_source_and_provenance_are_carried(self):
        found = detect_element({"id": "x", "owner": "a"}, {"owner": "b", "source": "CMDB export", "source_excerpt": "  Owner: b ",
                                                           "extraction_confidence": 0.7}, source_label="fallback")
        self.assertEqual((found[0]["incoming_source"], found[0]["incoming_excerpt"], found[0]["extraction_confidence"]),
                         ("CMDB export", "Owner: b", 0.7))
        self.assertIsNone(found[0]["existing_source"])

    def test_dates_are_reported_as_text(self):
        found = detect_element({"id": "x", "sunset_date": dt.date(2027, 1, 1)}, {"attributes": {"sunset_date": "2028-01-01"}})
        self.assertEqual((found[0]["existing_value"], found[0]["incoming_value"]), ("2027-01-01", "2028-01-01"))
        self.assertEqual(detect_element({"id": "x", "sunset_date": dt.date(2027, 1, 1)}, {"attributes": {"sunset_date": "2027-01-01"}}), [])


class RelationshipContradictionTest(unittest.TestCase):
    EXISTING = {"source": "app-a", "type": "access", "target": "data-b", "basis": "stated", "access": "read",
                "attributes": {"data_classification": "internal", "only_here": 1}}

    def test_basis_access_and_shared_attributes(self):
        incoming = {"source": "app-a", "type": "access", "target": "data-b", "basis": "inferred", "access": "write",
                    "attributes": {"data_classification": "restricted", "new_key": 2}, "source_excerpt": "writes B"}
        found = detect_relationship(self.EXISTING, incoming, source_label="Interview")
        self.assertEqual([c["field"] for c in found], ["access", "attributes.data_classification", "basis"])
        self.assertEqual(found[0], {"kind": "relationship_conflict", "source": "app-a", "type": "access", "target": "data-b", "label": None,
                                    "field": "access", "existing_value": "read", "incoming_value": "write", "incoming_source": "Interview",
                                    "incoming_excerpt": "writes B"})

    def test_no_conflict_when_silent_equal_or_another_relationship(self):
        self.assertEqual(detect_relationship(self.EXISTING, {"source": "app-a", "type": "access", "target": "data-b", "basis": "Stated"}), [])
        self.assertEqual(detect_relationship(self.EXISTING, {"source": "app-a", "type": "access", "target": "data-b"}), [])
        self.assertEqual(detect_relationship(self.EXISTING, {"source": "app-a", "type": "access", "target": "data-c", "basis": "assumed"}), [])
        self.assertEqual(detect_relationship({**self.EXISTING, "label": "x"}, {**self.EXISTING, "basis": "assumed"}), [])

    def test_summary_and_markdown_are_deterministic(self):
        items = (detect_relationship(self.EXISTING, {**self.EXISTING, "basis": "assumed"})
                 + detect_element({"id": "z", "owner": "a"}, {"owner": "b"}) + detect_element({"id": "a", "pii": True}, {"pii": False}))
        summary = aea_model.summarize_contradictions(items)
        self.assertEqual(summary, aea_model.summarize_contradictions(list(reversed(items + items))))
        self.assertEqual((summary["count"], summary["by_kind"]), (3, {"attribute_conflict": 2, "relationship_conflict": 1}))
        self.assertEqual([c.get("element_id") or c["source"] for c in summary["items"]], ["a", "z", "app-a"])
        self.assertIn("| relationship_conflict | app-a -[access]-> data-b | basis | stated | assumed |", aea_model.contradictions_markdown(items))
        self.assertEqual(aea_model.contradictions_markdown([]), "No contradictions with the model.\n")
        self.assertEqual(aea_model.summarize_contradictions([]), {"count": 0, "by_kind": {"attribute_conflict": 0, "relationship_conflict": 0}, "items": []})

    def test_provenance_problems(self):
        self.assertEqual(aea_model.provenance_problems({"source_excerpt": "x", "extraction_confidence": 0.5}), [])
        self.assertEqual(aea_model.provenance_problems({"extraction_confidence": "high"}), [])
        self.assertEqual(len(aea_model.provenance_problems({"source_excerpt": " ", "extraction_confidence": 1.5})), 2)
        self.assertEqual(len(aea_model.provenance_problems({"extraction_confidence": True})), 1)


class IntakeCase(IntakeMixin, unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    @contextlib.contextmanager
    def repository(self, model=None):
        with tempfile.TemporaryDirectory() as name:
            self.tmp = types.SimpleNamespace(name=name)
            self.repo = Path(name) / "architecture"
            self.repo.mkdir()
            self.write(model or governed_model())
            yield self.repo

    def plan(self, data) -> dict:
        pack, model, _ = aea_model.load(str(self.repo), None)
        return aea_model.plan_ingest(model, pack, data, "intake")


class PlanContradictionTest(IntakeCase):
    def test_benign_update_has_an_empty_contradictions_list(self):
        with self.repository():
            plan = self.plan({"elements": [{**KYC, "description": "Verify who the customer is."}]})
            self.assertEqual(plan["contradictions"], [])
            self.assertEqual(plan["updated"][0]["changes"], {"description": {"from": None, "to": "Verify who the customer is."}})

    def test_a_backward_compatible_model_plans_as_before(self):
        with self.repository(base.valid_model()):
            plan = self.plan({"elements": [{**KYC, "attributes": {"owner": "Retail Banking"}}],
                              "relationships": [{"from": "cap-onboarding", "type": "composition", "to": "cap-kyc", "basis": "inferred"}]})
            self.assertEqual(plan["contradictions"], [])
            self.assertEqual(plan["relationships_skipped"][0]["reason"], "already in the model or listed twice")

    def test_element_drift_is_listed(self):
        with self.repository():
            plan = self.plan({"source": "CMDB 2026", "elements": [{**KYC, "attributes": {"owner": "Retail Banking", "trust_zone": "internal",
                                                                                      "criticality": "low"}, "source_excerpt": "KYC: Retail"}]})
            self.assertEqual([(c["field"], c["existing_field"], c["existing_value"], c["incoming_value"]) for c in plan["contradictions"]],
                             [("criticality", "attributes.criticality", "high", "low"), ("owner", "owner", "Group Operations", "Retail Banking")])
            self.assertEqual({c["incoming_source"] for c in plan["contradictions"]}, {"CMDB 2026"})
            self.assertEqual({c["incoming_excerpt"] for c in plan["contradictions"]}, {"KYC: Retail"})
            self.assertEqual(plan["updated"][0]["provenance"], {"incoming_excerpt": "KYC: Retail"})

    def test_relationship_basis_is_surfaced_not_dropped(self):
        with self.repository():
            plan = self.plan({"relationships": [{"from": "cap-onboarding", "type": "composition", "to": "cap-kyc", "basis": "assumed",
                                                 "attributes": {"evidence_ref": "workshop-2"}, "extraction_confidence": "medium"}]})
            self.assertEqual(len(plan["relationships_skipped"]), 1)
            self.assertEqual([(c["kind"], c["field"], c["existing_value"], c["incoming_value"]) for c in plan["contradictions"]],
                             [("relationship_conflict", "attributes.evidence_ref", "workshop-1", "workshop-2"),
                              ("relationship_conflict", "basis", "stated", "assumed")])
            self.assertEqual(plan["contradictions"][0]["extraction_confidence"], "medium")
            self.assertEqual(plan["contradictions"][0]["source"], "cap-onboarding")

    def test_evidence_fields_are_accepted_and_written_provenance_is_not(self):
        with self.repository():
            plan = self.plan({"elements": [{"type": "Business Capability", "name": "Fraud Screening", "evidence": "verified",
                                            "evidence_as_of": "2026-03-31", "validation": "pending", "source_excerpt": "fraud screening",
                                            "extraction_confidence": 0.9}],
                              "relationships": [{"from": "cap-onboarding", "type": "composition", "to": "Fraud Screening",
                                                 "evidence": "inferred", "evidence_as_of": "2026-04-01", "source_excerpt": "x"}]})
            added = next(e for e in plan["files"]["strategy"]["elements"] if e["id"] == "cap-fraud-screening")
            self.assertEqual((added["evidence"], added["evidence_as_of"], added["validation"]), ("verified", dt.date(2026, 3, 31), "pending"))
            self.assertNotIn("source_excerpt", added)
            self.assertNotIn("extraction_confidence", added)
            self.assertEqual(plan["added"][0]["provenance"], {"incoming_excerpt": "fraud screening", "extraction_confidence": 0.9})
            rel = next(r for r in plan["files"]["strategy"]["relationships"] if r["target"] == "cap-fraud-screening")
            self.assertEqual((rel["evidence"], rel["evidence_as_of"]), ("inferred", dt.date(2026, 4, 1)))
            self.assertNotIn("source_excerpt", rel)

    def test_invalid_evidence_and_provenance_are_problems(self):
        with self.repository():
            with self.assertRaises(aea_model.IntakeError) as caught:
                self.plan({"elements": [{"type": "Business Capability", "name": "Fraud", "evidence": "rumour", "evidence_as_of": "2026-02-30",
                                         "extraction_confidence": 7}],
                           "relationships": [{"from": "cap-onboarding", "type": "composition", "to": "cap-kyc", "validation": "pending"}]})
            text = "\n".join(caught.exception.problems)
            for phrase in ("`evidence` is 'rumour'", "`evidence_as_of` is '2026-02-30'", "`extraction_confidence` is 7",
                           "key 'validation' is not a relationship key"):
                self.assertIn(phrase, text)


class ApplyContradictionTest(IntakeCase):
    CONFLICT = {"source": "CMDB 2026", "elements": [{**KYC, "attributes": {"owner": "Retail Banking"}, "evidence": "verified",
                                                     "evidence_as_of": "2026-03-31"}]}

    def test_default_reports_and_merges_into_the_top_level_field(self):
        with self.repository():
            result = self.ingest(self.CONFLICT)
            self.assertTrue(result["ok"])
            self.assertTrue(result["check"]["ok"])
            self.assertEqual(result["summary"]["contradictions"], 1)
            self.assertEqual(result["contradictions"][0]["field"], "owner")
            self.assertEqual(result["contradictions_summary"], {"count": 1, "by_kind": {"attribute_conflict": 1, "relationship_conflict": 0}})
            kyc = element_on_disk(self.repo, "cap-kyc")
            # Stage 2.2: the model's top-level `owner` is updated in place, not shadowed by a duplicate `attributes.owner`
            self.assertEqual((kyc["owner"], kyc["evidence"], kyc["evidence_as_of"]), ("Retail Banking", "verified", dt.date(2026, 3, 31)))
            self.assertNotIn("owner", kyc.get("attributes") or {})

    def test_strict_refuses_and_writes_nothing(self):
        with self.repository():
            before = model_bytes(self.repo)
            result = self.ingest(self.CONFLICT, "--strict-contradictions", code=1)
            self.assertFalse(result["ok"])
            self.assertIn("contradicts the model on 1 high-signal fact", result["reason"])
            self.assertEqual(result["contradictions"][0]["incoming_value"], "Retail Banking")
            self.assertEqual(model_bytes(self.repo), before)
            self.assertFalse((self.repo / "history").exists())

    def test_strict_without_contradictions_writes(self):
        with self.repository():
            result = self.ingest({"elements": [{**KYC, "description": "Verify who the customer is.", "attributes": {"owner": "group operations"}}]},
                                 "--strict-contradictions")
            self.assertTrue(result["ok"])
            self.assertEqual(result["contradictions"], [])
            self.assertNotIn("contradictions_summary", result)
            self.assertEqual(element_on_disk(self.repo, "cap-kyc")["description"], "Verify who the customer is.")

    def test_apply_intake_parameter_defaults_to_backward_compatible(self):
        with self.repository():
            pack, model, _ = aea_model.load(str(self.repo), None)
            plan = aea_model.plan_ingest(model, pack, self.CONFLICT, "intake")
            with contextlib.redirect_stdout(None):
                self.assertEqual(aea_model.apply_intake(self.repo, pack, model, plan, True, "pre-ingest", {"ok": True}), 0)
                self.assertEqual(aea_model.apply_intake(self.repo, pack, model, plan, True, "pre-ingest", {"ok": True}, fail_on_contradictions=True), 1)
            kyc = element_on_disk(self.repo, "cap-kyc")
            self.assertEqual(kyc["owner"], "Group Operations")
            self.assertNotEqual((kyc.get("attributes") or {}).get("owner"), "Retail Banking")


if __name__ == "__main__":
    unittest.main()

# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.1.0 slice 1: the evidence and provenance model (aea_evidence.py, re-exported by aea_model.py): the five
optional fields on elements and relationships (`evidence`, `validation`, `evidence_as_of`, `verified_by`,
`verified_date`), manifest.yaml `max_evidence_age_days`, the deterministic `check` findings, the Gate `ef` evidence item,
and the lossless ArchiMate® 3.2 exchange round trip of all five fields.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_evidence_v21.py"""

import copy
import datetime as dt
import importlib.util
import sys
import tempfile
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_model_phase_ef import phase_ef_model  # noqa: E402

aea_model = base.aea_model
EVIDENCE_SCRIPT = base.SCRIPT.with_name("aea_evidence.py")
BMOD_TOML = base.SCRIPT.parent.parent / "bmod.toml"
TODAY = dt.date(2026, 12, 14)
RE_EXPORTS = ("EVIDENCE_VALUES", "VALIDATION_VALUES", "EVIDENCE_FIELDS", "DEFAULT_MAX_EVIDENCE_AGE_DAYS", "validate_evidence", "evaluate_evidence_gate")


def evidence_module():
    return sys.modules["aea_evidence"]


def model_of(elements=None, relationships=None, manifest=None):
    """A minimal in-memory model: what validate_evidence and evaluate_evidence_gate read."""
    elements = {e["id"]: {"_file": "model/business.yaml", **e} for e in (elements or [])}
    relationships = [{"_file": "model/business.yaml", **r} for r in (relationships or [])]
    return SimpleNamespace(elements=elements, relationships=relationships, manifest=manifest, full=None)


def el(eid="cap-a", **fields):
    return {"id": eid, "type": "Business Capability", "name": eid, "source": "vision 1", **fields}


def rel(**fields):
    return {"source": "cap-a", "type": "serving", "target": "cap-b", **fields}


def ago(days: int) -> str:
    return (TODAY - dt.timedelta(days=days)).isoformat()


def rules(findings, severity=None):
    return [(f["severity"], f["rule"]) for f in findings if severity is None or f["severity"] == severity]


def evidenced_model() -> dict:
    """The valid model with all five fields on an element and a relationship in two layers, plus manifest defaults."""
    model = base.valid_model()
    model["strategy"]["elements"][0].update({"evidence": "verified", "validation": "confirmed", "evidence_as_of": dt.date(2026, 6, 1),
                                             "verified_by": "Head of Onboarding", "verified_date": dt.date(2026, 6, 3)})
    model["strategy"]["elements"][1].update({"evidence": "inferred", "validation": "pending", "evidence_as_of": "2026-05-01"})
    model["strategy"]["relationships"][0].update({"evidence": "assumed", "validation": "confirmed", "evidence_as_of": dt.date(2026, 4, 1),
                                                  "verified_by": "Chief Architect", "verified_date": dt.date(2026, 4, 2)})
    model["business"]["relationships"][0].update({"evidence": "verified", "validation": "pending", "verified_by": "Retail COO",
                                                  "verified_date": "2026-07-07", "evidence_as_of": "2026-07-01"})
    return model


class ModuleTest(unittest.TestCase):
    def test_module_loads_on_its_own_and_never_imports_aea_model(self):
        spec = importlib.util.spec_from_file_location("aea_evidence_standalone", EVIDENCE_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIsNone(module.core)  # nothing bound until aea_model calls bind()
        self.assertNotRegex(EVIDENCE_SCRIPT.read_text(encoding="utf-8"), r"(?m)^\s*(?:import|from)\s+aea_model\b")
        self.assertEqual(module.validate_evidence(model_of([el(evidence="nope")]), today=TODAY)[0]["rule"], "schema")  # pure, works unbound

    def test_constants(self):
        ev = evidence_module()
        self.assertEqual(ev.EVIDENCE_VALUES, ("verified", "inferred", "assumed", "unknown"))
        self.assertEqual(ev.VALIDATION_VALUES, ("pending", "confirmed", "rejected", "expired"))
        self.assertEqual(ev.EVIDENCE_FIELDS, ("evidence", "validation", "evidence_as_of", "verified_by", "verified_date"))
        self.assertEqual(ev.DEFAULT_MAX_EVIDENCE_AGE_DAYS, 365)

    def test_aea_model_re_exports_the_public_names(self):
        ev = evidence_module()
        self.assertEqual(Path(ev.__file__), EVIDENCE_SCRIPT)
        for name in RE_EXPORTS:
            self.assertIs(getattr(aea_model, name), getattr(ev, name), name)
        self.assertIs(aea_model.validate_evidence, ev.validate_evidence)
        self.assertIs(aea_model.evaluate_evidence_gate, ev.evaluate_evidence_gate)
        self.assertEqual(ev.core.finding, aea_model.finding)  # bound to the live aea_model namespace

    def test_bmod_toml_ships_the_module_at_the_module_version(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_evidence.py", bmod["scripts"])
        self.assertEqual(bmod["version"], base.MODULE_VERSION)

    def test_schema_documents_the_fields(self):
        text = base.SCRIPT.with_name("model-schema.yaml").read_text(encoding="utf-8")
        for key in aea_model.EVIDENCE_FIELDS + ("max_evidence_age_days",):
            self.assertIn(key, text)


class BackwardCompatibilityTest(unittest.TestCase):
    def test_no_fields_no_findings_and_not_applicable(self):
        model = model_of([el("cap-a"), el("cap-b")], [rel()])
        self.assertEqual(aea_model.validate_evidence(model, today=TODAY), [])
        result = aea_model.evaluate_evidence_gate(model, today=TODAY)
        self.assertEqual(result["status"], "not_applicable")
        self.assertEqual(result["counts"]["evidenced"], 0)

    def test_null_values_count_as_absent(self):
        model = model_of([el(evidence=None, validation=None, verified_by=None)])
        self.assertEqual(aea_model.validate_evidence(model, today=TODAY), [])
        self.assertEqual(aea_model.evaluate_evidence_gate(model, today=TODAY)["status"], "not_applicable")


class RuleTest(unittest.TestCase):
    """Each deterministic rule, on an element and on a relationship."""

    def both(self, **fields):
        """Findings for `fields` on an element, and on a relationship."""
        on_el = aea_model.validate_evidence(model_of([el(**fields)]), today=TODAY)
        on_rel = aea_model.validate_evidence(model_of([el("cap-a"), el("cap-b")], [rel(**fields)]), today=TODAY)
        return on_el, on_rel

    def assert_both(self, expected, **fields):
        on_el, on_rel = self.both(**fields)
        self.assertEqual(rules(on_el), expected, on_el)
        self.assertEqual(rules(on_rel), expected, on_rel)
        for f in on_el:
            self.assertEqual(f["element"], "cap-a")
        for f in on_rel:
            self.assertEqual(f["relationship"], "cap-a -[serving]-> cap-b")
        return on_el, on_rel

    def test_valid_fields_raise_nothing(self):
        self.assert_both([], evidence="verified", validation="confirmed", evidence_as_of=ago(10), verified_by="Jo", verified_date=dt.date(2026, 12, 1))

    def test_invalid_enums(self):
        self.assert_both([("error", "schema")], evidence="certain")
        self.assert_both([("error", "schema")], validation="approved")
        self.assert_both([("error", "schema"), ("error", "schema")], evidence="Verified", validation="CONFIRMED", verified_by="Jo")

    def test_invalid_dates(self):
        for bad in ("2026-02-30", "yesterday", "2026-2-3", "20260101", 20260101, "2026-13-01"):
            for key in ("evidence_as_of", "verified_date"):
                with self.subTest(key=key, value=bad):
                    on_el, _ = self.assert_both([("error", "schema")], **{key: bad})
                    self.assertIn(key, on_el[0]["message"])
        self.assert_both([("error", "schema")], verified_date=dt.datetime(2026, 1, 1, 9, 0))  # a timestamp is not a date
        self.assert_both([], verified_date="2024-02-29", evidence_as_of=dt.date(2026, 1, 31), evidence="assumed")  # leap day is real

    def test_verified_by_must_be_non_empty_text(self):
        for bad in ("", "   ", 42, ["Jo"]):
            with self.subTest(value=bad):
                self.assert_both([("error", "schema")], verified_by=bad)

    def test_confirmed_without_verified_by(self):
        on_el, _ = self.assert_both([("warning", "evidence-accountability")], evidence="verified", validation="confirmed")
        self.assertIn("verified_by", on_el[0]["message"])
        self.assert_both([], evidence="verified", validation="confirmed", verified_by="Jo")

    def test_verified_but_rejected_is_a_hard_contradiction(self):
        self.assert_both([("error", "evidence-contradiction")], evidence="verified", validation="rejected")

    def test_unknown_but_confirmed_is_a_soft_contradiction(self):
        self.assert_both([("warning", "evidence-contradiction")], evidence="unknown", validation="confirmed", verified_by="Jo")

    def test_staleness_boundary_default(self):
        self.assert_both([], evidence="verified", evidence_as_of=ago(365))
        on_el, _ = self.assert_both([("warning", "evidence-stale")], evidence="verified", evidence_as_of=ago(366))
        self.assertIn("366 days", on_el[0]["message"])
        self.assert_both([("warning", "evidence-stale")], evidence_as_of=dt.date.fromisoformat(ago(400)))  # a YAML-parsed date

    def test_staleness_with_custom_manifest_age(self):
        manifest = {"max_evidence_age_days": 30}
        model = model_of([el("cap-a", evidence_as_of=ago(30)), el("cap-b", evidence_as_of=ago(31))], manifest=manifest)
        found = aea_model.validate_evidence(model, today=TODAY)
        self.assertEqual([(f["element"], f["rule"]) for f in found], [("cap-b", "evidence-stale")])
        # an explicit manifest argument wins over the model's
        found = aea_model.validate_evidence(model, manifest={"max_evidence_age_days": 10}, today=TODAY)
        self.assertEqual([f["element"] for f in found], ["cap-a", "cap-b"])

    def test_invalid_manifest_age_is_a_schema_error_and_falls_back(self):
        for bad in (0, -5, "90", 1.5, True):
            with self.subTest(value=bad):
                model = model_of([el(evidence_as_of=ago(366))], manifest={"max_evidence_age_days": bad})
                found = aea_model.validate_evidence(model, today=TODAY)
                self.assertEqual(rules(found), [("error", "schema"), ("warning", "evidence-stale")])
                self.assertEqual(found[0]["file"], "manifest.yaml")
                self.assertIn("max_evidence_age_days", found[0]["message"])
                self.assertEqual(aea_model.evaluate_evidence_gate(model, today=TODAY)["max_evidence_age_days"], 365)

    def test_today_defaults_to_the_system_date_and_accepts_text(self):
        old = (dt.date.today() - dt.timedelta(days=400)).isoformat()
        self.assertEqual(rules(aea_model.validate_evidence(model_of([el(evidence_as_of=old)]))), [("warning", "evidence-stale")])
        self.assertEqual(rules(aea_model.validate_evidence(model_of([el(evidence_as_of=ago(366))]), today=TODAY.isoformat())), [("warning", "evidence-stale")])

    def test_source_is_preserved_alongside_confirmed(self):
        element = el(source="Interview, Head of Ops, 2026-03", evidence="verified", validation="confirmed", verified_by="Jo")
        model = model_of([element])
        before = copy.deepcopy(model.elements)
        self.assertEqual(aea_model.validate_evidence(model, today=TODAY), [])
        aea_model.evaluate_evidence_gate(model, today=TODAY)
        self.assertEqual(model.elements, before)  # pure: nothing read is changed
        self.assertEqual(model.elements["cap-a"]["source"], "Interview, Head of Ops, 2026-03")

    def test_findings_are_sorted_deterministically(self):
        elements = [el("cap-z", evidence="verified", validation="rejected"), el("cap-b", evidence="bogus", validation="confirmed"),
                    el("cap-m", evidence_as_of=ago(999))]
        rels = [rel(source="cap-z", target="cap-b", evidence="unknown", validation="confirmed"), rel(source="cap-b", target="cap-m", validation="rejected", evidence="verified")]
        found = aea_model.validate_evidence(model_of(elements, rels, manifest={"max_evidence_age_days": 0}), today=TODAY)
        shuffled = aea_model.validate_evidence(model_of(list(reversed(elements)), list(reversed(rels)), manifest={"max_evidence_age_days": 0}), today=TODAY)
        self.assertEqual(found, shuffled)
        self.assertEqual([(f.get("element") or f.get("relationship") or f["file"], f["rule"]) for f in found], [
            ("manifest.yaml", "schema"),
            ("cap-b", "evidence-accountability"), ("cap-b", "schema"),
            ("cap-m", "evidence-stale"),
            ("cap-z", "evidence-contradiction"),
            ("cap-b -[serving]-> cap-m", "evidence-contradiction"),
            ("cap-z -[serving]-> cap-b", "evidence-accountability"), ("cap-z -[serving]-> cap-b", "evidence-contradiction"),
        ])


class GateEvaluationTest(unittest.TestCase):
    def status(self, elements=None, relationships=None, manifest=None):
        return aea_model.evaluate_evidence_gate(model_of(elements, relationships, manifest), today=TODAY)

    def test_transitions(self):
        good = dict(evidence="verified", validation="confirmed", verified_by="Jo", evidence_as_of=ago(10))
        self.assertEqual(self.status([el()])["status"], "not_applicable")
        self.assertEqual(self.status([el(**good)])["status"], "pass")
        self.assertEqual(self.status([el(**{**good, "evidence": "unknown"})])["status"], "warn")
        self.assertEqual(self.status([el(**{**good, "evidence": "inferred", "validation": "pending"})])["status"], "warn")
        self.assertEqual(self.status([el(**{**good, "evidence_as_of": ago(366)})])["status"], "warn")
        self.assertEqual(self.status([el(**{**good, "evidence_as_of": ago(365)})])["status"], "pass")
        self.assertEqual(self.status([el(**{**good, "validation": "rejected"})])["status"], "fail")
        self.assertEqual(self.status([el(**{**good, "validation": "expired"})])["status"], "fail")
        self.assertEqual(self.status([el(evidence="assumed")])["status"], "pass")  # no trigger
        self.assertEqual(self.status([el(evidence="inferred", validation="confirmed", verified_by="Jo")])["status"], "pass")

    def test_relationships_drive_the_gate_too(self):
        result = self.status([el("cap-a"), el("cap-b")], [rel(evidence="verified", validation="expired")])
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["failed"], ["cap-a -[serving]-> cap-b"])
        self.assertEqual((result["counts"]["elements"], result["counts"]["relationships"]), (0, 1))

    def test_fail_beats_warn_and_details(self):
        result = self.status([el("cap-a", evidence="unknown"), el("cap-b", validation="rejected"), el("cap-c", evidence="verified", validation="confirmed", verified_by="Jo")],
                             manifest={"max_evidence_age_days": 30})
        self.assertEqual(result["status"], "fail")
        self.assertEqual((result["failed"], result["warned"]), (["cap-b"], ["cap-a"]))
        self.assertEqual(result["counts"], {"evidenced": 3, "elements": 3, "relationships": 0, "pass": 1, "warn": 1, "fail": 1})
        self.assertEqual(result["max_evidence_age_days"], 30)
        self.assertEqual(result["today"], "2026-12-14")
        self.assertEqual(result["items"][0], {"kind": "element", "id": "cap-a", "status": "warn", "reasons": ["evidence unknown"]})

    def test_custom_age_window(self):
        item = el(evidence="verified", validation="confirmed", verified_by="Jo", evidence_as_of=ago(40))
        self.assertEqual(self.status([item])["status"], "pass")
        self.assertEqual(self.status([item], manifest={"max_evidence_age_days": 39})["status"], "warn")


class RepositoryTestCase(unittest.TestCase):
    write = base.AeaModelTest.write
    run_cli = base.AeaModelTest.run_cli
    cli = base.ImportArchimateTest.cli
    export = base.ImportArchimateTest.export
    import_xml = base.ImportArchimateTest.import_xml
    fresh_repo = base.ImportArchimateTest.fresh_repo
    element = base.ImportArchimateTest.element

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "a"
        self.repo.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self, data):
        (self.repo / "manifest.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def ef_readiness(self, model_data, manifest=None):
        self.write(model_data)
        if manifest is not None:
            self.manifest(manifest)
        pack, model, findings = aea_model.load(str(self.repo), None)
        self.assertEqual([f for f in findings if f["severity"] == "error"], [])
        result = aea_model.gate_readiness(model, pack, ["ef"], findings, today=TODAY)
        return next(g for g in result["gates"] if g["gate"] == "ef")


class CheckWiringTest(RepositoryTestCase):
    def test_check_without_evidence_is_unchanged(self):
        self.write(base.valid_model())
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, result["findings"])
        self.assertFalse([f for f in result["findings"] if f["rule"].startswith("evidence") or "evidence" in f["message"]])

    def test_check_reports_evidence_findings_on_elements_and_relationships(self):
        model = base.valid_model()
        model["strategy"]["elements"][0].update({"evidence": "verified", "validation": "rejected", "source": "Interview, CFO"})
        model["strategy"]["relationships"][0].update({"evidence_as_of": "2026-02-30"})
        model["business"]["elements"][0].update({"validation": "confirmed"})
        self.write(model)
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 1)
        found = sorted((f.get("element") or f.get("relationship"), f["severity"], f["rule"]) for f in result["findings"]
                       if f["rule"].startswith("evidence") or "evidence_as_of" in f["message"])
        self.assertEqual(found, [("cap-onboarding", "error", "evidence-contradiction"),
                                 ("cap-onboarding -[composition]-> cap-kyc", "error", "schema"),
                                 ("ou-retail", "warning", "evidence-accountability")])
        self.assertEqual(yaml.safe_load((self.repo / "model" / "strategy.yaml").read_text(encoding="utf-8"))["elements"][0]["source"], "Interview, CFO")

    def test_check_reports_an_invalid_manifest_age(self):
        self.write(base.valid_model())
        self.manifest({"max_evidence_age_days": "a year"})
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 1)
        self.assertTrue(any(f["rule"] == "schema" and "max_evidence_age_days" in f["message"] for f in result["findings"]))


class GateWiringTest(RepositoryTestCase):
    def wp(self, model):
        return next(e for e in model["implementation"]["elements"] if e["id"] == "wp-kyc")

    def evidence_item(self, gate):
        return next((i for i in gate["items"] if i["check"] == "evidence-provenance"), None)

    def test_ef_gate_without_evidence_is_unchanged(self):
        gate = self.ef_readiness(phase_ef_model())
        self.assertIsNone(self.evidence_item(gate))
        baseline = {(i["check"], i["status"]) for i in gate["items"]}
        model = phase_ef_model()
        self.wp(model).update({"evidence": "verified", "validation": "confirmed", "verified_by": "PMO", "evidence_as_of": ago(5)})
        gate = self.ef_readiness(model)
        self.assertEqual(self.evidence_item(gate)["status"], "pass")
        self.assertEqual({(i["check"], i["status"]) for i in gate["items"] if i["check"] != "evidence-provenance"}, baseline)

    def test_ef_gate_transitions(self):
        cases = (({"evidence": "verified", "validation": "confirmed", "verified_by": "PMO"}, "pass"),
                 ({"evidence": "unknown"}, "warn"),
                 ({"evidence": "inferred", "validation": "pending"}, "warn"),
                 ({"evidence": "verified", "validation": "confirmed", "verified_by": "PMO", "evidence_as_of": ago(366)}, "warn"),
                 ({"evidence": "verified", "validation": "rejected"}, "fail"),
                 ({"evidence": "assumed", "validation": "expired"}, "fail"))
        for fields, expected in cases:
            with self.subTest(fields=fields):
                model = phase_ef_model()
                self.wp(model).update(fields)
                gate = self.ef_readiness(model)
                item = self.evidence_item(gate)
                self.assertEqual(item["status"], expected, item)
                if expected != "pass":
                    self.assertEqual(item["elements"], ["wp-kyc"])
                if expected == "fail":
                    self.assertEqual(gate["status"], "fail")

    def test_ef_gate_reads_the_manifest_age(self):
        model = phase_ef_model()
        self.wp(model).update({"evidence": "verified", "validation": "confirmed", "verified_by": "PMO", "evidence_as_of": ago(60)})
        self.assertEqual(self.evidence_item(self.ef_readiness(model))["status"], "pass")
        self.assertEqual(self.evidence_item(self.ef_readiness(model, {"max_evidence_age_days": 59}))["status"], "warn")


class EvidenceRoundTripTest(RepositoryTestCase):
    """export -> import-archimate -> export keeps all five fields, byte for byte."""

    NS = aea_model.ARCHIMATE_NS

    def setUp(self):
        super().setUp()
        self.write(evidenced_model())

    def test_export_writes_typed_definitions(self):
        root = ET.parse(self.export()).getroot()
        ns = {"a": self.NS}
        defs = {d.get("identifier"): (d.findtext("a:name", namespaces=ns), d.get("type")) for d in root.iterfind("a:propertyDefinitions/a:propertyDefinition", ns)}
        self.assertEqual(defs["pd-evidence"], ("evidence", "string"))
        self.assertEqual(defs["pd-validation"], ("validation", "string"))
        self.assertEqual(defs["pd-verified-by"], ("verified_by", "string"))
        self.assertEqual(defs["pd-evidence-as-of"], ("evidence_as_of", "date"))
        self.assertEqual(defs["pd-verified-date"], ("verified_date", "date"))
        cap = root.find("a:elements/a:element[@identifier='id-cap-onboarding']", ns)
        props = {p.get("propertyDefinitionRef"): p.findtext("a:value", namespaces=ns) for p in cap.iterfind("a:properties/a:property", ns)}
        self.assertEqual((props["pd-evidence"], props["pd-validation"], props["pd-evidence-as-of"], props["pd-verified-by"], props["pd-verified-date"], props["pd-source"]),
                         ("verified", "confirmed", "2026-06-01", "Head of Onboarding", "2026-06-03", "vision 2.1"))

    def test_model_without_evidence_exports_no_evidence_definitions(self):
        self.write(base.valid_model())
        names = [d.findtext(f"{{{self.NS}}}name") for d in ET.parse(self.export()).getroot().iter(f"{{{self.NS}}}propertyDefinition")]
        self.assertFalse(set(names) & set(aea_model.EVIDENCE_FIELDS))

    def test_round_trip_into_a_fresh_repository_is_lossless(self):
        xml = self.export()
        fresh = self.fresh_repo()
        code, result = self.import_xml(xml, repo=fresh)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["ignored_properties"], [])
        expected = evidenced_model()
        cap = self.element("cap-onboarding", fresh)
        for key, value in expected["strategy"]["elements"][0].items():
            if key != "attributes":
                self.assertEqual(cap.get(key), value, key)
        self.assertNotIn("attributes", cap)
        kyc = self.element("cap-kyc", fresh)
        self.assertEqual((kyc["evidence"], kyc["validation"], kyc["evidence_as_of"]), ("inferred", "pending", dt.date(2026, 5, 1)))
        strategy_rels = yaml.safe_load((fresh / "model" / "strategy.yaml").read_text(encoding="utf-8"))["relationships"]
        composed = next(r for r in strategy_rels if r["type"] == "composition" and r["target"] == "cap-kyc")
        self.assertEqual({k: composed.get(k) for k in aea_model.EVIDENCE_FIELDS},
                         {"evidence": "assumed", "validation": "confirmed", "evidence_as_of": dt.date(2026, 4, 1), "verified_by": "Chief Architect", "verified_date": dt.date(2026, 4, 2)})
        business_rels = yaml.safe_load((fresh / "model" / "business.yaml").read_text(encoding="utf-8"))["relationships"]
        owns = next(r for r in business_rels if r.get("label") == "owns" and r["source"] == "ou-retail")
        self.assertEqual((owns["evidence"], owns["validation"], owns["verified_by"], owns["verified_date"]), ("verified", "pending", "Retail COO", dt.date(2026, 7, 7)))
        code, check = self.run_cli("check", "--repository", str(fresh))
        self.assertEqual(code, 0, check["findings"])
        self.assertEqual(xml.read_bytes(), self.export(fresh).read_bytes())  # export -> import -> export, byte for byte

    def test_re_import_onto_the_same_model_changes_nothing(self):
        code, result = self.import_xml(self.export(), "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertEqual((result["summary"]["elements_updated"], result["relationships_updated"]), (0, []))

    def test_edited_evidence_values_update_in_place(self):
        text = self.export().read_text(encoding="utf-8").replace(">Head of Onboarding<", ">Chief Operating Officer<").replace(">2026-04-01<", ">2026-11-30<")
        code, result = self.import_xml(text, "--dry-run")
        self.assertEqual(code, 0, result)
        changes = {u["id"]: u["changes"] for u in result["updated"]}
        self.assertEqual(changes["cap-onboarding"], {"verified_by": {"from": "Head of Onboarding", "to": "Chief Operating Officer"}})
        self.assertEqual(len(result["relationships_updated"]), 1)
        self.assertEqual(list(result["relationships_updated"][0]["changes"]), ["evidence_as_of"])



class EvidenceInUseTest(unittest.TestCase):
    """v2.6: `evidence_in_use` is the plain-data form of `uses_evidence`, read by the decision-pack assessment."""

    def test_matches_uses_evidence(self):
        ev = evidence_module()
        cases = (model_of([el("cap-a"), el("cap-b")], [rel()]), model_of([el("cap-a", evidence="assumed"), el("cap-b")], [rel()]),
                 model_of([el("cap-a"), el("cap-b")], [rel(evidence_as_of=ago(10))]), model_of())
        for model in cases:
            self.assertEqual(ev.evidence_in_use(model.elements, model.relationships), ev.uses_evidence(model))
        self.assertEqual([ev.uses_evidence(m) for m in cases], [False, True, True, False])

    def test_accepts_a_list_of_elements_and_no_relationships(self):
        ev = evidence_module()
        self.assertTrue(ev.evidence_in_use([el(validation="pending")], None))
        self.assertFalse(ev.evidence_in_use([el()], []))
        self.assertFalse(ev.evidence_in_use({}, None))


if __name__ == "__main__":
    unittest.main()

# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.6.0 slice 5: the ArchiMate® 3.2 Model Exchange round-trip boundaries, pinned in one place.

Lossless (export -> import-archimate into a fresh repository gives them back, and a second export is byte for byte
the first): elements (id, TOGAF® type, name), documentation, relationships (type, label, access), the
EXCHANGE_PROPERTIES, every `attributes` key, the GOVERNANCE_KEYS and the v2.1 evidence fields, and (v3.1.1) the
model-level `adrs:`, `processes:` and `open_questions:` lists, as JSON in <properties> on <model>.
Not exported, so lost on a fresh export -> import: element `aliases` (an import into the existing model leaves them as they are, since `merge_fields` never names them),
diagrams and views, and manifest.yaml.
Skipped on import: ArchiMate® types with no TOGAF® entity in the rule pack (and every relationship incident to one),
relationship types the model does not hold, and properties no element or relationship field can take
(`ignored_properties`); any other unknown property is kept under `attributes`.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_xml_boundaries.py"""

import datetime as dt
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model

ADR = {"id": "ADR1", "title": "Stream identity verdicts as events", "status": "accepted"}
PROCESS = {"id": "PR1", "name": "Account opening end to end", "level": "L1"}
QUESTION = "Is KYC owned centrally?"  # base.valid_model()'s open question
ALIASES = ["Know Your Customer", "KYC Check"]
MANIFEST = {"tier": "initiative", "initiatives": [{"id": "kyc-uplift", "name": "KYC uplift programme", "status": "active", "owner": "Head of Onboarding"}]}
EVIDENCE = {"evidence": "verified", "validation": "confirmed", "evidence_as_of": dt.date(2026, 11, 1), "verified_by": "Chief Architect",
            "verified_date": dt.date(2026, 11, 15)}


def boundary_model() -> dict:
    """The valid model with something on each side of the exchange boundary: documentation, gap fields, `attributes`,
    a governance key, the evidence fields, an ADR, a process and an open question (all carried), and element aliases
    (not carried)."""
    model = base.valid_model()
    cap = model["strategy"]["elements"][0]
    cap.update({"description": "Brings a new retail customer on board", "gap": "enhanced", "gap_note": "self-service first",
                "owner": "Head of Onboarding", **EVIDENCE, "attributes": {"pilot_region": "North", "critical": True, "headcount": 12}})
    model["strategy"]["elements"][1]["aliases"] = list(ALIASES)
    model["strategy"]["relationships"][0].update({"basis": "inferred", "evidence": "assumed", "attributes": {"criticality": "high"}})
    model["motivation"]["adrs"] = [dict(ADR)]
    model["business"]["processes"] = [dict(PROCESS)]
    return model


class XmlRoundTripBoundaryTest(unittest.TestCase):
    write = base.AeaModelTest.write
    run_cli = base.AeaModelTest.run_cli
    cli = base.ImportArchimateTest.cli
    export = base.ImportArchimateTest.export
    import_xml = base.ImportArchimateTest.import_xml
    fresh_repo = base.ImportArchimateTest.fresh_repo
    element = base.ImportArchimateTest.element
    exchange = base.ImportArchimateTest.exchange
    NS = aea_model.ARCHIMATE_NS
    XSI = aea_model.XSI_NS

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "a"
        self.repo.mkdir()
        self.write(boundary_model())
        (self.repo / "manifest.yaml").write_text(yaml.safe_dump(MANIFEST, sort_keys=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def layers(self, repo) -> dict:
        return {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) or {} for p in sorted((repo / "model").glob("*.yaml"))}

    def round_trip(self):
        """(the first export, the fresh repository it was imported into, the import result)."""
        xml = self.export()
        fresh = self.fresh_repo()
        code, result = self.import_xml(xml, repo=fresh)
        self.assertEqual(code, 0, result)
        return xml, fresh, result

    # ------------------------------------------------------------ lossless

    def test_export_holds_only_model_properties_elements_relationships_and_property_definitions(self):
        root = ET.parse(self.export()).getroot()
        children = [child.tag.split("}", 1)[1] for child in root]
        self.assertEqual(children, ["name", "documentation", "properties", "elements", "relationships", "propertyDefinitions"])  # no views, organizations or diagrams

    def test_elements_relationships_and_documentation_round_trip(self):
        xml, fresh, result = self.round_trip()
        self.assertEqual((result["skipped"], result["relationships_skipped"], result["ignored_properties"]), ([], [], []))
        source = boundary_model()
        expected = {el["id"]: (el["type"], el["name"], el.get("description")) for data in source.values() for el in data["elements"]}
        found = {el["id"]: (el["type"], el["name"], el.get("description")) for data in self.layers(fresh).values() for el in data.get("elements") or []}
        self.assertEqual(found, expected)
        signature = lambda r: (r["source"], r["type"], r["target"], r.get("label"), r.get("access"))
        self.assertEqual(sorted(signature(r) for data in self.layers(fresh).values() for r in data.get("relationships") or []),
                         sorted(signature(r) for data in source.values() for r in data["relationships"]))
        self.assertEqual(xml.read_bytes(), self.export(fresh).read_bytes())  # nothing the exchange carries was lost

    def test_exchange_properties_attributes_governance_and_evidence_round_trip(self):
        xml, fresh, _ = self.round_trip()
        names = [d.findtext(f"{{{self.NS}}}name") for d in ET.parse(xml).getroot().iter(f"{{{self.NS}}}propertyDefinition")]
        self.assertEqual(names[:5], list(aea_model.EXCHANGE_PROPERTIES))
        for key in ("owner",) + tuple(EVIDENCE):
            self.assertIn(key, names)
        cap, original = self.element("cap-onboarding", fresh), boundary_model()["strategy"]["elements"][0]
        for key in ("source", "gap", "gap_note", "owner") + tuple(EVIDENCE):
            self.assertEqual(cap.get(key), original[key], key)
        self.assertIsInstance(cap["verified_date"], dt.date)  # a typed `date` definition reads back as a date
        self.assertEqual(cap["attributes"], {"pilot_region": "North", "critical": True, "headcount": 12})
        composed = next(r for r in self.layers(fresh)["strategy"]["relationships"] if r["type"] == "composition" and r["target"] == "cap-kyc")
        self.assertEqual((composed["basis"], composed["evidence"], composed["attributes"]), ("inferred", "assumed", {"criticality": "high"}))

    def test_adrs_processes_and_open_questions_round_trip_to_their_layers(self):
        text = self.export().read_text(encoding="utf-8")
        for phrase in (ADR["title"], PROCESS["name"], QUESTION):
            self.assertIn(phrase, text)
        _, fresh, result = self.round_trip()
        self.assertEqual((len(result["adrs_added"]), len(result["processes_added"]), len(result["open_questions_added"])), (1, 1, 1))
        layers = self.layers(fresh)
        self.assertEqual(layers["motivation"]["adrs"], [ADR])
        self.assertEqual(layers["business"]["processes"], [PROCESS])
        self.assertEqual(layers["business"]["open_questions"], [{"about": "cap-kyc", "question": QUESTION}])

    # ------------------------------------------------------------ not exported

    def test_element_aliases_are_not_exported(self):
        text = self.export().read_text(encoding="utf-8")
        for alias in ALIASES:
            self.assertNotIn(alias, text)
        _, fresh, _ = self.round_trip()
        self.assertNotIn("aliases", self.element("cap-kyc", fresh))

    def test_import_into_the_existing_model_keeps_what_the_exchange_does_not_carry(self):
        code, result = self.import_xml(self.export())
        self.assertEqual(code, 0, result)
        self.assertEqual((result["updated"], result["added"]), ([], []))
        self.assertIn("cap-kyc", result["unchanged"])
        self.assertEqual(self.element("cap-kyc")["aliases"], ALIASES)  # merge_fields never names `aliases`
        layers = self.layers(self.repo)
        self.assertEqual(layers["motivation"]["adrs"], [ADR])
        self.assertEqual(layers["business"]["processes"], [PROCESS])
        self.assertEqual(layers["business"]["open_questions"], [{"about": "cap-kyc", "question": QUESTION}])
        self.assertEqual(yaml.safe_load((self.repo / "manifest.yaml").read_text(encoding="utf-8")), MANIFEST)

    def test_manifest_is_not_exported_and_an_import_writes_none(self):
        text = self.export().read_text(encoding="utf-8")
        for phrase in ("kyc-uplift", "KYC uplift programme"):
            self.assertNotIn(phrase, text)
        _, fresh, _ = self.round_trip()
        self.assertFalse((fresh / "manifest.yaml").exists())

    # ------------------------------------------------------------ skipped on import

    def test_types_without_a_togaf_mapping_are_skipped_with_their_relationships(self):
        xml = self.exchange(
            elements='<element identifier="g1" xsi:type="Grouping"><name>Onboarding scope</name></element>'
                     '<element identifier="m1" xsi:type="Meaning"><name>Trusted customer</name></element>'
                     '<element identifier="c1" xsi:type="Capability"><name>Payments</name></element>',
            relationships='<relationship identifier="r1" xsi:type="Aggregation" source="g1" target="c1"/>'
                          '<relationship identifier="r2" xsi:type="Association" source="c1" target="m1"/>'
                          '<relationship identifier="r3" xsi:type="Serving" source="c1" target="id-vs-acquire-apply"/>')
        code, result = self.import_xml(xml, "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertEqual([(s["element"], s["type"]) for s in result["skipped"]], [("g1", "Grouping"), ("m1", "Meaning")])
        self.assertTrue(all("has no TOGAF® entity in the rule pack" in s["reason"] for s in result["skipped"]))
        self.assertEqual([s["relationship"] for s in result["relationships_skipped"]], ["r1", "r2"])
        self.assertEqual([a["name"] for a in result["added"]], ["Payments"])
        self.assertEqual(len(result["relationships_added"]), 1)

    def test_unsupported_relationship_types_are_skipped(self):
        xml = self.exchange(relationships='<relationship identifier="r1" xsi:type="Dependency" source="id-cap-kyc" target="id-proc-check-id"/>')
        code, result = self.import_xml(xml, "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["relationships_skipped"], [{"relationship": "r1", "reason": "Dependency is not a relationship type the model holds"}])
        self.assertEqual(result["relationships_added"], [])

    def test_properties_no_field_can_take_are_ignored_and_other_unknown_ones_kept(self):
        definitions = ('<propertyDefinition identifier="p-id" type="string"><name>id</name></propertyDefinition>'
                       '<propertyDefinition identifier="p-label" type="string"><name>label</name></propertyDefinition>'
                       '<propertyDefinition identifier="p-togaf" type="string"><name>togaf_entity</name></propertyDefinition>'
                       '<propertyDefinition identifier="p-colour" type="string"><name>colour</name></propertyDefinition>')
        prop = lambda ref, value: f'<property propertyDefinitionRef="{ref}"><value>{value}</value></property>'
        xml = self.exchange(
            elements=f'<element identifier="c1" xsi:type="Capability"><name>Payments</name><properties>'
                     f'{prop("p-id", "cap-other")}{prop("p-label", "x")}{prop("p-colour", "blue")}</properties></element>',
            relationships=f'<relationship identifier="r1" xsi:type="Serving" source="c1" target="id-vs-acquire-apply"><properties>'
                          f'{prop("p-togaf", "Business Capability")}</properties></relationship>',
            definitions=definitions)
        code, result = self.import_xml(xml)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["ignored_properties"], [
            {"element": "c1", "property": "id", "reason": "not an element field the exchange file can set"},
            {"element": "c1", "property": "label", "reason": "not an element field the exchange file can set"},
            {"relationship": "r1", "property": "togaf_entity", "reason": "not a relationship field the exchange file can set"},
        ])
        added = self.element(result["added"][0]["id"])
        self.assertEqual(added["attributes"], {"colour": "blue"})  # an unknown property is kept, never dropped
        self.assertNotIn("label", added)


if __name__ == "__main__":
    unittest.main()

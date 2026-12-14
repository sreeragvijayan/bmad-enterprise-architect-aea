# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.0.0 slice 3: the ArchiMate® exchange code in its own module (aea_xml.py, re-exported by aea_model.py),
a lossless export -> import-archimate round trip for governance and model metadata (trust_zone, gap, gap_note, maturity,
criticality, owner, source, basis, change_ref, code; top level or under `attributes`), Archi and Sparx EA style exchange
files (3.0, 3.1 and 3.2 namespaces, typed <propertyDefinitions>), and `migrate-rules --extract-custom`.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_xml_rules_v2.py"""

import importlib.util
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
XML_SCRIPT = base.SCRIPT.with_name("aea_xml.py")
RE_EXPORTS = ("archimate_xml", "plan_import_archimate", "run_export", "run_import_archimate", "read_exchange", "exchange_text",
              "exchange_scalar", "kept_value", "archimate_togaf", "xml_id", "text_child", "attribute_property_ids",
              "ARCHIMATE_NAMESPACE", "EXCHANGE_PROPERTIES", "ELEMENT_TOP_KEYS", "STRUCTURAL_KEYS", "GOVERNANCE_KEYS",
              "ARCHIMATE_NS", "XSI_NS", "XML_LANG")


def governed_model() -> dict:
    """The valid model with every governance key on it: top level on some items, under `attributes` on others, and on
    relationships, with values a careless round trip would retype (a numeric-looking code, an integer maturity)."""
    model = base.valid_model()
    strategy, business = model["strategy"], model["business"]
    cap = strategy["elements"][0]
    cap.update({"gap": "enhanced", "gap_note": "self-service first", "code": "CAP-01", "owner": "Head of Onboarding", "maturity": 2,
                "criticality": "critical", "trust_zone": "internal", "change_ref": "CR-3", "basis": "inferred"})
    kyc = strategy["elements"][1]
    kyc.update({"gap": "new", "code": "042", "attributes": {"maturity": "defined", "criticality": "High", "trust_zone": "dmz", "owner": "Group Ops",
                                                             "change_ref": "CR-4", "code": "KYC-LEGACY"}})
    business["elements"][2].update({"code": "PRC-4.2.1", "source": "Business Architecture, Processes, P1"})
    strategy["relationships"][0].update({"basis": "assumed", "change_ref": "CR-3", "attributes": {"criticality": "medium"}})
    business["relationships"][0].update({"basis": "inferred", "owner": "Head of Retail", "attributes": {"change_ref": "CR-5"}})
    return model


class XmlModuleTest(unittest.TestCase):
    def test_module_loads_on_its_own_and_never_imports_aea_model(self):
        spec = importlib.util.spec_from_file_location("aea_xml_standalone", XML_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIsNone(module.core)  # nothing bound until aea_model calls bind()
        self.assertNotRegex(XML_SCRIPT.read_text(encoding="utf-8"), r"(?m)^\s*(?:import|from)\s+aea_model\b")
        self.assertTrue(module.ARCHIMATE_NAMESPACE.match("http://www.opengroup.org/xsd/archimate/3.2/"))

    def test_aea_model_re_exports_the_public_names(self):
        xml = sys.modules["aea_xml"]
        self.assertEqual(Path(xml.__file__), XML_SCRIPT)
        for name in RE_EXPORTS:
            self.assertIs(getattr(aea_model, name), getattr(xml, name), name)
        self.assertIs(aea_model.main.__globals__["run_export"], xml.run_export)
        self.assertIs(aea_model.main.__globals__["run_import_archimate"], xml.run_import_archimate)
        self.assertEqual(aea_model.ELEMENT_TOP_KEYS, ("togaf_entity", "source", "gap", "gap_note") + aea_model.BUSINESS_FIELDS)
        self.assertEqual(xml.core.load, aea_model.load)  # bound to the live aea_model namespace

    def test_aea_model_no_longer_holds_the_xml_code(self):
        text = base.SCRIPT.read_text(encoding="utf-8")
        for definition in ("def archimate_xml(", "def plan_import_archimate(", "def run_export(", "def run_import_archimate(", "import xml.etree"):
            self.assertNotIn(definition, text)


class GovernanceRoundTripTest(unittest.TestCase):
    """export -> import-archimate into an empty repository, and back onto the same model, loses nothing."""

    write = base.AeaModelTest.write
    run_cli = base.AeaModelTest.run_cli
    cli = base.ImportArchimateTest.cli
    export = base.ImportArchimateTest.export
    import_xml = base.ImportArchimateTest.import_xml
    fresh_repo = base.ImportArchimateTest.fresh_repo
    element = base.ImportArchimateTest.element
    NS = aea_model.ARCHIMATE_NS
    XSI = aea_model.XSI_NS

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "a"
        self.repo.mkdir()
        self.write(governed_model())

    def tearDown(self):
        self.tmp.cleanup()

    def relationships(self, repo, layer):
        return yaml.safe_load((repo / "model" / f"{layer}.yaml").read_text(encoding="utf-8"))["relationships"]

    def test_export_writes_typed_definitions_for_top_level_governance_keys(self):
        root = ET.parse(self.export()).getroot()
        ns = {"a": self.NS}
        defs = {d.get("identifier"): (d.findtext("a:name", namespaces=ns), d.get("type")) for d in root.iterfind("a:propertyDefinitions/a:propertyDefinition", ns)}
        for key in ("trust_zone", "criticality", "owner", "change_ref", "code"):
            self.assertEqual(defs[f"pd-{key.replace('_', '-')}"], (key, "string"), key)
        self.assertEqual(defs["pd-maturity"], ("maturity", "number"))
        self.assertEqual(defs["pd-basis"], ("basis", "string"))
        self.assertEqual(defs["pd-attr-trust-zone"], ("attributes.trust_zone", "string"))  # the same key under attributes stays apart
        self.assertEqual(len({name for name, _ in defs.values()}), len(defs))
        cap = root.find("a:elements/a:element[@identifier='id-cap-onboarding']", ns)
        props = {p.get("propertyDefinitionRef"): p.findtext("a:value", namespaces=ns) for p in cap.iterfind("a:properties/a:property", ns)}
        self.assertEqual((props["pd-code"], props["pd-maturity"], props["pd-change-ref"], props["pd-basis"]), ("CAP-01", "2", "CR-3", "inferred"))

    def test_model_without_governance_keys_exports_as_before(self):
        self.write(base.valid_model())
        names = [d.findtext(f"{{{self.NS}}}name") for d in ET.parse(self.export()).getroot().iter(f"{{{self.NS}}}propertyDefinition")]
        self.assertEqual(names[:5], list(aea_model.EXCHANGE_PROPERTIES))
        self.assertFalse(set(names) & {"trust_zone", "owner", "code", "maturity", "criticality", "change_ref"})

    def test_round_trip_into_a_fresh_repository_restores_every_key_where_it_was(self):
        xml = self.export()
        fresh = self.fresh_repo()
        code, result = self.import_xml(xml, repo=fresh)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["ignored_properties"], [])
        cap = self.element("cap-onboarding", fresh)
        expected = {k: v for k, v in governed_model()["strategy"]["elements"][0].items()}
        for key in ("source", "gap", "gap_note", "code", "owner", "maturity", "criticality", "trust_zone", "change_ref", "basis"):
            self.assertEqual(cap.get(key), expected[key], key)
        self.assertNotIn("attributes", cap)
        kyc = self.element("cap-kyc", fresh)
        self.assertEqual(kyc["code"], "042")  # a string definition keeps text text
        self.assertEqual(kyc["attributes"], {"maturity": "defined", "criticality": "High", "trust_zone": "dmz", "owner": "Group Ops", "change_ref": "CR-4", "code": "KYC-LEGACY"})
        self.assertEqual(self.element("proc-open-account", fresh)["code"], "PRC-4.2.1")
        composed = next(r for r in self.relationships(fresh, "strategy") if r["type"] == "composition" and r["target"] == "cap-kyc")
        self.assertEqual((composed["basis"], composed["change_ref"], composed["attributes"]), ("assumed", "CR-3", {"criticality": "medium"}))
        owns = next(r for r in self.relationships(fresh, "business") if r.get("label") == "owns" and r["source"] == "ou-retail")
        self.assertEqual((owns["basis"], owns["owner"], owns["attributes"]), ("inferred", "Head of Retail", {"change_ref": "CR-5"}))
        code, check = self.run_cli("check", "--repository", str(fresh))
        self.assertEqual(code, 0, check["findings"])
        self.assertEqual(xml.read_bytes(), self.export(fresh).read_bytes())  # the second export is byte for byte the first

    def test_re_import_onto_the_same_model_changes_nothing(self):
        code, result = self.import_xml(self.export(), "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertEqual((result["summary"]["elements_updated"], result["relationships_updated"]), (0, []))

    def test_edited_governance_values_update_in_place(self):
        text = self.export().read_text(encoding="utf-8").replace(">CR-3<", ">CR-9<").replace(">dmz<", ">restricted<")
        code, result = self.import_xml(text, "--dry-run")
        self.assertEqual(code, 0, result)
        changes = {u["id"]: u["changes"] for u in result["updated"]}
        self.assertEqual(changes["cap-onboarding"], {"change_ref": {"from": "CR-3", "to": "CR-9"}})
        self.assertEqual(changes["cap-kyc"], {"attributes.trust_zone": {"from": "dmz", "to": "restricted"}})
        self.assertEqual(result["relationships_updated"][0]["changes"], {"change_ref": {"from": "CR-3", "to": "CR-9"}})


class ForeignExchangeTest(GovernanceRoundTripTest):
    """Exchange files other tools write: Archi (3.1 namespace, propertyDefinitions after organizations, `pd-<uuid>`
    identifiers) and Sparx EA (3.0 or 3.2 namespace, `name` attributes, values as attributes)."""

    def setUp(self):
        super().setUp()
        self.write(base.valid_model())

    def archi(self, version: str) -> str:
        return (f'<?xml version="1.0" encoding="UTF-8"?>\n<model xmlns="http://www.opengroup.org/xsd/archimate/{version}/" xmlns:xsi="{self.XSI}" identifier="id-1">'
                '<name xml:lang="en">Archi model</name><elements>'
                '<element identifier="id-9c1" xsi:type="Capability"><name xml:lang="en">Payments</name><properties>'
                '<property propertyDefinitionRef="propid-1"><value xml:lang="en">restricted</value></property>'
                '<property propertyDefinitionRef="propid-2"><value xml:lang="en">3</value></property>'
                '<property propertyDefinitionRef="propid-3"><value xml:lang="en">Treasury</value></property>'
                '<property propertyDefinitionRef="propid-4"><value xml:lang="en">CR-12</value></property>'
                '<property propertyDefinitionRef="propid-5"><value xml:lang="en">PAY-01</value></property>'
                '</properties></element>'
                '<element identifier="id-cap-onboarding" xsi:type="Capability"><name xml:lang="en">Customer Onboarding</name><properties>'
                '<property propertyDefinitionRef="propid-5"><value xml:lang="en">CAP-01</value></property>'
                '</properties></element></elements>'
                '<relationships><relationship identifier="id-r1" source="id-9c1" target="id-cap-onboarding" xsi:type="Association">'
                '<properties><property propertyDefinitionRef="propid-4"><value xml:lang="en">CR-12</value></property></properties></relationship></relationships>'
                '<organizations><item><label xml:lang="en">Strategy</label><item identifierRef="id-9c1"/></item></organizations>'
                '<propertyDefinitions>'
                '<propertyDefinition identifier="propid-1" type="string"><name xml:lang="en">trust_zone</name></propertyDefinition>'
                '<propertyDefinition identifier="propid-2" type="number"><name xml:lang="en">maturity</name></propertyDefinition>'
                '<propertyDefinition identifier="propid-3" type="string"><name xml:lang="en">owner</name></propertyDefinition>'
                '<propertyDefinition identifier="propid-4" type="string"><name xml:lang="en">change_ref</name></propertyDefinition>'
                '<propertyDefinition identifier="propid-5" type="string"><name xml:lang="en">code</name></propertyDefinition>'
                '</propertyDefinitions></model>')

    def test_archi_style_files_import_in_each_3x_namespace(self):
        for version in ("3.0", "3.1", "3.2"):
            with self.subTest(version=version):
                code, result = self.import_xml(self.archi(version), "--dry-run")
                self.assertEqual(code, 0, result)
                self.assertEqual(result["namespace"], f"http://www.opengroup.org/xsd/archimate/{version}/")
                self.assertEqual([a["id"] for a in result["added"]], ["9c1"])
                self.assertEqual(result["relationships_added"][0]["relationship"], "9c1 -[association]-> cap-onboarding")

    def test_foreign_governance_properties_land_under_attributes_or_where_the_model_keeps_them(self):
        model = base.valid_model()
        model["strategy"]["elements"][0]["code"] = "CAP-00"  # held top level: an import updates it there
        self.write(model)
        code, result = self.import_xml(self.archi("3.2"))
        self.assertEqual(code, 0, result)
        new = self.element("9c1")
        self.assertEqual(new["attributes"], {"trust_zone": "restricted", "maturity": 3, "owner": "Treasury", "change_ref": "CR-12", "code": "PAY-01"})
        self.assertEqual(self.element("cap-onboarding")["code"], "CAP-01")
        self.assertNotIn("attributes", self.element("cap-onboarding"))
        rel = next(r for r in self.relationships(self.repo, "strategy") if r["source"] == "9c1")
        self.assertEqual(rel["attributes"], {"change_ref": "CR-12"})
        code, check = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, check["findings"])

    def test_sparx_style_definitions_and_values_as_attributes(self):
        xml = (f'<?xml version="1.0" encoding="UTF-8"?>\n<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" xmlns:xsi="{self.XSI}" identifier="EAPK_1">'
               '<name>EA export</name><elements>'
               '<element identifier="EAID_A1" xsi:type="archimate:ApplicationComponent"><name>Core Banking</name>'
               '<documentation>System of record</documentation><properties>'
               '<property propertyDefinitionRef="EAPD_crit" value="critical"/>'
               '<property propertyDefinitionRef="EAPD_zone"><value>internal</value></property>'
               '</properties></element></elements><relationships/>'
               '<propertyDefinitions><propertyDefinition identifier="EAPD_crit" name="criticality" type="string"/>'
               '<propertyDefinition identifier="EAPD_zone" type="string"><name>trust_zone</name></propertyDefinition></propertyDefinitions></model>')
        code, result = self.import_xml(xml)
        self.assertEqual(code, 0, result)
        added = result["added"][0]
        self.assertEqual((added["id"], added["type"]), ("eaid-a1", "Logical Application Component"))  # the pack's first entity for ApplicationComponent
        self.assertEqual(self.element("eaid-a1")["attributes"], {"criticality": "critical", "trust_zone": "internal"})

    # the round-trip tests above run against the governed model only
    test_export_writes_typed_definitions_for_top_level_governance_keys = None
    test_round_trip_into_a_fresh_repository_restores_every_key_where_it_was = None
    test_re_import_onto_the_same_model_changes_nothing = None
    test_edited_governance_values_update_in_place = None
    test_model_without_governance_keys_exports_as_before = None


LEGACY_PACK = {
    "version": "0.1.0",
    "elements": [
        {"id": "E01", "togaf": "Business Capability", "archimate": "Capability", "layer": "strategy", "verified": True,
         "citation": "TOGAF 10, Content Metamodel", "aliases": ["Ability", "Business Ability"]},  # the bundled mapping: not custom
        {"id": "E90", "togaf": "Customer Journey", "archimate": "Business Process", "layer": "business", "status": "house-rule",
         "rationale": "Models a customer journey as a business process so journeys sit beside the processes that serve them.",
         "verified_via": "house-rule", "verified_by": "Head of Architecture", "verified_on": "2025-03-01", "aliases": "Journey"},
        {"id": "E02", "togaf": "Product Line", "archimate": "Product", "layer": "business", "decision": "house rule: products group into lines"},
    ],
    "relationships": [
        {"id": "R01", "source": "any", "type": "association", "target": "any",
         "note": "Allowed between any two elements; carries the `owns` label for capability ownership."},  # bundled R01 body
        {"id": "R07", "source": "Business Process", "type": "serving", "target": "Business Process", "status": "house-rule",
         "rationale": "Lets one journey step serve the next.", "verified_via": "house-rule", "verified_by": "Head of Architecture", "verified_on": "2025-03-01"},
    ],
    "phases": {"b": {"completeness": [
        {"id": "G90", "check": "question-owned", "rule": "Every open question about a journey names its journey owner.", "status": "house_rule"},
    ]}},
    "entity_aliases": {"Team": "Organization Unit", "Widget": "Not An Entity"},
}


class ExtractCustomTest(unittest.TestCase):
    run_cli = base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp.name)
        (self.workspace / "_bmad").mkdir()
        self.pack_dir = self.workspace / "_bmad" / "aea"
        self.pack_dir.mkdir()
        self.legacy = self.pack_dir / aea_model.LEGACY_RULE_PACK_NAME
        self.legacy.write_text(yaml.safe_dump(LEGACY_PACK, sort_keys=False), encoding="utf-8")
        self.config = self.workspace / "_bmad" / "config.toml"
        self.config_text = '[modules.aea]\r\n# keep this comment\r\nrule_pack = "{project-root}/_bmad/aea/togaf-archimate-rules.yaml"\r\n'
        self.config.write_bytes(self.config_text.encode("utf-8"))

    def tearDown(self):
        self.tmp.cleanup()

    def migrate(self, *extra):
        return self.run_cli("migrate-rules", "--workspace", str(self.workspace), *extra)

    def test_extracts_house_rules_custom_rules_and_aliases_into_the_current_schema(self):
        out = self.workspace / "custom-rules.yaml"
        code, result = self.migrate("--extract-custom", "--out", str(out))
        self.assertEqual(code, 0, result)
        extract = result["extract"]
        self.assertEqual(extract["source"], str(self.legacy))  # found beside the reference it rewrote
        self.assertTrue(extract["valid"], extract.get("error"))
        self.assertEqual(sorted(h["id"] for h in extract["house_rules"]), ["E90", "E91", "G90", "R74"])
        self.assertEqual(extract["custom_rules"], [])
        # E02 and R07 are bundled ids for other rules: the custom rules take the next free id in their series
        self.assertEqual(extract["renumbered"], [{"section": "elements", "from": "E02", "to": "E91"}, {"section": "relationships", "from": "R07", "to": "R74"}])
        overlay = yaml.safe_load(out.read_text(encoding="utf-8"))
        self.assertEqual(overlay, extract["overlay"])
        journey = next(e for e in overlay["elements"] if e["togaf"] == "Customer Journey")
        self.assertEqual((journey["status"], journey["verified_via"], journey["verified_by"], journey["verified_on"]),
                         ("house-rule", "house-rule", "Head of Architecture", "2025-03-01"))
        self.assertNotIn("aliases", journey)
        product = next(e for e in overlay["elements"] if e["togaf"] == "Product Line")
        self.assertEqual(product["status"], "unverified")  # no sign-off on file: never invented
        self.assertNotIn("decision", product)
        self.assertIn("products group into lines", product["rationale"])
        self.assertNotIn("Business Capability", [e["togaf"] for e in overlay["elements"]])
        self.assertEqual(overlay["phases"]["b"]["completeness"][0]["status"], "unverified")
        self.assertEqual({n["id"] for n in extract["needs_signoff"]}, {"E91", "G90"})
        self.assertEqual(overlay["entity_aliases"], {"Ability": "Business Capability", "Business Ability": "Business Capability", "Journey": "Customer Journey", "Team": "Organization Unit"})
        self.assertEqual([u["alias"] for u in extract["unresolved_aliases"]], ["Widget"])
        self.assertEqual(result["summary"]["house_rules"], 4)
        self.assertIn("# keep this comment\r\n", self.config.read_bytes().decode("utf-8"))  # the reference rewrite keeps comments and CRLF
        self.assertIn("aea-rules.yaml", self.config.read_text(encoding="utf-8"))

    def test_the_overlay_merged_into_the_bundled_pack_loads_with_its_aliases(self):
        code, result = self.migrate("--extract-custom", str(self.legacy), "--dry-run")
        self.assertEqual(code, 0, result)
        merged = aea_model.merge_rule_overlay(yaml.safe_load(aea_model.DEFAULT_RULE_PACK.read_text(encoding="utf-8")), result["extract"]["overlay"])
        pack = aea_model.RulePack(merged, Path("merged.yaml"))
        self.assertEqual(pack.elements["Customer Journey"]["archimate"], "Business Process")
        self.assertEqual(pack.entity_aliases["Journey"], "Customer Journey")
        self.assertEqual(pack.elements["Business Capability"]["id"], "E01")

    def test_dry_run_writes_nothing(self):
        out = self.workspace / "custom-rules.yaml"
        code, result = self.migrate("--extract-custom", "--out", str(out), "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertFalse(out.exists())
        self.assertNotIn("written", result["extract"])
        self.assertEqual(self.config.read_bytes().decode("utf-8"), self.config_text)

    def test_a_tailored_copy_of_the_bundled_pack_has_nothing_custom(self):
        copy = self.workspace / "copy.yaml"
        copy.write_bytes(aea_model.DEFAULT_RULE_PACK.read_bytes())
        code, result = self.migrate("--extract-custom", str(copy), "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertEqual((result["extract"]["house_rules"], result["extract"]["custom_rules"], result["extract"]["overlay"].get("elements")), ([], [], None))

    def test_without_a_legacy_pack_it_says_how_to_name_one(self):
        self.legacy.unlink()
        code, _ = self.migrate("--extract-custom")
        self.assertEqual(code, 2)

    def test_bad_entity_aliases_in_a_pack_are_refused(self):
        data = yaml.safe_load(aea_model.DEFAULT_RULE_PACK.read_text(encoding="utf-8"))
        data["entity_aliases"] = {"Thing": "No Such Entity"}
        with self.assertRaises(aea_model.InputError):
            aea_model.RulePack(data, Path("x.yaml"))


if __name__ == "__main__":
    unittest.main()

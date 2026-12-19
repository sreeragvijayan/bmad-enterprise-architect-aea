# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v3.1.1: lossless ArchiMate® 3.2 exchange round trips for the sensitivity keys `pii` and
`data_classification` (top level or under `attributes`, on elements and relationships) and for the model-level
`processes:`, `adrs:` and `open_questions:` lists, carried as deterministic JSON in <properties> on <model>
(`aea.processes`, `aea.adrs`, `aea.open_questions`) and merged back by `id` into the layer files that held them.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_xml_roundtrip_v311.py"""

import copy
import datetime as dt
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_xml = sys.modules["aea_xml"]
NS = aea_model.ARCHIMATE_NS
A = {"a": NS}
SECTIONS = ("processes", "adrs", "open_questions")
LEGACY_GOVERNANCE_KEYS = ("trust_zone", "maturity", "criticality", "owner", "change_ref", "code", "basis")  # v3.1.0

PROCESSES = [
    {"id": "PR1", "name": "Account opening end to end", "level": "L1", "owner": "Head of Retail", "capabilities": ["cap-onboarding"],
     "steps": [{"name": "Capture application", "lane": "Customer"},
               {"name": "Screen applicant", "lane": "Operations",
                "decision_point": {"question": "Sanctions hit?", "branches": [{"when": "yes", "goto": "Escalate"}, {"when": "no", "goto": "Approve"}]}}],
     "lanes": ["Customer", "Operations"]},
    {"id": "PR2", "name": "Verify identity", "level": "L2", "parent": "PR1", "state": "target", "capabilities": ["cap-kyc"],
     "applications": [], "description": "Checks documents — and liveness"},
]
ADRS = [
    {"id": "ADR1", "title": "Stream identity verdicts as events", "status": "accepted", "date": dt.date(2026, 3, 1),
     "review_date": dt.date(2030, 3, 1), "governs": ["cap-kyc", "cap-onboarding"], "principles": ["pri-events"],
     "decision": "Publish verdicts on the event bus", "context": "Several consumers poll today",
     "options_considered": [{"name": "Events", "status": "selected", "rationale": "decoupled"},
                            {"name": "Polling", "status": "rejected", "rationale": "load", "trade_offs": "simpler"}],
     "history": [{"to": "proposed", "date": "2026-02-01", "by": "Architect"}, {"from": "proposed", "to": "under_review", "date": "2026-02-15"},
                 {"from": "under_review", "to": "accepted", "date": "2026-03-01"}]},
    {"id": "ADR2", "title": "Keep onboarding in-house", "status": "proposed"},
]
STRATEGY_QUESTION = {"about": "cap-onboarding", "question": "Who signs off the target state?", "owner": "Head of Retail", "status": "open"}


def sensitive_model() -> dict:
    """The valid model with `pii` and `data_classification` top level and under `attributes` (and on a relationship),
    processes, ADRs and open questions in more than one layer."""
    model = base.valid_model()
    strategy, motivation, business = model["strategy"], model["motivation"], model["business"]
    strategy["elements"][0].update({"pii": True, "data_classification": "confidential"})
    strategy["elements"][1]["attributes"] = {"pii": False, "data_classification": "restricted"}
    strategy["relationships"][0]["data_classification"] = "internal"
    strategy["open_questions"] = [dict(STRATEGY_QUESTION)]
    motivation["elements"].append({"id": "pri-events", "type": "Principle", "name": "Event first", "source": "vision 1"})
    motivation["adrs"] = copy.deepcopy(ADRS)
    business["processes"] = copy.deepcopy(PROCESSES)
    business["open_questions"].append({"id": "OQ7", "about": "proc-open-account", "question": "Is the branch channel in scope?", "owner": "Ops"})
    return model


def without_sections(model: dict) -> dict:
    for data in model.values():
        for key in SECTIONS:
            data.pop(key, None)
    return model


class XmlRoundTripV311Test(unittest.TestCase):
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
        self.write(sensitive_model())

    def tearDown(self):
        self.tmp.cleanup()

    def layers(self, repo) -> dict:
        return {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) or {} for p in sorted((repo / "model").glob("*.yaml"))}

    def round_trip(self):
        xml = self.export()
        fresh = self.fresh_repo()
        code, result = self.import_xml(xml, repo=fresh)
        self.assertEqual(code, 0, result)
        return xml, fresh, result

    def assert_check_clean(self, repo):
        code, check = self.run_cli("check", "--repository", str(repo))
        self.assertEqual(code, 0, check)
        self.assertEqual([f for f in check["findings"] if f["severity"] == "error"], [])

    def section_property(self, xml: Path, name: str):
        """(the parsed tree, the <value> node of the model property `name`)."""
        tree = ET.parse(xml)
        ref = {n: i for _, i, n, _ in aea_xml.MODEL_SECTIONS}[name]
        return tree, tree.getroot().find(f"a:properties/a:property[@propertyDefinitionRef='{ref}']/a:value", A)

    def edited(self, xml: Path, name: str, edit) -> str:
        """The export with the JSON of model property `name` replaced by edit(records) (or by edit's text)."""
        tree, node = self.section_property(xml, name)
        result = edit(json.loads(node.text))
        node.text = result if isinstance(result, str) else json.dumps(result)
        return ET.tostring(tree.getroot(), encoding="unicode")

    # ------------------------------------------------------------ byte for byte without the new content

    def legacy_export(self) -> bytes:
        """What v3.1.0 exported for the current model: the same code with the v3.1.0 governance keys and no sections."""
        saved = (aea_xml.GOVERNANCE_KEYS, aea_xml.KEPT_KEYS, aea_xml.MODEL_SECTIONS)
        try:
            aea_xml.GOVERNANCE_KEYS = LEGACY_GOVERNANCE_KEYS
            aea_xml.KEPT_KEYS = LEGACY_GOVERNANCE_KEYS + tuple(k for k in aea_xml.EVIDENCE_KEYS if k not in LEGACY_GOVERNANCE_KEYS)
            aea_xml.MODEL_SECTIONS = ()
            return self.export().read_bytes()
        finally:
            aea_xml.GOVERNANCE_KEYS, aea_xml.KEPT_KEYS, aea_xml.MODEL_SECTIONS = saved

    def test_export_without_new_fields_is_byte_identical_to_v310(self):
        for model in (without_sections(base.valid_model()), without_sections(base.ImportArchimateTest.rich_model())):
            with self.subTest(elements=len(model["strategy"]["elements"])):
                self.write(model)
                current = self.export().read_bytes()
                self.assertEqual(current, self.legacy_export())
                root = ET.fromstring(current)
                self.assertEqual([c.tag.split("}", 1)[1] for c in root], ["name", "documentation", "elements", "relationships", "propertyDefinitions"])
                self.assertNotIn(b"pd-aea-", current)
                self.assertNotIn(b"pd-pii", current)
                self.assertNotIn(b"data-classification", current)

    def test_empty_section_lists_add_nothing(self):
        model = without_sections(base.valid_model())
        model["business"].update({"processes": [], "adrs": [], "open_questions": []})
        self.write(model)
        self.assertNotIn(b"<properties>\n    <property propertyDefinitionRef=\"pd-aea-", self.export().read_bytes())
        self.assertEqual(self.export().read_bytes(), self.legacy_export())

    # ------------------------------------------------------------ pii and data_classification

    def test_sensitivity_definitions_are_typed(self):
        root = ET.parse(self.export()).getroot()
        defs = {d.get("identifier"): (d.findtext("a:name", namespaces=A), d.get("type")) for d in root.iterfind("a:propertyDefinitions/a:propertyDefinition", A)}
        self.assertEqual(defs["pd-pii"], ("pii", "boolean"))
        self.assertEqual(defs["pd-data-classification"], ("data_classification", "string"))
        self.assertEqual(defs["pd-attr-pii"], ("attributes.pii", "string"))  # the same key under attributes stays apart
        self.assertEqual(defs["pd-attr-data-classification"], ("attributes.data_classification", "string"))

    def test_pii_and_data_classification_round_trip_where_they_were(self):
        xml, fresh, result = self.round_trip()
        self.assertEqual(result["ignored_properties"], [])
        cap = self.element("cap-onboarding", fresh)
        self.assertIs(cap["pii"], True)
        self.assertEqual(cap["data_classification"], "confidential")
        self.assertNotIn("attributes", cap)
        kyc = self.element("cap-kyc", fresh)
        self.assertNotIn("pii", kyc)
        self.assertEqual(kyc["attributes"], {"pii": False, "data_classification": "restricted"})
        self.assertIs(kyc["attributes"]["pii"], False)
        composed = next(r for r in self.layers(fresh)["strategy"]["relationships"] if r["type"] == "composition" and r["target"] == "cap-kyc")
        self.assertEqual(composed["data_classification"], "internal")
        self.assertEqual(xml.read_bytes(), self.export(fresh).read_bytes())

    # ------------------------------------------------------------ processes, adrs, open_questions

    def test_export_writes_model_properties_before_elements(self):
        xml = self.export()
        root = ET.parse(xml).getroot()
        self.assertEqual([c.tag.split("}", 1)[1] for c in root][:4], ["name", "documentation", "properties", "elements"])
        refs = [p.get("propertyDefinitionRef") for p in root.iterfind("a:properties/a:property", A)]
        self.assertEqual(refs, ["pd-aea-processes", "pd-aea-adrs", "pd-aea-open-questions"])
        defs = {d.get("identifier"): (d.findtext("a:name", namespaces=A), d.get("type")) for d in root.iterfind("a:propertyDefinitions/a:propertyDefinition", A)}
        self.assertEqual((defs["pd-aea-processes"], defs["pd-aea-adrs"], defs["pd-aea-open-questions"]),
                         (("aea.processes", "string"), ("aea.adrs", "string"), ("aea.open_questions", "string")))
        _, node = self.section_property(xml, "aea.adrs")
        self.assertEqual(json.loads(node.text)[0]["date"], "2026-03-01")
        self.assertEqual(node.text, aea_xml.canonical_json(json.loads(node.text)))  # deterministic: sorted keys, no ASCII escapes
        _, node = self.section_property(xml, "aea.processes")
        self.assertIn("—", node.text)

    def test_sections_round_trip_into_their_layers_with_types(self):
        xml, fresh, result = self.round_trip()
        self.assertEqual([p["id"] for p in result["processes_added"]], ["PR1", "PR2"])
        self.assertEqual([a["id"] for a in result["adrs_added"]], ["ADR1", "ADR2"])
        self.assertEqual(len(result["open_questions_added"]), 3)
        self.assertEqual(result["summary"]["processes_added"], 2)
        layers, source = self.layers(fresh), sensitive_model()
        for layer, data in source.items():
            for key in SECTIONS:
                self.assertEqual(layers[layer].get(key) or [], data.get(key) or [], (layer, key))
        adr = layers["motivation"]["adrs"][0]
        self.assertIsInstance(adr["date"], dt.date)  # YYYY-MM-DD read back as a date, as YAML first parsed it
        self.assertIsInstance(adr["history"][0]["date"], str)  # history dates stay the text they were
        self.assertEqual(layers["business"]["processes"][0]["steps"][1]["decision_point"]["branches"][0], {"when": "yes", "goto": "Escalate"})
        self.assertEqual(layers["strategy"]["open_questions"], [STRATEGY_QUESTION])
        self.assert_check_clean(fresh)
        self.assertEqual(xml.read_bytes(), self.export(fresh).read_bytes())  # the second export is byte for byte the first

    def test_re_import_is_idempotent(self):
        xml, fresh, _ = self.round_trip()
        for repo in (self.repo, fresh):
            with self.subTest(repo=repo.name):
                before = {p.name: p.read_bytes() for p in (repo / "model").glob("*.yaml")}
                code, result = self.import_xml(xml, repo=repo)
                self.assertEqual(code, 0, result)
                for key in SECTIONS:
                    self.assertEqual((result[f"{key}_added"], result[f"{key}_updated"]), ([], []), key)
                self.assertEqual((len(result["processes_skipped"]), len(result["adrs_skipped"]), len(result["open_questions_skipped"])), (2, 2, 3))
                self.assertEqual((result["added"], result["updated"], result["relationships_updated"], result["changed_files"]), ([], [], [], []))
                self.assertEqual({p.name: p.read_bytes() for p in (repo / "model").glob("*.yaml")}, before)

    def test_changed_records_update_in_place(self):
        xml = self.export()

        def adr(records):
            records[1]["status"] = "accepted"
            return records

        def process(records):
            records[0]["steps"][0]["lane"] = "Branch"
            return records

        def question(records):
            for r in records:
                if r.get("id") == "OQ7":
                    r["owner"] = "Head of Channels"
                if r.get("question") == STRATEGY_QUESTION["question"]:
                    r["status"] = "answered"
            return records

        for name, edit, section, expected in (
                ("aea.adrs", adr, "adrs", [{"id": "ADR2", "layer": "motivation", "changes": {"status": {"from": "proposed", "to": "accepted"}}}]),
                ("aea.processes", process, "processes", None),
                ("aea.open_questions", question, "open_questions", None)):
            with self.subTest(section=section):
                code, result = self.import_xml(self.edited(xml, name, edit))
                self.assertEqual(code, 0, result)
                self.assertEqual(result[f"{section}_added"], [])
                if expected:
                    self.assertEqual(result[f"{section}_updated"], expected)
                xml = self.export()
        layers = self.layers(self.repo)
        self.assertEqual(layers["motivation"]["adrs"][1]["status"], "accepted")
        self.assertEqual(layers["motivation"]["adrs"][0]["date"], dt.date(2026, 3, 1))  # an untouched record keeps its YAML types
        self.assertEqual(layers["business"]["processes"][0]["steps"][0]["lane"], "Branch")
        self.assertEqual(next(q for q in layers["business"]["open_questions"] if q.get("id") == "OQ7")["owner"], "Head of Channels")
        self.assertEqual(layers["strategy"]["open_questions"][0]["status"], "answered")
        self.assert_check_clean(self.repo)

    def test_update_reports_the_changed_keys(self):
        text = self.edited(self.export(), "aea.processes", lambda rs: [{**rs[0], "owner": "COO"}, rs[1]])
        code, result = self.import_xml(text, "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["processes_updated"], [{"id": "PR1", "layer": "business", "changes": {"owner": {"from": "Head of Retail", "to": "COO"}}}])
        self.assertEqual(result["changed_files"], ["model/business.yaml"])

    def test_new_record_without_layer_goes_to_the_sections_usual_layer(self):
        text = self.edited(self.export(), "aea.adrs", lambda rs: rs + [{"id": "ADR3", "title": "Retire batch KYC", "status": "proposed"}])
        code, result = self.import_xml(text)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["adrs_added"], [{"id": "ADR3", "layer": "motivation"}])
        self.assertEqual(self.layers(self.repo)["motivation"]["adrs"][-1], {"id": "ADR3", "title": "Retire batch KYC", "status": "proposed"})

    # ------------------------------------------------------------ malformed payloads

    def test_malformed_payloads_are_intake_errors(self):
        xml = self.export()
        cases = (
            ("aea.processes", lambda rs: "[{not json", "aea.processes: is not valid JSON"),
            ("aea.adrs", lambda rs: {"id": "ADR1"}, "aea.adrs: must be a JSON list of adrs records, not dict"),
            ("aea.adrs", lambda rs: rs + [{"title": "no id", "status": "proposed"}], "aea.adrs[2]: lacks a non-empty text `id`"),
            ("aea.processes", lambda rs: rs + ["PR9"], "aea.processes[2]: must be a JSON object"),
            ("aea.processes", lambda rs: rs + [dict(rs[0])], "aea.processes[2]: id 'PR1' appears twice"),
            ("aea.open_questions", lambda rs: rs + [{"about": "cap-kyc"}], "aea.open_questions[3]: an open question needs non-empty `question` text"),
            ("aea.processes", lambda rs: [{**rs[0], "_layer": "nowhere"}], "aea.processes[0]: `_layer` is 'nowhere', not a layer in the rule pack"),
        )
        before = {p.name: p.read_bytes() for p in (self.repo / "model").glob("*.yaml")}
        for name, edit, message in cases:
            with self.subTest(message=message):
                code, result = self.import_xml(self.edited(xml, name, edit))
                self.assertEqual(code, 2, result)
                self.assertFalse(result["ok"])
                self.assertTrue(any(message in p for p in result["problems"]), result["problems"])
        self.assertEqual({p.name: p.read_bytes() for p in (self.repo / "model").glob("*.yaml")}, before)  # nothing written

    def test_plan_raises_intake_error_without_a_traceback(self):
        text = self.edited(self.export(), "aea.adrs", lambda rs: "not json")
        pack, model, _ = aea_model.load(str(self.repo), None)
        root = ET.fromstring(text.encode("utf-8"))
        with self.assertRaises(aea_model.IntakeError) as caught:
            aea_xml.plan_import_archimate(model, pack, root, NS, "edited.xml")
        self.assertEqual(len(caught.exception.problems), 1)
        self.assertIn("aea.adrs: is not valid JSON", caught.exception.problems[0])

    def test_foreign_model_properties_are_ignored(self):
        tree = ET.parse(self.export())
        root = tree.getroot()
        prop = ET.SubElement(root.find("a:properties", A), f"{{{NS}}}property", {"propertyDefinitionRef": "pd-x"})
        ET.SubElement(prop, f"{{{NS}}}value").text = "Archi"
        definition = ET.SubElement(root.find("a:propertyDefinitions", A), f"{{{NS}}}propertyDefinition", {"identifier": "pd-x", "type": "string"})
        ET.SubElement(definition, f"{{{NS}}}name").text = "tool"
        code, result = self.import_xml(ET.tostring(root, encoding="unicode"), "--dry-run")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["ignored_properties"], [{"model": "id-aea-model", "property": "tool", "reason": "not a model-level section the exchange file can set"}])


class XmlModuleBoundaryV311Test(unittest.TestCase):
    def test_module_stays_small_lf_and_free_of_aea_model(self):
        script = base.SCRIPT.with_name("aea_xml.py")
        raw = script.read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertLess(raw.count(b"\n"), 800)
        self.assertNotRegex(raw.decode("utf-8"), r"(?m)^\s*(?:import|from)\s+aea_model\b")
        self.assertEqual(aea_xml.GOVERNANCE_KEYS[-2:], ("pii", "data_classification"))


if __name__ == "__main__":
    unittest.main()

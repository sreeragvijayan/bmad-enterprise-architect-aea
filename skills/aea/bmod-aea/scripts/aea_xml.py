#!/usr/bin/env python3
"""aea_xml: the Open Group ArchiMate® Model Exchange File Format for the aea architecture model.

`aea_model.py export --format archimate-xml` and `aea_model.py import-archimate` load this file from beside themselves.
`archimate_xml` writes the model's elements and relationships (no diagrams) as ArchiMate® 3.2 exchange XML in the
http://www.opengroup.org/xsd/archimate/3.0/ namespace; `plan_import_archimate` reads such a file (3.0, 3.1 or 3.2
namespace, as `export`, Archi or Sparx EA write it) back into additions and updates to model/*.yaml.

The round trip is lossless for what the model holds beside an element's name, type and documentation: the TOGAF®
entity, `source`, `gap`, `gap_note`, a relationship's `basis`, the business case fields, every `attributes` key, and
the governance keys (`trust_zone`, `maturity`, `criticality`, `owner`, `change_ref`, `code`, `basis`, and the v3.1.1
sensitivity keys `pii` and `data_classification`) and the v2.1
evidence fields (`evidence`, `validation`, `evidence_as_of`, `verified_by`, `verified_date`), each restored
where the model kept it, top level or under `attributes`. A top-level governance key is written as a typed
`<propertyDefinition identifier="pd-<key>">`; an attribute as `pd-attr-<key>` (named `attributes.<key>` when the same
key is also used top level), so the import never moves a value from one to the other. A property another tool wrote
under a governance name goes where the model already holds that key, else under `attributes`.

The model-level `processes:`, `adrs:` and `open_questions:` lists travel as deterministic JSON in <properties> on
<model> (`aea.processes`, `aea.adrs`, `aea.open_questions`), each record tagged `_layer` with the layer file holding
it; a model without them exports byte for byte as before. The import merges them back by `id` (an open question
without one by `about` and `question`): added, updated in place, or skipped when unchanged.

`core` is the aea_model namespace (its helper functions and constants), bound once by `bind` so this module never
imports aea_model. Standard library and PyYAML only.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import yaml

ARCHIMATE_NS = "http://www.opengroup.org/xsd/archimate/3.0/"  # the exchange schema's namespace for 3.0, 3.1 and 3.2
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
ARCHIMATE_NAMESPACE = re.compile(r"^http://www\.opengroup\.org/xsd/archimate/3\.[0-9]/$")  # 3.0 and 3.1 use .../3.0/; some 3.2 tools write 3.1/ or 3.2/
EXCHANGE_PROPERTIES = ("togaf_entity", "source", "gap", "gap_note", "basis")  # the properties `export` always defines beside `attributes`
# Governance and model metadata kept across the round trip, top level or under `attributes`, on elements and relationships.
GOVERNANCE_KEYS = ("trust_zone", "maturity", "criticality", "owner", "change_ref", "code", "basis", "pii", "data_classification")
# Model-level sections carried as JSON in <properties> on <model>: (section, property definition identifier, its name, the
# layer a new record goes to when the JSON names none). Each record carries `_layer`, the layer file that holds it.
MODEL_SECTIONS = (("processes", "pd-aea-processes", "aea.processes", "business"), ("adrs", "pd-aea-adrs", "aea.adrs", "motivation"),
                  ("open_questions", "pd-aea-open-questions", "aea.open_questions", "business"))
SECTION_LAYER_KEY = "_layer"
SECTION_DATE_KEYS = ("date", "review_date")  # a record's top-level YYYY-MM-DD text under these keys reads back as a date
# v2.1 evidence and provenance fields (aea_evidence.EVIDENCE_FIELDS, set by `bind`), kept across the round trip exactly as
# the governance keys are; the two dates are typed `date` property definitions and read back as dates.
EVIDENCE_KEYS: tuple = ()
EVIDENCE_DATE_KEYS = ("evidence_as_of", "verified_date")
KEPT_KEYS: tuple = GOVERNANCE_KEYS  # GOVERNANCE_KEYS + EVIDENCE_KEYS once bound
STRUCTURAL_KEYS = ("id", "type", "name", "description", "label", "access", "order", "initiative", "initiatives", "attributes", "target")  # the XML carries these, or the exchange cannot
ELEMENT_TOP_KEYS: tuple = ("togaf_entity", "source", "gap", "gap_note")  # restored as top-level element fields; `bind` adds BUSINESS_FIELDS
# Where tools other than `export` keep a property's definition: 3.x `propertyDefinitions`, and the 2.1 `propertydefs`
# some Sparx EA exports still write; a property names its definition with one of PROPERTY_REFS.
DEFINITION_PATHS = ("propertyDefinitions/propertyDefinition", "propertyDefinitions/propertyDef", "propertydefs/propertydef")
PROPERTY_REFS = ("propertyDefinitionRef", "propertyDefRef", "identifierRef", "identifierref")
PROPERTY_TYPES = ("string", "boolean", "currency", "date", "time", "number")

core = None  # the aea_model namespace, set by bind()


class _Namespace:
    """Attribute access to a module's globals, read at call time so names defined after `bind` resolve."""

    def __init__(self, names: dict):
        self._names = names

    def __getattr__(self, name):
        try:
            return self._names[name]
        except KeyError:
            raise AttributeError(name) from None


def bind(namespace) -> None:
    """Hands this module the aea_model helpers and constants it uses: its globals() (read live) or any namespace object."""
    global core, ELEMENT_TOP_KEYS, EVIDENCE_KEYS, KEPT_KEYS
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace
    ELEMENT_TOP_KEYS = ("togaf_entity", "source", "gap", "gap_note") + tuple(core.BUSINESS_FIELDS)
    EVIDENCE_KEYS = tuple(getattr(core, "EVIDENCE_FIELDS", ()))
    KEPT_KEYS = GOVERNANCE_KEYS + tuple(k for k in EVIDENCE_KEYS if k not in GOVERNANCE_KEYS)


# ---------------------------------------------------------------- export


def xml_id(prefix: str, value: str) -> str:
    return f"id-{prefix}{value}"


def text_child(parent, tag: str, text: str):
    child = ET.SubElement(parent, f"{{{ARCHIMATE_NS}}}{tag}", {XML_LANG: "en"})
    child.text = text
    return child


def kebab(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(key).lower()).strip("-") or "x"


def attribute_property_ids(items: list[dict]) -> dict[str, str]:
    """One exchange property definition per `attributes` key, sorted by key: `pd-attr-<key as kebab-case>`, with a
    hash suffix when two keys come out the same."""
    ids, used = {}, set()
    for key in sorted({k for item in items for k in core.exported_attributes(item)}):
        identifier = f"pd-attr-{kebab(key)}"
        if identifier in used:
            identifier += "-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:6]
        used.add(identifier)
        ids[key] = identifier
    return ids


def governance_values(item: dict) -> dict:
    """The governance and evidence keys an element or relationship holds at the top level, in KEPT_KEYS order, without empty values."""
    return {k: item[k] for k in KEPT_KEYS if item.get(k) not in (None, "", [], {})}


def property_type(values: list, key: str | None = None) -> str:
    """The exchange data type of a property definition: date for an evidence date, boolean or number when every value
    is one, else string."""
    if key in EVIDENCE_DATE_KEYS:
        return "date"
    if values and all(isinstance(v, bool) for v in values):
        return "boolean"
    if values and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
        return "number"
    return "string"


def json_default(value):
    """JSON for what YAML parses beyond JSON's own types: a date or time as ISO text, anything else as text."""
    return value.isoformat() if isinstance(value, (dt.date, dt.time)) else str(value)


def canonical_json(value) -> str:
    """Deterministic JSON text: keys sorted, non-ASCII kept, dates as YYYY-MM-DD."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=json_default)


def section_records(model, section: str) -> list[dict]:
    """A model-level section's records as the repository's own layer files hold them (never an include's), layer by
    layer in name order, each tagged with SECTION_LAYER_KEY."""
    records = []
    for layer in sorted(getattr(model, "files", None) or {}):
        data = model.files[layer]
        items = data.get(section) if isinstance(data, dict) else None
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict):
                records.append({SECTION_LAYER_KEY: layer, **{k: v for k, v in item.items() if k != SECTION_LAYER_KEY}})
    return records


def archimate_xml(model, pack, model_name: str) -> bytes:
    ET.register_namespace("", ARCHIMATE_NS)
    ET.register_namespace("xsi", XSI_NS)
    q = lambda tag: f"{{{ARCHIMATE_NS}}}{tag}"
    xsi_type = f"{{{XSI_NS}}}type"
    prop_keys = EXCHANGE_PROPERTIES
    items = list(model.elements.values()) + model.relationships
    governed = defaultdict(list)  # top-level governance key -> its values, for the definitions export writes and types
    for item in items:
        for key, value in governance_values(item).items():
            governed[key].append(value)
    extra_keys = tuple(k for k in KEPT_KEYS if k in governed and k not in prop_keys)  # defined only when used: older exports stay byte for byte
    prop_ids = {k: f"pd-{k.replace('_', '-')}" for k in prop_keys + extra_keys}
    reserved = set(prop_keys) | set(extra_keys)
    attr_ids = attribute_property_ids(items)

    def properties(parent, values: dict, item: dict):
        values = {k: v for k, v in values.items() if v not in (None, "")}
        values.update({k: v for k, v in governance_values(item).items() if k not in values})
        extra = core.exported_attributes(item)
        if not values and not extra:
            return
        props = ET.SubElement(parent, q("properties"))
        for key in prop_keys + extra_keys:
            if key in values:
                prop = ET.SubElement(props, q("property"), {"propertyDefinitionRef": prop_ids[key]})
                text_child(prop, "value", core.attribute_value(values[key], "; "))
        for key, value in extra.items():  # in the YAML's order
            prop = ET.SubElement(props, q("property"), {"propertyDefinitionRef": attr_ids[key]})
            text_child(prop, "value", core.attribute_value(value, "; "))

    root = ET.Element(q("model"), {"identifier": "id-aea-model"})
    text_child(root, "name", model_name)
    text_child(root, "documentation", "Generated by aea_model.py from the aea YAML model (TOGAF® Standard, 10th Edition content metamodel entities mapped to ArchiMate® 3.2 element types).")
    sections = [(identifier, name, section_records(model, section)) for section, identifier, name, _ in MODEL_SECTIONS]
    sections = [s for s in sections if s[2]]  # none: no <properties> on <model>, so older exports stay byte for byte
    if sections:
        props = ET.SubElement(root, q("properties"))
        for identifier, _, records in sections:
            prop = ET.SubElement(props, q("property"), {"propertyDefinitionRef": identifier})
            text_child(prop, "value", canonical_json(records))
    elements = ET.SubElement(root, q("elements"))
    for eid in sorted(model.elements):
        el = model.elements[eid]
        node = ET.SubElement(elements, q("element"), {"identifier": xml_id("", eid), xsi_type: core.archimate_type(el, pack).replace(" ", "")})
        text_child(node, "name", el.get("name") or eid)
        if el.get("description"):
            text_child(node, "documentation", el["description"])
        properties(node, {"togaf_entity": el["type"], "source": el.get("source"), "gap": el.get("gap"), "gap_note": el.get("gap_note")}, el)
    relationships = ET.SubElement(root, q("relationships"))
    used = defaultdict(int)
    for rel in sorted(model.relationships, key=lambda r: (r["source"], r["type"], r["target"], r.get("label") or "", r.get("access") or "")):
        key = f"{rel['source']}|{rel['type']}|{rel['target']}|{rel.get('label') or ''}" + (f"|{rel['access']}" if rel.get("access") else "")
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
        used[digest] += 1
        rid = xml_id("r-", digest + (f"-{used[digest]}" if used[digest] > 1 else ""))
        attributes = {"identifier": rid, "source": xml_id("", rel["source"]), "target": xml_id("", rel["target"]), xsi_type: rel["type"].capitalize()}
        if rel["type"] == "access" and rel.get("access"):
            attributes["accessType"] = core.ACCESS_TYPES[rel["access"]]  # absent: the exchange schema's default, Access
        node = ET.SubElement(relationships, q("relationship"), attributes)
        if rel.get("label"):
            text_child(node, "name", rel["label"])
        properties(node, {"basis": rel.get("basis")}, rel)
    definitions = ET.SubElement(root, q("propertyDefinitions"))
    for key in prop_keys + extra_keys:
        typed = property_type(governed[key], key) if key in extra_keys else "string"
        definition = ET.SubElement(definitions, q("propertyDefinition"), {"identifier": prop_ids[key], "type": typed})
        text_child(definition, "name", key)
    for key, identifier in attr_ids.items():
        definition = ET.SubElement(definitions, q("propertyDefinition"), {"identifier": identifier, "type": "string"})
        text_child(definition, "name", f"attributes.{key}" if key in reserved else key)  # never two definitions with one name
    for identifier, name, _ in sections:
        text_child(ET.SubElement(definitions, q("propertyDefinition"), {"identifier": identifier, "type": "string"}), "name", name)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def run_export(args) -> int:
    pack, model, findings = core.load(args.repository, args.rule_pack)
    core.check_elements(model, pack, None, findings)
    core.check_relationships(model, pack, None, findings)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model fails `check`; fix its errors before exporting", "findings": errors}, indent=2))
        return 1
    out = Path(args.out) if args.out else Path(args.repository) / "exports" / "archimate-model.xml"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(archimate_xml(model, pack, args.name))
    except OSError as exc:
        raise core.InputError(f"cannot write export {out}: {exc}") from exc
    print(json.dumps({"ok": True, "format": args.format, "written": str(out), "elements": len(model.elements), "relationships": len(model.relationships)}, indent=2))
    return 0


# ---------------------------------------------------------------- import-archimate


def exchange_text(node, tag: str, ns: str) -> str | None:
    """The text of a `name` or `documentation` child (several languages: the English one, else the first), stripped."""
    children = node.findall(f"{{{ns}}}{tag}")
    if not children:
        return None
    chosen = next((c for c in children if (c.get(XML_LANG) or "").lower().startswith("en")), children[0])
    text = "".join(chosen.itertext()).strip()
    return text or None


def exchange_scalar(text: str):
    """A property value as YAML would type it: true/false, a whole number without a leading zero, a decimal, else text."""
    if text.lower() in ("true", "false"):
        return text.lower() == "true"
    if re.fullmatch(r"-?(?:0|[1-9]\d*)", text):
        return int(text)
    if re.fullmatch(r"-?(?:0|[1-9]\d*)\.\d+", text):
        return float(text)
    return text


def typed_value(text: str, data_type: str, key: str | None = None):
    """A top-level governance value read back by its definition's type: text stays text, so `code: "042"` or a numeric
    looking change reference survives; boolean and number definitions are typed as YAML would type them, and an
    evidence date (`evidence_as_of`, `verified_date`) as a date when it is a real YYYY-MM-DD date."""
    if key in EVIDENCE_DATE_KEYS and data_type == "date":
        try:
            return dt.date.fromisoformat(text) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else text
        except ValueError:
            return text
    return exchange_scalar(text) if data_type in ("boolean", "number") else text


def kept_value(existing, text: str):
    """The model's own value when the exchange text is what `export` writes for it (so a list or number survives a round
    trip unchanged), else the text typed as YAML would type it."""
    if existing is not None and core.attribute_value(existing, "; ") == text:
        return existing
    return exchange_scalar(text)


def read_exchange(path: Path) -> tuple[ET.Element, str]:
    try:
        raw = path.read_bytes()
    except FileNotFoundError as exc:
        raise core.InputError(f"not found: {path}") from exc
    except OSError as exc:
        raise core.InputError(f"cannot read {path}: {exc}") from exc
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise core.InputError(f"{path}: a document type declaration is not allowed in an ArchiMate® exchange file")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise core.InputError(f"malformed XML in {path}: {exc}") from exc
    ns, _, local = root.tag[1:].partition("}") if root.tag.startswith("{") else ("", "", root.tag)
    if local != "model" or not ARCHIMATE_NAMESPACE.match(ns):
        raise core.InputError(f"{path}: the root is {root.tag!r}, not an Open Group ArchiMate® Model Exchange <model> (namespace http://www.opengroup.org/xsd/archimate/3.x/)")
    return root, ns


def property_definitions(root, ns: str, problems: list) -> dict[str, dict]:
    """identifier -> {name, type, place} for each property definition, wherever the writing tool keeps them. `place` is
    `top` or `attributes` for a governance key `export` wrote (by its `pd-<key>` or `pd-attr-<key>` identifier), else None."""
    definitions = {}
    found = [d for path in DEFINITION_PATHS for d in root.findall("/".join(f"{{{ns}}}{part}" for part in path.split("/")))]
    for i, definition in enumerate(found):
        identifier = definition.get("identifier")
        if not identifier:
            problems.append(f"propertyDefinitions[{i}]: lacks the required `identifier` attribute")
            continue
        name = exchange_text(definition, "name", ns) or (definition.get("name") or "").strip() or identifier
        data_type = (definition.get("type") or "string").strip()
        place = None
        if name in KEPT_KEYS:
            if identifier == f"pd-attr-{kebab(name)}":
                place = "attributes"
            elif identifier == f"pd-{kebab(name)}":
                place = "top"
        definitions[identifier] = {"name": name, "type": data_type if data_type in PROPERTY_TYPES else "string", "place": place}
    return definitions


def exchange_properties(node, ns: str, definitions: dict, at: str, problems: list) -> list[tuple[dict, str]]:
    """(property definition, value text) for each <property> of an element or relationship, in document order."""
    found = []
    for i, prop in enumerate(node.findall(f"{{{ns}}}properties/{{{ns}}}property")):
        ref = next((prop.get(a) for a in PROPERTY_REFS if prop.get(a)), None)
        if not ref:
            problems.append(f"{at}: property {i + 1} lacks the required `propertyDefinitionRef` attribute")
            continue
        if ref not in definitions:
            problems.append(f"{at}: property {i + 1} refers to property definition {ref!r}, which <propertyDefinitions> does not define")
            continue
        value = exchange_text(prop, "value", ns)
        if value is None and prop.get("value"):  # some exporters write the value as an attribute
            value = prop.get("value").strip() or None
        if value is not None:
            found.append((definitions[ref], value))
    return found


def governance_place(definition: dict, item: dict | None) -> str:
    """Where a governance property goes: where `export` said it came from; else where the model already holds the key
    (an update); else under `attributes`, the free map every tool's properties may land in."""
    if definition["place"]:
        return definition["place"]
    key = definition["name"]
    if item is not None:
        if item.get(key) not in (None, ""):
            return "top"
        if key in core.attributes_of(item):
            return "attributes"
    return "attributes"


def archimate_togaf(pack) -> dict[str, str]:
    """ArchiMate® element type (no spaces) -> the first TOGAF® entity mapped to it, in rule pack order."""
    mapping = {}
    for togaf, entry in pack.elements.items():
        mapping.setdefault(str(entry["archimate"]).replace(" ", ""), togaf)
    return mapping


def section_key(section: str, record: dict) -> tuple:
    """What a model-level record is matched by: its `id`; an open question without one by (about, question)."""
    if section == "open_questions" and record.get("id") in (None, ""):
        return ("question", record.get("about") or "model", record.get("question"))
    return ("id", record.get("id"))


def section_record_problem(section: str, record, pack) -> str | None:
    """Why one record of an `aea.<section>` property cannot be imported, or None."""
    if not isinstance(record, dict):
        return "must be a JSON object"
    if section == "open_questions":
        if not (isinstance(record.get("question"), str) and record["question"].strip()):
            return "an open question needs non-empty `question` text"
        if record.get("id") not in (None, "") and not isinstance(record["id"], str):
            return "`id` must be text"
    elif not (isinstance(record.get("id"), str) and record["id"].strip()):
        return "lacks a non-empty text `id`"
    layer = record.get(SECTION_LAYER_KEY)
    if layer is not None and (not isinstance(layer, str) or layer not in pack.layers):
        return f"`{SECTION_LAYER_KEY}` is {layer!r}, not a layer in the rule pack"
    return None


def section_dates(record: dict) -> dict:
    """The record with the YYYY-MM-DD text under SECTION_DATE_KEYS read back as dates, as YAML first parsed them."""
    for key in SECTION_DATE_KEYS:
        value = record.get(key)
        if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            try:
                record[key] = dt.date.fromisoformat(value)
            except ValueError:
                pass
    return record


def merge_model_sections(plan: dict, files: dict, pack, props: list, problems: list, model_id: str | None = None) -> None:
    """Merges the `aea.processes`, `aea.adrs` and `aea.open_questions` properties on <model> into the layer files: a
    record matched by `section_key` is updated in place where the model holds it (or skipped when unchanged), a new one is
    added to the layer its `_layer` names (else the section's usual layer). Any other model property is ignored."""
    by_name = {name: (section, home) for section, _, name, home in MODEL_SECTIONS}
    for definition, text in props:
        if definition["name"] not in by_name:
            plan["ignored_properties"].append({"model": model_id, "property": definition["name"], "reason": "not a model-level section the exchange file can set"})
            continue
        section, home = by_name[definition["name"]]
        at = f"model property {definition['name']}"
        try:
            records = json.loads(text)
        except ValueError as exc:
            problems.append(f"{at}: is not valid JSON ({exc})")
            continue
        if not isinstance(records, list):
            problems.append(f"{at}: must be a JSON list of {section} records, not {type(records).__name__}")
            continue
        index = {}
        for layer, data in files.items():
            items = data.get(section) if isinstance(data, dict) else None
            for pos, item in enumerate(items if isinstance(items, list) else []):
                if isinstance(item, dict):
                    index.setdefault(section_key(section, item), (layer, items, pos))
        seen = set()
        for i, record in enumerate(records):
            problem = section_record_problem(section, record, pack)
            key = section_key(section, record) if problem is None else None
            if problem is None and key in seen:
                problem = f"{key[0]} {key[1:] if key[0] == 'question' else key[1]!r} appears twice"
            if problem:
                problems.append(f"{at}[{i}]: {problem}")
                continue
            seen.add(key)
            layer = record.pop(SECTION_LAYER_KEY, None)
            record = section_dates(record)
            ref = {"id": key[1]} if key[0] == "id" else {"about": key[1], "question": key[2]}
            if key in index:
                held, items, pos = index[key]
                old = items[pos]
                if canonical_json(old) == canonical_json(record):
                    plan[f"{section}_skipped"].append({**ref, "layer": held, "reason": "already in the model, unchanged"})
                    continue
                changes = {k: {"from": old.get(k), "to": record.get(k)} for k in sorted(set(old) | set(record)) if canonical_json(old.get(k)) != canonical_json(record.get(k))}
                items[pos] = record
                plan[f"{section}_updated"].append({**ref, "layer": held, "changes": changes})
                plan["changed"].add(held)
                continue
            layer = layer or home
            if layer not in files:
                files[layer] = yaml.safe_load(core.layer_file(layer, pack))
            data = core.layer_data(files, layer)
            if not isinstance(data.get(section), list):
                data[section] = []
            data[section].append(record)
            index[key] = (layer, data[section], len(data[section]) - 1)
            plan[f"{section}_added"].append({**ref, "layer": layer})
            plan["changed"].add(layer)


def plan_import_archimate(model, pack, root: ET.Element, ns: str, label: str) -> dict:
    """The additions and updates an exchange file makes to the raw layer files (copied, never changed in place): elements
    by id or (TOGAF® type, name), relationships by (source, type, target, label), properties restored as `export` wrote them."""
    q = lambda tag: f"{{{ns}}}{tag}"
    xsi_type = f"{{{XSI_NS}}}type"
    problems: list[str] = []
    definitions = property_definitions(root, ns, problems)
    files = copy.deepcopy(model.files)
    by_id, by_name = core.model_index(files)
    plan = {"files": files, "changed": set(), "added": [], "updated": [], "unchanged": [], "normalized": [], "duplicates": [], "types_mapped": [],
            "relationships_added": [], "relationships_updated": [], "relationships_skipped": [], "skipped": [], "ignored_properties": []}
    to_togaf = archimate_togaf(pack)
    default_source = f"ArchiMate® exchange import, {label}"
    xml_ids: dict[str, str] = {}  # exchange identifier -> model element id
    unsupported: set[str] = set()
    for i, node in enumerate(root.findall(f"{q('elements')}/{q('element')}")):
        identifier, raw_type = node.get("identifier"), node.get(xsi_type)
        at = f"elements[{i}]" + (f" ({identifier})" if identifier else "")
        missing = [a for a, v in (("identifier", identifier), ("xsi:type", raw_type)) if not v]
        if missing:
            problems.append(f"{at}: lacks the required {' and '.join(f'`{a}`' for a in missing)} attribute{'s' if len(missing) > 1 else ''}")
            continue
        if identifier in xml_ids or identifier in unsupported:
            problems.append(f"{at}: identifier {identifier!r} is used twice")
            continue
        archimate = raw_type.rsplit(":", 1)[-1]
        name = exchange_text(node, "name", ns)
        props = exchange_properties(node, ns, definitions, at, problems)
        values, attrs, governed = {}, {}, {}
        for definition, text in props:
            prop_name = definition["name"]
            if prop_name.startswith("attributes."):
                attrs[prop_name.split(".", 1)[1]] = text  # `export` names an attribute that shares a reserved name this way
            elif prop_name in KEPT_KEYS:
                attrs[(prop_name,)] = (definition, text)  # placed once the element is matched to the model, in its order
            elif prop_name in ELEMENT_TOP_KEYS:
                values[prop_name] = text
            elif prop_name in EXCHANGE_PROPERTIES or prop_name in STRUCTURAL_KEYS:
                plan["ignored_properties"].append({"element": identifier, "property": prop_name, "reason": "not an element field the exchange file can set"})
            else:
                attrs[prop_name] = text
        togaf = values.pop("togaf_entity", None)
        if togaf not in pack.elements or str(pack.elements[togaf]["archimate"]).replace(" ", "") != archimate:
            mapped = to_togaf.get(archimate)
            if mapped is None:
                unsupported.add(identifier)
                plan["skipped"].append({"element": identifier, "type": archimate, "name": name, "reason": f"ArchiMate® {archimate} has no TOGAF® entity in the rule pack"})
                continue
            plan["types_mapped"].append({"element": identifier, "archimate": archimate, "togaf": mapped, **({"togaf_entity": togaf, "reason": "not a TOGAF® entity of this ArchiMate® type in the rule pack"} if togaf else {})})
            togaf = mapped
        base = identifier[3:] if identifier.startswith("id-") and core.ID_PATTERN.match(identifier[3:]) else identifier
        eid = base if core.ID_PATTERN.match(base) else core.slug(base) or core.derived_id(togaf, name or "")
        if eid != base:
            plan["normalized"].append({"from": identifier, "to": eid})
        existing = None
        if eid in by_id:
            if by_id[eid][1].get("type") != togaf:
                problems.append(f"{at}: id {eid!r} is already a {by_id[eid][1].get('type')} in model/{by_id[eid][0]}.yaml, not a {togaf}")
                continue
            existing = eid
        elif name and by_name.get((togaf, name.casefold())):
            existing = by_name[(togaf, name.casefold())]
            plan["duplicates"].append({"id": eid, "existing": existing, "reason": f"a {togaf} named {name!r} is already in the model"})
        if existing in xml_ids.values():
            problems.append(f"{at}: is the same model element as another exchange element ({existing!r})")
            continue
        xml_ids[identifier] = existing or eid
        current_item = by_id[existing][1] if existing else None
        placed = {}
        for key, value in attrs.items():
            if not isinstance(key, tuple):
                placed[key] = value
                continue
            definition, text = value
            if governance_place(definition, current_item) == "top":
                governed[key[0]] = typed_value(text, definition["type"], key[0])
            elif key[0] not in attrs:  # an explicit `attributes.<key>` property wins
                placed[key[0]] = text
        attrs = placed
        if existing:
            layer, item = by_id[existing]
            current = core.attributes_of(item)
            entry = {"name": name, "description": exchange_text(node, "documentation", ns)}
            for key, text in values.items():
                if key in core.BUSINESS_FIELDS and item.get(key) in (None, "") and key in current:
                    attrs.setdefault(key, text)  # the model keeps this business field under `attributes`; so does the import
                else:
                    entry[key] = kept_value(item.get(key), text) if key in core.BUSINESS_FIELDS else text
            for key, value in governed.items():
                entry[key] = item[key] if item.get(key) is not None and core.attribute_value(item[key], "; ") == core.attribute_value(value, "; ") else value
            entry["attributes"] = {k: kept_value(current.get(k), v) for k, v in attrs.items()}
            fields = ("name", "description", "source", "gap", "gap_note") + tuple(core.BUSINESS_FIELDS) + tuple(k for k in KEPT_KEYS if k in governed) + ("attributes",)
            changes = core.merge_fields(item, entry, fields)
            if changes:
                plan["updated"].append({"id": existing, "type": togaf, "layer": layer, "changes": changes})
                plan["changed"].add(layer)
            else:
                plan["unchanged"].append(existing)
            continue
        layer = pack.elements[togaf]["layer"]
        if layer not in files:
            files[layer] = yaml.safe_load(core.layer_file(layer, pack))
        item = {"id": eid, "type": togaf, "name": name or eid}
        description = exchange_text(node, "documentation", ns)
        if description:
            item["description"] = description
        for key in ("gap", "gap_note"):
            if values.get(key):
                item[key] = values[key]
        item["source"] = values.get("source") or default_source
        for key in core.BUSINESS_FIELDS:
            if values.get(key):
                item[key] = exchange_scalar(values[key])
        item.update(governed)
        if attrs:
            item["attributes"] = {k: exchange_scalar(v) for k, v in attrs.items()}
        core.layer_data(files, layer)["elements"].append(item)
        by_id[eid] = (layer, item)
        by_name.setdefault((togaf, item["name"].casefold()), eid)
        plan["added"].append({"id": eid, "type": togaf, "name": item["name"], "layer": layer})
        plan["changed"].add(layer)
    names = defaultdict(set)
    for eid, (_, item) in by_id.items():
        if isinstance(item.get("name"), str):
            names[item["name"].strip().casefold()].add(eid)
    resolve = core.Resolver(by_id, {}, {n: next(iter(ids)) for n, ids in names.items() if len(ids) == 1})
    known = {}
    for data in files.values():
        for rel in (data.get("relationships") or []) if isinstance(data, dict) else []:
            if isinstance(rel, dict):
                known.setdefault(core.relationship_signature(rel), rel)
    relationship_ids = {node.get("identifier") for node in root.findall(f"{q('relationships')}/{q('relationship')}")}
    for i, node in enumerate(root.findall(f"{q('relationships')}/{q('relationship')}")):
        identifier = node.get("identifier")
        at = f"relationships[{i}]" + (f" ({identifier})" if identifier else "")
        required = {"identifier": identifier, "source": node.get("source"), "target": node.get("target"), "xsi:type": node.get(xsi_type)}
        missing = [a for a, v in required.items() if not v]
        if missing:
            problems.append(f"{at}: lacks the required {' and '.join(f'`{a}`' for a in missing)} attribute{'s' if len(missing) > 1 else ''}")
            continue
        typ = required["xsi:type"].rsplit(":", 1)[-1].lower()
        if typ not in core.RELATIONSHIP_TYPES:
            plan["relationships_skipped"].append({"relationship": identifier, "reason": f"{required['xsi:type']} is not a relationship type the model holds"})
            continue
        ends_found = {}
        for end in ("source", "target"):
            ref = required[end]
            if ref in unsupported or ref in relationship_ids:
                ends_found[end] = None
                continue
            found = xml_ids.get(ref) or resolve(ref[3:] if ref.startswith("id-") else ref) or resolve(ref)
            if found is None:
                problems.append(f"{at}: {end} {ref!r} is not an element in the exchange file, nor an element id or unique name in the model")
            ends_found[end] = found or False
        if False in ends_found.values():
            continue
        if None in ends_found.values():
            plan["relationships_skipped"].append({"relationship": identifier, "reason": "an end is a relationship or an element the import skipped"})
            continue
        s, t = ends_found["source"], ends_found["target"]
        rel = {"source": s, "type": typ, "target": t}
        if exchange_text(node, "name", ns):
            rel["label"] = exchange_text(node, "name", ns)
        access = node.get("accessType")
        if access is not None:
            modes = {v: k for k, v in core.ACCESS_TYPES.items()}
            if typ != "access" or access not in modes:
                problems.append(f"{at}: accessType {access!r} applies only to an Access relationship, as one of {', '.join(modes)}")
                continue
            rel["access"] = modes[access]
        existing = known.get(core.relationship_signature(rel))
        attrs, governed = {}, {}
        for definition, text in exchange_properties(node, ns, definitions, at, problems):
            prop_name = definition["name"]
            if prop_name == "basis":
                rel["basis"] = text
            elif prop_name.startswith("attributes."):
                attrs[prop_name.split(".", 1)[1]] = text
            elif prop_name in KEPT_KEYS:
                if governance_place(definition, existing) == "top":
                    governed[prop_name] = typed_value(text, definition["type"], prop_name)
                else:
                    attrs[prop_name] = text
            elif prop_name in EXCHANGE_PROPERTIES or prop_name in STRUCTURAL_KEYS:
                plan["ignored_properties"].append({"relationship": identifier, "property": prop_name, "reason": "not a relationship field the exchange file can set"})
            else:
                attrs[prop_name] = text
        text = f"{s} -[{typ}{':' + rel['label'] if rel.get('label') else ''}]-> {t}"
        if existing is not None:
            current = core.attributes_of(existing)
            entry = {k: rel[k] for k in ("basis", "access") if k in rel}
            for key, value in governed.items():
                entry[key] = existing[key] if existing.get(key) is not None and core.attribute_value(existing[key], "; ") == core.attribute_value(value, "; ") else value
            entry["attributes"] = {k: kept_value(current.get(k), v) for k, v in attrs.items()}
            changes = core.merge_fields(existing, entry, ("basis", "access") + tuple(k for k in KEPT_KEYS if k in governed and k != "basis") + ("attributes",))
            if changes:
                layer = next(layer for layer, data in files.items() if isinstance(data, dict) and any(r is existing for r in data.get("relationships") or []))
                plan["relationships_updated"].append({"relationship": text, "layer": layer, "changes": changes})
                plan["changed"].add(layer)
            else:
                plan["relationships_skipped"].append({"relationship": text, "reason": "already in the model, unchanged"})
            continue
        rel.update(governed)
        if attrs:
            rel["attributes"] = {k: exchange_scalar(v) for k, v in attrs.items()}
        layer = by_id[s][0]
        core.layer_data(files, layer)["relationships"].append(rel)
        known[core.relationship_signature(rel)] = rel
        plan["relationships_added"].append({"relationship": text, "layer": layer})
        plan["changed"].add(layer)
    plan.update({f"{section}_{k}": [] for section, *_ in MODEL_SECTIONS for k in ("added", "updated", "skipped")})
    merge_model_sections(plan, files, pack, exchange_properties(root, ns, definitions, "model", problems), problems, root.get("identifier"))
    if problems:
        raise core.IntakeError(label, problems)
    return plan


def run_import_archimate(args) -> int:
    repository, source = Path(args.repository), Path(args.source)
    pack, model, findings = core.load(args.repository, args.rule_pack)
    refusal = core.require_clean_model(repository, pack, model, findings, "import-archimate")
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    root, ns = read_exchange(source)
    plan = plan_import_archimate(model, pack, root, ns, source.name)
    lists = ("added", "updated", "unchanged", "duplicates", "normalized", "types_mapped", "skipped", "ignored_properties",
             "relationships_added", "relationships_updated", "relationships_skipped") + tuple(
             f"{section}_{k}" for section, *_ in MODEL_SECTIONS for k in ("added", "updated", "skipped"))
    result = {"ok": True, "dry_run": bool(args.dry_run), "source": str(source), "namespace": ns,
              "summary": {("elements_" + k if k in ("added", "updated", "unchanged", "skipped") else k): len(plan[k]) for k in lists},
              **{k: plan[k] for k in lists}}
    return core.apply_intake(repository, pack, model, plan, args.dry_run, "pre-import-archimate", result,
                             changeset_out=getattr(args, "changeset_out", None))

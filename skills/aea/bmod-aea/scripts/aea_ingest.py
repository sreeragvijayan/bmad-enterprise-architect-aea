#!/usr/bin/env python3
"""aea_ingest: the inbound discovery intake of `aea_model.py`, the `ingest` command and the intake helpers it shares.

`run_ingest` is `ingest`: it reads a JSON, YAML or CSV discovery source (`read_intake`, `csv_intake`), plans the
additions and updates it makes to the raw layer files (`plan_ingest`): each element typed as a TOGAF® entity with an
ArchiMate® element type in the rule pack, given a kebab-case id (`slug`, `derived_id`) and matched against the model by
id or by type and name, each relationship and open question resolved by id or unique name (`Resolver`). `apply_intake`
checks the merged model against the rule pack and writes only the changed layer files, after archiving model/ into
history/ (`archive_model`), or shows a unified diff on a dry run (`yaml_preview`). The `ingest-decision` return receipts
in aea_receipts.py reuse these helpers, as does `import-archimate` in aea_xml.py.

v2.6.0 brownfield reconciliation: an element's `type` may be one of the rule pack's `entity_aliases` (or a TOGAF® entity
name written in another case or with `_`/`-`), resolved by `type_resolver` and listed in the plan's `types_resolved`. A model
element may carry `aliases` (other names it is known by, distinct from the pack's `entity_aliases`); `identity_index`
indexes each existing element by type and `ident_key` of its name and aliases, so an incoming element is matched by id,
then by a unique same-type name or alias. An entry matching two or more same-type elements is not merged: it is listed in
`ambiguous` (`multiple_matches`, skipped, with the relationships and open questions that name it). A new element that only
shares a name with an element of another type (`cross_type`), or whose derived id belongs to another type and is given a
`-<n>` suffix (`id_collision`), is added and listed in `ambiguous` too. `alias_problems` (the schema of `aliases`, read when
the model loads) and `alias_conflicts` (the `alias-conflict` warnings `check` reports) are the matching model checks.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. `IntakeError` stays in
aea_model.py (it subclasses `InputError` when that module loads) and is read here as `core.IntakeError`. aea_model
re-exports every public name here, so `aea_model.run_ingest`, `core.apply_intake` in aea_xml.py and the CLI work as before.

v2.7.0 evidence-aware intake: elements may carry `evidence`, `evidence_as_of` and `validation` (written into the model) and
relationships `evidence` and `evidence_as_of`; Stage 2.2 adds `confirmed_by` (who confirmed the fact, non-empty text) to both.
An element left `validation: confirmed` with nobody named (`confirmed_by` or `verified_by`) is a plan `warnings` entry, not a
refusal, so sources written before `confirmed_by` still ingest. Stage 2.2 also holds each fact in one place: `merge_fields`
updates a top-level field in place from an incoming `attributes.<field>` instead of writing a duplicate beside it. Elements and relationships
may carry `source_excerpt` and `extraction_confidence` (reported, never written). `plan_ingest` lists every disagreement with the model on a high-signal fact in `contradictions`, read through
`core` from aea_contradictions.py; `apply_intake(..., fail_on_contradictions=True)` (`ingest --strict-contradictions`)
refuses to write them. By default the merge is unchanged and the contradictions are only reported.

Stage 2.3 persistent provenance: every write `apply_intake` makes also writes `changeset.json` into the snapshot folder
(`_build_changeset`): the command prefix, UTC timestamp, source, model fingerprints before and after, changed files, summary,
contradictions, warnings and the provenance (`source_excerpt`, `extraction_confidence`) of each added or updated entry, so the
model files stay free of provenance. `ingest --changeset-out <file.md>` (dry run or not) writes the same as a reviewable
Markdown report with the unified YAML diff (`_changeset_markdown`).
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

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
    global core
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace


# ---------------------------------------------------------------- inbound intake: ingest (v1.5)

INTAKE_TOP_KEYS = {"source", "description", "elements", "relationships", "open_questions"}
INTAKE_ELEMENT_KEYS = {"id", "type", "name", "aliases", "description", "source", "gap", "gap_note", "attributes", "initiative", "initiatives", "order",
                       "evidence", "evidence_as_of", "validation", "confirmed_by",  # v2.7.0 evidence (Stage 2.2: confirmed_by)
                       "source_excerpt", "extraction_confidence"}  # v2.7.0 provenance
INTAKE_RELATIONSHIP_KEYS = {"source", "from", "type", "relationship", "target", "to", "label", "basis", "access", "attributes", "initiative", "initiatives",
                            "evidence", "evidence_as_of", "confirmed_by", "source_excerpt", "extraction_confidence"}
INTAKE_QUESTION_KEYS = {"about", "question", "owner", "change_request", "initiative", "initiatives"}
INTAKE_CSV_COLUMNS = {"record", "id", "type", "name", "aliases", "description", "source", "gap", "gap_note", "initiative", "order",
                      "from", "relationship", "to", "label", "basis", "access", "about", "question", "owner",
                      "evidence", "evidence_as_of", "validation", "confirmed_by", "source_excerpt", "extraction_confidence"}
INTAKE_RECORDS = ("element", "relationship", "open_question")
INTAKE_HISTORY = "history"
CSV_ALIAS_SEPARATOR = ";"  # v2.6.0: the `aliases` CSV column holds several aliases separated by this
IDENTITY_AMBIGUITY_KINDS = ("multiple_matches", "cross_type", "id_collision")  # v2.6.0: the `kind` of an `ambiguous` plan entry
ALIAS_CONFLICT_RULE = "alias-conflict"  # v2.6.0: the `check` rule for element aliases that make ingest matching ambiguous
TYPE_PREFIXES = {
    "Business Capability": "cap", "Value Stream": "vs", "Course of Action": "coa", "Stakeholder": "stk", "Driver": "drv", "Goal": "goal",
    "Objective": "obj", "Principle": "pr", "Requirement": "req", "Constraint": "con", "Assessment": "asm", "Organization Unit": "ou",
    "Actor": "actor", "Role": "role", "Business Service": "bsvc", "Function": "fn", "Process": "proc", "Event": "evt", "Product": "prod",
    "Contract": "ctr", "Business Information": "binfo", "Location": "loc", "Data Entity": "data", "Logical Application Component": "app",
    "Physical Application Component": "app", "Information System Service": "asvc", "Technology Service": "tsvc",
    "Logical Technology Component": "tech", "Physical Technology Component": "node", "Application Interface": "aif",
    "Technology Interface": "tif", "Device": "dev", "Artifact": "art", "Work Package": "wp", "Deliverable": "dlv", "Plateau": "pl",
    "Gap": "gap", "Implementation Event": "iev", "Outcome": "out",
}


def slug(text) -> str:
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9]+", "-", str(text).strip().lower())).strip("-")


def derived_id(type_: str, label: str) -> str:
    prefix = TYPE_PREFIXES.get(type_) or slug(type_) or "el"
    body = slug(label)
    if len(body) > 48:
        body = body[:48].rsplit("-", 1)[0] or body[:48]
    return f"{prefix}-{body}" if body else prefix


def read_intake(path: Path, allowed: tuple) -> object:
    """A JSON, YAML or (for `ingest`) CSV intake source."""
    suffix = path.suffix.lower()
    if suffix not in allowed:
        raise core.InputError(f"--source {path}: use a {' or '.join(allowed)} file")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise core.InputError(f"not found: {path}") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise core.InputError(f"cannot read {path}: {exc}") from exc
    try:
        if suffix == ".json":
            return json.loads(text)
        if suffix in (".yaml", ".yml"):
            return core.yaml.safe_load(text)
    except (json.JSONDecodeError, core.yaml.YAMLError) as exc:
        raise core.InputError(f"invalid {suffix[1:].upper()} in {path}: {exc}") from exc
    return csv_intake(text, path)


def csv_cell(value: str):
    value = value.strip()
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    return int(value) if re.fullmatch(r"-?\d+", value) else value


def csv_intake(text: str, path: Path) -> dict:
    """One record a row: `record` (element, relationship or open_question; inferred from the filled columns when left out),
    the element columns (id, type, name, description, source, gap, gap_note, initiative, order, and attr.<key> for attributes),
    the relationship columns (from, relationship, to, label, basis, access) or the open question columns (about, question, owner)."""
    import csv
    import io
    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    unknown = [h for h in headers if h not in INTAKE_CSV_COLUMNS and not h.startswith(("attr.", "attributes."))]
    if unknown:
        raise core.IntakeError(str(path), [f"column {h!r} is not an intake column; use {', '.join(sorted(INTAKE_CSV_COLUMNS))} or attr.<key>" for h in unknown])
    data = {"elements": [], "relationships": [], "open_questions": []}
    problems = []
    for n, raw in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
        row = {k: v for k, v in row.items() if v != ""}
        if not row:
            continue
        record = row.pop("record", None) or ("relationship" if "from" in row or "to" in row else "open_question" if "question" in row else "element")
        if record not in INTAKE_RECORDS:
            problems.append(f"row {n}: `record` is {record!r}; use one of {', '.join(INTAKE_RECORDS)}")
            continue
        attrs = {k.split(".", 1)[1]: csv_cell(row.pop(k)) for k in list(row) if k.startswith(("attr.", "attributes."))}
        if record == "element":
            entry = {k: (csv_cell(v) if k == "order" else v) for k, v in row.items()}
            if "aliases" in entry:
                entry["aliases"] = [a.strip() for a in entry["aliases"].split(CSV_ALIAS_SEPARATOR) if a.strip()]
            if attrs:
                entry["attributes"] = attrs
            entry["_row"] = n
            data["elements"].append(entry)
        elif record == "relationship":
            entry = {"source" if k == "from" else "target" if k == "to" else "type" if k == "relationship" else k: v for k, v in row.items()}
            if attrs:
                entry["attributes"] = attrs
            entry["_row"] = n
            data["relationships"].append(entry)
        else:
            data["open_questions"].append({**row, "_row": n})
    if problems:
        raise core.IntakeError(str(path), problems)
    return data


def model_index(files: dict) -> tuple[dict, dict]:
    """Element id -> (layer, the element's dict in `files`), and (type, name folded) -> id, from raw layer files."""
    by_id, by_name = {}, {}
    for layer, data in files.items():
        for item in (data.get("elements") or []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                by_id.setdefault(item["id"], (layer, item))
                if isinstance(item.get("name"), str):
                    by_name.setdefault((item.get("type"), item["name"].strip().casefold()), item["id"])
    return by_id, by_name


# ---------------------------------------------------------------- brownfield reconciliation (v2.6.0)

def ident_key(text) -> str:
    """The key an element name or alias is matched by: its text stripped and case-folded (as `model_index` folds names)."""
    return str(text).strip().casefold()


def norm_type(text) -> str:
    """An entity type name for a lenient match: case-folded, with runs of spaces, `_` and `-` read as one space."""
    return re.sub(r"[\s_-]+", " ", str(text)).strip().casefold()


def type_resolver(pack: core.RulePack):
    """A function from an intake `type` to (TOGAF® entity or None, how it was resolved or None, problem or None).

    The first match wins: the entity name as written (resolved by nothing); one of the pack's `entity_aliases` as written
    (`entity_aliases`); the entity name in another case or spacing (`normalized`); an entity alias in another case or
    spacing (`entity_aliases`). An entity name always wins over an alias spelt the same way. A lenient spelling that fits
    aliases of two different entities is a problem, not a guess. Neither: (None, None, None)."""
    canonical = set(pack.elements) | set(pack.unmapped)
    aliases = getattr(pack, "entity_aliases", None) or {}
    by_norm, alias_norm = defaultdict(set), defaultdict(set)
    for entity in canonical:
        by_norm[norm_type(entity)].add(entity)
    for alias, entity in aliases.items():
        alias_norm[norm_type(alias)].add(entity)

    def resolve(type_):
        if type_ in canonical:
            return type_, None, None
        if type_ in aliases:
            return aliases[type_], "entity_aliases", None
        key = norm_type(type_)
        for found, via in ((by_norm.get(key, set()), "normalized"), (alias_norm.get(key, set()), "entity_aliases")):
            if len(found) == 1:
                return next(iter(found)), via, None
            if len(found) > 1:
                return None, None, f"`type` {type_!r} could be {', '.join(sorted(found))}; use the TOGAF® entity name"
        return None, None, None
    return resolve


def alias_list(value) -> list[str]:
    """Element aliases as stripped text, in order, repeats (by `ident_key`) and empty or non-text items left out; one
    alias given as text is a list of one; [] when absent."""
    items = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    out, held = [], set()
    for alias in items:
        if isinstance(alias, str) and alias.strip() and ident_key(alias) not in held:
            held.add(ident_key(alias))
            out.append(alias.strip())
    return out


def alias_problems(item: dict, allow_text: bool = False) -> list[str]:
    """Schema problems of an element's optional `aliases`: a list of non-empty text (an intake source may give one as
    text, `allow_text`). Absent or null: none."""
    value = item.get("aliases")
    if value is None or (allow_text and isinstance(value, str) and value.strip()):
        return []
    if not isinstance(value, list) or any(not isinstance(a, str) or not a.strip() for a in value):
        return ["`aliases` must be a list of non-empty text" + (" (or one alias as text)" if allow_text else "")]
    return []


class IdentityIndex:
    """Element identity keys (`ident_key` of each name and alias): (type, key) -> {id: "name" | "alias"} and
    key -> {(type, id)} across types. An element held by both its name and an alias under one key counts as `name`."""

    def __init__(self):
        self.by_key: dict = defaultdict(dict)
        self.by_key_any: dict = defaultdict(set)

    def add(self, eid: str, item: dict) -> None:
        type_ = item.get("type")
        if isinstance(item.get("name"), str) and item["name"].strip():
            self._put(type_, ident_key(item["name"]), eid, "name")
        if isinstance(item.get("aliases"), list):
            for alias in alias_list(item["aliases"]):
                self._put(type_, ident_key(alias), eid, "alias")

    def _put(self, type_, key: str, eid: str, how: str) -> None:
        held = self.by_key[(type_, key)]
        if held.get(eid) != "name":
            held[eid] = how
        self.by_key_any[key].add((type_, eid))

    def same_type(self, type_, keys) -> dict:
        """{id: "name" | "alias"} for every element of `type_` any of `keys` names."""
        found: dict = {}
        for key in keys:
            for eid, how in self.by_key.get((type_, key), {}).items():
                if found.get(eid) != "name":
                    found[eid] = how
        return found

    def other_types(self, type_, keys) -> list[tuple]:
        """Sorted (type, id) of the elements of other types any of `keys` names."""
        return sorted({(t, e) for key in keys for t, e in self.by_key_any.get(key, ()) if t != type_}, key=lambda p: (str(p[0]), p[1]))

    def matched_by(self, type_, eid: str, keys) -> str:
        """`name` when one of `keys` is the element's name, else `alias`."""
        return "name" if any(self.by_key.get((type_, key), {}).get(eid) == "name" for key in keys) else "alias"


def identity_index(files: dict) -> IdentityIndex:
    """The identity index of the elements in raw layer files (the first element of each id, as `model_index` keeps)."""
    index, done = IdentityIndex(), set()
    for data in files.values():
        for item in (data.get("elements") or []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"] not in done:
                done.add(item["id"])
                index.add(item["id"], item)
    return index


def merge_aliases(target: dict, incoming) -> dict | None:
    """Appends to `target`'s `aliases` each incoming alias it does not hold yet (nor has as its name); {from, to} when
    that changed anything, else None. Existing aliases keep their order."""
    before = target.get("aliases") if isinstance(target.get("aliases"), list) else None
    held = {ident_key(a) for a in alias_list(before)}
    if isinstance(target.get("name"), str):
        held.add(ident_key(target["name"]))
    add = [a for a in alias_list(incoming) if ident_key(a) not in held]
    if not add:
        return None
    target["aliases"] = list(before or []) + add
    return {"from": before, "to": target["aliases"]}


def alias_conflicts(model: core.Model) -> list[dict]:
    """`alias-conflict` warnings (none when no element carries `aliases`): an alias two elements of one type share, or an
    alias that is the name of another element of the same type. Either leaves `ingest` unable to match that text to one
    element. Aliases shared across types are not reported."""
    names, holders = defaultdict(set), defaultdict(dict)
    for eid, el in model.elements.items():
        if isinstance(el.get("name"), str) and el["name"].strip():
            names[(el.get("type"), ident_key(el["name"]))].add(eid)
        if isinstance(el.get("aliases"), list):
            for alias in alias_list(el["aliases"]):
                holders[(el.get("type"), ident_key(alias))].setdefault(eid, alias)
    findings = []
    for (type_, key), held in sorted(holders.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        ids = sorted(held)
        named = sorted(names.get((type_, key), set()) - set(ids))
        for eid in ids:
            file = model.elements[eid].get("_file")
            others = [o for o in ids if o != eid]
            if others:
                findings.append(core.finding("warning", ALIAS_CONFLICT_RULE, f"alias {held[eid]!r} is also an alias of {', '.join(others)} ({type_}); "
                                             "`ingest` cannot match it to one element", file=file, element=eid))
            if named:
                findings.append(core.finding("warning", ALIAS_CONFLICT_RULE, f"alias {held[eid]!r} is the name of {', '.join(named)} ({type_}); "
                                             "`ingest` cannot match it to one element", file=file, element=eid))
    return findings


def layer_data(files: dict, layer: str) -> dict:
    if layer not in files or not isinstance(files[layer], dict):
        files[layer] = {"layer": layer, "elements": [], "relationships": [], "open_questions": []}
    for section in ("elements", "relationships", "open_questions"):
        if not isinstance(files[layer].get(section), list):
            files[layer][section] = []
    return files[layer]


def relationship_signature(rel: dict) -> tuple:
    return (rel.get("source"), rel.get("type"), rel.get("target"), rel.get("label") or None)


def existing_relationships(files: dict) -> set:
    return {relationship_signature(r) for data in files.values() if isinstance(data, dict) for r in (data.get("relationships") or []) if isinstance(r, dict)}


def where(entry: dict, section: str, i: int) -> str:
    return f"{section}[{i}]" + (f" (row {entry['_row']})" if "_row" in entry else "")


_STRUCTURAL_KEYS = ("id", "type", "attributes")  # never set from `attributes`, even when an element states them at the top level
_RELATIONSHIP_STRUCTURAL_KEYS = ("source", "target", "label")  # a relationship's ends and label: likewise never set from `attributes`


def _drop_stale_attribute(target: dict, key, changes: dict) -> None:
    """Removes `attributes.<key>` from `target` (recording it in `changes`) once `key` is held at the top level."""
    attrs = target.get("attributes")
    if isinstance(attrs, dict) and key in attrs:
        changes[f"attributes.{key}"] = {"from": attrs.pop(key), "to": None}
        if not attrs:
            target.pop("attributes", None)


def merge_fields(target: dict, entry: dict, fields: tuple, single_home: bool = False) -> dict:
    """Sets each field `entry` carries on `target` (attributes key by key); returns {field: {from, to}} for what changed.

    Stage 2.2, with `single_home` (as `ingest` merges): one fact is held in one place. An incoming `attributes.<k>` whose `k` the target already states at the top
    level (other than `id`, `type`, or a relationship's `source`, `target` and `label`) updates that top-level field in
    place, recorded under `k`; a stale `attributes.<k>` beside a top-level field that the merge sets is removed. Without it
    (`import-archimate`, which round-trips a top-level key and the same key under `attributes` apart, and the receipts)
    the merge is as before."""
    changes = {}
    protected = set(_STRUCTURAL_KEYS) | (set(_RELATIONSHIP_STRUCTURAL_KEYS) if "target" in target else set())
    for key in fields:
        if key not in entry or entry[key] in (None, ""):
            continue
        if key == "attributes":
            if not isinstance(target.get("attributes"), dict):
                target["attributes"] = {}
            attrs = target["attributes"]
            for k, v in entry["attributes"].items():
                if single_home and k in target and k not in protected:  # held at the top level: update it there, never beside it
                    if target[k] != v:
                        changes[k] = {"from": target[k], "to": v}
                        target[k] = v
                    if k in attrs:
                        changes[f"attributes.{k}"] = {"from": attrs.pop(k), "to": None}
                    continue
                if attrs.get(k) != v:
                    changes[f"attributes.{k}"] = {"from": attrs.get(k), "to": v}
                    attrs[k] = v
            if not attrs:
                target.pop("attributes", None)
        else:
            if target.get(key) != entry[key]:
                changes[key] = {"from": target.get(key), "to": entry[key]}
                target[key] = entry[key]
            if single_home and key not in protected:
                _drop_stale_attribute(target, key, changes)
    return changes


class Resolver:
    """Element references in an intake source: an id in the model or the source, the id it normalizes to, or a unique name."""

    def __init__(self, by_id: dict, aliases: dict, names: dict):
        self.by_id, self.aliases, self.names = by_id, aliases, names

    def __call__(self, ref) -> str | None:
        if not isinstance(ref, str) or not ref.strip():
            return None
        if ref in self.by_id:
            return ref
        for key in (ref, slug(ref)):
            if key in self.aliases:
                return self.aliases[key]
        if slug(ref) in self.by_id:
            return slug(ref)
        found = self.names.get(ref.strip().casefold())
        return found if isinstance(found, str) else None


def plan_ingest(model: core.Model, pack: core.RulePack, data, label: str) -> dict:
    """The additions and updates a discovery source makes to the raw layer files (copied, never changed in place)."""
    import copy
    problems: list[str] = []
    if isinstance(data, list):
        data = {"elements": data}
    if not isinstance(data, dict):
        raise core.IntakeError(label, ["the source must be a mapping with `elements`, `relationships` and `open_questions`, or a list of elements"])
    problems += [f"top-level key {k!r} is not an intake key; use {', '.join(sorted(INTAKE_TOP_KEYS))}" for k in data if k not in INTAKE_TOP_KEYS]
    sections = {}
    for section in ("elements", "relationships", "open_questions"):
        items = data.get(section) or []
        if not isinstance(items, list):
            problems.append(f"`{section}` must be a list")
            items = []
        sections[section] = items
    default_source = data.get("source") if isinstance(data.get("source"), str) and data["source"].strip() else f"Discovery intake, {label}"
    files = copy.deepcopy(model.files)
    by_id, _ = model_index(files)
    identity = identity_index(files)  # v2.6.0: the model's elements as they were before this source, by name and alias
    resolve_type = type_resolver(pack)
    plan = {"files": files, "changed": set(), "added": [], "updated": [], "unchanged": [], "normalized": [], "duplicates": [],
            "types_resolved": [], "ambiguous": [], "contradictions": [], "warnings": [],
            "relationships_added": [], "relationships_skipped": [], "open_questions_added": [], "open_questions_skipped": []}
    aliases, names, seen = {}, defaultdict(set), {}
    skipped_refs, skipped_names = {}, {}  # the ids and names of entries skipped as ambiguous -> where they are in the source
    for eid, (_, item) in by_id.items():
        if isinstance(item.get("name"), str):
            names[item["name"].strip().casefold()].add(eid)
    for i, entry in enumerate(sections["elements"]):
        at = where(entry, "elements", i) if isinstance(entry, dict) else f"elements[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{at}: must be a mapping")
            continue
        entry = {k: v for k, v in entry.items() if k != "_row"}
        bad = [k for k in entry if k not in INTAKE_ELEMENT_KEYS]
        bad_problems = [f"{at}: key {k!r} is not an element key; use {', '.join(sorted(INTAKE_ELEMENT_KEYS))}" for k in bad]
        type_, label_ = entry.get("type"), entry.get("name")
        written_type, via = type_, None
        if not isinstance(type_, str) or not type_.strip():
            bad_problems.append(f"{at}: `type` is required (a TOGAF® entity name; `aea_model.py rules --entities` lists them)")
        else:
            resolved, via, type_problem = resolve_type(type_)
            if type_problem:
                bad_problems.append(f"{at}: {type_problem}")
            elif resolved is None:
                bad_problems.append(f"{at}: {type_!r} is not a TOGAF® entity type in the rule pack (`aea_model.py rules --entities` lists them)")
            elif resolved in pack.unmapped:
                named = f"{resolved}" if via is None else f"{type_!r} ({resolved}, by {via.replace('_', ' ')})"
                bad_problems.append(f"{at}: {named} has no ArchiMate® element type; model it as {pack.unmapped[resolved]['model_as']}")
            else:
                type_ = resolved
        if not isinstance(label_, str) or not label_.strip():
            bad_problems.append(f"{at}: `name` is required")
        bad_problems += [f"{at}: {p}" for p in core.bad_fields(entry, strings=("id", "description", "source", "gap", "gap_note"), integers=("order",)) + core.attribute_problems(entry) + core.initiative_problems(entry)]
        bad_problems += [f"{at}: {p}" for p in alias_problems(entry, allow_text=True)]
        bad_problems += [f"{at}: {p}" for p in _evidence_intake_problems(entry)]
        if entry.get("gap") is not None and entry["gap"] not in core.GAP_STATUSES:
            bad_problems.append(f"{at}: `gap` is {entry['gap']!r}; use one of {', '.join(core.GAP_STATUSES)}")
        if bad_problems:
            problems += bad_problems
            continue
        if via:
            plan["types_resolved"].append({"at": at, "from": written_type, "to": type_, "via": via})
        incoming_aliases = [a for a in alias_list(entry.get("aliases")) if ident_key(a) != ident_key(label_)]
        raw_id = entry.get("id")
        eid = slug(raw_id) if raw_id else derived_id(type_, label_)
        if not eid:
            problems.append(f"{at}: id {raw_id!r} has no letters or digits to make a kebab-case id from")
            continue
        if raw_id and eid != raw_id:
            plan["normalized"].append({"from": raw_id, "to": eid})
        if eid in seen:
            plan["duplicates"].append({"id": eid, "existing": seen[eid], "reason": "listed more than once in the source; the first entry is kept"})
            continue
        existing, collision, rename = None, None, True
        if eid in by_id:
            if by_id[eid][1].get("type") != type_:
                if raw_id:
                    problems.append(f"{at}: id {eid!r} is already a {by_id[eid][1].get('type')} in model/{by_id[eid][0]}.yaml; give this {type_} another id")
                    continue
                collision = {"id": eid, "type": by_id[eid][1].get("type")}
                n = 2
                while f"{eid}-{n}" in by_id:
                    n += 1
                eid = f"{eid}-{n}"
            else:
                existing = eid
        keys = list(dict.fromkeys(ident_key(k) for k in [label_, *incoming_aliases]))
        if existing is None:
            candidates = identity.same_type(type_, keys)
            if len(candidates) > 1:
                plan["ambiguous"].append({"at": at, "type": type_, "name": label_.strip(), "kind": "multiple_matches", "action": "skipped",
                                          "candidates": [{"id": c, "matched_by": candidates[c]} for c in sorted(candidates)],
                                          "reason": f"matches {len(candidates)} existing {type_} elements by name or alias; give `id` to choose one"})
                for ref in {raw_id, eid} - {None, ""}:
                    skipped_refs.setdefault(ref, at)
                skipped_names.setdefault(ident_key(label_), at)
                continue
            if candidates:
                match = next(iter(candidates))
                how = identity.matched_by(type_, match, [ident_key(label_)])
                classic = how == "name"  # the incoming name is the element's name: matched as before v2.6.0
                reason = (f"a {type_} named {label_.strip()!r} is already in the model" if classic
                          else f"the {type_} {match!r} is already in the model and known by {label_.strip()!r} or one of the source's aliases")
                plan["duplicates"].append({"id": eid, "existing": match, "reason": reason, "matched_by": "name" if classic else "alias"})
                existing, rename = match, classic
                if not classic and ident_key(label_) != ident_key(by_id[match][1].get("name", "")):
                    incoming_aliases.append(label_.strip())  # matched by an alias: keep the element's name, learn the source's
        if existing is None:
            others = identity.other_types(type_, keys)
            if others:
                plan["ambiguous"].append({"at": at, "id": eid, "type": type_, "name": label_.strip(), "kind": "cross_type", "action": "added",
                                          "candidates": [{"id": e, "type": t, "matched_by": identity.matched_by(t, e, keys)} for t, e in others],
                                          "reason": f"no {type_} has this name or alias, but {len(others)} element(s) of another type do; added as a new {type_}"})
            if collision:
                plan["ambiguous"].append({"at": at, "id": eid, "type": type_, "name": label_.strip(), "kind": "id_collision", "action": "added",
                                          "collides_with": collision,
                                          "reason": f"the derived id {collision['id']!r} is already a {collision['type']}; this {type_} was given {eid!r}"})
        if raw_id:
            aliases[raw_id] = existing or eid
        aliases[eid] = existing or eid
        seen[eid] = existing or eid
        if existing:
            layer, item = by_id[existing]
            plan["contradictions"] += core.detect_element_contradictions(item, entry, source_label=default_source)
            fields = ("name",) * rename + ("description", "source", "gap", "gap_note", "order", "initiative", "initiatives", "attributes",
                                           *core.INTAKE_EVIDENCE_KEYS)
            changes = merge_fields(item, entry, fields, single_home=True)
            plan["warnings"] += _confirmation_warnings(at, existing, item)
            alias_change = merge_aliases(item, incoming_aliases)
            if alias_change:
                changes["aliases"] = alias_change
            if changes:
                plan["updated"].append({"id": existing, "type": type_, "layer": layer, "changes": changes,
                                        **({"provenance": core.provenance_of(entry)} if core.provenance_of(entry) else {})})
                plan["changed"].add(layer)
            else:
                plan["unchanged"].append(existing)
            continue
        layer = pack.elements[type_]["layer"]
        item = {"id": eid, "type": type_, "name": label_.strip()}
        if incoming_aliases:
            item["aliases"] = incoming_aliases
        for key in ("description", "order", "gap", "gap_note", "initiative", "initiatives", "attributes", *core.INTAKE_EVIDENCE_KEYS):
            if entry.get(key) not in (None, "", {}, []):
                item[key] = entry[key]
        item["source"] = entry.get("source") or default_source
        if isinstance(item.get("attributes"), dict):  # Stage 2.2: a fact the entry states at the top level is not repeated under attributes
            item["attributes"] = {k: v for k, v in item["attributes"].items() if k not in item or k in _STRUCTURAL_KEYS}
            if not item["attributes"]:
                item.pop("attributes")
        plan["warnings"] += _confirmation_warnings(at, eid, item)
        layer_data(files, layer)["elements"].append(item)
        by_id[eid] = (layer, item)
        names[item["name"].casefold()].add(eid)
        plan["added"].append({"id": eid, "type": type_, "name": item["name"], "layer": layer,
                              **({"provenance": core.provenance_of(entry)} if core.provenance_of(entry) else {})})
        plan["changed"].add(layer)
    resolve = Resolver(by_id, aliases, {n: next(iter(ids)) for n, ids in names.items() if len(ids) == 1})

    def skipped_entry(ref):
        """Where in the source the ambiguous (skipped) entry an unresolved reference names is, else None."""
        if not isinstance(ref, str) or not ref.strip():
            return None
        return skipped_refs.get(ref) or skipped_refs.get(slug(ref)) or skipped_names.get(ident_key(ref))

    known = existing_relationships(files)
    held_rels = {}  # v2.7.0: signature -> the first relationship with it, in the model or added from this source
    for data in files.values():
        for r in (data.get("relationships") or []) if isinstance(data, dict) else []:
            if isinstance(r, dict):
                held_rels.setdefault(relationship_signature(r), r)
    for i, entry in enumerate(sections["relationships"]):
        at = where(entry, "relationships", i) if isinstance(entry, dict) else f"relationships[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{at}: must be a mapping")
            continue
        entry = {k: v for k, v in entry.items() if k != "_row"}
        bad = [f"{at}: key {k!r} is not a relationship key; use {', '.join(sorted(INTAKE_RELATIONSHIP_KEYS))}" for k in entry if k not in INTAKE_RELATIONSHIP_KEYS]
        s_ref, t_ref = entry.get("source", entry.get("from")), entry.get("target", entry.get("to"))
        typ = entry.get("type", entry.get("relationship"))
        if typ not in core.RELATIONSHIP_TYPES:
            bad.append(f"{at}: relationship type {typ!r} is not one of {', '.join(sorted(core.RELATIONSHIP_TYPES))}")
        s, t = resolve(s_ref), resolve(t_ref)
        held_back = []  # ends that name an entry skipped as ambiguous: the relationship is skipped, not refused
        for end, ref, found in (("source", s_ref, s), ("target", t_ref, t)):
            if found is None and skipped_entry(ref):
                held_back.append(f"{end} {ref!r} is the ambiguous entry {skipped_entry(ref)}")
            elif found is None:
                bad.append(f"{at}: {end} {ref!r} is not an element id or unique name in the model or the source")
        rel = {"source": s, "type": typ, "target": t, **{k: entry[k] for k in ("label", "basis", "access", "attributes", "initiative", "initiatives",
                                                                                  *core.INTAKE_RELATIONSHIP_EVIDENCE_KEYS) if entry.get(k) not in (None, "", {}, [])}}
        bad += [f"{at}: {p}" for p in core.bad_fields(rel, strings=("label", "basis", "access")) + core.attribute_problems(rel) + core.initiative_problems(rel)]
        bad += [f"{at}: {p}" for p in _evidence_intake_problems(entry, rel)]
        if rel.get("basis") is not None and rel["basis"] not in core.RELATIONSHIP_BASES:
            bad.append(f"{at}: `basis` is {rel['basis']!r}; use one of {', '.join(core.RELATIONSHIP_BASES)}")
        if bad:
            problems += bad
            continue
        if held_back:
            plan["relationships_skipped"].append({"relationship": f"{s or s_ref} -[{typ}{':' + rel['label'] if rel.get('label') else ''}]-> {t or t_ref}",
                                                  "reason": f"refers to an ambiguous element: {'; '.join(held_back)}"})
            continue
        text = f"{s} -[{typ}{':' + rel['label'] if rel.get('label') else ''}]-> {t}"
        if relationship_signature(rel) in known:
            plan["contradictions"] += core.detect_relationship_contradictions(held_rels.get(relationship_signature(rel)) or {}, {**entry, **rel},
                                                                              source_label=default_source)
            plan["relationships_skipped"].append({"relationship": text, "reason": "already in the model or listed twice"})
            continue
        known.add(relationship_signature(rel))
        held_rels.setdefault(relationship_signature(rel), rel)
        layer = by_id[s][0]
        layer_data(files, layer)["relationships"].append(rel)
        plan["relationships_added"].append({"relationship": text, "layer": layer,
                                            **({"provenance": core.provenance_of(entry)} if core.provenance_of(entry) else {})})
        plan["changed"].add(layer)
    asked = {(q.get("about", "model"), str(q.get("question", "")).strip().casefold()) for data in files.values() if isinstance(data, dict)
             for q in (data.get("open_questions") or []) if isinstance(q, dict)}
    for i, entry in enumerate(sections["open_questions"]):
        at = where(entry, "open_questions", i) if isinstance(entry, dict) else f"open_questions[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{at}: must be a mapping")
            continue
        entry = {k: v for k, v in entry.items() if k != "_row"}
        bad = [f"{at}: key {k!r} is not an open question key; use {', '.join(sorted(INTAKE_QUESTION_KEYS))}" for k in entry if k not in INTAKE_QUESTION_KEYS]
        bad += [f"{at}: {p}" for p in core.bad_fields(entry, strings=("about", "question", "owner", "change_request"), required=("question",)) + core.initiative_problems(entry)]
        about = entry.get("about", "model")
        target = "model" if about == "model" else resolve(about)
        if target is None and not skipped_entry(about):
            bad.append(f"{at}: about {about!r} is not an element id or unique name in the model or the source")
        if bad:
            problems += bad
            continue
        if target is None:
            plan["open_questions_skipped"].append({"about": about, "question": entry["question"],
                                                   "reason": f"refers to an ambiguous element: the entry {skipped_entry(about)}"})
            continue
        key = (target, entry["question"].strip().casefold())
        if key in asked:
            plan["open_questions_skipped"].append({"about": target, "question": entry["question"], "reason": "already open in the model"})
            continue
        asked.add(key)
        layer = by_id[target][0] if target != "model" else ("motivation" if "motivation" in files else next(iter(files), "motivation"))
        question = {"about": target, "question": entry["question"].strip(), **{k: entry[k] for k in ("owner", "change_request", "initiative", "initiatives") if entry.get(k)}}
        layer_data(files, layer)["open_questions"].append(question)
        plan["open_questions_added"].append({k: question[k] for k in ("about", "question")} | ({"owner": question["owner"]} if question.get("owner") else {}))
        plan["changed"].add(layer)
    if problems:
        raise core.IntakeError(label, problems)
    plan["contradictions"] = core.sort_contradictions(plan["contradictions"])
    return plan


def _evidence_intake_problems(entry: dict, target: dict | None = None) -> list[str]:
    """v2.7.0: problems with an intake entry's evidence fields (aea_evidence.py's schema) and provenance keys; on success a
    text `evidence_as_of` in `target` (the entry itself by default) becomes a date, as YAML writes one."""
    target = entry if target is None else target
    problems = core.aea_evidence.field_problems(entry) + core.provenance_problems(entry)
    if not problems and isinstance(target.get("evidence_as_of"), str):
        target["evidence_as_of"] = core.aea_evidence.parse_iso_date(target["evidence_as_of"])
    return problems


def _confirmation_warnings(at: str, eid: str, item: dict) -> list[str]:
    """Stage 2.2: a warning when an element ingest wrote (or updated) is `validation: confirmed` but names nobody who
    confirmed it (neither `confirmed_by` nor `verified_by`). A warning, not a refusal: sources written before
    `confirmed_by` existed still ingest; `check` reports the same gap as `evidence-accountability`."""
    if item.get("validation") != "confirmed" or core.aea_evidence.confirmer_of(item):
        return []
    return [f"{at}: {eid} is `validation: confirmed` but names no `confirmed_by`; record who confirmed it"]


def require_clean_model(repository: Path, pack: core.RulePack, model: core.Model, findings: list, command: str):
    if not (repository / "model").is_dir():
        raise core.InputError(f"no model folder at {repository / 'model'}; run `aea_model.py init` first")
    core.run_checks(model, pack, None, findings)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        return {"ok": False, "reason": f"the model fails `check` before {command}; fix it first", "findings": errors}
    return None


def yaml_preview(before: dict, after: dict, layers) -> dict:
    """A unified diff of each changed layer file, as `dump_yaml` writes it, for a dry run."""
    import difflib
    preview = {}
    for layer in sorted(layers):
        old = core.dump_yaml(before[layer]).splitlines(keepends=True) if layer in before else []
        new = core.dump_yaml(after[layer]).splitlines(keepends=True)
        preview[f"model/{layer}.yaml"] = "".join(difflib.unified_diff(old, new, f"a/model/{layer}.yaml", f"b/model/{layer}.yaml"))
    return preview


def archive_model(repository: Path, prefix: str, now) -> Path:
    import shutil
    base = repository / INTAKE_HISTORY / f"{prefix}-{now.strftime('%Y%m%dT%H%M%SZ')}"
    folder, n = base, 2
    while folder.exists() and any(folder.iterdir()):
        folder, n = base.with_name(f"{base.name}-{n}"), n + 1
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copytree(repository / "model", folder / "model", dirs_exist_ok=True)
    if (repository / core.MANIFEST_FILE).is_file():
        shutil.copy2(repository / core.MANIFEST_FILE, folder / core.MANIFEST_FILE)
    return folder


def _changeset_provenance(result: dict) -> list[dict]:
    """Stage 2.3: one entry per added or updated element and added relationship that carries provenance:
    {kind, action, id | relationship, source_excerpt?, extraction_confidence?}."""
    out = []
    for key, kind, action in (("added", "element", "added"), ("updated", "element", "updated"), ("relationships_added", "relationship", "added")):
        for entry in result.get(key) or []:
            prov = entry.get("provenance") if isinstance(entry, dict) else None
            if not prov:
                continue
            item = {"kind": kind, "action": action}
            item.update({"id": entry["id"]} if "id" in entry else {"relationship": entry.get("relationship")})
            if "incoming_excerpt" in prov:
                item["source_excerpt"] = prov["incoming_excerpt"]
            if "extraction_confidence" in prov:
                item["extraction_confidence"] = prov["extraction_confidence"]
            out.append(item)
    return out


def _build_changeset(prefix: str, now, result: dict, before_fingerprint: str, after_fingerprint: str) -> dict:
    """Stage 2.3: the persistent change-set and provenance manifest written as changeset.json in the snapshot folder."""
    changeset = {"prefix": prefix, "timestamp": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "source": result.get("source"),
                 "before_fingerprint": before_fingerprint, "after_fingerprint": after_fingerprint,
                 "changed_files": list(result.get("changed_files") or []), "summary": result.get("summary")}
    if result.get("contradictions"):
        changeset["contradictions"] = result["contradictions"]
    if result.get("warnings"):
        changeset["warnings"] = list(result["warnings"])
    changeset["provenance"] = _changeset_provenance(result)
    return changeset


def _md_cell(value) -> str:
    return " ".join(str(value).split()).replace("|", "\\|")


def _changeset_markdown(changeset: dict, preview: dict, dry_run: bool, extra_lines=None) -> str:
    """Stage 2.3: a concise, reviewable Markdown change-set: fingerprints, counts, contradictions, warnings, provenance, diff."""
    lines = [f"# Change-set: {changeset.get('source') or 'intake'}", "",
             f"- **Mode:** {'dry run (nothing written)' if dry_run else 'applied'}",
             f"- **Command:** {changeset.get('prefix')}",
             f"- **Generated:** {changeset.get('timestamp')}",
             f"- **Source:** `{changeset.get('source')}`",
             f"- **Model fingerprint before:** `{changeset.get('before_fingerprint')}`",
             f"- **Model fingerprint after:** `{changeset.get('after_fingerprint')}`",
             f"- **Changed files:** {', '.join(f'`{f}`' for f in changeset.get('changed_files') or []) or 'none'}", ""]
    summary = changeset.get("summary") or {}
    if summary:
        lines += ["## Summary", "", "| Item | Count |", "| --- | ---: |"]
        lines += [f"| {_md_cell(k.replace('_', ' '))} | {v} |" for k, v in summary.items()]
        lines.append("")
    if changeset.get("contradictions"):
        lines += ["## Contradictions", ""]
        for c in changeset["contradictions"]:
            if isinstance(c, dict):
                what = c.get("element_id") or f"{c.get('source')} -[{c.get('type')}]-> {c.get('target')}"
                lines.append(f"- `{_md_cell(what)}` {_md_cell(c.get('field', ''))}: model `{_md_cell(c.get('existing_value'))}` vs source "
                             f"`{_md_cell(c.get('incoming_value'))}`")
            else:
                lines.append(f"- {_md_cell(c)}")
        lines.append("")
    if changeset.get("warnings"):
        lines += ["## Warnings", ""] + [f"- {_md_cell(w)}" for w in changeset["warnings"]] + [""]
    provenance = [p for p in changeset.get("provenance") or [] if "source_excerpt" in p or "extraction_confidence" in p]
    if provenance:
        lines += ["## Provenance", "", "| Kind | Action | Item | Confidence | Source excerpt |", "| --- | --- | --- | --- | --- |"]
        lines += [f"| {p['kind']} | {p['action']} | `{_md_cell(p.get('id') or p.get('relationship'))}` | {_md_cell(p.get('extraction_confidence', ''))} | "
                  f"{_md_cell(p.get('source_excerpt', ''))} |" for p in provenance]
        lines.append("")
    lines += list(extra_lines or [])  # v3.1.3: caller-formatted sections, such as `## Receipt changes` from ingest-decision
    lines += ["## YAML diff", ""]
    diff = "".join(text for _, text in sorted((preview or {}).items()))
    lines += (["```diff", diff.rstrip("\n"), "```"] if diff.strip() else ["No layer file changes."]) + [""]
    return "\n".join(lines)


def apply_intake(repository: Path, pack: core.RulePack, model: core.Model, plan: dict, dry_run: bool, prefix: str, result: dict, gates: bool = False,
                 fail_on_contradictions: bool = False, changeset_out=None, changeset_lines=None) -> int:
    """Checks the merged model against the rule pack; writes the changed layer files (after archiving model/) unless it fails or
    this is a dry run. Fills in `result` and prints it. v2.7.0: a plan's `contradictions` are always reported; with
    `fail_on_contradictions` any of them refuses the intake (exit 1) and nothing is written."""
    import datetime as dt
    if plan.get("contradictions"):
        result["contradictions"] = plan["contradictions"]
        result["contradictions_summary"] = {k: v for k, v in core.summarize_contradictions(plan["contradictions"]).items() if k != "items"}
        if fail_on_contradictions:
            result["ok"] = False
            result["reason"] = (f"the source contradicts the model on {len(plan['contradictions'])} high-signal fact(s); resolve them "
                                "in the source or the model, or ingest without --strict-contradictions; nothing was written")
            print(json.dumps(core.with_pack_warning(result, pack), indent=2, default=str))
            return 1
    after: list = []
    merged = core.model_from_files(repository, plan["files"], model.manifest, pack, after)
    core.run_checks(merged, pack, None, after)
    counts = {s: sum(1 for f in after if f["severity"] == s) for s in ("error", "warning", "info")}
    result["changed_files"] = [f"model/{layer}.yaml" for layer in sorted(plan["changed"])]
    result["check"] = {"ok": counts["error"] == 0, **counts}
    if gates:
        readiness = core.gate_readiness(merged, pack, base_findings=after)
        result["gate_readiness"] = {"ok": readiness["ok"], "current_gate": readiness["current_gate"], **{g["gate"]: g["status"] for g in readiness["gates"]}}
    if counts["error"]:
        result["ok"] = False
        result["reason"] = "the merged model would fail `check`; nothing was written"
        result["findings"] = [f for f in after if f["severity"] == "error"]
        print(json.dumps(core.with_pack_warning(result, pack), indent=2, default=str))
        return 1
    now = dt.datetime.now(dt.timezone.utc)
    preview = yaml_preview(model.files, plan["files"], plan["changed"])
    if pack.warning:  # Stage 2.2: the pack warning comes first; warnings the caller already put in `result` are kept
        result["warnings"] = [pack.warning] + [w for w in result.get("warnings") or [] if w != pack.warning]
    # Stage 2.3: provenance lives in the change-set (never in model/*.yaml); fingerprints pin the before/after model versions
    changeset = _build_changeset(prefix, now, result, core.model_fingerprint(model), core.model_fingerprint(merged))
    if dry_run:
        result["preview"] = preview
    elif plan["changed"]:
        try:
            folder = archive_model(repository, prefix, now)
            for layer in sorted(plan["changed"]):
                (repository / "model" / f"{layer}.yaml").write_text(core.dump_yaml(plan["files"][layer]), encoding="utf-8", newline="\n")
            (folder / "changeset.json").write_text(json.dumps(changeset, indent=2, default=str) + "\n", encoding="utf-8", newline="\n")
        except OSError as exc:
            raise core.InputError(f"cannot write the {prefix.split('-', 1)[1]} into {repository / 'model'}: {exc}") from exc
        result["snapshot"] = str(folder)
        result["changeset"] = str(folder / "changeset.json")
        result["notice"] = "rewritten layer files are re-serialized: YAML comments in them are not kept (the originals are in the snapshot folder)"
    else:
        result["notice"] = "nothing to change: every entry is already in the model; nothing was written"
    if changeset_out:
        out = Path(changeset_out)
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(_changeset_markdown(changeset, preview, dry_run, changeset_lines), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise core.InputError(f"cannot write the change-set to {out}: {exc}") from exc
        result["changeset_markdown"] = str(out)
    print(json.dumps(result, indent=2, default=str))
    return 0


def run_ingest(args) -> int:
    repository, source = Path(args.repository), Path(args.source)
    pack, model, findings = core.load(args.repository, args.rule_pack)
    refusal = require_clean_model(repository, pack, model, findings, "ingest")
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    plan = plan_ingest(model, pack, read_intake(source, (".json", ".csv", ".yaml", ".yml")), source.name)
    result = {"ok": True, "dry_run": bool(args.dry_run), "source": str(source),
              "summary": {"elements_added": len(plan["added"]), "elements_updated": len(plan["updated"]), "elements_unchanged": len(plan["unchanged"]),
                          "duplicates": len(plan["duplicates"]), "ids_normalized": len(plan["normalized"]), "relationships_added": len(plan["relationships_added"]),
                          "relationships_skipped": len(plan["relationships_skipped"]), "open_questions_added": len(plan["open_questions_added"]),
                          "open_questions_skipped": len(plan["open_questions_skipped"]), "types_resolved": len(plan["types_resolved"]),
                          "ambiguous": len(plan["ambiguous"]), "ambiguous_skipped": sum(1 for a in plan["ambiguous"] if a["action"] == "skipped"),
                          "contradictions": len(plan["contradictions"])},
              **{k: plan[k] for k in ("added", "updated", "unchanged", "duplicates", "normalized", "types_resolved", "ambiguous", "contradictions",
                                      "relationships_added", "relationships_skipped", "open_questions_added", "open_questions_skipped")},
              **({"warnings": list(plan["warnings"])} if plan["warnings"] else {})}
    return apply_intake(repository, pack, model, plan, args.dry_run, "pre-ingest", result,
                        fail_on_contradictions=bool(getattr(args, "strict_contradictions", False)),
                        changeset_out=getattr(args, "changeset_out", None))

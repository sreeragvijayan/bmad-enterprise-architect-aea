#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""aea_model: check, render, export and compare the aea enterprise architecture model.

The model is one YAML file per ArchiMate® layer in <repository>/model/ (shape in model-schema.yaml
beside this script, printed by `schema`). The rule pack (aea-rules.yaml beside this script, or
--rule-pack) maps TOGAF® entity names to ArchiMate® 3.2 element types and lists the allowed
relationships, each with a rationale and a sign-off. TOGAF® and ArchiMate® are registered trademarks
of The Open Group; this project is not affiliated with it.

Commands, each printing one JSON object on stdout:
  init      scaffolds <repository>/model/ with one empty, check-clean layer file per rule pack layer
            (--layers narrows them), plus views/ and docs/; never overwrites a file that exists
  check     schema, relationship and (with --phase, any phase the rule pack defines) completeness
            checks; --report writes Markdown. With --phase, the warnings the earlier phases' checks
            still raise (an owner pending, say) are rolled up as `prior_phase_findings`, apart from
            the phase's own findings, so a later report does not hide open items
  render    writes Markdown views, gap analysis included, to <repository>/views/, plus roadmap.md and
            gaps.md when the model holds Phase E/F implementation elements, plus each view in the
            rule pack's `views` whose row types the model holds, plus attributes.md when any element
            or relationship carries `attributes`; refuses a model with schema errors. Also writes the
            phase-appropriate diagrams (aea_diagrams.py beside this script) as Mermaid and SVG to
            views/diagrams/, with views/diagrams.md and views/diagrams.html; --no-diagrams skips them
  export    --format archimate-xml: an ArchiMate® 3.2 Model Exchange File Format file (elements and
            relationships, no diagrams) to <repository>/exports/archimate-model.xml or --out;
            refuses a model that fails `check`. An `access` relationship's `access` mode becomes
            its `accessType`; with none, the attribute is left out (the schema default, Access).
            Element and relationship `attributes` become <properties>, one property definition per key
  rules    lists rule pack entries with their ids; --status filters by status (--unverified is
            --status unverified), --entities lists the TOGAF® entity types a model may use
  snapshot  saves the model's elements and open questions to --out, for a later diff
  diff      elements added, removed, renamed and changed, and open questions resolved, since --since;
            with --phase, what was added or changed outside that phase's layers and types
  schema    prints the shape of a layer file (not JSON: the annotated YAML itself)
  publish   consolidated Word (.docx) packs from the model and its diagrams (aea_publish.py beside this script) to
            <repository>/publish/ or --out: `executive` (Architecture-Definition-and-Roadmap.docx, for the
            architecture review board) and `governance` (Governance-and-Change-Log.docx, Phase G and H records
            and drift); --pack all (the default) writes both, the governance pack only when the model holds
            implementation or governance records. Diagrams are embedded as PNG pictures, rasterized by
            cairosvg, a headless Edge or Chrome browser, or svglib, whichever is found first (--rasterizer
            picks one; with none, each diagram is named with the path of its SVG file instead). --pdf auto
            (the default) also writes a PDF through Microsoft Word on Windows or LibreOffice when one is
            installed, and otherwise writes the .docx only, with a `notice` saying so
  handoff   --work-package <id>, --all or --list: a scoped context package for one Work Package, holding only
            the model elements, relationships, requirements, constraints, principles, open questions,
            dispensations and diagrams tied to it, as Handoff-<id>.md (for language models and review) and
            Handoff-<id>.docx (and .pdf as for publish) in <repository>/handoff/<id>/ or --out
  trace     --vision: which labelled items of a Phase A Architecture Vision the model holds, and
            which model sources or open decisions do not line up with it. v0.1 limit: open decisions
            match open questions by the label they mention (or `model`) and by count, not by question
            wording or owner, so a reworded or reassigned decision still lines up

check, render, publish and handoff take --initiative <id>: the model cut to the shared enterprise elements (tagged with
no `initiative` or `initiatives`) plus those tagged with <id>, an id from the `initiatives` registry in
<repository>/manifest.yaml when there is one ({id, name, status: active | proposed | completed, owner}). Views, packs and
handoffs then say so, and go to views/, publish/ or handoff/ under initiatives/<id>/. Without it, the whole repository,
as before. Every check also warns when two or more active initiatives change the same capability, application,
technology node or baseline element (`initiative-collision`; info when one of them is completed or proposed), and when
a Work Package that triggers, flows to or feeds a Deliverable to another lands on a later Plateau than it
(`plateau-sequence`).

A --rule-pack named togaf-archimate-rules.yaml (the pack's name before v0.2) that no longer loads is
replaced by aea-rules.yaml beside it, or beside this script, with a `notice` saying so.

Exit 0 on success (check: no errors), 1 when check, render, export, publish, handoff or trace finds problems, 2 on a
usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from collections import defaultdict, deque
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import yaml

DEFAULT_RULE_PACK = Path(__file__).resolve().parent / "aea-rules.yaml"
LEGACY_RULE_PACK_NAME = "togaf-archimate-rules.yaml"  # the pack's name before v0.2.0; old installs still point at it
MODEL_SCHEMA = Path(__file__).resolve().parent / "model-schema.yaml"
DIAGRAMS_SCRIPT = Path(__file__).resolve().parent / "aea_diagrams.py"  # optional: render skips diagrams, with a notice, without it
PUBLISH_SCRIPT = Path(__file__).resolve().parent / "aea_publish.py"  # needed by publish and handoff only
LATEST_PHASE_LAYERS = (("implementation", "ef"), ("technology", "d"), ("application", "c"), ("business", "b"), ("strategy", "a"), ("motivation", "preliminary"))
RELATIONSHIP_TYPES = {
    "composition", "aggregation", "assignment", "realization", "serving", "access",
    "influence", "triggering", "flow", "specialization", "association",
}
ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RELATIONSHIP_BASES = ("stated", "inferred", "assumed")
ACCESS_TYPES = {"access": "Access", "read": "Read", "write": "Write", "readwrite": "ReadWrite"}  # YAML -> exchange accessType
CHECK_KINDS = ("related", "reaches")  # generic completeness checks, configured entirely in the rule pack
VIEW_KINDS = ("catalog", "matrix")
VIEW_FIELDS = ("name", "id", "type", "description", "source", "gap", "gap_note", "attributes")
BUILT_IN_VIEWS = ("capability-map.md", "value-streams.md", "ownership.md", "motivation-trace.md", "gap-analysis.md", "roadmap.md", "gaps.md", "attributes.md", "check-report.md", "diagrams.md")
IMPLEMENTATION_VIEW_TYPES = ("Work Package", "Plateau", "Gap")  # roadmap.md and gaps.md are written only when the model holds one
# ArchiMate implementation and migration elements plan change; they are not part of the architecture they plan, so
# capability realization, motivation traces, roadmap grouping and gap consistency never pass through them.
IMPLEMENTATION_TYPES = {"Work Package", "Deliverable", "Implementation Event", "Plateau", "Gap"}
VIEW_FILE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
GAP_STATUSES = ("unchanged", "enhanced", "new", "eliminated")
ARCHIMATE_NS = "http://www.opengroup.org/xsd/archimate/3.0/"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
GENERATED_NOTE = "_Generated by `aea_model.py {command}` from `model/*.yaml`. Edit the YAML, not this file._"
REQUIRED_KEYS = {
    "elements": ("togaf",),
    "relationships": ("source", "type", "target"),
    "forbidden": ("source", "type", "target", "why"),
    "completeness": ("check",),
}
RULE_STATUSES = ("unverified", "verified", "house-rule")
SETTLED = ("verified", "house-rule")
RULE_ID = re.compile(r"^[ERG]\d{2,}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LEGACY_RULE_KEYS = ("verified", "ref", "between_layer", "decision", "citation")
VERIFIED_VIA = {"verified": ("practitioner-review", "archi-import"), "house-rule": ("house-rule",)}
MANIFEST_FILE = "manifest.yaml"  # optional, beside model/: the `initiatives` registry
INITIATIVE_STATUSES = ("active", "proposed", "completed")
INITIATIVE_KEYS = ("initiative", "initiatives")  # either or both, on an element, relationship or open question
# What two initiatives may not change at once without a decision: capabilities, applications and technology nodes,
# and any element the baseline already holds (its `gap` is not `new`).
COLLISION_TYPES = {"Capability", "Application Component", "Node", "Device", "System Software", "Technology Service"}
CHANGE_LABELS = {"replaces", "retires", "modifies"}  # a relationship with one of these labels changes its target


class InputError(Exception):
    """A file that cannot be read, parsed or used; reported with exit 2."""


# ---------------------------------------------------------------- loading


def load_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise InputError(f"not found: {path}") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise InputError(f"invalid YAML in {path}: {exc}") from exc


def entries_of(data: dict, section: str, path: Path, required: tuple) -> list[dict]:
    items = data.get(section) or []
    if not isinstance(items, list):
        raise InputError(f"rule pack {path}: `{section}` must be a list")
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise InputError(f"rule pack {path}: {section}[{i}] must be a mapping")
        missing = [k for k in required if k not in item]
        if missing:
            raise InputError(f"rule pack {path}: {section}[{i}] lacks {', '.join(missing)}")
    return items


def as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def rule_problems(entry: dict) -> list[str]:
    """What stops one rule from counting: its id, status and the evidence its status needs."""
    problems = [f"`{k}` is an earlier rule pack schema; use `status`, `rationale`, `verified_via`, `verified_by` and `verified_on`" for k in LEGACY_RULE_KEYS if k in entry]
    if not isinstance(entry.get("id"), str) or not RULE_ID.match(entry["id"]):
        problems.append("`id` must be E, R or G followed by a number, such as R07")
    status = entry.get("status")
    if status not in RULE_STATUSES:
        problems.append(f"`status` is {status!r}; use one of {', '.join(RULE_STATUSES)}")
    if not isinstance(entry.get("rationale"), str) or not entry["rationale"].strip():
        problems.append("`rationale` must be one sentence of what the rule is for")
    if status in VERIFIED_VIA:
        via = entry.get("verified_via")
        methods = via if isinstance(via, list) else [via]  # one method, or a list such as [practitioner-review, archi-import]
        if not methods or len(set(map(str, methods))) != len(methods) or any(m not in VERIFIED_VIA[status] for m in methods):
            problems.append(f"a {status} rule needs `verified_via`: {' or '.join(VERIFIED_VIA[status])}, or a list of them without repeats")
    if status in SETTLED:
        if not isinstance(entry.get("verified_by"), str) or not entry["verified_by"].strip():
            problems.append(f"a {status} rule needs `verified_by`")
        if not isinstance(entry.get("verified_on"), str) or not DATE.match(entry["verified_on"]):
            problems.append(f"a {status} rule needs `verified_on` as a quoted YYYY-MM-DD date")
    return problems


def settled(entry: dict) -> bool:
    return entry.get("status") in SETTLED


def load_pack(rule_pack: str | None) -> "RulePack":
    """The rule pack at `rule_pack`, or the default beside this script. A pack still named
    togaf-archimate-rules.yaml that is missing or fails to load is a stale config from before the
    v0.2.0 rename: aea-rules.yaml beside it (else beside this script) is used, with `notice` set."""
    path = Path(rule_pack) if rule_pack else DEFAULT_RULE_PACK
    if path.name != LEGACY_RULE_PACK_NAME:
        return RulePack(load_yaml(path), path)
    try:
        return RulePack(load_yaml(path), path)  # a legacy-named pack migrated to the current schema still counts
    except InputError as exc:
        reason = str(exc)
    replacement = path.with_name(DEFAULT_RULE_PACK.name)
    if not replacement.is_file():
        replacement = DEFAULT_RULE_PACK
    pack = RulePack(load_yaml(replacement), replacement)
    pack.notice = (f"{path} is the rule pack's name before v0.2.0 and does not load ({reason}); used {replacement} instead. "
                   f"Point modules.aea.rule_pack in _bmad/config.toml at {replacement}, or migrate your tailored copy.")
    print(json.dumps({"notice": pack.notice}), file=sys.stderr)
    return pack


class RulePack:
    notice: str | None = None  # set by load_pack when it replaced a stale pack

    def __init__(self, data, path: Path):
        if not isinstance(data, dict):
            raise InputError(f"rule pack {path} is not a mapping")
        self.path = path
        self.layers = list(data.get("layers") or [])
        self.elements, self.unmapped = {}, {}
        for e in entries_of(data, "elements", path, REQUIRED_KEYS["elements"]):
            if "model_as" in e:
                self.unmapped[e["togaf"]] = e
            elif "archimate" in e and "layer" in e:
                self.elements[e["togaf"]] = e
            else:
                raise InputError(f"rule pack {path}: {e.get('id', e['togaf'])} needs `archimate` and `layer`, or `model_as`")
        self.relationships = entries_of(data, "relationships", path, REQUIRED_KEYS["relationships"])
        self.phases = {}
        for phase, spec in (data.get("phases") or {}).items():
            spec = spec if isinstance(spec, dict) else {}
            types = spec.get("types") or {}
            if not isinstance(types, dict) or any(not isinstance(v, list) for v in types.values()):
                raise InputError(f"rule pack {path}: phases.{phase}.types must map a layer to a list of TOGAF® entity types")
            self.phases[str(phase)] = {
                "layers": list(spec.get("layers") or []),
                "types": {str(k): list(v) for k, v in types.items()},
                "append_only": list(spec.get("append_only") or []),
                "append_relationships": list(spec.get("append_relationships") or []),
                "gap_types": list(spec.get("gap_types") or []),
                "source_pattern": None,
                "source_hint": spec.get("source_hint") or "",
                "forbidden": entries_of(spec, "forbidden", path, REQUIRED_KEYS["forbidden"]),
                "completeness": entries_of(spec, "completeness", path, REQUIRED_KEYS["completeness"]),
            }
            if spec.get("source_pattern") is not None:
                if not isinstance(spec["source_pattern"], str) or not isinstance(spec.get("source_hint"), str) or not spec["source_hint"]:
                    raise InputError(f"rule pack {path}: phases.{phase}.source_pattern must be a regular expression, with a `source_hint` saying the form in words")
                try:
                    self.phases[str(phase)]["source_pattern"] = re.compile(spec["source_pattern"], re.IGNORECASE)
                except re.error as exc:
                    raise InputError(f"rule pack {path}: phases.{phase}.source_pattern: {exc}") from exc
            for allowance in self.phases[str(phase)]["append_relationships"]:
                if not isinstance(allowance, dict) or not isinstance(allowance.get("layer"), str) or allowance.get("type") not in RELATIONSHIP_TYPES or (allowance.get("label") is not None and not isinstance(allowance["label"], str)):
                    raise InputError(f"rule pack {path}: phases.{phase}.append_relationships entries are {{layer, type, label?}}")
            for entry in self.phases[str(phase)]["completeness"]:
                problems = generic_check_problems(entry)
                if problems:
                    raise InputError(f"rule pack {path}: phases.{phase} check {entry.get('id', entry['check'])}: " + "; ".join(problems))
        self.views = parse_views(data.get("views"), path)
        seen = {}
        for _, entry in self.entries():
            label = entry.get("id") or entry.get("togaf") or entry.get("check") or f"{entry.get('source')} {entry.get('type')} {entry.get('target')}"
            problems = rule_problems(entry)
            if problems:
                raise InputError(f"rule pack {path}: rule {label}: " + "; ".join(problems))
            if entry["id"] in seen:
                raise InputError(f"rule pack {path}: rule id {entry['id']} is used twice")
            seen[entry["id"]] = entry

    def entries(self):
        for entry in list(self.elements.values()) + list(self.unmapped.values()):
            yield "elements", entry
        for entry in self.relationships:
            yield "relationships", entry
        for phase, spec in self.phases.items():
            for kind in ("forbidden", "completeness"):
                for entry in spec[kind]:
                    yield f"phases.{phase}.{kind}", entry

    def allowing_rule(self, source_type: str, rel_type: str, target_type: str, source_layer: str):
        """The rule that allows this relationship between ArchiMate types, or None. Typed rules first."""
        for rule in self.relationships:
            if rule["source"] != "any" and rule["source"] == source_type and rel_type in as_list(rule["type"]) and target_type in as_list(rule["target"]):
                return rule
        for rule in self.relationships:
            if rule["source"] != "any" or rel_type not in as_list(rule["type"]):
                continue
            if rule.get("same_type") and source_type != target_type:
                continue
            if rule.get("source_layers") and source_layer not in rule["source_layers"]:
                continue
            if source_type in (rule.get("source_exclude") or []):
                continue
            if rule.get("target_types") and target_type not in rule["target_types"]:
                continue
            return rule
        return None

    def forbidding_rule(self, phase: str, source_type: str, rel_type: str, target_type: str):
        for rule in (self.phases.get(phase) or {}).get("forbidden", []):
            if rule["source"] == source_type and rule["type"] == rel_type and rule["target"] == target_type:
                return rule
        return None

    def completeness(self, phase: str) -> dict[str, dict]:
        return {c["check"]: c for c in (self.phases.get(phase) or {}).get("completeness", [])}

    def gap_types(self) -> tuple:
        """TOGAF types the gap analysis covers: every phase's `gap_types` in pack order, or the v0.1 set."""
        found = []
        for spec in self.phases.values():
            found += [t for t in spec["gap_types"] if t not in found]
        return tuple(found) or GAP_MATRIX_TYPES


def names_list(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) and v for v in value)


def generic_check_problems(entry: dict) -> list[str]:
    """Shape problems of a `kind: related | reaches` completeness check; none for a built-in check."""
    kind = entry.get("kind")
    if kind is None:
        return []
    if kind not in CHECK_KINDS:
        return [f"`kind` is {kind!r}; use one of {', '.join(CHECK_KINDS)}, or leave it out for a built-in check"]
    problems = [] if names_list(entry.get("subject")) else ["`subject` must be a list of TOGAF® entity or ArchiMate® element type names"]
    if entry.get("pending") is not None and not isinstance(entry["pending"], bool):
        problems.append("`pending` must be true or false")
    if entry.get("subject_gap") is not None and (not isinstance(entry["subject_gap"], list) or not entry["subject_gap"] or any(g not in GAP_STATUSES for g in entry["subject_gap"])):
        problems.append(f"`subject_gap` must be a list of gap values: {', '.join(GAP_STATUSES)}")
    if kind == "related":
        if entry.get("direction") not in ("out", "in"):
            problems.append("`direction` must be `out` (subject is the source) or `in` (subject is the target)")
        if not all(r in RELATIONSHIP_TYPES for r in as_list(entry.get("relationship"))) or not entry.get("relationship"):
            problems.append("`relationship` must be a relationship type or a list of them")
        if not names_list(entry.get("other")):
            problems.append("`other` must be a list of TOGAF® entity or ArchiMate® element type names")
        for key in ("min", "max"):
            value = entry.get(key)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                problems.append(f"`{key}` must be a whole number, 0 or more")
        if entry.get("label") is not None and not isinstance(entry["label"], str):
            problems.append("`label` must be text")
    else:
        along = entry.get("along")
        if not isinstance(along, list) or not along or any(not isinstance(s, dict) or s.get("relationship") not in RELATIONSHIP_TYPES or s.get("direction") not in ("out", "in") for s in along):
            problems.append("`along` must be a list of {relationship, direction: out | in}")
        if not names_list(entry.get("anchors")):
            problems.append("`anchors` must be a list of TOGAF® entity or ArchiMate® element type names")
        value = entry.get("max_steps")
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
            problems.append("`max_steps` must be a whole number, 1 or more")
    return problems


def parse_views(views, path: Path) -> list[dict]:
    """The rule pack's top-level `views`: generated catalogs and matrices, kept apart from the rules."""
    if views is None:
        return []
    if not isinstance(views, list):
        raise InputError(f"rule pack {path}: `views` must be a list")
    seen = set()
    for i, view in enumerate(views):
        where = f"rule pack {path}: views[{i}]"
        if not isinstance(view, dict):
            raise InputError(f"{where} must be a mapping")
        file = view.get("file")
        if not isinstance(file, str) or not VIEW_FILE.match(file) or file in BUILT_IN_VIEWS or file in seen:
            raise InputError(f"{where}: `file` must be a unique kebab-case .md name, not one of {', '.join(BUILT_IN_VIEWS)}")
        seen.add(file)
        if view.get("kind") not in VIEW_KINDS:
            raise InputError(f"{where}: `kind` must be one of {', '.join(VIEW_KINDS)}")
        if not isinstance(view.get("title"), str) or not names_list(view.get("rows")):
            raise InputError(f"{where}: needs a `title` and `rows`, a list of type names")
        if view.get("intro") is not None and not isinstance(view["intro"], str):
            raise InputError(f"{where}: `intro` must be text")
        if view["kind"] == "catalog":
            columns = view.get("columns")
            if not isinstance(columns, list) or not columns:
                raise InputError(f"{where}: a catalog needs `columns`")
            for column in columns:
                ok = isinstance(column, dict) and isinstance(column.get("heading"), str)
                if ok and "field" in column:
                    ok = column["field"] in VIEW_FIELDS
                elif ok and "attribute" in column:
                    ok = isinstance(column["attribute"], str) and bool(column["attribute"])
                elif ok:
                    ok = column.get("relationship") in RELATIONSHIP_TYPES and column.get("direction") in ("out", "in") and names_list(column.get("other"))
                if not ok:
                    raise InputError(f"{where}: each column is {{heading, field: {' | '.join(VIEW_FIELDS)}}}, {{heading, attribute: <name>}} or {{heading, relationship, direction: out | in, other, label?}}")
        else:
            paths = view.get("paths")
            if not names_list(view.get("columns")) or not isinstance(paths, list) or not paths or any(
                not isinstance(p, list) or not p or any(not isinstance(s, dict) or s.get("relationship") not in RELATIONSHIP_TYPES or s.get("direction") not in ("out", "in") for s in p) for p in paths
            ):
                raise InputError(f"{where}: a matrix needs `columns` (type names) and `paths`, a list of step lists {{relationship, direction}}")
            if view.get("cell", "mark") not in ("mark", "access"):
                raise InputError(f"{where}: `cell` must be `mark` or `access`")
    return views


def bad_fields(item: dict, strings: tuple, required: tuple = (), integers: tuple = ()) -> list[str]:
    """Field problems that would break checking or rendering: missing, or the wrong scalar type."""
    problems = [f"`{k}` is missing" for k in required if item.get(k) in (None, "")]
    for key in strings:
        if item.get(key) is not None and not isinstance(item[key], str):
            problems.append(f"`{key}` must be text")
    for key in integers:
        value = item.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
            problems.append(f"`{key}` must be a whole number")
    return problems


class Model:
    def __init__(self, repository: Path, allow_missing: bool = False):
        self.repository = repository
        model_dir = repository / "model"
        self.files: dict[str, object] = {}
        self.elements: dict[str, dict] = {}
        self.relationships: list[dict] = []
        self.open_questions: list[dict] = []
        self.manifest = None  # manifest.yaml beside model/, when there is one
        self.initiatives: dict[str, dict] = {}  # its `initiatives` registry, by id
        self.initiative: dict | None = None  # set on a copy scoped by `scope_to_initiative`
        self.full: "Model | None" = None  # the whole model a scoped copy was cut from
        if not model_dir.is_dir():
            if not allow_missing:
                raise InputError(f"no model folder at {model_dir}")
            return
        for path in sorted(model_dir.glob("*.yaml")):
            self.files[path.stem] = load_yaml(path) or {}
        if (repository / MANIFEST_FILE).is_file():
            self.manifest = load_yaml(repository / MANIFEST_FILE) or {}

    def index_manifest(self, findings: list):
        """The manifest's `initiatives` registry: each entry {id, name?, status?, owner?}, ids unique and kebab-case."""
        if self.manifest is None:
            return
        if not isinstance(self.manifest, dict):
            findings.append(finding("error", "schema", f"{MANIFEST_FILE} is not a mapping", file=MANIFEST_FILE))
            return
        entries = self.manifest.get("initiatives") or []
        if not isinstance(entries, list):
            findings.append(finding("error", "schema", "`initiatives` must be a list", file=MANIFEST_FILE))
            return
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict):
                findings.append(finding("error", "schema", f"initiatives[{i}] must be a mapping", file=MANIFEST_FILE))
                continue
            iid = entry.get("id")
            problems = [] if isinstance(iid, str) and ID_PATTERN.match(iid) else [f"id {iid!r} is missing or not kebab-case"]
            problems += bad_fields(entry, strings=("name", "status", "owner", "description"))
            if not problems and entry.get("status") is not None and entry["status"] not in INITIATIVE_STATUSES:
                problems.append(f"`status` is {entry['status']!r}; use one of {', '.join(INITIATIVE_STATUSES)}")
            if not problems and iid in self.initiatives:
                problems.append(f"initiative id {iid!r} is listed twice")
            if problems:
                findings.append(finding("error", "schema", f"initiatives[{i}]: " + "; ".join(problems), file=MANIFEST_FILE))
                continue
            self.initiatives[iid] = {"id": iid, **{k: entry[k] for k in ("name", "status", "owner") if entry.get(k) is not None}}

    def index(self, findings: list, pack: RulePack):
        self.index_manifest(findings)
        for layer, data in self.files.items():
            file = f"model/{layer}.yaml"
            if not isinstance(data, dict):
                findings.append(finding("error", "schema", f"{file} is not a mapping", file=file))
                continue
            if data.get("layer") != layer:
                findings.append(finding("error", "schema", f"`layer` is {data.get('layer')!r}, expected {layer!r} to match the file name", file=file))
            if layer not in pack.layers:
                findings.append(finding("error", "schema", f"{layer!r} is not a layer in the rule pack", file=file))
            for section in ("elements", "relationships", "open_questions"):
                items = data.get(section) or []
                if not isinstance(items, list):
                    findings.append(finding("error", "schema", f"`{section}` must be a list", file=file))
                    continue
                for i, item in enumerate(items):
                    if not isinstance(item, dict):
                        findings.append(finding("error", "schema", f"{section}[{i}] must be a mapping", file=file))
                        continue
                    getattr(self, f"_add_{section}")(dict(item), file, layer, findings)

    def _add_elements(self, element: dict, file: str, layer: str, findings: list):
        element["_file"], element["_layer"] = file, layer
        eid = element.get("id")
        if not isinstance(eid, str) or not ID_PATTERN.match(eid):
            findings.append(finding("error", "schema", f"element id {eid!r} is missing or not kebab-case", file=file))
            return
        problems = bad_fields(element, strings=("type", "name", "description", "source", "gap", "gap_note"), required=("type",), integers=("order",))
        if not problems and element.get("gap") is not None and element["gap"] not in GAP_STATUSES:
            problems.append(f"`gap` is {element['gap']!r}; use one of {', '.join(GAP_STATUSES)}")
        problems += attribute_problems(element) + initiative_problems(element)
        if problems:
            findings.append(finding("error", "schema", "; ".join(problems), file=file, element=eid))
            return
        if eid in self.elements:
            findings.append(finding("error", "schema", f"duplicate element id {eid!r} (also in {self.elements[eid]['_file']})", file=file, element=eid))
            return
        self.elements[eid] = element

    def _add_relationships(self, rel: dict, file: str, layer: str, findings: list):
        rel["_file"], rel["_layer"] = file, layer
        problems = bad_fields(rel, strings=("source", "type", "target", "label", "basis", "access"), required=("source", "type", "target"))
        if not problems and rel.get("basis") is not None and rel["basis"] not in RELATIONSHIP_BASES:
            problems.append(f"`basis` is {rel['basis']!r}; use one of {', '.join(RELATIONSHIP_BASES)}")
        if not problems and rel.get("access") is not None:
            if rel["type"] != "access":
                problems.append("`access` applies only to an `access` relationship")
            elif rel["access"] not in ACCESS_TYPES:
                problems.append(f"`access` is {rel['access']!r}; use one of {', '.join(ACCESS_TYPES)}")
        problems += attribute_problems(rel) + initiative_problems(rel)
        if problems:
            findings.append(finding("error", "schema", f"relationship {rel.get('source')!r} -> {rel.get('target')!r}: " + "; ".join(problems), file=file))
            return
        self.relationships.append(rel)

    def _add_open_questions(self, question: dict, file: str, layer: str, findings: list):
        problems = bad_fields(question, strings=("about", "question", "owner"), required=("question",)) + initiative_problems(question)
        if problems:
            findings.append(finding("error", "schema", "open question: " + "; ".join(problems), file=file))
            return
        entry = {"about": question.get("about", "model"), "question": question.get("question", ""), "owner": question.get("owner"), "file": file}
        if initiatives_of(question):  # only when tagged, so untagged models print exactly as before
            entry["initiatives"] = initiatives_of(question)
        self.open_questions.append(entry)


def initiative_problems(item: dict) -> list[str]:
    """`initiative` is one kebab-case initiative id; `initiatives` a list of them. Both are optional."""
    problems = []
    one, many = item.get("initiative"), item.get("initiatives")
    if one is not None and not (isinstance(one, str) and ID_PATTERN.match(one)):
        problems.append("`initiative` must be one kebab-case initiative id")
    if many is not None and not (isinstance(many, list) and all(isinstance(i, str) and ID_PATTERN.match(i) for i in many)):
        problems.append("`initiatives` must be a list of kebab-case initiative ids")
    return problems


def initiatives_of(item: dict) -> list[str]:
    """The initiatives an element, relationship or open question belongs to, in the order written; none = shared."""
    found = [item["initiative"]] if isinstance(item.get("initiative"), str) else []
    found += [i for i in item.get("initiatives") or [] if isinstance(i, str)] if isinstance(item.get("initiatives"), list) else []
    return list(dict.fromkeys(found))


def in_initiative(item: dict, initiative: str) -> bool:
    """Whether an item is in an initiative's scope: shared (tagged with no initiative), or tagged with this one."""
    tags = initiatives_of(item)
    return not tags or initiative in tags


def initiative_status(model: "Model", initiative: str) -> str:
    """An initiative's registry status; one the registry does not list (or with no status) counts as active."""
    return (model.initiatives.get(initiative) or {}).get("status") or "active"


def initiative_label(entry: dict) -> str:
    """`Name (`id`), status, owner X` for a scope stamp on views, packs and handoffs."""
    text = f"{entry['name']} (`{entry['id']}`)" if entry.get("name") else f"`{entry['id']}`"
    return text + "".join(f", {part}" for part in (entry.get("status"), f"owner {entry['owner']}" if entry.get("owner") else None) if part)


def initiative_stamp(entry: dict) -> str:
    return f"_Initiative scope: {initiative_label(entry)}. Shared enterprise elements, plus those tagged for this initiative; other initiatives' work is left out._"


def resolve_initiative(model: "Model", initiative: str) -> dict:
    """The registry entry for `--initiative`; refused when the registry does not list it, or, with no registry,
    when nothing in the model is tagged with it."""
    if not ID_PATTERN.match(initiative):
        raise InputError(f"--initiative {initiative!r} is not a kebab-case initiative id")
    if initiative in model.initiatives:
        return model.initiatives[initiative]
    if model.initiatives:
        raise InputError(f"--initiative {initiative!r} is not in the `initiatives` registry of {MANIFEST_FILE}; it lists {', '.join(sorted(model.initiatives))}")
    items = list(model.elements.values()) + model.relationships + model.open_questions
    if not any(initiative in initiatives_of(item) for item in items):
        raise InputError(f"--initiative {initiative!r}: no element, relationship or open question is tagged with it, and there is no {MANIFEST_FILE} registry")
    return {"id": initiative}


def scope_to_initiative(model: "Model", initiative: str) -> "Model":
    """A copy of the model holding the shared enterprise elements and those of one initiative: elements tagged with
    no initiative or with this one, the relationships (in scope themselves) among them, and the open questions in
    scope about them. A relationship to an element the whole model lacks stays, so `check` still reports it dangling."""
    entry = resolve_initiative(model, initiative)
    scoped = object.__new__(Model)
    scoped.repository, scoped.files, scoped.manifest, scoped.initiatives = model.repository, model.files, model.manifest, model.initiatives
    scoped.initiative, scoped.full = entry, model
    scoped.elements = {e: el for e, el in model.elements.items() if in_initiative(el, initiative)}
    kept = lambda eid: eid in scoped.elements or eid not in model.elements
    scoped.relationships = [r for r in model.relationships if in_initiative(r, initiative) and kept(r.get("source")) and kept(r.get("target"))]
    scoped.open_questions = [q for q in model.open_questions if in_initiative(q, initiative) and kept(q.get("about"))]
    return scoped


def attribute_problems(item: dict) -> list[str]:
    """`attributes` is an optional free map on an element or a relationship; anything else breaks rendering and export."""
    if item.get("attributes") is not None and not isinstance(item["attributes"], dict):
        return ["`attributes` must be a mapping of names to values"]
    return []


def attributes_of(item: dict) -> dict:
    """An element's or relationship's `attributes`, keys as text, without empty values."""
    values = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
    return {str(k): v for k, v in values.items() if v not in (None, "", [], {})}


def attribute_value(value, separator: str = ", ") -> str:
    """One attribute value as text: a list joined by `separator`, a mapping as JSON, a boolean as YAML writes it."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return separator.join(attribute_value(v, separator) for v in value if v not in (None, ""))
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def finding(severity: str, rule: str, message: str, **where) -> dict:
    item = {"severity": severity, "rule": rule, "message": message}
    item.update({k: v for k, v in where.items() if v is not None})
    return item


def in_phase(spec: dict, element: dict) -> bool:
    """Whether a phase writes this element: its layer is the phase's, and its type is listed if the layer narrows types."""
    layer = element.get("_layer") or element.get("layer")
    types = spec.get("types") or {}
    return layer in (spec.get("layers") or []) and (layer not in types or element.get("type") in types[layer])


def require_phase(pack: RulePack, phase: str | None):
    if phase is not None and phase not in pack.phases:
        raise InputError(f"phase {phase!r} is not in the rule pack; it defines {', '.join(sorted(pack.phases)) or 'none'}")


def load(repository: str, rule_pack: str | None, allow_missing: bool = False):
    pack = load_pack(rule_pack)
    model = Model(Path(repository), allow_missing)
    findings: list[dict] = []
    model.index(findings, pack)
    return pack, model, findings


def archimate_type(element: dict, pack: RulePack) -> str | None:
    entry = pack.elements.get(element.get("type"))
    return entry["archimate"] if entry else None


def ends(model: Model, rel: dict):
    return model.elements.get(rel.get("source")), model.elements.get(rel.get("target"))


def plans_change(model: Model, pack: RulePack, rel: dict) -> bool:
    """Whether either end of a relationship is an implementation and migration element."""
    return any(el is not None and archimate_type(el, pack) in IMPLEMENTATION_TYPES for el in ends(model, rel))


# ---------------------------------------------------------------- check


def check_elements(model: Model, pack: RulePack, phase: str | None, findings: list):
    untraced = "error" if phase and "source-traced" in pack.completeness(phase) else "warning"
    for eid, element in model.elements.items():
        file, togaf = element["_file"], element["type"]
        if not element.get("name"):
            findings.append(finding("error", "schema", "element has no `name`", file=file, element=eid))
        if togaf in pack.unmapped:
            entry = pack.unmapped[togaf]
            findings.append(finding("error", "unmapped-entity", f"{togaf} has no ArchiMate® element type; model it as {entry['model_as']}", file=file, element=eid, rule_id=entry["id"], unverified_rule=not settled(entry)))
            continue
        entry = pack.elements.get(togaf)
        if entry is None:
            findings.append(finding("error", "unknown-type", f"{togaf!r} is not a TOGAF® entity type in the rule pack", file=file, element=eid))
            continue
        if entry["layer"] != element["_layer"]:
            findings.append(finding("error", "wrong-layer", f"{togaf} belongs in {entry['layer']}.yaml, not {element['_layer']}.yaml", file=file, element=eid))
        spec = pack.phases.get(phase) or {}
        if spec.get("source_pattern") and element.get("source") and "source-traced" in pack.completeness(phase) and in_phase(spec, element) and not spec["source_pattern"].match(str(element["source"]).strip()):
            findings.append(finding("error", "source-traced", f"`source` {element['source']!r} must be {spec['source_hint']}", file=file, element=eid))
        if not element.get("source"):
            findings.append(finding(untraced, "source-traced", "element has no `source` tracing it to the input", file=file, element=eid))


def check_relationships(model: Model, pack: RulePack, phase: str | None, findings: list):
    for rel in model.relationships:
        file = rel["_file"]
        label = f"{rel.get('source')} -[{rel.get('type')}]-> {rel.get('target')}"
        source, target = ends(model, rel)
        if rel.get("type") not in RELATIONSHIP_TYPES:
            findings.append(finding("error", "schema", f"{label}: unknown relationship type", file=file, relationship=label))
            continue
        missing = [end for end, el in (("source", source), ("target", target)) if el is None]
        if missing:
            findings.append(finding("error", "dangling", f"{label}: {' and '.join(missing)} not found in the model", file=file, relationship=label))
            continue
        if source["_layer"] != rel["_layer"]:
            findings.append(finding("warning", "relationship-file", f"{label}: kept in {file} but its source is in {source['_file']}", file=file, relationship=label))
        s_type, t_type = archimate_type(source, pack), archimate_type(target, pack)
        if s_type is None or t_type is None:
            continue  # reported by check_elements
        if phase:
            forbidden = pack.forbidding_rule(phase, s_type, rel["type"], t_type)
            if forbidden:
                findings.append(finding("error", f"phase-{phase}-forbidden", f"{label}: {forbidden['why']}", file=file, relationship=label, rule_id=forbidden["id"], unverified_rule=not settled(forbidden)))
                continue
        allowed = pack.allowing_rule(s_type, rel["type"], t_type, source["_layer"])
        if allowed is None:
            findings.append(finding("error", "not-in-rule-pack", f"{label}: {s_type} -[{rel['type']}]-> {t_type} is not in the rule pack; if it is a valid ArchiMate® 3.2 relationship, add it to the pack with its rationale and sign-off", file=file, relationship=label))
        elif not settled(allowed):
            findings.append(finding("info", "unverified-rule", f"{label}: allowed by rule {allowed['id']}, not yet signed off ({allowed['rationale']})", file=file, relationship=label, rule_id=allowed["id"], unverified_rule=True))


def value_stream_parents(model: Model, pack: RulePack) -> dict[str, str]:
    parents = {}
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and rel.get("type") == "composition" and archimate_type(s, pack) == "Value Stream" and archimate_type(t, pack) == "Value Stream":
            parents[t["id"]] = s["id"]
    return parents


def owners(model: Model, pack: RulePack) -> dict[str, list[str]]:
    owned = defaultdict(list)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and rel.get("type") == "association" and rel.get("label") == "owns" and s.get("type") == "Organization Unit" and archimate_type(t, pack) == "Capability":
            owned[t["id"]].append(s["id"])
    return owned


def trace_edges(model: Model, pack: RulePack) -> dict[str, set]:
    """Directed steps that carry a motivation trace; associations carry none."""
    steps = defaultdict(set)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if not (s and t) or plans_change(model, pack, rel):
            continue
        kind = rel.get("type")
        if kind in {"realization", "influence"}:
            steps[s["id"]].add(t["id"])
        elif kind in {"composition", "aggregation"}:
            steps[s["id"]].add(t["id"])
            steps[t["id"]].add(s["id"])
        elif kind == "serving" and archimate_type(s, pack) == "Capability" and archimate_type(t, pack) == "Value Stream":
            steps[t["id"]].add(s["id"])
    return steps


def nearest_motivation(model: Model, pack: RulePack, start: str, steps, anchors: set) -> list[str]:
    seen, queue, found, depth_found = {start}, deque([(start, 0)]), [], None
    while queue:
        node, depth = queue.popleft()
        if depth_found is not None and depth > depth_found:
            break
        if node != start and archimate_type(model.elements[node], pack) in anchors:
            found.append(node)
            depth_found = depth
            continue
        for nxt in sorted(steps[node]):
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, depth + 1))
    return found


def trace_anchors(pack: RulePack, phase: str = "b") -> set:
    checks = pack.completeness(phase)
    rule = checks.get("motivation-trace") or checks.get("vision-traced") or {}
    return set(rule.get("trace_to") or ["Driver", "Goal", "Outcome"])


def eliminated(model: Model, eid: str) -> bool:
    return model.elements[eid].get("gap") == "eliminated"


def check_gaps(model: Model, pack: RulePack, findings: list):
    """Target-state elements that rely only on elements being eliminated."""
    served, realized, parent_cap = defaultdict(list), defaultdict(list), {}
    for rel in model.relationships:
        s, t = ends(model, rel)
        if not (s and t) or plans_change(model, pack, rel):
            continue
        s_kind, t_kind = archimate_type(s, pack), archimate_type(t, pack)
        if rel.get("type") == "serving" and s_kind == "Capability" and t_kind == "Value Stream":
            served[t["id"]].append(s["id"])
        if rel.get("type") == "realization" and t_kind == "Capability":
            realized[t["id"]].append(s["id"])
        if rel.get("type") in {"composition", "aggregation"} and s_kind == t_kind == "Capability":
            parent_cap[t["id"]] = s["id"]
    for eid in model.elements:
        if eliminated(model, eid):
            continue
        el = model.elements[eid]
        if served[eid] and all(eliminated(model, c) for c in served[eid]):
            findings.append(finding("warning", "gap-consistency", "every capability serving this stage is eliminated", file=el["_file"], element=eid))
        if realized[eid] and all(eliminated(model, r) for r in realized[eid]):
            findings.append(finding("warning", "gap-consistency", "every element realizing this capability is eliminated", file=el["_file"], element=eid))
        if eid in parent_cap and eliminated(model, parent_cap[eid]):
            findings.append(finding("warning", "gap-consistency", f"its parent capability {parent_cap[eid]} is eliminated", file=el["_file"], element=eid))


def check_initiative_tags(model: Model, findings: list):
    """With an `initiatives` registry, every initiative an item is tagged with must be in it."""
    if not model.initiatives:
        return
    items = ([(el, {"element": eid}) for eid, el in model.elements.items()]
             + [(r, {"relationship": f"{r['source']} -[{r['type']}]-> {r['target']}"}) for r in model.relationships]
             + [(q, {"element": q["about"]}) for q in model.open_questions])
    for item, where in items:
        unknown = [i for i in initiatives_of(item) if i not in model.initiatives]
        if unknown:
            findings.append(finding("warning", "initiative-unknown", f"tagged with {', '.join(unknown)}, not in the `initiatives` registry of {MANIFEST_FILE}",
                                    file=item.get("_file") or item.get("file"), hint=f"Add {'them' if len(unknown) > 1 else 'it'} to {MANIFEST_FILE} with a status and owner, or fix the tag.", **where))


def realized_by_work_package(model: Model, pack: RulePack, wp: str) -> list[tuple[str, str]]:
    """(element, deliverable or gap) pairs a Work Package reaches: through a Deliverable that realizes the element, or a Gap
    both are associated with. Implementation and motivation elements are left out: planning and why, not change."""
    reached = []
    for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
        reached += [(t, d) for t in targets(model, pack, d, ("realization",))]
    for gap in targets(model, pack, wp, ("association",), "out", ("Gap",)) + targets(model, pack, wp, ("association",), "in", ("Gap",)):
        reached += [(t, gap) for t in targets(model, pack, gap, ("association",), "out") + targets(model, pack, gap, ("association",), "in")]
    return [(e, via) for e, via in reached if archimate_type(model.elements[e], pack) not in IMPLEMENTATION_TYPES and model.elements[e].get("_layer") != "motivation"]


def initiative_touches(model: Model, pack: RulePack) -> dict[str, dict[str, set]]:
    """For each element, the initiatives that change it and how: it is tagged with one and `enhanced` or `eliminated`;
    a relationship labelled `replaces`, `retires` or `modifies` from an element of one points at it; or a Work Package of
    one delivers it, through a Deliverable or a Gap."""
    touches = defaultdict(lambda: defaultdict(set))
    for eid, el in model.elements.items():
        if el.get("gap") in ("enhanced", "eliminated"):
            for i in initiatives_of(el):
                touches[eid][i].add("retires it" if el["gap"] == "eliminated" else "modifies it")
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and str(rel.get("label") or "").strip().lower() in CHANGE_LABELS:
            for i in initiatives_of(rel) or initiatives_of(s):
                touches[t["id"]][i].add(f"{str(rel['label']).strip().lower()} it through `{s['id']}`")
    for wp in sorted(e for e in model.elements if of_type(model, pack, e, "Work Package")):
        for e, via in realized_by_work_package(model, pack, wp):
            for i in initiatives_of(model.elements[wp]) or initiatives_of(model.elements[via]):
                touches[e][i].add(f"schedules Work Package `{wp}`")
    return touches


def check_initiative_collisions(model: Model, pack: RulePack, findings: list):
    """Two or more initiatives changing the same capability, application, technology node or baseline element: a
    warning when at least two are active, else (a completed or proposed one among them) an info. Judged on the whole
    model; a scoped copy reports only the collisions its initiative is part of."""
    whole = model.full or model
    scope = (model.initiative or {}).get("id")
    for eid, by_initiative in sorted(initiative_touches(whole, pack).items()):
        el = whole.elements[eid]
        if len(by_initiative) < 2 or (scope and scope not in by_initiative):
            continue
        if not (archimate_type(el, pack) in COLLISION_TYPES or el.get("gap") != "new"):
            continue
        ids = sorted(by_initiative)
        statuses = {i: initiative_status(whole, i) for i in ids}
        active = [i for i in ids if statuses[i] == "active"]
        parts = [f"`{i}` ({statuses[i]}) {' and '.join(sorted(by_initiative[i]))}" for i in ids]
        severity = "warning" if len(active) >= 2 else "info"
        hint = ("Agree which initiative owns the change: sequence their Work Packages with a `triggering` between them, merge the work into one "
                "initiative, or record the decision as an open question for the architecture review board." if severity == "warning" else
                "One of them is not active; confirm the later change builds on the earlier one, then retag or close the finished initiative.")
        findings.append(finding(severity, "initiative-collision", f"{len(ids)} initiatives change this {el['type']}: " + "; ".join(parts),
                                file=el["_file"], element=eid, initiatives=ids, hint=hint))


def work_package_dependencies(model: Model, pack: RulePack) -> list[tuple[str, str, str]]:
    """(before, after, how) for each Work Package that must come before another: it triggers or flows to it, or the
    other is associated with a Deliverable it realizes (takes that Deliverable as an input). In model order."""
    is_wp = lambda e: e in model.elements and of_type(model, pack, e, "Work Package")
    found = {}
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if rel.get("type") in ("triggering", "flow") and is_wp(s) and is_wp(t) and s != t:
            found.setdefault((s, t), "triggers" if rel["type"] == "triggering" else "flows to")
    for wp in (e for e in model.elements if is_wp(e)):
        for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
            for user in targets(model, pack, d, ("association",), "out") + targets(model, pack, d, ("association",), "in"):
                if is_wp(user) and user != wp:
                    found.setdefault((wp, user), f"feeds Deliverable `{d}` to")
    return [(a, b, how) for (a, b), how in found.items()]


def check_plateau_sequence(model: Model, pack: RulePack, findings: list):
    """A Work Package that comes before another (triggers it, flows to it, or feeds it a Deliverable) but completes
    towards a later Plateau than it. Judged on the whole model; a scoped copy reports those touching its scope."""
    whole = model.full or model
    sequence = plateau_sequence(whole, pack)
    if len(sequence) < 2:
        return
    placed, rank = work_package_plateaus(whole, pack, sequence), {p: i for i, p in enumerate(sequence)}
    for a, b, how in sorted(work_package_dependencies(whole, pack)):
        if model.full is not None and a not in model.elements and b not in model.elements:
            continue
        pa, pb = placed.get(a), placed.get(b)
        if pa and pb and rank[pa] > rank[pb]:
            findings.append(finding(
                "warning", "plateau-sequence",
                f"`{a}` {how} `{b}`, but `{a}` completes towards Plateau `{pa}` (#{rank[pa] + 1}), after `{b}`'s Plateau `{pb}` (#{rank[pb] + 1})",
                file=whole.elements[a]["_file"], element=a, relationship=f"{a} -> {b}",
                hint=f"Move `{a}`'s Deliverables to Plateau `{pb}` or earlier, move `{b}` later, or drop the dependency if `{b}` does not need `{a}` first."))


def matches(element: dict, names, pack: RulePack) -> bool:
    """A rule pack type list names TOGAF entities (the model's `type`) or ArchiMate elements."""
    return element.get("type") in names or archimate_type(element, pack) in names


def is_subject(model: Model, pack: RulePack, check: dict, eid: str) -> bool:
    """A generic check's subject: not being eliminated, of a `subject` type, and of a `subject_gap` value when one is set."""
    el = model.elements[eid]
    if eliminated(model, eid) or not matches(el, check["subject"], pack):
        return False
    return check.get("subject_gap") is None or el.get("gap") in check["subject_gap"]


def pending_or_error(model: Model, check: dict, eid: str, message: str, asked_about: set, findings: list):
    el = model.elements[eid]
    if check.get("pending") and eid in asked_about:
        findings.append(finding("warning", f"{check['check']}-pending", f"{message}; an open question about it is recorded", file=el["_file"], element=eid, rule_id=check["id"]))
    else:
        findings.append(finding("error", check["check"], message, file=el["_file"], element=eid, rule_id=check["id"]))


def check_related(model: Model, pack: RulePack, check: dict, asked_about: set, findings: list):
    """`kind: related`: each subject has between `min` and `max` relationships of the given type to or from `other`."""
    kinds, out = as_list(check["relationship"]), check["direction"] == "out"
    low, high = check.get("min", 1), check.get("max")
    linked = defaultdict(set)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if not (s and t) or rel.get("type") not in kinds or (check.get("label") is not None and rel.get("label") != check["label"]):
            continue
        subject, other = (s, t) if out else (t, s)
        if matches(other, check["other"], pack):
            linked[subject["id"]].add(other["id"])
    arrow = f"-[{'|'.join(kinds)}{':' + check['label'] if check.get('label') else ''}]->"
    shape = f"{arrow} {' or '.join(check['other'])}" if out else f"{' or '.join(check['other'])} {arrow} it"
    for eid in sorted(model.elements):
        el = model.elements[eid]
        if not is_subject(model, pack, check, eid):
            continue
        count = len(linked[eid])
        if count < low:
            pending_or_error(model, check, eid, f"{el['type']} has {count} of {shape}; needs at least {low}", asked_about, findings)
        elif high is not None and count > high:
            findings.append(finding("error", check["check"], f"{el['type']} has {count} of {shape} ({', '.join(sorted(linked[eid]))}); allows at most {high}", file=el["_file"], element=eid, rule_id=check["id"]))


def check_reaches(model: Model, pack: RulePack, check: dict, asked_about: set, findings: list):
    """`kind: reaches`: each subject reaches an `anchors` element along the `along` steps, in any order, within `max_steps` when set."""
    steps = defaultdict(set)
    allowed = {(s["relationship"], s["direction"]) for s in check["along"]}
    for rel in model.relationships:
        s, t = ends(model, rel)
        if not (s and t):
            continue
        if (rel.get("type"), "out") in allowed:
            steps[s["id"]].add(t["id"])
        if (rel.get("type"), "in") in allowed:
            steps[t["id"]].add(s["id"])
    path = ", ".join(f"{s['relationship']} {s['direction']}" for s in check["along"])
    limit = check.get("max_steps")
    within = f" within {limit} steps" if limit else ""
    for eid in sorted(model.elements):
        el = model.elements[eid]
        if not is_subject(model, pack, check, eid):
            continue
        seen, queue, found = {eid}, deque([(eid, 0)]), False
        while queue and not found:
            node, depth = queue.popleft()
            if limit and depth >= limit:
                continue
            for nxt in sorted(steps[node]):
                if nxt in seen:
                    continue
                if matches(model.elements[nxt], check["anchors"], pack):
                    found = True
                    break
                seen.add(nxt)
                queue.append((nxt, depth + 1))
        if not found:
            pending_or_error(model, check, eid, f"{el['type']} reaches no {', '.join(check['anchors'])} along {path}{within}", asked_about, findings)


def check_completeness(model: Model, pack: RulePack, phase: str, findings: list):
    every = pack.completeness(phase)
    checks = {name: c for name, c in every.items() if not c.get("kind")}  # built-in checks, by name
    for check in every.values():
        if check.get("kind") == "related":
            check_related(model, pack, check, {q["about"] for q in model.open_questions}, findings)
        elif check.get("kind") == "reaches":
            check_reaches(model, pack, check, {q["about"] for q in model.open_questions}, findings)
    if "stage-ordered" in checks:
        by_stream = defaultdict(list)
        for stage, parent in value_stream_parents(model, pack).items():
            if not eliminated(model, stage):
                by_stream[parent].append(stage)
        for parent, stages in by_stream.items():
            seen = defaultdict(list)
            for stage in stages:
                order = model.elements[stage].get("order")
                if order is None:
                    findings.append(finding("error", "stage-ordered", "value stream stage has no `order`", file=model.elements[stage]["_file"], element=stage))
                else:
                    seen[order].append(stage)
            for order, same in seen.items():
                if len(same) > 1:
                    findings.append(finding("error", "stage-ordered", f"stages {', '.join(sorted(same))} share order {order}", file=model.elements[parent]["_file"], element=parent))
    if "stage-served" in checks:
        served = defaultdict(list)
        for rel in model.relationships:
            s, t = ends(model, rel)
            if s and t and rel.get("type") == "serving" and archimate_type(s, pack) == "Capability" and archimate_type(t, pack) == "Value Stream":
                served[t["id"]].append(s["id"])
        for stage in value_stream_parents(model, pack):
            if not served[stage] and not eliminated(model, stage):
                findings.append(finding("error", "stage-served", "value stream stage is served by no Capability", file=model.elements[stage]["_file"], element=stage))
    if "objective-measured" in checks:
        owned_question = {q["about"] for q in model.open_questions if q.get("owner")}
        for eid, el in model.elements.items():
            if el.get("type") != "Objective" or eliminated(model, eid):
                continue
            attributes = el.get("attributes") if isinstance(el.get("attributes"), dict) else {}
            measures = attributes.get("measures")
            if isinstance(measures, list) and any(isinstance(m, str) and m.strip() for m in measures):
                continue
            if eid in owned_question:
                findings.append(finding("warning", "measure-pending", "Objective has no measure yet; an open question about it names who owns setting one", file=el["_file"], element=eid))
            else:
                findings.append(finding("error", "objective-measured", "Objective has no `measures` and no open question about it naming an `owner` for setting one", file=el["_file"], element=eid))
    if "goal-driven" in checks:
        driven, assessment_goals, assessed_drivers = set(), defaultdict(set), set()
        for rel in model.relationships:
            s, t = ends(model, rel)
            if not (s and t):
                continue
            kinds = (archimate_type(s, pack), archimate_type(t, pack))
            if rel.get("type") == "influence" and kinds == ("Driver", "Goal"):
                driven.add(t["id"])
            elif rel.get("type") == "influence" and kinds == ("Assessment", "Goal"):
                assessment_goals[s["id"]].add(t["id"])
            elif rel.get("type") == "association" and set(kinds) == {"Assessment", "Driver"}:
                assessed_drivers.add(s["id"] if kinds[0] == "Assessment" else t["id"])
        for assessment, goals in assessment_goals.items():
            if assessment in assessed_drivers:
                driven |= goals
        for eid, el in model.elements.items():
            if archimate_type(el, pack) == "Goal" and not eliminated(model, eid) and eid not in driven:
                findings.append(finding("error", "goal-driven", "Goal is influenced by no Driver, directly or through an Assessment associated to one", file=el["_file"], element=eid))
    if "question-owned" in checks:
        for q in model.open_questions:
            if not q.get("owner"):
                findings.append(finding("error", "question-owned", f"open question about `{q['about']}` names no `owner`: {q['question']}", file=q["file"], element=q["about"]))
    if "phase-a-scope" in checks and not any(el["_layer"] == "business" for el in model.elements.values()):
        for eid, el in model.elements.items():
            if archimate_type(el, pack) == "Value Stream":
                findings.append(finding("error", "phase-a-scope", "Value Stream before Phase B: value streams are Phase B's work", file=el["_file"], element=eid))
        for rel in model.relationships:
            s, t = ends(model, rel)
            if s and t and rel.get("type") in {"composition", "aggregation"} and archimate_type(s, pack) == archimate_type(t, pack) == "Capability":
                findings.append(finding("error", "phase-a-scope", f"{s['id']} -[{rel['type']}]-> {t['id']}: capability decomposition is Phase B's work; keep Phase A capabilities top level", file=rel["_file"], relationship=f"{s['id']} -[{rel['type']}]-> {t['id']}"))
    owned = owners(model, pack)
    asked_about = {q["about"] for q in model.open_questions}
    steps = trace_edges(model, pack)
    anchors = trace_anchors(pack, phase)
    if "vision-traced" in checks:
        realizes_goal = set()
        for rel in model.relationships:
            s, t = ends(model, rel)
            if s and t and rel.get("type") == "realization" and s.get("type") == "Objective" and archimate_type(t, pack) == "Goal":
                realizes_goal.add(s["id"])
        for eid, el in model.elements.items():
            if eliminated(model, eid):
                continue
            if el.get("type") == "Objective" and eid not in realizes_goal:
                findings.append(finding("error", "vision-traced", "Objective realizes no Goal", file=el["_file"], element=eid))
            if archimate_type(el, pack) == "Capability" and not nearest_motivation(model, pack, eid, steps, anchors):
                findings.append(finding("error", "vision-traced", f"Capability reaches no {', '.join(sorted(anchors))} along realization, influence, composition or aggregation", file=el["_file"], element=eid))
    for eid, element in model.elements.items():
        if eliminated(model, eid):
            continue  # being retired: needs no owner or motivation in the target state
        kind = archimate_type(element, pack)
        if kind == "Capability" and "capability-owned" in checks:
            if not owned[eid] and eid in asked_about:
                findings.append(finding("warning", "owner-pending", "Capability has no owner yet; an open question about it is recorded", file=element["_file"], element=eid))
            elif not owned[eid]:
                findings.append(finding("error", "capability-owned", "Capability has no Organization Unit associated to it with label `owns`, and no open question about who should own it", file=element["_file"], element=eid))
            elif len(owned[eid]) > 1:
                findings.append(finding("error", "capability-owned", f"Capability has {len(owned[eid])} owners ({', '.join(owned[eid])}); give it one and assign the others to its Functions or Processes", file=element["_file"], element=eid))
        if kind in {"Capability", "Value Stream"} and "motivation-trace" in checks and not nearest_motivation(model, pack, eid, steps, anchors):
            findings.append(finding("error", "motivation-trace", f"{kind} reaches no {', '.join(sorted(anchors))} along realization, influence, composition, aggregation or serving", file=element["_file"], element=eid))


def finding_key(f: dict) -> tuple:
    return (f["rule"], f.get("element"), f.get("relationship"), f["message"])


def prior_phase_findings(model: Model, pack: RulePack, phase: str, findings: list) -> list[dict]:
    """Warnings the completeness checks of the phases before `phase` (in rule pack order) still raise,
    each tagged with its `phase`, leaving out any the phase's own checks already report. Errors stay
    with their own phase's check: a later phase may legitimately fail an earlier phase's scope rules."""
    order = list(pack.phases)
    seen, rolled = {finding_key(f) for f in findings}, []
    for earlier in order[:order.index(phase)]:
        found = []
        check_completeness(model, pack, earlier, found)
        for f in found:
            if f["severity"] == "warning" and finding_key(f) not in seen:
                seen.add(finding_key(f))
                rolled.append({**f, "phase": earlier})
    return rolled


def run_checks(model: Model, pack: RulePack, phase: str | None, findings: list) -> list[dict]:
    """Every check `check` runs, appended to `findings`; returns the earlier phases' warnings rolled up."""
    check_elements(model, pack, phase, findings)
    check_relationships(model, pack, phase, findings)
    check_gaps(model, pack, findings)
    check_initiative_tags(model, findings)
    check_initiative_collisions(model, pack, findings)
    check_plateau_sequence(model, pack, findings)
    if not phase:
        return []
    check_completeness(model, pack, phase, findings)
    return prior_phase_findings(model, pack, phase, findings)


def latest_phase(model: Model, pack: RulePack) -> str | None:
    """The latest ADM phase whose layer the model holds (`ef` for implementation.yaml down to `preliminary` for
    motivation.yaml alone, `a` when none), the phase a model is judged by; None when the rule pack lacks it."""
    phase = next((p for layer, p in LATEST_PHASE_LAYERS if layer in model.files), "a")
    return phase if phase in pack.phases else None


def scoped_load(args, require_clean: bool = False):
    """`load`, then the model cut to `--initiative` when one is given. Schema errors anywhere in the repository are kept
    (a scoped run must not hide a broken file); the registry and scope are resolved only when the load succeeds."""
    pack, model, findings = load(args.repository, args.rule_pack)
    initiative = getattr(args, "initiative", None)
    if initiative and not (require_clean and any(f["severity"] == "error" for f in findings)):
        model = scope_to_initiative(model, initiative)
    return pack, model, findings


def run_check(args) -> int:
    pack, model, findings = scoped_load(args)
    require_phase(pack, args.phase)
    prior = run_checks(model, pack, args.phase, findings)
    by_status = {status: sum(1 for _, entry in pack.entries() if entry["status"] == status) for status in RULE_STATUSES}
    unverified = by_status["unverified"]
    gap_counts = {status: sum(1 for el in model.elements.values() if el.get("gap") == status) for status in GAP_STATUSES}
    gap_types = pack.gap_types()
    gap_counts["not_assessed"] = sum(1 for el in model.elements.values() if el.get("gap") is None and el["type"] in gap_types)
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in ("error", "warning", "info")}
    result = {
        "ok": counts["error"] == 0,
        "phase": args.phase,
        "repository": str(model.repository),
        "rule_pack": str(pack.path),
        "counts": {**counts, "prior_phase_warnings": len(prior), "elements": len(model.elements), "relationships": len(model.relationships), "open_questions": len(model.open_questions), "unverified_rules_in_pack": unverified},
        "rules_by_status": by_status,
        "gaps": gap_counts,
        "assumptions": [{"id": e, "name": el.get("name", ""), "file": el["_file"]} for e, el in model.elements.items() if str(el.get("source", "")).strip().lower() == "assumption"],
        "relationship_assumptions": [{"relationship": f"{r['source']} -[{r['type']}{':' + r['label'] if r.get('label') else ''}]-> {r['target']}", "basis": r["basis"], "file": r["_file"]} for r in model.relationships if r.get("basis") in ("inferred", "assumed")],
        "open_questions": model.open_questions,
        "findings": findings,
        "prior_phase_findings": prior,
    }
    if model.initiative:
        result["initiative"] = model.initiative
    if pack.notice:
        result["notice"] = pack.notice
    if args.report:
        try:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(report_markdown(result), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise InputError(f"cannot write report {args.report}: {exc}") from exc
        result["report"] = args.report
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def report_markdown(result: dict) -> str:
    c = result["counts"]
    lines = [
        "# Architecture check report", "", GENERATED_NOTE.format(command="check"), "",
        f"- Phase: {result['phase'] or 'none (schema and relationships only)'}",
    ] + ([f"- Initiative scope: {initiative_label(result['initiative'])}; shared enterprise elements plus those tagged for it"] if result.get("initiative") else []) + [
        f"- Result: {'pass' if result['ok'] else 'FAIL'}: {c['error']} errors, {c['warning']} warnings"
        + (f", plus {c['prior_phase_warnings']} open warnings from earlier phases" if c.get("prior_phase_warnings") else ""),
        f"- Model: {c['elements']} elements, {c['relationships']} relationships, {c['open_questions']} open questions",
        f"- Rule pack: `{Path(result['rule_pack']).name}`, {c['unverified_rules_in_pack']} rules not yet signed off",
        "",
    ]
    for severity, title in (("error", "Errors"), ("warning", "Warnings")):
        rows = [f for f in result["findings"] if f["severity"] == severity]
        if rows:
            lines += [f"## {title}", "", "| Rule | Where | Finding |", "|---|---|---|"]
            for f in rows:
                where = f.get("element") or f.get("relationship") or f.get("file", "")
                note = " (unverified rule)" if f.get("unverified_rule") else ""
                note += f" Fix: {f['hint']}" if f.get("hint") else ""
                lines.append(f"| {f['rule']} | `{where}` | {f['message']}{note} |")
            lines.append("")
    prior = result.get("prior_phase_findings") or []
    if prior:
        lines += ["## Open warnings from earlier phases", "", f"Still raised by the checks of phases before {result['phase']}; they do not change this phase's result.", "",
                  "| Phase | Rule | Where | Finding |", "|---|---|---|---|"]
        for f in prior:
            lines.append(f"| {f['phase']} | {f['rule']} | `{f.get('element') or f.get('relationship') or f.get('file', '')}` | {cell_text(f['message'])} |")
        lines.append("")
    unverified_used = sum(1 for f in result["findings"] if f["rule"] == "unverified-rule")
    if unverified_used:
        lines += [f"{unverified_used} relationships pass only on unverified rules; `aea_model.py rules --status unverified` lists the rules to check.", ""]
    if result["assumptions"]:
        lines += ["## Elements resting on assumptions", ""] + [f"- {a['name']} `{a['id']}`" for a in result["assumptions"]] + [""]
    if result["relationship_assumptions"]:
        lines += ["## Relationships not stated in the input", ""] + [f"- `{r['relationship']}` ({r['basis']})" for r in result["relationship_assumptions"]] + [""]
    if result["open_questions"]:
        lines += ["## Open questions", ""] + [f"- `{q['about']}`: {q['question']}" + (f" (owner: {q['owner']})" if q.get("owner") else "") for q in result["open_questions"]] + [""]
    return "\n".join(lines)


# ---------------------------------------------------------------- render


def name(model: Model, eid: str) -> str:
    return model.elements[eid].get("name") or eid


def attribute_parts(item: dict) -> list[str]:
    """`key: value` texts for a view; `baseline_maturity` and `target_maturity` together read as one `maturity: a → b`."""
    values = attributes_of(item)
    parts = []
    if "baseline_maturity" in values and "target_maturity" in values:
        parts.append(f"maturity: {attribute_value(values.pop('baseline_maturity'))} → {attribute_value(values.pop('target_maturity'))}")
    return parts + [f"{k}: {attribute_value(v)}" for k, v in values.items()]


def render_capability_map(model: Model, pack: RulePack) -> str:
    caps = [e for e, el in model.elements.items() if archimate_type(el, pack) == "Capability"]
    children, has_parent, realizers = defaultdict(list), set(), defaultdict(list)
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if s in caps and t in caps and rel.get("type") in {"composition", "aggregation"}:
            children[s].append(t)
            has_parent.add(t)
        if t in caps and s in model.elements and rel.get("type") == "realization" and not plans_change(model, pack, rel):
            realizers[t].append(s)
    owned = owners(model, pack)
    lines = ["# Capability map", "", GENERATED_NOTE.format(command="render"), ""]

    def walk(eid: str, depth: int, trail: set):
        extra = []
        if owned[eid]:
            extra.append("owner: " + ", ".join(name(model, o) for o in owned[eid]))
        if realizers[eid]:
            extra.append("realized by: " + ", ".join(name(model, r) for r in realizers[eid]))
        extra = (extra or ["no owner"]) + attribute_parts(model.elements[eid])
        suffix = f" ({'; '.join(extra)})"
        lines.append(f"{'  ' * depth}- **{name(model, eid)}** `{eid}`{suffix}")
        for child in sorted(children[eid], key=lambda c: name(model, c)):
            if child not in trail:
                walk(child, depth + 1, trail | {child})

    for root in sorted((c for c in caps if c not in has_parent), key=lambda c: name(model, c)):
        walk(root, 0, {root})
    if not caps:
        lines.append("No capabilities modelled yet.")
    return "\n".join(lines) + "\n"


def render_value_streams(model: Model, pack: RulePack) -> str:
    parents = value_stream_parents(model, pack)
    stages, serving = defaultdict(list), defaultdict(list)
    for stage, parent in parents.items():
        stages[parent].append(stage)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and rel.get("type") == "serving" and archimate_type(s, pack) == "Capability":
            serving[t["id"]].append(s["id"])
    streams = [e for e, el in model.elements.items() if archimate_type(el, pack) == "Value Stream" and e not in parents]
    lines = ["# Value streams", "", GENERATED_NOTE.format(command="render"), ""]
    for vs in sorted(streams, key=lambda v: name(model, v)):
        lines += [f"## {name(model, vs)} `{vs}`", ""]
        ordered = sorted(stages[vs], key=lambda s: (model.elements[s].get("order", 10**6), name(model, s)))
        if not ordered:
            lines += ["No stages modelled.", ""]
            continue
        described = any(attributes_of(model.elements[s]) for s in ordered)  # a stage's stakeholders, value items and the like
        lines += ["| # | Stage | Enabling capabilities |" + (" Stage attributes |" if described else ""), "|---|---|---|" + ("---|" if described else "")]
        for i, stage in enumerate(ordered, 1):
            caps = ", ".join(name(model, c) for c in serving[stage]) or "**none**"
            notes = f" {cell_text('; '.join(attribute_parts(model.elements[stage])))} |" if described else ""
            lines.append(f"| {model.elements[stage].get('order', i)} | {name(model, stage)} `{stage}` | {caps} |{notes}")
        lines.append("")
    if not streams:
        lines.append("No value streams modelled yet.")
    return "\n".join(lines) + "\n"


def render_ownership(model: Model, pack: RulePack) -> str:
    owned = owners(model, pack)
    by_unit = defaultdict(list)
    for cap, units in owned.items():
        for unit in units:
            by_unit[unit].append(cap)
    units = [e for e, el in model.elements.items() if el.get("type") == "Organization Unit"]
    lines = ["# Capability ownership", "", GENERATED_NOTE.format(command="render"), "", "| Organization Unit | Owns |", "|---|---|"]
    for unit in sorted(units, key=lambda u: name(model, u)):
        caps = ", ".join(sorted(name(model, c) for c in by_unit[unit])) or "nothing yet"
        lines.append(f"| {name(model, unit)} `{unit}` | {caps} |")
    orphans = [e for e, el in model.elements.items() if archimate_type(el, pack) == "Capability" and not owned[e]]
    if orphans:
        lines += ["", "## Capabilities with no owner", ""] + [f"- {name(model, c)} `{c}`" for c in sorted(orphans)]
    return "\n".join(lines) + "\n"


def render_motivation_trace(model: Model, pack: RulePack) -> str:
    steps, anchors = trace_edges(model, pack), trace_anchors(pack)
    lines = ["# Motivation trace", "", GENERATED_NOTE.format(command="render"), "", "Each capability and value stream with the nearest motivation element it traces to.", "", "| Element | Kind | Traces to |", "|---|---|---|"]
    for eid, el in sorted(model.elements.items(), key=lambda kv: (archimate_type(kv[1], pack) or "", kv[1].get("name", ""))):
        if archimate_type(el, pack) not in {"Capability", "Value Stream"}:
            continue
        found = nearest_motivation(model, pack, eid, steps, anchors)
        trace = ", ".join(f"{name(model, a)} ({model.elements[a]['type']})" for a in found) or "**untraced**"
        lines.append(f"| {name(model, eid)} `{eid}` | {el['type']} | {trace} |")
    return "\n".join(lines) + "\n"


GAP_MATRIX_TYPES = ("Business Capability", "Value Stream", "Organization Unit", "Business Service", "Function", "Process")
GAP_MATRIX_MAX = 15  # beyond this many assessed elements of one type, a list reads better than a matrix


def capability_parents(model: Model, pack: RulePack) -> dict[str, str]:
    parents = {}
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and rel.get("type") in {"composition", "aggregation"} and archimate_type(s, pack) == archimate_type(t, pack) == "Capability":
            parents[t["id"]] = s["id"]
    return parents


def roadmap_groups(model: Model, pack: RulePack) -> dict[str, list[str]]:
    """Each changed element under the top-level capability it is closest to."""
    steps = trace_edges(model, pack)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and not plans_change(model, pack, rel) and (rel.get("type") == "assignment" or (rel.get("type") == "association" and rel.get("label") == "owns")):
            steps[s["id"]].add(t["id"])
            steps[t["id"]].add(s["id"])
    parents = capability_parents(model, pack)
    groups = defaultdict(list)
    for eid, el in model.elements.items():
        if el.get("gap") not in {"enhanced", "new", "eliminated"}:
            continue
        seen, queue, anchor = {eid}, deque([eid]), None
        while queue:
            node = queue.popleft()
            if archimate_type(model.elements[node], pack) == "Capability":
                anchor = node
                break
            for nxt in sorted(steps[node]):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        trail = set()
        while anchor in parents and anchor not in trail:
            trail.add(anchor)
            anchor = parents[anchor]
        groups[anchor or ""].append(eid)
    return groups


def gap_matrix(model: Model, ids: list[str]) -> list[str]:
    status = {e: model.elements[e]["gap"] for e in ids}
    order = sorted(ids, key=lambda e: name(model, e))
    rows = [e for e in order if status[e] != "new"] + ["New"]
    cols = [e for e in order if status[e] != "eliminated"] + ["Eliminated"]
    label = lambda e: e if e in ("New", "Eliminated") else name(model, e)
    lines = ["| Baseline \\ Target | " + " | ".join(label(c) for c in cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for r in rows:
        cells = []
        for c in cols:
            if r == c:
                cells.append("Included" if status[r] == "unchanged" else "Enhanced")
            elif r != "New" and c == "Eliminated" and status[r] == "eliminated":
                cells.append("Eliminated")
            elif r == "New" and c != "Eliminated" and status[c] == "new":
                cells.append("New")
            else:
                cells.append("")
        lines.append(f"| {label(r)} | " + " | ".join(cells) + " |")
    return lines


def render_gap_analysis(model: Model, pack: RulePack) -> str:
    lines = ["# Gap analysis", "", GENERATED_NOTE.format(command="render"), "", "Baseline to target, in the TOGAF® gap matrix layout: baseline elements are rows, target elements columns. Elements with no `gap` are not assessed and stay out of the matrix.", ""]
    for togaf in pack.gap_types():
        ids = [e for e, el in model.elements.items() if el.get("type") == togaf]
        if not ids:
            continue
        assessed = [e for e in ids if model.elements[e].get("gap")]
        pending = sorted(name(model, e) for e in ids if not model.elements[e].get("gap"))
        lines += [f"## {togaf}", ""]
        if not assessed:
            lines += [f"Not assessed yet: {', '.join(pending)}.", ""]
            continue
        if len(assessed) <= GAP_MATRIX_MAX:
            lines += gap_matrix(model, assessed)
        else:
            lines += ["| Element | Gap | Note |", "|---|---|---|"]
            lines += [f"| {name(model, e)} `{e}` | {model.elements[e]['gap']} | {model.elements[e].get('gap_note', '')} |" for e in sorted(assessed, key=lambda e: name(model, e))]
        if pending:
            lines += ["", f"Not assessed: {', '.join(pending)}."]
        lines.append("")
    groups = roadmap_groups(model, pack)
    lines += ["## Candidate roadmap components", "", "Every enhanced, new or eliminated element, grouped under the top-level capability it is closest to. Each group is a candidate work package; naming and sequencing them is the architect's call.", ""]
    if not groups:
        lines.append("No gaps assessed as enhanced, new or eliminated yet.")
    rank = {"new": 0, "enhanced": 1, "eliminated": 2}
    for anchor in sorted(groups, key=lambda a: (a == "", name(model, a) if a else "")):
        lines += [f"### {name(model, anchor) + ' `' + anchor + '`' if anchor else 'Not linked to a capability'}", ""]
        for e in sorted(groups[anchor], key=lambda e: (rank[model.elements[e]["gap"]], name(model, e))):
            el = model.elements[e]
            note = f": {el['gap_note']}" if el.get("gap_note") else ""
            lines.append(f"- **{el['gap']}** {el['type']} {name(model, e)} `{e}`{note}")
        lines.append("")
    return "\n".join(lines)


def cell_text(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def linked_ids(model: Model, pack: RulePack, eid: str, relationship: str, direction: str, other=None, label=None) -> list[tuple[str, dict]]:
    """(other id, relationship) pairs one step from `eid`, sorted by the other end's name."""
    found = []
    for rel in model.relationships:
        if rel.get("type") != relationship or (label is not None and rel.get("label") != label):
            continue
        near, far = (rel.get("source"), rel.get("target")) if direction == "out" else (rel.get("target"), rel.get("source"))
        if near == eid and far in model.elements and (other is None or matches(model.elements[far], other, pack)):
            found.append((far, rel))
    return sorted(found, key=lambda pair: (name(model, pair[0]), pair[0], pair[1].get("access") or ""))


def render_pack_view(model: Model, pack: RulePack, view: dict) -> str:
    """A rule pack `views` entry: a catalog (one row per element) or a matrix (rows against columns)."""
    by_name = lambda ids: sorted(ids, key=lambda e: (name(model, e), e))
    rows = by_name(e for e, el in model.elements.items() if matches(el, view["rows"], pack))
    lines = [f"# {view['title']}", "", GENERATED_NOTE.format(command="render"), ""]
    if view.get("intro"):
        lines += [view["intro"], ""]
    if view["kind"] == "catalog":
        lines += ["| " + " | ".join(c["heading"] for c in view["columns"]) + " |", "|---" * len(view["columns"]) + "|"]
        for eid in rows:
            el, cells = model.elements[eid], []
            for column in view["columns"]:
                if column.get("field") == "name":
                    cells.append(f"{cell_text(name(model, eid))} `{eid}`")
                elif column.get("field") == "attributes":
                    cells.append(cell_text("; ".join(attribute_parts(el))))
                elif "attribute" in column:
                    value = attributes_of(el).get(column["attribute"])
                    cells.append(cell_text(attribute_value(value)) if value is not None else "")
                elif "field" in column:
                    cells.append(cell_text(eid if column["field"] == "id" else el.get(column["field"]) or ""))
                else:
                    pairs = linked_ids(model, pack, eid, column["relationship"], column["direction"], column["other"], column.get("label"))
                    cells.append(", ".join(dict.fromkeys(cell_text(name(model, o)) for o, _ in pairs)))
            lines.append("| " + " | ".join(cells) + " |")
        return "\n".join(lines) + "\n"
    cols = by_name(e for e, el in model.elements.items() if matches(el, view["columns"], pack))
    if not cols:
        return "\n".join(lines + [f"No {' or '.join(view['columns'])} in the model yet."]) + "\n"
    marks = defaultdict(set)
    for eid in rows:
        for path in view["paths"]:
            frontier = [(eid, None)]
            for step in path:
                frontier = [(o, rel) for node, _ in frontier for o, rel in linked_ids(model, pack, node, step["relationship"], step["direction"])]
            for o, rel in frontier:
                if o in cols:
                    access = ACCESS_TYPES.get(rel.get("access") or "access") if view.get("cell") == "access" and len(path) == 1 else None
                    marks[(eid, o)].add({"Access": "A", "Read": "R", "Write": "W", "ReadWrite": "RW"}[access] if access else "x")
    lines += ["| | " + " | ".join(f"{cell_text(name(model, c))} `{c}`" for c in cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for eid in rows:
        lines.append(f"| {cell_text(name(model, eid))} `{eid}` | " + " | ".join("/".join(sorted(marks[(eid, c)])) for c in cols) + " |")
    if view.get("cell") == "access":
        lines += ["", "A access (mode not stated), R read, W write, RW read and write."]
    return "\n".join(lines) + "\n"


def has_attributes(model: Model) -> bool:
    return any(attributes_of(item) for item in list(model.elements.values()) + model.relationships)


def render_attributes(model: Model, pack: RulePack) -> str:
    """Every element and relationship `attributes` value, so none is lost between the YAML and the review board."""
    lines = ["# Attributes", "", GENERATED_NOTE.format(command="render"), "",
             "Every `attributes` value in the model: elements by type, then relationships. The ArchiMate® export carries the same values as properties.", ""]
    described = sorted((e for e, el in model.elements.items() if attributes_of(el)), key=lambda e: (model.elements[e]["type"], name(model, e), e))
    if described:
        lines += ["## Elements", ""]
        for togaf in dict.fromkeys(model.elements[e]["type"] for e in described):
            lines += [f"### {togaf}", "", "| Element | Attribute | Value |", "|---|---|---|"]
            for eid in (e for e in described if model.elements[e]["type"] == togaf):
                for key, value in attributes_of(model.elements[eid]).items():
                    lines.append(f"| {cell_text(name(model, eid))} `{eid}` | {cell_text(key)} | {cell_text(attribute_value(value))} |")
            lines.append("")
    rels = sorted((r for r in model.relationships if attributes_of(r)), key=lambda r: (r["source"], r["type"], r["target"], r.get("label") or ""))
    if rels:
        lines += ["## Relationships", "", "| Relationship | Attribute | Value |", "|---|---|---|"]
        for rel in rels:
            end = lambda e: f"{cell_text(name(model, e))} `{e}`" if e in model.elements else f"`{e}`"
            text = f"{end(rel['source'])} -[{rel['type']}{': ' + cell_text(rel['label']) if rel.get('label') else ''}]-> {end(rel['target'])}"
            for key, value in attributes_of(rel).items():
                lines.append(f"| {text} | {cell_text(key)} | {cell_text(attribute_value(value))} |")
        lines.append("")
    if not (described or rels):
        lines.append("No element or relationship carries `attributes` yet.")
    return "\n".join(lines).rstrip("\n") + "\n"


# ---------------------------------------------------------------- Phase E/F views


def of_type(model: Model, pack: RulePack, eid: str, kind: str) -> bool:
    return archimate_type(model.elements[eid], pack) == kind


def plateau_sequence(model: Model, pack: RulePack) -> list[str]:
    """Plateaus in migration order: by `order` where set, then along `triggering`, then by name."""
    return triggering_order(model, [e for e in model.elements if of_type(model, pack, e, "Plateau")])


def triggering_order(model: Model, ids: list[str]) -> list[str]:
    """`ids` ordered so each comes after what triggers it among them; ties by `order`, then name. A cycle keeps the rest by order and name."""
    nxt, waiting = defaultdict(set), {p: 0 for p in ids}
    for rel in model.relationships:
        if rel.get("type") == "triggering" and rel.get("source") in waiting and rel.get("target") in waiting and rel["source"] != rel["target"]:
            if rel["target"] not in nxt[rel["source"]]:
                nxt[rel["source"]].add(rel["target"])
                waiting[rel["target"]] += 1
    key = lambda p: (model.elements[p].get("order") if isinstance(model.elements[p].get("order"), int) else float("inf"), name(model, p), p)
    ready, ordered = sorted((p for p in ids if not waiting[p]), key=key), []
    while ready:
        p = ready.pop(0)
        ordered.append(p)
        for q in nxt[p]:
            waiting[q] -= 1
            if not waiting[q]:
                ready = sorted(ready + [q], key=key)
    return ordered + sorted((p for p in ids if p not in ordered), key=key)


def targets(model: Model, pack: RulePack, eid: str, relationships: tuple, direction: str = "out", kinds: tuple | None = None) -> list[str]:
    found = []
    for relationship in relationships:
        found += [o for o, _ in linked_ids(model, pack, eid, relationship, direction) if kinds is None or archimate_type(model.elements[o], pack) in kinds]
    return list(dict.fromkeys(found))


def names_of(model: Model, ids) -> str:
    return ", ".join(f"{cell_text(name(model, e))} `{e}`" for e in ids)


def baseline_plateau(model: Model, pack: RulePack, sequence: list[str], holds: dict[str, set]) -> str | None:
    """The first Plateau in migration order when it is a baseline: there is a later one, and it holds no `new` element."""
    if len(sequence) < 2 or any(model.elements[e].get("gap") == "new" for e in holds[sequence[0]]):
        return None
    return sequence[0]


def arrival_plateau(model: Model, eid: str, sequence: list[str], holds: dict[str, set], baseline: str | None) -> str | None:
    """The Plateau where a change to `eid` lands. An eliminated element is gone in the Plateau after the last one
    holding it; any other lands in the first Plateau holding it other than the baseline, which holds the element
    before the change (an enhanced element sits in both)."""
    holding = [p for p in sequence if eid in holds[p]]
    if model.elements[eid].get("gap") == "eliminated":
        after = sequence.index(holding[-1]) + 1 if holding else len(sequence)
        return sequence[after] if after < len(sequence) else None
    return next((p for p in holding if p != baseline), None)


def work_package_plateaus(model: Model, pack: RulePack, sequence: list[str]) -> dict[str, str | None]:
    """Each Work Package on the Plateau it completes towards: the latest Plateau its Deliverables realize, or else the
    latest Plateau where something its Deliverables realize arrives (`arrival_plateau`), so an element carried
    forward unchanged does not pull it earlier. Nothing is delivered towards the baseline."""
    holds = {p: set(targets(model, pack, p, ("aggregation", "composition"))) for p in sequence}
    baseline = baseline_plateau(model, pack, sequence, holds)
    rank = {p: i for i, p in enumerate(sequence)}
    placed = {}
    for wp in (e for e in model.elements if of_type(model, pack, e, "Work Package")):
        realized = {t for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)) for t in targets(model, pack, d, ("realization",))}
        direct = [p for p in realized if p in rank]
        candidates = direct or [a for a in (arrival_plateau(model, e, sequence, holds, baseline) for e in realized if e not in rank) if a]
        placed[wp] = max(candidates, key=rank.get) if candidates else None
    return placed


def delivered(model: Model, pack: RulePack) -> set[str]:
    """Elements a Work Package reaches: through a Deliverable that realizes them, or a Gap both are associated with."""
    reached = set()
    for wp in (e for e in model.elements if of_type(model, pack, e, "Work Package")):
        for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
            reached |= set(targets(model, pack, d, ("realization",)))
        for gap in targets(model, pack, wp, ("association",), "out", ("Gap",)) + targets(model, pack, wp, ("association",), "in", ("Gap",)):
            reached |= set(targets(model, pack, gap, ("association",), "out") + targets(model, pack, gap, ("association",), "in"))
    return reached


def render_roadmap(model: Model, pack: RulePack) -> str:
    sequence = plateau_sequence(model, pack)
    placed = work_package_plateaus(model, pack, sequence)
    lines = ["# Migration roadmap", "", GENERATED_NOTE.format(command="render"), "",
             "Plateaus in migration order (by `order` where set, then along `triggering`, then by name), each Work Package under the Plateau it completes towards: the latest one its Deliverables realize, or by which everything they realize has arrived (never the baseline, which holds what is there before the change), in the order `triggering` sets among them.", ""]
    lines += ["## Plateaus", ""]
    if not sequence:
        lines += ["No Plateau in the model yet.", ""]
    else:
        lines += ["| # | Plateau | Holds | Next |", "|---|---|---|---|"]
        for i, p in enumerate(sequence, 1):
            held = targets(model, pack, p, ("aggregation", "composition"))
            following = targets(model, pack, p, ("triggering",), kinds=("Plateau",))
            lines.append(f"| {i} | {cell_text(name(model, p))} `{p}` | {len(held)} element{'' if len(held) == 1 else 's'} | {names_of(model, following)} |")
        lines.append("")
    by_trigger = {w: i for i, w in enumerate(triggering_order(model, list(placed)))}
    rows = sorted(placed, key=lambda w: (sequence.index(placed[w]) if placed[w] else len(sequence), by_trigger[w]))
    lines += ["## Work packages", ""]
    if not rows:
        lines += ["No Work Package in the model yet.", ""]
    for plateau in list(dict.fromkeys(placed[w] for w in rows)):
        lines += [f"### {'Towards ' + name(model, plateau) + ' `' + plateau + '`' if plateau else 'Not placed on a Plateau'}", "",
                  "| Work package | Carried out by | Deliverables | Realizes | Triggered by | Triggers |", "|---|---|---|---|---|---|"]
        for wp in (w for w in rows if placed[w] == plateau):
            deliverables = targets(model, pack, wp, ("realization",), kinds=("Deliverable",))
            realized = list(dict.fromkeys(t for d in deliverables for t in targets(model, pack, d, ("realization",))))
            lines.append("| " + " | ".join([
                f"{cell_text(name(model, wp))} `{wp}`",
                names_of(model, targets(model, pack, wp, ("assignment",), "in")),
                names_of(model, deliverables),
                names_of(model, realized),
                names_of(model, targets(model, pack, wp, ("triggering",), "in")),
                names_of(model, targets(model, pack, wp, ("triggering",), "out")),
            ]) + " |")
        lines.append("")
    events = sorted((e for e in model.elements if of_type(model, pack, e, "Implementation Event")), key=lambda e: (name(model, e), e))
    if events:
        lines += ["## Implementation events", "", "| Event | Triggered by | Triggers |", "|---|---|---|"]
        lines += [f"| {cell_text(name(model, e))} `{e}` | {names_of(model, targets(model, pack, e, ('triggering',), 'in'))} | {names_of(model, targets(model, pack, e, ('triggering',), 'out'))} |" for e in events]
        lines.append("")
    reached, gap_types = delivered(model, pack), set(pack.gap_types())
    missing = sorted((e for e, el in model.elements.items() if el.get("gap") in ("new", "enhanced") and el["type"] in gap_types and e not in reached), key=lambda e: (name(model, e), e))
    lines += ["## Not on the roadmap yet", ""]
    lines += [f"- **{model.elements[e]['gap']}** {model.elements[e]['type']} {name(model, e)} `{e}`" for e in missing] or ["Every new or enhanced element is reached by a Work Package."]
    return "\n".join(lines) + "\n"


def render_gaps(model: Model, pack: RulePack) -> str:
    sequence = plateau_sequence(model, pack)
    rank = {p: i for i, p in enumerate(sequence)}
    lines = ["# Gaps", "", GENERATED_NOTE.format(command="render"), "",
             "Each Gap between two Plateaus (in migration order), the elements it concerns and the Work Packages that close it: those associated with the Gap, or whose Deliverables realize an element it concerns.", ""]
    gaps = []
    for g in (e for e in model.elements if of_type(model, pack, e, "Gap")):
        linked = targets(model, pack, g, ("association",), "out") + targets(model, pack, g, ("association",), "in")
        plateaus = sorted((e for e in linked if e in rank), key=rank.get)
        gaps.append((g, plateaus, [e for e in linked if e not in rank and not of_type(model, pack, e, "Work Package")], [e for e in linked if of_type(model, pack, e, "Work Package")]))
    gaps.sort(key=lambda x: (rank.get(x[1][0], len(rank)) if x[1] else len(rank), name(model, x[0]), x[0]))
    if not gaps:
        return "\n".join(lines + ["No Gap in the model yet."]) + "\n"
    lines += ["| Gap | From | To | Concerns | Closed by |", "|---|---|---|---|---|"]
    for g, plateaus, concerns, wps in gaps:
        closing = list(wps)
        for wp in (e for e in model.elements if of_type(model, pack, e, "Work Package")):
            realized = {t for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)) for t in targets(model, pack, d, ("realization",))}
            if realized & set(concerns) and wp not in closing:
                closing.append(wp)
        start = names_of(model, plateaus[:1]) if plateaus else ""
        end = names_of(model, plateaus[1:]) if len(plateaus) > 1 else ""
        concern_text = names_of(model, concerns)
        if model.elements[g].get("description"):
            concern_text = cell_text(model.elements[g]["description"]) + (f" ({concern_text})" if concern_text else "")
        lines.append(f"| {cell_text(name(model, g))} `{g}` | {start} | {end} | {concern_text} | {names_of(model, sorted(closing, key=lambda w: (name(model, w), w)))} |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- export


def xml_id(prefix: str, value: str) -> str:
    return f"id-{prefix}{value}"


def text_child(parent, tag: str, text: str):
    child = ET.SubElement(parent, f"{{{ARCHIMATE_NS}}}{tag}", {XML_LANG: "en"})
    child.text = text
    return child


def attribute_property_ids(items: list[dict]) -> dict[str, str]:
    """One exchange property definition per `attributes` key, sorted by key: `pd-attr-<key as kebab-case>`, with a
    hash suffix when two keys come out the same."""
    ids, used = {}, set()
    for key in sorted({k for item in items for k in attributes_of(item)}):
        slug = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-") or "x"
        identifier = f"pd-attr-{slug}"
        if identifier in used:
            identifier += "-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:6]
        used.add(identifier)
        ids[key] = identifier
    return ids


def archimate_xml(model: Model, pack: RulePack, model_name: str) -> bytes:
    ET.register_namespace("", ARCHIMATE_NS)
    ET.register_namespace("xsi", XSI_NS)
    q = lambda tag: f"{{{ARCHIMATE_NS}}}{tag}"
    xsi_type = f"{{{XSI_NS}}}type"
    prop_keys = ("togaf_entity", "source", "gap", "gap_note", "basis")
    prop_ids = {k: f"pd-{k.replace('_', '-')}" for k in prop_keys}
    attr_ids = attribute_property_ids(list(model.elements.values()) + model.relationships)

    def properties(parent, values: dict, item: dict):
        values = {k: v for k, v in values.items() if v not in (None, "")}
        extra = attributes_of(item)
        if not values and not extra:
            return
        props = ET.SubElement(parent, q("properties"))
        for key in prop_keys:
            if key in values:
                prop = ET.SubElement(props, q("property"), {"propertyDefinitionRef": prop_ids[key]})
                text_child(prop, "value", str(values[key]))
        for key, value in extra.items():  # in the YAML's order
            prop = ET.SubElement(props, q("property"), {"propertyDefinitionRef": attr_ids[key]})
            text_child(prop, "value", attribute_value(value, "; "))

    root = ET.Element(q("model"), {"identifier": "id-aea-model"})
    text_child(root, "name", model_name)
    text_child(root, "documentation", "Generated by aea_model.py from the aea YAML model (TOGAF® Standard, 10th Edition content metamodel entities mapped to ArchiMate® 3.2 element types).")
    elements = ET.SubElement(root, q("elements"))
    for eid in sorted(model.elements):
        el = model.elements[eid]
        node = ET.SubElement(elements, q("element"), {"identifier": xml_id("", eid), xsi_type: archimate_type(el, pack).replace(" ", "")})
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
            attributes["accessType"] = ACCESS_TYPES[rel["access"]]  # absent: the exchange schema's default, Access
        node = ET.SubElement(relationships, q("relationship"), attributes)
        if rel.get("label"):
            text_child(node, "name", rel["label"])
        properties(node, {"basis": rel.get("basis")}, rel)
    definitions = ET.SubElement(root, q("propertyDefinitions"))
    for key in prop_keys:
        definition = ET.SubElement(definitions, q("propertyDefinition"), {"identifier": prop_ids[key], "type": "string"})
        text_child(definition, "name", key)
    for key, identifier in attr_ids.items():
        definition = ET.SubElement(definitions, q("propertyDefinition"), {"identifier": identifier, "type": "string"})
        text_child(definition, "name", f"attributes.{key}" if key in prop_keys else key)  # never two definitions with one name
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def run_export(args) -> int:
    pack, model, findings = load(args.repository, args.rule_pack)
    check_elements(model, pack, None, findings)
    check_relationships(model, pack, None, findings)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model fails `check`; fix its errors before exporting", "findings": errors}, indent=2))
        return 1
    out = Path(args.out) if args.out else Path(args.repository) / "exports" / "archimate-model.xml"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(archimate_xml(model, pack, args.name))
    except OSError as exc:
        raise InputError(f"cannot write export {out}: {exc}") from exc
    print(json.dumps({"ok": True, "format": args.format, "written": str(out), "elements": len(model.elements), "relationships": len(model.relationships)}, indent=2))
    return 0


def initiative_folder(base: Path, model: Model) -> Path:
    """Where a command scoped by `--initiative` writes by default: <base>/initiatives/<id>/, so it never overwrites the
    whole repository's views, packs or handoffs."""
    return base / "initiatives" / model.initiative["id"] if model.initiative else base


def run_render(args) -> int:
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before rendering", "findings": errors}, indent=2))
        return 1
    views = initiative_folder(Path(args.repository) / "views", model)
    note = GENERATED_NOTE.format(command="render")
    stamped = note + ("\n\n" + initiative_stamp(model.initiative) if model.initiative else "")
    written = []

    def write(file: str, text: str):
        (views / file).write_text(text.replace(note, stamped, 1), encoding="utf-8", newline="\n")
        written.append(str(views / file))

    try:
        views.mkdir(parents=True, exist_ok=True)
        for file, render in (("capability-map.md", render_capability_map), ("value-streams.md", render_value_streams), ("ownership.md", render_ownership), ("motivation-trace.md", render_motivation_trace), ("gap-analysis.md", render_gap_analysis)):
            write(file, render(model, pack))
        if any(el["type"] in IMPLEMENTATION_VIEW_TYPES for el in model.elements.values()):
            for file, render in (("roadmap.md", render_roadmap), ("gaps.md", render_gaps)):
                write(file, render(model, pack))
        if has_attributes(model):
            write("attributes.md", render_attributes(model, pack))
        for view in pack.views:
            if any(matches(el, view["rows"], pack) for el in model.elements.values()):
                write(view["file"], render_pack_view(model, pack, view))
        result = {"ok": True, "written": written}
        if model.initiative:
            result["initiative"] = model.initiative
        if not getattr(args, "no_diagrams", False):
            diagrams_module = load_diagrams_module()
            if diagrams_module is None:
                result["notice"] = f"{DIAGRAMS_SCRIPT.name} is not beside {Path(__file__).name}; diagrams were not written"
            else:
                diagrams = diagrams_module.build_diagrams(model, pack, diagram_core())
                plain = initiative_stamp(model.initiative).strip("_").replace("`", "") if model.initiative else None
                written += diagrams_module.write_diagrams(views, diagrams, stamped, plain)
                result["diagrams"] = [d.slug for d in diagrams]
    except OSError as exc:
        raise InputError(f"cannot write views in {views}: {exc}") from exc
    print(json.dumps(result, indent=2))
    return 0


@lru_cache(maxsize=1)
def load_diagrams_module():
    """aea_diagrams.py beside this script, or None when an older install lacks it."""
    if not DIAGRAMS_SCRIPT.is_file():
        return None
    spec = importlib.util.spec_from_file_location("aea_diagrams", DIAGRAMS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their annotations through sys.modules
    spec.loader.exec_module(module)
    return module


def diagram_core() -> SimpleNamespace:
    """This module's helpers and constants, handed to aea_diagrams so it never imports this script."""
    return SimpleNamespace(**globals())


def build_diagrams(model: Model, pack: RulePack) -> list:
    """Every phase-appropriate diagram for the model (aea_diagrams.Diagram: slug, title, phase, summary, mermaid,
    svg); the entry point for publishers. Empty when aea_diagrams.py is missing."""
    module = load_diagrams_module()
    return module.build_diagrams(model, pack, diagram_core()) if module else []


# ---------------------------------------------------------------- publish and handoff


@lru_cache(maxsize=1)
def load_publish_module():
    """aea_publish.py beside this script; publish and handoff refuse without it."""
    if not PUBLISH_SCRIPT.is_file():
        raise InputError(f"{PUBLISH_SCRIPT.name} is not beside {Path(__file__).name}; reinstall the aea module to publish")
    if load_diagrams_module() is None:
        raise InputError(f"{DIAGRAMS_SCRIPT.name} is not beside {Path(__file__).name}; reinstall the aea module to publish")
    spec = importlib.util.spec_from_file_location("aea_publish", PUBLISH_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_for_publishing(args):
    """The model and rule pack (cut to `--initiative` when given), refused on schema errors like `render`; with the publish module."""
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        return None, None, None, findings, {"ok": False, "reason": "the model has schema errors; fix them before publishing", "findings": errors}
    return pack, model, load_publish_module(), findings, None


def model_label(args, model: Model) -> str:
    """--name, else the repository folder's name, or its parent's when the folder is just `architecture`."""
    if args.name:
        return args.name
    folder = Path(model.repository).resolve()
    label = (folder.parent.name if folder.name.lower() in ("architecture", "architecture-repository", "model") else folder.name).replace("-", " ").replace("_", " ").strip()
    return (label[:1].upper() + label[1:]) if label else "Enterprise architecture model"


def run_publish(args) -> int:
    pack, model, publisher, findings, refusal = load_for_publishing(args)
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    phase = latest_phase(model, pack)
    prior = run_checks(model, pack, phase, findings)
    gap_types = pack.gap_types()
    gaps = {status: sum(1 for el in model.elements.values() if el.get("gap") == status) for status in GAP_STATUSES}
    gaps["not_assessed"] = sum(1 for el in model.elements.values() if el.get("gap") is None and el["type"] in gap_types)
    check = {"phase": phase, "findings": findings, "prior_phase_findings": prior, "gaps": gaps,
             "counts": {**{s: sum(1 for f in findings if f["severity"] == s) for s in ("error", "warning", "info")},
                        "unverified_rules_in_pack": sum(1 for _, entry in pack.entries() if entry["status"] == "unverified")}}
    drift, snapshot = None, Path(args.repository) / "views" / ".snapshot.json"
    if snapshot.is_file():
        try:
            before = json.loads(snapshot.read_text(encoding="utf-8"))
            drift = state_changes(scoped_state(before, model) if model.initiative else before, state_of(model))
            drift["_taken"] = before.get("taken") or "the last snapshot"
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError):
            drift = None
    packs = tuple(publisher.PACKS) if args.pack == "all" else (args.pack,)
    out = Path(args.out) if args.out else initiative_folder(Path(args.repository) / "publish", model)
    try:
        result = publisher.publish(model, pack, diagram_core(), load_diagrams_module(), out, packs, check, drift, model_label(args, model),
                                   rasterizer=args.rasterizer, pdf=args.pdf, initiative=model.initiative)
    except publisher.PublishError as exc:
        raise InputError(str(exc)) from exc
    except OSError as exc:
        raise InputError(f"cannot write the packs in {out}: {exc}") from exc
    result["check"] = {"phase": phase, **check["counts"]}
    if model.initiative:
        result["initiative"] = model.initiative
    print(json.dumps(result, indent=2))
    return 0


def run_handoff(args) -> int:
    pack, model, publisher, findings, refusal = load_for_publishing(args)
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    available = publisher.list_work_packages(model, pack, diagram_core(), load_diagrams_module())
    scoped = {"initiative": model.initiative} if model.initiative else {}
    if args.list:
        print(json.dumps({"ok": True, **scoped, "work_packages": available}, indent=2))
        return 0
    if not available:
        raise InputError(f"initiative {model.initiative['id']!r} holds no Work Package; tag one with it, or leave out --initiative" if model.initiative
                         else "the model holds no Work Package yet; run Phases E and F (aea-phase-ef-migration) first")
    wanted = [w["id"] for w in available] if args.all else [args.work_package]
    unknown = [w for w in wanted if w not in {x["id"] for x in available}]
    if unknown:
        where = f"initiative {model.initiative['id']!r}" if model.initiative else "the model"
        raise InputError(f"{', '.join(map(repr, unknown))} is not a Work Package in {where}; it holds {', '.join(w['id'] for w in available)}")
    out = Path(args.out) if args.out else initiative_folder(Path(args.repository) / "handoff", model)
    try:
        result = publisher.handoff(model, pack, diagram_core(), load_diagrams_module(), out, wanted, model_label(args, model),
                                   rasterizer=args.rasterizer, pdf=args.pdf, docx=not args.markdown_only, initiative=model.initiative)
    except publisher.PublishError as exc:
        raise InputError(str(exc)) from exc
    except OSError as exc:
        raise InputError(f"cannot write the handoff in {out}: {exc}") from exc
    result.update(scoped)
    print(json.dumps(result, indent=2))
    return 0


# ---------------------------------------------------------------- rules


def run_rules(args) -> int:
    pack = load_pack(args.rule_pack)
    path = pack.path
    if args.entities:
        result = {
            "rule_pack": str(path),
            "entities": [{"id": e["id"], "togaf": e["togaf"], "archimate": e["archimate"], "layer": e["layer"]} for e in pack.elements.values()],
            "unmapped": [{"id": e["id"], "togaf": e["togaf"], "model_as": e["model_as"]} for e in pack.unmapped.values()],
        }
    else:
        status = "unverified" if args.unverified else args.status
        entries = [{"section": section, **entry} for section, entry in pack.entries() if status is None or entry["status"] == status]
        result = {"rule_pack": str(path), "count": len(entries), "entries": entries}
    print(json.dumps(result, indent=2))
    return 0


# ---------------------------------------------------------------- snapshot and diff


def element_digest(element: dict) -> str:
    """Fingerprint of everything written for an element, so `diff` sees any edit, not just a rename."""
    content = {k: v for k, v in element.items() if not k.startswith("_")}
    return hashlib.sha1(json.dumps(content, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def model_state(repository: str, rule_pack: str | None, allow_missing: bool = False) -> dict:
    _, model, _ = load(repository, rule_pack, allow_missing)
    return state_of(model)


def scoped_state(before: dict, model: Model) -> dict:
    """A whole-repository snapshot cut to a scoped model's view: its elements in scope, plus those the whole model no
    longer holds (removed since); relationships among those. Other initiatives' elements then read as unchanged, not removed."""
    whole = model.full or model
    keep = lambda eid: eid in model.elements or eid not in whole.elements
    cut = {**before, "elements": {e: v for e, v in (before.get("elements") or {}).items() if keep(e)}}
    if "relationships" in before:
        out_of_scope = {relationship_key(r) for r in state_of(whole)["relationships"]} - {relationship_key(r) for r in state_of(model)["relationships"]}
        cut["relationships"] = [r for r in before["relationships"] if keep(r.get("source")) and keep(r.get("target")) and relationship_key(r) not in out_of_scope]
    return cut


def state_of(model: Model) -> dict:
    return {
        "elements": {e: {"name": el.get("name", ""), "type": el["type"], "file": el["_file"], "layer": el["_layer"], "gap": el.get("gap"), "digest": element_digest(el)} for e, el in model.elements.items()},
        "open_questions": [{"about": q["about"], "question": q["question"], "owner": q.get("owner")} for q in model.open_questions],
        "relationships": sorted(({"source": r["source"], "type": r["type"], "target": r["target"], "label": r.get("label"), "access": r.get("access"), "layer": r["_layer"]} for r in model.relationships), key=relationship_key),
    }


def relationship_key(rel: dict) -> tuple:
    return (rel["source"], rel["type"], rel["target"], rel.get("label") or "", rel.get("access") or "", rel["layer"])


def relationship_text(rel: dict) -> str:
    return f"{rel['source']} -[{rel['type']}{':' + rel['label'] if rel.get('label') else ''}]-> {rel['target']}"


def run_snapshot(args) -> int:
    state = model_state(args.repository, args.rule_pack, allow_missing=True)
    try:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(state, indent=2), encoding="utf-8", newline="\n")
    except OSError as exc:
        raise InputError(f"cannot write snapshot {args.out}: {exc}") from exc
    print(json.dumps({"ok": True, "snapshot": args.out, "elements": len(state["elements"]), "open_questions": len(state["open_questions"])}))
    return 0


# ---------------------------------------------------------------- trace (Phase A)

LABEL = r"(?:CAP|VS|D|G|O|P|C|S)\d+(?:\.\d+)?"
VISION_SOURCE = re.compile(rf"^(?:Architecture Vision, [^,]+, {LABEL}|assumption)$", re.IGNORECASE)
VISION_SECTIONS = {"stakeholders": "S", "drivers": "D", "goals": "G", "objectives": "O", "principles": "P", "constraints": "C", "capabilities in scope": "CAP", "value streams": "VS"}
OPTIONAL_SECTIONS = ("principles", "value streams")
SECTION_TYPES = {
    "stakeholders": {"Stakeholder"}, "drivers": {"Driver", "Assessment"}, "goals": {"Goal"}, "objectives": {"Objective"},
    "principles": {"Principle"}, "constraints": {"Constraint"}, "capabilities in scope": {"Business Capability"},
    "value streams": {"Value Stream"},  # stages as the vision states them, for Phase B to model
}
PHASE_A_TYPES = set().union(*SECTION_TYPES.values())  # Requirements may cite any section: Controls and later phases' needs
BOLD_LABEL = re.compile(rf"\*\*({LABEL})\b", re.IGNORECASE)
ANY_LABEL = re.compile(rf"\b({LABEL})\b", re.IGNORECASE)
SOURCE_LABEL = re.compile(rf"^Architecture Vision, ([^,]+), ({LABEL})$", re.IGNORECASE)
TOP_ITEM = re.compile(r"^(?:[-*+]|\d+\.)\s+\S")


def vision_section(heading: str) -> str:
    """A vision section heading or citation, lower case; any `Value stream...` heading, such as
    `Value stream (handover to Phase B)`, is the value streams section."""
    section = heading.strip().lower()
    return "value streams" if section.startswith("value stream") else section


def label_prefix_fits(label: str, prefix: str) -> bool:
    return label.startswith(prefix) and not (prefix == "C" and label.startswith("CAP"))


def vision_items(text: str):
    """Labelled items (label -> section), duplicate labels, missing sections, and top-level open decisions."""
    labels, duplicates, decisions, seen_sections, section = {}, [], [], set(), None
    table_rows, table_seen_separator, decision_text = [], [False], [False]
    for line in text.splitlines():
        if line.startswith("## "):
            section = vision_section(line[3:])
            seen_sections.add(section)
            continue
        if section in VISION_SECTIONS:
            prefix = VISION_SECTIONS[section]
            for raw in BOLD_LABEL.findall(line):
                label = raw.upper()
                if label_prefix_fits(label, prefix):
                    if label in labels:
                        duplicates.append(label)
                    else:
                        labels[label] = section
                    break  # one item per line: the first label of this section's kind
        elif section == "open decisions":
            stripped = line.strip()
            if stripped.startswith("|"):
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                if all(set(c) <= set("-: ") for c in cells):
                    table_rows.pop() if table_rows and not table_seen_separator[0] else None  # the row above a separator is the header
                    table_seen_separator[0] = True
                    continue
                table_rows.append(stripped)
            elif TOP_ITEM.match(line):
                decisions.append(stripped)
            elif decisions and stripped and line[:1].isspace():
                decisions[-1] += " " + stripped  # sub-bullets and continuation lines belong to their decision
            if stripped and not stripped.startswith("<!--"):
                decision_text[0] = True
    decisions += table_rows
    missing_sections = [s for s in list(VISION_SECTIONS) + ["open decisions"] if s not in seen_sections and s not in OPTIONAL_SECTIONS]
    unparsed = decision_text[0] and not decisions  # the section has content trace could not read as decisions
    return labels, duplicates, missing_sections, decisions, unparsed


def run_trace(args) -> int:
    try:
        text = Path(args.vision).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read vision {args.vision}: {exc}") from exc
    labels, duplicates, missing_sections, decisions, unparsed = vision_items(text)
    _, model, findings = load(args.repository, args.rule_pack)
    schema_errors = [f for f in findings if f["severity"] == "error"]
    cited, unknown, misfiled, label_of = defaultdict(list), [], [], {}
    for eid, el in model.elements.items():
        m = SOURCE_LABEL.match(str(el.get("source", "")).strip())
        if not m:
            continue
        cited_section, label = vision_section(m.group(1)), m.group(2).upper()
        label_of[eid] = label
        if label not in labels:
            unknown.append({"element": eid, "source": el["source"]})
            continue
        cited[label].append(eid)
        section = labels[label]
        problems = []
        if cited_section != section:
            problems.append(f"cites section {m.group(1).strip()!r} but {label} is under {section!r}")
        if el.get("type") in PHASE_A_TYPES and el.get("type") not in SECTION_TYPES[section]:  # later phases may derive other types from a label
            problems.append(f"is a {el.get('type')} but {label} is in {section!r}")
        if problems:
            misfiled.append({"element": eid, "source": el["source"], "problem": "; ".join(problems)})
    asked = defaultdict(int)
    for q in model.open_questions:
        asked[label_of.get(q["about"], "model")] += 1
    unmatched = []
    for item in decisions:
        found = [lab.upper() for lab in ANY_LABEL.findall(item) if lab.upper() in labels]
        key = found[0] if found else "model"
        if asked[key] > 0:
            asked[key] -= 1
        else:
            unmatched.append(item)
    missing = [{"label": lab, "section": sec} for lab, sec in labels.items() if lab not in cited]
    result = {
        "ok": not (missing or unknown or misfiled or unmatched or duplicates or missing_sections or schema_errors or unparsed),
        "vision": args.vision,
        "vision_labels": len(labels),
        "missing_in_model": missing,
        "unknown_citations": unknown,
        "misfiled_citations": misfiled,
        "open_decisions": len(decisions),
        "unmatched_open_decisions": unmatched,
        "open_decisions_unreadable": unparsed,
        "duplicate_labels": duplicates,
        "sections_not_found": missing_sections,
        "schema_errors": schema_errors,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def layer_file(layer: str, pack: RulePack) -> str:
    writers = [p for p, spec in pack.phases.items() if layer in spec["layers"]]
    return "\n".join([
        f"# {layer}.yaml: the {layer} layer of the architecture model. Shape: `aea_model.py schema`.",
        f"# Written by phase{'s' if len(writers) > 1 else ''} {', '.join(writers)} of the rule pack." if writers else "# No phase in the rule pack writes this layer yet.",
        f"layer: {layer}",
        "elements: []",
        "relationships: []",
        "open_questions: []",
        "",
    ])


def run_init(args) -> int:
    pack = load_pack(args.rule_pack)
    repository = Path(args.repository)
    layers = [s.strip() for s in args.layers.split(",") if s.strip()] if args.layers else list(pack.layers)
    unknown = [layer for layer in layers if layer not in pack.layers]
    if unknown or not layers:
        raise InputError(f"--layers {', '.join(unknown) or '(none)'}: not a layer in the rule pack; it defines {', '.join(pack.layers)}")
    if repository.exists() and not repository.is_dir():
        raise InputError(f"{repository} exists and is not a folder")
    created, kept = [], []
    try:
        for folder in ("model", "views", "docs"):
            (repository / folder).mkdir(parents=True, exist_ok=True)
        for layer in layers:
            path = repository / "model" / f"{layer}.yaml"
            if path.exists():
                kept.append(str(path))  # never overwrite a model file
                continue
            path.write_text(layer_file(layer, pack), encoding="utf-8", newline="\n")
            created.append(str(path))
    except OSError as exc:
        raise InputError(f"cannot scaffold {repository}: {exc}") from exc
    result = {"ok": True, "repository": str(repository), "rule_pack": str(pack.path), "created": created, "kept": kept,
              "folders": [str(repository / f) for f in ("model", "views", "docs")]}
    if pack.notice:
        result["notice"] = pack.notice
    print(json.dumps(result, indent=2))
    return 0


def run_schema(args) -> int:
    try:
        print(MODEL_SCHEMA.read_text(encoding="utf-8"), end="")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {MODEL_SCHEMA}: {exc}") from exc
    return 0


def run_diff(args) -> int:
    try:
        before = json.loads(Path(args.since).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read snapshot {args.since}: {exc}") from exc
    after = model_state(args.repository, args.rule_pack)
    result = state_changes(before, after)
    b, a = before.get("elements", {}), after["elements"]
    tracked = "relationships" in before  # snapshots before 0.2.0 hold no relationships
    rels_before = {relationship_key(r): r for r in before.get("relationships", [])}
    rels_after = {relationship_key(r): r for r in after["relationships"]}
    if args.phase:
        pack = load_pack(args.rule_pack)
        require_phase(pack, args.phase)
        spec = pack.phases[args.phase]
        layers, types, append_only = spec["layers"], spec["types"], spec["append_only"]
        outside = lambda el: bool(layers) and (el["layer"] not in layers or (el["layer"] in types and el["type"] not in types[el["layer"]]))
        result["added_outside_phase"] = [e for e in result["added"] if outside(a[e["id"]])]
        touched = sorted({e["id"] for e in result["removed"]} | {e["id"] for key in ("renamed", "retyped", "gap_changes", "changed") for e in result[key]})
        # Elements this phase may not edit: outside its layers or types, or in a layer it may only append to.
        result["changed_outside_phase"] = [
            {"id": e, "type": (a.get(e) or b[e])["type"], "layer": (a.get(e) or b[e])["layer"], "removed": e not in a}
            for e in touched if layers and (outside(b.get(e) or a[e]) or (b.get(e) or a[e])["layer"] in append_only)
        ]
        if tracked:
            # Relationships this phase may not add or remove: outside its layers, unless an
            # `append_relationships` allowance lets it add that kind; any removal in an append-only layer.
            allowed = lambda r: any(r["layer"] == x["layer"] and r["type"] == x["type"] and (x.get("label") is None or r.get("label") == x["label"]) for x in spec["append_relationships"])
            result["relationships_outside_phase"] = [
                {"relationship": relationship_text(r), "layer": r["layer"], "removed": removed}
                for removed, keys, pool in ((False, sorted(rels_after.keys() - rels_before.keys()), rels_after), (True, sorted(rels_before.keys() - rels_after.keys()), rels_before))
                for r in (pool[k] for k in keys)
                if layers and ((r["layer"] not in layers and (removed or not allowed(r))) or (removed and r["layer"] in append_only))
            ]
    print(json.dumps(result, indent=2))
    return 0


def state_changes(before: dict, after: dict) -> dict:
    """What changed between two `model_state` snapshots: elements, open questions and (when the earlier one
    tracks them) relationships; `diff` and the governance pack's drift summary both read it."""
    b, a = before.get("elements", {}), after["elements"]
    key = lambda q: (q.get("about"), q.get("question"))
    owners_before = {key(q): q.get("owner") for q in before.get("open_questions", [])}
    owners_after = {key(q): q.get("owner") for q in after["open_questions"]}
    still_open = {key(q) for q in after["open_questions"]}
    previously = {key(q) for q in before.get("open_questions", [])}
    result = {
        "added": [{"id": e, **a[e]} for e in sorted(a.keys() - b.keys())],
        "removed": [{"id": e, **b[e]} for e in sorted(b.keys() - a.keys())],
        "renamed": [{"id": e, "from": b[e]["name"], "to": a[e]["name"]} for e in sorted(a.keys() & b.keys()) if b[e]["name"] != a[e]["name"]],
        "retyped": [{"id": e, "from": b[e]["type"], "to": a[e]["type"]} for e in sorted(a.keys() & b.keys()) if b[e]["type"] != a[e]["type"]],
        "gap_changes": [{"id": e, "from": b[e].get("gap"), "to": a[e]["gap"]} for e in sorted(a.keys() & b.keys()) if b[e].get("gap") != a[e]["gap"]],
        "changed": [{"id": e, "type": a[e]["type"], "layer": a[e]["layer"]} for e in sorted(a.keys() & b.keys()) if b[e].get("digest") and b[e]["digest"] != a[e]["digest"]],
        "open_questions_resolved": [{"about": q[0], "question": q[1], "owner": owners_before.get(q)} for q in sorted(previously - still_open, key=str)],
        "open_questions_new": [{"about": q[0], "question": q[1], "owner": owners_after.get(q)} for q in sorted(still_open - previously, key=str)],
        "open_question_owner_changes": [{"about": q[0], "question": q[1], "from": owners_before.get(q), "to": owners_after.get(q)} for q in sorted(previously & still_open, key=str) if owners_before.get(q) != owners_after.get(q)],
    }
    tracked = "relationships" in before  # snapshots before 0.2.0 hold no relationships
    rels_before = {relationship_key(r): r for r in before.get("relationships", [])}
    rels_after = {relationship_key(r): r for r in after["relationships"]}
    if tracked:
        result["relationships_added"] = [{"relationship": relationship_text(rels_after[k]), "layer": k[-1]} for k in sorted(rels_after.keys() - rels_before.keys())]
        result["relationships_removed"] = [{"relationship": relationship_text(rels_before[k]), "layer": k[-1]} for k in sorted(rels_before.keys() - rels_after.keys())]
    return result


INITIATIVE_HELP = "scope to one initiative: the shared enterprise elements (tagged with no initiative) plus those tagged with this id; an id from the `initiatives` registry in manifest.yaml when there is one"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="scaffold an empty architecture repository: model/<layer>.yaml for each rule pack layer, views/ and docs/")
    init.add_argument("--repository", required=True, help="architecture repository folder to create or complete")
    init.add_argument("--rule-pack")
    init.add_argument("--layers", help="comma-separated layers to scaffold (default: every layer in the rule pack)")
    check = sub.add_parser("check", help="check the model against the schema and rule pack")
    check.add_argument("--repository", required=True, help="architecture repository folder holding model/")
    check.add_argument("--rule-pack", help="rule pack YAML (default: the one beside this script)")
    check.add_argument("--phase", help="also apply this ADM phase's forbidden relationships and completeness (any phase in the rule pack, such as preliminary, a, b, c, d or ef), and roll up the warnings earlier phases' checks still raise")
    check.add_argument("--report", help="write the findings as Markdown to this file")
    check.add_argument("--initiative", help=INITIATIVE_HELP + "; collisions and sequencing are still judged against the whole repository")
    render = sub.add_parser("render", help="write Markdown views, and Mermaid and SVG diagrams, to <repository>/views/")
    render.add_argument("--repository", required=True)
    render.add_argument("--rule-pack")
    render.add_argument("--no-diagrams", action="store_true", help="write the Markdown views only, not views/diagrams/, diagrams.md or diagrams.html")
    render.add_argument("--initiative", help=INITIATIVE_HELP + "; writes to <repository>/views/initiatives/<id>/")
    export = sub.add_parser("export", help="write the model in an exchange format")
    export.add_argument("--repository", required=True)
    export.add_argument("--rule-pack")
    export.add_argument("--format", required=True, choices=["archimate-xml"], help="archimate-xml: ArchiMate® Model Exchange File Format XML")
    export.add_argument("--out", help="file to write (default: <repository>/exports/archimate-model.xml)")
    export.add_argument("--name", default="Enterprise architecture model", help="model name in the export")
    rules = sub.add_parser("rules", help="list rule pack entries")
    rules.add_argument("--rule-pack")
    rules.add_argument("--status", choices=list(RULE_STATUSES), help="only entries with this status")
    rules.add_argument("--unverified", action="store_true", help="same as --status unverified")
    rules.add_argument("--entities", action="store_true", help="only the TOGAF® entity names a model may use, and the unmapped ones")
    snapshot = sub.add_parser("snapshot", help="save the model's elements and open questions for a later diff")
    snapshot.add_argument("--repository", required=True)
    snapshot.add_argument("--rule-pack")
    snapshot.add_argument("--out", required=True, help="JSON file to write")
    sub.add_parser("schema", help="print the annotated shape of a model layer file")
    output_options = argparse.ArgumentParser(add_help=False)
    output_options.add_argument("--repository", required=True)
    output_options.add_argument("--rule-pack")
    output_options.add_argument("--out", help="folder to write to (default: <repository>/publish or <repository>/handoff, with initiatives/<id>/ under it for --initiative)")
    output_options.add_argument("--initiative", help=INITIATIVE_HELP)
    output_options.add_argument("--name", help="model name on the cover (default: the repository's parent folder name)")
    output_options.add_argument("--pdf", default="auto", choices=["auto", "never", "word", "libreoffice"], help="also write PDF: auto uses Microsoft Word or LibreOffice when installed (default auto)")
    output_options.add_argument("--rasterizer", default="auto", choices=["auto", "none", "cairosvg", "browser", "svglib"], help="how diagrams become PNG pictures in Word (default: the first that works)")
    publish = sub.add_parser("publish", parents=[output_options], help="write consolidated Word (and PDF) packs: executive and review board, governance and change")
    publish.add_argument("--pack", default="all", choices=["all", "executive", "governance"], help="which pack (default all)")
    handoff = sub.add_parser("handoff", parents=[output_options], help="write a scoped context package for one Work Package (Markdown, Word, PDF)")
    which = handoff.add_mutually_exclusive_group(required=True)
    which.add_argument("--work-package", help="the Work Package id")
    which.add_argument("--all", action="store_true", help="every Work Package, in roadmap order")
    which.add_argument("--list", action="store_true", help="list the Work Packages and the Plateau each completes towards; write nothing")
    handoff.add_argument("--markdown-only", action="store_true", help="write Handoff-<id>.md only, no Word or PDF")
    trace = sub.add_parser("trace", help="line a Phase A Architecture Vision up with the model")
    trace.add_argument("--repository", required=True)
    trace.add_argument("--rule-pack")
    trace.add_argument("--vision", required=True, help="the Architecture Vision document (markdown)")
    diff = sub.add_parser("diff", help="what changed since a snapshot")
    diff.add_argument("--repository", required=True)
    diff.add_argument("--rule-pack")
    diff.add_argument("--since", required=True, help="snapshot JSON written by `snapshot`")
    diff.add_argument("--phase", help="also list elements added or changed outside this phase's layers and types (any phase in the rule pack)")
    args = parser.parse_args(argv)
    commands = {"init": run_init, "check": run_check, "render": run_render, "export": run_export, "rules": run_rules, "snapshot": run_snapshot, "diff": run_diff, "trace": run_trace, "schema": run_schema, "publish": run_publish, "handoff": run_handoff}
    try:
        return commands[args.command](args)
    except InputError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2
    except Exception as exc:  # a model shape the checks above did not foresee; still a reason, not a traceback
        print(json.dumps({"ok": False, "error": f"unexpected {type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

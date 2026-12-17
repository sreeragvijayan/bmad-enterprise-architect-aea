#!/usr/bin/env python3
"""aea_ingest: the inbound discovery intake of `aea_model.py`, the `ingest` command and the intake helpers it shares.

`run_ingest` is `ingest`: it reads a JSON, YAML or CSV discovery source (`read_intake`, `csv_intake`), plans the
additions and updates it makes to the raw layer files (`plan_ingest`): each element typed as a TOGAF® entity with an
ArchiMate® element type in the rule pack, given a kebab-case id (`slug`, `derived_id`) and matched against the model by
id or by type and name, each relationship and open question resolved by id or unique name (`Resolver`). `apply_intake`
checks the merged model against the rule pack and writes only the changed layer files, after archiving model/ into
history/ (`archive_model`), or shows a unified diff on a dry run (`yaml_preview`). The `ingest-decision` return receipts
stay in aea_model.py and reuse these helpers, as does `import-archimate` in aea_xml.py.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. `IntakeError` stays in
aea_model.py (it subclasses `InputError` when that module loads) and is read here as `core.IntakeError`. aea_model
re-exports every public name here, so `aea_model.run_ingest`, `core.apply_intake` in aea_xml.py and the CLI work as before.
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
INTAKE_ELEMENT_KEYS = {"id", "type", "name", "description", "source", "gap", "gap_note", "attributes", "initiative", "initiatives", "order"}
INTAKE_RELATIONSHIP_KEYS = {"source", "from", "type", "relationship", "target", "to", "label", "basis", "access", "attributes", "initiative", "initiatives"}
INTAKE_QUESTION_KEYS = {"about", "question", "owner", "change_request", "initiative", "initiatives"}
INTAKE_CSV_COLUMNS = {"record", "id", "type", "name", "description", "source", "gap", "gap_note", "initiative", "order",
                      "from", "relationship", "to", "label", "basis", "access", "about", "question", "owner"}
INTAKE_RECORDS = ("element", "relationship", "open_question")
INTAKE_HISTORY = "history"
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


def merge_fields(target: dict, entry: dict, fields: tuple) -> dict:
    """Sets each field `entry` carries on `target` (attributes key by key); returns {field: {from, to}} for what changed."""
    changes = {}
    for key in fields:
        if key not in entry or entry[key] in (None, ""):
            continue
        if key == "attributes":
            if not isinstance(target.get("attributes"), dict):
                target["attributes"] = {}
            attrs = target["attributes"]
            for k, v in entry["attributes"].items():
                if attrs.get(k) != v:
                    changes[f"attributes.{k}"] = {"from": attrs.get(k), "to": v}
                    attrs[k] = v
            if not attrs:
                target.pop("attributes", None)
        elif target.get(key) != entry[key]:
            changes[key] = {"from": target.get(key), "to": entry[key]}
            target[key] = entry[key]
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
    by_id, by_name = model_index(files)
    plan = {"files": files, "changed": set(), "added": [], "updated": [], "unchanged": [], "normalized": [], "duplicates": [],
            "relationships_added": [], "relationships_skipped": [], "open_questions_added": [], "open_questions_skipped": []}
    aliases, names, seen = {}, defaultdict(set), {}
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
        if not isinstance(type_, str) or not type_.strip():
            bad_problems.append(f"{at}: `type` is required (a TOGAF® entity name; `aea_model.py rules --entities` lists them)")
        elif type_ in pack.unmapped:
            bad_problems.append(f"{at}: {type_} has no ArchiMate® element type; model it as {pack.unmapped[type_]['model_as']}")
        elif type_ not in pack.elements:
            bad_problems.append(f"{at}: {type_!r} is not a TOGAF® entity type in the rule pack (`aea_model.py rules --entities` lists them)")
        if not isinstance(label_, str) or not label_.strip():
            bad_problems.append(f"{at}: `name` is required")
        bad_problems += [f"{at}: {p}" for p in core.bad_fields(entry, strings=("id", "description", "source", "gap", "gap_note"), integers=("order",)) + core.attribute_problems(entry) + core.initiative_problems(entry)]
        if entry.get("gap") is not None and entry["gap"] not in core.GAP_STATUSES:
            bad_problems.append(f"{at}: `gap` is {entry['gap']!r}; use one of {', '.join(core.GAP_STATUSES)}")
        if bad_problems:
            problems += bad_problems
            continue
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
        existing = None
        if eid in by_id:
            if by_id[eid][1].get("type") != type_:
                if raw_id:
                    problems.append(f"{at}: id {eid!r} is already a {by_id[eid][1].get('type')} in model/{by_id[eid][0]}.yaml; give this {type_} another id")
                    continue
                n = 2
                while f"{eid}-{n}" in by_id:
                    n += 1
                eid = f"{eid}-{n}"
            else:
                existing = eid
        if existing is None:
            match = by_name.get((type_, label_.strip().casefold()))
            if match:
                plan["duplicates"].append({"id": eid, "existing": match, "reason": f"a {type_} named {label_.strip()!r} is already in the model"})
                existing = match
        if raw_id:
            aliases[raw_id] = existing or eid
        aliases[eid] = existing or eid
        seen[eid] = existing or eid
        if existing:
            layer, item = by_id[existing]
            changes = merge_fields(item, entry, ("name", "description", "source", "gap", "gap_note", "order", "initiative", "initiatives", "attributes"))
            if changes:
                plan["updated"].append({"id": existing, "type": type_, "layer": layer, "changes": changes})
                plan["changed"].add(layer)
            else:
                plan["unchanged"].append(existing)
            continue
        layer = pack.elements[type_]["layer"]
        item = {"id": eid, "type": type_, "name": label_.strip()}
        for key in ("description", "order", "gap", "gap_note", "initiative", "initiatives", "attributes"):
            if entry.get(key) not in (None, "", {}, []):
                item[key] = entry[key]
        item["source"] = entry.get("source") or default_source
        layer_data(files, layer)["elements"].append(item)
        by_id[eid] = (layer, item)
        names[item["name"].casefold()].add(eid)
        plan["added"].append({"id": eid, "type": type_, "name": item["name"], "layer": layer})
        plan["changed"].add(layer)
    resolve = Resolver(by_id, aliases, {n: next(iter(ids)) for n, ids in names.items() if len(ids) == 1})
    known = existing_relationships(files)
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
        for end, ref, found in (("source", s_ref, s), ("target", t_ref, t)):
            if found is None:
                bad.append(f"{at}: {end} {ref!r} is not an element id or unique name in the model or the source")
        rel = {"source": s, "type": typ, "target": t, **{k: entry[k] for k in ("label", "basis", "access", "attributes", "initiative", "initiatives") if entry.get(k) not in (None, "", {}, [])}}
        bad += [f"{at}: {p}" for p in core.bad_fields(rel, strings=("label", "basis", "access")) + core.attribute_problems(rel) + core.initiative_problems(rel)]
        if rel.get("basis") is not None and rel["basis"] not in core.RELATIONSHIP_BASES:
            bad.append(f"{at}: `basis` is {rel['basis']!r}; use one of {', '.join(core.RELATIONSHIP_BASES)}")
        if bad:
            problems += bad
            continue
        text = f"{s} -[{typ}{':' + rel['label'] if rel.get('label') else ''}]-> {t}"
        if relationship_signature(rel) in known:
            plan["relationships_skipped"].append({"relationship": text, "reason": "already in the model or listed twice"})
            continue
        known.add(relationship_signature(rel))
        layer = by_id[s][0]
        layer_data(files, layer)["relationships"].append(rel)
        plan["relationships_added"].append({"relationship": text, "layer": layer})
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
        if target is None:
            bad.append(f"{at}: about {about!r} is not an element id or unique name in the model or the source")
        if bad:
            problems += bad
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
    return plan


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


def apply_intake(repository: Path, pack: core.RulePack, model: core.Model, plan: dict, dry_run: bool, prefix: str, result: dict, gates: bool = False) -> int:
    """Checks the merged model against the rule pack; writes the changed layer files (after archiving model/) unless it fails or
    this is a dry run. Fills in `result` and prints it."""
    import datetime as dt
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
    if dry_run:
        result["preview"] = yaml_preview(model.files, plan["files"], plan["changed"])
    elif plan["changed"]:
        now = dt.datetime.now(dt.timezone.utc)
        try:
            folder = archive_model(repository, prefix, now)
            for layer in sorted(plan["changed"]):
                (repository / "model" / f"{layer}.yaml").write_text(core.dump_yaml(plan["files"][layer]), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise core.InputError(f"cannot write the {prefix.split('-', 1)[1]} into {repository / 'model'}: {exc}") from exc
        result["snapshot"] = str(folder)
        result["notice"] = "rewritten layer files are re-serialized: YAML comments in them are not kept (the originals are in the snapshot folder)"
    else:
        result["notice"] = "nothing to change: every entry is already in the model; nothing was written"
    if pack.warning:
        result["warnings"] = [pack.warning]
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
                          "open_questions_skipped": len(plan["open_questions_skipped"])},
              **{k: plan[k] for k in ("added", "updated", "unchanged", "duplicates", "normalized", "relationships_added", "relationships_skipped",
                                      "open_questions_added", "open_questions_skipped")}}
    return apply_intake(repository, pack, model, plan, args.dry_run, "pre-ingest", result)

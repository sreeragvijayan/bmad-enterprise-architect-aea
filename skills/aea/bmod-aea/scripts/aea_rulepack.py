#!/usr/bin/env python3
"""aea_rulepack: the rule pack commands of `aea_model.py`: `rules`, `schema` and `migrate-rules`.

`run_rules` lists the rule pack's entries (or its TOGAF® entity to ArchiMate® element mapping), `run_schema` prints the
model schema, and `run_migrate_rules` rewrites legacy `togaf-archimate-rules.yaml` references in _bmad/config.toml and
manifest.yaml (`migrate_file`, `resolve_reference`). With `--extract-custom`, `extract_custom_rules` turns the house
rules, custom rules and entity aliases of a legacy or tailored pack into an aea-rules.yaml overlay in the current schema
(`raw_rule_entries`, `rule_body`, `is_house_rule`, `legacy_aliases`, `current_schema_rule`), checked by loading the
bundled pack with it merged in (`merge_rule_overlay`); `parse_entity_aliases` reads a pack's `entity_aliases`.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every
public name here, so `aea_model.merge_rule_overlay` and the CLI work as before.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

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
    global core, RULE_BOOKKEEPING
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace
    RULE_BOOKKEEPING = ("id", "status", "rationale", "verified_via", "verified_by", "verified_on", "house_rule") + tuple(core.LEGACY_RULE_KEYS) + ENTRY_ALIAS_KEYS


# ---------------------------------------------------------------- rules


def run_rules(args) -> int:
    pack = core.load_pack(args.rule_pack)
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
    print(json.dumps(core.with_pack_warning(result, pack), indent=2))
    return 0


# ---------------------------------------------------------------- rule pack migration (v1.6)

MIGRATION_CONFIG = Path("_bmad") / "config.toml"
# A `rule_pack` key (bare, dotted as modules.aea.rule_pack, or quoted) in TOML (`=`) or YAML (`:`), whose value names the old pack.
RULE_PACK_LINE = re.compile(r"""^(?P<key>\s*(?:[\w"'-]+\.)*["']?rule_pack["']?\s*[=:]\s*)(?P<value>.*)$""")


def resolve_reference(value: str, workspace: Path, base: Path) -> Path | None:
    """The file a `rule_pack` value names, with {project-root} read as the workspace and a relative path read from `base`
    (the folder of the file holding it); None for an unresolved placeholder."""
    text = value.replace("{project-root}", str(workspace))
    if "{" in text:
        return None
    path = Path(text)
    return path if path.is_absolute() else base / path


def migrate_file(path: Path, workspace: Path, base: Path, dry_run: bool) -> dict | None:
    """Rewrites each legacy rule-pack reference in one file, line by line, so comments and layout are kept. None when nothing changes."""
    try:
        text = path.read_bytes().decode("utf-8")  # bytes, so CRLF line endings are kept as they are
    except (OSError, UnicodeDecodeError) as exc:
        raise core.InputError(f"cannot read {path}: {exc}") from exc
    lines, changes = text.splitlines(keepends=True), []
    for n, line in enumerate(lines, 1):
        body = line.rstrip("\r\n")
        m = RULE_PACK_LINE.match(body)
        if not m or core.LEGACY_RULE_PACK_NAME not in m.group("value"):
            continue
        value = m.group("value").replace(core.LEGACY_RULE_PACK_NAME, core.DEFAULT_RULE_PACK.name)
        lines[n - 1] = m.group("key") + value + line[len(body):]
        reference = re.match(r"""\s*["']?([^"'#]*)""", value).group(1).strip()
        target = resolve_reference(reference, workspace, base)
        changes.append({"line": n, "from": body.strip(), "to": (m.group("key") + value).strip(), "rule_pack": reference,
                        **({"target_exists": target.is_file()} if target is not None else {})})
    if not changes:
        return None
    if not dry_run:
        try:
            path.write_bytes("".join(lines).encode("utf-8"))
        except OSError as exc:
            raise core.InputError(f"cannot write {path}: {exc}") from exc
    return {"file": str(path), "changes": changes}


def run_migrate_rules(args) -> int:
    workspace = Path(args.workspace)
    if not workspace.is_dir():
        raise core.InputError(f"no workspace folder at {workspace}")
    repository = Path(args.repository) if args.repository else workspace / "architecture"
    candidates = {workspace / MIGRATION_CONFIG: workspace, repository / core.MANIFEST_FILE: repository}  # relative paths read from the workspace, or the repository
    result = {"ok": True, "dry_run": bool(args.dry_run), "workspace": str(workspace), "scanned": [], "missing": [], "updated": [], "unchanged": [], "warnings": []}
    for path, base in candidates.items():
        if not path.is_file():
            result["missing"].append(str(path))
            continue
        result["scanned"].append(str(path))
        migrated = migrate_file(path, workspace, base, args.dry_run)
        if migrated:
            result["updated"].append(migrated)
            for change in migrated["changes"]:
                if change.get("target_exists") is False:
                    old = resolve_reference(change["rule_pack"], workspace, base).with_name(core.LEGACY_RULE_PACK_NAME)
                    result["warnings"].append({"code": "rule-pack-target-missing", "file": migrated["file"], "line": change["line"], "rule_pack": change["rule_pack"],
                                               "action": f"rename your tailored copy {old} to {core.DEFAULT_RULE_PACK.name}" if old.is_file() else
                                               f"point it at {core.DEFAULT_RULE_PACK.name} where the aea module is installed (_bmad/aea/scripts/)"})
        else:
            result["unchanged"].append(str(path))
    if getattr(args, "extract_custom", None) is not None:
        sources = [Path(args.extract_custom)] if args.extract_custom else legacy_pack_sources(result, workspace, repository)
        if not sources:
            raise core.InputError(f"--extract-custom found no legacy {core.LEGACY_RULE_PACK_NAME} beside a rule_pack reference in {MIGRATION_CONFIG} "
                             f"or {core.MANIFEST_FILE}, nor at {workspace / '_bmad' / 'aea' / core.LEGACY_RULE_PACK_NAME}; pass its path: --extract-custom <pack.yaml>")
        result["extract"] = extract_custom_rules(sources[0], getattr(args, "out", None), args.dry_run)
        if not result["extract"]["valid"]:
            result["ok"] = False
    if not result["warnings"]:
        del result["warnings"]
    result["summary"] = {"files_updated": len(result["updated"]), "references_rewritten": sum(len(u["changes"]) for u in result["updated"])}
    if "extract" in result:
        result["summary"].update({k: len(result["extract"][k]) for k in ("house_rules", "custom_rules", "entity_aliases")})
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


# ---------------------------------------------------------------- house-rule extraction (v2.0, migrate-rules --extract-custom)

ENTITY_ALIASES_KEY = "entity_aliases"  # optional top-level rule pack map: an organisation's name for an entity -> its TOGAF® entity
ENTRY_ALIAS_KEYS = ("aliases", "alias", "synonyms")  # the same on a legacy element entry: other names for its `togaf` entity
LEGACY_ALIAS_SECTIONS = ("entity_aliases", "aliases", "custom_entities", "entity_mappings")  # top-level alias maps in legacy packs
RULE_SERIES = {"elements": "E", "relationships": "R"}  # phase checks are G
RULE_BOOKKEEPING: tuple = ("id", "status", "rationale", "verified_via", "verified_by", "verified_on", "house_rule") + ENTRY_ALIAS_KEYS  # `bind` adds LEGACY_RULE_KEYS


def parse_entity_aliases(value, pack: "RulePack", path: Path) -> dict[str, str]:
    """`entity_aliases`: {alias: TOGAF® entity}, each entity mapped (or listed as model_as) by the pack. Absent: {}."""
    if value is None:
        return {}
    if not isinstance(value, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in value.items()):
        raise core.InputError(f"rule pack {path}: `{ENTITY_ALIASES_KEY}` must map an alias to a TOGAF® entity name")
    unknown = sorted(v for v in set(value.values()) if v not in pack.elements and v not in pack.unmapped)
    if unknown:
        raise core.InputError(f"rule pack {path}: `{ENTITY_ALIASES_KEY}` names {', '.join(map(repr, unknown))}, not a TOGAF® entity in the pack")
    return dict(value)


def legacy_pack_sources(result: dict, workspace: Path, repository: Path) -> list[Path]:
    """The legacy-named packs `migrate-rules` can extract from: beside each rule_pack reference it rewrote or scanned,
    then <workspace>/_bmad/aea/; existing files only, without repeats."""
    found = []
    for update in result["updated"]:
        base = workspace if Path(update["file"]).name == MIGRATION_CONFIG.name else repository
        for change in update["changes"]:
            target = resolve_reference(change["rule_pack"], workspace, base)
            if target is not None:
                found.append(target.with_name(core.LEGACY_RULE_PACK_NAME))
    found.append(workspace / "_bmad" / "aea" / core.LEGACY_RULE_PACK_NAME)
    return [p for p in dict.fromkeys(found) if p.is_file()]


def raw_rule_entries(data: dict) -> list[tuple[str, dict]]:
    """(section, entry) for every rule of a raw rule pack mapping: elements, relationships, then each phase's
    `forbidden` and `completeness` checks (section `phases.<phase>.<kind>`); entries that are not mappings are skipped."""
    found = [(section, e) for section in ("elements", "relationships") for e in (data.get(section) or []) if isinstance(e, dict)]
    for phase, spec in (data.get("phases") or {}).items():
        if isinstance(spec, dict):
            found += [(f"phases.{phase}.{kind}", e) for kind in ("forbidden", "completeness") for e in (spec.get(kind) or []) if isinstance(e, dict)]
    return found


def rule_body(entry: dict) -> dict:
    """What a rule says, without its id, sign-off, legacy bookkeeping or aliases: two packs agree on a rule when this matches."""
    return {k: v for k, v in entry.items() if k not in RULE_BOOKKEEPING}


def is_house_rule(entry: dict) -> bool:
    """An organisation policy: `status: house-rule` (or house_rule), `verified_via: house-rule`, `house_rule: true`, or a
    legacy `decision` that says house rule."""
    status = str(entry.get("status") or "").strip().lower().replace("_", "-").replace(" ", "-")
    via = [str(v).strip().lower() for v in core.as_list(entry.get("verified_via"))]
    decision = entry.get("decision")
    return status == "house-rule" or "house-rule" in via or entry.get("house_rule") is True or \
        (isinstance(decision, str) and re.search(r"house[\s_-]*rule", decision, re.IGNORECASE) is not None)


def entry_aliases(entry: dict) -> list[str]:
    return [str(a).strip() for key in ENTRY_ALIAS_KEYS for a in core.as_list(entry.get(key) or []) if str(a).strip()]


def legacy_aliases(data: dict) -> dict[str, str]:
    """{alias: TOGAF® entity} from a legacy pack's top-level alias maps ({alias: entity}, or a list of {alias|name, togaf})
    and its element entries' `aliases`."""
    found = {}
    for key in LEGACY_ALIAS_SECTIONS:
        value = data.get(key)
        if isinstance(value, dict):
            found.update({str(k): str(v) for k, v in value.items() if isinstance(v, str)})
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict) and isinstance(item.get("togaf"), str):
                    for alias in core.as_list(item.get("alias") or item.get("aliases") or item.get("name") or []):
                        found[str(alias)] = item["togaf"]
    for section, entry in raw_rule_entries(data):
        if section == "elements" and isinstance(entry.get("togaf"), str):
            found.update({alias: entry["togaf"] for alias in entry_aliases(entry)})
    return {k: v for k, v in found.items() if k.strip() and k != v}


def current_schema_rule(entry: dict, house: bool, origin: str) -> tuple[dict, list[str]]:
    """The entry in the current rule pack schema, and what it still needs. A house rule keeps `status: house-rule` when it
    names who adopted it and when (`verified_by`, `verified_on`); a rule without that sign-off becomes `unverified`, as
    sign-off is never invented. Legacy keys are dropped; a missing `rationale` is drawn from the legacy `decision` or
    `citation`, else says where the rule came from."""
    rule = {"id": entry.get("id"), **rule_body(entry)}
    legacy_note = next((str(entry[k]).strip() for k in ("decision", "citation", "ref") if isinstance(entry.get(k), str) and entry[k].strip()), "")
    rationale = entry.get("rationale") if isinstance(entry.get("rationale"), str) and entry["rationale"].strip() else \
        (f"Carried over from {origin}: {legacy_note}." if legacy_note else f"Organisation rule carried over from {origin}; state its intent in one sentence.")
    needs = []
    signed = isinstance(entry.get("verified_by"), str) and entry["verified_by"].strip() and isinstance(entry.get("verified_on"), str) and core.DATE.match(entry["verified_on"])
    if house and signed:
        rule.update({"status": "house-rule", "rationale": rationale, "verified_via": "house-rule", "verified_by": entry["verified_by"], "verified_on": entry["verified_on"]})
    elif not house and entry.get("status") in core.RULE_STATUSES and not core.rule_problems({**entry, "id": "E01", "rationale": rationale}):
        rule.update({"status": entry["status"], "rationale": rationale, **{k: entry[k] for k in ("verified_via", "verified_by", "verified_on") if k in entry}})
    else:
        rule.update({"status": "unverified", "rationale": rationale})
        needs.append("house-rule sign-off: add verified_by and verified_on, then set status: house-rule and verified_via: house-rule" if house else
                     "sign-off: verify it, then set status, verified_via, verified_by and verified_on")
    if not entry.get("rationale"):
        needs.append("rationale: restate the rule's intent in one sentence")
    return rule, needs


def extract_custom_rules(source: Path, out: str | None, dry_run: bool) -> dict:
    """The organisation-specific content of a legacy or tailored rule pack, as an aea-rules.yaml overlay: house rules and
    rules the bundled pack does not hold (by what they say, not by id), in the current schema, with element ids kept
    unless the bundled pack uses them for another rule; plus `entity_aliases`. Checked by loading the bundled pack with
    the overlay merged in (same id replaces, new id appends); written to `out` as YAML unless `dry_run`."""
    data = core.load_yaml(source)
    if not isinstance(data, dict):
        raise core.InputError(f"rule pack {source} is not a mapping")
    bundled = core.load_yaml(core.DEFAULT_RULE_PACK)
    bundled_entries = raw_rule_entries(bundled)
    bodies = {(section, json.dumps(rule_body(e), sort_keys=True, default=str)) for section, e in bundled_entries}
    by_togaf = {e["togaf"]: e for section, e in bundled_entries if section == "elements" and isinstance(e.get("togaf"), str)}
    bundled_ids = {str(e.get("id")): (section, e) for section, e in bundled_entries}
    used_ids = set(bundled_ids)
    origin = source.name
    overlay = {"version": f"{bundled.get('version', '0')}+custom", "togaf": bundled.get("togaf"), "archimate": bundled.get("archimate"),
               "elements": [], "relationships": [], "phases": {}, ENTITY_ALIASES_KEY: {}}
    report = {"source": str(source), "house_rules": [], "custom_rules": [], "renumbered": [], "needs_signoff": [], "entity_aliases": [], "unresolved_aliases": []}
    for section, entry in raw_rule_entries(data):
        house = is_house_rule(entry)
        same = (section, json.dumps(rule_body(entry), sort_keys=True, default=str)) in bodies
        known_entity = section == "elements" and entry.get("togaf") in by_togaf
        if same or (known_entity and not house):
            continue  # the bundled pack already says this
        rule, needs = current_schema_rule(entry, house, origin)
        series = RULE_SERIES.get(section, "G")
        rid = str(rule.get("id") or "")
        if known_entity:
            rid = str(by_togaf[entry["togaf"]]["id"])  # a house rule remapping a bundled entity replaces the bundled entry
        elif not core.RULE_ID.match(rid) or rid[0] != series or rid in used_ids:
            new = f"{series}{max([int(i[1:]) for i in used_ids if core.RULE_ID.match(i) and i[0] == series] + [0]) + 1:02d}"
            report["renumbered"].append({"section": section, "from": rid or None, "to": new})
            rid = new
        used_ids.add(rid)
        rule["id"] = rid
        if section.startswith("phases."):
            _, phase, kind = section.split(".", 2)
            spec = overlay["phases"].setdefault(phase, {})
            if phase not in (bundled.get("phases") or {}):
                spec.update({k: v for k, v in (data["phases"][phase] or {}).items() if k not in ("forbidden", "completeness")})
            spec.setdefault(kind, []).append(rule)
        else:
            overlay[section].append(rule)
        line = {"id": rid, "section": section, **({"togaf": entry["togaf"]} if section == "elements" else {}), "status": rule["status"]}
        report["house_rules" if house else "custom_rules"].append(line)
        if needs:
            report["needs_signoff"].append({"id": rid, "section": section, "needs": needs})
    merged = merge_rule_overlay(bundled, overlay)
    entities = {e["togaf"] for section, e in raw_rule_entries(merged) if section == "elements" and isinstance(e.get("togaf"), str)}
    for alias, togaf in sorted(legacy_aliases(data).items()):
        if togaf in entities and alias not in entities:
            overlay[ENTITY_ALIASES_KEY][alias] = togaf
            report["entity_aliases"].append({"alias": alias, "togaf": togaf})
        else:
            report["unresolved_aliases"].append({"alias": alias, "togaf": togaf, "reason": "already a TOGAF® entity name" if alias in entities else "not a TOGAF® entity in the bundled pack or the extracted rules"})
    for key in ("elements", "relationships", "phases", ENTITY_ALIASES_KEY):
        if not overlay[key]:
            del overlay[key]
    merged = merge_rule_overlay(bundled, overlay)
    try:
        core.RulePack(merged, source)
        report["valid"] = True
    except core.InputError as exc:
        report.update({"valid": False, "error": str(exc)})
    report["overlay"] = overlay
    if out and not dry_run and report["valid"]:
        header = (f"# aea rule pack overlay: the organisation-specific rules and entity aliases `migrate-rules --extract-custom` found in\n"
                  f"# {origin}, in the aea-rules.yaml schema. Merge it into your tailored copy of aea-rules.yaml: an entry whose id is\n"
                  f"# already there replaces it, the rest are appended. Rules marked unverified still need their sign-off.\n\n")
        try:
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_text(header + yaml.safe_dump(overlay, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise core.InputError(f"cannot write {out}: {exc}") from exc
        report["written"] = str(out)
    return report


def merge_rule_overlay(base: dict, overlay: dict) -> dict:
    """`base` (a rule pack mapping, copied) with `overlay` merged in: in each rule list an entry with an id already there
    replaces it and the rest are appended; overlay phases the base lacks are added whole; `entity_aliases` are combined."""
    import copy
    merged = copy.deepcopy(base)

    def merge_list(target: list, extra: list):
        index = {str(e.get("id")): i for i, e in enumerate(target) if isinstance(e, dict)}
        for entry in extra:
            if str(entry.get("id")) in index:
                target[index[str(entry["id"])]] = entry
            else:
                target.append(entry)

    for section in ("elements", "relationships"):
        merged[section] = list(merged.get(section) or [])
        merge_list(merged[section], overlay.get(section) or [])
    phases = merged.setdefault("phases", {})
    for phase, spec in (overlay.get("phases") or {}).items():
        if phase not in phases:
            phases[phase] = copy.deepcopy(spec)
            continue
        for kind in ("forbidden", "completeness"):
            if spec.get(kind):
                phases[phase][kind] = list(phases[phase].get(kind) or [])
                merge_list(phases[phase][kind], spec[kind])
    if overlay.get(ENTITY_ALIASES_KEY):
        merged[ENTITY_ALIASES_KEY] = {**(merged.get(ENTITY_ALIASES_KEY) or {}), **overlay[ENTITY_ALIASES_KEY]}
    return merged


def run_schema(args) -> int:
    try:
        print(core.MODEL_SCHEMA.read_text(encoding="utf-8"), end="")
    except (OSError, UnicodeDecodeError) as exc:
        raise core.InputError(f"cannot read {core.MODEL_SCHEMA}: {exc}") from exc
    return 0

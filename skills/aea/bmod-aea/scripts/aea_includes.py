#!/usr/bin/env python3
"""aea_includes: manifest.yaml `includes:` resolution for `aea_model.py`: upstream architecture baselines read as context.

Two entry shapes are read, and both may appear in one list:

* the v2.0 shape, `{path, alias?, readonly?}` (a bare string is a path). It behaves exactly as it did in v2.0: a cycle is
  skipped with an `include-cycle` warning, and a local element redefining an upstream id is a `schema` error.
* the v3.1 baseline contract, `{id, source, ref?, scope?, mode?}`. `id` names the baseline (kebab-case, unique; it is
  the label in findings, as `alias` is for the v2.0 shape), `source` is the baseline repository's folder (a local path
  in this release; a remote git source is refused with `include-source-unsupported` until remote resolution lands),
  `ref` is an optional revision label kept as provenance (checked against a git source in a later release), `scope` an
  optional list of layers to read (default: every layer) and `mode` is `readonly`, the default and only mode for now.
  Contract baselines are strict: a cycle anywhere they close is an `include-cycle` error naming the whole loop, since
  baselines must form a directed acyclic graph; an element id that a contract baseline already holds may be referenced
  but never redefined, locally or by another include (`include-id-conflict`, an error); and every element,
  relationship, ADR and process read from one carries an `_origin` record ({include, source, ref?, file, via?}).
  Upstream relationships reaching a layer a `scope` left out are not read (`include-scope-skipped` info), and a local
  reference (relationship end, open question `about`, ADR `governs` / `principles`) to a baseline element whose
  `status` is `eliminated` is an `include-ref-eliminated` error, `deprecated` an `include-ref-deprecated` warning.

The same repository reached twice (a diamond) is read once. A baseline's own `includes` are followed; a `scope` set on
the way down narrows everything reached through it. Nothing is ever written into an included repository.

`core` is the aea_model namespace (its helpers and constants), bound once by `bind`, so this module never imports
aea_model. aea_model re-exports `resolve_includes` and `include_alias` and calls `scope_findings`, `id_conflict`,
`stamp_origins` and `lifecycle_findings` from `Model.index`; `origin_of` and `contract_fields` serve the result summaries and later slices.
"""

from __future__ import annotations

import re
from pathlib import Path

core = None  # the aea_model namespace, set by bind()

CONTRACT_KEYS = ("id", "source", "ref", "scope", "mode")
CONTRACT_MODES = ("readonly",)
CONTRACT_VERSION = "3.1"  # the manifest contract revision that introduced `{id, source, ref, scope, mode}`
SUMMARY_FIELDS = ("source", "ref", "scope", "mode")  # contract fields added to a resolved include's summary
ROOT_LABEL = "this repository"
REMOTE_SOURCE = re.compile(r"^(?:[a-z][a-z0-9+.-]*://|git@|[\w.-]+@[\w.-]+:)", re.IGNORECASE)
REF_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/+-]{0,199}$")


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


# ---------------------------------------------------------------- small pure helpers


def natural_key(text) -> tuple:
    """A sort key that orders embedded numbers by value: `layer-2` before `layer-10`."""
    return tuple((0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", str(text)) if part != "")


def include_alias(raw_path: str) -> str:
    """The default alias of an include: its folder's name, or the parent's when the folder is called `architecture`."""
    path = Path(raw_path)
    stem = path.name if path.name.lower() not in ("architecture", "") else path.parent.name
    return re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-") or "upstream"


def is_contract_entry(entry) -> bool:
    """Whether an `includes` entry uses the v3.1 baseline contract (`id` / `source`) rather than the v2.0 `path` shape."""
    return isinstance(entry, dict) and ("source" in entry or "id" in entry)


def is_remote_source(source: str) -> bool:
    """A git URL (scheme://, git@host:, user@host:path) or a path ending in `.git`, not a folder on this machine."""
    text = source.strip()
    return bool(REMOTE_SOURCE.match(text)) or text.rstrip("/\\").lower().endswith(".git")


def ref_problems(ref) -> list[str]:
    """`ref` is optional; when given it is one revision label: a quoted tag, branch or commit, without spaces or `..`."""
    if ref is None:
        return []
    if isinstance(ref, bool) or not isinstance(ref, str):
        return [f"`ref` {ref!r} must be text; quote a version such as \"v2.4.0\""]
    if not REF_PATTERN.match(ref) or ".." in ref or ref.endswith((".lock", "/", ".")):
        return [f"`ref` {ref!r} is not a revision label (a tag, branch or commit, without spaces or `..`)"]
    return []


def scope_problems(scope) -> list[str]:
    """`scope` is optional; when given it is a non-empty list of distinct kebab-case layer names."""
    if scope is None:
        return []
    if not isinstance(scope, list) or not scope:
        return ["`scope` must be a non-empty list of layer names, such as [motivation, strategy]"]
    problems = [f"`scope` entry {layer!r} must be a kebab-case layer name" for layer in scope
                if not (isinstance(layer, str) and core.ID_PATTERN.match(layer))]
    if not problems and len(set(scope)) != len(scope):
        problems.append("`scope` lists a layer more than once")
    return problems


def narrow_scope(inherited: tuple | None, own: list | None) -> tuple | None:
    """The layers read through an include: its own `scope` within any scope inherited from the include above it."""
    if inherited is None and own is None:
        return None
    if inherited is None:
        return tuple(sorted(own, key=natural_key))
    if own is None:
        return inherited
    return tuple(layer for layer in inherited if layer in own)


# ---------------------------------------------------------------- entry validation


def legacy_entry(entry: dict) -> tuple[dict, list[str]]:
    """A v2.0 `{path, alias?, readonly?}` entry as {path, alias, readonly}, with its problems (wording as in v2.0)."""
    problems = [f"`{k}` is not an include key; use {', '.join(core.INCLUDE_KEYS)}" for k in entry if k not in core.INCLUDE_KEYS]
    raw_path, alias, readonly = entry.get("path"), entry.get("alias"), entry.get("readonly", True)
    if not isinstance(raw_path, str) or not raw_path.strip():
        problems.append("`path` is required: the included repository's folder, absolute or relative to this one")
    if alias is not None and not (isinstance(alias, str) and core.ID_PATTERN.match(alias)):
        problems.append(f"`alias` {alias!r} must be kebab-case")
    if not isinstance(readonly, bool):
        problems.append("`readonly` must be true or false")
    return {"path": raw_path, "alias": alias, "readonly": readonly}, problems


def contract_entry(entry: dict) -> tuple[dict, list[str], str | None]:
    """A v3.1 `{id, source, ref?, scope?, mode?}` entry as {path, alias, readonly, ref, scope, mode}, its problems and,
    for a remote source, the reason it is not read yet (reported apart, as `include-source-unsupported`)."""
    problems = []
    if "path" in entry:
        problems.append("use either `path` (the v2.0 shape) or `source` (the baseline contract), not both")
    problems += [f"`{k}` is not a baseline include key; use {', '.join(CONTRACT_KEYS)}" for k in entry
                 if k not in CONTRACT_KEYS and k != "path"]
    bid, source, mode = entry.get("id"), entry.get("source"), entry.get("mode", "readonly")
    if not (isinstance(bid, str) and core.ID_PATTERN.match(bid)):
        problems.append(f"`id` {bid!r} is required and must be kebab-case: the baseline's name in findings and results")
    if not isinstance(source, str) or not source.strip():
        problems.append("`source` is required: the baseline repository's folder, absolute or relative to this one")
    if mode not in CONTRACT_MODES:
        problems.append(f"`mode` {mode!r} is not supported; baselines are read-only (`mode: readonly`)")
    problems += ref_problems(entry.get("ref")) + scope_problems(entry.get("scope"))
    remote = None
    if not problems and is_remote_source(source):
        remote = f"`source` {source!r} is a remote git source; this release reads local folders only, so clone it and point `source` at the folder"
    spec = {"path": source, "alias": bid, "readonly": True, "ref": entry.get("ref"), "scope": entry.get("scope"), "mode": mode}
    return spec, problems, remote


# ---------------------------------------------------------------- resolution


def resolve_includes(repository: Path, raw, findings: list, chain: tuple = (), seen: dict | None = None, via: str | None = None,
                     trail: tuple = (), scope: tuple | None = None) -> list[dict]:
    """manifest.yaml `includes:` resolved to upstream repositories, each {alias, path, declared, readonly, via?, files},
    plus {contract, source, ref?, scope?, mode} for a baseline-contract entry. Paths are absolute or relative to the
    repository naming them; an included repository's own includes are followed (`via` names the include that brought one
    in). The same repository reached twice is read once. A v2.0 entry leading back into the chain is skipped with an
    `include-cycle` warning; a contract entry doing so is an `include-cycle` error naming the loop. Nothing is written."""
    top = not chain  # the repository's own manifest: prune once everything below it is resolved
    seen = {} if seen is None else seen
    here = repository.resolve()
    chain = chain or (here,)
    trail = trail or (ROOT_LABEL,)
    source_file = core.MANIFEST_FILE if via is None else f"{via}{core.INCLUDE_SEPARATOR}{core.MANIFEST_FILE}"
    if not isinstance(raw, list):
        findings.append(core.finding("error", "schema", "`includes` must be a list of {path, alias?, readonly?}", file=source_file))
        return []
    resolved = []
    for i, entry in enumerate(raw):
        entry = {"path": entry} if isinstance(entry, str) else entry
        if not isinstance(entry, dict):
            findings.append(core.finding("error", "schema", f"includes[{i}] must be a mapping of path, alias and readonly", file=source_file))
            continue
        contract = is_contract_entry(entry)
        if contract:
            spec, problems, remote = contract_entry(entry)
        else:
            (spec, problems), remote = legacy_entry(entry), None
        if problems:
            findings.append(core.finding("error", "schema", f"includes[{i}]: " + "; ".join(problems), file=source_file))
            continue
        alias = spec["alias"] or include_alias(spec["path"])
        if remote:
            findings.append(core.finding("error", "include-source-unsupported", f"includes[{i}] (`{alias}`): {remote}", file=source_file))
            continue
        target = Path(spec["path"]).expanduser()
        target = (target if target.is_absolute() else repository / target).resolve()
        if target in chain:
            if contract:
                loop = trail[chain.index(target):]
                findings.append(core.finding("error", "include-cycle", f"includes[{i}] (`{alias}`) closes a cycle: {' -> '.join(loop)} -> "
                                             f"{loop[0]}; baseline includes must form a directed acyclic graph", file=source_file))
            else:
                findings.append(core.finding("warning", "include-cycle", f"includes[{i}] (`{alias}`) leads back to {target}, which is already "
                                             "being read; skipped", file=source_file))
            continue
        if target in seen:
            continue  # reached twice (a diamond): read once
        if not (target / "model").is_dir():
            findings.append(core.finding("error", "include-missing", f"includes[{i}] (`{alias}`): no model folder at {target / 'model'}", file=source_file))
            continue
        if any(other["alias"] == alias for other in seen.values()):
            findings.append(core.finding("error", "schema", f"includes[{i}]: alias `{alias}` is used by another include; give each a unique "
                                         "`alias`", file=source_file))
            continue
        layers = narrow_scope(scope, spec.get("scope"))
        try:
            every = {p.stem: (core.load_yaml(p) or {}) for p in sorted((target / "model").glob("*.yaml"))}
            manifest = core.load_yaml(target / core.MANIFEST_FILE) if (target / core.MANIFEST_FILE).is_file() else None
        except core.InputError as exc:
            findings.append(core.finding("error", "include-missing", f"includes[{i}] (`{alias}`): {exc}", file=source_file))
            continue
        files = {layer: data for layer, data in every.items() if layers is None or layer in layers}
        include = {"alias": alias, "path": str(target), "declared": spec["path"], "readonly": spec["readonly"], "files": files}
        if layers is not None:
            include["excluded_ids"] = element_ids(data for layer, data in every.items() if layer not in files)
        if via:
            include["via"] = via
        if contract:
            include.update({"contract": CONTRACT_VERSION, "source": spec["path"], "mode": spec["mode"]})
            if spec["ref"] is not None:
                include["ref"] = spec["ref"]
                findings.append(core.finding("info", "include-ref-recorded", f"includes[{i}] (`{alias}`): ref `{spec['ref']}` is kept as "
                                             "provenance; a local source is read as it is on disk", file=source_file))
        if layers is not None:
            include["scope"] = list(layers)
            for layer in spec.get("scope") or []:
                if layer not in files and layer in layers:
                    findings.append(core.finding("warning", "include-scope-empty", f"includes[{i}] (`{alias}`): scope names `{layer}`, but "
                                                 f"{target / 'model'} has no {layer}.yaml", file=source_file))
        if isinstance(manifest, dict) and manifest.get("schema_version") is not None:
            version, problems, _ = core.resolve_schema_version(manifest["schema_version"])
            include["schema_version"] = version["value"]
            for problem in problems:
                findings.append(core.finding("error", "schema", f"include `{alias}` schema_version: {problem}",
                                             file=f"{alias}{core.INCLUDE_SEPARATOR}{core.MANIFEST_FILE}"))
        seen[target] = include
        resolved.append(include)
        if isinstance(manifest, dict) and manifest.get("includes") is not None:
            resolved += resolve_includes(target, manifest["includes"], findings, chain + (target,), seen, alias, trail + (alias,), layers)
    if top:
        prune_out_of_scope(resolved, findings)
    return resolved


def element_ids(layer_files) -> set[str]:
    """The element ids a set of parsed layer files define (malformed entries ignored; `check` reports them)."""
    ids = set()
    for data in layer_files:
        items = data.get("elements") if isinstance(data, dict) else None
        if isinstance(items, list):
            ids.update(item["id"] for item in items if isinstance(item, dict) and isinstance(item.get("id"), str))
    return ids


def declaring_manifest(include: dict) -> str:
    return core.MANIFEST_FILE if not include.get("via") else f"{include['via']}{core.INCLUDE_SEPARATOR}{core.MANIFEST_FILE}"


def prune_out_of_scope(includes: list[dict], findings: list) -> None:
    """Drops upstream relationships with an end in a layer a `scope` left out, so a scoped baseline does not report
    dangling references for layers its consumer chose not to read. An id still defined by an in-scope file is kept.
    Each include's `files` is replaced by new mappings; the parsed files themselves are never changed. Local
    relationships are untouched, so a local reference into an excluded layer still fails as `dangling`."""
    excluded = set().union(*(inc.get("excluded_ids", set()) for inc in includes)) if includes else set()
    excluded -= element_ids(data for inc in includes for data in inc["files"].values())
    for inc in includes:
        inc.pop("excluded_ids", None)
    if not excluded:
        return
    for inc in includes:
        files, skipped = {}, 0
        for layer, data in inc["files"].items():
            rels = data.get("relationships") if isinstance(data, dict) else None
            if isinstance(rels, list):
                kept = [r for r in rels if not (isinstance(r, dict) and (r.get("source") in excluded or r.get("target") in excluded))]
                skipped += len(rels) - len(kept)
                data = {**data, "relationships": kept}
            files[layer] = data
        inc["files"] = files
        if skipped:
            findings.append(core.finding("info", "include-scope-skipped", f"include `{inc['alias']}`: {skipped} relationship(s) reaching layers "
                                         f"outside its scope ({', '.join(inc.get('scope') or [])}) were not read", file=declaring_manifest(inc)))


# ---------------------------------------------------------------- checks run while indexing


def include_by_alias(model, alias: str | None) -> dict | None:
    for include in getattr(model, "includes", None) or []:
        if include["alias"] == alias:
            return include
    return None


def is_contract_include(model, alias: str | None) -> bool:
    return bool((include_by_alias(model, alias) or {}).get("contract"))


def scope_findings(model, pack, findings: list) -> None:
    """A contract `scope` naming a layer the rule pack does not know is an error: it could never select anything."""
    known = set(pack.layers)
    for include in getattr(model, "includes", None) or []:
        unknown = sorted((layer for layer in include.get("scope") or [] if layer not in known), key=natural_key)
        if unknown:
            findings.append(core.finding("error", "include-scope", f"include `{include['alias']}`: scope names {', '.join(unknown)}, not a layer "
                                         f"in the rule pack ({', '.join(sorted(known, key=natural_key))})", file=declaring_manifest(include)))


def id_conflict(model, other: dict, element: dict, eid: str, file: str) -> dict:
    """The finding for an element id seen twice. With a contract baseline on either side it is `include-id-conflict`:
    a read-only baseline's ids may be referenced, never redefined. Otherwise the v2.0 `schema` wording is kept."""
    mine, theirs = element.get("_included"), other.get("_included")
    if is_contract_include(model, theirs) or is_contract_include(model, mine):
        if theirs and not mine:
            message = (f"element id {eid!r} belongs to read-only baseline `{theirs}` ({other['_file']}); reference it by id instead of "
                       "redefining it here")
        elif theirs and mine:
            message = f"element id {eid!r} is defined by both baseline `{theirs}` ({other['_file']}) and `{mine}`; read-only baselines may not overlap"
        else:
            message = f"element id {eid!r} is defined here ({other['_file']}) and by read-only baseline `{mine}`; keep one definition"
        return core.finding("error", "include-id-conflict", message, file=file, element=eid)
    if theirs and not mine:
        return core.finding("error", "schema", f"element id {eid!r} is already defined upstream in {other['_file']} (include `{theirs}`); "
                            "reference it by id instead of redefining it here", file=file, element=eid)
    return core.finding("error", "schema", f"duplicate element id {eid!r} (also in {other['_file']})", file=file, element=eid)


# ---------------------------------------------------------------- upstream lifecycle references

LIFECYCLE_SEVERITY = {"eliminated": ("error", "include-ref-eliminated"), "deprecated": ("warning", "include-ref-deprecated")}
ADR_REFERENCE_KEYS = ("governs", "principles")


def lifecycle_status(element: dict) -> str | None:
    """An element's `status` (top level, else under `attributes`), lower-cased; None when it states none."""
    attributes = element.get("attributes") if isinstance(element.get("attributes"), dict) else {}
    status = element.get("status", attributes.get("status"))
    return status.strip().lower() if isinstance(status, str) else None


def local_references(model) -> list[tuple[str, str, dict]]:
    """(referenced id, file, where) for each reference the repository's own items make to an element: relationship ends,
    open question `about` and ADR `governs` / `principles`, in model order."""
    refs = []
    for rel in model.relationships:
        if not rel.get("_included"):
            label = f"{rel.get('source')} -[{rel.get('type')}]-> {rel.get('target')}"
            refs += [(rel.get(end), rel["_file"], {"relationship": label}) for end in ("source", "target")]
    for question in model.open_questions:
        if core.INCLUDE_SEPARATOR not in str(question.get("file", "")):
            refs.append((question.get("about"), question["file"], {}))
    for adr in getattr(model, "adrs", []) or []:
        if not adr.get("_included"):
            for key in ADR_REFERENCE_KEYS:
                values = adr.get(key) if isinstance(adr.get(key), list) else [adr.get(key)]
                refs += [(value, adr["_file"], {"adr": adr.get("id")}) for value in values if value is not None]
    return refs


def lifecycle_findings(model, findings: list) -> None:
    """A local reference to a contract baseline's element whose `status` is `eliminated` is an `include-ref-eliminated`
    error; one whose `status` is `deprecated` is an `include-ref-deprecated` warning. v2.0 includes are not checked."""
    contracts = {inc["alias"] for inc in getattr(model, "includes", None) or [] if inc.get("contract")}
    if not contracts:
        return
    reported = set()
    for eid, file, where in local_references(model):
        element = model.elements.get(eid) if isinstance(eid, str) else None
        if not element or element.get("_included") not in contracts:
            continue
        status = lifecycle_status(element)
        if status not in LIFECYCLE_SEVERITY or (eid, file, tuple(where.items())) in reported:
            continue
        reported.add((eid, file, tuple(where.items())))
        severity, rule = LIFECYCLE_SEVERITY[status]
        subject = where.get("relationship") or (f"ADR {where['adr']}" if where.get("adr") else "open question")
        advice = "remove or retarget the reference" if status == "eliminated" else "plan a move to its successor"
        findings.append(core.finding(severity, rule, f"{subject} references `{eid}`, which baseline `{element['_included']}` marks {status}; {advice}",
                                     file=file, element=eid, **where))


# ---------------------------------------------------------------- origin provenance


def origin_record(include: dict, file: str) -> dict:
    """Where an upstream item came from: the baseline, its declared source and ref, the file inside it and, for a
    baseline reached through another, the include that brought it in."""
    prefix = f"{include['alias']}{core.INCLUDE_SEPARATOR}"
    record = {"include": include["alias"], "source": include.get("source", include["declared"])}
    if include.get("ref") is not None:
        record["ref"] = include["ref"]
    record["file"] = file[len(prefix):] if str(file).startswith(prefix) else file
    if include.get("via"):
        record["via"] = include["via"]
    return record


def stamp_origins(model) -> None:
    """Adds `_origin` to every element, relationship, ADR and process the model read from a contract baseline. The items
    are the model's own copies (never the parsed files), so nothing a caller holds changes. v2.0 includes are left as is."""
    contracts = {inc["alias"]: inc for inc in getattr(model, "includes", None) or [] if inc.get("contract")}
    if not contracts:
        return
    items = list(model.elements.values()) + list(model.relationships) + list(getattr(model, "adrs", []) or []) + list(getattr(model, "processes", []) or [])
    for item in items:
        if isinstance(item, dict) and item.get("_included") in contracts:
            item["_origin"] = origin_record(contracts[item["_included"]], item.get("_file", ""))


def origin_of(item: dict) -> dict | None:
    """A copy of an item's `_origin`; None for the repository's own items and for v2.0 includes."""
    origin = item.get("_origin") if isinstance(item, dict) else None
    return dict(origin) if isinstance(origin, dict) else None


def contract_fields(include: dict) -> dict:
    """The contract fields of a resolved include for a result summary; empty for a v2.0 include."""
    if not include.get("contract"):
        return {}
    return {k: (list(include[k]) if isinstance(include[k], list) else include[k]) for k in SUMMARY_FIELDS if include.get(k) is not None}

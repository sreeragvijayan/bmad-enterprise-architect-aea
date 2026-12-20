#!/usr/bin/env python3
"""aea_audit: `aea_model.py audit`, the drift between the aea architecture model and a codebase workspace.

`scan_workspace` walks a codebase folder (skipping hidden folders, virtual environments, node_modules, build output,
history/ and views/) for service manifests, Dockerfiles and compose files, OpenAPI/AsyncAPI contracts and
infrastructure-as-code; `audit` compares what it found with the model and returns findings in five categories
(AUDIT_CATEGORIES): `unmodeled-service`, `contract-drift`, `iac-drift`, `trust-zone-violation` and
`stale-work-package`; `audit_markdown` and `audit_text` render the result and `run_audit` is the `audit` command.
With `--sarif` (repeatable), `load_sarif` and `sarif_findings` add SARIF 2.1.0 results from Semgrep, CodeQL or any
other analyzer, each mapped by file path to a model element and its trust zone (`sarif-finding`,
`sarif-restricted-zone`). Only the SARIF JSON is read; no source code is parsed.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every
public name here, so `aea_model.audit` and the CLI work as before.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote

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
    """Hands this module the aea_model helpers it uses: its globals() (read live) or any namespace object."""
    global core
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace


# ---------------------------------------------------------------- audit

AUDIT_FORMATS = ("json", "text", "md")
AUDIT_CATEGORIES = {  # in report order
    "unmodeled-service": "Unmodeled services",
    "contract-drift": "Contract drift",
    "iac-drift": "Infrastructure-as-code drift",
    "trust-zone-violation": "Trust-zone boundary violations",
    "stale-work-package": "Stale work packages",
}
AUDIT_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "history", "views", "dist", "build", "target", "site-packages"}
AUDIT_MAX_BYTES = 2 * 1024 * 1024  # larger files are generated or data, not manifests or contracts
SERVICE_MANIFESTS = ("package.json", "pyproject.toml", "Cargo.toml", "go.mod", "pom.xml", "Dockerfile")
COMPOSE_FILE = re.compile(r"^(?:docker-)?compose[\w.-]*\.ya?ml$", re.I)
SERVICE_ROOTS = ("services", "apps")
CONTRACT_DIRS = ("contracts", "openapi", "asyncapi")
IAC_DIRS = ("infra", "iac", "terraform", "k8s", "kubernetes", "helm", "deploy")
IAC_SUFFIXES = (".tf", ".tfvars")
DATA_SUFFIXES = (".yaml", ".yml", ".json")
SERVICE_TYPES = ("Application Component", "Node")  # what a deployable service is modeled as
SERVICE_SUFFIXES = ("-service", "-svc", "-api", "-app", "-server", "-worker")
ELEMENT_PREFIX = re.compile(r"^(?:app|apc|ac|svc|srv|service|comp|tn|node|tech|sys)-")
AUDIT_ALIAS_KEYS = ("service", "service_name", "services", "repo", "repository", "package", "alias", "aliases", "code", "deployment", "image", "path")
AR_REF = re.compile(r"(?<![A-Za-z0-9_-])ar-[a-z0-9]+(?:-[a-z0-9]+)*(?![A-Za-z0-9_])")
ELEMENT_REF = re.compile(r"""(?i)(?<![A-Za-z0-9])(?:x-)?aea[_-]?element["']?\s*[:=]\s*["']?([a-z0-9]+(?:-[a-z0-9]+)*)""")
ZONE_DECL = re.compile(r"""(?im)(?:^|[\s{,"'./])(?:trust|security|network)[_-]?zone["']?\s*[:=]\s*["']?([A-Za-z0-9][A-Za-z0-9 ._-]*?)["']?\s*(?:[,}#\]]|$)""")
CONTRACT_SNIFF = re.compile(r"""^\s*["']?(openapi|asyncapi|swagger)["']?\s*:""", re.M)
PCI_WORDS = re.compile(r"(?i)(?<![A-Za-z0-9])(pan|pci(?:[-_ ]?dss)?|cardholder(?:[-_ ]?data)?|card[-_ ]?numbers?|primary[-_ ]?account[-_ ]?numbers?|cde)(?![A-Za-z0-9])")
UNENCRYPTED = re.compile(r"""(?i)(?:encrypt(?:ed|ion)?|tls|mtls|ssl)["']?\s*[:=]\s*["']?(?:false|no|none|off|disabled|plaintext)\b|\bhttp://(?!localhost|127\.0\.0\.1)""")
RESTRICTED_ZONE_WORDS = ("cde", "pci", "cardholder", "restricted")


def audit_key(text) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def service_keys(text) -> set[str]:
    """A service name's comparison keys: normalized, also without a trailing -service, -api... and as its last path segment."""
    text = str(text).strip().rstrip("/")
    keys = set()
    for t in {text, text.rsplit("/", 1)[-1]}:
        key = audit_key(t)
        if key:
            keys.add(key)
            keys.update(key[: -len(s)] for s in SERVICE_SUFFIXES if key.endswith(s) and len(key) > len(s))
    return keys


def element_keys(el: dict) -> set[str]:
    texts = [el.get("id", ""), el.get("name", ""), ELEMENT_PREFIX.sub("", audit_key(el.get("id", "")))]
    values = core.attributes_of(el)
    for key in AUDIT_ALIAS_KEYS:
        value = values.get(key)
        texts += [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str)]
    return set().union(*(service_keys(t) for t in texts if t))


def attribute_strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [s for v in value for s in attribute_strings(v)]
    if isinstance(value, dict):
        return [s for v in value.values() for s in attribute_strings(v)]
    return []


def read_small(path: Path) -> str | None:
    try:
        if path.stat().st_size > AUDIT_MAX_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def manifest_service_name(path: Path, text: str) -> str | None:
    """The service a manifest names: package, project or module name, artifactId; a Dockerfile's folder."""
    n = path.name
    try:
        if n == "package.json":
            value = json.loads(text).get("name")
            return value.rsplit("/", 1)[-1] if isinstance(value, str) else None
        if n in ("pyproject.toml", "Cargo.toml"):
            data = tomllib.loads(text)
            value = (data.get("project") or {}).get("name") or ((data.get("tool") or {}).get("poetry") or {}).get("name") or (data.get("package") or {}).get("name")
            return value if isinstance(value, str) else None
        if n == "go.mod":
            m = re.search(r"^module\s+(\S+)", text, re.M)
            parts = m.group(1).rstrip("/").split("/") if m else []
            while parts and re.fullmatch(r"v\d+", parts[-1]):
                parts.pop()
            return parts[-1] if parts else None
        if n == "pom.xml":
            m = re.search(r"<artifactId>\s*([^<\s]+)\s*</artifactId>", re.sub(r"(?s)<parent>.*?</parent>|<dependencies>.*", "", text))
            return m.group(1) if m else None
        if n == "Dockerfile":
            return path.parent.name
    except (ValueError, AttributeError):
        return None
    return None


def compose_services(text: str) -> list[str]:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return []
    services = data.get("services") if isinstance(data, dict) else None
    return [str(k) for k in services] if isinstance(services, dict) else []


def scan_artifact(path: Path, rel: str, kind: str, text: str) -> dict:
    zones = []
    for m in ZONE_DECL.finditer(text):
        value = m.group(1).strip()
        if value and not re.match(r"(?i)(var|local|module|data|each)\.", value) and value not in zones:
            zones.append(value)
    pci = sorted({m.group(1).lower() for m in PCI_WORDS.finditer(text)})
    return {"path": rel, "kind": kind, "refs": sorted(set(AR_REF.findall(text))), "element_refs": sorted({m.group(1).lower() for m in ELEMENT_REF.finditer(text)}),
            "zones": zones, "pci": pci, "unencrypted": bool(UNENCRYPTED.search(text)), "services": []}


def scan_workspace(workspace: Path, skip: set[Path]) -> dict:
    """What the workspace holds: services (from services/* and apps/* folders, service manifests in subfolders and
    compose files), contracts (OpenAPI, AsyncAPI and files under contracts/, openapi/, asyncapi/) and IaC files
    (.tf, .tfvars, compose files, YAML and JSON under infra/, iac/, terraform/, k8s/, deploy/...). Hidden folders,
    virtual environments, dependencies, build output, history/ and views/ are skipped; so is the repository itself."""
    services: dict[str, dict] = {}
    folders: dict[Path, str] = {}  # a service's folder -> its key, so manifests below it merge into it
    artifacts: list[dict] = []
    resolved_workspace = workspace.resolve()

    def relative(path: Path) -> str:
        try:
            return path.resolve().relative_to(resolved_workspace).as_posix()
        except ValueError:
            return path.as_posix()

    def add_service(name: str, path: Path, via: str, folder: Path | None = None) -> str | None:
        key = None
        probe = folder
        while probe is not None and key is None and probe != resolved_workspace and resolved_workspace in probe.parents:
            key, probe = folders.get(probe), probe.parent
        key = key or audit_key(name)
        if not key:
            return None
        entry = services.setdefault(key, {"name": name, "aliases": set(), "paths": [], "via": []})
        entry["aliases"].add(name)
        for field, value in (("paths", relative(path)), ("via", via)):
            if value not in entry[field]:
                entry[field].append(value)
        if folder is not None:
            folders.setdefault(folder, key)
        return key

    for root, dirs, files in os.walk(workspace):
        here = Path(root).resolve()
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in AUDIT_SKIP_DIRS and (here / d).resolve() not in skip)
        parts = set(Path(relative(here)).parts) if here != resolved_workspace else set()
        if here.name in SERVICE_ROOTS and here != resolved_workspace:
            for d in dirs:
                add_service(d, here / d, "folder", here / d)
        for f in sorted(files):
            path = here / f
            rel = relative(path)
            suffix = path.suffix.lower()
            if COMPOSE_FILE.match(f):
                text = read_small(path)
                if text is None:
                    continue
                artifact = scan_artifact(path, rel, "iac", text)
                artifact["services"] = [k for k in (add_service(s, path, "compose") for s in compose_services(text)) if k]
                artifacts.append(artifact)
            elif f in SERVICE_MANIFESTS:
                if here == resolved_workspace:
                    continue  # a workspace root manifest is monorepo tooling, not a service
                text = read_small(path)
                if text is None:
                    continue
                key = add_service(manifest_service_name(path, text) or here.name, path, f, here)
                artifact = scan_artifact(path, rel, "manifest", text)
                artifact["services"] = [key] if key else []
                artifacts.append(artifact)
            elif suffix in IAC_SUFFIXES or (suffix in DATA_SUFFIXES and parts & set(IAC_DIRS)):
                text = read_small(path)
                if text is not None:
                    artifacts.append(scan_artifact(path, rel, "iac", text))
            elif suffix in DATA_SUFFIXES:
                in_contracts = bool(parts & set(CONTRACT_DIRS)) or re.search(r"(?i)openapi|asyncapi|swagger", f)
                text = read_small(path)
                if text is not None and (in_contracts or CONTRACT_SNIFF.search(text[:4096])):
                    artifacts.append(scan_artifact(path, rel, "contract", text))
    return {"services": services, "artifacts": artifacts}


def restricted_zone(zone: str, sensitive_zones: set[str]) -> bool:
    key = audit_key(zone)
    return key in sensitive_zones or any(w in key.split("-") for w in RESTRICTED_ZONE_WORDS)


def audit_finding(severity: str, category: str, message: str, **where) -> dict:
    return core.finding(severity, category, message, category=category, **where)


def sensitive_zone_keys(whole, zones: dict) -> set[str]:
    """The zones holding an element whose sensitivity names cardholder data: restricted whatever they are called."""
    return {audit_key(zones[e][0]) for e, el in whole.elements.items() if e in zones and PCI_WORDS.search(core.sensitivity([el]) or "")}


def audit(model: core.Model, pack: core.RulePack, scan: dict) -> list[dict]:
    """Drift between the model and the workspace: services nothing models, contract and IaC references and zones the
    model does not hold, trust-zone boundaries the artifacts cross or contradict, and Work Packages whose status the
    artifacts contradict. `model` may be scoped to an initiative: names, ids and zones are matched against the whole
    repository (model.full), and only the scoped model's Work Packages are judged."""
    whole = model.full or model
    findings: list[dict] = []
    kind = {e: core.archimate_type(el, pack) for e, el in whole.elements.items()}
    # what the model holds: service keys, references (ids and attribute values) and trust zones
    service_index: dict[str, set[str]] = defaultdict(set)
    for eid, el in whole.elements.items():
        if kind[eid] in SERVICE_TYPES:
            for key in element_keys(el):
                service_index[key].add(eid)
    ref_index: dict[str, str] = {}
    for eid, el in whole.elements.items():
        ref_index.setdefault(eid, eid)
        for value in attribute_strings(el.get("attributes")):
            for ref in AR_REF.findall(value.lower()):
                ref_index.setdefault(ref, eid)
    zones = core.element_zones(whole, pack)
    crossings = core.trust_zone_crossings(whole, pack)
    zone_names = {audit_key(z) for z, _ in zones.values()} | {audit_key(z) for z in crossings["zones"]}
    sensitive_zones = sensitive_zone_keys(whole, zones)
    crossing_of = {}
    for c in crossings["crossings"]:
        crossing_of.setdefault(frozenset((c["source"], c["target"])), c)

    def matched(service: dict) -> set[str]:
        return set().union(*(service_index.get(k, set()) for a in service["aliases"] for k in service_keys(a)))

    service_elements = {}
    for key, service in sorted(scan["services"].items()):
        service_elements[key] = matched(service)
        if not service_elements[key]:
            findings.append(audit_finding("warning", "unmodeled-service", f"service {service['name']!r} ({', '.join(service['via'])}) matches no modeled Application Component or Node",
                                          path=service["paths"][0], service=service["name"]))

    for art in scan["artifacts"]:
        category = {"contract": "contract-drift", "iac": "iac-drift"}.get(art["kind"])
        explicit = set()
        if category:
            for ref in art["refs"]:
                if ref in ref_index:
                    explicit.add(ref_index[ref])
                else:
                    findings.append(audit_finding("warning", category, f"{art['path']} references {ref}, which is no element id or attribute in the model", path=art["path"], ref=ref))
            for ref in art["element_refs"]:
                if ref in whole.elements:
                    explicit.add(ref)
                else:
                    findings.append(audit_finding("warning", category, f"{art['path']} names element {ref!r}, which the model does not hold", path=art["path"], ref=ref))
            for zone in art["zones"]:
                if audit_key(zone) not in zone_names:
                    findings.append(audit_finding("warning", category, f"{art['path']} declares trust zone {zone!r}, which no modeled element sits in"
                                                  + (f" (the model's zones: {', '.join(sorted(crossings['zones']))})" if crossings["zones"] else ""), path=art["path"], zone=zone))
        linked = explicit | set().union(*(service_elements.get(k, set()) for k in art["services"]))
        modeled = {e: zones[e][0] for e in sorted(linked) if e in zones}
        declared = {audit_key(z): z for z in art["zones"]}
        here = set(art["zones"]) | set(modeled.values())
        pci = bool(art["pci"])
        # declared zone against the zone the model places a linked element in
        if declared:
            for eid, zone in modeled.items():
                if audit_key(zone) not in declared:
                    hot = restricted_zone(zone, sensitive_zones) or any(restricted_zone(z, sensitive_zones) for z in art["zones"])
                    findings.append(audit_finding("error" if hot and (pci or restricted_zone(zone, sensitive_zones)) else "warning", "trust-zone-violation",
                                                  f"{art['path']} places {core.name(whole, eid)} in {', '.join(art['zones'])}, but the model places it in {zone}",
                                                  path=art["path"], element=eid, zone=zone))
        # one artifact reaching elements in different zones: the model must hold that crossing
        if art["kind"] != "manifest":
            ids = sorted(e for e in explicit if e in zones)
            for i, a in enumerate(ids):
                for b in ids[i + 1:]:
                    za, zb = zones[a][0], zones[b][0]
                    if audit_key(za) == audit_key(zb):
                        continue
                    hot = restricted_zone(za, sensitive_zones) or restricted_zone(zb, sensitive_zones)
                    crossing = crossing_of.get(frozenset((a, b)))
                    if crossing is None:
                        findings.append(audit_finding("error" if hot and (pci or art["unencrypted"]) else "warning", "trust-zone-violation",
                                                      f"{art['path']} links {core.name(whole, a)} ({za}) and {core.name(whole, b)} ({zb}), but no modeled relationship crosses that boundary",
                                                      path=art["path"], element=a, zone=f"{za} / {zb}"))
                    elif crossing["encryption"] == "no" or (hot and art["unencrypted"]):
                        findings.append(audit_finding("error", "trust-zone-violation",
                                                      f"{art['path']} links {core.name(whole, a)} ({za}) and {core.name(whole, b)} ({zb}) across a boundary the model or the artifact leaves unencrypted",
                                                      path=art["path"], element=a, zone=f"{za} / {zb}"))
        # cardholder data outside a restricted (CDE) zone, or unencrypted at one
        if pci:
            words = ", ".join(art["pci"])
            if not any(restricted_zone(z, sensitive_zones) for z in here):
                findings.append(audit_finding("error" if (art["unencrypted"] or here) else "warning", "trust-zone-violation",
                                              f"{art['path']} carries cardholder data indicators ({words}) " + (f"in {', '.join(sorted(here))}, not a restricted (CDE) zone" if here else "but sits in no restricted (CDE) zone the model or the file names")
                                              + ("; encryption is disabled" if art["unencrypted"] else ""), path=art["path"]))
            elif art["unencrypted"]:
                findings.append(audit_finding("error", "trust-zone-violation", f"{art['path']} carries cardholder data indicators ({words}) at a restricted zone with encryption disabled", path=art["path"]))

    # Work Package status against what the workspace already holds
    evidence: dict[str, list[str]] = defaultdict(list)
    for key, eids in service_elements.items():
        for eid in eids:
            evidence[eid].append(scan["services"][key]["paths"][0])
    for art in scan["artifacts"]:
        for ref in art["refs"] + art["element_refs"]:
            eid = ref_index.get(ref) or (ref if ref in whole.elements else None)
            if eid and art["path"] not in evidence[eid]:
                evidence[eid].append(art["path"])
    for wp in sorted(e for e in model.elements if kind.get(e) == "Work Package"):
        status = core.status_word(core.attributes_of(model.elements[wp]).get("status", ""))
        reached = sorted({e for e, _ in core.realized_by_work_package(whole, pack, wp)})
        if status == "planned":
            built = [e for e in reached if whole.elements[e].get("gap") == "new" and evidence.get(e)]
            seen = sorted({p for e in [wp] + built for p in evidence.get(e, [])})
            if seen:
                what = ", ".join(core.name(whole, e) for e in built) or core.name(whole, wp)
                findings.append(audit_finding("warning", "stale-work-package", f"{core.name(whole, wp)} is planned, but the workspace already implements {what} ({', '.join(seen[:4])})",
                                              path=seen[0], element=wp))
        elif status == "completed":
            for e in reached:
                if whole.elements[e].get("gap") == "eliminated" and evidence.get(e):
                    findings.append(audit_finding("warning", "stale-work-package", f"{core.name(whole, wp)} is completed, but {core.name(whole, e)}, which it eliminates, is still in the workspace ({evidence[e][0]})",
                                                  path=evidence[e][0], element=wp))
    order = {c: i for i, c in enumerate(AUDIT_CATEGORIES)}
    unique = {json.dumps(f, sort_keys=True): f for f in findings}
    return sorted(unique.values(), key=lambda f: (order[f["category"]], f["severity"] != "error", f.get("path", ""), f["message"]))


# ---------------------------------------------------------------- SARIF 2.1.0 ingestion

SARIF_LEVELS = {"error": "error", "warning": "warning", "note": "info", "none": "info"}  # anything else: warning
SARIF_CATEGORIES = {"sarif-restricted-zone": "SARIF findings in restricted zones", "sarif-finding": "SARIF findings"}
SARIF_PATH_KEYS = ("path", "paths", "repo_path", "code_paths")  # element attributes naming the code it owns
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def dig(value, *keys):
    """value[k1][k2]... through dicts (str keys) and lists (int keys), None where a step is missing."""
    for key in keys:
        if isinstance(key, int):
            value = value[key] if isinstance(value, list) and 0 <= key < len(value) else None
        else:
            value = value.get(key) if isinstance(value, dict) else None
    return value


def sarif_path(uri, workspace: Path | None = None) -> str | None:
    """A SARIF artifact URI or an element path attribute as a POSIX path, relative to the workspace when it sits inside
    it: the file:// scheme, percent escapes, backslashes, ./ and empty segments removed."""
    if not isinstance(uri, str) or not uri.strip():
        return None
    text = unquote(uri.strip())
    if text.lower().startswith("file://"):
        text = re.sub(r"^/([A-Za-z]:)", r"\1", text[7:])
    text = text.replace("\\", "/")
    if workspace is not None and (text.startswith("/") or re.match(r"^[A-Za-z]:/", text)):
        try:
            text = Path(text).resolve().relative_to(workspace.resolve()).as_posix()
        except (ValueError, OSError):
            pass
    return "/".join(p for p in text.split("/") if p not in ("", ".")) or None


def load_sarif(paths) -> list[tuple[str, dict]]:
    """Each SARIF file as (path, log). A missing or unreadable file, invalid JSON or a log without a `runs` list is an
    InputError (exit 2), raised before anything is reported."""
    logs = []
    for p in paths:
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8-sig"))
        except OSError as exc:
            raise core.InputError(f"cannot read SARIF file {p}: {exc.strerror or exc}") from exc
        except ValueError as exc:
            raise core.InputError(f"SARIF file {p} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
            raise core.InputError(f"SARIF file {p} holds no `runs` list; expected a SARIF 2.1.0 log")
        logs.append((str(p), data))
    return logs


def sarif_results(logs, workspace: Path | None = None) -> list[dict]:
    """Every unsuppressed result: tool, rule, severity, message and its first physical location. A result whose
    suppressions are all `rejected` still counts; one with any other suppression is skipped."""
    out = []
    for _, log in logs:
        for run in log["runs"]:
            name = dig(run, "tool", "driver", "name")
            tool = name.strip() if isinstance(name, str) and name.strip() else "unknown"
            results = dig(run, "results")
            for res in results if isinstance(results, list) else []:
                if not isinstance(res, dict):
                    continue
                sup = res.get("suppressions")
                if isinstance(sup, list) and sup and not all(dig(s, "status") == "rejected" for s in sup):
                    continue
                loc = dig(res, "locations", 0, "physicalLocation")
                uri = dig(loc, "artifactLocation", "uri")
                index = dig(loc, "artifactLocation", "index")
                if not isinstance(uri, str) and isinstance(index, int):
                    uri = dig(run, "artifacts", index, "location", "uri")
                line = dig(loc, "region", "startLine")
                rule = res.get("ruleId") or dig(res, "rule", "id")
                text = dig(res, "message", "text") or dig(res, "message", "markdown")
                out.append({"tool": tool, "rule_id": rule if isinstance(rule, str) and rule else "unknown",
                            "severity": SARIF_LEVELS.get(res.get("level"), "warning"),
                            "message": " ".join(text.split()) if isinstance(text, str) else "",
                            "file": sarif_path(uri, workspace),
                            "line": line if isinstance(line, int) and not isinstance(line, bool) and line > 0 else None})
    return out


def sarif_element_index(whole, pack) -> tuple[list[tuple[str, str]], dict[str, set[str]], dict[str, str]]:
    """Explicit code path prefixes (attributes path, paths, repo_path, code_paths), comparison keys and type per element."""
    prefixes, keys = [], defaultdict(set)
    for eid, el in whole.elements.items():
        values = core.attributes_of(el)
        prefixes += [(p, eid) for k in SARIF_PATH_KEYS for p in map(sarif_path, attribute_strings(values.get(k))) if p]
        for key in element_keys(el):
            keys[key].add(eid)
    return prefixes, keys, {e: core.archimate_type(el, pack) for e, el in whole.elements.items()}


def sarif_element(file: str | None, prefixes, keys, kind) -> str | None:
    """The element owning a file: the longest explicit path prefix it sits under, else the longest key a folder or file
    name matches (a deployable service type first, then the deeper segment), ties broken by element id."""
    if not file:
        return None
    hits = sorted((-len(p), eid) for p, eid in prefixes if file == p or file.startswith(p + "/"))
    if hits:
        return hits[0][1]
    *folders, leaf = file.split("/")
    segments = folders + [leaf.rsplit(".", 1)[0] if "." in leaf[1:] else leaf]
    ranks = [(-len(key), kind.get(eid) not in SERVICE_TYPES, -depth, eid)
             for depth, seg in enumerate(segments) for key in service_keys(seg) for eid in keys.get(key, ())]
    return min(ranks)[-1] if ranks else None


def sarif_findings(model, pack, logs, workspace: Path | None = None) -> list[dict]:
    """SARIF results as audit findings, each mapped to the element owning its file (None when no element does) and
    that element's trust zone: `sarif-restricted-zone` in a restricted (CDE) zone, `sarif-finding` otherwise. Names
    and zones are matched against the whole repository. Sorted by severity, file, line, rule and tool."""
    whole = model.full or model
    zones = core.element_zones(whole, pack)
    sensitive = sensitive_zone_keys(whole, zones)
    prefixes, keys, kind = sarif_element_index(whole, pack)
    found = {}
    for r in sarif_results(logs, workspace):
        eid = sarif_element(r["file"], prefixes, keys, kind)
        zone = zones[eid][0] if eid in zones else None
        hot = bool(zone) and restricted_zone(zone, sensitive)
        where = f"{r['file']}:{r['line']}" if r["file"] and r["line"] else (r["file"] or "no location")
        text = f"{r['tool']} {r['rule_id']} at {where}: {r['message'] or '(no message)'}; "
        text += (f"in {core.name(whole, eid)}" + (f" ({zone}{', a restricted zone' if hot else ''})" if zone else "")) if eid else "maps to no modeled element"
        f = audit_finding(r["severity"], "sarif-restricted-zone" if hot else "sarif-finding", text, path=r["file"], tool=r["tool"],
                          rule_id=r["rule_id"], file=r["file"], line=r["line"], trust_zone=zone, restricted_zone=hot)
        f["element"] = eid
        found.setdefault(json.dumps(f, sort_keys=True), f)
    return sorted(found.values(), key=lambda f: (SEVERITY_ORDER[f["severity"]], f.get("file") or "", f.get("line") or 0, f["rule_id"], f["tool"], f["message"]))


def sarif_summary(logs, found: list[dict]) -> dict:
    sarif = [f for f in found if f["category"] in SARIF_CATEGORIES]
    mapped = sum(1 for f in sarif if f["element"])
    return {"files": len(logs), "findings": len(sarif), "mapped": mapped, "unmapped": len(sarif) - mapped,
            "restricted_zone_hits": sum(1 for f in sarif if f["restricted_zone"])}


def sarif_report_lines(result: dict, md: bool) -> tuple[list[str], list[str]]:
    """The SARIF line for a report's header and its SARIF section (empty without --sarif or SARIF findings)."""
    s = result.get("sarif")
    if s is None:
        return [], []
    head = [f"{'- ' if md else ''}SARIF: {s['files']} files, {s['findings']} findings ({s['mapped']} mapped, {s['unmapped']} unmapped, "
            f"{s['restricted_zone_hits']} in restricted zones)"]
    items = [f for f in result["findings"] if f["category"] in SARIF_CATEGORIES]
    if not items:
        return head, []
    if not md:
        return head, ["", f"SARIF findings ({len(items)}):"] + [f"  [{f['severity']}] {f['message']}" for f in items]
    rows = ["", f"## SARIF findings ({len(items)})", "", "| Severity | Tool | Rule | File | Element | Trust zone | Finding |", "|---|---|---|---|---|---|---|"]
    for f in items:
        where = f"`{f['file']}{':' + str(f['line']) if f.get('line') else ''}`" if f.get("file") else ""
        rows.append(f"| {f['severity']}{' (restricted zone)' if f['restricted_zone'] else ''} | {core.cell_text(f['tool'])} | {core.cell_text(f['rule_id'])} "
                    f"| {where} | {f['element'] or ''} | {core.cell_text(f.get('trust_zone', ''))} | {core.cell_text(f['message'])} |")
    return head, rows


def audit_markdown(result: dict) -> str:
    c = result["counts"]
    lines = ["# Architecture drift audit", "", core.GENERATED_NOTE.format(command="audit"), "",
             f"- Repository: `{result['repository']}`", f"- Workspace: `{result['workspace']}`"]
    if result.get("initiative"):
        lines.append(f"- Initiative: {core.initiative_label(result['initiative'])}")
    head, section = sarif_report_lines(result, md=True)
    lines += [f"- Scanned: {c['services']} services, {c['contracts']} contracts, {c['iac_files']} IaC files, {c['manifests']} service manifests",
              f"- Findings: {c['findings']} ({c['error']} errors, {c['warning']} warnings)", *head, ""]
    if not result["findings"]:
        return "\n".join(lines + ["No drift found: the workspace matches the model.", ""])
    lines += ["## Summary", "", "| Category | Errors | Warnings | Total |", "|---|---|---|---|"]
    lines += [f"| {s['title']} | {s['error']} | {s['warning']} | {s['count']} |" for s in result["summary"]]
    for s in result["summary"]:
        items = [f for f in result["findings"] if f["category"] == s["category"]]
        if not items:
            continue
        lines += ["", f"## {s['title']} ({len(items)})", "", "| Severity | Path | Element | Finding |", "|---|---|---|---|"]
        lines += [f"| {f['severity']} | `{f.get('path', '')}` | {f.get('element', '')} | {core.cell_text(f['message'])} |" for f in items]
    return "\n".join(lines + section) + "\n"


def audit_text(result: dict) -> str:
    c = result["counts"]
    lines = [f"Architecture drift audit: {result['repository']}", f"Workspace: {result['workspace']}"]
    if result.get("initiative"):
        lines.append(f"Initiative: {core.initiative_label(result['initiative'])}")
    head, section = sarif_report_lines(result, md=False)
    lines += [f"Scanned: {c['services']} services, {c['contracts']} contracts, {c['iac_files']} IaC files, {c['manifests']} service manifests",
              f"Findings: {c['findings']} ({c['error']} errors, {c['warning']} warnings)", *head]
    if not result["findings"]:
        return "\n".join(lines + ["", "No drift found: the workspace matches the model."]) + "\n"
    for s in result["summary"]:
        items = [f for f in result["findings"] if f["category"] == s["category"]]
        if items:
            lines += ["", f"{s['title']} ({len(items)}):"]
            lines += [f"  [{f['severity']}] {f['message']}" for f in items]
    return "\n".join(lines + section) + "\n"


def run_audit(args) -> int:
    repository = Path(args.repository)
    if not repository.is_dir():
        raise core.InputError(f"no repository folder at {repository}")
    workspace = Path(args.workspace) if args.workspace else repository.resolve().parent
    if not workspace.is_dir():
        raise core.InputError(f"no workspace folder at {workspace}")
    logs = load_sarif(args.sarif) if getattr(args, "sarif", None) else None
    pack, model, findings = core.scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before an audit", "findings": errors}, indent=2))
        return 1
    scan = scan_workspace(workspace, {repository.resolve()})
    found = audit(model, pack, scan)
    if logs is not None:
        found = found + sarif_findings(model, pack, logs, workspace)
    kinds = Counter(a["kind"] for a in scan["artifacts"])
    summary = [{"category": cat, "title": title, "count": sum(1 for f in found if f["category"] == cat),
                **{s: sum(1 for f in found if f["category"] == cat and f["severity"] == s) for s in ("error", "warning")}} for cat, title in AUDIT_CATEGORIES.items()]
    counts = {"findings": len(found), **{s: sum(1 for f in found if f["severity"] == s) for s in ("error", "warning", "info")},
              **{s["category"]: s["count"] for s in summary}, "services": len(scan["services"]), "contracts": kinds["contract"],
              "iac_files": kinds["iac"], "manifests": kinds["manifest"], "work_packages": sum(1 for el in model.elements.values() if core.archimate_type(el, pack) == "Work Package")}
    result = {"ok": counts["error"] == 0, "repository": str(model.repository), "workspace": str(workspace),
              **({"initiative": model.initiative} if model.initiative else {}), "counts": counts, "summary": summary,
              **({"sarif": sarif_summary(logs, found)} if logs is not None else {}), "findings": found}
    code = 0 if result["ok"] else 1
    text = {"json": lambda r: json.dumps(r, indent=2, default=str) + "\n", "text": audit_text, "md": audit_markdown}[args.format](result)
    if not args.out:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        sys.stdout.write(text)
        return code
    try:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise core.InputError(f"cannot write {args.out}: {exc}") from exc
    print(json.dumps({"ok": result["ok"], "format": args.format, "out": args.out, "counts": counts, **({"sarif": result["sarif"]} if "sarif" in result else {})}, indent=2))
    return code

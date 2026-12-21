#!/usr/bin/env python3
"""aea_impact: impact analysis for the aea architecture model (v2.3; one direction contract since v2.6).

Direction contract (v2.6). Every impact walk here reads a relationship by dependency, not by the way its arrow is
drawn: `dependency_ends(rel)` names its provider end and its dependent end from `IMPACT_PROVIDER_END`, and a change to
the provider reaches the dependent. `downstream` is what depends on a target (what a change to it can affect);
`upstream` is what the target depends on. Serving, realization, assignment, triggering, flow, influence and association
run provider = source; access, composition, aggregation and specialization run provider = target (the accessor, the
whole and the specialized element lean on the data, the part and the general element). Unlisted types count as
provider = source. `impact`, `decision-pack`, `preflight` and `explore` share this one rule
(`IMPACT_DIRECTION_SEMANTICS`, "dependency").

Two analyses live here, both pure (they read what they are given and return new, sorted data; they never print, exit,
write or mutate their input):

- `impact_analysis(model, pack, eid, depth)`, the v1.4 single-element analysis behind `aea_model.py impact <id>`: what a
  change to one element touches upstream (what it depends on) and downstream (what depends on it), as two separate
  walks, summarized by operating model category. Moved here from aea_model.py unchanged, with its text and Markdown
  formatters.
- `analyze_impact(model, target_ids, ...)`, the v2.3 multi-hop typed-graph analysis behind `impact --target`. It walks
  the relationships by the direction contract (downstream: provider to dependent; upstream: dependent to provider; or
  both, where each hop may go either way) up to `max_depth` hops from one or more targets, and sorts every element it
  reaches into a confidence bucket:

    direct     reached in one hop over a strong structural or behavioural relationship (STRONG_RELATIONSHIPS)
    indirect   reached in 2..max_depth hops with every hop strong
    potential  reached over at least one weak, associative hop (association, influence, or any type not listed as
               strong), or only by sharing a process or ADR with a target
    unknown    a dangling relationship end met on the way, or a target id the model does not hold

  The best bucket wins (direct, indirect, potential, unknown), then the fewest hops, then the path that sorts first.
  Each record carries `unverified: true` when the element, or a relationship on its path, says `evidence: unknown`
  (or an end is dangling). Since v2.6 it also carries an evidence summary that never changes its bucket:
  `evidence_status`, the weakest of verified < inferred < assumed < missing < unknown across the element and every
  relationship on its path (`missing`: no `evidence` field); `evidence_flags`, every non-verified status seen plus
  `stale` (evidence_as_of older than manifest `max_evidence_age_days`, read through aea_evidence); and
  `element_evidence` and `path_evidence` with the detail. The analysis also reports the processes and ADRs that reference a target or impacted element, the traversed edges
  that cross between two declared trust zones, and the data lineage it touches: data objects and artifacts, and any
  element marked `pii: true` or classified confidential or restricted. `trust_zone` (or `zone`), `data_classification`
  and `pii` are optional and read at the top level of an element or under its `attributes`; absent, nothing changes.

`core` is the aea_model namespace (its helper functions and constants), bound once by `bind` so this module never
imports aea_model. aea_evidence (a leaf that never imports this module) is reached through `_sibling`. The v2.3
analysis also works on a plain mapping ({elements, relationships, processes, adrs, optional manifest}) with no binding.
Standard library only.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from collections import defaultdict, deque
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
    """Hands this module the aea_model helpers it uses: its globals() (read live) or any namespace object."""
    global core
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace


def _sibling(name: str):
    """A sibling module (aea_evidence): from the bound namespace, else already loaded, else loaded from beside this file
    under its own name, as aea_model loads it."""
    if core is not None:
        module = getattr(core, name, None)
        if module is not None:
            return module
    path = str(Path(__file__).resolve().parent / f"{name}.py")
    if name in sys.modules and getattr(sys.modules[name], "__file__", None) == path:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- the direction contract (shared by every walk)

# The one relationship-direction table. For each type, the end the other end depends on (its provider): a change to
# the provider end reaches the dependent end, so `downstream` runs provider -> dependent and `upstream` dependent ->
# provider. Serving, realization, assignment, triggering, flow, influence and association have the provider at the
# source; access, composition, aggregation and specialization at the target (the accessor, the whole and the
# specialized element depend on the data, the part and the general element). A type not listed counts as source.
IMPACT_PROVIDER_END = {"serving": "source", "realization": "source", "assignment": "source", "triggering": "source", "flow": "source",
                       "influence": "source", "association": "source", "access": "target", "composition": "target",
                       "aggregation": "target", "specialization": "target"}
IMPACT_DIRECTION_SEMANTICS = "dependency"  # reported by analyze_impact as `direction_semantics`


def dependency_ends(rel: dict) -> tuple:
    """(provider id, dependent id) of a relationship, by `IMPACT_PROVIDER_END`: the only reader of that table."""
    s, t = rel.get("source"), rel.get("target")
    return (s, t) if IMPACT_PROVIDER_END.get(rel.get("type"), "source") == "source" else (t, s)


# ---------------------------------------------------------------- v1.4 single-element impact (moved from aea_model.py)

IMPACT_CATEGORIES = (
    ("capabilities", "Capabilities", ("Capability",)),
    ("value-streams-and-services", "Value streams and services", ("Value Stream", "Business Service", "Product")),
    ("processes", "Processes and functions", ("Business Process", "Business Function", "Business Event", "Business Interaction")),
    ("channels", "Channels", ("Business Interface", "Application Interface", "Technology Interface")),
    ("applications", "Applications", ("Application Component", "Application Service", "Application Function", "Application Process")),
    ("data", "Data objects", ("Data Object", "Business Object", "Contract")),
    ("technology", "Technology nodes and trust zones",
     ("Node", "Device", "System Software", "Technology Service", "Technology Function", "Communication Network", "Path", "Artifact", "Location")),
    ("work-packages", "Work packages and deliverables", ("Work Package", "Deliverable")),
    ("plateaus", "Transition plateaus", ("Plateau",)),
    ("other", "Other elements", ()),
)
IMPACT_FORMATS = ("json", "text", "md")
# Reported when reached but not walked through: the people an element serves or who carry out work, and states of the
# architecture. Walking on through them reaches everything else they own, are served by or hold, which a change to the
# element does not touch.
IMPACT_TERMINAL_TYPES = {"Business Actor", "Business Role", "Stakeholder", "Plateau"}


def impact_category(model, pack, eid: str) -> str:
    kind = core.archimate_type(model.elements[eid], pack)
    return next((key for key, _, kinds in IMPACT_CATEGORIES if kind in kinds), "other")


def impact_graph(model) -> dict[str, dict[str, list]]:
    """For each element, its one-step providers (`upstream`) and dependents (`downstream`), as (other id, relationship)
    pairs in a stable order. Relationships with an end the model lacks, and self-loops, are skipped."""
    graph = {d: defaultdict(list) for d in ("upstream", "downstream")}
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if s not in model.elements or t not in model.elements or s == t:
            continue
        provider, dependent = dependency_ends(rel)
        graph["downstream"][provider].append((dependent, rel))
        graph["upstream"][dependent].append((provider, rel))
    for direction in graph.values():
        for pairs in direction.values():
            pairs.sort(key=lambda pair: (core.name(model, pair[0]), pair[0], pair[1].get("type") or "", pair[1].get("label") or ""))
    return graph


def impact_walk(model, pack, start: str, edges: dict, depth: int | None) -> list[dict]:
    """Breadth-first from `start` along `edges`, up to `depth` steps (None: no limit). Each element reached once, at its
    shortest distance, with the path of relationships (as written in the model) that first reached it. Actors, roles,
    stakeholders and Plateaus are reported but not walked through (`IMPACT_TERMINAL_TYPES`)."""
    paths, queue, found = {start: []}, deque([(start, 0)]), []
    while queue:
        node, distance = queue.popleft()
        if depth is not None and distance >= depth:
            continue
        for other, rel in edges.get(node, []):
            if other in paths:
                continue
            step = {"source": rel["source"], "type": rel["type"], "target": rel["target"], **({"label": rel["label"]} if rel.get("label") else {})}
            paths[other] = paths[node] + [step]
            el = model.elements[other]
            found.append({"id": other, "name": core.name(model, other), "type": el["type"], "category": impact_category(model, pack, other),
                          "distance": distance + 1, **({"gap": el["gap"]} if el.get("gap") else {}), "path": paths[other]})
            if core.archimate_type(el, pack) not in IMPACT_TERMINAL_TYPES:
                queue.append((other, distance + 1))
    return found


def impact_analysis(model, pack, eid: str, depth: int | None = None) -> dict:
    """What a change to `eid` touches: the elements it depends on (upstream) and those that depend on it (downstream),
    transitively up to `depth` steps, summarized by operating model category, with the trust zones and channel tags of
    everything affected and the Plateaus the affected Work Packages complete towards. Read from the model as it is:
    relationship types and directions, `trust_zone` or `zone` attributes and optional `channel` or `channels` tags."""
    el = model.elements[eid]
    graph = impact_graph(model)
    upstream = impact_walk(model, pack, eid, graph["upstream"], depth)
    downstream = impact_walk(model, pack, eid, graph["downstream"], depth)
    reached: dict[str, dict] = {}
    for direction, items in (("upstream", upstream), ("downstream", downstream)):
        for item in items:
            entry = reached.setdefault(item["id"], {"id": item["id"], "name": item["name"], "type": item["type"], "directions": [], "distance": item["distance"]})
            entry["directions"].append(direction)
            entry["distance"] = min(entry["distance"], item["distance"])
    work_packages = [e for e in [eid, *reached] if core.of_type(model, pack, e, "Work Package")]
    roadmap = {}
    if work_packages:
        placed = core.work_package_plateaus(model, pack, core.plateau_sequence(model, pack))
        for wp in work_packages:
            plateau = placed.get(wp)
            if plateau and plateau != eid and plateau not in reached:
                roadmap.setdefault(plateau, []).append(wp)
    summary = []
    for key, title, _ in IMPACT_CATEGORIES:
        rows = [{"id": r["id"], "name": r["name"], "type": r["type"],
                 "direction": "both" if len(r["directions"]) == 2 else r["directions"][0], "distance": r["distance"]}
                for r in reached.values() if impact_category(model, pack, r["id"]) == key]
        if key == "plateaus":
            rows += [{"id": p, "name": core.name(model, p), "type": model.elements[p]["type"], "direction": "roadmap", "work_packages": wps}
                     for p, wps in roadmap.items()]
        rows.sort(key=lambda r: (r.get("distance", float("inf")), r["name"], r["id"]))
        summary.append({"key": key, "title": title, "count": len(rows), "elements": rows})
    affected = [eid, *reached]
    zones, channels = defaultdict(list), defaultdict(list)
    for e in affected:
        if core.trust_zone_of(model.elements[e]):
            zones[core.trust_zone_of(model.elements[e])].append(e)
        for tag in core.channel_tags(model.elements[e]):
            channels[tag].append(e)
    element = {"id": eid, "name": core.name(model, eid), "type": el["type"], "archimate": core.archimate_type(el, pack), "layer": el.get("_layer"),
               "category": impact_category(model, pack, eid), **({"gap": el["gap"]} if el.get("gap") else {})}
    return {"element": element, "depth": depth,
            "counts": {"upstream": len(upstream), "downstream": len(downstream), "affected": len(reached) + len(roadmap)},
            "summary": summary, "trust_zones": {z: zones[z] for z in sorted(zones)}, "channels": {c: channels[c] for c in sorted(channels)},
            "upstream": upstream, "downstream": downstream}


def impact_path_text(path: list[dict]) -> str:
    return "; ".join(f"{s['source']} -{s['type']}{'(' + s['label'] + ')' if s.get('label') else ''}-> {s['target']}" for s in path)


def impact_markdown(result: dict) -> str:
    el, cell_text = result["element"], core.cell_text
    lines = [f"# Impact of {cell_text(el['name'])} (`{el['id']}`)", "", "_Generated by `aea_model.py impact` from `model/*.yaml`. Edit the YAML, not this file._", ""]
    if result.get("initiative"):
        lines += [core.initiative_stamp(result["initiative"]), ""]
    lines += [f"- Element: {el['type']}" + (f", gap `{el['gap']}`" if el.get("gap") else "") + f", in `model/{el['layer']}.yaml`",
              f"- Depth: {result['depth'] if result['depth'] is not None else 'unlimited'}",
              f"- Upstream (what it depends on): {result['counts']['upstream']}; downstream (what depends on it): {result['counts']['downstream']}; "
              f"affected in all: {result['counts']['affected']}", "", "## Summary", "", "| Category | Upstream | Downstream |", "|---|---|---|"]
    for cat in result["summary"]:
        if not cat["count"]:
            continue
        side = lambda wanted: ", ".join(f"{cell_text(r['name'])} `{r['id']}`" for r in cat["elements"] if r["direction"] in wanted) or "—"
        lines.append(f"| {cat['title']} | {side(('upstream', 'both'))} | {side(('downstream', 'both', 'roadmap'))} |")
    if result["trust_zones"]:
        lines += ["", "## Trust zones", ""] + [f"- {cell_text(z)}: {', '.join(f'`{e}`' for e in ids)}" for z, ids in result["trust_zones"].items()]
    if result["channels"]:
        lines += ["", "## Channels", ""] + [f"- {cell_text(c)}: {', '.join(f'`{e}`' for e in ids)}" for c, ids in result["channels"].items()]
    roadmap = [r for cat in result["summary"] for r in cat["elements"] if r["direction"] == "roadmap"]
    if roadmap:
        lines += ["", "## Plateaus the affected work packages complete towards", ""]
        lines += [f"- {cell_text(r['name'])} `{r['id']}`: {', '.join(f'`{w}`' for w in r['work_packages'])}" for r in roadmap]
    for key, title in (("upstream", "Upstream: what it depends on"), ("downstream", "Downstream: what depends on it")):
        lines += ["", f"## {title}", ""]
        if not result[key]:
            lines.append("None.")
            continue
        lines += ["| Distance | Element | Type | Path |", "|---|---|---|---|"]
        lines += [f"| {i['distance']} | {cell_text(i['name'])} `{i['id']}` | {i['type']} | {cell_text(impact_path_text(i['path']))} |" for i in result[key]]
    return "\n".join(lines) + "\n"


def impact_text(result: dict) -> str:
    el = result["element"]
    lines = [f"Impact of {el['name']} ({el['id']}), {el['type']}" + (f", gap {el['gap']}" if el.get("gap") else "")]
    if result.get("initiative"):
        lines.append(f"Initiative scope: {result['initiative']['id']}")
    lines.append(f"Depth: {result['depth'] if result['depth'] is not None else 'unlimited'}; upstream {result['counts']['upstream']}, "
                 f"downstream {result['counts']['downstream']}, affected {result['counts']['affected']}")
    for cat in result["summary"]:
        if cat["count"]:
            lines += ["", f"{cat['title']} ({cat['count']}):"] + [f"  [{r['direction']}] {r['id']}  {r['name']}" for r in cat["elements"]]
    for label, field in (("Trust zones", "trust_zones"), ("Channels", "channels")):
        if result[field]:
            lines += ["", f"{label}:"] + [f"  {k}: {', '.join(ids)}" for k, ids in result[field].items()]
    for key in ("upstream", "downstream"):
        lines += ["", f"{key.capitalize()} paths:"] + ([f"  {i['distance']}  {i['id']}: {impact_path_text(i['path'])}" for i in result[key]] or ["  none"])
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- v2.3 multi-hop typed-graph impact

STRONG_RELATIONSHIPS = ("serving", "realization", "composition", "aggregation", "assignment", "flow", "triggering", "access",
                        "specialization")
WEAK_RELATIONSHIPS = ("association", "influence")  # and any relationship type not in STRONG_RELATIONSHIPS
IMPACT_CLASSIFICATIONS = ("direct", "indirect", "potential", "unknown")  # best first
IMPACT_DIRECTIONS = ("both", "downstream", "upstream")
DEFAULT_MAX_DEPTH = 3
SENSITIVE_CLASSIFICATIONS = ("confidential", "restricted")
# Element types that hold data, compared case- and separator-insensitively (`Data Object`, `data_object`, ...): the
# ArchiMate® Data Object and Artifact, and the TOGAF® data entities the shipped rule pack writes as Data Objects.
DATA_TYPES = ("data_object", "artifact", "data_entity", "logical_data_component", "physical_data_component")
# Active structure that runs somewhere and so belongs in a trust zone (v2.6 assessment integrity), compared as DATA_TYPES.
ZONE_TYPES = ("application_component", "logical_application_component", "physical_application_component",
              "application_interface", "application_collaboration", "node", "device", "system_software",
              "technology_interface", "communication_network", "logical_technology_component", "physical_technology_component")
PROCESS_LINKS = ("capabilities", "applications", "data_objects")
ADR_LINKS = ("governs", "affects", "principles", "conflicts_with")
_DIGITS = re.compile(r"(\d+)")
_SEPARATORS = re.compile(r"[\s\-]+")


def natural_key(value) -> tuple:
    """A sort key that orders embedded numbers by value (PR2 before PR10, ADR2 before ADR10), case-insensitively."""
    text = "" if value is None else str(value)
    parts = tuple((0, int(p), "") if p.isdigit() else (1, 0, p.casefold()) for p in _DIGITS.split(text) if p)
    return (parts, text)


def _source_of(model):
    """Where processes and ADRs are read from: a scoped copy's `full` model, else the model itself."""
    return model if isinstance(model, dict) else (getattr(model, "full", None) or model)


def _field(model, key, source=None):
    holder = source if source is not None else model
    return holder.get(key) if isinstance(holder, dict) else getattr(holder, key, None)


def _elements(model) -> dict:
    items = _field(model, "elements")
    if isinstance(items, dict):
        return items
    if isinstance(items, list):
        return {e["id"]: e for e in items if isinstance(e, dict) and isinstance(e.get("id"), str)}
    return {}


def _records(model, key) -> list:
    items = _field(model, key, _source_of(model))
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def _ids(value) -> list[str]:
    if isinstance(value, str):
        value = [value]
    return [v for v in value if isinstance(v, str) and v.strip()] if isinstance(value, list) else []


def element_property(element: dict, key: str):
    """An optional property, at the top level of an element or under its `attributes` (top level wins); None when absent."""
    if not isinstance(element, dict):
        return None
    if element.get(key) not in (None, ""):
        return element[key]
    attributes = element.get("attributes") if isinstance(element.get("attributes"), dict) else {}
    return attributes.get(key) if attributes.get(key) not in (None, "") else None


def trust_zone(element: dict) -> str | None:
    """The element's `trust_zone` (or `zone`) as text; None when it declares none."""
    zone = next((v for v in (element_property(element, k) for k in ("trust_zone", "zone")) if v is not None), None)
    return str(zone).strip() or None if zone is not None else None


def data_classification(element: dict) -> str | None:
    value = element_property(element, "data_classification")
    return str(value).strip().lower() or None if value is not None else None


def is_pii(element: dict) -> bool:
    value = element_property(element, "pii")
    return value is True or (isinstance(value, str) and value.strip().lower() in ("true", "yes"))


def _type_kinds(element: dict, pack=None) -> set[str]:
    """The element's `type`, and its ArchiMate® mapping when a pack is bound, normalized (lower case, `_` separators)."""
    kinds = [element.get("type")]
    if pack is not None and core is not None and hasattr(core, "archimate_type"):
        kinds.append(core.archimate_type(element, pack))
    return {_SEPARATORS.sub("_", k.strip().lower()) for k in kinds if isinstance(k, str)}


def _is_data_type(element: dict, pack=None) -> bool:
    return bool(_type_kinds(element, pack) & set(DATA_TYPES))


def is_data_candidate(element: dict, pack=None) -> bool:
    """Whether an element holds data for assessment purposes: a DATA_TYPES type, or `pii` / `data_classification` stated."""
    return isinstance(element, dict) and (_is_data_type(element, pack) or element_property(element, "pii") is not None
                                          or element_property(element, "data_classification") is not None)


def is_zone_candidate(element: dict, pack=None) -> bool:
    """Whether an element is active structure that belongs in a trust zone: its type (or ArchiMate® mapping) is in
    ZONE_TYPES. An application that also states `pii` or `data_classification` is both a zone and a data candidate."""
    return isinstance(element, dict) and bool(_type_kinds(element, pack) & set(ZONE_TYPES))


def _unverified(item) -> bool:
    return isinstance(item, dict) and item.get("evidence") == "unknown"


# ---------------------------------------------------------------- trust zones inherited from hosting (v3.1.4)

# The placement edges aea_portfolio.element_zones reads, by normalized kind (DATA_TYPES style, ArchiMate® and the
# TOGAF® names the shipped rule pack maps onto them): an element with no `trust_zone` of its own takes the zone of what
# hosts it. Tier 1 is hosting and composition; tier 2, a serving Technology Service, applies only to what tier 1 left.
_INFRA_KINDS = frozenset(("node", "device", "system_software", "physical_technology_component", "logical_technology_component"))
_HOSTING_KINDS = _INFRA_KINDS | {"artifact", "technology_function"}
_APP_KINDS = frozenset(("application_component", "physical_application_component", "logical_application_component"))
_APP_PART_KINDS = frozenset(("application_interface", "application_service", "application_function", "application_process",
                             "application_event", "data_object", "data_entity", "logical_data_component", "physical_data_component",
                             "information_system_service"))
_REALIZED_BY_HOST = _APP_KINDS | {"technology_service", "data_object", "technology_interface", "physical_data_component"}


def _placement(rel: dict, kinds: dict) -> int | None:
    """The tier of a placement edge (source hosts target), or None."""
    s, t, typ = rel.get("source"), rel.get("target"), rel.get("type")
    ks, kt = kinds.get(s), kinds.get(t)
    if ks is None or kt is None or s == t:
        return None
    if typ in ("composition", "aggregation") and ks & _INFRA_KINDS and kt & _INFRA_KINDS:
        return 1
    if typ == "assignment" and ks & _INFRA_KINDS and kt & {"artifact", "technology_function", "system_software"}:
        return 1
    if typ == "realization" and ks & _HOSTING_KINDS and kt & _REALIZED_BY_HOST:
        return 1
    if typ == "realization" and ks & _APP_KINDS and kt & _APP_KINDS:
        return 1
    if typ in ("composition", "aggregation", "assignment", "realization") and ks & _APP_KINDS and kt & _APP_PART_KINDS:
        return 1
    if typ == "realization" and ks & {"application_function", "application_process"} and kt & {"application_service"}:
        return 1
    if typ in ("composition", "aggregation") and ks & {"data_object"} and kt & {"data_object"}:
        return 1
    if typ == "serving" and ks & {"technology_service"} and kt & _APP_KINDS:
        return 2
    return None


def inherited_trust_zones(model, pack=None) -> dict[str, dict]:
    """{id: {zone, via}} for each element that declares no `trust_zone` (or `zone`) of its own but sits on one it can
    inherit deterministically: carried along placement edges (`_placement`) from what hosts it, as aea_portfolio's
    `element_zones` reads them, hosting and composition first to a fixed point, then a serving Technology Service. An
    element reached by two different zones in the same pass is ambiguous and inherits nothing. Pure; naturally sorted."""
    elements = _elements(model)
    relationships = _field(model, "relationships")
    relationships = [r for r in relationships if isinstance(r, dict)] if isinstance(relationships, list) else []
    kinds = {eid: _type_kinds(el, pack) for eid, el in elements.items() if isinstance(el, dict)}
    zones = {eid: (z, None) for eid, el in elements.items() if isinstance(el, dict) and (z := trust_zone(el))}
    ambiguous: set[str] = set()
    edges = sorted({(r["source"], r["target"], tier) for r in relationships if (tier := _placement(r, kinds))},
                   key=lambda e: (natural_key(e[0]), natural_key(e[1]), e[2]))

    def spread(tier: int) -> bool:
        found = defaultdict(dict)
        for s, t, k in edges:
            if k == tier and s in zones and t not in zones and t not in ambiguous:
                found[t].setdefault(zones[s][0], s)
        for eid, options in found.items():
            if len(options) == 1:
                (zone, via), = options.items()
                zones[eid] = (zone, via)
            else:
                ambiguous.add(eid)
        return any(len(o) == 1 for o in found.values())

    while True:
        while spread(1):
            pass
        if not spread(2):
            break
    return {eid: {"zone": z, "via": via} for eid, (z, via) in sorted(zones.items(), key=lambda i: natural_key(i[0])) if via is not None}


def effective_trust_zone(element: dict, inherited: dict | None = None, eid: str | None = None) -> str | None:
    """The element's own trust zone, else the one it inherits from its host (`inherited_trust_zones`), else None."""
    own = trust_zone(element) if isinstance(element, dict) else None
    if own is not None or not inherited:
        return own
    key = eid if eid is not None else (element.get("id") if isinstance(element, dict) else None)
    found = inherited.get(key)
    return found["zone"] if found else None


# ---------------------------------------------------------------- evidence on impact rows (v2.6), orthogonal to buckets

# Strongest first: the weakest status met across a row's element and path is its `evidence_status`. `missing` is an
# item with no `evidence` field; a value outside verified, inferred, assumed and unknown counts as unknown.
EVIDENCE_STATUSES = ("verified", "inferred", "assumed", "missing", "unknown")
STALE_FLAG = "stale"


def evidence_status_of(item) -> str:
    """The evidence status of one element or relationship (see EVIDENCE_STATUSES); `unknown` for anything not a mapping."""
    if not isinstance(item, dict):
        return "unknown"
    value = item.get("evidence")
    if value is None:
        return "missing"
    return value if value in EVIDENCE_STATUSES and value != "missing" else "unknown"


def _evidence_of(item: dict, today, max_age: int) -> dict:
    """{status, stale, as_of} of one element or relationship; staleness is aea_evidence's rule, read, never redefined."""
    ev = _sibling("aea_evidence")
    when = ev.parse_iso_date(item.get("evidence_as_of"))
    return {"status": evidence_status_of(item), "stale": bool(ev.is_stale(item, today, max_age)),
            "as_of": when.isoformat() if when is not None else None}


def _row_evidence(element, rels, today, max_age: int) -> dict:
    """The four evidence fields of an impact row: `element` is the reached element (None when dangling or unknown) and
    `rels` the relationship behind each path step (None for a process or ADR cross-reference step)."""
    element_evidence = _evidence_of(element, today, max_age) if isinstance(element, dict) else None
    path_evidence = []
    for rel in rels:
        if isinstance(rel, dict):
            found = _evidence_of(rel, today, max_age)
            path_evidence.append({"status": found["status"], "stale": found["stale"]})
        else:
            path_evidence.append({"status": None, "stale": False})
    statuses = ["unknown" if element_evidence is None else element_evidence["status"]]
    statuses += [p["status"] for p in path_evidence if p["status"] is not None]
    stale = bool(element_evidence and element_evidence["stale"]) or any(p["stale"] for p in path_evidence)
    flags = {s for s in statuses if s != "verified"} | ({STALE_FLAG} if stale else set())
    return {"evidence_status": max(statuses, key=EVIDENCE_STATUSES.index), "evidence_flags": sorted(flags),
            "element_evidence": element_evidence, "path_evidence": path_evidence}


def _manifest_of(model):
    """The manifest mapping a model carries: a plain mapping's `manifest`, else the (full) model's `manifest` attribute."""
    if isinstance(model, dict):
        return model.get("manifest")
    return getattr(getattr(model, "full", None) or model, "manifest", None)


def _adjacency(model, elements: dict, direction: str) -> dict[str, list]:
    """For each endpoint id, the (neighbour id, relationship, edge direction) triples to follow, in a stable order. The
    direction is the dependency direction (`dependency_ends`): downstream provider -> dependent, upstream the reverse."""
    adjacency = defaultdict(list)
    relationships = _field(model, "relationships")
    for rel in relationships if isinstance(relationships, list) else []:
        if not isinstance(rel, dict):
            continue
        s, t = rel.get("source"), rel.get("target")
        if not isinstance(s, str) or not isinstance(t, str) or s == t:
            continue
        provider, dependent = dependency_ends(rel)
        if direction in ("both", "downstream"):
            adjacency[provider].append((dependent, rel, "downstream"))
        if direction in ("both", "upstream"):
            adjacency[dependent].append((provider, rel, "upstream"))
    for pairs in adjacency.values():
        pairs.sort(key=lambda p: (natural_key(p[0]), str(p[1].get("type") or ""), p[2], str(p[1].get("label") or "")))
    return adjacency


def _rank(record: dict) -> tuple:
    return (IMPACT_CLASSIFICATIONS.index(record["classification"]), record["hop"],
            [(natural_key(s["from"]), natural_key(s["to"]), s["relationship_type"]) for s in record["path"]])


def _record(eid, elements, classification, hop, path, unverified_path, evidence=None) -> dict:
    el = elements.get(eid)
    return {"id": eid, "name": el.get("name") if el else None, "type": el.get("type") if el else None,
            "layer": (el.get("_layer") or el.get("layer")) if el else None, "classification": classification, "hop": hop,
            "path": [dict(s) for s in path], "unverified": el is None or _unverified(el) or unverified_path, **(evidence or {})}


def _error(message: str, **extra) -> dict:
    return {"ok": False, "error": message, **extra}


def analyze_impact(model, target_ids, max_depth=DEFAULT_MAX_DEPTH, direction="both", include_processes=True,
                   include_adrs=True, pack=None, today=None, max_evidence_age=None) -> dict:
    """The multi-hop impact of changing `target_ids` (one id or several), as described in the module docstring. Returns
    {ok, targets, unknown_targets, max_depth, direction, direction_semantics, counts, impacted: {direct, indirect,
    potential, unknown}, trust_zone_crossings, data_lineage, affected_processes, affected_adrs}; or {ok: False, error}
    for a bad `max_depth`, `direction`, `today` or `max_evidence_age`. `pack` (optional) lets data lineage recognize
    types by their ArchiMate® mapping. `today` (a date or YYYY-MM-DD; None: the system date) and `max_evidence_age`
    (days; None: the manifest's `max_evidence_age_days`, default 365) decide which evidence is stale."""
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 1:
        return _error(f"max_depth must be a whole number of 1 or more, not {max_depth!r}")
    if direction not in IMPACT_DIRECTIONS:
        return _error(f"direction must be one of {', '.join(IMPACT_DIRECTIONS)}, not {direction!r}")
    ev = _sibling("aea_evidence")
    try:
        today = ev.resolve_today(today)
    except ValueError as exc:
        return _error(str(exc))
    if max_evidence_age is None:
        max_evidence_age, _ = ev.max_evidence_age(_manifest_of(model))
    elif isinstance(max_evidence_age, bool) or not isinstance(max_evidence_age, int) or max_evidence_age < 1:
        return _error(f"max_evidence_age must be a whole number of days, 1 or more, not {max_evidence_age!r}")
    if target_ids is None or isinstance(target_ids, (str, dict)):
        target_ids = [target_ids] if isinstance(target_ids, str) else []
    wanted = sorted(set(_ids(list(target_ids))), key=natural_key)
    elements = _elements(model)
    targets = [t for t in wanted if t in elements]
    unknown_targets = [t for t in wanted if t not in elements]
    adjacency = _adjacency(model, elements, direction)
    inherited = inherited_trust_zones(model, pack)
    best: dict[str, dict] = {}
    crossings: dict[tuple, dict] = {}

    def make_record(eid, classification, hop, path, unverified_path, rels):
        return _record(eid, elements, classification, hop, path, unverified_path,
                       _row_evidence(elements.get(eid), rels, today, max_evidence_age))

    def offer(record):
        if record["id"] in targets:
            return
        if record["id"] not in best or _rank(record) < _rank(best[record["id"]]):
            best[record["id"]] = record

    # Breadth-first over (element, weak-so-far) states: at most two per element, so cycles end and every element is
    # met first at its shortest strong path and its shortest weak path. Each state carries the relationships behind
    # its path, for the row's evidence summary.
    seen = {(t, False) for t in targets}
    queue = deque((t, False, 0, (), False, ()) for t in targets)
    while queue:
        node, weak, hop, path, unverified_path, rels = queue.popleft()
        if hop >= max_depth:
            continue
        for other, rel, edge_direction in adjacency.get(node, []):
            rel_type = str(rel.get("type") or "")
            step = {"from": node, "to": other, "relationship_type": rel_type, "direction": edge_direction}
            next_path, next_hop, next_rels = path + (step,), hop + 1, rels + (rel,)
            next_unverified = unverified_path or _unverified(rel)
            if other not in elements:
                offer(make_record(other, "unknown", next_hop, next_path, True, next_rels))
                continue
            from_zone, to_zone = effective_trust_zone(elements[node], inherited, node), effective_trust_zone(elements[other], inherited, other)
            if from_zone and to_zone and from_zone != to_zone:
                key = (node, other, rel_type)
                if key not in crossings or next_hop < crossings[key]["hop"]:
                    crossings[key] = {"from_id": node, "to_id": other, "from_zone": from_zone, "to_zone": to_zone,
                                      "relationship_type": rel_type, "hop": next_hop}
            next_weak = weak or rel_type not in STRONG_RELATIONSHIPS
            classification = "potential" if next_weak else ("direct" if next_hop == 1 else "indirect")
            offer(make_record(other, classification, next_hop, next_path, next_unverified, next_rels))
            if (other, next_weak) not in seen:
                seen.add((other, next_weak))
                queue.append((other, next_weak, next_hop, next_path, next_unverified, next_rels))

    processes = _linked(_records(model, "processes"), PROCESS_LINKS, "name") if include_processes else []
    adrs = _linked(_records(model, "adrs"), ADR_LINKS, "title") if include_adrs else []
    # A process or ADR that names a target ties it to the other elements it names: those are potential impact.
    for kind, records in (("process", processes), ("adr", adrs)):
        for rec in records:
            hit = [t for t in targets if t in rec["links"]]
            for other in rec["links"]:
                if hit and other in elements:
                    offer(make_record(other, "potential", 1, [{"from": hit[0], "to": other, "relationship_type": f"{kind}-reference",
                                                               "direction": "cross-reference", "via": rec["id"]}], False, (None,)))
    for t in unknown_targets:
        best.setdefault(t, make_record(t, "unknown", 0, [], True, ()))

    touched = set(targets) | set(best)
    impacted = {c: [] for c in IMPACT_CLASSIFICATIONS}
    for record in best.values():
        impacted[record["classification"]].append(record)
    for bucket in impacted.values():
        bucket.sort(key=lambda r: (r["hop"], natural_key(r["id"])))
    lineage = []
    for eid in sorted(touched & set(elements), key=natural_key):
        el = elements[eid]
        if _is_data_type(el, pack) or is_pii(el) or data_classification(el) in SENSITIVE_CLASSIFICATIONS:
            record = best.get(eid)
            lineage.append({"id": eid, "name": el.get("name"), "type": el.get("type"), "pii": is_pii(el),
                            "data_classification": data_classification(el), "trust_zone": effective_trust_zone(el, inherited, eid),
                            "hop": record["hop"] if record else 0, "path": [dict(s) for s in record["path"]] if record else []})
    lineage.sort(key=lambda r: (r["hop"], natural_key(r["id"])))

    def affected(records):
        rows = [{"id": r["id"], "name": r["label"], "matched": sorted(touched & set(r["links"]), key=natural_key), **r["extra"]}
                for r in records]
        return [r for r in rows if r["matched"]]

    return {"ok": True, "targets": targets, "unknown_targets": unknown_targets, "max_depth": max_depth, "direction": direction,
            "direction_semantics": IMPACT_DIRECTION_SEMANTICS, "counts": {**{c: len(impacted[c]) for c in IMPACT_CLASSIFICATIONS}, "total": len(best)},
            "impacted": impacted,
            "trust_zone_crossings": sorted(crossings.values(), key=lambda c: (c["hop"], natural_key(c["from_id"]), natural_key(c["to_id"]), c["relationship_type"])),
            "data_lineage": lineage, "affected_processes": affected(processes) if include_processes else [],
            "affected_adrs": affected(adrs) if include_adrs else [],
            # v3.1.4: present only when a touched element takes its zone from its host, so other results keep their shape
            **({"inherited_trust_zones": scoped} if (scoped := {e: dict(z) for e, z in inherited.items() if e in touched}) else {})}


def _linked(records: list, link_fields: tuple, label_field: str) -> list[dict]:
    """Records with a text id (first of a duplicate id kept), naturally sorted, each with the element ids it links to."""
    found: dict[str, dict] = {}
    for rec in records:
        rid = rec.get("id")
        if isinstance(rid, str) and rid.strip() and rid not in found:
            links = sorted({i for f in link_fields for i in _ids(rec.get(f))}, key=natural_key)
            extra = {k: rec[k] for k in ("level", "status") if isinstance(rec.get(k), str)}
            found[rid] = {"id": rid, "label": rec.get(label_field) if isinstance(rec.get(label_field), str) else None,
                          "links": links, "extra": extra}
    return [found[k] for k in sorted(found, key=natural_key)]


def _cell(value) -> str:
    return "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")


def _path_text(path: list[dict]) -> str:
    return "; ".join(f"{s['from']} -{s['relationship_type']}{'(' + s['via'] + ')' if s.get('via') else ''}-> {s['to']}" for s in path) or "—"


def format_impact_markdown(result: dict) -> str:
    """A compact Markdown summary of an `analyze_impact` result."""
    if not result.get("ok"):
        return f"# Impact analysis\n\nError: {_cell(result.get('error'))}\n"
    counts = result["counts"]
    lines = ["# Impact analysis", "", f"- Targets: {', '.join(f'`{t}`' for t in result['targets']) or 'none found'}"]
    if result["unknown_targets"]:
        lines.append(f"- Not in the model: {', '.join(f'`{t}`' for t in result['unknown_targets'])}")
    lines += [f"- Direction: {result['direction']}; max depth: {result['max_depth']}",
              f"- Impacted: {counts['total']} (direct {counts['direct']}, indirect {counts['indirect']}, "
              f"potential {counts['potential']}, unknown {counts['unknown']})"]
    # The Evidence column shows only when the model says something about evidence: some row has a flag besides
    # `missing`. A model that uses no evidence fields keeps exactly the pre-v2.6 tables.
    rows_all = [r for c in IMPACT_CLASSIFICATIONS for r in result["impacted"][c]]
    show_evidence = any(set(r.get("evidence_flags") or ()) - {"missing"} for r in rows_all)
    for classification in IMPACT_CLASSIFICATIONS:
        rows = result["impacted"][classification]
        lines += ["", f"## {classification.capitalize()} ({len(rows)})", ""]
        if not rows:
            lines.append("None.")
            continue
        if show_evidence:
            lines += ["| Hop | Element | Type | Evidence | Path |", "|---|---|---|---|---|"]
            lines += [f"| {r['hop']} | {_cell(r['name'] or r['id'])} `{r['id']}`{' (unverified)' if r['unverified'] else ''} | {_cell(r['type'] or '—')} | "
                      f"{_cell(', '.join(r.get('evidence_flags') or ()) or 'verified')} | {_cell(_path_text(r['path']))} |" for r in rows]
            continue
        lines += ["| Hop | Element | Type | Path |", "|---|---|---|---|"]
        lines += [f"| {r['hop']} | {_cell(r['name'] or r['id'])} `{r['id']}`{' (unverified)' if r['unverified'] else ''} | {_cell(r['type'] or '—')} | "
                  f"{_cell(_path_text(r['path']))} |" for r in rows]
    lines += ["", "## Trust zone crossings", ""]
    lines += [f"- `{c['from_id']}` ({_cell(c['from_zone'])}) -{c['relationship_type']}-> `{c['to_id']}` ({_cell(c['to_zone'])}), hop {c['hop']}"
              for c in result["trust_zone_crossings"]] or ["None."]
    lines += ["", "## Data lineage and PII exposure", ""]
    lines += [f"- `{d['id']}` {_cell(d['name'])}: {'PII, ' if d['pii'] else ''}classification {_cell(d['data_classification'] or 'unstated')}, "
              f"zone {_cell(d['trust_zone'] or 'unstated')}, hop {d['hop']}" for d in result["data_lineage"]] or ["None."]
    for key, title in (("affected_processes", "Affected processes"), ("affected_adrs", "Affected ADRs")):
        lines += ["", f"## {title}", ""]
        lines += [f"- `{r['id']}` {_cell(r['name'])}: {', '.join(f'`{m}`' for m in r['matched'])}" for r in result[key]] or ["None."]
    return "\n".join(lines) + "\n"

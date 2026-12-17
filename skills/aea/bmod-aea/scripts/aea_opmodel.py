#!/usr/bin/env python3
"""aea_opmodel: the baseline and target operating model and its four-tier interaction graph, for `aea_model.py`.

`operating_model` compares the baseline and target operating models across nine dimensions
(`OPERATING_MODEL_DIMENSIONS`): capabilities, value streams and services, processes, channels and locations, then the
enablers (organization and people, technology and platforms, data, governance), each element placed by its `gap`.
`operating_interactions` reads the same model as four tiers of interacting elements (`INTERACTION_TIERS`: channels and
touchpoints, value streams and core processes, business capabilities, enablers) and the directed edges between them,
collapsing two-step paths through elements no tier draws (`BRIDGE_KINDS`); `interaction_matrix` and
`render_interactions` turn that graph into the End-to-end interaction matrix, and `render_operating_model` writes
operating-model.md. Everything is read from ArchiMate® elements and relationships already in the model.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every public
name here, so `core.operating_interactions` and `core.has_assessed_gaps` (aea_diagrams.py), `core.operating_model`,
`core.OPERATING_MODEL_GROUPS` and `core.operating_model_notes` (aea_publish.py), `core.channel_tags` and
`core.trust_zone_of` (aea_impact.py), `render` and the CLI work as before.
"""

from __future__ import annotations

from collections import Counter, defaultdict, deque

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


# ---------------------------------------------------------------- operating model (baseline vs target)

# The nine dimensions of the operating-model comparison: five of the operating model itself and four enablers, each
# (key, title, short label, group, the ArchiMate® element types it covers). The types never overlap, so an element sits
# in one dimension only. Read from the model alone: an element's `gap` places it in the baseline (unchanged, enhanced,
# eliminated), the target (unchanged, enhanced, new) or both; one with no `gap` is in both, marked not assessed.
# Channels also hold any other architecture element tagged with an optional `channel` or `channels` (top level or
# under `attributes`) whose type no dimension covers; nothing new is required of a model.
OPERATING_MODEL_DIMENSIONS = (
    ("capabilities", "Capabilities and maturity uplift", "Capabilities", "operating model", ("Capability",)),
    ("value-streams-and-services", "Value streams and business services", "Value streams and services", "operating model", ("Value Stream", "Business Service")),
    ("processes", "Processes and functions", "Processes and functions", "operating model", ("Business Process", "Business Function")),
    ("channels", "Channels", "Channels", "operating model", ("Business Interface", "Application Interface")),
    ("locations", "Locations and trust zones", "Locations and trust zones", "operating model", ("Location",)),
    ("enabler-organization", "Enabler: organization and people", "Organization and people", "enablers", ("Business Actor", "Business Role")),
    ("enabler-technology", "Enabler: technology, applications and platforms", "Technology and platforms", "enablers",
     ("Application Component", "Application Service", "Node", "Device", "System Software", "Technology Service", "Communication Network", "Path")),
    ("enabler-data", "Enabler: data", "Data", "enablers", ("Data Object", "Business Object")),
    ("enabler-governance", "Enabler: governance", "Governance", "enablers", ("Principle", "Constraint")),
)
OPERATING_MODEL_GROUPS = (("operating model", "Operating model"), ("enablers", "Enablers"))
OPERATING_MODEL_CHANGES = ("new", "enhanced", "eliminated", "unchanged", "not assessed")
IN_BASELINE = (None, "unchanged", "enhanced", "eliminated")
IN_TARGET = (None, "unchanged", "enhanced", "new")
CHANNEL_KEYS = ("channel", "channels")
ZONE_ATTRIBUTES = ("trust_zone", "zone")


def has_assessed_gaps(model: core.Model, pack: core.RulePack) -> bool:
    """Whether any architecture element (not an implementation and migration one) carries a `gap`: only then do the
    baseline and target operating models differ, and operating-model.md and the pack section get written."""
    return any(el.get("gap") and core.archimate_type(el, pack) not in core.IMPLEMENTATION_TYPES for el in model.elements.values())


def maturity_text(value) -> str:
    return f"maturity {core.attribute_value(value)}"


def channel_tags(el: dict) -> list[str]:
    """The channels an element names, from an optional `channel` (text) or `channels` (a list of text), at the top
    level or under `attributes`, in the order written; anything else is ignored."""
    found = []
    for source in (el, core.attributes_of(el)):
        for key in CHANNEL_KEYS:
            value = source.get(key)
            for item in ([value] if isinstance(value, str) else value if isinstance(value, list) else []):
                if isinstance(item, str) and item.strip() and item.strip() not in found:
                    found.append(item.strip())
    return found


def trust_zone_of(el: dict):
    values = core.attributes_of(el)
    zone = next((values[k] for k in ZONE_ATTRIBUTES if k in values), None)
    return core.attribute_value(zone) if zone is not None else None


def operating_model(model: core.Model, pack: core.RulePack) -> list[dict]:
    """The baseline and target operating models, dimension by dimension: for each, its key, title, short label and
    group (operating model or enablers), its rows (one per element: id, name, type, baseline and target state, change,
    detail) and counts; a dimension the model holds nothing for has no rows and zero counts. Everything comes from the
    model: `gap`, `gap_note`, `baseline_maturity` and `target_maturity`, `trust_zone` or `zone`, optional `channel` or
    `channels` tags, value stream composition, `owns` links and the relationships between elements."""
    owned, stream_parent = core.owners(model, pack), core.value_stream_parents(model, pack)
    kind = {e: core.archimate_type(el, pack) for e, el in model.elements.items()}
    owns = defaultdict(list)
    for cap, units in owned.items():
        for unit in units:
            owns[unit].append(cap)
    neighbours = defaultdict(set)  # element -> (relationship type, other end) either direction
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if s in model.elements and t in model.elements and s != t:
            neighbours[s].add((rel.get("type"), t, "out"))
            neighbours[t].add((rel.get("type"), s, "in"))
    near = lambda eid, kinds, types=None, direction=None: sorted({o for typ, o, d in neighbours[eid] if kind[o] in kinds and (types is None or typ in types) and (direction is None or d == direction)},
                                                               key=lambda o: (core.name(model, o), o))
    names = lambda ids: ", ".join(core.name(model, i) for i in ids)
    covered = {k for *_, kinds in OPERATING_MODEL_DIMENSIONS for k in kinds}
    placed_kinds = covered | core.IMPLEMENTATION_TYPES
    tagged_channels = [e for e, el in model.elements.items() if kind[e] not in placed_kinds and el.get("_layer") != "motivation" and channel_tags(el)]
    actors = ("Business Actor", "Business Role")
    dimensions = []
    for key, title, short, group, kinds in OPERATING_MODEL_DIMENSIONS:
        members = [e for e in model.elements if kind[e] in kinds] + (tagged_channels if key == "channels" else [])
        rank = lambda e: kinds.index(kind[e]) if kind[e] in kinds else len(kinds)
        ids = sorted(members, key=lambda e: (rank(e), core.name(model, e), e))
        rows, counts = [], {"baseline": 0, "target": 0, **{c: 0 for c in OPERATING_MODEL_CHANGES}}
        for eid in ids:
            el, gap = model.elements[eid], model.elements[eid].get("gap")
            values = core.attributes_of(el)
            present = "present" if gap else "present (not assessed)"
            baseline = present if gap in IN_BASELINE else "—"
            target = present if gap in IN_TARGET else ("retired" if gap == "eliminated" else "—")
            detail = []
            if key == "capabilities":
                if "baseline_maturity" in values and baseline != "—":
                    baseline = maturity_text(values["baseline_maturity"])
                if "target_maturity" in values and target not in ("—", "retired"):
                    target = maturity_text(values["target_maturity"])
                elif "baseline_maturity" in values and gap in (None, "unchanged"):
                    target = maturity_text(values["baseline_maturity"])
                low, high = values.get("baseline_maturity"), values.get("target_maturity")
                if isinstance(low, (int, float)) and isinstance(high, (int, float)) and not isinstance(low, bool) and not isinstance(high, bool) and gap != "eliminated":
                    detail.append(f"uplift {high - low:+g}")
                if owned.get(eid):
                    detail.append("owner: " + ", ".join(core.name(model, o) for o in owned[eid]))
                else:
                    detail.append("no owner")
            elif key == "value-streams-and-services" and eid in stream_parent:
                detail.append(f"stage of {core.name(model, stream_parent[eid])}" + (f" (order {el['order']})" if isinstance(el.get("order"), int) else ""))
            elif key == "processes":
                if near(eid, ("Capability",)):
                    detail.append("capabilities: " + names(near(eid, ("Capability",))))
                if near(eid, actors, ("assignment",), "in"):
                    detail.append("performed by: " + names(near(eid, actors, ("assignment",), "in")))
            elif key == "channels":
                providers = near(eid, ("Application Component",) + actors, ("composition", "aggregation", "assignment"))
                if providers and kind[eid] in kinds:
                    detail.append("interface of: " + names(providers))
            elif key == "locations":
                located = [o for o in near(eid, covered) if kind[o] != "Location"]
                if located:
                    detail.append("located here: " + names(located))
            elif key == "enabler-organization" and owns.get(eid):
                detail.append("owns: " + ", ".join(sorted(core.name(model, c) for c in owns[eid])))
            if channel_tags(el):
                detail.append("channels: " + ", ".join(channel_tags(el)))
            if trust_zone_of(el):
                detail.append(f"trust zone: {trust_zone_of(el)}")
            if isinstance(values.get("owner"), str):
                detail.append(f"owner: {values['owner']}")
            if el.get("gap_note"):
                detail.append(el["gap_note"])
            change = gap or "not assessed"
            counts[change] += 1
            counts["baseline"] += gap in IN_BASELINE
            counts["target"] += gap in IN_TARGET
            rows.append({"id": eid, "name": core.name(model, eid), "type": el["type"], "baseline": baseline, "target": target, "change": change, "detail": "; ".join(detail)})
        entry = {"key": key, "title": title, "short": short, "group": group, "types": list(kinds), "rows": rows, "counts": counts}
        if key == "capabilities":
            caps = {r["id"]: r for r in rows}
            entry["unowned"] = {"baseline": sorted(c for c in caps if model.elements[c].get("gap") in IN_BASELINE and not owned.get(c)),
                                "target": sorted(c for c in caps if model.elements[c].get("gap") in IN_TARGET and not owned.get(c))}
        dimensions.append(entry)
    in_rows = [r["id"] for d in dimensions for r in d["rows"]]
    by_key = {d["key"]: d for d in dimensions}
    for key, field, read in (("locations", "trust_zones", lambda el: [trust_zone_of(el)] if trust_zone_of(el) else []), ("channels", "channels", channel_tags)):
        by_key[key][field] = {side: sorted({v for e in in_rows if model.elements[e].get("gap") in states for v in read(model.elements[e])})
                              for side, states in (("baseline", IN_BASELINE), ("target", IN_TARGET))}
    return dimensions


# ---------------------------------------------------------------- operating model: four-tier interaction graph

# The four tiers of the operational interaction model, read top to bottom: (key, title, short label, the ArchiMate®
# element types it holds). Tier 1 also holds external-facing touchpoints (a Stakeholder, Business Actor or Business
# Role, not an Organization Unit, with an interaction relationship to a channel or a Tier 2 element) and any element
# tagged with an optional `channel` or `channels` whose type no tier covers. A value stream with stages is shown by
# its stages. Nothing new is required of a model: every tier and edge is read from elements and relationships.
INTERACTION_TIERS = (
    ("channels", "Tier 1 — Channels and touchpoints", "Channels", ("Business Interface", "Application Interface")),
    ("processes", "Tier 2 — Value streams and core processes", "Value streams and processes", ("Value Stream", "Business Process", "Business Function", "Business Service")),
    ("capabilities", "Tier 3 — Business capabilities", "Capabilities", ("Capability",)),
    ("enablers", "Tier 4 — Enablers: platforms, core applications and shared data", "Enablers",
     ("Application Component", "Application Service", "Data Object", "Business Object", "Technology Service", "Node", "System Software")),
)
TOUCHPOINT_KINDS = ("Stakeholder", "Business Actor", "Business Role")
INTERACTION_TYPES = ("flow", "triggering", "serving", "realization", "access", "association")  # drawn as edges, in this order of precedence
STRUCTURE_TYPES = ("assignment", "composition", "aggregation")  # an interface's provider or the service it offers; a hop of a collapsed path
# Elements no tier draws that a two-step path may pass through, collapsed into one edge "via" them: behaviour and
# deployment detail behind an enabler. People, motivation, locations and implementation elements never bridge.
BRIDGE_KINDS = {"Application Function", "Application Process", "Application Interaction", "Application Event", "Technology Function",
                "Technology Process", "Technology Interaction", "Technology Event", "Technology Interface", "Artifact", "Device",
                "Business Event", "Business Interaction", "Contract", "Representation", "Product"}
# Cross-tier edges point towards the work being done: channels into processes, capabilities into the processes and
# stages they enable, enablers into capabilities, processes and channels. An edge runs from the higher rank to the lower.
TIER_FLOW_RANK = {"enablers": 3, "channels": 2, "capabilities": 1, "processes": 0}
CHANGE_WORD = {"new": "new", "enhanced": "enhanced", "eliminated": "retiring"}


def operating_interactions(model: core.Model, pack: core.RulePack, cap: int | None = None) -> dict:
    """The operating model as four tiers of interacting elements, and the directed edges between them, read from the
    model's serving, triggering, flow, realization, access and association relationships (and an interface's
    assignment, composition or aggregation). A two-step path through an element no tier draws collapses into one
    edge, `via` that element. With `cap`, a tier holding more than `cap` elements first rolls sub-capabilities up into
    their top-level capability (value stream stages into their value stream), then keeps the `cap - 1` elements with a
    roadmap delta or cross-tier edges first; the rest are omitted, and paths through them collapse as above."""
    kind = {e: core.archimate_type(el, pack) for e, el in model.elements.items()}
    stream_parent, cap_parent = core.value_stream_parents(model, pack), core.capability_parents(model, pack)
    tier_kinds = {k: key for key, _, _, kinds in INTERACTION_TIERS for k in kinds}
    rels = [r for r in model.relationships if r.get("source") in model.elements and r.get("target") in model.elements and r.get("source") != r.get("target")
            and kind[r["source"]] not in core.IMPLEMENTATION_TYPES and kind[r["target"]] not in core.IMPLEMENTATION_TYPES]
    staged = set(stream_parent.values())
    tier = {e: tier_kinds[kind[e]] for e in model.elements if kind[e] in tier_kinds and e not in staged}
    for e, el in model.elements.items():
        if kind[e] not in tier_kinds and kind[e] not in core.IMPLEMENTATION_TYPES and kind[e] not in TOUCHPOINT_KINDS and el.get("_layer") != "motivation" and channel_tags(el):
            tier[e] = "channels"
    for rel in rels:
        if rel.get("type") not in INTERACTION_TYPES:
            continue
        for near, far in ((rel["source"], rel["target"]), (rel["target"], rel["source"])):
            if kind[near] in TOUCHPOINT_KINDS and model.elements[near].get("type") != "Organization Unit" and tier.get(far) in ("channels", "processes") and kind[far] not in TOUCHPOINT_KINDS:
                tier[near] = "channels"

    def top(e, parents):
        trail = {e}
        while e in parents and parents[e] not in trail:
            e = parents[e]
            trail.add(e)
        return e

    alias, rolled = {}, set()  # rolled-up element -> the element drawn for it
    if cap:
        for key, parents, kinds in (("capabilities", cap_parent, ("Capability",)), ("processes", stream_parent, ("Value Stream",))):
            members = [e for e, t in tier.items() if t == key]
            if len(members) > cap and any(e in parents for e in members):
                rolled.add(key)
                for e in members:
                    if e in parents:
                        alias[e] = top(e, parents)
                for e in set(alias.values()):
                    if kind[e] in kinds:
                        tier[e] = key
                for e in alias:
                    tier.pop(e, None)
    end = lambda e: alias.get(e, e)

    def edges_for(drawn: set) -> list[dict]:
        found, out = {}, defaultdict(list)

        def orient(s, t):
            if tier[s] != tier[t] and TIER_FLOW_RANK[tier[s]] < TIER_FLOW_RANK[tier[t]]:
                return t, s
            return s, t

        for rel in rels:
            typ = rel.get("type")
            if typ in INTERACTION_TYPES + STRUCTURE_TYPES:
                out[rel["source"]].append((typ, rel["target"]))
            s, t = end(rel["source"]), end(rel["target"])
            if s == t or s not in drawn or t not in drawn:
                continue
            if typ in INTERACTION_TYPES or (typ in STRUCTURE_TYPES and "channels" in (tier[s], tier[t]) and tier[s] != tier[t]):
                s, t = orient(s, t)
                edge = found.setdefault((s, t), {"source": s, "target": t, "types": [], "via": [], "derived": False})
                if typ not in edge["types"]:
                    edge["types"].append(typ)
                edge["via"] += [v for v in (rel["source"], rel["target"]) if v in alias and v not in edge["via"]]
        linked = {frozenset((e["source"], e["target"])) for e in found.values()}
        # an omitted tier element (capped out) or a bridge kind; a rolled-up element is drawn as its parent instead
        bridges = {e for e in model.elements if e not in drawn and e not in alias and (kind[e] in BRIDGE_KINDS or e in tier)}
        for a in sorted(model.elements):
            for r1, m in out[a]:
                if m not in bridges:
                    continue
                for r2, b in out[m]:
                    s, t = end(a), end(b)
                    if s == t or s not in drawn or t not in drawn or frozenset((s, t)) in linked or not ({r1, r2} & set(INTERACTION_TYPES)):
                        continue
                    s, t = orient(s, t)
                    edge = found.setdefault((s, t), {"source": s, "target": t, "types": [], "via": [], "derived": True})
                    typ = r2 if r2 in INTERACTION_TYPES else r1
                    if typ not in edge["types"]:
                        edge["types"].append(typ)
                    if m not in edge["via"]:
                        edge["via"].append(m)
        # Channel reach: a channel offering a service that serves a Tier 2 element reaches that element, even when the
        # service is drawn, so the diagram shows channels feeding processes and not only the services between them.
        for c in sorted(e for e in drawn if tier[e] == "channels"):
            for r1, m in out[c]:
                if kind[m] in TOUCHPOINT_KINDS or end(m) == c:
                    continue
                for r2, b in out[m]:
                    p = end(b)
                    if p in drawn and tier[p] == "processes" and r2 in INTERACTION_TYPES and frozenset((c, p)) not in linked:
                        edge = found.setdefault((c, p), {"source": c, "target": p, "types": [], "via": [], "derived": True})
                        if r2 not in edge["types"]:
                            edge["types"].append(r2)
                        if m not in edge["via"]:
                            edge["via"].append(m)
        # a channel's assignment to the service it offers is shown by the reach edge through that service instead
        reach_via = {(e["source"], v) for e in found.values() if e["derived"] and tier[e["source"]] == "channels" for v in e["via"]}
        for k in [k for k, e in found.items() if not e["derived"] and set(e["types"]) <= set(STRUCTURE_TYPES)
                  and ((k[0], k[1]) in reach_via or (k[1], k[0]) in reach_via)]:
            del found[k]
        edges = []
        for edge in found.values():
            edge["types"].sort(key=(INTERACTION_TYPES + STRUCTURE_TYPES).index)
            edge["type"] = edge["types"][0]
            edge["cross"] = tier[edge["source"]] != tier[edge["target"]]
            edges.append(edge)
        return sorted(edges, key=lambda e: ([k for k, *_ in INTERACTION_TIERS].index(tier[e["source"]]), core.name(model, e["source"]), core.name(model, e["target"]), e["source"], e["target"]))

    candidates = set(tier)
    first = edges_for(candidates)
    cross, degree = Counter(), Counter()
    for e in first:
        for n in (e["source"], e["target"]):
            degree[n] += 1
            cross[n] += e["cross"]
    stage_rank = lambda e: (0, core.name(model, stream_parent[e]), model.elements[e]["order"] if isinstance(model.elements[e].get("order"), int) else 10**6) if e in stream_parent else (1, "", 0)
    tiers, drawn = [], set()
    for key, title, short, kinds in INTERACTION_TIERS:
        members = [e for e, t in tier.items() if t == key]
        type_rank = lambda e: kinds.index(kind[e]) if kind[e] in kinds else len(kinds)
        members.sort(key=lambda e: (stage_rank(e), type_rank(e), core.name(model, e), e))
        shown, omitted = members, []
        if cap and len(members) > cap:
            delta = lambda e: model.elements[e].get("gap") in CHANGE_WORD
            ranked = sorted(members, key=lambda e: (-(2 * delta(e) + bool(cross[e])), -cross[e], -degree[e], core.name(model, e), e))
            keep = set(ranked[:cap - 1])
            shown, omitted = [e for e in members if e in keep], [e for e in members if e not in keep]
        drawn |= set(shown)
        elements = len(members) + sum(p in members for p in alias.values())  # before any roll-up
        tiers.append({"key": key, "title": title, "short": short, "types": list(kinds), "ids": shown, "omitted": omitted, "elements": elements, "rolled_up": key in rolled})
    edges = edges_for(drawn) if drawn != candidates else first
    rolled_into = defaultdict(list)
    for child, parent in alias.items():
        rolled_into[parent].append(child)
    for t in tiers:
        nodes = []
        for e in t["ids"]:
            el, gap = model.elements[e], model.elements[e].get("gap")
            detail = []
            if e in stream_parent:
                detail.append(f"stage of {core.name(model, stream_parent[e])}")
            children = sorted(rolled_into.get(e, []), key=lambda c: (core.name(model, c), c))
            if children:
                moved = Counter(model.elements[c].get("gap") for c in children if model.elements[c].get("gap") in CHANGE_WORD)
                detail.append(f"rolls up {len(children)}" + (": " + ", ".join(f"{moved[g]} {CHANGE_WORD[g]}" for g in CHANGE_WORD if moved[g]) if moved else ""))
            if t["key"] == "channels" and kind[e] not in ("Business Interface", "Application Interface") and channel_tags(el):
                detail.append("channels: " + ", ".join(channel_tags(el)))
            nodes.append({"id": e, "name": core.name(model, e), "type": el.get("type", kind[e]), "kind": kind[e], "tier": t["key"], "change": gap or "not assessed",
                          "detail": "; ".join(detail), "members": children})
        t["nodes"] = nodes
        del t["ids"]
    return {"tiers": tiers, "edges": edges, "capped": bool(cap), "tier_of": {e: tier[e] for e in drawn}, "alias": alias}


def change_suffix(model: core.Model, eid: str) -> str:
    word = CHANGE_WORD.get(model.elements[eid].get("gap"))
    return f" ({word})" if word else ""


def interaction_matrix(model: core.Model, graph: dict) -> list[dict]:
    """One row per Tier 2 element: the channels that reach it, the capabilities it is linked to, and the enablers
    linked to it or to those capabilities, all read from the edges of `graph` (`operating_interactions`)."""
    tier_of = graph["tier_of"]
    near = defaultdict(set)
    for e in graph["edges"]:
        near[e["source"]].add(e["target"])
        near[e["target"]].add(e["source"])
    by_name = lambda ids: sorted(ids, key=lambda i: (core.name(model, i), i))
    rows = []
    processes = next(t for t in graph["tiers"] if t["key"] == "processes")["nodes"]
    for node in processes:
        p = node["id"]
        caps = {n for n in near[p] if tier_of.get(n) == "capabilities"}
        rows.append({"id": p, "channels": by_name(n for n in near[p] if tier_of.get(n) == "channels"), "capabilities": by_name(caps),
                     "enablers": by_name({n for x in caps | {p} for n in near[x] if tier_of.get(n) == "enablers"})})
    return rows


def render_interactions(model: core.Model, pack: core.RulePack) -> list[str]:
    """The End-to-end interaction matrix section of operating-model.md: the whole four-tier graph, never capped."""
    graph = operating_interactions(model, pack)
    if not any(t["nodes"] for t in graph["tiers"]):
        return []
    label = lambda e: f"{core.cell_text(core.name(model, e))}{change_suffix(model, e)}"
    labels = lambda ids: "; ".join(label(e) for e in ids) or "—"
    lines = ["", "## End-to-end interaction matrix", "",
             "How the operating model interacts, channel to process to capability to enabler: the four tiers of the operating model transition diagram, "
             "read from the model's serving, triggering, flow, realization, access and association relationships. A two-step path through an element "
             "no tier shows (an application function, an artifact, a device) counts as one link, named under Via. "
             "Changes from baseline to target are marked (new), (enhanced) or (retiring).", "",
             "| Tier | Elements | New | Enhanced | Retiring |", "|---|---|---|---|---|"]
    for t in graph["tiers"]:
        moved = Counter(n["change"] for n in t["nodes"])
        lines.append(f"| {t['title']} | {len(t['nodes'])} | {moved['new']} | {moved['enhanced']} | {moved['eliminated']} |")
    rows = interaction_matrix(model, graph)
    if rows:
        lines += ["", "| Channel (Tier 1) | Value stream or process (Tier 2) | Capability (Tier 3) | Enabler (Tier 4) |", "|---|---|---|---|"]
        lines += [f"| {labels(r['channels'])} | {label(r['id'])} `{r['id']}` | {labels(r['capabilities'])} | {labels(r['enablers'])} |" for r in rows]
    near = defaultdict(set)
    for e in graph["edges"]:
        near[e["source"]].add(e["target"])
        near[e["target"]].add(e["source"])
    reached, queue = {r["id"] for r in rows}, deque(r["id"] for r in rows)  # anything connected, however indirectly, to Tier 2
    while queue:
        for n in near[queue.popleft()] - reached:
            reached.add(n)
            queue.append(n)
    loose = [n["id"] for t in graph["tiers"] if t["key"] != "processes" for n in t["nodes"] if n["id"] not in reached]
    if loose:
        lines += ["", "Not connected to any value stream or process yet: " + ", ".join(label(e) for e in loose) + "."]
    tier_title = {t["key"]: t["title"].split(" — ")[0] for t in graph["tiers"]}
    if graph["edges"]:
        lines += ["", "### Interactions", "", "| From | To | Relationship | Via |", "|---|---|---|---|"]
        for e in graph["edges"]:
            s, t = e["source"], e["target"]
            lines.append(f"| {label(s)} ({tier_title[graph['tier_of'][s]]}) | {label(t)} ({tier_title[graph['tier_of'][t]]}) | "
                         f"{', '.join(e['types'])}{' (collapsed path)' if e['derived'] else ''} | {', '.join(core.cell_text(core.name(model, v)) for v in e['via']) or '—'} |")
    return lines


def dimension_types_text(d: dict) -> str:
    types = d["types"]
    return ", ".join(types[:-1]) + " or " + types[-1] if len(types) > 1 else types[0]


OPERATING_MODEL_DIAGRAM = "operating-model-transition"  # aea_diagrams' picture of this view, embedded when render writes it


def operating_model_notes(d: dict) -> list[str]:
    """The sentences under a dimension's table: unowned capabilities, trust zones and named channels, baseline and target."""
    notes = []
    if "unowned" in d and d["rows"]:
        notes.append(f"Capabilities with no owner: {len(d['unowned']['baseline'])} in the baseline, {len(d['unowned']['target'])} in the target.")
    for field, label in (("trust_zones", "Trust zones"), ("channels", "Channels named")):
        if field in d and (d[field]["baseline"] or d[field]["target"]):
            notes.append(f"{label}: baseline {', '.join(d[field]['baseline']) or 'none'}; target {', '.join(d[field]['target']) or 'none'}.")
    return notes


def render_operating_model(model: core.Model, pack: core.RulePack, diagram: bool = False) -> str:
    """operating-model.md; with `diagram`, the operating model transition picture (views/diagrams/, written by the
    same render) goes at the top, before the Summary table."""
    dimensions = operating_model(model, pack)
    groups = dict(OPERATING_MODEL_GROUPS)
    lines = ["# Baseline and target operating model", "", core.GENERATED_NOTE.format(command="render"), "",
             "The baseline operating model (elements whose `gap` is unchanged, enhanced or eliminated) against the target (unchanged, enhanced or new), "
             "across nine dimensions: capabilities, value streams and services, processes, channels and locations, then the enablers "
             "(organization and people, technology and platforms, data, governance). Elements with no `gap` are in both, marked not assessed. "
             "Maturity, trust zones, channels and ownership come from the model's `baseline_maturity` and `target_maturity`, `trust_zone` or `zone`, "
             "optional `channel` or `channels` tags and `owns` links; nothing is inferred.", ""]
    if diagram:
        lines += [f"![Operating model transition](diagrams/{OPERATING_MODEL_DIAGRAM}.svg)", "",
                  f"_The four tiers of the operating model (channels, value streams and processes, capabilities, enablers), how they interact, "
                  f"and what is new, enhanced or retiring. [Mermaid source](diagrams/{OPERATING_MODEL_DIAGRAM}.mmd); all diagrams in [diagrams.md](diagrams.md)._", ""]
    lines += ["## Summary", "", "| Dimension | Group | Baseline | Target | New | Enhanced | Retired | Unchanged | Not assessed |", "|---|---|---|---|---|---|---|---|---|"]
    for d in dimensions:
        c = d["counts"]
        lines.append(f"| {d['title']} | {groups[d['group']]} | {c['baseline']} | {c['target']} | {c['new']} | {c['enhanced']} | {c['eliminated']} | {c['unchanged']} | {c['not assessed']} |")
    empty = [d["short"] for d in dimensions if not d["rows"]]
    if empty:
        lines += ["", f"Not modelled yet: {', '.join(empty)}."]
    lines += render_interactions(model, pack)
    for i, d in enumerate(dimensions, 1):
        lines += ["", f"## {i}. {d['title']}", ""]
        if not d["rows"]:
            lines.append(f"No {dimension_types_text(d)} modelled yet" + (", and no other element is tagged with a `channel` or `channels`." if d["key"] == "channels" else "."))
        else:
            lines += ["| Element | Type | Baseline | Target | Change | Detail |", "|---|---|---|---|---|---|"]
            lines += [f"| {core.cell_text(r['name'])} `{r['id']}` | {r['type']} | {r['baseline']} | {r['target']} | {r['change']} | {core.cell_text(r['detail'])} |" for r in d["rows"]]
        notes = operating_model_notes(d)
        if notes:
            lines += [""] + notes
    return "\n".join(lines) + "\n"

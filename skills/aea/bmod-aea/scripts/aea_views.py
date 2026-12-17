#!/usr/bin/env python3
"""aea_views: the rendered Markdown views and the Phase E/F migration views, for `aea_model.py`.

`render_capability_map`, `render_value_streams`, `render_ownership`, `render_motivation_trace`, `render_gap_analysis`
(the TOGAF® gap matrix and its candidate roadmap components) and `render_attributes` write the built-in views, and
`render_pack_view` a rule pack `views` entry (a catalog or a matrix). The Phase E/F helpers order Plateaus in migration
order (`plateau_sequence`, `triggering_order`), place each Work Package on the Plateau it completes towards
(`work_package_plateaus`) and find what a Work Package reaches (`delivered`); `render_roadmap` and `render_gaps` write
roadmap.md and gaps.md. Small shared helpers (`name`, `cell_text`, `targets`, `linked_ids`, `attribute_parts`,
`capability_parents`) live here too. Everything is read from ArchiMate® elements and relationships already in the model.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every public
name here, so `core.name`, `core.cell_text`, `core.targets`, `core.plateau_sequence` and `core.work_package_plateaus`
(read by the sibling modules through `core` and by aea_diagrams.py and aea_publish.py through `diagram_core()`),
`report_markdown`, `render`, `publish` and the CLI work as before.
"""

from __future__ import annotations

from collections import defaultdict, deque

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


# ---------------------------------------------------------------- render


def name(model: core.Model, eid: str) -> str:
    return model.elements[eid].get("name") or eid


def attribute_parts(item: dict) -> list[str]:
    """`key: value` texts for a view; `baseline_maturity` and `target_maturity` together read as one `maturity: a → b`."""
    values = core.attributes_of(item)
    parts = []
    if "baseline_maturity" in values and "target_maturity" in values:
        parts.append(f"maturity: {core.attribute_value(values.pop('baseline_maturity'))} → {core.attribute_value(values.pop('target_maturity'))}")
    return parts + [f"{k}: {core.attribute_value(v)}" for k, v in values.items()]


def render_capability_map(model: core.Model, pack: core.RulePack) -> str:
    caps = [e for e, el in model.elements.items() if core.archimate_type(el, pack) == "Capability"]
    children, has_parent, realizers = defaultdict(list), set(), defaultdict(list)
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if s in caps and t in caps and rel.get("type") in {"composition", "aggregation"}:
            children[s].append(t)
            has_parent.add(t)
        if t in caps and s in model.elements and rel.get("type") == "realization" and not core.plans_change(model, pack, rel):
            realizers[t].append(s)
    owned = core.owners(model, pack)
    lines = ["# Capability map", "", core.GENERATED_NOTE.format(command="render"), ""]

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


def render_value_streams(model: core.Model, pack: core.RulePack) -> str:
    parents = core.value_stream_parents(model, pack)
    stages, serving = defaultdict(list), defaultdict(list)
    for stage, parent in parents.items():
        stages[parent].append(stage)
    for rel in model.relationships:
        s, t = core.ends(model, rel)
        if s and t and rel.get("type") == "serving" and core.archimate_type(s, pack) == "Capability":
            serving[t["id"]].append(s["id"])
    streams = [e for e, el in model.elements.items() if core.archimate_type(el, pack) == "Value Stream" and e not in parents]
    lines = ["# Value streams", "", core.GENERATED_NOTE.format(command="render"), ""]
    for vs in sorted(streams, key=lambda v: name(model, v)):
        lines += [f"## {name(model, vs)} `{vs}`", ""]
        ordered = sorted(stages[vs], key=lambda s: (model.elements[s].get("order", 10**6), name(model, s)))
        if not ordered:
            lines += ["No stages modelled.", ""]
            continue
        described = any(core.attributes_of(model.elements[s]) for s in ordered)  # a stage's stakeholders, value items and the like
        lines += ["| # | Stage | Enabling capabilities |" + (" Stage attributes |" if described else ""), "|---|---|---|" + ("---|" if described else "")]
        for i, stage in enumerate(ordered, 1):
            caps = ", ".join(name(model, c) for c in serving[stage]) or "**none**"
            notes = f" {cell_text('; '.join(attribute_parts(model.elements[stage])))} |" if described else ""
            lines.append(f"| {model.elements[stage].get('order', i)} | {name(model, stage)} `{stage}` | {caps} |{notes}")
        lines.append("")
    if not streams:
        lines.append("No value streams modelled yet.")
    return "\n".join(lines) + "\n"


def render_ownership(model: core.Model, pack: core.RulePack) -> str:
    owned = core.owners(model, pack)
    by_unit = defaultdict(list)
    for cap, units in owned.items():
        for unit in units:
            by_unit[unit].append(cap)
    units = [e for e, el in model.elements.items() if el.get("type") == "Organization Unit"]
    lines = ["# Capability ownership", "", core.GENERATED_NOTE.format(command="render"), "", "| Organization Unit | Owns |", "|---|---|"]
    for unit in sorted(units, key=lambda u: name(model, u)):
        caps = ", ".join(sorted(name(model, c) for c in by_unit[unit])) or "nothing yet"
        lines.append(f"| {name(model, unit)} `{unit}` | {caps} |")
    orphans = [e for e, el in model.elements.items() if core.archimate_type(el, pack) == "Capability" and not owned[e]]
    if orphans:
        lines += ["", "## Capabilities with no owner", ""] + [f"- {name(model, c)} `{c}`" for c in sorted(orphans)]
    return "\n".join(lines) + "\n"


def render_motivation_trace(model: core.Model, pack: core.RulePack) -> str:
    steps, anchors = core.trace_edges(model, pack), core.trace_anchors(pack)
    lines = ["# Motivation trace", "", core.GENERATED_NOTE.format(command="render"), "", "Each capability and value stream with the nearest motivation element it traces to.", "", "| Element | Kind | Traces to |", "|---|---|---|"]
    for eid, el in sorted(model.elements.items(), key=lambda kv: (core.archimate_type(kv[1], pack) or "", kv[1].get("name", ""))):
        if core.archimate_type(el, pack) not in {"Capability", "Value Stream"}:
            continue
        found = core.nearest_motivation(model, pack, eid, steps, anchors)
        trace = ", ".join(f"{name(model, a)} ({model.elements[a]['type']})" for a in found) or "**untraced**"
        lines.append(f"| {name(model, eid)} `{eid}` | {el['type']} | {trace} |")
    return "\n".join(lines) + "\n"


# GAP_MATRIX_TYPES and GAP_MATRIX_MAX live in aea_portfolio.py; this module reads them through `core`.


def capability_parents(model: core.Model, pack: core.RulePack) -> dict[str, str]:
    parents = {}
    for rel in model.relationships:
        s, t = core.ends(model, rel)
        if s and t and rel.get("type") in {"composition", "aggregation"} and core.archimate_type(s, pack) == core.archimate_type(t, pack) == "Capability":
            parents[t["id"]] = s["id"]
    return parents


def roadmap_groups(model: core.Model, pack: core.RulePack) -> dict[str, list[str]]:
    """Each changed element under the top-level capability it is closest to."""
    steps = core.trace_edges(model, pack)
    for rel in model.relationships:
        s, t = core.ends(model, rel)
        if s and t and not core.plans_change(model, pack, rel) and (rel.get("type") == "assignment" or (rel.get("type") == "association" and rel.get("label") == "owns")):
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
            if core.archimate_type(model.elements[node], pack) == "Capability":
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


def gap_matrix(model: core.Model, ids: list[str]) -> list[str]:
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


def render_gap_analysis(model: core.Model, pack: core.RulePack) -> str:
    lines = ["# Gap analysis", "", core.GENERATED_NOTE.format(command="render"), "", "Baseline to target, in the TOGAF® gap matrix layout: baseline elements are rows, target elements columns. Elements with no `gap` are not assessed and stay out of the matrix.", ""]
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
        if len(assessed) <= core.GAP_MATRIX_MAX:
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
    return core.repair_text(text).replace("|", "\\|").replace("\n", " ")


def linked_ids(model: core.Model, pack: core.RulePack, eid: str, relationship: str, direction: str, other=None, label=None) -> list[tuple[str, dict]]:
    """(other id, relationship) pairs one step from `eid`, sorted by the other end's name."""
    found = []
    for rel in model.relationships:
        if rel.get("type") != relationship or (label is not None and rel.get("label") != label):
            continue
        near, far = (rel.get("source"), rel.get("target")) if direction == "out" else (rel.get("target"), rel.get("source"))
        if near == eid and far in model.elements and (other is None or core.matches(model.elements[far], other, pack)):
            found.append((far, rel))
    return sorted(found, key=lambda pair: (name(model, pair[0]), pair[0], pair[1].get("access") or ""))


def render_pack_view(model: core.Model, pack: core.RulePack, view: dict) -> str:
    """A rule pack `views` entry: a catalog (one row per element) or a matrix (rows against columns)."""
    by_name = lambda ids: sorted(ids, key=lambda e: (name(model, e), e))
    rows = by_name(e for e, el in model.elements.items() if core.matches(el, view["rows"], pack))
    lines = [f"# {view['title']}", "", core.GENERATED_NOTE.format(command="render"), ""]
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
                    value = core.attributes_of(el).get(column["attribute"])
                    cells.append(cell_text(core.attribute_value(value)) if value is not None else "")
                elif "field" in column:
                    cells.append(cell_text(eid if column["field"] == "id" else el.get(column["field"]) or ""))
                else:
                    pairs = linked_ids(model, pack, eid, column["relationship"], column["direction"], column["other"], column.get("label"))
                    cells.append(", ".join(dict.fromkeys(cell_text(name(model, o)) for o, _ in pairs)))
            lines.append("| " + " | ".join(cells) + " |")
        return "\n".join(lines) + "\n"
    cols = by_name(e for e, el in model.elements.items() if core.matches(el, view["columns"], pack))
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
                    access = core.ACCESS_TYPES.get(rel.get("access") or "access") if view.get("cell") == "access" and len(path) == 1 else None
                    marks[(eid, o)].add({"Access": "A", "Read": "R", "Write": "W", "ReadWrite": "RW"}[access] if access else "x")
    lines += ["| | " + " | ".join(f"{cell_text(name(model, c))} `{c}`" for c in cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for eid in rows:
        lines.append(f"| {cell_text(name(model, eid))} `{eid}` | " + " | ".join("/".join(sorted(marks[(eid, c)])) for c in cols) + " |")
    if view.get("cell") == "access":
        lines += ["", "A access (mode not stated), R read, W write, RW read and write."]
    return "\n".join(lines) + "\n"


def has_attributes(model: core.Model) -> bool:
    return any(core.attributes_of(item) for item in list(model.elements.values()) + model.relationships)


def render_attributes(model: core.Model, pack: core.RulePack) -> str:
    """Every element and relationship `attributes` value, so none is lost between the YAML and the review board."""
    lines = ["# Attributes", "", core.GENERATED_NOTE.format(command="render"), "",
             "Every `attributes` value in the model: elements by type, then relationships. The ArchiMate® export carries the same values as properties.", ""]
    described = sorted((e for e, el in model.elements.items() if core.attributes_of(el)), key=lambda e: (model.elements[e]["type"], name(model, e), e))
    if described:
        lines += ["## Elements", ""]
        for togaf in dict.fromkeys(model.elements[e]["type"] for e in described):
            lines += [f"### {togaf}", "", "| Element | Attribute | Value |", "|---|---|---|"]
            for eid in (e for e in described if model.elements[e]["type"] == togaf):
                for key, value in core.attributes_of(model.elements[eid]).items():
                    lines.append(f"| {cell_text(name(model, eid))} `{eid}` | {cell_text(key)} | {cell_text(core.attribute_value(value))} |")
            lines.append("")
    rels = sorted((r for r in model.relationships if core.attributes_of(r)), key=lambda r: (r["source"], r["type"], r["target"], r.get("label") or ""))
    if rels:
        lines += ["## Relationships", "", "| Relationship | Attribute | Value |", "|---|---|---|"]
        for rel in rels:
            end = lambda e: f"{cell_text(name(model, e))} `{e}`" if e in model.elements else f"`{e}`"
            text = f"{end(rel['source'])} -[{rel['type']}{': ' + cell_text(rel['label']) if rel.get('label') else ''}]-> {end(rel['target'])}"
            for key, value in core.attributes_of(rel).items():
                lines.append(f"| {text} | {cell_text(key)} | {cell_text(core.attribute_value(value))} |")
        lines.append("")
    if not (described or rels):
        lines.append("No element or relationship carries `attributes` yet.")
    return "\n".join(lines).rstrip("\n") + "\n"


# ---------------------------------------------------------------- Phase E/F views


def of_type(model: core.Model, pack: core.RulePack, eid: str, kind: str) -> bool:
    return core.archimate_type(model.elements[eid], pack) == kind


def plateau_sequence(model: core.Model, pack: core.RulePack) -> list[str]:
    """Plateaus in migration order: by `order` where set, then along `triggering`, then by name."""
    return triggering_order(model, [e for e in model.elements if of_type(model, pack, e, "Plateau")])


def triggering_order(model: core.Model, ids: list[str]) -> list[str]:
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


def targets(model: core.Model, pack: core.RulePack, eid: str, relationships: tuple, direction: str = "out", kinds: tuple | None = None) -> list[str]:
    found = []
    for relationship in relationships:
        found += [o for o, _ in linked_ids(model, pack, eid, relationship, direction) if kinds is None or core.archimate_type(model.elements[o], pack) in kinds]
    return list(dict.fromkeys(found))


def names_of(model: core.Model, ids) -> str:
    return ", ".join(f"{cell_text(name(model, e))} `{e}`" for e in ids)


def baseline_plateau(model: core.Model, pack: core.RulePack, sequence: list[str], holds: dict[str, set]) -> str | None:
    """The first Plateau in migration order when it is a baseline: there is a later one, and it holds no `new` element."""
    if len(sequence) < 2 or any(model.elements[e].get("gap") == "new" for e in holds[sequence[0]]):
        return None
    return sequence[0]


def arrival_plateau(model: core.Model, eid: str, sequence: list[str], holds: dict[str, set], baseline: str | None) -> str | None:
    """The Plateau where a change to `eid` lands. An eliminated element is gone in the Plateau after the last one
    holding it; any other lands in the first Plateau holding it other than the baseline, which holds the element
    before the change (an enhanced element sits in both)."""
    holding = [p for p in sequence if eid in holds[p]]
    if model.elements[eid].get("gap") == "eliminated":
        after = sequence.index(holding[-1]) + 1 if holding else len(sequence)
        return sequence[after] if after < len(sequence) else None
    return next((p for p in holding if p != baseline), None)


def work_package_plateaus(model: core.Model, pack: core.RulePack, sequence: list[str]) -> dict[str, str | None]:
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


def delivered(model: core.Model, pack: core.RulePack) -> set[str]:
    """Elements a Work Package reaches: through a Deliverable that realizes them, or a Gap both are associated with."""
    reached = set()
    for wp in (e for e in model.elements if of_type(model, pack, e, "Work Package")):
        for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
            reached |= set(targets(model, pack, d, ("realization",)))
        for gap in targets(model, pack, wp, ("association",), "out", ("Gap",)) + targets(model, pack, wp, ("association",), "in", ("Gap",)):
            reached |= set(targets(model, pack, gap, ("association",), "out") + targets(model, pack, gap, ("association",), "in"))
    return reached


def render_roadmap(model: core.Model, pack: core.RulePack) -> str:
    sequence = plateau_sequence(model, pack)
    placed = work_package_plateaus(model, pack, sequence)
    lines = ["# Migration roadmap", "", core.GENERATED_NOTE.format(command="render"), "",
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


def render_gaps(model: core.Model, pack: core.RulePack) -> str:
    sequence = plateau_sequence(model, pack)
    rank = {p: i for i, p in enumerate(sequence)}
    lines = ["# Gaps", "", core.GENERATED_NOTE.format(command="render"), "",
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

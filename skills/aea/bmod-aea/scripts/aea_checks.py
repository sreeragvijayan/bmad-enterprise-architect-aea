#!/usr/bin/env python3
"""aea_checks: the `check` command and its check engine, for `aea_model.py`.

`check_elements` and `check_relationships` validate each element and relationship against the rule pack: TOGAF®
entity types, their layer files and `source` tracing, and every ArchiMate® relationship against the pack's allowing and
phase-forbidding rules. `check_gaps`, `check_initiative_tags`, `check_initiative_collisions`, `check_plateau_sequence`,
`check_flow_relationships` (typed `flow` attributes and hop latency budgets), `check_plateau_transitions` and
`check_s2e_state` add the model-wide checks; `check_completeness` runs a phase's completeness checks (the built-in ones
and the rule pack's generic `related` and `reaches` checks) inside the tailored scope, and `prior_phase_findings` rolls
up the earlier phases' warnings. `run_checks` runs them all, `run_check` is the `check` command and `report_markdown`
writes its report. The trace helpers (`value_stream_parents`, `owners`, `trace_edges`, `nearest_motivation`,
`trace_anchors`, `eliminated`, `matches`), the initiative helpers (`initiative_touches`, `realized_by_work_package`,
`work_package_dependencies`) and the flow helpers (`duration_ms`, `flow_attributes`, `hop_ms`, `budget_of`) live here
too.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every name
here, so `core.run_checks`, `core.finding_key`, `core.latest_phase`, `core.scoped_load`, `core.owners`,
`core.trace_edges` and the other helpers (read by the sibling modules through `core`), `main`'s `check` dispatch and
the CLI work as before.
"""

from __future__ import annotations

import json
import re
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
    """Hands this module the aea_model helpers and constants it uses: its globals() (read live) or any namespace object."""
    global core
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace


# ---------------------------------------------------------------- check


def check_elements(model: core.Model, pack: core.RulePack, phase: str | None, findings: list):
    untraced = "error" if phase and "source-traced" in pack.completeness(phase) else "warning"
    for eid, element in model.elements.items():
        file, togaf = element["_file"], element["type"]
        if not element.get("name"):
            findings.append(core.finding("error", "schema", "element has no `name`", file=file, element=eid))
        if togaf in pack.unmapped:
            entry = pack.unmapped[togaf]
            findings.append(core.finding("error", "unmapped-entity", f"{togaf} has no ArchiMate® element type; model it as {entry['model_as']}", file=file, element=eid, rule_id=entry["id"], unverified_rule=not core.settled(entry)))
            continue
        entry = pack.elements.get(togaf)
        if entry is None:
            findings.append(core.finding("error", "unknown-type", f"{togaf!r} is not a TOGAF® entity type in the rule pack", file=file, element=eid))
            continue
        if entry["layer"] != element["_layer"]:
            findings.append(core.finding("error", "wrong-layer", f"{togaf} belongs in {entry['layer']}.yaml, not {element['_layer']}.yaml", file=file, element=eid))
        spec = pack.phases.get(phase) or {}
        if spec.get("source_pattern") and element.get("source") and "source-traced" in pack.completeness(phase) and core.in_phase(spec, element) and not spec["source_pattern"].match(str(element["source"]).strip()):
            findings.append(core.finding("error", "source-traced", f"`source` {element['source']!r} must be {spec['source_hint']}", file=file, element=eid))
        if not element.get("source") and not core.out_of_domain(model, pack, eid):
            findings.append(core.finding(untraced, "source-traced", "element has no `source` tracing it to the input", file=file, element=eid))


def check_relationships(model: core.Model, pack: core.RulePack, phase: str | None, findings: list):
    for rel in model.relationships:
        file = rel["_file"]
        label = f"{rel.get('source')} -[{rel.get('type')}]-> {rel.get('target')}"
        source, target = core.ends(model, rel)
        if rel.get("type") not in core.RELATIONSHIP_TYPES:
            findings.append(core.finding("error", "schema", f"{label}: unknown relationship type", file=file, relationship=label))
            continue
        missing = [end for end, el in (("source", source), ("target", target)) if el is None]
        if missing:
            findings.append(core.finding("error", "dangling", f"{label}: {' and '.join(missing)} not found in the model", file=file, relationship=label))
            continue
        if source["_layer"] != rel["_layer"]:
            findings.append(core.finding("warning", "relationship-file", f"{label}: kept in {file} but its source is in {source['_file']}", file=file, relationship=label))
        s_type, t_type = core.archimate_type(source, pack), core.archimate_type(target, pack)
        if s_type is None or t_type is None:
            continue  # reported by check_elements
        if phase:
            forbidden = pack.forbidding_rule(phase, s_type, rel["type"], t_type)
            if forbidden:
                findings.append(core.finding("error", f"phase-{phase}-forbidden", f"{label}: {forbidden['why']}", file=file, relationship=label, rule_id=forbidden["id"], unverified_rule=not core.settled(forbidden)))
                continue
        allowed = pack.allowing_rule(s_type, rel["type"], t_type, source["_layer"])
        if allowed is None:
            hint, allowed_types, reverse_types = _relationship_hint(pack, s_type, t_type, source["_layer"], target["_layer"])
            findings.append(core.finding("error", "not-in-rule-pack", f"{label}: {s_type} -[{rel['type']}]-> {t_type} is not in the rule pack; if it is a valid ArchiMate® 3.2 relationship, add it to the pack with its rationale and sign-off. {hint}",
                                         file=file, relationship=label, allowed_types=allowed_types, reverse_allowed_types=reverse_types or None))
        elif not core.settled(allowed):
            findings.append(core.finding("info", "unverified-rule", f"{label}: allowed by rule {allowed['id']}, not yet signed off ({allowed['rationale']})", file=file, relationship=label, rule_id=allowed["id"], unverified_rule=True))


def _relationship_hint(pack: core.RulePack, s_type: str, t_type: str, s_layer: str, t_layer: str) -> tuple[str, list, list]:
    """Stage 2.4: (hint text, allowed types source->target, allowed types target->source) for a `not-in-rule-pack` finding."""
    allowed = pack.allowed_relationship_types(s_type, t_type, s_layer)
    reverse = pack.allowed_relationship_types(t_type, s_type, t_layer)
    if allowed:
        return f"Allowed from {s_type} to {t_type}: {', '.join(allowed)}.", allowed, reverse
    hint = f"No direct relationship from {s_type} to {t_type} is allowed by the rule pack;"
    if reverse:
        hint += f" check the direction ({t_type} to {s_type} allows: {', '.join(reverse)}) or connect them through an intermediate element."
    else:
        hint += " check the direction or connect them through an intermediate element."
    return hint, allowed, reverse


def value_stream_parents(model: core.Model, pack: core.RulePack) -> dict[str, str]:
    parents = {}
    for rel in model.relationships:
        s, t = core.ends(model, rel)
        if s and t and rel.get("type") == "composition" and core.archimate_type(s, pack) == "Value Stream" and core.archimate_type(t, pack) == "Value Stream":
            parents[t["id"]] = s["id"]
    return parents


def owners(model: core.Model, pack: core.RulePack) -> dict[str, list[str]]:
    owned = defaultdict(list)
    for rel in model.relationships:
        s, t = core.ends(model, rel)
        if s and t and rel.get("type") == "association" and rel.get("label") == "owns" and s.get("type") == "Organization Unit" and core.archimate_type(t, pack) == "Capability":
            owned[t["id"]].append(s["id"])
    return owned


def trace_edges(model: core.Model, pack: core.RulePack) -> dict[str, set]:
    """Directed steps that carry a motivation trace; associations carry none."""
    steps = defaultdict(set)
    for rel in model.relationships:
        s, t = core.ends(model, rel)
        if not (s and t) or core.plans_change(model, pack, rel):
            continue
        kind = rel.get("type")
        if kind in {"realization", "influence"}:
            steps[s["id"]].add(t["id"])
        elif kind in {"composition", "aggregation"}:
            steps[s["id"]].add(t["id"])
            steps[t["id"]].add(s["id"])
        elif kind == "serving" and core.archimate_type(s, pack) == "Capability" and core.archimate_type(t, pack) == "Value Stream":
            steps[t["id"]].add(s["id"])
    return steps


def nearest_motivation(model: core.Model, pack: core.RulePack, start: str, steps, anchors: set) -> list[str]:
    seen, queue, found, depth_found = {start}, deque([(start, 0)]), [], None
    while queue:
        node, depth = queue.popleft()
        if depth_found is not None and depth > depth_found:
            break
        if node != start and core.archimate_type(model.elements[node], pack) in anchors:
            found.append(node)
            depth_found = depth
            continue
        for nxt in sorted(steps[node]):
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, depth + 1))
    return found


def trace_anchors(pack: core.RulePack, phase: str = "b") -> set:
    checks = pack.completeness(phase)
    rule = checks.get("motivation-trace") or checks.get("vision-traced") or {}
    return set(rule.get("trace_to") or ["Driver", "Goal", "Outcome"])


def eliminated(model: core.Model, eid: str) -> bool:
    return model.elements[eid].get("gap") == "eliminated"


def check_gaps(model: core.Model, pack: core.RulePack, findings: list):
    """Target-state elements that rely only on elements being eliminated."""
    served, realized, parent_cap = defaultdict(list), defaultdict(list), {}
    for rel in model.relationships:
        s, t = core.ends(model, rel)
        if not (s and t) or core.plans_change(model, pack, rel):
            continue
        s_kind, t_kind = core.archimate_type(s, pack), core.archimate_type(t, pack)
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
            findings.append(core.finding("warning", "gap-consistency", "every capability serving this stage is eliminated", file=el["_file"], element=eid))
        if realized[eid] and all(eliminated(model, r) for r in realized[eid]):
            findings.append(core.finding("warning", "gap-consistency", "every element realizing this capability is eliminated", file=el["_file"], element=eid))
        if eid in parent_cap and eliminated(model, parent_cap[eid]):
            findings.append(core.finding("warning", "gap-consistency", f"its parent capability {parent_cap[eid]} is eliminated", file=el["_file"], element=eid))


def check_initiative_tags(model: core.Model, findings: list):
    """With an `initiatives` registry, every initiative an item is tagged with must be in it."""
    if not model.initiatives:
        return
    items = ([(el, {"element": eid}) for eid, el in model.elements.items()]
             + [(r, {"relationship": f"{r['source']} -[{r['type']}]-> {r['target']}"}) for r in model.relationships]
             + [(q, {"element": q["about"]}) for q in model.open_questions])
    for item, where in items:
        unknown = [i for i in core.initiatives_of(item) if i not in model.initiatives]
        if unknown:
            findings.append(core.finding("warning", "initiative-unknown", f"tagged with {', '.join(unknown)}, not in the `initiatives` registry of {core.MANIFEST_FILE}",
                                    file=item.get("_file") or item.get("file"), hint=f"Add {'them' if len(unknown) > 1 else 'it'} to {core.MANIFEST_FILE} with a status and owner, or fix the tag.", **where))


def realized_by_work_package(model: core.Model, pack: core.RulePack, wp: str) -> list[tuple[str, str]]:
    """(element, deliverable or gap) pairs a Work Package reaches: through a Deliverable that realizes the element, or a Gap
    both are associated with. Implementation and motivation elements are left out: planning and why, not change."""
    reached = []
    for d in core.targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
        reached += [(t, d) for t in core.targets(model, pack, d, ("realization",))]
    for gap in core.targets(model, pack, wp, ("association",), "out", ("Gap",)) + core.targets(model, pack, wp, ("association",), "in", ("Gap",)):
        reached += [(t, gap) for t in core.targets(model, pack, gap, ("association",), "out") + core.targets(model, pack, gap, ("association",), "in")]
    return [(e, via) for e, via in reached if core.archimate_type(model.elements[e], pack) not in core.IMPLEMENTATION_TYPES and model.elements[e].get("_layer") != "motivation"]


def initiative_touches(model: core.Model, pack: core.RulePack) -> dict[str, dict[str, set]]:
    """For each element, the initiatives that change it and how: it is tagged with one and `enhanced` or `eliminated`;
    a relationship labelled `replaces`, `retires` or `modifies` from an element of one points at it; or a Work Package of
    one delivers it, through a Deliverable or a Gap."""
    touches = defaultdict(lambda: defaultdict(set))
    for eid, el in model.elements.items():
        if el.get("gap") in ("enhanced", "eliminated"):
            for i in core.initiatives_of(el):
                touches[eid][i].add("retires it" if el["gap"] == "eliminated" else "modifies it")
    for rel in model.relationships:
        s, t = core.ends(model, rel)
        if s and t and str(rel.get("label") or "").strip().lower() in core.CHANGE_LABELS:
            for i in core.initiatives_of(rel) or core.initiatives_of(s):
                touches[t["id"]][i].add(f"{str(rel['label']).strip().lower()} it through `{s['id']}`")
    for wp in sorted(e for e in model.elements if core.of_type(model, pack, e, "Work Package")):
        for e, via in realized_by_work_package(model, pack, wp):
            for i in core.initiatives_of(model.elements[wp]) or core.initiatives_of(model.elements[via]):
                touches[e][i].add(f"schedules Work Package `{wp}`")
    return touches


def check_initiative_collisions(model: core.Model, pack: core.RulePack, findings: list):
    """Two or more initiatives changing the same capability, application, technology node or baseline element: a
    warning when at least two are active, else (a completed or proposed one among them) an info. Judged on the whole
    model; a scoped copy reports only the collisions its initiative is part of."""
    whole = model.full or model
    scope = (model.initiative or {}).get("id")
    for eid, by_initiative in sorted(initiative_touches(whole, pack).items()):
        el = whole.elements[eid]
        if len(by_initiative) < 2 or (scope and scope not in by_initiative):
            continue
        if not (core.archimate_type(el, pack) in core.COLLISION_TYPES or el.get("gap") != "new"):
            continue
        ids = sorted(by_initiative)
        statuses = {i: core.initiative_status(whole, i) for i in ids}
        active = [i for i in ids if statuses[i] == "active"]
        parts = [f"`{i}` ({statuses[i]}) {' and '.join(sorted(by_initiative[i]))}" for i in ids]
        severity = "warning" if len(active) >= 2 else "info"
        hint = ("Agree which initiative owns the change: sequence their Work Packages with a `triggering` between them, merge the work into one "
                "initiative, or record the decision as an open question for the architecture review board." if severity == "warning" else
                "One of them is not active; confirm the later change builds on the earlier one, then retag or close the finished initiative.")
        findings.append(core.finding(severity, "initiative-collision", f"{len(ids)} initiatives change this {el['type']}: " + "; ".join(parts),
                                file=el["_file"], element=eid, initiatives=ids, hint=hint))


def work_package_dependencies(model: core.Model, pack: core.RulePack) -> list[tuple[str, str, str]]:
    """(before, after, how) for each Work Package that must come before another: it triggers or flows to it, or the
    other is associated with a Deliverable it realizes (takes that Deliverable as an input). In model order."""
    is_wp = lambda e: e in model.elements and core.of_type(model, pack, e, "Work Package")
    found = {}
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if rel.get("type") in ("triggering", "flow") and is_wp(s) and is_wp(t) and s != t:
            found.setdefault((s, t), "triggers" if rel["type"] == "triggering" else "flows to")
    for wp in (e for e in model.elements if is_wp(e)):
        for d in core.targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
            for user in core.targets(model, pack, d, ("association",), "out") + core.targets(model, pack, d, ("association",), "in"):
                if is_wp(user) and user != wp:
                    found.setdefault((wp, user), f"feeds Deliverable `{d}` to")
    return [(a, b, how) for (a, b), how in found.items()]


def check_plateau_sequence(model: core.Model, pack: core.RulePack, findings: list):
    """A Work Package that comes before another (triggers it, flows to it, or feeds it a Deliverable) but completes
    towards a later Plateau than it. Judged on the whole model; a scoped copy reports those touching its scope."""
    whole = model.full or model
    sequence = core.plateau_sequence(whole, pack)
    if len(sequence) < 2:
        return
    placed, rank = core.work_package_plateaus(whole, pack, sequence), {p: i for i, p in enumerate(sequence)}
    for a, b, how in sorted(work_package_dependencies(whole, pack)):
        if model.full is not None and a not in model.elements and b not in model.elements:
            continue
        pa, pb = placed.get(a), placed.get(b)
        if pa and pb and rank[pa] > rank[pb]:
            findings.append(core.finding(
                "warning", "plateau-sequence",
                f"`{a}` {how} `{b}`, but `{a}` completes towards Plateau `{pa}` (#{rank[pa] + 1}), after `{b}`'s Plateau `{pb}` (#{rank[pb] + 1})",
                file=whole.elements[a]["_file"], element=a, relationship=f"{a} -> {b}",
                hint=f"Move `{a}`'s Deliverables to Plateau `{pb}` or earlier, move `{b}` later, or drop the dependency if `{b}` does not need `{a}` first."))


# Typed `flow` attributes: each typed key, then the aliases read when it is absent, first present wins.
FLOW_ATTRIBUTE_ALIASES = {
    "message_key": ("message_key", "message_type", "message", "topic"),
    "contract_id": ("contract_id", "contract"),
    "latency_budget": ("latency_budget", "latency_budget_ms", "hop_latency_ms", "hop_latency"),
}
HOP_LATENCY_KEYS = ("latency_ms", "hop_latency_ms", "hop_latency")  # a flow's own hop latency, first present wins
BUDGET_KEYS = ("latency_budget_ms", "max_latency_ms", "target_latency_ms", "latency_budget")  # an end-to-end budget
CONTRACT_PREFIX = "ar-"
HOP_WALK_LIMIT = 20000  # path expansions per budget, so a dense flow graph cannot stall `check`
_DURATION = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*(ms|s)?\s*$", re.IGNORECASE)


def duration_ms(value) -> float | None:
    """A latency as milliseconds: a number (taken as ms), or text such as `250`, `250ms`, `250 ms` or `1.5s`; None when
    it does not parse (booleans, lists, other units)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = _DURATION.match(value)
        if m:
            return float(m.group(1)) * (1000.0 if (m.group(2) or "ms").lower() == "s" else 1.0)
    return None


def first_present(attrs: dict, keys: tuple):
    """(key, value) for the first of `keys` set in `attrs`, else (None, None)."""
    return next(((k, attrs[k]) for k in keys if k in attrs), (None, None))


def flow_attributes(rel: dict) -> dict:
    """A `flow` relationship's typed attributes, aliases resolved: `message_key` and `contract_id` as given, and
    `latency_budget` in milliseconds (None when absent or unparseable). Empty for any other relationship type."""
    if rel.get("type") != "flow":
        return {}
    attrs = core.attributes_of(rel)
    typed = {}
    for key in ("message_key", "contract_id"):
        _, value = first_present(attrs, FLOW_ATTRIBUTE_ALIASES[key])
        if value is not None:
            typed[key] = value
    _, budget = first_present(attrs, FLOW_ATTRIBUTE_ALIASES["latency_budget"])
    if budget is not None:
        typed["latency_budget"] = duration_ms(budget)
    return typed


def hop_ms(rel: dict) -> float:
    """A flow's hop latency in milliseconds (`latency_ms`, else `hop_latency_ms` / `hop_latency`); 0 when not stated
    or not a non-negative duration (the malformed value is reported by check_flow_relationships)."""
    _, value = first_present(core.attributes_of(rel), HOP_LATENCY_KEYS)
    ms = duration_ms(value) if value is not None else None
    return ms if ms is not None and ms >= 0 else 0.0


def budget_of(item: dict) -> tuple[str | None, float | None]:
    """(key, milliseconds) of the end-to-end latency budget an element or flow states, first of BUDGET_KEYS; the
    milliseconds are None when the value is not a positive duration."""
    key, value = first_present(core.attributes_of(item), BUDGET_KEYS)
    if key is None:
        return None, None
    ms = duration_ms(value)
    return key, (ms if ms is not None and ms > 0 else None)


def rel_label(rel: dict) -> str:
    return f"{rel.get('source')} -[{rel.get('type')}]-> {rel.get('target')}"


def known_identifiers(model: core.Model) -> set[str]:
    """Every element id and every text element attribute value (lists flattened), lower-cased: what a flow's
    `contract_id` may name."""
    found = set()
    def add(value):
        if isinstance(value, (list, tuple, set)):
            for v in value:
                add(v)
        elif isinstance(value, dict):
            for v in value.values():
                add(v)
        elif isinstance(value, str) and value.strip():
            found.add(value.strip().lower())
    for eid, el in model.elements.items():
        found.add(str(eid).strip().lower())
        add(list(core.attributes_of(el).values()))
    return found


def longest_hop_chain(out_edges: dict, start: str, allowed: set | None = None, avoid: frozenset = frozenset()) -> tuple[float, list[dict]]:
    """The slowest simple path of flows from `start` (summed hop_ms, the flows on it), each node visited at most once
    per path so a cyclic flow graph ends; `allowed` limits the nodes a path may enter and `avoid` names nodes it may
    never enter. Iterative, with a cap on path
    expansions (HOP_WALK_LIMIT)."""
    best: tuple[float, list[dict]] = (0.0, [])
    stack = [(start, 0.0, [], frozenset([start]) | avoid)]
    expansions = 0
    while stack and expansions < HOP_WALK_LIMIT:
        node, total, path, seen = stack.pop()
        expansions += 1
        if total > best[0]:
            best = (total, path)
        for rel in out_edges.get(node, ()):
            nxt = rel["target"]
            if nxt in seen or (allowed is not None and nxt not in allowed):
                continue
            stack.append((nxt, total + hop_ms(rel), path + [rel], seen | {nxt}))
    return best


def scope_members(model: core.Model, parent: str) -> set[str]:
    """`parent` and everything it composes or aggregates, transitively (cycle-safe)."""
    members, queue = {parent}, [parent]
    while queue:
        node = queue.pop()
        for rel in model.relationships:
            if rel.get("source") == node and rel.get("type") in ("composition", "aggregation") and rel.get("target") in model.elements and rel["target"] not in members:
                members.add(rel["target"])
                queue.append(rel["target"])
    return members


def check_flow_relationships(model: core.Model, findings: list):
    """Typed `flow` attributes and hop budgets. Each latency attribute on a flow must be a positive duration
    (`flow-latency`); a `contract_id` naming an `ar-` contract must match an element id or element attribute
    (`flow-contract`); and a chain of flows whose summed hop latency (`latency_ms`) exceeds the budget its parent
    element (over the flows among what it composes or aggregates, or downstream of it when it composes nothing) or
    its first flow states is reported (`flow-hop-budget`). Flows without these attributes raise nothing."""
    flows = [r for r in model.relationships if r.get("type") == "flow" and r.get("source") in model.elements and r.get("target") in model.elements]
    if not flows:
        return
    identifiers = None
    for rel in flows:
        attrs, label, file = core.attributes_of(rel), rel_label(rel), rel.get("_file")
        for key in dict.fromkeys(FLOW_ATTRIBUTE_ALIASES["latency_budget"] + BUDGET_KEYS + HOP_LATENCY_KEYS):
            if key not in attrs:
                continue
            ms = duration_ms(attrs[key])
            if ms is None or ms <= 0:
                findings.append(core.finding(
                    "warning", "flow-latency", f"{label}: `{key}` {attrs[key]!r} is not a positive duration",
                    file=file, relationship=label,
                    hint="Give a number of milliseconds greater than 0, or text such as `250ms` or `1.5s`."))
        typed = flow_attributes(rel)
        for key in ("message_key", "contract_id"):
            if key in typed and not isinstance(typed[key], (str, int, float)):
                findings.append(core.finding("warning", "flow-attribute", f"{label}: `{key}` should be a single identifier, not {type(typed[key]).__name__}", file=file, relationship=label))
        contract = typed.get("contract_id")
        if isinstance(contract, str) and contract.strip().lower().startswith(CONTRACT_PREFIX):
            if identifiers is None:
                identifiers = known_identifiers(model.full or model)
            if contract.strip().lower() not in identifiers:
                findings.append(core.finding(
                    "warning", "flow-contract", f"{label}: contract `{contract}` is not modeled: no element id or element attribute names it",
                    file=file, relationship=label,
                    hint=f"Model the contract's element or record `{contract}` in its provider's attributes (say `ar_id`), or correct the id."))

    out_edges: dict[str, list[dict]] = {}
    for rel in flows:
        out_edges.setdefault(rel["source"], []).append(rel)

    def report(total, path, budget_key, budget, **where):
        hops = " → ".join([path[0]["source"]] + [r["target"] for r in path])
        findings.append(core.finding(
            "warning", "flow-hop-budget",
            f"{where.pop('subject')}: hop latency {total:g} ms along {hops} exceeds its `{budget_key}` of {budget:g} ms",
            hop_latency_ms=total, budget_ms=budget, path=[rel_label(r) for r in path],
            hint="Cut a hop's latency, drop a hop, or raise the budget if the target has changed.", **where))

    for eid, el in model.elements.items():
        key, budget = budget_of(el)
        if key is not None and budget is None:
            findings.append(core.finding(
                "warning", "flow-latency", f"`{eid}`: `{key}` {core.attributes_of(el)[key]!r} is not a positive duration",
                file=el["_file"], element=eid, hint="Give a number of milliseconds greater than 0, or text such as `250ms` or `1.5s`."))
        if budget is None:
            continue
        members = scope_members(model, eid)
        if len(members) > 1:
            starts, allowed = sorted(n for n in members if n in out_edges), members
        else:
            starts, allowed = [eid], None
        total, path = max((longest_hop_chain(out_edges, s, allowed) for s in starts), key=lambda r: r[0], default=(0.0, []))
        if path and total > budget:
            report(total, path, key, budget, subject=f"`{eid}`", file=el["_file"], element=eid)

    for rel in flows:
        key, budget = budget_of(rel)
        if budget is None:
            continue
        rest, tail = longest_hop_chain(out_edges, rel["target"], None, frozenset([rel["source"]]))
        total, path = hop_ms(rel) + rest, [rel] + tail
        if total > budget:
            label = rel_label(rel)
            report(total, path, key, budget, subject=label, file=rel.get("_file"), relationship=label)


def matches(element: dict, names, pack: core.RulePack) -> bool:
    """A rule pack type list names TOGAF® entities (the model's `type`) or ArchiMate® elements."""
    return element.get("type") in names or core.archimate_type(element, pack) in names


def is_subject(model: core.Model, pack: core.RulePack, check: dict, eid: str) -> bool:
    """A generic check's subject: not being eliminated, of a `subject` type, and of a `subject_gap` value when one is set."""
    el = model.elements[eid]
    if eliminated(model, eid) or not matches(el, check["subject"], pack):
        return False
    return check.get("subject_gap") is None or el.get("gap") in check["subject_gap"]


def pending_or_error(model: core.Model, check: dict, eid: str, message: str, asked_about: set, findings: list):
    el = model.elements[eid]
    if check.get("pending") and eid in asked_about:
        findings.append(core.finding("warning", f"{check['check']}-pending", f"{message}; an open question about it is recorded", file=el["_file"], element=eid, rule_id=check["id"]))
    else:
        findings.append(core.finding("error", check["check"], message, file=el["_file"], element=eid, rule_id=check["id"]))


def check_related(model: core.Model, pack: core.RulePack, check: dict, asked_about: set, findings: list):
    """`kind: related`: each subject has between `min` and `max` relationships of the given type to or from `other`."""
    kinds, out = core.as_list(check["relationship"]), check["direction"] == "out"
    low, high = check.get("min", 1), check.get("max")
    linked = defaultdict(set)
    for rel in model.relationships:
        s, t = core.ends(model, rel)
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
            findings.append(core.finding("error", check["check"], f"{el['type']} has {count} of {shape} ({', '.join(sorted(linked[eid]))}); allows at most {high}", file=el["_file"], element=eid, rule_id=check["id"]))


def check_reaches(model: core.Model, pack: core.RulePack, check: dict, asked_about: set, findings: list):
    """`kind: reaches`: each subject reaches an `anchors` element along the `along` steps, in any order, within `max_steps` when set."""
    steps = defaultdict(set)
    allowed = {(s["relationship"], s["direction"]) for s in check["along"]}
    for rel in model.relationships:
        s, t = core.ends(model, rel)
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


# Built-in completeness checks that need a motivation element to reach: not run when a `lite` model leaves motivation empty.
MOTIVATION_CHECKS = ("motivation-trace", "vision-traced", "goal-driven")


def check_completeness(model: core.Model, pack: core.RulePack, phase: str, findings: list):
    """The phase's completeness checks, inside the tailored scope: findings about elements of excluded BDAT domains are
    dropped, and checks that cannot be met inside the scope are not run. Untailored, every check runs as before."""
    found: list = []
    completeness_checks(model, pack, phase, found)
    findings.extend(f for f in found if not core.out_of_domain(model, pack, f.get("element")))


def completeness_checks(model: core.Model, pack: core.RulePack, phase: str, findings: list):
    every = {name: c for name, c in pack.completeness(phase).items() if not core.check_out_of_scope(model, pack, c)}
    if "motivation" in core.lite_omitted_layers(model):
        every = {name: c for name, c in every.items() if name not in MOTIVATION_CHECKS}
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
                    findings.append(core.finding("error", "stage-ordered", "value stream stage has no `order`", file=model.elements[stage]["_file"], element=stage))
                else:
                    seen[order].append(stage)
            for order, same in seen.items():
                if len(same) > 1:
                    findings.append(core.finding("error", "stage-ordered", f"stages {', '.join(sorted(same))} share order {order}", file=model.elements[parent]["_file"], element=parent))
    if "stage-served" in checks:
        served = defaultdict(list)
        for rel in model.relationships:
            s, t = core.ends(model, rel)
            if s and t and rel.get("type") == "serving" and core.archimate_type(s, pack) == "Capability" and core.archimate_type(t, pack) == "Value Stream":
                served[t["id"]].append(s["id"])
        for stage in value_stream_parents(model, pack):
            if not served[stage] and not eliminated(model, stage):
                findings.append(core.finding("error", "stage-served", "value stream stage is served by no Capability", file=model.elements[stage]["_file"], element=stage))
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
                findings.append(core.finding("warning", "measure-pending", "Objective has no measure yet; an open question about it names who owns setting one", file=el["_file"], element=eid))
            else:
                findings.append(core.finding("error", "objective-measured", "Objective has no `measures` and no open question about it naming an `owner` for setting one", file=el["_file"], element=eid))
    if "goal-driven" in checks:
        driven, assessment_goals, assessed_drivers = set(), defaultdict(set), set()
        for rel in model.relationships:
            s, t = core.ends(model, rel)
            if not (s and t):
                continue
            kinds = (core.archimate_type(s, pack), core.archimate_type(t, pack))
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
            if core.archimate_type(el, pack) == "Goal" and not eliminated(model, eid) and eid not in driven:
                findings.append(core.finding("error", "goal-driven", "Goal is influenced by no Driver, directly or through an Assessment associated to one", file=el["_file"], element=eid))
    if "question-owned" in checks:
        for q in model.open_questions:
            if not q.get("owner"):
                findings.append(core.finding("error", "question-owned", f"open question about `{q['about']}` names no `owner`: {q['question']}", file=q["file"], element=q["about"]))
    if "phase-a-scope" in checks and not any(el["_layer"] == "business" for el in model.elements.values()):
        for eid, el in model.elements.items():
            if core.archimate_type(el, pack) == "Value Stream":
                findings.append(core.finding("error", "phase-a-scope", "Value Stream before Phase B: value streams are Phase B's work", file=el["_file"], element=eid))
        for rel in model.relationships:
            s, t = core.ends(model, rel)
            if s and t and rel.get("type") in {"composition", "aggregation"} and core.archimate_type(s, pack) == core.archimate_type(t, pack) == "Capability":
                findings.append(core.finding("error", "phase-a-scope", f"{s['id']} -[{rel['type']}]-> {t['id']}: capability decomposition is Phase B's work; keep Phase A capabilities top level", file=rel["_file"], relationship=f"{s['id']} -[{rel['type']}]-> {t['id']}"))
    owned = owners(model, pack)
    asked_about = {q["about"] for q in model.open_questions}
    steps = trace_edges(model, pack)
    anchors = trace_anchors(pack, phase)
    if "vision-traced" in checks:
        realizes_goal = set()
        for rel in model.relationships:
            s, t = core.ends(model, rel)
            if s and t and rel.get("type") == "realization" and s.get("type") == "Objective" and core.archimate_type(t, pack) == "Goal":
                realizes_goal.add(s["id"])
        for eid, el in model.elements.items():
            if eliminated(model, eid):
                continue
            if el.get("type") == "Objective" and eid not in realizes_goal:
                findings.append(core.finding("error", "vision-traced", "Objective realizes no Goal", file=el["_file"], element=eid))
            if core.archimate_type(el, pack) == "Capability" and not nearest_motivation(model, pack, eid, steps, anchors):
                findings.append(core.finding("error", "vision-traced", f"Capability reaches no {', '.join(sorted(anchors))} along realization, influence, composition or aggregation", file=el["_file"], element=eid))
    for eid, element in model.elements.items():
        if eliminated(model, eid):
            continue  # being retired: needs no owner or motivation in the target state
        kind = core.archimate_type(element, pack)
        if kind == "Capability" and "capability-owned" in checks:
            if not owned[eid] and eid in asked_about:
                findings.append(core.finding("warning", "owner-pending", "Capability has no owner yet; an open question about it is recorded", file=element["_file"], element=eid))
            elif not owned[eid]:
                findings.append(core.finding("error", "capability-owned", "Capability has no Organization Unit associated to it with label `owns`, and no open question about who should own it", file=element["_file"], element=eid))
            elif len(owned[eid]) > 1:
                findings.append(core.finding("error", "capability-owned", f"Capability has {len(owned[eid])} owners ({', '.join(owned[eid])}); give it one and assign the others to its Functions or Processes", file=element["_file"], element=eid))
        if kind in {"Capability", "Value Stream"} and "motivation-trace" in checks and not nearest_motivation(model, pack, eid, steps, anchors):
            findings.append(core.finding("error", "motivation-trace", f"{kind} reaches no {', '.join(sorted(anchors))} along realization, influence, composition, aggregation or serving", file=element["_file"], element=eid))


def finding_key(f: dict) -> tuple:
    return (f["rule"], f.get("element"), f.get("relationship"), f["message"])


def prior_phase_findings(model: core.Model, pack: core.RulePack, phase: str, findings: list) -> list[dict]:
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


def run_checks(model: core.Model, pack: core.RulePack, phase: str | None, findings: list, today=None) -> list[dict]:
    """Every check `check` runs, appended to `findings`; returns the earlier phases' warnings rolled up. `today` (default
    the system date) is the date dispensation expiry, evidence age and ADR review dates are judged against."""
    check_elements(model, pack, phase, findings)
    check_relationships(model, pack, phase, findings)
    check_gaps(model, pack, findings)
    check_initiative_tags(model, findings)
    check_initiative_collisions(model, pack, findings)
    check_plateau_sequence(model, pack, findings)
    check_flow_relationships(model, findings)
    core.check_dispensations(model, findings, today)
    check_plateau_transitions(model, pack, findings)
    findings += core.validate_evidence(model, today=today)  # none unless the model uses the v2.1 evidence fields
    findings += core.validate_adrs(model, today=today)  # none unless a layer file holds v2.1 `adrs:`
    findings += core.validate_processes(model)  # none unless a layer file holds v2.2 `processes:`
    findings += core.validate_tier_config(model)  # none unless manifest.yaml states a v2.2 `tier:` that is not valid
    findings += core.validate_decision_fields(model, today=today)  # none unless sunset dates or a stated time_disposition are present
    findings += core.alias_conflicts(model)  # v2.6.0: none unless elements carry `aliases` (aea_ingest.py)
    rolled = []
    if phase:
        check_completeness(model, pack, phase, findings)
        check_s2e_state(model, pack, phase, findings)
        rolled = prior_phase_findings(model, pack, phase, findings)
    core.apply_dispensations(model, findings, today)  # v3.1: no change unless manifest.yaml has `dispensations:` or baseline includes
    return rolled


def check_plateau_transitions(model: core.Model, pack: core.RulePack, findings: list):
    """With a configured `plateaus: multi_transition`, a roadmap going straight from Baseline to Target (two Plateaus,
    no Transition Architecture between) is noted (info). `single_target` allows that roadmap; untailored, nothing."""
    t = core.tailoring_of(model)
    if not t["configured"] or t["plateaus"] != "multi_transition":
        return
    sequence = core.plateau_sequence(model.full or model, pack)
    if len(sequence) == 2 and any(core.of_type(model, pack, e, "Work Package") for e in model.elements):
        first, last = sequence
        findings.append(core.finding("info", "plateau-transition", f"the roadmap goes straight from Plateau `{first}` to `{last}` with no Transition Architecture "
                                "between; the tailoring asks for `plateaus: multi_transition` (set `single_target` if one step is intended)",
                                file=model.elements[last]["_file"], element=last))


def check_s2e_state(model: core.Model, pack: core.RulePack, phase: str, findings: list):
    """Elements still in `draft` S2E state: allowed through the early phases; a warning from Phases E and F on, where the
    transition and governance work needs confirmed architecture."""
    if phase not in core.S2E_LATE_PHASES:
        return
    for eid in core.draft_elements(model, pack):
        findings.append(core.finding("warning", "s2e-draft", f"element is still in draft S2E state at Phase {phase.upper()}; confirm it (`s2e_state: confirmed`) "
                                "before the transition and governance gates", file=model.elements[eid]["_file"], element=eid))


def latest_phase(model: core.Model, pack: core.RulePack) -> str | None:
    """The latest ADM phase whose layer the model holds (`ef` for implementation.yaml down to `preliminary` for
    motivation.yaml alone, `a` when none), the phase a model is judged by; None when the rule pack lacks it."""
    phase = next((p for layer, p in core.LATEST_PHASE_LAYERS if layer in model.files), "a")
    return phase if phase in pack.phases else None


def scoped_load(args, require_clean: bool = False):
    """`load`, then the model cut to `--initiative` when one is given. Schema errors anywhere in the repository are kept
    (a scoped run must not hide a broken file); the registry and scope are resolved only when the load succeeds."""
    pack, model, findings = core.load(args.repository, args.rule_pack)
    initiative = getattr(args, "initiative", None)
    if initiative and not (require_clean and any(f["severity"] == "error" for f in findings)):
        model = core.scope_to_initiative(model, initiative)
    return pack, model, findings


def run_check(args) -> int:
    pack, model, findings = scoped_load(args)
    core.require_phase(pack, args.phase)
    prior = run_checks(model, pack, args.phase, findings)
    findings, upstream = core.split_upstream_findings(model, findings)
    prior, upstream_prior = core.split_upstream_findings(model, prior)
    by_status = {status: sum(1 for _, entry in pack.entries() if entry["status"] == status) for status in core.RULE_STATUSES}
    unverified = by_status["unverified"]
    gap_counts = {status: sum(1 for el in model.elements.values() if el.get("gap") == status) for status in core.GAP_STATUSES}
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
    if core.tailoring_summary(model):
        result["tailoring"] = core.tailoring_summary(model)
    core.manifest_summary(model, result)
    core.dispensation_summary(model, result, findings)
    if model.includes:
        result["counts"]["upstream_elements"] = sum(1 for el in model.elements.values() if el.get("_included"))
        result["upstream_findings"] = upstream + upstream_prior
    core.with_pack_warning(result, pack)
    if args.report:
        try:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(report_markdown(result), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise core.InputError(f"cannot write report {args.report}: {exc}") from exc
        result["report"] = args.report
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def report_markdown(result: dict) -> str:
    c = result["counts"]
    lines = [
        "# Architecture check report", "", core.GENERATED_NOTE.format(command="check"), "",
        f"- Phase: {result['phase'] or 'none (schema and relationships only)'}",
    ] + ([f"- Initiative scope: {core.initiative_label(result['initiative'])}; shared enterprise elements plus those tagged for it"] if result.get("initiative") else []) + [
        f"- Result: {'pass' if result['ok'] else 'FAIL'}: {c['error']} errors, {c['warning']} warnings"
        + (f", plus {c['prior_phase_warnings']} open warnings from earlier phases" if c.get("prior_phase_warnings") else ""),
        f"- Model: {c['elements']} elements, {c['relationships']} relationships, {c['open_questions']} open questions",
        f"- Rule pack: `{Path(result['rule_pack']).name}`, {c['unverified_rules_in_pack']} rules not yet signed off",
    ] + ([f"- Manifest schema version: {result['schema_version']}"] if result.get("schema_version") else []) + [
        f"- Upstream include `{i['alias']}` ({'read-only' if i['readonly'] else 'read-write findings'}): {i['elements']} elements, "
        f"{i['relationships']} relationships from `{i['declared']}`" for i in result.get("includes") or []
    ] + ([f"- Upstream findings (not counted here): {len(result['upstream_findings'])}"] if result.get("upstream_findings") else []) + [
        "",
    ]
    for severity, title in (("error", "Errors"), ("warning", "Warnings")):
        rows = [f for f in result["findings"] if f["severity"] == severity]
        if rows:
            lines += [f"## {title}", "", "| Rule | Where | Finding |", "|---|---|---|"]
            for f in rows:
                where = f.get("element") or f.get("relationship") or f.get("adr") or f.get("file", "")
                note = " (unverified rule)" if f.get("unverified_rule") else ""
                note += f" Fix: {f['hint']}" if f.get("hint") else ""
                lines.append(f"| {f['rule']} | `{where}` | {f['message']}{note} |")
            lines.append("")
    prior = result.get("prior_phase_findings") or []
    if prior:
        lines += ["## Open warnings from earlier phases", "", f"Still raised by the checks of phases before {result['phase']}; they do not change this phase's result.", "",
                  "| Phase | Rule | Where | Finding |", "|---|---|---|---|"]
        for f in prior:
            lines.append(f"| {f['phase']} | {f['rule']} | `{f.get('element') or f.get('relationship') or f.get('adr') or f.get('file', '')}` | {core.cell_text(f['message'])} |")
        lines.append("")
    lines += core.aea_dispensations.report_lines(result)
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

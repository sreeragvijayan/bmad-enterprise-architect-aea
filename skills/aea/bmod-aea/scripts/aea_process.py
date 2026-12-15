#!/usr/bin/env python3
"""aea_process: the v2.2 lightweight business process architecture for the aea architecture model.

An optional `processes:` list, in any model/<layer>.yaml file (business.yaml is the usual home), records the
enterprise's process hierarchy in the same governed model as the capabilities, applications and data objects each
process relies on. It is a light decomposition, not a process modelling notation: no flows, gateways or swimlanes.
Each record:

  id            unique, non-empty text (PR1, PR2, ...)                                required
  name          non-empty text                                                        required
  level         L1 | L2 | L3 | L4 | L5 (L1-L4 the core hierarchy, L5 optional task detail)  required
  parent        the id of the process one level up                                    optional (L1 has none)
  state         baseline | target (baseline when omitted)                             optional
  description   text                                                                  optional
  owner         text                                                                  optional
  capabilities  element ids of the capabilities the process exercises                 optional
  applications  element ids of the applications that support it                       optional
  data_objects  element ids of the data objects it reads or writes                    optional

A model with no `processes:` (or an empty one) checks exactly as before. `validate_processes` returns the deterministic
findings `aea_model.py check` reports (rules `process-schema`, `process-hierarchy` and `process-broken-ref`);
`build_process_tree` nests the hierarchy, `summarize_process_states` sets baseline beside target and
`format_process_markdown` renders both for `aea_model.py process --format md`. Every function is pure: it reads what it
is given and returns new, naturally sorted data (PR2 before PR10), never printing, exiting, writing or mutating input.

`core` is the aea_model namespace (its helper functions and constants), bound once by `bind` so this module never
imports aea_model. Standard library only.
"""

from __future__ import annotations

import re

PROCESS_LEVELS = ("L1", "L2", "L3", "L4", "L5")
PROCESS_STATES = ("baseline", "target")
PROCESS_DEFAULT_STATE = "baseline"
PROCESS_LINK_FIELDS = ("capabilities", "applications", "data_objects")
PROCESS_TEXT_FIELDS = ("description", "owner")
PROCESS_RULES = ("process-schema", "process-hierarchy", "process-broken-ref")
TREE_STATES = ("all",) + PROCESS_STATES
_DIGITS = re.compile(r"(\d+)")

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


# ---------------------------------------------------------------- helpers


def _finding(severity: str, rule: str, message: str, **where) -> dict:
    if core is not None and hasattr(core, "finding"):
        return core.finding(severity, rule, message, **where)
    item = {"severity": severity, "rule": rule, "message": message}
    item.update({k: v for k, v in where.items() if v is not None})
    return item


def natural_key(value) -> tuple:
    """A sort key that orders embedded numbers by value (PR2 before PR10), case-insensitively, then by exact text."""
    text = "" if value is None else str(value)
    parts = tuple((0, int(p), "") if p.isdigit() else (1, 0, p.casefold()) for p in _DIGITS.split(text) if p)
    return (parts, text)


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _level_rank(level) -> int | None:
    """1 for L1 ... 5 for L5; None for anything else."""
    return PROCESS_LEVELS.index(level) + 1 if level in PROCESS_LEVELS else None


def _source_of(model):
    """The whole model to read from: a scoped copy's `full` model, else the model itself."""
    if isinstance(model, dict):
        return model
    return getattr(model, "full", None) or model


def processes_of(model) -> list:
    """The model's process records as given (a Model's `processes`, or a mapping's `processes` key); [] when none."""
    source = _source_of(model)
    items = source.get("processes") if isinstance(source, dict) else getattr(source, "processes", None)
    return list(items) if isinstance(items, list) else []


def elements_of(model) -> dict:
    """The model's elements by id: a Model's `elements` mapping, or a mapping's `elements` (by id, or a list of dicts)."""
    source = _source_of(model)
    elements = source.get("elements") if isinstance(source, dict) else getattr(source, "elements", None)
    if isinstance(elements, dict):
        return elements
    if isinstance(elements, list):
        return {e["id"]: e for e in elements if isinstance(e, dict) and isinstance(e.get("id"), str)}
    return {}


def _id_list(value) -> list[str]:
    """The text ids of a list field (anything else dropped); [] when the field is not a list."""
    return [v for v in value if isinstance(v, str) and v.strip()] if isinstance(value, list) else []


def _normalise(item: dict) -> dict:
    """A new, normalised process dict: every documented field present, `state` defaulted, lists copied and sorted."""
    record = {
        "id": item.get("id"),
        "name": item.get("name") if isinstance(item.get("name"), str) else None,
        "level": item.get("level"),
        "parent": item.get("parent") if _text(item.get("parent")) else None,
        "state": item.get("state") if item.get("state") is not None else PROCESS_DEFAULT_STATE,
        "description": item.get("description") if isinstance(item.get("description"), str) else None,
        "owner": item.get("owner") if isinstance(item.get("owner"), str) else None,
    }
    for key in PROCESS_LINK_FIELDS:
        record[key] = sorted(set(_id_list(item.get(key))), key=natural_key)
    if item.get("_file") is not None:
        record["file"] = item["_file"]
    if item.get("_included") is not None:
        record["included"] = item["_included"]
    return record


# ---------------------------------------------------------------- read


def get_processes(model) -> list[dict]:
    """The model's processes as new normalised dicts, naturally sorted by id. Records that are not mappings or have no
    text id are left out (validate_processes reports them); of duplicate ids the first is kept."""
    seen: dict[str, dict] = {}
    for item in processes_of(model):
        if isinstance(item, dict) and _text(item.get("id")) and item["id"] not in seen:
            seen[item["id"]] = _normalise(item)
    return [seen[pid] for pid in sorted(seen, key=natural_key)]


# ---------------------------------------------------------------- validate


def _schema_problems(item: dict) -> list[str]:
    problems = []
    if not _text(item.get("name")):
        problems.append("`name` is missing or empty")
    level = item.get("level")
    if level is None or (isinstance(level, str) and not level.strip()):
        problems.append(f"`level` is missing; use one of {', '.join(PROCESS_LEVELS)}")
    elif level not in PROCESS_LEVELS:
        problems.append(f"`level` is {level!r}; use one of {', '.join(PROCESS_LEVELS)}")
    if item.get("state") is not None and item["state"] not in PROCESS_STATES:
        problems.append(f"`state` is {item['state']!r}; use one of {', '.join(PROCESS_STATES)}")
    if item.get("parent") is not None and not _text(item["parent"]):
        problems.append("`parent` must be the text id of another process")
    for key in PROCESS_TEXT_FIELDS:
        if item.get(key) is not None and not isinstance(item[key], str):
            problems.append(f"`{key}` must be text")
    for key in PROCESS_LINK_FIELDS:
        value = item.get(key)
        if value is not None and not (isinstance(value, list) and all(_text(v) for v in value)):
            problems.append(f"`{key}` must be a list of element ids")
    return problems


def _cycle_from(pid: str, parents: dict) -> list[str] | None:
    """The parent chain from `pid` back to itself when `pid` lies on a loop; None when the chain ends or loops elsewhere."""
    chain, seen, current = [pid], {pid}, parents.get(pid)
    while current is not None:
        if current == pid:
            return chain + [pid]
        if current in seen:
            return None
        chain.append(current)
        seen.add(current)
        current = parents.get(current)
    return None


def _on_cycle(parents: dict) -> dict[str, list[str]]:
    """Every process on a parent loop, with its loop as a list of ids from itself back to itself."""
    return {pid: loop for pid in parents if (loop := _cycle_from(pid, parents)) is not None}


def _sort_key(f: dict):
    pid = f.get("process")
    return (pid is None, natural_key(pid), f["rule"], f["message"], f["severity"], str(f.get("file", "")))


def validate_processes(model) -> list[dict]:
    """The deterministic process findings for a model (a Model, anything with `.processes` and `.elements`, or a
    mapping with `processes` and `elements`), sorted naturally by process id, then rule, message and severity. Each
    finding names its `process` and `file` where known:

    - process-schema (error): an entry that is not a mapping; a missing or empty `id`, `name` or `level`; a duplicate
      id; a `level` outside L1-L5; a `state` other than baseline or target; a `parent`, `description` or `owner` that
      is not text; a `capabilities`, `applications` or `data_objects` value that is not a list of ids;
    - process-hierarchy (error): an L1 process with a `parent`; a `parent` that names no process; a process on a loop
      of parents; a parent at the same level or deeper than its child. (warning): an L2-L5 process with no `parent`;
      a parent more than one level up (an L3 directly under an L1);
    - process-broken-ref (error): a `capabilities`, `applications` or `data_objects` id that is no element of the model.

    A model with no `processes` gets no finding."""
    items = processes_of(model)
    if not items:
        return []
    elements = elements_of(model)
    findings: list[dict] = []
    by_id: dict[str, dict] = {}
    records: list[tuple[str, dict, dict]] = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            findings.append(_finding("error", "process-schema", f"processes[{i}] must be a mapping with id, name and level"))
            continue
        pid = item.get("id")
        where = {"file": item.get("_file"), "process": pid if _text(pid) else None}
        if not _text(pid):
            findings.append(_finding("error", "process-schema", f"processes[{i}]: `id` is missing or empty", **where))
            label = f"processes[{i}]"
        elif pid in by_id:
            other = by_id[pid].get("_file")
            findings.append(_finding("error", "process-schema", f"{pid}: duplicate process id" + (f" (also in {other})" if other else ""), **where))
            continue
        else:
            by_id[pid] = item
            label = pid
        findings += [_finding("error", "process-schema", f"{label}: {p}", **where) for p in _schema_problems(item)]
        for key in PROCESS_LINK_FIELDS:
            for eid in sorted(set(_id_list(item.get(key))), key=natural_key):
                if eid not in elements:
                    findings.append(_finding("error", "process-broken-ref", f"{label}: `{key}` names {eid!r}, which is not an element in the model", **where))
        if _text(pid):
            records.append((pid, item, where))

    parents = {pid: item["parent"] for pid, item, _ in records if _text(item.get("parent")) and item["parent"] in by_id}
    loops = _on_cycle(parents)
    for pid, item, where in records:
        rank, parent = _level_rank(item.get("level")), item.get("parent")
        has_parent = _text(parent)
        if rank == 1 and has_parent:
            findings.append(_finding("error", "process-hierarchy", f"{pid}: an L1 process is a top of the hierarchy and takes no `parent` (it names {parent!r})", **where))
        if rank is not None and rank > 1 and not has_parent:
            findings.append(_finding("warning", "process-hierarchy", f"{pid}: an {item['level']} process has no `parent`; place it under an L{rank - 1} process", **where))
        if not has_parent:
            continue
        if parent not in by_id:
            findings.append(_finding("error", "process-hierarchy", f"{pid}: `parent` names {parent!r}, which is not a process in the model", **where))
            continue
        if pid in loops:
            findings.append(_finding("error", "process-hierarchy", f"{pid}: its chain of parents loops back to itself ({' -> '.join(loops[pid])})", **where))
        parent_rank = _level_rank(by_id[parent].get("level"))
        if rank is None or parent_rank is None or rank == 1:
            continue
        if parent_rank >= rank:
            findings.append(_finding("error", "process-hierarchy", f"{pid}: parent {parent} is {by_id[parent]['level']}, not above this {item['level']} process; "
                                     "a parent must sit at a higher level (a smaller L number)", **where))
        elif rank - parent_rank > 1:
            findings.append(_finding("warning", "process-hierarchy", f"{pid}: parent {parent} is {by_id[parent]['level']}, skipping "
                                     f"{rank - parent_rank - 1} level(s) above this {item['level']} process", **where))
    return sorted(findings, key=_sort_key)


# ---------------------------------------------------------------- tree


def _node(process: dict) -> dict:
    node = {k: process[k] for k in ("id", "name", "level", "state", "parent")}
    for key in ("owner", "description"):
        if process.get(key) is not None:
            node[key] = process[key]
    node.update({key: list(process[key]) for key in PROCESS_LINK_FIELDS})
    node["children"] = []
    return node


def build_process_tree(model, state=None) -> dict:
    """The process hierarchy as nested nodes (`children` sorted naturally by id), with every process whose parent is
    absent, unknown, outside the chosen `state` or on a loop of parents placed at the root (marked `orphan` unless it is
    L1). `state` is None or `all` for every process, or `baseline` / `target` for that state only.
    Returns {state, count, roots}."""
    chosen = "all" if state is None else state
    if chosen not in TREE_STATES:
        raise ValueError(f"state {state!r} is not one of {', '.join(TREE_STATES)}")
    processes = [p for p in get_processes(model) if chosen == "all" or p["state"] == chosen]
    nodes = {p["id"]: _node(p) for p in processes}
    links = {pid: n["parent"] for pid, n in nodes.items() if n["parent"] in nodes and n["parent"] != pid}
    loops = _on_cycle(links)
    roots = []
    for pid in sorted(nodes, key=natural_key):
        node = nodes[pid]
        if pid in links and pid not in loops:
            nodes[links[pid]]["children"].append(node)
            continue
        if node["level"] != "L1":
            node["orphan"] = True
        roots.append(node)
    return {"state": chosen, "count": len(nodes), "roots": roots}


# ---------------------------------------------------------------- baseline / target summary


def summarize_process_states(model) -> dict:
    """Baseline beside target: per state, the process count, the count at each level and the distinct capabilities,
    applications and data objects linked, plus each state's process ids (naturally sorted). Processes whose `state` or
    `level` is invalid count in `total` only."""
    processes = get_processes(model)
    summary = {"total": len(processes), "by_state": {}, "by_level": {}, "links": {}}
    for state in PROCESS_STATES:
        members = [p for p in processes if p["state"] == state]
        summary["by_state"][state] = len(members)
        summary["by_level"][state] = {lv: sum(1 for p in members if p["level"] == lv) for lv in PROCESS_LEVELS}
        summary["links"][state] = {key: len({eid for p in members for eid in p[key]}) for key in PROCESS_LINK_FIELDS}
        summary[state] = [p["id"] for p in members]
    return summary


# ---------------------------------------------------------------- Markdown


def _cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _tree_lines(node: dict, depth: int) -> list[str]:
    detail = [node["level"] if node["level"] is not None else "no level", node["state"]]
    if node.get("owner"):
        detail.append(f"owner: {_cell(node['owner'])}")
    links = [f"{len(node[k])} {k.replace('_', ' ')}" for k in PROCESS_LINK_FIELDS if node[k]]
    if links:
        detail.append(", ".join(links))
    if node.get("orphan"):
        detail.append("orphan")
    name = f" {_cell(node['name'])}" if node["name"] else ""
    lines = [f"{'  ' * depth}- **{_cell(node['id'])}**{name} ({'; '.join(detail)})"]
    for child in node["children"]:
        lines += _tree_lines(child, depth + 1)
    return lines


def format_process_markdown(tree: dict, summary: dict) -> str:
    """A concise, deterministic Markdown view: the baseline / target summary table, then the hierarchy as nested bullets."""
    lines = ["# Business process architecture", ""]
    lines += ["## Baseline and target", ""]
    header = ["State", "Processes", *PROCESS_LEVELS, "Capabilities", "Applications", "Data objects"]
    lines += ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for state in PROCESS_STATES:
        row = [state, summary.get("by_state", {}).get(state, 0)]
        row += [summary.get("by_level", {}).get(state, {}).get(lv, 0) for lv in PROCESS_LEVELS]
        row += [summary.get("links", {}).get(state, {}).get(k, 0) for k in PROCESS_LINK_FIELDS]
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    lines += ["", f"Total processes: {summary.get('total', 0)}", ""]
    lines += [f"## Hierarchy ({tree.get('state', 'all')})", ""]
    roots = tree.get("roots") or []
    if not roots:
        lines.append("_No processes in this view._")
    for root in roots:
        lines += _tree_lines(root, 0)
    return "\n".join(lines) + "\n"

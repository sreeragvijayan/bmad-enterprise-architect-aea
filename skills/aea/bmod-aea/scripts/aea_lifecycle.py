#!/usr/bin/env python3
"""aea_lifecycle: the model lifecycle commands of `aea_model.py`: `snapshot`, the target-to-baseline promotion helpers and `diff`.

`run_snapshot` is `snapshot`: it writes the model state (`state_of`, `model_state`) as JSON, each element with a digest
of everything written for it, its gap and its `change_ref`, the relationships and open questions, and the material
fields (trust zone, lifecycle, sunset) that `diff` reports as material changes. `scoped_state` cuts a whole-repository
snapshot to an initiative's view. The promotion helpers plan how the target becomes the new baseline (`plan_promotion`,
`promotion_scope`, `change_plateau`): elements with a new, enhanced or eliminated gap are made baseline or retired, up to
an ArchiMate® Plateau or for one initiative, and the layer files are written back as block-style YAML (`dump_yaml`).
`run_diff` is `diff`: what changed since a snapshot (`state_changes`), checked against a TOGAF® ADM phase's scope, with
Phase H changes attributed to their change requests (`change_attribution`), as JSON, text or Markdown.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. `run_promote` stays in
aea_model.py, where it calls `plan_promotion` through that module's globals. aea_model re-exports every public name here,
so `aea_model.state_of`, `core.state_of` in aea_ci.py, `core.dump_yaml` and `core.model_from_files` in aea_ingest.py,
the governance pack's drift summary in `publish` and the CLI work as before.
"""

from __future__ import annotations

import hashlib
import json
import sys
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
    global core
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace


# ---------------------------------------------------------------- snapshot


def element_digest(element: dict) -> str:
    """Fingerprint of everything written for an element, so `diff` sees any edit, not just a rename."""
    content = {k: v for k, v in element.items() if not k.startswith("_")}
    return hashlib.sha1(json.dumps(content, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def model_state(repository: str, rule_pack: str | None, allow_missing: bool = False) -> dict:
    _, model, _ = core.load(repository, rule_pack, allow_missing)
    return state_of(model)


def scoped_state(before: dict, model: core.Model) -> dict:
    """A whole-repository snapshot cut to a scoped model's view: its elements in scope, plus those the whole model no
    longer holds (removed since); relationships among those. Other initiatives' elements then read as unchanged, not removed."""
    whole = model.full or model
    keep = lambda eid: eid in model.elements or eid not in whole.elements
    cut = {**before, "elements": {e: v for e, v in (before.get("elements") or {}).items() if keep(e)}}
    if "relationships" in before:
        out_of_scope = {relationship_key(r) for r in state_of(whole)["relationships"]} - {relationship_key(r) for r in state_of(model)["relationships"]}
        cut["relationships"] = [r for r in before["relationships"] if keep(r.get("source")) and keep(r.get("target")) and relationship_key(r) not in out_of_scope]
    return cut


def change_ref_of(item: dict) -> str | None:
    """The change request an element or relationship is attributed to: `change_ref` at the top level, else
    `attributes.change_ref`; None when neither is stated."""
    value = item.get("change_ref")
    if value in (None, ""):
        value = core.attributes_of(item).get("change_ref")
    if value in (None, ""):
        return None
    return str(value).strip() or None


def with_change_ref(entry: dict, item: dict) -> dict:
    """`entry` with the item's `change_ref` added when it has one (snapshots without any stay as before)."""
    ref = change_ref_of(item)
    return {**entry, "change_ref": ref} if ref else entry


def state_of(model: core.Model) -> dict:
    return {
        "elements": {e: with_change_ref({"name": el.get("name", ""), "type": el["type"], "file": el["_file"], "layer": el["_layer"], "gap": el.get("gap"), "digest": element_digest(el)}, el) for e, el in model.elements.items()},
        "open_questions": [{"about": q["about"], "question": q["question"], "owner": q.get("owner")} for q in model.open_questions],
        "relationships": sorted((with_change_ref({"source": r["source"], "type": r["type"], "target": r["target"], "label": r.get("label"), "access": r.get("access"), "layer": r["_layer"]}, r) for r in model.relationships), key=relationship_key),
        "material": core.aea_adr.material_state(model),  # v2.1: trust_zone, lifecycle and sunset, for diff's material changes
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
        raise core.InputError(f"cannot write snapshot {args.out}: {exc}") from exc
    print(json.dumps({"ok": True, "snapshot": args.out, "elements": len(state["elements"]), "open_questions": len(state["open_questions"])}))
    return 0


# ---------------------------------------------------------------- promote helpers (run_promote stays in aea_model.py)

CHANGE_GAPS = ("new", "enhanced", "eliminated")
PROMOTE_HISTORY = "history"  # <repository>/history/pre-promote-<timestamp>/ holds the model before each promotion


def model_from_files(repository: Path, files: dict, manifest, pack: core.RulePack, findings: list) -> core.Model:
    """A Model indexed from in-memory layer files and manifest, as `load` would read them from disk."""
    model = object.__new__(core.Model)
    model.repository, model.files, model.manifest = repository, files, manifest
    model.elements, model.relationships, model.open_questions, model.initiatives = {}, [], [], {}
    model.adrs = []
    model.processes = []
    model.initiative, model.full = None, None
    model.tailoring = core.default_tailoring()
    model.schema_version, model.includes = {"value": core.LEGACY_SCHEMA_VERSION, "declared": False}, []
    model.index(findings, pack)
    return model


def change_plateau(model: core.Model, pack: core.RulePack, eid: str, sequence: list[str], holds: dict, baseline: str | None, placed: dict) -> str | None:
    """The Plateau where the change to `eid` lands: where the Plateaus hold it (`arrival_plateau`), or else the latest
    Plateau a Work Package delivering it completes towards."""
    arrival = core.arrival_plateau(model, eid, sequence, holds, baseline)
    if arrival:
        return arrival
    rank = {p: i for i, p in enumerate(sequence)}
    reached = [placed.get(wp) for wp in model.elements if core.of_type(model, pack, wp, "Work Package") and eid in {e for e, _ in core.realized_by_work_package(model, pack, wp)}]
    reached = [p for p in reached if p]
    return max(reached, key=rank.get) if reached else None


def promotion_scope(model: core.Model, pack: core.RulePack, initiative: str | None, plateau: str | None) -> tuple[list[str], list[dict]]:
    """The elements whose change is promoted (`gap` new, enhanced or eliminated; implementation and migration elements
    never), and those left out with the reason: another initiative's, or landing after `--plateau`."""
    touches = core.initiative_touches(model, pack) if initiative else {}
    sequence = core.plateau_sequence(model, pack)
    rank = {p: i for i, p in enumerate(sequence)}
    if plateau:
        holds = {p: set(core.targets(model, pack, p, ("aggregation", "composition"))) for p in sequence}
        baseline, placed = core.baseline_plateau(model, pack, sequence, holds), core.work_package_plateaus(model, pack, sequence)
    chosen, held_back = [], []
    for eid, el in model.elements.items():
        if el.get("gap") not in CHANGE_GAPS or core.archimate_type(el, pack) in core.IMPLEMENTATION_TYPES:
            continue
        if el.get("_included"):
            held_back.append({"id": eid, "gap": el["gap"], "reason": f"read-only upstream element (include `{el['_included']}`); promote it in its own repository"})
            continue
        if initiative and initiative not in core.initiatives_of(el) and initiative not in touches.get(eid, {}):
            continue
        tags = core.initiatives_of(el)
        if not initiative and tags and all(core.initiative_status(model, i) == "proposed" for i in tags):
            held_back.append({"id": eid, "gap": el["gap"], "reason": f"belongs only to proposed initiative{'s' if len(tags) > 1 else ''} {', '.join(tags)}"})
            continue
        if plateau:
            lands = change_plateau(model, pack, eid, sequence, holds, baseline, placed)
            if lands is None or rank[lands] > rank[plateau]:
                held_back.append({"id": eid, "gap": el["gap"], "reason": f"lands on Plateau `{lands}`, after `{plateau}`" if lands else "no Plateau or Work Package places it"})
                continue
        chosen.append(eid)
    return chosen, held_back


def plan_promotion(model: core.Model, pack: core.RulePack, initiative: str | None, plateau: str | None) -> dict:
    """The new layer files and manifest after promoting, plus what changes: elements made baseline or retired,
    relationships and open questions removed with retired elements, tags stripped, and the initiative's status."""
    import copy
    files, manifest = copy.deepcopy(model.files), copy.deepcopy(model.manifest)
    chosen, held_back = promotion_scope(model, pack, initiative, plateau)
    raw = {}  # element id -> its dict in the copied files
    for layer, data in files.items():
        for item in (data.get("elements") or []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                raw.setdefault(item["id"], (layer, item))
    retired = {e for e in chosen if model.elements[e]["gap"] == "eliminated"}
    plan = {"baseline": [], "retired": [], "relationships_removed": [], "relationships_promoted": [], "open_questions_removed": [], "held_back": held_back, "changed_files": set()}
    for eid in chosen:
        layer, item = raw[eid]
        entry = {"id": eid, "name": core.name(model, eid), "type": item["type"], "file": f"model/{layer}.yaml", "gap": item["gap"]}
        if core.initiatives_of(item):
            entry["initiatives_cleared"] = core.initiatives_of(item)
        plan["changed_files"].add(layer)
        if eid in retired:
            files[layer]["elements"] = [x for x in files[layer]["elements"] if x is not item]
            plan["retired"].append(entry)
            continue
        for key in ("gap", "gap_note", *core.INITIATIVE_KEYS):
            item.pop(key, None)
        values = item.get("attributes")
        if isinstance(values, dict) and "target_maturity" in values:
            entry["maturity"] = {"from": values.get("baseline_maturity"), "to": values["target_maturity"]}
            values["baseline_maturity"] = values.pop("target_maturity")
        plan["baseline"].append(entry)
    implementation = {e for e, el in model.elements.items() if core.archimate_type(el, pack) in core.IMPLEMENTATION_TYPES}
    shared_after = lambda e: e in raw and e not in retired and e not in implementation and not core.initiatives_of(raw[e][1])
    for layer, data in files.items():
        if not isinstance(data, dict):
            continue
        kept = []
        for r in data.get("relationships") or []:
            if not isinstance(r, dict):
                kept.append(r)
                continue
            text = f"{r.get('source')} -[{r.get('type')}{':' + str(r['label']) if r.get('label') else ''}]-> {r.get('target')}"
            if r.get("source") in retired or r.get("target") in retired:
                plan["relationships_removed"].append({"relationship": text, "file": f"model/{layer}.yaml"})
                plan["changed_files"].add(layer)
                continue
            tags = core.initiatives_of(r)
            if tags and (initiative is None or initiative in tags) and shared_after(r.get("source")) and shared_after(r.get("target")) \
                    and (r.get("source") in chosen or r.get("target") in chosen):
                for key in core.INITIATIVE_KEYS:
                    r.pop(key, None)
                plan["relationships_promoted"].append({"relationship": text, "file": f"model/{layer}.yaml", "initiatives_cleared": tags})
                plan["changed_files"].add(layer)
            kept.append(r)
        if "relationships" in data:
            data["relationships"] = kept
        questions = []
        for q in data.get("open_questions") or []:
            if isinstance(q, dict) and q.get("about") in retired:
                plan["open_questions_removed"].append({"about": q["about"], "question": q.get("question", ""), "file": f"model/{layer}.yaml"})
                plan["changed_files"].add(layer)
                continue
            questions.append(q)
        if "open_questions" in data:
            data["open_questions"] = questions
    if initiative:
        remaining = held_back
        status_before = core.initiative_status(model, initiative) if initiative in model.initiatives else None
        plan["initiative"] = {"id": initiative, "status_before": status_before, "status_after": status_before}
        if initiative not in model.initiatives:
            plan["initiative"]["notice"] = f"{initiative!r} is not in a {core.MANIFEST_FILE} registry; no status to update"
        elif remaining:
            plan["initiative"]["notice"] = f"{len(remaining)} of its changes land after Plateau `{plateau}`; its status stays {status_before}"
        elif status_before != "completed":
            for entry in manifest.get("initiatives") or []:
                if isinstance(entry, dict) and entry.get("id") == initiative:
                    entry["status"] = "completed"
            plan["initiative"]["status_after"] = "completed"
            plan["manifest_changed"] = True
    plan["changed_files"] = sorted(plan["changed_files"])
    plan["files"], plan["manifest"] = files, manifest
    return plan


class PromoteDumper(yaml.SafeDumper):
    """Block-style YAML with lists indented under their key, as the model files are written by hand."""

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def dump_yaml(data) -> str:
    return yaml.dump(data, Dumper=PromoteDumper, sort_keys=False, allow_unicode=True, default_flow_style=False, width=1000)


def promotion_markdown(result: dict) -> str:
    scope = ", ".join(filter(None, [f"initiative `{result['initiative']['id']}`" if result.get("initiative") else None,
                                    f"up to Plateau `{result['plateau']}`" if result.get("plateau") else None])) or "the whole repository"
    s = result["summary"]
    lines = ["# Target-to-baseline promotion", "", "_Generated by `aea_model.py promote`. The pre-promotion model is kept in the snapshot folder._", "",
             f"- Scope: {scope}", f"- Mode: {'dry run (nothing written)' if result['dry_run'] else 'applied'}",
             f"- Taken: {result['taken']}"]
    if result.get("snapshot"):
        lines.append(f"- Snapshot: `{result['snapshot']}`")
    lines += [f"- Result: {s['baseline']} element{'s' if s['baseline'] != 1 else ''} made baseline, {s['retired']} retired, "
              f"{s['relationships_removed']} relationship{'s' if s['relationships_removed'] != 1 else ''} removed with them, "
              f"{s['relationships_promoted']} relationship{'s' if s['relationships_promoted'] != 1 else ''} made shared, "
              f"{s['open_questions_removed']} open question{'s' if s['open_questions_removed'] != 1 else ''} closed with them",
              f"- Check after promotion: {result['check']['error']} errors, {result['check']['warning']} warnings"]
    if result.get("initiative"):
        i = result["initiative"]
        lines.append(f"- Initiative status: {i.get('status_before') or 'not registered'} → {i.get('status_after') or 'not registered'}" + (f" ({i['notice']})" if i.get("notice") else ""))
    sections = (("Made baseline", "baseline", lambda e: f"| `{e['id']}` | {core.cell_text(e['name'])} | {e['type']} | {e['gap']} | " + "; ".join(filter(None, [
                    f"maturity {e['maturity']['from']} → {e['maturity']['to']}" if e.get("maturity") else "",
                    f"initiative tags cleared: {', '.join(e['initiatives_cleared'])}" if e.get("initiatives_cleared") else ""])) + " |"),
                ("Retired and removed", "retired", lambda e: f"| `{e['id']}` | {core.cell_text(e['name'])} | {e['type']} | {e['gap']} | removed from {e['file']} |"))
    for title, key, row in sections:
        lines += ["", f"## {title}", ""]
        lines += ["| Id | Name | Type | Gap | Note |", "|---|---|---|---|---|"] + [row(e) for e in result[key]] if result[key] else ["None."]
    for title, key in (("Relationships removed with retired elements", "relationships_removed"), ("Relationships made shared", "relationships_promoted")):
        if result[key]:
            lines += ["", f"## {title}", ""] + [f"- `{r['relationship']}` ({r['file']})" for r in result[key]]
    if result["open_questions_removed"]:
        lines += ["", "## Open questions closed with retired elements", ""] + [f"- `{q['about']}`: {q['question']}" for q in result["open_questions_removed"]]
    if result["held_back"]:
        lines += ["", "## Held back", ""] + [f"- `{h['id']}` ({h['gap']}): {h['reason']}" for h in result["held_back"]]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- diff

DIFF_FORMATS = ("json", "text", "md")
DIFF_SECTIONS = ("added", "removed", "renamed", "retyped", "gap_changes", "changed", "relationships_added", "relationships_removed",
                 "open_questions_new", "open_questions_resolved", "open_question_owner_changes")
OUTSIDE_SECTIONS = (("added_outside_phase", "element", "added"), ("changed_outside_phase", "element", "changed"),
                    ("relationships_outside_phase", "relationship", "added"))


def change_attribution(result: dict) -> dict:
    """Phase H: the items a diff finds outside the phase's scope, split into those a change request accounts for (a
    `change_ref`) and unattributed drift, with counts and a tally per change request."""
    attributed, drift = [], []
    for section, kind, change in OUTSIDE_SECTIONS:
        for item in result.get(section) or []:
            entry = {"kind": kind, "change": "removed" if item.get("removed") else change,
                     **({"id": item["id"]} if kind == "element" else {"relationship": item["relationship"]}), "layer": item.get("layer")}
            if item.get("change_ref"):
                attributed.append({**entry, "change_ref": item["change_ref"]})
            else:
                drift.append(entry)
    by_ref = {}
    for item in attributed:
        by_ref[item["change_ref"]] = by_ref.get(item["change_ref"], 0) + 1
    return {"counts": {"cr_attributed": len(attributed), "unattributed": len(drift), "by_change_ref": dict(sorted(by_ref.items()))},
            "cr_attributed": attributed, "unattributed": drift}


def diff_counts(result: dict) -> dict:
    counts = {k: len(result[k]) for k in DIFF_SECTIONS if k in result}
    counts.update({k: len(result[k]) for k, _, _ in OUTSIDE_SECTIONS if k in result})
    return counts


def diff_item_text(item: dict) -> str:
    where = item.get("id") or item.get("relationship") or f"{item.get('about')}: {item.get('question')}"
    extra = []
    if "from" in item or "to" in item:
        extra.append(f"{item.get('from')} -> {item.get('to')}")
    if item.get("removed"):
        extra.append("removed")
    if item.get("change_ref"):
        extra.append(f"change_ref {item['change_ref']}")
    return where + (f" ({'; '.join(str(x) for x in extra)})" if extra else "")


def diff_text(result: dict) -> str:
    counts = diff_counts(result)
    lines = ["Model diff since snapshot", "Counts: " + ", ".join(f"{k} {v}" for k, v in counts.items())]
    for key in DIFF_SECTIONS + tuple(k for k, _, _ in OUTSIDE_SECTIONS):
        if result.get(key):
            lines += ["", f"{key.replace('_', ' ').capitalize()}:"] + [f"  - {diff_item_text(i)}" for i in result[key]]
    attribution = result.get("change_attribution")
    if attribution:
        c = attribution["counts"]
        lines += ["", f"Phase H change attribution: {c['cr_attributed']} attributed to a change request, {c['unattributed']} unattributed drift"]
        lines += [f"  {ref}: {n}" for ref, n in c["by_change_ref"].items()]
        if attribution["cr_attributed"]:
            lines += ["CR-attributed:"] + [f"  - {i['kind']} {i.get('id') or i.get('relationship')} ({i['change']}) -> {i['change_ref']}" for i in attribution["cr_attributed"]]
        if attribution["unattributed"]:
            lines += ["Unattributed drift:"] + [f"  - {i['kind']} {i.get('id') or i.get('relationship')} ({i['change']})" for i in attribution["unattributed"]]
    if result.get("material_changes"):
        lines += ["", "Material changes:"] + [f"  - {e} ({', '.join(r)})" for e, r in result["material_changes"].items()]
    if result.get("adrs_requiring_review"):
        lines += ["", "ADRs requiring review:"] + [f"  - {f['message']}" for f in result["adrs_requiring_review"]]
    return "\n".join(lines) + "\n"


def diff_markdown(result: dict) -> str:
    counts = diff_counts(result)
    lines = ["# Model diff", "", core.GENERATED_NOTE.format(command="diff"), "", "| Change | Count |", "|---|---|"]
    lines += [f"| {k.replace('_', ' ')} | {v} |" for k, v in counts.items()]
    for key in DIFF_SECTIONS + tuple(k for k, _, _ in OUTSIDE_SECTIONS):
        if result.get(key):
            lines += ["", f"## {key.replace('_', ' ').capitalize()}", ""] + [f"- {core.cell_text(diff_item_text(i))}" for i in result[key]]
    attribution = result.get("change_attribution")
    if attribution:
        c = attribution["counts"]
        lines += ["", "## Phase H change attribution", "",
                  f"{c['cr_attributed']} item{'s' if c['cr_attributed'] != 1 else ''} outside Phase H scope carry a `change_ref`; "
                  f"{c['unattributed']} {'are' if c['unattributed'] != 1 else 'is'} unattributed drift.", ""]
        if attribution["cr_attributed"]:
            lines += ["### CR-attributed", "", "| Kind | Item | Change | Change request |", "|---|---|---|---|"]
            lines += [f"| {i['kind']} | `{core.cell_text(i.get('id') or i.get('relationship'))}` | {i['change']} | {core.cell_text(i['change_ref'])} |" for i in attribution["cr_attributed"]]
            lines.append("")
        if attribution["unattributed"]:
            lines += ["### Unattributed drift", "", "| Kind | Item | Change |", "|---|---|---|"]
            lines += [f"| {i['kind']} | `{core.cell_text(i.get('id') or i.get('relationship'))}` | {i['change']} |" for i in attribution["unattributed"]]
    if result.get("material_changes"):
        lines += ["", "## Material changes", ""] + [f"- `{e}`: {', '.join(r)}" for e, r in result["material_changes"].items()]
    if result.get("adrs_requiring_review"):
        lines += ["", "## ADRs requiring review", ""] + [f"- {core.cell_text(f['message'])}" for f in result["adrs_requiring_review"]]
    return "\n".join(lines).rstrip("\n") + "\n"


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
        result["relationships_added"] = [with_change_ref({"relationship": relationship_text(rels_after[k]), "layer": k[-1]}, rels_after[k]) for k in sorted(rels_after.keys() - rels_before.keys())]
        result["relationships_removed"] = [with_change_ref({"relationship": relationship_text(rels_before[k]), "layer": k[-1]}, rels_before[k]) for k in sorted(rels_before.keys() - rels_after.keys())]
    return result


def run_diff(args) -> int:
    try:
        before = json.loads(Path(args.since).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise core.InputError(f"cannot read snapshot {args.since}: {exc}") from exc
    _, current, _ = core.load(args.repository, args.rule_pack)
    after = state_of(current)
    result = state_changes(before, after)
    material = core.detect_material_changes(before, after)
    if material or core.aea_adr.adrs_of(current):  # v2.1: extra keys only when there is something to say
        result["material_changes"] = material
        result["adrs_requiring_review"] = core.flag_adrs_for_review(current, before)
    b, a = before.get("elements", {}), after["elements"]
    tracked = "relationships" in before  # snapshots before 0.2.0 hold no relationships
    rels_before = {relationship_key(r): r for r in before.get("relationships", [])}
    rels_after = {relationship_key(r): r for r in after["relationships"]}
    if args.phase:
        pack = core.load_pack(args.rule_pack)
        core.require_phase(pack, args.phase)
        spec = pack.phases[args.phase]
        layers, types, append_only = spec["layers"], spec["types"], spec["append_only"]
        outside = lambda el: bool(layers) and (el["layer"] not in layers or (el["layer"] in types and el["type"] not in types[el["layer"]]))
        result["added_outside_phase"] = [e for e in result["added"] if outside(a[e["id"]])]
        touched = sorted({e["id"] for e in result["removed"]} | {e["id"] for key in ("renamed", "retyped", "gap_changes", "changed") for e in result[key]})
        # Elements this phase may not edit: outside its layers or types, or in a layer it may only append to.
        result["changed_outside_phase"] = [
            with_change_ref({"id": e, "type": (a.get(e) or b[e])["type"], "layer": (a.get(e) or b[e])["layer"], "removed": e not in a}, a.get(e) or b[e])
            for e in touched if layers and (outside(b.get(e) or a[e]) or (b.get(e) or a[e])["layer"] in append_only)
        ]
        if tracked:
            # Relationships this phase may not add or remove: outside its layers, unless an
            # `append_relationships` allowance lets it add that kind; any removal in an append-only layer.
            allowed = lambda r: any(r["layer"] == x["layer"] and r["type"] == x["type"] and (x.get("label") is None or r.get("label") == x["label"]) for x in spec["append_relationships"])
            result["relationships_outside_phase"] = [
                with_change_ref({"relationship": relationship_text(r), "layer": r["layer"], "removed": removed}, r)
                for removed, keys, pool in ((False, sorted(rels_after.keys() - rels_before.keys()), rels_after), (True, sorted(rels_before.keys() - rels_after.keys()), rels_before))
                for r in (pool[k] for k in keys)
                if layers and ((r["layer"] not in layers and (removed or not allowed(r))) or (removed and r["layer"] in append_only))
            ]
        if args.phase == "h":
            result["change_attribution"] = change_attribution(result)
    fmt = getattr(args, "format", None) or "json"
    text = {"json": lambda r: json.dumps(r, indent=2) + "\n", "text": diff_text, "md": diff_markdown}[fmt](result)
    out = getattr(args, "out", None)
    if not out:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        sys.stdout.write(text)
        return 0
    try:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise core.InputError(f"cannot write {out}: {exc}") from exc
    summary = {"ok": True, "format": fmt, "out": out, "counts": diff_counts(result)}
    if "change_attribution" in result:
        summary["change_attribution"] = result["change_attribution"]["counts"]
    print(json.dumps(summary, indent=2))
    return 0

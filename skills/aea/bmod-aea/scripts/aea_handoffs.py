#!/usr/bin/env python3
"""aea_handoffs: the role-targeted handoffs and Phase H change requests of `aea_model.py`.

`guardrails` gathers what the business analyst and product manager must plan inside (drivers and outcomes, the target
capability boundaries and gaps, value streams, principles, the constraints and dispensations still in force, open
decisions and open change requests), and `run_guardrails` is `handoff --target ba` with its EA Guardrails & Capability
Context Pack (`guardrails_markdown`, `ea-guardrails.md`). `change_requests` reads every TOGAF® ADM Phase H change
request with its drivers, work packages and the elements it applies to (`is_change_request`, `change_request_index`,
`question_change_request`, `change_request_questions`, `change_request_rows`), `render_change_requests` writes
views/change-requests.md, and `return_receipt_template` is the `ingest-decision` receipt shape a handoff shows.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every
public name here, so `aea_model.change_requests`, `core.governance_kind` in aea_gates.py, `r.core.change_request_qa`
in aea_publish.py and the CLI work as before.
"""

from __future__ import annotations

import json
import re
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


# ---------------------------------------------------------------- role-targeted handoffs (v1.5)

HANDOFF_TARGETS = ("ba", "pm", "sa")
GUARDRAILS_FILE = "ea-guardrails.md"
TARGET_AGENTS = {"ba": ("Mary, the Business Analyst", "bmad-agent-analyst"), "pm": ("John, the Product Manager", "bmad-agent-pm"),
                 "sa": ("Winston, the Solution Architect", "bmad-agent-architect")}
DRIVER_TYPES = ("Driver", "Assessment")
OUTCOME_TYPES = ("Goal", "Objective", "Outcome")


def governance_kind(element: dict) -> str | None:
    """`dispensation` for a Phase G or H dispensation or waiver, `record` for any other governance record, else None."""
    found = core.governance_section(element)
    if not found:
        return None
    return "dispensation" if found[1].startswith(("dispensation", "waiver")) else "record"


CHANGE_REQUEST_CLOSED = ("implemented", "rejected")
CHANGE_REQUEST_LABEL = re.compile(r"^CR-?\d+$", re.IGNORECASE)
CHANGE_REQUEST_STATUS_KEYS = ("status", "state", "decision", "outcome", "triage")
CHANGE_REQUEST_LINKS = {"driven by": "drivers", "implemented by": "work_packages", "applies to": "applies_to"}
CHANGE_REQUEST_FIELDS = {"drivers": ("driver", "drivers"), "work_packages": ("work_package", "work_packages"), "applies_to": ("applies_to",)}


def change_request_ref(element: dict) -> str | None:
    """The `CR<n>` label in an element's `source`, when it has one."""
    return next((p.strip() for p in str(element.get("source", "")).split(",") if CHANGE_REQUEST_LABEL.match(p.strip())), None)


def is_change_request(element: dict) -> bool:
    """A Phase H change request: a Change Management record in the `Change requests` section, or any record cited `CR<n>`."""
    return core.governance_section(element) == ("h", "change requests") or change_request_ref(element) is not None


CHANGE_REQUEST_CITATION = re.compile(r"\bCR-?\d+\b", re.IGNORECASE)
CHANGE_REQUEST_DECIDED = ("approved", "rejected", "implemented")


def change_request_key(value) -> str:
    """A change request reference as compared: case ignored, `CR-2` read as `cr2`."""
    return re.sub(r"^cr-?(\d+)$", r"cr\1", str(value).strip().casefold())


def change_request_index(elements) -> dict[str, str]:
    """{id or `CR<n>` ref, as change_request_key reads it: change request id} over (id, element) pairs."""
    index = {}
    for eid, element in elements:
        if isinstance(element, dict) and is_change_request(element):
            index[change_request_key(eid)] = eid
            if change_request_ref(element):
                index.setdefault(change_request_key(change_request_ref(element)), eid)
    return index


def question_change_request(question: dict, index: dict[str, str]) -> str | None:
    """The change request an open question is linked to, first match wins: its `change_request` field, then an `about`
    naming a change request's id or ref, then a `CR<n>` cited in its text. An explicit `change_request` that names no
    change request links it to none. `applies_to` and descriptions never link a question."""
    explicit = question.get("change_request")
    if isinstance(explicit, str) and explicit.strip():
        return index.get(change_request_key(explicit))
    about = question.get("about")
    if isinstance(about, str) and change_request_key(about) in index:
        return index[change_request_key(about)]
    for cited in CHANGE_REQUEST_CITATION.findall(str(question.get("question") or "")):
        if change_request_key(cited) in index:
            return index[change_request_key(cited)]
    return None


def change_request_questions(model: core.Model) -> dict[str, list[dict]]:
    """{change request id: the open questions linked to it} for every change request with at least one."""
    index = change_request_index(model.elements.items())
    linked: dict[str, list[dict]] = {}
    for q in model.open_questions:
        cr = question_change_request(q, index)
        if cr:
            linked.setdefault(cr, []).append(q)
    return linked


def change_requests(model: core.Model, open_only: bool = False) -> list[dict]:
    """Every change request in the model, in CR order: {id, name, ref, status, kind, drivers, work_packages, applies_to, open, answers}.
    Drivers, work packages and the elements it applies to come from its `driven by`, `implemented by` and `applies to`
    associations (either direction), a Work Package that realizes it, and its `driver`, `work_package` and `applies_to`
    attributes. A change request is open (active) unless its status is `implemented` or `rejected`. `answers` are the
    closed questions recorded on it (`attributes.answers`)."""
    el = model.elements
    found = [e for e, x in el.items() if is_change_request(x)]
    links = {e: {key: [] for key in CHANGE_REQUEST_FIELDS} for e in found}
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        key = CHANGE_REQUEST_LINKS.get(str(rel.get("label") or "").strip().lower())
        if key and s in links and t in el:
            links[s][key].append(t)
        elif key and t in links and s in el:
            links[t][key].append(s)
        elif t in links and rel.get("type") == "realization" and el.get(s, {}).get("type") == "Work Package":
            links[t]["work_packages"].append(s)
    rows = []
    for e in found:
        values = core.attributes_of(el[e])
        for key, fields in CHANGE_REQUEST_FIELDS.items():
            for f in fields:
                links[e][key] += [str(v) for v in core.as_list(values.get(f) or []) if str(v).strip()]
        status = next((core.status_word(values[k]) for k in CHANGE_REQUEST_STATUS_KEYS if values.get(k) not in (None, "")), None)
        kind = values.get("kind")
        answers = values.get("answers")
        rows.append({"id": e, "name": core.name(model, e), "ref": change_request_ref(el[e]), "status": status, "kind": str(kind) if kind else None,
                     **{key: list(dict.fromkeys(v)) for key, v in links[e].items()}, "open": status not in CHANGE_REQUEST_CLOSED,
                     "answers": [a for a in answers if isinstance(a, dict)] if isinstance(answers, list) else []})
    number = lambda c: int(re.sub(r"\D", "", c["ref"])) if c["ref"] else float("inf")
    rows.sort(key=lambda c: (number(c), c["name"].casefold(), c["id"]))
    return [c for c in rows if c["open"]] if open_only else rows


def change_request_qa(c: dict, linked: dict[str, list[dict]]) -> list[str]:
    """A change request's linked open questions (`Open: ...`, with owner) then its recorded answers (`Answered: ... → ...`),
    as plain text items; `linked` is change_request_questions(model)."""
    items = [f"Open: {q['question']}" + (f" (owner: {q['owner']})" if q.get("owner") else "") for q in linked.get(c["id"], [])]
    for a in c.get("answers") or []:
        question, answer = str(a.get("question") or "").strip(), a.get("answer")
        items.append(f"Answered: {question}" + (f" \u2192 {core.attribute_value(answer)}" if answer not in (None, "") else "")
                     + (f" ({a['closed_on']})" if a.get("closed_on") else ""))
    return [core.repair_text(i) for i in items]


def change_request_rows(model: core.Model, crs: list[dict]) -> list[str]:
    """A Markdown table of change requests, as the guardrails pack and views/change-requests.md print them, with each
    one's linked open questions and recorded answers."""
    ref = lambda e: f"{core.cell_text(core.name(model, e))} `{e}`" if e in model.elements else f"`{e}`"
    linked = change_request_questions(model)
    lines = ["| Ref | Change request | Kind | Status | Driven by | Implemented by | Applies to | Open Questions & Answers |", "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {c['ref'] or ''} | {ref(c['id'])} | {c['kind'] or ''} | {c['status'] or 'not stated'} | {', '.join(ref(x) for x in c['drivers'])} | "
              f"{', '.join(ref(x) for x in c['work_packages'])} | {', '.join(ref(x) for x in c['applies_to'])} | "
              f"{'; '.join(core.cell_text(i) for i in change_request_qa(c, linked))} |" for c in crs]
    return lines


def render_change_requests(model: core.Model, pack: core.RulePack) -> str:
    """views/change-requests.md: every Phase H change request, open (active) first, then implemented or rejected, each
    with what drives it, the work packages that implement it, what it applies to, and its open questions and answers."""
    crs = change_requests(model)
    active = [c for c in crs if c["open"]]
    closed = [c for c in crs if not c["open"]]
    questions = sum(len(v) for v in change_request_questions(model).values())
    answers = sum(len(c["answers"]) for c in crs)
    lines = ["# Change requests", "", core.GENERATED_NOTE.format(command="render"), "",
             f"{len(crs)} change request{'s' if len(crs) != 1 else ''}: {len(active)} open or active, {len(closed)} implemented or rejected; "
             f"{questions} linked open question{'s' if questions != 1 else ''}, {answers} recorded answer{'s' if answers != 1 else ''}.", "",
             "## Open / active", ""]
    lines += change_request_rows(model, active) if active else ["No change request is open."]
    if closed:
        lines += ["", "## Implemented or rejected", ""] + change_request_rows(model, closed)
    return "\n".join(lines) + "\n"


def ordered_by_name(model: core.Model, ids) -> list[str]:
    return sorted(ids, key=lambda e: (core.name(model, e).casefold(), e))


def ids_of_types(model: core.Model, types: tuple) -> list[str]:
    return ordered_by_name(model, [e for e, el in model.elements.items() if el.get("type") in types])


def guardrails(model: core.Model, pack: core.RulePack, today=None) -> dict:
    """What the business analyst and product manager must plan inside: the drivers and outcomes, the target capability
    boundaries and gaps, the value streams, the enterprise principles, the constraints and dispensations still in force and
    the open decisions. Reads the model as it is; nothing in it is required."""
    import datetime as dt
    today = today or dt.date.today()
    owned = core.owners(model, pack)
    parents = core.capability_parents(model, pack)
    stage_parent = core.value_stream_parents(model, pack)
    capabilities = []
    for e in ids_of_types(model, ("Business Capability",)):
        el, values = model.elements[e], core.attributes_of(model.elements[e])
        capabilities.append({"id": e, "name": core.name(model, e), "gap": el.get("gap"), "gap_note": el.get("gap_note") or "", "parent": parents.get(e),
                             "owners": owned.get(e, []), "baseline_maturity": values.get("baseline_maturity"), "target_maturity": values.get("target_maturity")})
    streams = []
    for e in ids_of_types(model, ("Value Stream",)):
        if e in stage_parent:
            continue
        stages = sorted((s for s, p in stage_parent.items() if p == e), key=lambda s: (model.elements[s].get("order") or 0, core.name(model, s)))
        streams.append({"id": e, "name": core.name(model, e), "gap": model.elements[e].get("gap"), "stages": stages})
    constraints, dispensations = [], []
    for e in ids_of_types(model, ("Constraint", "Requirement")):
        kind = governance_kind(model.elements[e])
        if kind == "dispensation":
            if core.dispensation_in_force(model.elements[e], today):  # v2.6.0: a requested waiver is not in force
                expires = core.record_expiry(model.elements[e])
                dispensations.append({"id": e, "name": core.name(model, e), "expires": expires.isoformat() if expires else None})
        elif kind is None and model.elements[e]["type"] == "Constraint":
            constraints.append(e)
    case = core.enterprise_case(model) or {}
    return {
        "drivers": ids_of_types(model, DRIVER_TYPES), "outcomes": ids_of_types(model, OUTCOME_TYPES),
        "strategic_intent": case.get("strategic_intent"), "case_outcomes": [str(o) for o in core.as_list(case.get("outcomes") or [])],
        "capabilities": capabilities, "gaps": ids_of_types(model, ("Gap",)), "value_streams": streams,
        "principles": ids_of_types(model, ("Principle",)), "constraints": constraints, "dispensations": dispensations,
        "open_questions": model.open_questions, "change_requests": change_requests(model, open_only=True),
    }


RETURN_RECEIPT_ORIGIN = {"ba": "po", "pm": "po", "po": "po", "sa": "sa", "arb": "arb"}


def return_receipt_template(origin: str, work_package: str | None = None, model_fingerprint: str | None = None) -> str:
    """The `ingest-decision` return receipt shape as YAML, for a handoff to show the agent how to report back. Every key
    is one `plan_decisions` accepts; the values in angle brackets are placeholders to fill from the model's ids. With
    `model_fingerprint` (v2.7.1) the receipt is pinned to the model version the handoff was cut from: it carries
    `base_model_fingerprint`, and `ingest-decision` refuses it once the model has changed since, unless `--allow-stale`."""
    wp = work_package or "<work-package-id>"
    pinned = ([f"base_model_fingerprint: \"{model_fingerprint}\"   # the model version this handoff was cut from; keep it as given"]
              if model_fingerprint else [])
    return "\n".join([
        f"from: {origin}                  # sa (Winston) | po (Sofia) | arb (review board)",
        f"by: {core.DECISION_ORIGINS.get(origin, '<name>')}",
        "date: <YYYY-MM-DD>",
        *pinned,
        f"work_package: {wp}         # the default for entries that name none",
        "decisions:                # Phase G: kind adr (architecture decision, kept as an `adrs:` ADR<n> record) or sbb (building block selection, needs product);",
        "                          # status proposed | under_review | accepted | rejected | superseded (needs superseded_by: ADR<n>)",
        "  - {kind: adr, title: <title>, status: accepted, decision: <what was decided>, rationale: <why>,",
        "     applies_to: [<element-id>], principles: [<principle-id>]}",
        "waivers:                  # dispensation requests; status requested, an approved one needs expires",
        "  - {title: <title>, status: requested, expires: <YYYY-MM-DD>, principles: [<principle-id>],",
        "     applies_to: [<element-id>], rationale: <why>, conditions: <exit plan>}",
        "change_requests:          # Phase H: kind incremental | targeted_update | new_cycle; status raised | under_review | approved | rejected | deferred | implemented",
        "  - {title: <title>, kind: incremental, status: raised, rationale: <why>, driver: <driver-id>,",
        f"     work_package: {wp}, applies_to: [<element-id>], close_questions: none}}   # none | linked | [{{about, question}}], decided CRs only",
        "work_packages:            # status planned -> in_progress -> completed, never back",
        f"  - {{id: {wp}, status: in_progress, note: <note>}}",
        "questions_closed:         # answers an open question recorded in the model",
        "  - {about: <element-id>, question: <the open question as recorded>, answer: <the answer>}",
        "flow_controls:            # optional: a flow's attested controls; type may be left out when one relationship links the pair",
        "  - {source: <element-id>, target: <element-id>, type: flow, encryption: TLS 1.3, tokenized: true, security_reviewed: <review ref>}",
    ]) + "\n"


RETURN_RECEIPT_STEPS = [
    "Report decisions back as one JSON or YAML receipt in this shape; keep only the sections you need, at least one of `decisions`, "
    "`waivers`, `change_requests`, `work_packages`, `questions_closed` or `flow_controls`.",
    "Validate it first, writing nothing: `aea_model.py ingest-decision --repository <repo> --source <receipt.json> --dry-run`. "
    "Fix every problem it reports, then rerun without `--dry-run` to apply it.",
    "A change request that closes questions records each answer under its `attributes.answers`; never edit `model/*.yaml` directly.",
    "Keep `base_model_fingerprint` as given: `ingest-decision` refuses a receipt cut from an older model version. If it does, regenerate "
    "the handoff, or pass `--allow-stale` once you have checked the decisions still hold against the current model.",
]


def return_receipt_markdown(origin: str, work_package: str | None = None, model_fingerprint: str | None = None) -> list[str]:
    """The **Return receipt (`ingest-decision`)** section of a handoff, as Markdown lines."""
    return (["## Return receipt (`ingest-decision`)", ""] + [f"- {s}" for s in RETURN_RECEIPT_STEPS]
            + ["", "```yaml", *return_receipt_template(origin, work_package, model_fingerprint).rstrip("\n").split("\n"), "```"])


def guardrails_markdown(model: core.Model, g: dict, target: str, label: str, initiative: dict | None = None,
                        fingerprint: str | None = None) -> str:
    """The EA Guardrails & Capability Context Pack. `fingerprint` is the model version it is pinned to
    (core.model_fingerprint of the whole model, the default)."""
    who, skill = TARGET_AGENTS[target]
    fingerprint = fingerprint or core.model_fingerprint(model)
    el = model.elements
    ref = lambda e: f"{core.cell_text(core.name(model, e))} `{e}`"
    lines = ["# EA Guardrails & Capability Context Pack", "",
             f"_Generated by `aea_model.py handoff --target {target}` from `model/*.yaml`. Edit the YAML, not this file._", "",
             f"- Model: {label}", f"- Model fingerprint: `{fingerprint}`", f"- For: {who} (`{skill}`)"]
    if initiative:
        lines.append(f"- Initiative scope: {core.initiative_label(initiative)}")
    lines += ["", "## How to use this pack", ""]
    if target == "ba":
        lines += ["- Frame the product brief and discovery inside the capability boundaries below: name the capability each finding concerns, by id.",
                  "- Treat the principles and active constraints as given; record a finding that challenges one as an open question for Vijay.",
                  "- Return discovery findings (new capabilities, actors, processes, applications) as JSON or CSV for `aea_model.py ingest`, never by editing the model."]
    else:
        lines += ["- Trace every PRD goal and epic to a driver, goal or outcome below, and every functional area to a capability, by id.",
                  "- Carry the principles and active constraints into the PRD as non-functional requirements; a dispensation is temporary and has an expiry.",
                  "- Scope changes that add or drop a capability, or cross a value stream boundary, go back to Vijay as findings for `aea_model.py ingest`."]
    lines += ["", "## Strategic drivers and outcomes", ""]
    if g["strategic_intent"]:
        lines += [f"**Strategic intent:** {g['strategic_intent']}", ""]
    rows = [(e, "") for e in g["drivers"] + g["outcomes"]]
    if rows:
        lines += ["| Kind | Driver or outcome | Measures |", "|---|---|---|"]
        lines += [f"| {el[e]['type']} | {ref(e)} | {core.cell_text(core.attribute_value(core.attributes_of(el[e]).get('measures', '')))} |" for e, _ in rows]
    lines += [f"- Business case outcome: {core.cell_text(o)}" for o in g["case_outcomes"]]
    if not rows and not g["case_outcomes"]:
        lines.append("The model records no driver, goal or outcome yet.")
    lines += ["", "## Target capability boundaries and gaps", ""]
    if g["capabilities"]:
        lines += ["| Capability | Within | Change | Maturity | Owner | Note |", "|---|---|---|---|---|---|"]
        for c in g["capabilities"]:
            maturity = " → ".join(str(v) for v in (c["baseline_maturity"], c["target_maturity"]) if v is not None)
            lines.append(f"| {ref(c['id'])} | {ref(c['parent']) if c['parent'] else ''} | {c['gap'] or 'not assessed'} | {maturity} | "
                         f"{', '.join(core.name(model, o) for o in c['owners'])} | {core.cell_text(c['gap_note'])} |")
    else:
        lines.append("The model records no business capability yet.")
    if g["gaps"]:
        lines += ["", "Gaps the roadmap closes:", ""] + [f"- {ref(e)}: {core.cell_text(el[e].get('description') or '')}".rstrip(": ") for e in g["gaps"]]
    lines += ["", "## Value streams", ""]
    lines += [f"- {ref(v['id'])}" + (f": {' → '.join(core.cell_text(core.name(model, s)) for s in v['stages'])}" if v["stages"] else "") + (f" ({v['gap']})" if v["gap"] else "")
              for v in g["value_streams"]] or ["The model records no value stream yet."]
    lines += ["", "## Enterprise principles", ""]
    lines += [f"- {ref(e)}" + (f": {core.cell_text(el[e]['description'])}" if el[e].get("description") else "") for e in g["principles"]] or ["The model records no architecture principle yet."]
    lines += ["", "## Active constraints", ""]
    lines += [f"- {ref(e)}" + (f": {core.cell_text(el[e]['description'])}" if el[e].get("description") else "") for e in g["constraints"]] or ["No constraint is recorded."]
    if g["dispensations"]:
        lines += ["", "Active dispensations (temporary, plan without relying on them past expiry):", ""]
        lines += [f"- {ref(d['id'])}, " + (f"expires {d['expires']}" if d["expires"] else "no expiry stated") for d in g["dispensations"]]
    lines += ["", "## Open decisions", ""]
    lines += [f"- `{q['about']}`: {core.cell_text(q['question'])}" + (f" (owner: {core.cell_text(q['owner'])})" if q.get("owner") else " (no owner yet)") for q in g["open_questions"]] or ["None."]
    crs = g.get("change_requests") or []
    if crs:
        lines += ["", "## Open / active change requests", "",
                  "Phase H change requests not yet implemented or rejected: the architecture they touch may still change, so plan around them "
                  "and check with Vijay before committing scope that depends on it.", ""] + change_request_rows(model, crs)
    lines += ["", "## Boundary", "",
              "The capability map, value streams, principles and constraints stay with the enterprise model and Vijay, the Chief Enterprise Architect "
              "(`aea-agent-chief-architect`). Product scope inside them is yours. Anything that adds, splits or drops a capability, changes a value stream, "
              "or cannot meet a principle or constraint goes back to Vijay: as findings for `aea_model.py ingest`, or as a dispensation request for "
              "`aea_model.py ingest-decision`.", ""]
    lines += return_receipt_markdown(RETURN_RECEIPT_ORIGIN.get(target, "po"), model_fingerprint=fingerprint)
    lines += ["", "## Guardrail manifest", "", "```yaml", f"target: {target}"]
    if initiative:
        lines.append(f"initiative: {initiative['id']}")
    manifest = {"drivers": g["drivers"], "outcomes": g["outcomes"], "capabilities": [c["id"] for c in g["capabilities"]], "gaps": g["gaps"],
                "value_streams": [v["id"] for v in g["value_streams"]], "principles": g["principles"], "constraints": g["constraints"],
                "dispensations": [d["id"] for d in g["dispensations"]]}
    if crs:
        manifest["change_requests"] = [c["id"] for c in crs]
    lines +=[f"{k}: [{', '.join(v)}]" for k, v in manifest.items()] + [f"open_questions: {len(g['open_questions'])}", "```"]
    return "\n".join(lines) + "\n"


def guardrails_path(args, model: core.Model) -> Path:
    """--out as a .md file, or a folder for ea-guardrails.md; default <repository>/handoff/ (initiatives/<id>/ under it)."""
    if args.out:
        out = Path(args.out)
        return out if out.suffix.lower() == ".md" else out / GUARDRAILS_FILE
    return core.initiative_folder(Path(args.repository) / "handoff", model) / GUARDRAILS_FILE


def run_guardrails(args) -> int:
    if args.work_package or args.all or args.list:
        raise core.InputError(f"--target {args.target} writes the enterprise guardrails pack ({GUARDRAILS_FILE}) and takes no --work-package, --all or --list; "
                         "use --target pm or sa for a work package")
    pack, model, findings = core.scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before handing off", "findings": errors}, indent=2))
        return 1
    fingerprint = core.model_fingerprint(model)  # the whole model's version, before any tailoring cut
    model = core.scope_to_tailoring(model, pack)
    g = guardrails(model, pack)
    path = guardrails_path(args, model)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(guardrails_markdown(model, g, args.target, core.model_label(args, model), model.initiative, fingerprint),
                        encoding="utf-8", newline="\n")
    except OSError as exc:
        raise core.InputError(f"cannot write {path}: {exc}") from exc
    who, skill = TARGET_AGENTS[args.target]
    result = {"ok": True, "target": args.target, "for": {"agent": who, "skill": skill}, "written": [str(path)], "model_fingerprint": fingerprint,
              "counts": {"drivers": len(g["drivers"]), "outcomes": len(g["outcomes"]), "capabilities": len(g["capabilities"]), "gaps": len(g["gaps"]),
                         "value_streams": len(g["value_streams"]), "principles": len(g["principles"]), "constraints": len(g["constraints"]),
                         "dispensations": len(g["dispensations"]), "open_questions": len(g["open_questions"]),
                         "change_requests": len(g["change_requests"])}}
    if model.initiative:
        result["initiative"] = model.initiative
    if core.tailoring_summary(model):
        result["tailoring"] = core.tailoring_summary(model)
    print(json.dumps(result, indent=2))
    return 0

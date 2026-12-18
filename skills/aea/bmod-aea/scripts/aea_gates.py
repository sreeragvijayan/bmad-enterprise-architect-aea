#!/usr/bin/env python3
"""aea_gates: the ARB gate readiness checklists and first-class dispensations of `aea_model.py`.

`gate_readiness` judges each TOGAF® ADM governance gate an architecture review board holds (`GATES`: `a`, `bcd`, `ef`
and `gh`) from its checklist items (`gate_a_items`, `gate_bcd_items`, `gate_ef_items`, `gate_gh_items`, plus the
collision, sequencing, open decision and rule check items), and `run_gate_check` is the `gate-check` command with its
Markdown report (`gate_report_markdown`). `check_dispensations` warns on lapsed or unratified dispensations
(`is_dispensation`, `dispensation_fields`), and the Phase G and H record helpers (`governance_section`, `record_active`,
`record_expiry`, `change_request_status`) serve the rest of the model too. From v2.6.0 `dispensation_in_force` (the one
aea_adr.dispensation_status contract) decides which dispensations count as active cover.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every
public name here, so `aea_model.gate_readiness`, `core.is_dispensation` in aea_adr.py and the CLI work as before.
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


# ---------------------------------------------------------------- ARB gate readiness

# The TOGAF® ADM governance gates an architecture review board holds, each with the model layers its open decisions
# concern. `gh` is reached once the model holds a Phase G or H record; the others once a layer of theirs holds an element.
GATES = (
    ("a", "Architecture Vision approval", "Phase A", ("motivation", "strategy")),
    ("bcd", "Architecture Definition review", "Phases B, C and D", ("strategy", "business", "application", "technology", "other")),
    ("ef", "Implementation and Migration Plan approval", "Phases E and F", ("implementation",)),
    ("gh", "Implementation governance and change review", "Phases G and H", ()),
)
GATE_IDS = tuple(g[0] for g in GATES)
GATE_STATUSES = ("pass", "warn", "fail")
GOVERNANCE_SOURCES = {"implementation governance": "g", "change management": "h"}
RECORD_INACTIVE = {"closed", "expired", "revoked", "withdrawn", "resolved", "rejected", "retired", "lifted", "superseded", "done", "complete", "completed"}
RECORD_EXPIRY_KEYS = ("expires", "expiry", "expiry_date", "until", "valid_until", "end", "end_date")
RECORD_STATUS_KEYS = ("status", "state", "compliance", "outcome", "decision", "triage", "result")
NON_COMPLIANT = re.compile(r"\bnon[- ]?compliant\b|\bnot compliant\b|\bfail", re.IGNORECASE)
UNDECIDED = re.compile(r"\b(?:pending|open|proposed|under[ _-]review|tbd|to be decided|new|raised)\b", re.IGNORECASE)


def governance_section(element: dict) -> tuple[str, str] | None:
    """(`g` or `h`, section in lower case) for an element Phase G or H wrote, from its `source`; else None."""
    parts = [p.strip() for p in str(element.get("source", "")).split(",")]
    phase = GOVERNANCE_SOURCES.get(parts[0].lower()) if parts else None
    return (phase, parts[1].lower() if len(parts) > 1 else "") if phase else None


def record_words(element: dict) -> str:
    values = core.attributes_of(element)
    return " ".join(str(values[k]).strip().lower() for k in RECORD_STATUS_KEYS if k in values)


def record_expiry(element: dict):
    import datetime as dt
    values = core.attributes_of(element)
    for key in RECORD_EXPIRY_KEYS:
        value = values.get(key)
        if isinstance(value, dt.datetime):
            return value.date()
        if isinstance(value, dt.date):
            return value
        if isinstance(value, str):
            try:
                return dt.date.fromisoformat(value.strip()[:10])
            except ValueError:
                continue
    return None


def record_active(element: dict, today) -> bool:
    """A dispensation is active unless its status says it is over or its expiry date has passed (as the governance pack)."""
    values = core.attributes_of(element)
    words = {str(values[k]).strip().lower() for k in ("status", "state") if k in values}
    expires = record_expiry(element)
    return not (words & RECORD_INACTIVE) and not (expires and expires < today)


# First-class dispensations (v1.9.0): a DSn record may carry `principle`, `granted_by`, `conditions`, `expires` and `status`
# (top level or under `attributes`). `check` warns when one has lapsed or was never ratified; a bare legacy record is left alone.
DISPENSATION_FIELDS = ("principle", "principles", "granted_by", "conditions", "expires", "expiry", "status")
DISPENSATION_APPROVER_KEYS = ("granted_by", "decided_by", "approved_by", "ratified_by")
DISPENSATION_UNRATIFIED = {"unratified", "pending_ratification", "pending-ratification", "pending ratification", "requested", "pending", "proposed"}  # = aea_adr's (a test keeps them equal)
DISPENSATION_CLOSED = RECORD_INACTIVE - {"expired"}
DISPENSATION_REF = re.compile(r"^DS-?\d+$", re.IGNORECASE)


def is_dispensation(element: dict) -> bool:
    """A Phase G or H dispensation or waiver (governance_kind), or any record whose source names a `DSn` label."""
    if core.governance_kind(element) == "dispensation":
        return True
    return any(DISPENSATION_REF.match(p.strip()) for p in str(element.get("source", "")).split(","))


def dispensation_fields(element: dict) -> dict:
    """The dispensation's own fields, read from the top level and then `attributes` (which wins)."""
    top = {k: element[k] for k in DISPENSATION_FIELDS + DISPENSATION_APPROVER_KEYS if element.get(k) not in (None, "", [], {})}
    return {**top, **core.attributes_of(element)}


def check_dispensations(model: core.Model, findings: list, today=None):
    """`dispensation-expired` for a dispensation past its `expires` date or with status `expired`; `dispensation-unratified`
    for a live one whose status awaits ratification or that names no approver (`granted_by`, or `decided_by`, `approved_by`,
    `ratified_by`). Revoked or otherwise closed dispensations, and records carrying none of the dispensation fields, raise nothing."""
    import datetime as dt
    today = today or dt.date.today()
    for eid, el in model.elements.items():
        if not is_dispensation(el):
            continue
        fields = dispensation_fields(el)
        if not any(k in fields for k in DISPENSATION_FIELDS + DISPENSATION_APPROVER_KEYS):
            continue  # a legacy record with no dispensation metadata
        status = str(fields.get("status", "")).strip().lower()
        expires = record_expiry({"attributes": fields})
        if status in DISPENSATION_CLOSED:
            continue
        if status == "expired" or (expires and expires < today):
            when = f" on {expires.isoformat()}" if expires and expires < today else ""
            findings.append(core.finding("warning", "dispensation-expired", f"Dispensation expired{when}" + (f" (status `{status}`)" if status else "")
                                    + "; renew it through the Architecture Board, or revoke it and bring the work back into compliance",
                                    file=el["_file"], element=eid))
            continue
        approver = next((fields[k] for k in DISPENSATION_APPROVER_KEYS if fields.get(k) not in (None, "")), None)
        if status in DISPENSATION_UNRATIFIED or approver is None:
            reason = f"its status is `{status}`" if status in DISPENSATION_UNRATIFIED else "it names no approver (`granted_by`)"
            findings.append(core.finding("warning", "dispensation-unratified", f"Dispensation is not ratified: {reason}; record who granted it and set `status: active`",
                                    file=el["_file"], element=eid))


def dispensation_in_force(element: dict, today) -> bool:
    """v2.6.0: a dispensation counts as active cover only by the one contract, aea_adr.dispensation_status (active or
    expiring): a requested (unratified) waiver, an expired or a closed one never does. Gates, the publish register and
    the handoffs read this; `check_dispensations` above still warns on the unratified and expired ones."""
    return core.dispensation_covers(element, today)


def gate_item(check: str, title: str, status: str, detail: str, elements=None) -> dict:
    item = {"check": check, "title": title, "status": status, "detail": detail}
    if elements:
        item["elements"] = list(dict.fromkeys(elements))  # each id once, in the order first named
    return item


def id_list(ids, limit: int = 8) -> str:
    ids = list(ids)
    text = ", ".join(f"`{i}`" for i in ids[:limit])
    return text + (f" and {len(ids) - limit} more" if len(ids) > limit else "")


def every(n: int, one: str, many: str, verb_one: str = "has", verb_many: str = "have") -> str:
    """`The 1 requirement is` or `All 3 requirements are`, for a passing item's detail."""
    return f"The {one} {verb_one}" if n == 1 else f"All {n} {many} {verb_many}"


def worst(statuses) -> str:
    statuses = list(statuses)
    return "fail" if "fail" in statuses else "warn" if "warn" in statuses else "pass"


def gate_reached(model: core.Model, pack: core.RulePack, gate: str) -> bool:
    if gate == "gh":
        return any(governance_section(el) for el in model.elements.values())
    layers = dict((g[0], g[3]) for g in GATES)[gate]
    if gate == "ef":
        return any(core.archimate_type(el, pack) in core.IMPLEMENTATION_TYPES and not governance_section(el) for el in model.elements.values())
    return any(el.get("_layer") in layers and not governance_section(el) and (gate != "a" or el.get("_layer") == "motivation" or core.archimate_type(el, pack) == "Capability")
               for el in model.elements.values())


def current_gate(model: core.Model, pack: core.RulePack) -> str | None:
    """The latest gate the model has reached: the one its rule check is judged at."""
    return next((g for g in reversed(GATE_IDS) if gate_reached(model, pack, g)), None)


def gate_check_phase(model: core.Model, pack: core.RulePack, gate: str) -> str | None:
    """The rule pack phase whose checks the current gate runs."""
    if gate == "gh":
        phase = "h" if any((governance_section(el) or ("",))[0] == "h" for el in model.elements.values()) else "g"
    elif gate == "a":
        phase = "a" if "strategy" in model.files or "a" in pack.phases else "preliminary"
    else:
        phase = core.latest_phase(model, pack)
    return phase if phase in pack.phases else None


def decisions_item(model: core.Model, gate: str, layers: tuple, current: bool, records: set) -> dict:
    """Open decisions the gate's board should table: about an element of its layers (a governance record at `gh`), or
    about the model as a whole at the current gate. Unowned ones fail the gate; owned ones are a warning to table."""
    def concerns(q):
        about = q.get("about")
        if about not in model.elements:
            return current
        el = model.elements[about]
        return about in records if gate == "gh" else (el.get("_layer") in layers and about not in records)
    questions = [q for q in model.open_questions if concerns(q)]
    unowned = [q for q in questions if not q.get("owner")]
    if unowned:
        return gate_item("open-decisions", "Open decisions and questions", "fail",
                         f"{len(unowned)} of {len(questions)} open decision{'s' if len(questions) != 1 else ''} name no owner; give each a role to settle it before the board", [q["about"] for q in unowned])
    if questions:
        owners_ = sorted({q["owner"] for q in questions})
        return gate_item("open-decisions", "Open decisions and questions", "warn",
                         f"{len(questions)} open decision{'s' if len(questions) != 1 else ''} to table, owned by {', '.join(owners_)}", [q["about"] for q in questions])
    return gate_item("open-decisions", "Open decisions and questions", "pass", "No open decision stands against this gate.")


def collision_item(findings: list) -> dict:
    hits = [f for f in findings if f["rule"] == "initiative-collision"]
    warn = [f for f in hits if f["severity"] == "warning"]
    if warn:
        return gate_item("initiative-collision", "Cross-initiative collisions", "fail",
                         f"{len(warn)} element{'s' if len(warn) != 1 else ''} changed by two or more active initiatives: {id_list(f['element'] for f in warn)}; agree which initiative owns each change",
                         [f["element"] for f in warn])
    if hits:
        return gate_item("initiative-collision", "Cross-initiative collisions", "warn",
                         f"{len(hits)} element{'s' if len(hits) != 1 else ''} also changed by a completed or proposed initiative: {id_list(f['element'] for f in hits)}", [f["element"] for f in hits])
    return gate_item("initiative-collision", "Cross-initiative collisions", "pass", "No two initiatives change the same element.")


def sequence_item(findings: list) -> dict:
    hits = [f for f in findings if f["rule"] == "plateau-sequence"]
    if hits:
        return gate_item("plateau-sequence", "Plateau sequencing", "fail",
                         f"{len(hits)} Work Package dependenc{'ies' if len(hits) != 1 else 'y'} run against the Plateau order: " + "; ".join(f["message"] for f in hits[:3]),
                         [f["element"] for f in hits])
    return gate_item("plateau-sequence", "Plateau sequencing", "pass", "Every Work Package lands on or before the Plateau of the Work Packages that depend on it.")


def rule_check_item(model: core.Model, pack: core.RulePack, phase: str | None, base_findings: list) -> dict:
    if phase is None:
        return gate_item("rule-check", "Rule check", "warn", "The rule pack defines no phase for this gate; the rule check was not run.")
    findings = [f for f in base_findings if f["severity"] == "error"]
    core.run_checks(model, pack, phase, findings)
    errors = [f for f in findings if f["severity"] == "error"]
    warnings = [f for f in findings if f["severity"] == "warning" and f["rule"] not in ("initiative-collision", "plateau-sequence", "s2e-draft")]
    if errors:
        rules = sorted({f["rule"] for f in errors})
        return gate_item("rule-check", "Rule check", "fail", f"`check --phase {phase}` reports {len(errors)} error{'s' if len(errors) != 1 else ''} ({', '.join(rules)})",
                         sorted({f["element"] for f in errors if f.get("element")}))
    if warnings:
        return gate_item("rule-check", "Rule check", "warn", f"`check --phase {phase}` reports no error and {len(warnings)} warning{'s' if len(warnings) != 1 else ''} ({', '.join(sorted({f['rule'] for f in warnings}))})")
    return gate_item("rule-check", "Rule check", "pass", f"`check --phase {phase}` reports no error or warning.")


def gate_a_items(model: core.Model, pack: core.RulePack) -> list[dict]:
    of = lambda *kinds: sorted(e for e, el in model.elements.items() if core.archimate_type(el, pack) in kinds)
    drivers, goals, stakeholders = of("Driver", "Assessment"), of("Goal"), of("Stakeholder")
    missing = [label for label, ids in (("Driver", drivers), ("Goal", goals)) if not ids]
    if missing and "motivation" in core.lite_omitted_layers(model):
        scope = gate_item("scope-charter", "Scope and charter", "pass", "Lite tailoring: the motivation layer is not modelled, so the vision's drivers and goals are not required here.")
    elif missing:
        scope = gate_item("scope-charter", "Scope and charter", "fail", f"The vision states no {' or '.join(missing)}: the architecture has no stated reason or aim to approve.")
    else:
        gaps = (["no Stakeholder is named"] if not stakeholders else []) + (["the initiative has no owner in manifest.yaml"] if model.initiative and not model.initiative.get("owner") else [])
        detail = f"{len(drivers)} driver{'s' if len(drivers) != 1 else ''}, {len(goals)} goal{'s' if len(goals) != 1 else ''}, {len(stakeholders)} stakeholder{'s' if len(stakeholders) != 1 else ''}"
        detail += f"; scope: initiative `{model.initiative['id']}`" + (f", owner {model.initiative['owner']}" if model.initiative.get("owner") else "") if model.initiative else ""
        scope = gate_item("scope-charter", "Scope and charter", "warn" if gaps else "pass", detail + ("; " + "; ".join(gaps) if gaps else "") + ".")
    cases = core.initiative_cases(model)
    scoped = (model.initiative or {}).get("id")
    case = cases.get(scoped) if scoped else None
    case = case or core.enterprise_case(model)
    if case and (case.get("strategic_intent") or case.get("summary")):
        bc = gate_item("business-case", "Business case", "pass", f"Strategic intent recorded{', sponsor ' + case['sponsor'] if case.get('sponsor') else ''}"
                       + (f"; {len(case['outcomes'])} outcome{'s' if len(case['outcomes']) != 1 else ''} stated" if case.get("outcomes") else "") + ".")
    elif case:
        bc = gate_item("business-case", "Business case", "warn", "A `business_case` is recorded but states no `strategic_intent` or `summary`.")
    else:
        bc = gate_item("business-case", "Business case", "warn", "No `business_case` in manifest.yaml: the board approves the vision without a recorded strategic intent or investment case.")
    return [scope, bc]


def gate_bcd_items(model: core.Model, pack: core.RulePack, records: set) -> list[dict]:
    layers = {el.get("_layer") for e, el in model.elements.items() if e not in records}
    excluded = core.excluded_domains(model)
    required = [layer for layer in ("business", "application", "technology") if layer not in excluded]
    missing = [layer for layer in required if layer not in layers]
    note = f" ({', '.join(excluded)} out of the tailored scope)" if excluded else ""
    if not required:
        coverage = gate_item("architecture-coverage", "Architecture domains defined", "pass", f"The tailored scope needs no business, application or technology layer{note}.")
    else:
        done = (" and ".join(required) if len(required) < 3 else "Business, application and technology").capitalize()
        coverage = gate_item("architecture-coverage", "Architecture domains defined", "fail" if missing and len(missing) == len(required) else "warn" if missing else "pass",
                             (f"{done} layer{'s' if len(required) != 1 else ''} {'all hold' if len(required) == 3 else 'hold' if len(required) != 1 else 'holds'} elements{note}." if not missing
                              else f"No element yet in the {', '.join(missing)} layer{'s' if len(missing) != 1 else ''}{note}."))
    gap_types = set(pack.gap_types())
    pending = sorted(e for e, el in model.elements.items() if el["type"] in gap_types and el.get("gap") is None and e not in records and not core.out_of_domain(model, pack, e))
    assessed = gate_item("gaps-assessed", "Baseline to target gaps assessed", "warn" if pending else "pass",
                         f"{len(pending)} element{'s' if len(pending) != 1 else ''} with no `gap`: {id_list(pending)}" if pending else "Every element the gap analysis covers carries a `gap`.", pending)
    owned, asked = core.owners(model, pack), {q["about"] for q in model.open_questions}
    caps = [e for e, el in model.elements.items() if core.archimate_type(el, pack) == "Capability" and el.get("gap") != "eliminated"]
    orphans, pending_owner = sorted(c for c in caps if not owned[c] and c not in asked), sorted(c for c in caps if not owned[c] and c in asked)
    ownership = gate_item("capability-ownership", "Capability ownership", "fail" if orphans else "warn" if pending_owner else "pass",
                          f"{len(orphans)} capabilit{'ies' if len(orphans) != 1 else 'y'} with no owner and no open question: {id_list(orphans)}" if orphans else
                          f"{len(pending_owner)} capabilit{'ies' if len(pending_owner) != 1 else 'y'} awaiting an owner decision: {id_list(pending_owner)}" if pending_owner else
                          f"{every(len(caps), 'capability', 'capabilities')} one owner." if caps else "No capability modelled.", orphans or pending_owner)
    rows = [r for r in core.traceability(model, pack) if r["kind"] == "Requirement" and r["id"] not in records] if core.has_traceability(model, pack) else []
    loose = [r["id"] for r in rows if r["status"] == "not addressed"]
    realized = gate_item("requirements-realized", "Requirements realized", "warn" if loose else "pass",
                         f"{len(loose)} requirement{'s' if len(loose) != 1 else ''} no architecture element, Gap or Work Package answers: {id_list(loose)}" if loose else
                         f"{every(len(rows), 'requirement', 'requirements', 'is', 'are')} realized or scheduled." if rows else "No requirement modelled.", loose)
    return [coverage, assessed, ownership, realized]


def gate_ef_items(model: core.Model, pack: core.RulePack, findings: list, today=None) -> list[dict]:
    kind = {e: core.archimate_type(el, pack) for e, el in model.elements.items()}
    wps = sorted(e for e in model.elements if kind[e] == "Work Package")
    items = [gate_item("work-packages", "Work packages planned", "pass" if wps else "fail",
                       f"{len(wps)} Work Package{'s' if len(wps) != 1 else ''} planned." if wps else "No Work Package plans the change yet.")]
    reached, gap_types = core.delivered(model, pack), set(pack.gap_types())
    unscheduled = sorted(e for e, el in model.elements.items() if el.get("gap") in ("new", "enhanced") and el["type"] in gap_types and e not in reached and not core.out_of_domain(model, pack, e))
    items.append(gate_item("changes-scheduled", "Target changes scheduled", "fail" if unscheduled else "pass",
                           f"{len(unscheduled)} new or enhanced element{'s' if len(unscheduled) != 1 else ''} no Work Package delivers: {id_list(unscheduled)}" if unscheduled else
                           "Every new or enhanced element is delivered by a Work Package.", unscheduled))
    rows = [r for r in core.traceability(model, pack) if r["kind"] == "Requirement"] if core.has_traceability(model, pack) else []
    open_reqs = [r["id"] for r in rows if not r["work_packages"] and not r["gaps"]]
    items.append(gate_item("requirements-addressed", "Requirements addressed", "warn" if open_reqs else "pass",
                           f"{len(open_reqs)} requirement{'s' if len(open_reqs) != 1 else ''} with no Work Package or Gap: {id_list(open_reqs)}" if open_reqs else
                           f"{every(len(rows), 'requirement', 'requirements', 'is', 'are')} linked to a Work Package or Gap." if rows else "No requirement modelled.", open_reqs))
    sequence = core.plateau_sequence(model, pack)
    placed = core.work_package_plateaus(model, pack, sequence)
    unplaced = sorted(w for w in wps if not placed.get(w)) if sequence else []
    gaps = sorted(e for e in model.elements if kind[e] == "Gap")
    unclosed = [g for g in gaps if not any(kind.get(o) == "Work Package" for o in core.targets(model, pack, g, ("association",), "out") + core.targets(model, pack, g, ("association",), "in"))
                and not any({t for d in core.targets(model, pack, w, ("realization",), kinds=("Deliverable",)) for t in core.targets(model, pack, d, ("realization",))}
                            & set(core.targets(model, pack, g, ("association",), "out") + core.targets(model, pack, g, ("association",), "in")) for w in wps)]
    problems = ([f"{len(unclosed)} Gap{'s' if len(unclosed) != 1 else ''} no Work Package closes: {id_list(unclosed)}"] if unclosed else []) + \
               ([f"{len(unplaced)} Work Package{'s' if len(unplaced) != 1 else ''} on no Plateau: {id_list(unplaced)}"] if unplaced else [])
    items.append(gate_item("gaps-scheduled", "Gaps and work packages scheduled", "warn" if problems else "pass",
                           "; ".join(problems) if problems else "Every Gap has a Work Package closing it, and every Work Package lands on a Plateau.", unclosed + unplaced))
    items.append(sequence_item(findings))
    if core.has_business_case(model):
        bc = core.business_case(model, pack)
        blocked = [w["id"] for w in bc["work_packages"] if w["readiness_class"] == "not ready"]
        at_risk = [w["id"] for w in bc["work_packages"] if w["readiness_class"] == "at risk"]
        unpriced = [w["id"] for w in bc["work_packages"] if w["cost_value"] is None]
        status = "fail" if blocked else "warn" if at_risk or unpriced else "pass"
        detail = "; ".join(filter(None, [f"not ready: {id_list(blocked)}" if blocked else "", f"at risk: {id_list(at_risk)}" if at_risk else "",
                                         f"no cost estimate: {id_list(unpriced)}" if unpriced else ""]))
        total = bc["total"]["total"]
        items.append(gate_item("business-case-readiness", "Business case and readiness", status,
                               detail or (f"Every Work Package is priced ({core.money(total, bc['currency'])} in all) and none is marked not ready." if total is not None else "No Work Package to price."),
                               blocked + at_risk + unpriced))
    if core.tracks_s2e(model):
        items.append(s2e_item(model, pack, "ef"))
    evidence = core.evaluate_evidence_gate(model, today=today)
    if evidence["status"] != "not_applicable":  # only once the model uses the v2.1 evidence fields: older models gate as before
        items.append(evidence_item(evidence))
    return items


def evidence_item(evidence: dict) -> dict:
    """Gate `ef`'s evidence and provenance item, from `evaluate_evidence_gate`."""
    counts, rows = evidence["counts"], evidence["items"]
    flagged = [r for r in rows if r["status"] in ("fail", "warn")]
    if flagged:
        detail = "; ".join(f"{r['status']}: `{r['id']}` ({', '.join(r['reasons'])})" for r in flagged[:8]) + (f"; and {len(flagged) - 8} more" if len(flagged) > 8 else "")
    else:
        detail = f"{every(counts['evidenced'], 'evidenced item', 'evidenced items', 'is', 'are')} confirmed and current (within {evidence['max_evidence_age_days']} days)."
    return gate_item("evidence-provenance", "Evidence and provenance", evidence["status"], detail, [r["id"] for r in flagged])


def s2e_item(model: core.Model, pack: core.RulePack, gate: str) -> dict:
    """Elements still in draft S2E state at a transition or governance gate (warn), once the model tracks the state."""
    drafts = core.draft_elements(model, pack)
    return gate_item("s2e-confirmed", "Architecture confirmed (S2E state)", "warn" if drafts else "pass",
                     f"{len(drafts)} element{'s' if len(drafts) != 1 else ''} still in draft at the `{gate}` gate: {id_list(drafts)}; confirm or descope them" if drafts
                     else "No element in scope is still in draft.", drafts)


def change_request_status(element: dict) -> str | None:
    """A change request's status word: its `status` attribute; else the first of its other status keys."""
    values = core.attributes_of(element)
    return next((core.status_word(values[k]) for k in core.CHANGE_REQUEST_STATUS_KEYS if k in values), None)


def change_request_undecided(element: dict) -> bool:
    """No decision recorded: the `status` attribute says raised or under review (or another undecided word); with no
    `status`, the record's status words are empty or undecided."""
    status = core.attributes_of(element).get("status")
    if status is not None:
        word = core.status_word(status)
        return word in core.CHANGE_REQUEST_UNDECIDED or (word not in core.CHANGE_REQUEST_STATUSES and bool(UNDECIDED.search(word.replace("_", " "))))
    return not record_words(element) or bool(UNDECIDED.search(record_words(element)))


def gate_gh_items(model: core.Model, pack: core.RulePack, records: dict, findings: list, today) -> list[dict]:
    section = lambda e: records[e][1]
    dispensations = sorted(e for e in records if section(e).startswith(("dispensation", "waiver")))
    active = [e for e in dispensations if dispensation_in_force(model.elements[e], today)]
    expiry = lambda e: record_expiry(model.elements[e])
    items = [gate_item("dispensations", "Active dispensations and waivers", "warn" if active else "pass",
                       f"{len(active)} active of {len(dispensations)}: " + ", ".join(f"`{e}`" + (f" (expires {expiry(e).isoformat()})" if expiry(e) else " (no expiry)") for e in active)
                       if active else f"No dispensation is active ({len(dispensations)} recorded, all closed, expired or not yet ratified)." if dispensations else "No dispensation is recorded.", active)]
    compliance = sorted(e for e in records if section(e).startswith("compliance"))
    failing = [e for e in compliance if NON_COMPLIANT.search(record_words(model.elements[e]))]
    conditional = [e for e in compliance if e not in failing and "condition" in record_words(model.elements[e])]
    items.append(gate_item("compliance", "Compliance assessments", "fail" if failing else "warn" if conditional else "pass",
                           f"non-compliant: {id_list(failing)}" if failing else f"compliant with conditions: {id_list(conditional)}" if conditional else
                           f"{len(compliance)} assessment{'s' if len(compliance) != 1 else ''}, none non-compliant." if compliance else "No compliance assessment is recorded.", failing or conditional))
    changes = sorted(e for e in records if section(e).startswith(("change request", "change requirement", "triage")))
    undecided = [e for e in changes if change_request_undecided(model.elements[e])]
    detail = (f"{len(undecided)} of {len(changes)} change request{'s' if len(changes) != 1 else ''} with no decision recorded: {id_list(undecided)}" if undecided else
              f"{every(len(changes), 'change request', 'change requests', 'carries', 'carry')} a decision." if changes else "No change request is recorded.")
    linked = core.change_request_questions(model)
    unsettled = [c for c in changes if c in linked and change_request_status(model.elements[c]) in core.CHANGE_REQUEST_DECIDED]
    if unsettled:
        detail += " Decided change request" + ("s" if len(unsettled) != 1 else "") + " still with linked open questions: " + "; ".join(
            f"`{c}` ({change_request_status(model.elements[c])}): " + ", ".join(f"{q['question']!r}" for q in linked[c]) for c in unsettled)
    items.append(gate_item("change-requests", "Change requests decided", "warn" if undecided or unsettled else "pass", detail, undecided + unsettled))
    sequence = core.plateau_sequence(model, pack)
    reached, gap_types = core.delivered(model, pack), set(pack.gap_types())
    unreached = sorted(e for e, el in model.elements.items() if el.get("gap") in ("new", "enhanced") and el["type"] in gap_types and e not in reached and not core.out_of_domain(model, pack, e))
    final = set(core.targets(model, pack, sequence[-1], ("aggregation", "composition"))) if len(sequence) > 1 else set()
    lingering = sorted(e for e in final if model.elements[e].get("gap") == "eliminated")
    drift = ([f"{len(unreached)} new or enhanced element{'s' if len(unreached) != 1 else ''} no Work Package reaches: {id_list(unreached)}"] if unreached else []) + \
            ([f"{len(lingering)} eliminated element{'s' if len(lingering) != 1 else ''} still in the target Plateau: {id_list(lingering)}"] if lingering else [])
    items.append(gate_item("drift", "Drift between model and roadmap", "warn" if drift else "pass", "; ".join(drift) or "The model and its roadmap line up.", unreached + lingering))
    items.append(sequence_item(findings))
    if core.tracks_s2e(model):
        items.append(s2e_item(model, pack, "gh"))
    return items


def gate_readiness(model: core.Model, pack: core.RulePack, gates=None, base_findings: list | None = None, today=None) -> dict:
    """Readiness for each TOGAF® ADM governance gate the board holds (or those in `gates`): per gate, its checklist items
    (check, title, status pass | warn | fail, detail, elements) and an overall status, the worst of its items. A gate the
    model has not reached is `not-started` unless asked for by name. The current gate (the latest reached) also carries
    the rule check of its phase. Collisions and sequencing are judged on the whole repository."""
    import datetime as dt
    today = today or dt.date.today()
    wanted = list(gates) if gates else list(GATE_IDS)
    records = {e: s for e, s in ((e, governance_section(el)) for e, el in model.elements.items()) if s}
    findings: list = []
    core.check_initiative_collisions(model, pack, findings)
    core.check_plateau_sequence(model, pack, findings)
    current = current_gate(model, pack)
    result = []
    for gate, title, phases, layers in GATES:
        if gate not in wanted:
            continue
        reached = gate_reached(model, pack, gate)
        entry = {"gate": gate, "title": title, "phases": phases, "reached": reached, "current": gate == current}
        if not reached and not gates:
            result.append({**entry, "status": "not-started", "counts": {s: 0 for s in GATE_STATUSES}, "items": []})
            continue
        if gate == "a":
            items = gate_a_items(model, pack)
        elif gate == "bcd":
            items = gate_bcd_items(model, pack, set(records)) + [collision_item(findings)]
        elif gate == "ef":
            items = gate_ef_items(model, pack, findings, today) + [collision_item(findings)]
        else:
            items = gate_gh_items(model, pack, records, findings, today) + [collision_item(findings)]
        items.append(decisions_item(model, gate, layers, gate == current, set(records)))
        if gate == current:
            items.append(rule_check_item(model, pack, gate_check_phase(model, pack, gate), base_findings or []))
        result.append({**entry, "status": worst(i["status"] for i in items), "counts": {s: sum(1 for i in items if i["status"] == s) for s in GATE_STATUSES}, "items": items})
    summary = {s: sum(1 for g in result if g["status"] == s) for s in GATE_STATUSES + ("not-started",)}
    out = {"ok": summary["fail"] == 0, "current_gate": current, "gates": result, "summary": summary}
    if core.tailoring_summary(model):
        out["tailoring"] = core.tailoring_summary(model)
    return out


def gate_report_markdown(result: dict) -> str:
    lines = ["# ARB gate readiness", "", "_Generated by `aea_model.py gate-check` from `model/*.yaml`. Edit the YAML, not this file._", ""]
    if result.get("initiative"):
        lines += [f"- Initiative scope: {core.initiative_label(result['initiative'])}; shared enterprise elements plus those tagged for it"]
    lines += [f"- Result: {'ready' if result['ok'] else 'NOT READY'}: " + ", ".join(f"{n} gate{'s' if n != 1 else ''} {s}" for s, n in result["summary"].items() if n),
              f"- Current gate: {result['current_gate'] or 'none (the model is empty)'}", "",
              "| Gate | Phases | Status | Pass | Warn | Fail |", "|---|---|---|---|---|---|"]
    for g in result["gates"]:
        lines.append(f"| {g['title']} (`{g['gate']}`) | {g['phases']} | {'**' + g['status'] + '**' if g['status'] == 'fail' else g['status']} | {g['counts']['pass']} | {g['counts']['warn']} | {g['counts']['fail']} |")
    for g in result["gates"]:
        if not g["items"]:
            continue
        lines += ["", f"## {g['title']} (`{g['gate']}`): {g['status']}", "", "| Status | Check | Detail |", "|---|---|---|"]
        lines += [f"| {i['status']} | {i['title']} | {core.cell_text(i['detail'])} |" for i in g["items"]]
    return "\n".join(lines) + "\n"


def run_gate_check(args) -> int:
    pack, model, findings = core.scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before a gate check", "findings": errors}, indent=2))
        return 1
    findings, _ = core.split_upstream_findings(model, findings)
    result = gate_readiness(model, pack, [args.gate] if args.gate else None, findings)
    result = core.manifest_summary(model, {"ok": result["ok"], "repository": str(model.repository), **({"initiative": model.initiative} if model.initiative else {}), **result})
    if args.report:
        try:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(gate_report_markdown(result), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise core.InputError(f"cannot write report {args.report}: {exc}") from exc
        result["report"] = args.report
    print(json.dumps(core.with_pack_warning(result, pack), indent=2, default=str))
    return 0 if result["ok"] else 1

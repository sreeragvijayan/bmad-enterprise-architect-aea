#!/usr/bin/env python3
"""aea_receipts: the return receipts of `aea_model.py`, the `ingest-decision` command.

`run_ingest_decision` is `ingest-decision`: it reads a return receipt (JSON or YAML) from Winston (sa), Sofia (po) or the
architecture review board (arb) and plans what it makes (`plan_decisions`): architecture decision records and solution
building block selections, waivers (dispensations), Phase H change requests with their status moving forward only, work
package status changes and closed open questions, each governance record a TOGAF® Constraint or Requirement element of the
ArchiMate® motivation layer, linked by association to what it applies to. Nothing is written unless the whole receipt
checks out; the merged model is then checked against the rule pack and written by the shared intake helpers of
aea_ingest.py (`apply_intake`), after archiving model/ into history/, or shown as a diff on a dry run.

From v2.6.0 an architecture decision (`kind: adr`) is written as a first-class `adrs:` record (aea_adr), the one
canonical form, numbered after every ADR<n> of either form; a decision ingested earlier as a `con-adr-*` Constraint is
matched by id, title or ADR<n> and still updated in place. Building block selections, waivers and change requests are
governance elements as before.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. `IntakeError` stays in
aea_model.py and is read here as `core.IntakeError`. aea_model re-exports every public name here, so
`aea_model.run_ingest_decision`, `core.DECISION_ORIGINS` in aea_handoffs.py, `core.CHANGE_REQUEST_STATUSES` in aea_gates.py
and the CLI work as before.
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


# ---------------------------------------------------------------- inbound intake: ingest-decision (v1.5)

DECISION_ORIGINS = {"sa": "Winston (Solution Architect)", "po": "Sofia (Product Owner)", "arb": "Architecture Review Board"}
DECISION_TOP_KEYS = {"from", "by", "date", "work_package", "summary", "decisions", "waivers", "change_requests", "work_packages", "questions_closed",
                     "flow_controls", "base_model_fingerprint"}
DECISION_SECTIONS = ("decisions", "waivers", "change_requests", "work_packages", "questions_closed", "flow_controls")
DECISION_KEYS = {"kind", "id", "ref", "title", "status", "decision", "rationale", "product", "applies_to", "principles", "date", "superseded_by"}
WAIVER_KEYS = {"id", "ref", "title", "status", "expires", "principles", "applies_to", "rationale", "conditions", "date"}
WP_STATUS_KEYS = {"id", "status", "note"}
QUESTION_CLOSE_KEYS = {"about", "question", "answer"}
# v3.1.4: attests the security controls of one relationship (a flow, serving, access...) between `source` and `target`,
# merged into its `attributes` under the keys aea_portfolio.trust_zone_crossings and aea_preflight's PF-22 read.
_FLOW_CONTROL_KEYS = {"source", "target", "type", "encryption", "tokenized", "security_reviewed", "note"}
_FLOW_CONTROLS = (("encryption", "ENCRYPTION_KEYS"), ("tokenized", "_TOKENIZATION_KEYS"), ("security_reviewed", "REVIEW_KEYS"))
CHANGE_REQUEST_KEYS = {"id", "ref", "title", "kind", "status", "rationale", "driver", "work_package", "applies_to", "date", "close_questions"}
# Phase H triage: an incremental change the current architecture absorbs, a targeted update to the phase that owns it, or the
# trigger for a new ADM cycle. The TOGAF® simplification and re-architecting change classes are accepted as their nearest kind.
CHANGE_REQUEST_KINDS = ("incremental", "targeted_update", "new_cycle")
CHANGE_REQUEST_KIND_ALIASES = {"simplification": "incremental", "re_architecting": "new_cycle", "rearchitecting": "new_cycle"}
CHANGE_REQUEST_STATUSES = ("raised", "under_review", "approved", "rejected", "deferred", "implemented")
CHANGE_REQUEST_UNDECIDED = ("raised", "under_review")
# Status moves forward only; rejected and implemented are final.
CHANGE_REQUEST_TRANSITIONS = {
    "raised": ("raised", "under_review", "approved", "rejected", "deferred"),
    "under_review": ("under_review", "approved", "rejected", "deferred"),
    "deferred": ("deferred", "under_review"),
    "approved": ("approved", "implemented"),
    "rejected": ("rejected",),
    "implemented": ("implemented",),
}
DECISION_KINDS = {"adr": ("Architecture decisions", "ADR", "con-adr"), "sbb": ("Building block selections", "SBB", "con-sbb")}
DECISION_STATUSES = ("proposed", "under_review", "accepted", "rejected", "superseded")
# v2.6.0: a `kind: adr` decision is written as a first-class `adrs:` record (aea_adr) in model/motivation.yaml, the one
# canonical form; an ADR ingested before v2.6.0 as a `con-adr-*` Constraint is still matched and updated in place.
ADR_RECORD_LAYER = "motivation"
WAIVER_STATUSES = ("requested", "approved", "rejected", "revoked", "expired", "closed")
WORK_PACKAGE_STATUSES = ("planned", "in_progress", "completed")


def iso_date(value) -> str | None:
    import datetime as dt
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, str) and core.DATE.match(value.strip()):
        try:
            return dt.date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            return None
    return None


def status_word(value) -> str:
    return re.sub(r"[\s-]+", "_", str(value).strip().lower())


def record_label(files: dict, section: str, prefix: str) -> str:
    """The next `<prefix><n>` label among the governance records of one section, such as ADR3. ADR numbers are shared
    by both forms (v2.6.0): the first-class `adrs:` records of every layer file count as well as legacy `con-adr-*`."""
    taken = []
    if prefix == "ADR":
        for record in adr_records(files):
            m = re.match(r"^ADR([1-9][0-9]*)$", str(record[1].get("id", "")))
            if m:
                taken.append(int(m.group(1)))
    for data in files.values():
        for item in (data.get("elements") or []) if isinstance(data, dict) else []:
            parts = [p.strip() for p in str(item.get("source", "")).split(",")] if isinstance(item, dict) else []
            if len(parts) > 2 and parts[1].lower() == section.lower():
                m = re.match(rf"^{prefix}-?(\d+)$", parts[2], re.IGNORECASE)
                if m:
                    taken.append(int(m.group(1)))
    return f"{prefix}{max(taken, default=0) + 1}"


def adr_records(files: dict):
    """(layer, record) for each first-class `adrs:` mapping in the raw layer files, in file order."""
    for layer, data in files.items():
        for record in (data.get("adrs") or []) if isinstance(data, dict) and isinstance(data.get("adrs"), list) else []:
            if isinstance(record, dict):
                yield layer, record


def _adr_label(value) -> str | None:
    """`ADR<n>` for `ADR3`, `adr-3` or `ADR03`; None for anything else."""
    m = re.fullmatch(r"\s*ADR-?0*([1-9][0-9]*)\s*", value, re.IGNORECASE) if isinstance(value, str) else None
    return f"ADR{int(m.group(1))}" if m else None


def receipt_fingerprint(data) -> str | None:
    """A receipt's `base_model_fingerprint` as text, or None when it states none (a legacy receipt). An unquoted YAML
    value read as a number is taken back as the digits it was written with."""
    value = data.get("base_model_fingerprint") if isinstance(data, dict) else None
    if value is None or isinstance(value, bool) or (isinstance(value, str) and not value.strip()):
        return None
    return value.strip().lower() if isinstance(value, str) else str(value)


def stale_receipt_check(model: core.Model, data, label: str, allow_stale: bool = False) -> list[str]:
    """v2.7.1 (Stage 2.1) version-pinned receipts: compares a receipt's `base_model_fingerprint` with
    core.model_fingerprint(model). Returns the warnings to report (one when a stale receipt is let through with
    `allow_stale`); raises IntakeError, marked exit 1, when it is stale and `allow_stale` is not set. A receipt without
    `base_model_fingerprint` passes unchecked, as before."""
    stated = receipt_fingerprint(data)
    if stated is None:
        return []
    current = core.model_fingerprint(model)
    if stated == current:
        return []
    if not allow_stale:
        error = core.IntakeError(label, [
            f"stale receipt: its base_model_fingerprint is {stated!r}, but the current model fingerprint is {current!r}; the model has "
            "changed since the handoff this receipt answers was generated. Regenerate the handoff (aea_model.py handoff) and report back "
            "against it, or, after verifying the decisions still hold against the current model, rerun with --allow-stale"])
        error.exit_code = 1
        raise error
    return [f"stale receipt applied with --allow-stale: its base_model_fingerprint is {stated!r}, but the current model fingerprint is "
            f"{current!r}; the model changed after the handoff was generated, so check the decisions against the current model"]


def plan_decisions(model: core.Model, pack: core.RulePack, data, label: str, today: str, allow_stale: bool = False) -> dict:
    """The governance records, work-package status changes and closed questions a return receipt makes. A receipt whose
    `base_model_fingerprint` does not match the model is refused (stale_receipt_check) unless `allow_stale`; the plan's
    `warnings` then say so."""
    import copy
    if not isinstance(data, dict):
        raise core.IntakeError(label, ["the receipt must be a mapping with `from` and at least one of " + ", ".join(DECISION_SECTIONS)])
    warnings = stale_receipt_check(model, data, label, allow_stale)
    problems = [f"top-level key {k!r} is not a receipt key; use {', '.join(sorted(DECISION_TOP_KEYS))}" for k in data if k not in DECISION_TOP_KEYS]
    origin = data.get("from")
    if origin not in DECISION_ORIGINS:
        problems.append(f"`from` is {origin!r}; use one of {', '.join(DECISION_ORIGINS)} (Winston the solution architect, Sofia the product owner, or the architecture review board)")
    date = iso_date(data["date"]) if data.get("date") is not None else today
    if date is None:
        problems.append(f"`date` is {data.get('date')!r}; use a YYYY-MM-DD date")
    by = data.get("by") if isinstance(data.get("by"), str) and data["by"].strip() else DECISION_ORIGINS.get(origin, "")
    sections = {}
    for key in DECISION_SECTIONS:
        items = data.get(key) or []
        if not isinstance(items, list):
            problems.append(f"`{key}` must be a list")
            items = []
        sections[key] = items
    if not any(sections.values()) and not problems:
        problems.append("the receipt holds no " + ", ".join(DECISION_SECTIONS[:-1]) + " or " + DECISION_SECTIONS[-1])
    files = copy.deepcopy(model.files)
    by_id, by_name = core.model_index(files)
    kind_of = lambda e: by_id[e][1].get("type") if e in by_id else None
    default_wp = data.get("work_package")
    if default_wp is not None and kind_of(default_wp) != "Work Package":
        problems.append(f"`work_package` {default_wp!r} is not a Work Package in the model")
    plan = {"files": files, "changed": set(), "records_added": [], "records_updated": [], "relationships_added": [], "work_packages": [],
            "questions_closed": [], "flow_controls": [], "unchanged": []}
    known = core.existing_relationships(files)

    def refs(at: str, entry: dict, key: str, kind: str | None = None) -> list[str]:
        values = entry.get(key) or []
        values = [values] if isinstance(values, str) else values
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            problems.append(f"{at}: `{key}` must be a list of element ids")
            return []
        for v in values:
            if v not in by_id:
                problems.append(f"{at}: `{key}` names {v!r}, which is not an element in the model")
            elif kind and kind_of(v) != kind:
                problems.append(f"{at}: `{key}` names {v!r}, a {kind_of(v)}, not a {kind}")
        return [v for v in values if v in by_id]

    def existing_record(entry: dict, id_prefix: str, type_: str) -> tuple[str, str | None]:
        """(the id a receipt item writes to, the id of the element already there by that id or by type and title, or None)."""
        title = entry["title"].strip()
        eid = core.slug(entry["id"]) if entry.get("id") else f"{id_prefix}-{core.slug(title)}"[:64].rstrip("-")
        return eid, (eid if eid in by_id else by_name.get((type_, title.casefold())))

    def record(at: str, entry: dict, section: str, prefix: str, id_prefix: str, attrs: dict, links: list[tuple[str, str]], description,
               type_: str = "Constraint", document: str = "Implementation Governance", found: str | None = None) -> str | None:
        title = entry["title"].strip()
        eid, existing = (found, found) if found else existing_record(entry, id_prefix, type_)
        if existing and (kind_of(existing) != type_ or not core.governance_section(by_id[existing][1])):
            problems.append(f"{at}: id {existing!r} is already a {kind_of(existing)} in the model that is not a governance record; give it another id")
            return None
        attrs = {k: v for k, v in attrs.items() if v not in (None, "", [])}
        if existing:
            layer, item = by_id[existing]
            changes = core.merge_fields(item, {"attributes": attrs, **({"description": description} if description else {})}, ("description", "attributes"))
            eid = existing
            if changes:
                plan["records_updated"].append({"id": eid, "section": section, "changes": changes})
                plan["changed"].add(layer)
        else:
            ref = entry.get("ref") or record_label(files, section, prefix)
            item = {"id": eid, "type": type_, "name": title, **({"description": description} if description else {}),
                    "source": f"{document}, {section}, {ref}", "attributes": attrs}
            core.layer_data(files, "motivation")["elements"].append(item)
            by_id[eid] = ("motivation", item)
            plan["records_added"].append({"id": eid, "section": section, "ref": ref, "name": title, "status": attrs.get("status")})
            plan["changed"].add("motivation")
        layer = by_id[eid][0]
        added_links = False
        for target, link in links:
            rel = {"source": eid, "type": "association", "target": target, "label": link}
            if core.relationship_signature(rel) not in known:
                known.add(core.relationship_signature(rel))
                core.layer_data(files, layer)["relationships"].append(rel)
                plan["relationships_added"].append({"relationship": f"{eid} -[association:{link}]-> {target}", "layer": layer})
                plan["changed"].add(layer)
                added_links = True
        if existing and not added_links and not any(u["id"] == eid for u in plan["records_updated"]):
            plan["unchanged"].append(eid)
        return eid

    def legacy_adr(entry: dict, id_prefix: str) -> str | None:
        """The id of the pre-v2.6.0 `con-adr-*` Constraint this decision names (by its id, its title or its ADR<n> `ref`),
        so a re-ingest updates it in place; None when the decision has no legacy record."""
        adr_module = core.aea_adr
        eid, existing = existing_record(entry, id_prefix, "Constraint")
        if existing and adr_module.legacy_adr_label(by_id[existing][1]):
            return existing
        ref = _adr_label(entry.get("ref")) or _adr_label(entry.get("id"))
        if ref:
            return next((e for e, (_, item) in by_id.items() if adr_module.legacy_adr_label(item) == ref), None)
        return None

    def adr_record(at: str, entry: dict, status: str, decided_on: str, governs: list, principles: list, superseded_by: str | None):
        """Writes (or updates) the first-class `adrs:` record a `kind: adr` decision makes (v2.6.0). A new record takes the
        next ADR<n> across both forms; an existing one (by ADR<n> `ref` or `id`, else by title) moves status only as the
        ADR lifecycle allows, appending to `history`, and gains any new `governs` and `principles` ids."""
        adr_module = core.aea_adr
        title = entry["title"].strip()
        wanted = _adr_label(entry.get("ref")) or _adr_label(entry.get("id"))
        if entry.get("id") is not None and wanted is None:
            problems.append(f"{at}: `id` is {entry['id']!r}; an architecture decision's id is its ADR<n> (or leave `id` out)")
            return
        found = next(((layer, r) for layer, r in adr_records(files) if wanted and r.get("id") == wanted), None) or \
            next(((layer, r) for layer, r in adr_records(files) if not wanted and str(r.get("title", "")).strip().casefold() == title.casefold()), None)
        text = {"decision": entry.get("decision"), "context": entry.get("rationale")}
        if found is None:
            if status == "superseded" and not superseded_by:
                problems.append(f"{at}: a superseded architecture decision needs `superseded_by`, the ADR<n> that replaces it")
                return
            aid = wanted or record_label(files, "Architecture decisions", "ADR")
            item = {"id": aid, "title": title, "status": status,
                    **{k: v for k, v in text.items() if isinstance(v, str) and v.strip()},
                    "date": decided_on, **({"governs": list(governs)} if governs else {}), **({"principles": list(principles)} if principles else {}),
                    **({"superseded_by": superseded_by} if superseded_by else {}),
                    "history": [{"to": status, "date": decided_on, "by": by}]}
            data = core.layer_data(files, ADR_RECORD_LAYER)
            if not isinstance(data.get("adrs"), list):
                data["adrs"] = []
            data["adrs"].append(item)
            plan["records_added"].append({"id": aid, "section": "Architecture decisions", "ref": aid, "name": title, "status": status, "form": "adrs"})
            plan["changed"].add(ADR_RECORD_LAYER)
            return
        layer, item = found
        aid, changes = item.get("id"), {}
        current = item.get("status")
        if status != current:
            ok, reason = adr_module.validate_adr_transition(current, status)
            if not ok:
                problems.append(f"{at}: {aid} is `{current}`; {reason}")
                return
            if status == "superseded" and not (superseded_by or item.get("superseded_by")):
                problems.append(f"{at}: a superseded architecture decision needs `superseded_by`, the ADR<n> that replaces it")
                return
            changes["status"] = {"from": current, "to": status}
            item["status"] = status
            history = item.get("history") if isinstance(item.get("history"), list) else []
            item["history"] = history + [{"from": current, "to": status, "date": decided_on, "by": by}]
        for key, value in [*text.items(), ("superseded_by", superseded_by)]:
            if isinstance(value, str) and value.strip() and item.get(key) != value:
                changes[key] = {"from": item.get(key), "to": value}
                item[key] = value
        for key, ids in (("governs", governs), ("principles", principles)):
            have = adr_module.as_ids(item.get(key)) or []
            new = [i for i in ids if i not in have]
            if new:
                changes[key] = {"from": item.get(key), "to": have + new}
                item[key] = have + new
        if changes:
            plan["records_updated"].append({"id": aid, "section": "Architecture decisions", "changes": changes, "form": "adrs"})
            plan["changed"].add(layer)
        elif aid not in plan["unchanged"]:
            plan["unchanged"].append(aid)

    def open_in_files():
        for layer, layer_file_data in files.items():
            for q in (layer_file_data.get("open_questions") or []) if isinstance(layer_file_data, dict) else []:
                if isinstance(q, dict):
                    yield layer, q

    def find_question(at: str, about, question):
        """The one open question (layer, question) `about` and `question` name; `about` alone names the one open about it."""
        if not isinstance(about, str) or not about.strip() or (question is not None and not isinstance(question, str)):
            problems.append(f"{at}: `about` is required, and `question` (text) as the open question is written in the model, unless it is the only one open about it")
            return None
        if isinstance(question, str) and question.strip():
            found = next(((layer, q) for layer, q in open_in_files()
                          if q.get("about", "model") == about and str(q.get("question", "")).strip().casefold() == question.strip().casefold()), None)
            if not found:
                open_here = [q["question"] for q in model.open_questions if q["about"] == about]
                problems.append(f"{at}: no open question about {about!r} reads {question!r}" + (f"; open about it: {'; '.join(open_here)}" if open_here else ""))
            return found
        candidates = [(layer, q) for layer, q in open_in_files() if q.get("about", "model") == about]
        if not candidates:
            problems.append(f"{at}: no open question about {about!r} is open in the model")
            return None
        if len(candidates) > 1:
            problems.append(f"{at}: {len(candidates)} open questions are about {about!r}, so `about` alone is ambiguous; give `question`, one of: "
                            + "; ".join(str(q.get("question", "")) for _, q in candidates))
            return None
        return candidates[0]

    def record_answer(cr: str, question: str, answer, on: str):
        """Keeps a closed question's answer on its change request, `attributes.answers` (one entry per question, latest wins)."""
        layer, item = by_id[cr]
        if not isinstance(item.get("attributes"), dict):
            item["attributes"] = {}
        attrs = item["attributes"]
        before = copy.deepcopy(attrs.get("answers"))
        kept = [a for a in (attrs.get("answers") if isinstance(attrs.get("answers"), list) else [])
                if not (isinstance(a, dict) and str(a.get("question", "")).strip().casefold() == question.strip().casefold())]
        attrs["answers"] = kept + [{"question": question, "answer": answer, "closed_on": on, "closed_by": by}]
        plan["changed"].add(layer)
        update = next((u for u in plan["records_updated"] if u["id"] == cr), None)
        if update is None:
            update = {"id": cr, "section": "Change requests", "changes": {}}
            plan["records_updated"].append(update)
        update["changes"].setdefault("attributes.answers", {"from": before})["to"] = copy.deepcopy(attrs["answers"])
        if cr in plan["unchanged"]:
            plan["unchanged"].remove(cr)

    def close_question(layer: str, q: dict, answer, cr: str | None, on: str):
        files[layer]["open_questions"].remove(q)
        about, text = q.get("about", "model"), str(q.get("question", ""))
        plan["questions_closed"].append({"about": about, "question": q.get("question"), "answer": answer, "file": f"model/{layer}.yaml",
                                         **({"change_request": cr} if cr else {})})
        plan["changed"].add(layer)
        if cr:
            record_answer(cr, text, answer, on)

    def cr_index() -> dict[str, str]:
        return core.change_request_index((e, item) for e, (_, item) in by_id.items())

    def common(at: str, entry: dict, keys: set) -> bool:
        before = len(problems)
        if not isinstance(entry, dict):
            problems.append(f"{at}: must be a mapping")
            return False
        problems.extend(f"{at}: key {k!r} is not allowed here; use {', '.join(sorted(keys))}" for k in entry if k not in keys)
        problems.extend(f"{at}: {p}" for p in core.bad_fields(entry, strings=tuple(k for k in ("id", "ref", "title", "decision", "rationale", "product", "conditions", "note", "kind") if k in keys)))
        if "title" in keys and (not isinstance(entry.get("title"), str) or not entry["title"].strip()):
            problems.append(f"{at}: `title` is required")
        if entry.get("date") is not None and iso_date(entry["date"]) is None:
            problems.append(f"{at}: `date` is {entry['date']!r}; use a YYYY-MM-DD date")
        return len(problems) == before

    for i, entry in enumerate(sections["decisions"]):
        at = f"decisions[{i}]"
        if not common(at, entry, DECISION_KEYS):
            continue
        kind = status_word(entry.get("kind", "adr"))
        status = status_word(entry.get("status", "accepted"))
        if kind not in DECISION_KINDS:
            problems.append(f"{at}: `kind` is {entry.get('kind')!r}; use adr (an architecture decision record) or sbb (a solution building block selection)")
            continue
        if status not in DECISION_STATUSES:
            problems.append(f"{at}: `status` is {entry.get('status')!r}; use one of {', '.join(DECISION_STATUSES)}")
            continue
        if kind == "sbb" and not entry.get("product"):
            problems.append(f"{at}: a building block selection needs `product`, the solution building block chosen")
            continue
        n = len(problems)
        applies = refs(at, entry, "applies_to") or ([default_wp] if default_wp in by_id else [])
        principles = refs(at, entry, "principles", "Principle")
        if len(problems) > n:
            continue
        superseded_by = None
        if entry.get("superseded_by") is not None:
            superseded_by = _adr_label(entry["superseded_by"])
            if kind != "adr" or superseded_by is None:
                problems.append(f"{at}: `superseded_by` is {entry['superseded_by']!r}; give the ADR<n> that replaces this architecture decision")
                continue
        section, prefix, id_prefix = DECISION_KINDS[kind]
        decided_on = iso_date(entry["date"]) if entry.get("date") else date
        legacy = None
        if kind == "adr":
            legacy = legacy_adr(entry, id_prefix)
            if legacy is None:
                adr_record(at, entry, status, decided_on, applies, principles, superseded_by)
                continue
        attrs = {"kind": kind, "status": status, "product": entry.get("product"), "rationale": entry.get("rationale"), "decided_by": by,
                 "decided_on": decided_on, "superseded_by": superseded_by}
        record(at, entry, section, prefix, id_prefix, attrs, [(a, "applies to") for a in applies] + [(p, "upholds") for p in principles], entry.get("decision"),
               found=legacy if kind == "adr" else None)
    for i, entry in enumerate(sections["waivers"]):
        at = f"waivers[{i}]"
        if not common(at, entry, WAIVER_KEYS):
            continue
        status = status_word(entry.get("status", ""))
        if status not in WAIVER_STATUSES:
            problems.append(f"{at}: `status` is {entry.get('status')!r}; use one of {', '.join(WAIVER_STATUSES)}")
            continue
        expires = iso_date(entry["expires"]) if entry.get("expires") is not None else None
        if entry.get("expires") is not None and expires is None:
            problems.append(f"{at}: `expires` is {entry['expires']!r}; use a YYYY-MM-DD date")
            continue
        if status == "approved" and not expires:
            problems.append(f"{at}: an approved waiver needs `expires`, the date it lapses")
            continue
        n = len(problems)
        applies = refs(at, entry, "applies_to") or ([default_wp] if default_wp in by_id else [])
        principles = refs(at, entry, "principles", "Principle")
        if len(problems) > n:
            continue
        if not applies and not principles:
            problems.append(f"{at}: a waiver needs `principles` it waives or `applies_to` elements (or a top-level `work_package`)")
            continue
        attrs = {"status": status, "expires": expires, "conditions": entry.get("conditions"), "rationale": entry.get("rationale"),
                 "decided_by" if status != "requested" else "requested_by": by, "decided_on" if status != "requested" else "requested_on": iso_date(entry["date"]) if entry.get("date") else date}
        record(at, entry, "Dispensations", "DS", "con-waiver", attrs, [(a, "applies to") for a in applies] + [(p, "waives") for p in principles], entry.get("rationale"))
    for i, entry in enumerate(sections["change_requests"]):
        at = f"change_requests[{i}]"
        if not common(at, entry, CHANGE_REQUEST_KEYS):
            continue
        status = status_word(entry.get("status", "raised"))
        if status not in CHANGE_REQUEST_STATUSES:
            problems.append(f"{at}: `status` is {entry.get('status')!r}; use one of {', '.join(CHANGE_REQUEST_STATUSES)}")
            continue
        kind = None
        if entry.get("kind") is not None:
            kind = status_word(entry["kind"])
            kind = CHANGE_REQUEST_KIND_ALIASES.get(kind, kind)
            if kind not in CHANGE_REQUEST_KINDS:
                problems.append(f"{at}: `kind` is {entry['kind']!r}; use incremental (absorbed by the current architecture), targeted_update "
                                f"(a targeted update to the phase that owns it) or new_cycle (the trigger for a new ADM cycle)")
                continue
        n = len(problems)
        drivers = refs(at, entry, "driver", "Driver")
        packages = refs(at, entry, "work_package", "Work Package") or ([default_wp] if default_wp in by_id and "work_package" not in entry else [])
        applies = refs(at, entry, "applies_to")
        if len(problems) > n:
            continue
        closing = entry.get("close_questions", "none")
        closing = status_word(closing) if isinstance(closing, str) else closing
        if isinstance(closing, list):
            if not closing or not all(isinstance(c, dict) and set(c) <= QUESTION_CLOSE_KEYS and "about" in c for c in closing):
                problems.append(f"{at}: `close_questions` as a list names open questions to close, each a mapping with `about` and `question`")
                continue
        elif closing not in ("none", "linked"):
            problems.append(f"{at}: `close_questions` is {entry.get('close_questions')!r}; use none, linked, or a list of {{about, question}}")
            continue
        if closing != "none" and status not in core.CHANGE_REQUEST_DECIDED:
            problems.append(f"{at}: `close_questions` needs a decided change request (approved, rejected or implemented), not one that is {status}")
            continue
        _, existing = existing_record(entry, "req-cr", "Requirement")
        current = core.change_request_status(by_id[existing][1]) if existing and kind_of(existing) == "Requirement" else None
        if current in CHANGE_REQUEST_TRANSITIONS and status not in CHANGE_REQUEST_TRANSITIONS[current]:
            allowed = [s for s in CHANGE_REQUEST_TRANSITIONS[current] if s != current]
            problems.append(f"{at}: {existing} is {current}; a change request cannot move from {current} to {status}"
                            + (f" (from {current} it can move to {', '.join(allowed)})" if allowed else f" ({current} is final)"))
            continue
        undecided = status in CHANGE_REQUEST_UNDECIDED
        on = iso_date(entry["date"]) if entry.get("date") else date
        attrs = {"kind": kind, "status": status, "rationale": entry.get("rationale"),
                 "raised_by" if undecided else "decided_by": by, "raised_on" if undecided else "decided_on": on}
        links = [(d, "driven by") for d in drivers] + [(w, "implemented by") for w in packages] + [(a, "applies to") for a in applies]
        eid = record(at, entry, "Change requests", "CR", "req-cr", attrs, links, entry.get("rationale"), type_="Requirement", document="Change Management")
        if eid is None or closing == "none":
            continue
        settled = entry.get("rationale") or f"Settled by change request {core.change_request_ref(by_id[eid][1]) or eid} ({status})."
        if closing == "linked":
            index = cr_index()
            for layer, q in [(layer, q) for layer, q in open_in_files() if core.question_change_request(q, index) == eid]:
                close_question(layer, q, settled, eid, on)
            continue
        for j, item in enumerate(closing):
            found = find_question(f"{at}.close_questions[{j}]", item.get("about"), item.get("question"))
            if found:
                close_question(found[0], found[1], item.get("answer") or settled, eid, on)
    rank = {s: n for n, s in enumerate(WORK_PACKAGE_STATUSES)}
    for i, entry in enumerate(sections["work_packages"]):
        at = f"work_packages[{i}]"
        if not common(at, entry, WP_STATUS_KEYS):
            continue
        wp, status = entry.get("id"), status_word(entry.get("status", ""))
        if kind_of(wp) != "Work Package":
            problems.append(f"{at}: {wp!r} is not a Work Package in the model")
            continue
        if status not in WORK_PACKAGE_STATUSES:
            problems.append(f"{at}: `status` is {entry.get('status')!r}; use one of {', '.join(WORK_PACKAGE_STATUSES)} (planned -> in_progress -> completed)")
            continue
        layer, item = by_id[wp]
        current = status_word(core.attributes_of(item).get("status", "")) or None
        if current in rank and rank[status] < rank[current]:
            problems.append(f"{at}: {wp} is {current}; a status moves planned -> in_progress -> completed and cannot go back to {status}")
            continue
        if current == status:
            plan["unchanged"].append(wp)
            continue
        core.merge_fields(item, {"attributes": {"status": status}}, ("attributes",))
        plan["work_packages"].append({"id": wp, "from": current, "to": status, **({"note": entry["note"]} if entry.get("note") else {})})
        plan["changed"].add(layer)
    for i, entry in enumerate(sections["questions_closed"]):
        at = f"questions_closed[{i}]"
        if not common(at, entry, QUESTION_CLOSE_KEYS):
            continue
        found = find_question(at, entry.get("about"), entry.get("question"))
        if not found:
            continue
        close_question(found[0], found[1], entry.get("answer"), core.question_change_request(found[1], cr_index()), date)
    for i, entry in enumerate(sections["flow_controls"]):
        _flow_control(f"flow_controls[{i}]", entry, files, by_id, plan, problems, by, date)
    if problems:
        raise core.IntakeError(label, problems)
    plan["origin"] = {"from": origin, "by": by, "date": date}
    plan["warnings"] = warnings
    return plan


_PROTOCOL_VALUE = re.compile(r"([a-z]+)(?:[\s_/-]*v?\d[a-z0-9._-]*)?")  # TLS, mTLS, TLS 1.3, AES-256-GCM
_REVIEW_REFERENCE = re.compile(r"(?=.*\d)[a-z0-9][a-z0-9 #/._:-]{0,63}")  # SR-42, SEC 2026/17


def _control_value_problem(key: str, value) -> str | None:
    """v3.1.5 strict `flow_controls` values: None when ingest-decision accepts `value` for `key`, else the reason naming what
    it accepts. `tokenized` takes true or false; `encryption` also an aea_portfolio yes/no word or a protocol or cipher from
    _CONTROL_PROTOCOL_WORDS (optionally versioned); `security_reviewed` also a yes/no word or a review reference with a number."""
    portfolio = core.aea_portfolio
    if isinstance(value, bool):
        return None
    text, words = (value.strip().lower() if isinstance(value, str) else ""), portfolio.YES_WORDS | portfolio.NO_WORDS
    listed = f"a yes/no word ({', '.join(sorted(words))})"
    if key == "encryption":
        match = _PROTOCOL_VALUE.fullmatch(text)
        ok = text in words or bool(match and match.group(1) in portfolio._CONTROL_PROTOCOL_WORDS)
        accepted = f"true or false, {listed} or a protocol or cipher, optionally versioned ({', '.join(portfolio._CONTROL_PROTOCOL_WORDS)}; e.g. TLS 1.3, AES-256)"
    elif key == "security_reviewed":
        ok, accepted = text in words or bool(_REVIEW_REFERENCE.fullmatch(text)), f"true or false, {listed} or a review reference with a number (e.g. SR-42)"
    else:
        ok, accepted = False, "true or false"
    return None if ok else f"`{key}` must be {accepted}; got {value!r}"


def _flow_control(at: str, entry, files: dict, by_id: dict, plan: dict, problems: list, by: str, date: str | None) -> None:
    """v3.1.4: one `flow_controls:` entry. Finds the one relationship from `source` to `target` (of `type` when given; none,
    or more than one, is a problem) and merges the controls it attests into that relationship's `attributes`, each under
    the key the relationship already reads it by (the first of aea_portfolio's ENCRYPTION_KEYS, _TOKENIZATION_KEYS or
    REVIEW_KEYS it holds) or else `encryption`, `tokenized`, `security_reviewed`; other attributes are kept."""
    if not isinstance(entry, dict):
        problems.append(f"{at}: must be a mapping")
        return
    before = len(problems)
    problems.extend(f"{at}: key {k!r} is not allowed here; use {', '.join(sorted(_FLOW_CONTROL_KEYS))}" for k in entry if k not in _FLOW_CONTROL_KEYS)
    for key in ("source", "target"):
        if not isinstance(entry.get(key), str) or not entry[key].strip():
            problems.append(f"{at}: `{key}` is required, an element id")
        elif entry[key] not in by_id:
            problems.append(f"{at}: `{key}` names {entry[key]!r}, which is not an element in the model")
    if entry.get("type") is not None and (not isinstance(entry["type"], str) or not entry["type"].strip()):
        problems.append(f"{at}: `type` must be a relationship type such as flow, serving or access")
    problems.extend(f"{at}: {why}" for key, _ in _FLOW_CONTROLS if key in entry and (why := _control_value_problem(key, entry[key])))
    if "note" in entry and (not isinstance(entry["note"], str) or not entry["note"].strip()):
        problems.append(f"{at}: `note` must be text")
    if not any(key in entry for key, _ in _FLOW_CONTROLS):
        problems.append(f"{at}: attest at least one control: encryption, tokenized or security_reviewed")
    if len(problems) > before:
        return
    source, target, typ = entry["source"], entry["target"], entry.get("type")
    matches = [(layer, rel) for layer, data in files.items() if isinstance(data, dict) and isinstance(data.get("relationships"), list)
               for rel in data["relationships"] if isinstance(rel, dict) and rel.get("source") == source and rel.get("target") == target
               and (typ is None or str(rel.get("type", "")).strip().lower() == typ.strip().lower())]
    sig = lambda rel: f"{source} -[{rel.get('type')}" + (f":{rel['label']}" if rel.get("label") else "") + f"]-> {target}"
    if not matches:
        problems.append(f"{at}: no relationship from {source!r} to {target!r}" + (f" of type {typ!r}" if typ else "") + " is in the model")
        return
    if len(matches) > 1:
        problems.append(f"{at}: {len(matches)} relationships run from {source!r} to {target!r}, so the entry is ambiguous"
                        + ("" if typ else "; give `type`") + ": " + "; ".join(sig(rel) for _, rel in matches))
        return
    layer, rel = matches[0]
    if not isinstance(rel.get("attributes"), dict):
        rel["attributes"] = {}
    attrs, changes = rel["attributes"], {}
    portfolio = core.aea_portfolio
    for key, keys_name in _FLOW_CONTROLS:
        if key not in entry:
            continue
        keys = getattr(portfolio, keys_name)
        write = next((k for k in keys if attrs.get(k) not in (None, "", [], {}) or rel.get(k) not in (None, "", [], {})), key)
        if attrs.get(write) != entry[key]:
            changes[write] = {"from": attrs.get(write, rel.get(write)), "to": entry[key]}
            attrs[write] = entry[key]
    if entry.get("note") and attrs.get("controls_note") != entry["note"]:
        changes["controls_note"] = {"from": attrs.get("controls_note"), "to": entry["note"]}
        attrs["controls_note"] = entry["note"]
    if not changes:
        plan["unchanged"].append(sig(rel))
        return
    attrs.update({"controls_attested_by": by, **({"controls_attested_on": date} if date else {})})
    plan["flow_controls"].append({"relationship": sig(rel), "layer": layer, "changes": changes,
                                  "controls": portfolio._relationship_controls(rel)["controls"]})
    plan["changed"].add(layer)


def _md(value) -> str:
    return " ".join(str(value).split()).replace("|", "\\|").replace("`", "'")


def _receipt_changes_markdown(plan: dict) -> list[str]:
    """v3.1.3: the `## Receipt changes` section of an `ingest-decision --changeset-out` Markdown change-set: the records added
    and updated (ADRs, building block selections, waivers, change requests), relationships added, work package status
    changes, questions closed and (v3.1.4) flow controls updated, so a reviewer need not read the YAML diff. Empty when the
    receipt changes nothing."""
    lines = []
    for title, items, fmt in (
            ("Records added", plan.get("records_added"), lambda r: f"`{_md(r['id'])}` ({_md(r.get('section'))}"
             + (f", {_md(r['ref'])}" if r.get("ref") and r.get("ref") != r["id"] else "") + f"): {_md(r.get('name'))}"
             + (f" [{_md(r['status'])}]" if r.get("status") else "")),
            ("Records updated", plan.get("records_updated"), lambda r: f"`{_md(r['id'])}` ({_md(r.get('section'))}): "
             + (", ".join(f"`{_md(k)}`" for k in sorted(r.get("changes") or {})) or "links only")),
            ("Relationships added", plan.get("relationships_added"), lambda r: f"`{_md(r.get('relationship'))}`"),
            ("Work package status", plan.get("work_packages"), lambda w: f"`{_md(w['id'])}`: {_md(w.get('from') or 'unset')} -> {_md(w.get('to'))}"
             + (f" ({_md(w['note'])})" if w.get("note") else "")),
            ("Questions closed", plan.get("questions_closed"), lambda q: f"`{_md(q.get('about'))}`: {_md(q.get('question'))}"
             + (f" (via `{_md(q['change_request'])}`)" if q.get("change_request") else "") + (f" - {_md(q['answer'])}" if q.get("answer") else "")),
            ("Flow controls updated", plan.get("flow_controls"), lambda f: f"`{_md(f['relationship'])}`: "
             + ", ".join(f"`{_md(k)}` {_md(v['from'] if v['from'] is not None else 'unset')} -> {_md(v['to'])}" for k, v in sorted(f["changes"].items()))
             + (f" (attested: {_md(', '.join(f['controls']))})" if f.get("controls") else ""))):
        if items:
            lines += [f"### {title}", ""] + [f"- {fmt(item)}" for item in items] + [""]
    return ["## Receipt changes", ""] + lines if lines else []


def run_ingest_decision(args) -> int:
    import datetime as dt
    import sys
    repository, source = Path(args.repository), Path(args.source)
    pack, model, findings = core.load(args.repository, args.rule_pack)
    refusal = core.require_clean_model(repository, pack, model, findings, "ingest-decision")
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    allow_stale = bool(getattr(args, "allow_stale", False))
    data = core.read_intake(source, (".json", ".yaml", ".yml"))
    try:
        plan = plan_decisions(model, pack, data, source.name, dt.date.today().isoformat(), allow_stale=allow_stale)
    except core.IntakeError as exc:
        if getattr(exc, "exit_code", None) != 1:
            raise
        print(json.dumps({"ok": False, "error": str(exc), "problems": exc.problems, "reason": "stale receipt",
                          "receipt_fingerprint": receipt_fingerprint(data), "model_fingerprint": core.model_fingerprint(model)},
                         indent=2), file=sys.stderr)
        return 1
    for warning in plan["warnings"]:
        print(f"warning: {warning}", file=sys.stderr)
    keys = ("records_added", "records_updated", "relationships_added", "work_packages", "questions_closed", "unchanged")
    if data.get("flow_controls") is not None:  # v3.1.4: reported only for a receipt that carries the section
        keys = keys[:-1] + ("flow_controls", "unchanged")
    result = {"ok": True, "dry_run": bool(args.dry_run), "source": str(source), "receipt": plan["origin"],
              "summary": {k: len(plan[k]) for k in keys}, **{k: plan[k] for k in keys}}
    if receipt_fingerprint(data) is not None:
        result["model_fingerprint"] = {"receipt": receipt_fingerprint(data), "current": core.model_fingerprint(model),
                                       "stale": receipt_fingerprint(data) != core.model_fingerprint(model)}
    if plan["warnings"]:
        result["warnings"] = plan["warnings"]
    changeset_out = getattr(args, "changeset_out", None)
    return core.apply_intake(repository, pack, model, plan, args.dry_run, "pre-decision", result, gates=True, changeset_out=changeset_out,
                             changeset_lines=_receipt_changes_markdown(plan) if changeset_out else None)

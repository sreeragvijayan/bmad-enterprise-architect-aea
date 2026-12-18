#!/usr/bin/env python3
"""aea_adr: the v2.1 first-class Architecture Decision Record (ADRn) model for the aea architecture model.

An optional `adrs:` list, in any model/<layer>.yaml file beside `elements`, holds ADRn records in the same governed
model as the elements they govern and the DSn dispensations they rely on (never a separate decision log). Each record:

  id                  ADR<n>, n >= 1, unique across the model                       required
  title               non-empty text                                                required
  status              one of ADR_STATUSES                                           required
  decision, context   text                                                          optional
  date, review_date   YYYY-MM-DD                                                    optional
  governs             element ids the decision governs                              optional
  principles          ids of Principle or Constraint elements it weighs             optional
  conflicts_with      ids of Principle or Constraint elements it departs from        optional
  dispensation        the DS<n> label (or element id) of a dispensation it relies on  optional
  superseded_by       the ADR<n> that replaces it                                   optional
  options_considered  [{name, status: selected | rejected, rationale, trade_offs?}]  optional
  history             [{from?, to, date?, by?, note?}], the audit trail, kept as written  optional

A model with no `adrs:` (or an empty one) checks exactly as before. `ADR_TRANSITIONS` is the lifecycle state machine;
`validate_adr_transition` judges one move and `transition_adr` applies it to a copy, appending to `history` without
touching what is already there. `validate_adrs` returns the deterministic findings `aea_model.py check` reports (rules
`schema`, `adr-broken-ref`, `adr-superseded-link`, `adr-options`, `adr-lifecycle`, `adr-principle-conflict` and
`adr-review-required`, and from v2.6.0 `adr-duplicate` and `adr-id-conflict`). `dispensation_status` is the one
dispensation-state contract every consumer reads. `detect_material_changes` tells a material change to an element (type, gap, trust zone,
lifecycle, sunset, its relationships, removal) from a cosmetic edit, and `flag_adrs_for_review` flags the accepted or
reaffirmed ADRs a material change or an overdue `review_date` puts up for review (`diff` and `check`). Every function is pure: it reads
what it is given and returns sorted data, never printing, exiting or writing.

`core` is the aea_model namespace (its helper functions and constants), bound once by `bind` so this module never
imports aea_model. Standard library only.
"""

from __future__ import annotations

import copy
import datetime as dt
import re

ADR_STATUSES = ("proposed", "under_review", "accepted", "review_required", "reaffirmed", "superseded", "deprecated", "rejected")
ADR_TRANSITIONS = {
    "proposed": ("under_review", "rejected"),
    "under_review": ("accepted", "rejected", "proposed"),
    "accepted": ("review_required", "superseded", "deprecated"),
    "review_required": ("reaffirmed", "superseded", "deprecated"),
    "reaffirmed": ("review_required", "superseded", "deprecated"),
    "superseded": (),  # terminal
    "deprecated": (),  # terminal
    "rejected": ("proposed",),  # may be re-proposed
}
ADR_TERMINAL_STATUSES = tuple(s for s in ADR_STATUSES if not ADR_TRANSITIONS[s])
OPTION_STATUSES = ("selected", "rejected")
ADR_SUPERSEDER_STATUSES = ("accepted", "reaffirmed", "under_review")  # what a superseded ADR may point at
ADR_DECIDED_STATUSES = ("accepted", "reaffirmed")  # options_considered must name a selected option
PRINCIPLE_TYPES = ("Principle", "Constraint")
ADR_TEXT_FIELDS = ("decision", "context")
ADR_DATE_FIELDS = ("date", "review_date")
ADR_LIST_FIELDS = ("governs", "principles", "conflicts_with")
HISTORY_TEXT_FIELDS = ("by", "note")
ADR_ID = re.compile(r"^ADR[1-9][0-9]*$")
DS_LABEL = re.compile(r"\bDS-?(\d+)\b", re.IGNORECASE)
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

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


# ---------------------------------------------------------------- helpers


def _finding(severity: str, rule: str, message: str, **where) -> dict:
    if core is not None and hasattr(core, "finding"):
        return core.finding(severity, rule, message, **where)
    item = {"severity": severity, "rule": rule, "message": message}
    item.update({k: v for k, v in where.items() if v is not None})
    return item


def parse_iso_date(value) -> dt.date | None:
    """A real calendar date from `YYYY-MM-DD` text (or the date YAML already parsed it to); None for anything else,
    `2026-02-30` included. A datetime is not a date here."""
    if isinstance(value, dt.datetime):
        return None
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str) and ISO_DATE.match(value.strip()):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def resolve_today(today=None) -> dt.date:
    """`today` as a date: a date, an ISO date text, or None for the system date."""
    if today is None:
        return dt.date.today()
    parsed = today.date() if isinstance(today, dt.datetime) else parse_iso_date(today)
    if parsed is None:
        raise ValueError(f"today {today!r} is not a YYYY-MM-DD date")
    return parsed


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def adr_number(adr_id) -> int | None:
    """The n of a well-formed `ADR<n>`; None for anything else."""
    return int(adr_id[3:]) if isinstance(adr_id, str) and ADR_ID.match(adr_id) else None


def adr_sort_key(adr_id) -> tuple:
    """Well-formed ids by number (ADR2 before ADR10), then anything else by its text, then records with no id."""
    n = adr_number(adr_id)
    if n is not None:
        return (0, n, "")
    return (1, 0, str(adr_id)) if adr_id is not None else (2, 0, "")


def as_ids(value) -> list | None:
    """A list of ids from a list (or one id given as text); None when the value is neither."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    return None


# v2.6.0: `adr_sort_key` and `as_ids` are public (sibling modules call them); the pre-v2.6.0 private names stay as aliases.
_adr_sort_key = adr_sort_key
_as_ids = as_ids


def _source_of(model):
    """The whole model to read ADRs and elements from: a scoped copy's `full` model, else the model itself."""
    if isinstance(model, dict):
        return model
    return getattr(model, "full", None) or model


def adrs_of(model) -> list:
    """The model's ADR records as given (a Model's `adrs`, or a mapping's `adrs` key); [] when there are none."""
    source = _source_of(model)
    adrs = source.get("adrs") if isinstance(source, dict) else getattr(source, "adrs", None)
    return list(adrs) if isinstance(adrs, list) else []


def elements_of(model) -> dict:
    """The model's elements by id: a Model's `elements` mapping, or a mapping's `elements` (by id, or a list of dicts)."""
    source = _source_of(model)
    elements = source.get("elements") if isinstance(source, dict) else getattr(source, "elements", None)
    if isinstance(elements, dict):
        return elements
    if isinstance(elements, list):
        return {e["id"]: e for e in elements if isinstance(e, dict) and isinstance(e.get("id"), str)}
    return {}


def dispensation_labels(elements: dict) -> set[str]:
    """`DS<n>` labels the model's dispensations are cited by (normalised `DS<n>`), plus their element ids."""
    labels = set()
    for eid, el in elements.items():
        if not isinstance(el, dict):
            continue
        is_dispensation = core.is_dispensation(el) if core is not None and hasattr(core, "is_dispensation") else bool(DS_LABEL.search(str(el.get("source", ""))))
        if not is_dispensation:
            continue
        labels.add(eid)
        labels.update(f"DS{int(m.group(1))}" for m in DS_LABEL.finditer(str(el.get("source", ""))))
    return labels


def _normalise_ds(value: str) -> str:
    m = re.fullmatch(r"\s*DS-?(\d+)\s*", value, re.IGNORECASE)
    return f"DS{int(m.group(1))}" if m else value.strip()


# ---------------------------------------------------------------- lifecycle


def validate_adr_transition(current_status, target_status) -> tuple[bool, str | None]:
    """Whether an ADR may move from `current_status` to `target_status` under ADR_TRANSITIONS: (True, None), or
    (False, the reason). Staying in the same status is not a transition."""
    if current_status not in ADR_TRANSITIONS:
        return False, f"current status {current_status!r} is not one of {', '.join(ADR_STATUSES)}"
    if target_status not in ADR_TRANSITIONS:
        return False, f"target status {target_status!r} is not one of {', '.join(ADR_STATUSES)}"
    allowed = ADR_TRANSITIONS[current_status]
    if target_status in allowed:
        return True, None
    if not allowed:
        return False, f"`{current_status}` is terminal; an ADR in it cannot move to `{target_status}` (record a new ADR instead)"
    return False, f"`{current_status}` may move only to {', '.join(f'`{s}`' for s in allowed)}, not `{target_status}`"


def transition_adr(adr: dict, target_status: str, date=None, by: str | None = None, note: str | None = None) -> dict:
    """A copy of `adr` moved to `target_status`, with one entry {from, to, date?, by?, note?} appended to its `history`.
    The entries already in `history` are kept exactly as written. Raises ValueError for a transition the lifecycle
    refuses or a malformed date; `adr` itself is never changed."""
    if not isinstance(adr, dict):
        raise ValueError("an ADR record must be a mapping")
    ok, reason = validate_adr_transition(adr.get("status"), target_status)
    if not ok:
        raise ValueError(f"{adr.get('id', 'ADR')}: {reason}")
    entry = {"from": adr["status"], "to": target_status}
    if date is not None:
        when = parse_iso_date(date)
        if when is None:
            raise ValueError(f"date {date!r} is not a YYYY-MM-DD date")
        entry["date"] = when.isoformat()
    if by is not None:
        entry["by"] = by
    if note is not None:
        entry["note"] = note
    moved = copy.deepcopy(adr)
    history = moved.get("history")
    moved["history"] = (list(history) if isinstance(history, list) else []) + [entry]
    moved["status"] = target_status
    return moved


# ---------------------------------------------------------------- check


def option_problems(options) -> list[str]:
    """Schema problems with an `options_considered` list: each entry a mapping with a non-empty `name`, a `status` of
    selected or rejected, a non-empty `rationale`, and `trade_offs` (optional) text or a list of text."""
    if not isinstance(options, list):
        return ["`options_considered` must be a list of options"]
    problems = []
    for i, option in enumerate(options):
        at = f"options_considered[{i}]"
        if not isinstance(option, dict):
            problems.append(f"{at} must be a mapping with name, status and rationale")
            continue
        if not _text(option.get("name")):
            problems.append(f"{at}: `name` is required")
        if option.get("status") not in OPTION_STATUSES:
            problems.append(f"{at}: `status` is {option.get('status')!r}; use one of {', '.join(OPTION_STATUSES)}")
        if not _text(option.get("rationale")):
            problems.append(f"{at}: `rationale` is required; say why the option was selected or rejected")
        trade_offs = option.get("trade_offs")
        if trade_offs is not None and not (isinstance(trade_offs, str) or (isinstance(trade_offs, list) and all(isinstance(t, str) for t in trade_offs))):
            problems.append(f"{at}: `trade_offs` must be text or a list of text")
    return problems


def history_problems(history) -> tuple[list[str], list[str]]:
    """(schema problems, lifecycle problems) with a `history` list. Each entry is a mapping whose `to` (required) and
    `from` (optional) are ADR statuses, `date` a YYYY-MM-DD date and `by` and `note` text; a recorded move the lifecycle
    refuses is a lifecycle problem. Entries are read in the order written and never reordered or changed."""
    if not isinstance(history, list):
        return ["`history` must be a list of transition entries"], []
    schema, lifecycle = [], []
    for i, entry in enumerate(history):
        at = f"history[{i}]"
        if not isinstance(entry, dict):
            schema.append(f"{at} must be a mapping with `to` (and optionally from, date, by, note)")
            continue
        bad = False
        for key in ("from", "to"):
            value = entry.get(key)
            if (key == "to" or value is not None) and value not in ADR_STATUSES:
                schema.append(f"{at}: `{key}` is {value!r}; use one of {', '.join(ADR_STATUSES)}")
                bad = True
        if entry.get("date") is not None and parse_iso_date(entry["date"]) is None:
            schema.append(f"{at}: `date` is {entry['date']!r}; give a real calendar date as YYYY-MM-DD")
        for key in HISTORY_TEXT_FIELDS:
            if entry.get(key) is not None and not isinstance(entry[key], str):
                schema.append(f"{at}: `{key}` must be text")
        if not bad and entry.get("from") is not None:
            ok, reason = validate_adr_transition(entry["from"], entry["to"])
            if not ok:
                lifecycle.append(f"{at} records `{entry['from']}` -> `{entry['to']}`: {reason}")
    return schema, lifecycle


def adr_schema_problems(adr: dict) -> list[str]:
    """Schema problems with one ADR record's own fields (not its id, nor its references to other records)."""
    problems = []
    if not _text(adr.get("title")):
        problems.append("`title` is required")
    if adr.get("status") not in ADR_STATUSES:
        problems.append(f"`status` is {adr.get('status')!r}; use one of {', '.join(ADR_STATUSES)}")
    for key in ADR_TEXT_FIELDS:
        if adr.get(key) is not None and not isinstance(adr[key], str):
            problems.append(f"`{key}` must be text")
    for key in ADR_DATE_FIELDS:
        if adr.get(key) is not None and parse_iso_date(adr[key]) is None:
            problems.append(f"`{key}` is {adr[key]!r}; give a real calendar date as YYYY-MM-DD")
    for key in ADR_LIST_FIELDS:
        if adr.get(key) is not None and as_ids(adr[key]) is None:
            problems.append(f"`{key}` must be a list of element ids")
    if adr.get("dispensation") is not None and not _text(adr["dispensation"]):
        problems.append("`dispensation` must be a DS<n> label or a dispensation's element id")
    if adr.get("superseded_by") is not None and adr_number(adr["superseded_by"]) is None:
        problems.append(f"`superseded_by` is {adr['superseded_by']!r}; give the ADR<n> id that replaces it")
    if adr.get("options_considered") is not None:
        problems += option_problems(adr["options_considered"])
    return problems


def _sort_key(f: dict):
    return (adr_sort_key(f.get("adr")), f["rule"], f["message"], f["severity"])


def validate_adrs(model, today=None) -> list[dict]:
    """The deterministic ADR findings for a model (a Model, anything with `.adrs` and `.elements`, or a mapping with
    `adrs` and `elements`), sorted by ADR id (ADR2 before ADR10), rule, message and severity. Each finding names its
    `adr` and `file` where known:

    - schema (error): a missing or malformed id (ADR<n>, n >= 1), a duplicate id, a missing title, an unknown status,
      a malformed or impossible `date` or `review_date`, a malformed list, `superseded_by`, `options_considered` entry
      (name, status selected | rejected, rationale, trade_offs) or `history` entry;
    - adr-broken-ref (error): a `governs` id that is no element of the model, a `principles` id that is none or is not
      a Principle or Constraint, a `dispensation` no dispensation of the model is cited by;
    - adr-superseded-link (error): a `superseded` ADR without `superseded_by`, superseded by itself, by an ADR the model
      lacks, or by one not accepted, reaffirmed or under review; (warning) `superseded_by` on an ADR not superseded;
    - adr-options (error): an accepted or reaffirmed ADR whose `options_considered` selects no option;
    - adr-lifecycle (error): a `history` entry recording a move ADR_TRANSITIONS refuses;
    - adr-principle-conflict (error): an active ADR (proposed, under_review, accepted, review_required, reaffirmed)
      whose `conflicts_with` names a Principle or Constraint and that relies on no active, unexpired dispensation
      (`dispensation` missing, unknown, requested but not ratified, expired before `today` or closed; see
      dispensation_status); `conflicts_with` ids are `adr-broken-ref` checked like `principles`;
    - adr-review-required (warning): an accepted or reaffirmed ADR whose `review_date` is before `today`;
    - adr-duplicate (warning) and adr-id-conflict (error): an ADR<n> held both as an `adrs:` record and as a legacy
      `con-adr-*` Constraint (adr_representation_findings); only reported when the model has `adrs:`.

    A model with no `adrs` gets no finding. `today` defaults to the system date."""
    today = resolve_today(today)
    adrs = adrs_of(model)
    if not adrs:
        return []
    elements = elements_of(model)
    findings = []
    by_id: dict[str, dict] = {}
    records = []
    for i, adr in enumerate(adrs):
        if not isinstance(adr, dict):
            findings.append(_finding("error", "schema", f"adrs[{i}] must be a mapping with id, title and status"))
            continue
        aid = adr.get("id")
        where = {"file": adr.get("_file"), "adr": aid if isinstance(aid, str) else None}
        if adr_number(aid) is None:
            findings.append(_finding("error", "schema", f"adrs[{i}]: ADR id {aid!r} is missing or not ADR<n> (n from 1, as ADR1)", **where))
        elif aid in by_id:
            other = by_id[aid].get("_file")
            findings.append(_finding("error", "schema", f"{aid}: duplicate ADR id" + (f" (also in {other})" if other else ""), **where))
            continue
        else:
            by_id[aid] = adr
        label = aid if isinstance(aid, str) and aid else f"adrs[{i}]"
        for problem in adr_schema_problems(adr):
            findings.append(_finding("error", "schema", f"{label}: {problem}", **where))
        if adr.get("history") is not None:
            schema, lifecycle = history_problems(adr["history"])
            findings += [_finding("error", "schema", f"{label}: {p}", **where) for p in schema]
            findings += [_finding("error", "adr-lifecycle", f"{label}: {p}", **where) for p in lifecycle]
        records.append((label, adr, where))

    ds_labels = None
    for label, adr, where in records:
        for eid in as_ids(adr.get("governs")) or []:
            if eid not in elements:
                findings.append(_finding("error", "adr-broken-ref", f"{label}: `governs` names {eid!r}, which is not an element in the model", **where))
        for eid in as_ids(adr.get("principles")) or []:
            if eid not in elements:
                findings.append(_finding("error", "adr-broken-ref", f"{label}: `principles` names {eid!r}, which is not an element in the model", **where))
            elif (elements[eid] or {}).get("type") not in PRINCIPLE_TYPES:
                findings.append(_finding("error", "adr-broken-ref", f"{label}: `principles` names {eid!r}, a {elements[eid].get('type')}, "
                                         f"not a {' or '.join(PRINCIPLE_TYPES)}", **where))
        if _text(adr.get("dispensation")):
            ds_labels = dispensation_labels(elements) if ds_labels is None else ds_labels
            if _normalise_ds(adr["dispensation"]) not in ds_labels:
                findings.append(_finding("error", "adr-broken-ref", f"{label}: `dispensation` names {adr['dispensation']!r}, which no dispensation "
                                         "in the model is cited by (`DS<n>`) or identified by", **where))

        status, successor = adr.get("status"), adr.get("superseded_by")
        if status == "superseded":
            if successor is None:
                findings.append(_finding("error", "adr-superseded-link", f"{label}: a superseded ADR needs `superseded_by`, the ADR that replaces it", **where))
            elif adr_number(successor) is not None:
                target = by_id.get(successor)
                if successor == adr.get("id"):
                    findings.append(_finding("error", "adr-superseded-link", f"{label}: an ADR cannot be superseded by itself", **where))
                elif target is None:
                    findings.append(_finding("error", "adr-superseded-link", f"{label}: `superseded_by` names {successor}, which is not an ADR in the model", **where))
                elif target.get("status") not in ADR_SUPERSEDER_STATUSES:
                    findings.append(_finding("error", "adr-superseded-link", f"{label}: superseded by {successor}, which is `{target.get('status')}`; "
                                             f"the replacing ADR must be {', '.join(ADR_SUPERSEDER_STATUSES)}", **where))
        elif successor is not None and status in ADR_STATUSES:
            findings.append(_finding("warning", "adr-superseded-link", f"{label}: `superseded_by` is set on an ADR that is `{status}`, not superseded; "
                                     "set `status: superseded` or remove the link", **where))

        options = adr.get("options_considered")
        if status in ADR_DECIDED_STATUSES and isinstance(options, list) and options:
            if not any(isinstance(o, dict) and o.get("status") == "selected" for o in options):
                findings.append(_finding("error", "adr-options", f"{label}: an {status} ADR's `options_considered` selects no option; "
                                         "mark the chosen option `status: selected`", **where))
    findings += principle_conflict_findings(records, elements, today)
    findings += adr_representation_findings(model)
    findings += flag_adrs_for_review(model, None, today)  # the overdue review_date trigger; `diff` adds material change
    return sorted(findings, key=_sort_key)


# ---------------------------------------------------------------- v2.1 slice 3: principle conflicts, material change, review

ADR_ACTIVE_STATUSES = ("proposed", "under_review", "accepted", "review_required", "reaffirmed")  # a conflict must be governed
ADR_REVIEWABLE_STATUSES = ADR_DECIDED_STATUSES  # in force: a material change or an overdue review_date flags them
MATERIAL_FIELDS = ("type", "gap", "trust_zone", "lifecycle", "sunset")  # tracked; description, notes, gap_note, source, evidence* are not
MATERIAL_ALIASES = {"trust_zone": ("trust_zone", "zone"), "lifecycle": ("lifecycle",), "sunset": ("sunset",)}
SNAPSHOT_FIELDS = ("type", "gap")  # what a pre-v2.1 `snapshot` holds without its `material` map
DISPENSATION_EXPIRY_KEYS = ("expires", "expiry", "expiry_date", "until", "valid_until", "end", "end_date")
DISPENSATION_CLOSED_WORDS = {"closed", "revoked", "withdrawn", "resolved", "rejected", "retired", "lifted", "superseded", "done", "complete", "completed"}
# v2.6.0: an unratified (requested) waiver is never cover; aea_gates keeps the same words for `dispensation-unratified`.
DISPENSATION_UNRATIFIED = {"unratified", "pending_ratification", "pending-ratification", "pending ratification", "requested", "pending", "proposed"}
DISPENSATION_APPROVER_KEYS = ("granted_by", "decided_by", "approved_by", "ratified_by")
DISPENSATION_STATES = ("active", "expiring", "requested", "expired", "closed", "missing")
DISPENSATION_COVER_STATES = ("active", "expiring")


def _attributes(item: dict) -> dict:
    values = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
    return {str(k): v for k, v in values.items() if v not in (None, "", [], {})}


def dispensation_status(element: dict, today: dt.date, horizon_days: int | None = None) -> dict:
    """The one dispensation-state contract (v2.6.0) every consumer reads: {state, expires, ratified, status}.

    Its fields are read from the top level and `attributes` (which wins), as aea_model's dispensation check reads them;
    `status` (and an `attributes.state`) words decide first, then the expiry date. In order, the first match wins:

      closed     a closed word (DISPENSATION_CLOSED_WORDS: revoked, withdrawn, rejected...)   no cover
      expired    status `expired`, or an expiry date before `today`                          no cover
      requested  an unratified word (DISPENSATION_UNRATIFIED: requested, pending...)         no cover
      expiring   live, and its expiry date within `horizon_days` (only when one is given)   cover
      active     live, with no expiry date (open-ended) or a later one                       cover

    `ratified` is False for `requested`, or when no approver (DISPENSATION_APPROVER_KEYS) is named; a live but unnamed
    approval still covers (warning only, `dispensation-unratified`). `missing` is an ADR's state when it cites none."""
    if core is not None and hasattr(core, "dispensation_fields"):
        fields = core.dispensation_fields(element)
    else:
        fields = {**{k: v for k, v in element.items() if v not in (None, "", [], {})}, **_attributes(element)}
    expires = None
    for key in DISPENSATION_EXPIRY_KEYS:
        value = fields.get(key)
        if isinstance(value, dt.datetime):
            value = value.date()
        expires = parse_iso_date(value.strip()[:10] if isinstance(value, str) else value)
        if expires is not None:
            break
    status = str(fields.get("status", "")).strip().lower()
    words = {status, str(fields.get("state", "")).strip().lower()} - {""}
    approver = any(fields.get(k) not in (None, "", [], {}) for k in DISPENSATION_APPROVER_KEYS)
    if words & DISPENSATION_CLOSED_WORDS:
        state = "closed"
    elif "expired" in words or (expires is not None and expires < today):
        state = "expired"
    elif words & DISPENSATION_UNRATIFIED:
        state = "requested"
    elif horizon_days is not None and expires is not None and (expires - today).days <= horizon_days:
        state = "expiring"
    else:
        state = "active"
    return {"state": state, "expires": expires, "ratified": state != "requested" and approver, "status": status or None}


def dispensation_covers(element: dict, today: dt.date) -> bool:
    """True when the dispensation is live cover for a departure: `active` or `expiring` (never requested, expired or closed)."""
    return dispensation_status(element, today)["state"] in DISPENSATION_COVER_STATES


def _dispensation_state(element: dict, today: dt.date) -> tuple[str, dt.date | None]:
    """(`active`, `requested`, `expired` or `closed`, the expiry date if stated): dispensation_status without a horizon.

    Deprecated since v2.6.0, kept for callers outside this package: read `dispensation_status` (no sibling calls this)."""
    status = dispensation_status(element, today)
    return status["state"], status["expires"]


def dispensations_cited(elements: dict, label: str) -> list[str]:
    """Ids of the model's dispensations a `dispensation` value names: by element id, or by the `DS<n>` label in their source."""
    wanted = _normalise_ds(label)
    found = []
    for eid, el in elements.items():
        if not isinstance(el, dict):
            continue
        if eid == label.strip():
            found.append(eid)
            continue
        is_dispensation = core.is_dispensation(el) if core is not None and hasattr(core, "is_dispensation") else bool(DS_LABEL.search(str(el.get("source", ""))))
        if is_dispensation and wanted in {f"DS{int(m.group(1))}" for m in DS_LABEL.finditer(str(el.get("source", "")))}:
            found.append(eid)
    return sorted(found)


def principle_conflict_findings(adrs_with_where, elements: dict, today: dt.date) -> list[dict]:
    """`adr-broken-ref` for a `conflicts_with` id that is no Principle or Constraint of the model, and
    `adr-principle-conflict` (error) for an active ADR that conflicts with a Principle or Constraint and relies on no
    active, unexpired dispensation for it. Rejected, superseded and deprecated ADRs raise no conflict."""
    findings = []
    for label, adr, where in adrs_with_where:
        conflicts = as_ids(adr.get("conflicts_with")) or []
        for eid in conflicts:
            if eid not in elements:
                findings.append(_finding("error", "adr-broken-ref", f"{label}: `conflicts_with` names {eid!r}, which is not an element in the model", **where))
            elif (elements[eid] or {}).get("type") not in PRINCIPLE_TYPES:
                findings.append(_finding("error", "adr-broken-ref", f"{label}: `conflicts_with` names {eid!r}, a {elements[eid].get('type')}, "
                                         f"not a {' or '.join(PRINCIPLE_TYPES)}", **where))
        if not conflicts or adr.get("status") not in ADR_ACTIVE_STATUSES:
            continue
        named = ", ".join(f"`{c}`" for c in sorted(conflicts))
        dispensation = adr.get("dispensation")
        if not _text(dispensation):
            reason = "no `dispensation` covers it (missing)"
        else:
            cited = dispensations_cited(elements, dispensation)
            states = [(s["state"], s["expires"]) for s in (dispensation_status(elements[c], today) for c in cited)]
            if any(state in DISPENSATION_COVER_STATES for state, _ in states):
                continue  # the conflict is governed by a live dispensation
            if not cited:
                reason = f"its dispensation {dispensation!r} is not in the model (missing)"
            elif any(state == "requested" for state, _ in states):
                reason = f"its dispensation {dispensation!r} is requested (not ratified), so it is no cover yet"
            elif any(state == "expired" for state, _ in states):
                when = max((d for s, d in states if s == "expired" and d is not None), default=None)
                reason = f"its dispensation {dispensation!r} is expired" + (f" (since {when.isoformat()})" if when else "")
            else:
                reason = f"its dispensation {dispensation!r} is closed (revoked or withdrawn), so missing"
        findings.append(_finding("error", "adr-principle-conflict",
                                 f"{label}: conflicts with {named} but {reason}; grant or renew a DS<n> dispensation "
                                 "and cite it in `dispensation`, or change the decision", **where))
    return findings


# ---------------------------------------------------------------- v2.6.0 slice 3: one ADR<n>, one record

LEGACY_ADR_SECTION = "architecture decision"  # source `Implementation Governance, Architecture decisions, ADR<n>`
LEGACY_ADR_LABEL = re.compile(r"^ADR-?0*([1-9][0-9]*)$", re.IGNORECASE)


def _words(value) -> str:
    return re.sub(r"[\s-]+", "_", str(value or "").strip().lower())


def _title_key(value) -> str:
    return " ".join(str(value or "").split()).casefold()


def legacy_adr_label(element: dict) -> str | None:
    """`ADR<n>` for a pre-v2.6.0 ingest-decision ADR (a governance Constraint, `con-adr-*`, whose source reads
    `<document>, Architecture decisions, ADR<n>`); None for any other element."""
    if not isinstance(element, dict):
        return None
    parts = [p.strip() for p in str(element.get("source", "")).split(",")]
    if len(parts) < 3 or not parts[1].lower().startswith(LEGACY_ADR_SECTION):
        return None
    m = LEGACY_ADR_LABEL.match(parts[2])
    return f"ADR{int(m.group(1))}" if m else None


def legacy_adrs(model) -> dict[str, list[str]]:
    """ADR<n> -> the ids of the legacy `con-adr-*` elements labelled with it, ids sorted."""
    found: dict[str, list[str]] = {}
    for eid, el in elements_of(model).items():
        label = legacy_adr_label(el)
        if label:
            found.setdefault(label, []).append(eid)
    return {k: sorted(v) for k, v in found.items()}


def adr_representation_findings(model) -> list[dict]:
    """Deterministic findings for an ADR<n> held twice: as a first-class `adrs:` record and as a legacy `con-adr-*`
    Constraint, or by two legacy Constraints. A repository holding only one form gets none.

    - adr-duplicate (warning): the legacy Constraint mirrors the first-class record (same title, same status); the
      first-class record is the canonical one, so remove the mirror;
    - adr-id-conflict (error): the two disagree on title or status, or two legacy Constraints share one ADR<n>: two
      decisions claim one number, so renumber one of them."""
    legacy = legacy_adrs(model)
    if not legacy:
        return []
    elements = elements_of(model)
    first_class = {}
    for adr in adrs_of(model):
        if isinstance(adr, dict) and adr_number(adr.get("id")) is not None:
            first_class.setdefault(adr["id"], adr)
    findings = []
    for label in sorted(legacy, key=adr_sort_key):
        ids = legacy[label]
        if len(ids) > 1:
            findings.append(_finding("error", "adr-id-conflict", f"{label}: {len(ids)} legacy decision records share this number ("
                                     + ", ".join(f"`{i}`" for i in ids) + "); give each decision its own ADR<n>",
                                     file=elements[ids[0]].get("_file"), element=ids[0], adr=label))
        record = first_class.get(label)
        if record is None:
            continue
        for eid in ids:
            el = elements[eid]
            legacy_status = _words(_attributes(el).get("status") or el.get("status"))
            differences = []
            if _title_key(el.get("name")) != _title_key(record.get("title")):
                differences.append(f"title {el.get('name')!r} vs {record.get('title')!r}")
            if legacy_status and legacy_status != _words(record.get("status")):
                differences.append(f"status `{legacy_status}` vs `{record.get('status')}`")
            where = {"file": record.get("_file"), "adr": label, "element": eid}
            if differences:
                findings.append(_finding("error", "adr-id-conflict", f"{label}: the `adrs:` record and the legacy decision `{eid}` "
                                         f"disagree ({'; '.join(differences)}); two decisions claim one number, so renumber one of them", **where))
            else:
                findings.append(_finding("warning", "adr-duplicate", f"{label}: the legacy decision `{eid}` mirrors the `adrs:` record, "
                                         "which is canonical; remove the legacy Constraint", **where))
    return findings


def _relationships_of(model):
    source = _source_of(model)
    rels = source.get("relationships") if isinstance(source, dict) else getattr(source, "relationships", None)
    return rels if isinstance(rels, list) else None


def _is_snapshot(model) -> bool:
    """A `snapshot` / `model_state` mapping: elements by id carrying `digest` or `layer` but no element `id`."""
    if not isinstance(model, dict) or not isinstance(model.get("elements"), dict):
        return False
    return "material" in model or any(isinstance(v, dict) and ("digest" in v or "layer" in v) and "id" not in v for v in model["elements"].values())


def _value_key(value):
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, str):
        return " ".join(value.split())
    return value


def material_of(element: dict) -> dict:
    """An element's material fields, read from the top level or its `attributes` (which wins): `type`, `gap`,
    `trust_zone` (or `zone`), `lifecycle` and `sunset`, with dates as YYYY-MM-DD text; empty values left out."""
    values = {}
    attrs = _attributes(element)
    for field in MATERIAL_FIELDS:
        names = MATERIAL_ALIASES.get(field, (field,))
        value = next((attrs[n] for n in names if n in attrs), None)
        if value is None:
            value = next((element[n] for n in names if element.get(n) not in (None, "", [], {})), None)
        if value is not None:
            values[field] = _value_key(value)
    return values


def material_state(model) -> dict:
    """The `material` map a snapshot keeps beside its elements: each element's `trust_zone`, `lifecycle` and `sunset`
    (its type and gap are already in the snapshot), so a later diff can tell material change from cosmetic edits."""
    out = {}
    for eid, el in sorted(elements_of(model).items()):
        if isinstance(el, dict):
            fields = {k: v for k, v in material_of(el).items() if k not in SNAPSHOT_FIELDS}
            if fields:
                out[eid] = fields
    return out


def _projection(model) -> tuple[dict, tuple, list | None]:
    """(element id -> {name, material fields}, the fields this side tracks, its relationships or None if untracked)."""
    rels = _relationships_of(model)
    if _is_snapshot(model):
        material = model.get("material")
        tracked = MATERIAL_FIELDS if isinstance(material, dict) else SNAPSHOT_FIELDS
        elements = {}
        for eid, el in model["elements"].items():
            if not isinstance(el, dict):
                continue
            fields = {k: _value_key(el[k]) for k in SNAPSHOT_FIELDS if el.get(k) not in (None, "")}
            fields.update((material or {}).get(eid) or {})
            elements[eid] = {"name": el.get("name"), **fields}
        return elements, tracked, rels
    elements = {eid: {"name": el.get("name"), **material_of(el)} for eid, el in elements_of(model).items() if isinstance(el, dict)}
    return elements, MATERIAL_FIELDS, rels


def _name_key(value) -> str:
    return " ".join(str(value or "").split()).casefold()


def _incident(rels) -> dict:
    """element id -> sorted (source, type, target) triples of the relationships it is an end of."""
    out: dict[str, list] = {}
    for r in rels or []:
        if not isinstance(r, dict):
            continue
        triple = (str(r.get("source")), str(r.get("type")), str(r.get("target")))
        for end in {triple[0], triple[2]}:
            out.setdefault(end, []).append(triple)
    return {k: sorted(v) for k, v in out.items()}


def detect_material_changes(baseline_model, current_model) -> dict[str, list[str]]:
    """Each element changed materially from `baseline_model` to `current_model`, mapped to its sorted reasons:
    `removed`; `added` (only for an element an ADR of either model governs); `type`, `gap`, `trust_zone`, `lifecycle`,
    `sunset` (top level or under `attributes`); `name` (a rename beyond capitalisation or whitespace); `relationships`
    (one it is the source or target of was added, removed or changed type, source or target). Cosmetic edits
    (description, notes, gap_note, source, evidence*, labels, comments and key order) are not material. Either side may
    be a Model, a mapping, or a `snapshot` (`model_state`); a field is compared only when both sides record it, and
    relationships only when both do. Sorted by element id."""
    before, tracked_b, rels_b = _projection(baseline_model)
    after, tracked_a, rels_a = _projection(current_model)
    fields = [f for f in MATERIAL_FIELDS if f in tracked_b and f in tracked_a]
    governed = {eid for m in (baseline_model, current_model) for a in adrs_of(m) if isinstance(a, dict) for eid in (as_ids(a.get("governs")) or [])}
    changes: dict[str, set] = {}
    for eid in before.keys() - after.keys():
        changes.setdefault(eid, set()).add("removed")
    for eid in (after.keys() - before.keys()) & governed:
        changes.setdefault(eid, set()).add("added")
    for eid in before.keys() & after.keys():
        b, a = before[eid], after[eid]
        for field in fields:
            if b.get(field) != a.get(field):
                changes.setdefault(eid, set()).add(field)
        if _name_key(b.get("name")) != _name_key(a.get("name")):
            changes.setdefault(eid, set()).add("name")
    if rels_b is not None and rels_a is not None:
        inc_b, inc_a = _incident(rels_b), _incident(rels_a)
        for eid in inc_b.keys() | inc_a.keys():
            # an element in both models; an added one only when it is governed (a removed one is already `removed`)
            if inc_b.get(eid, []) != inc_a.get(eid, []) and (eid in before and eid in after or eid in after and eid in governed):
                changes.setdefault(eid, set()).add("relationships")
    return {eid: sorted(changes[eid]) for eid in sorted(changes)}


def flag_adrs_for_review(current_model, baseline_model=None, today=None) -> list[dict]:
    """`adr-review-required` warnings for the accepted or reaffirmed ADRs of `current_model`: one when an element it
    governs changed materially since `baseline_model` (with `changed_elements` and their `reasons`), and one when its
    `review_date` is before `today` (default the system date). The ADR is flagged for review (`review_required`), never
    marked invalid automatically. Sorted by ADR id, then message."""
    today = resolve_today(today)
    changes = detect_material_changes(baseline_model, current_model) if baseline_model is not None else {}
    findings = []
    for adr in adrs_of(current_model):
        if not isinstance(adr, dict) or adr.get("status") not in ADR_REVIEWABLE_STATUSES:
            continue
        aid = adr.get("id")
        where = {"file": adr.get("_file"), "adr": aid if isinstance(aid, str) else None}
        label = aid if isinstance(aid, str) and aid else "ADR"
        changed = sorted({e for e in (as_ids(adr.get("governs")) or []) if e in changes})
        if changed:
            reasons = {e: changes[e] for e in changed}
            detail = "; ".join(f"`{e}` ({', '.join(reasons[e])})" for e in changed)
            findings.append(_finding("warning", "adr-review-required",
                                     f"{label}: governed element{'s' if len(changed) != 1 else ''} changed materially: {detail}; the "
                                     f"{adr['status']} decision requires review (move it to `review_required`, then reaffirm, "
                                     "supersede or deprecate it); it is not invalidated automatically",
                                     adr_id=aid, changed_elements=changed, reasons=reasons, trigger="material-change", **where))
        due = parse_iso_date(adr.get("review_date"))
        if due is not None and due < today:
            findings.append(_finding("warning", "adr-review-required",
                                     f"{label}: review_date {due.isoformat()} has passed; the {adr['status']} decision requires review "
                                     "(move it to `review_required`, then reaffirm, supersede or deprecate it)",
                                     adr_id=aid, review_date=due.isoformat(), trigger="review-date", **where))
    return sorted(findings, key=_sort_key)

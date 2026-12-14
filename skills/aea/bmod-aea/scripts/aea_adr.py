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
  dispensation        the DS<n> label (or element id) of a dispensation it relies on  optional
  superseded_by       the ADR<n> that replaces it                                   optional
  options_considered  [{name, status: selected | rejected, rationale, trade_offs?}]  optional
  history             [{from?, to, date?, by?, note?}], the audit trail, kept as written  optional

A model with no `adrs:` (or an empty one) checks exactly as before. `ADR_TRANSITIONS` is the lifecycle state machine;
`validate_adr_transition` judges one move and `transition_adr` applies it to a copy, appending to `history` without
touching what is already there. `validate_adrs` returns the deterministic findings `aea_model.py check` reports (rules
`schema`, `adr-broken-ref`, `adr-superseded-link`, `adr-options` and `adr-lifecycle`). Every function is pure: it reads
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
ADR_LIST_FIELDS = ("governs", "principles")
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


def _adr_sort_key(adr_id) -> tuple:
    """Well-formed ids by number (ADR2 before ADR10), then anything else by its text, then records with no id."""
    n = adr_number(adr_id)
    if n is not None:
        return (0, n, "")
    return (1, 0, str(adr_id)) if adr_id is not None else (2, 0, "")


def _as_ids(value) -> list | None:
    """A list of ids from a list (or one id given as text); None when the value is neither."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    return None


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
        if adr.get(key) is not None and _as_ids(adr[key]) is None:
            problems.append(f"`{key}` must be a list of element ids")
    if adr.get("dispensation") is not None and not _text(adr["dispensation"]):
        problems.append("`dispensation` must be a DS<n> label or a dispensation's element id")
    if adr.get("superseded_by") is not None and adr_number(adr["superseded_by"]) is None:
        problems.append(f"`superseded_by` is {adr['superseded_by']!r}; give the ADR<n> id that replaces it")
    if adr.get("options_considered") is not None:
        problems += option_problems(adr["options_considered"])
    return problems


def _sort_key(f: dict):
    return (_adr_sort_key(f.get("adr")), f["rule"], f["message"], f["severity"])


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
    - adr-lifecycle (error): a `history` entry recording a move ADR_TRANSITIONS refuses.

    A model with no `adrs` gets no finding. `today` (default the system date) is accepted for a stable signature with
    the other v2.1 checks; no rule here depends on it yet."""
    resolve_today(today)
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
        for eid in _as_ids(adr.get("governs")) or []:
            if eid not in elements:
                findings.append(_finding("error", "adr-broken-ref", f"{label}: `governs` names {eid!r}, which is not an element in the model", **where))
        for eid in _as_ids(adr.get("principles")) or []:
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
    return sorted(findings, key=_sort_key)

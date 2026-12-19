#!/usr/bin/env python3
"""aea_evidence: the v2.1 evidence and provenance model for the aea architecture model.

Five optional fields, on any element and any relationship, say how far a modelled fact can be trusted:

  evidence        verified | inferred | assumed | unknown   how the fact is known
  validation      pending | confirmed | rejected | expired  where its review stands
  evidence_as_of  YYYY-MM-DD                                when the evidence was gathered
  verified_by     non-empty text                            who confirmed it
  (confirmed_by   non-empty text                            who confirmed it, as `ingest` records it: Stage 2.2; either
                                                            one satisfies `evidence-accountability`)
  verified_date   YYYY-MM-DD                                when they confirmed it

None is required: a model that uses none of them checks, gates and exports exactly as before. `source` is never read or
changed here; a confirmed fact keeps the source that first traced it. manifest.yaml may set `max_evidence_age_days`
(a positive whole number, default 365): evidence gathered longer ago than that is stale.

`validate_evidence` returns the deterministic findings `aea_model.py check` reports (rules `schema`,
`evidence-accountability`, `evidence-contradiction` and `evidence-stale`); `evaluate_evidence_gate` the evidence
readiness the Implementation and Migration Plan approval gate (`ef`) adds once the model uses the fields. Both are pure:
they read the model, manifest and `today` they are given and return sorted data, never printing or writing.

`core` is the aea_model namespace (its helper functions and constants), bound once by `bind` so this module never
imports aea_model. Standard library only.
"""

from __future__ import annotations

import datetime as dt
import re

EVIDENCE_VALUES = ("verified", "inferred", "assumed", "unknown")
VALIDATION_VALUES = ("pending", "confirmed", "rejected", "expired")
EVIDENCE_FIELDS = ("evidence", "validation", "evidence_as_of", "verified_by", "verified_date")
EVIDENCE_DATE_FIELDS = ("evidence_as_of", "verified_date")
CONFIRMER_FIELDS = ("verified_by", "confirmed_by")  # either names who confirmed a fact (confirmed_by: Stage 2.2, from ingest)
DEFAULT_MAX_EVIDENCE_AGE_DAYS = 365
MAX_EVIDENCE_AGE_KEY = "max_evidence_age_days"  # manifest.yaml
EVIDENCE_GATE_STATUSES = ("pass", "warn", "fail", "not_applicable")
GATE_FAILING_VALIDATION = ("rejected", "expired")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MANIFEST_NAME = "manifest.yaml"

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
    `2026-02-30` and `yesterday` included. A datetime is not a date here."""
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
    parsed = parse_iso_date(today) if not isinstance(today, dt.datetime) else today.date()
    if parsed is None:
        raise ValueError(f"today {today!r} is not a YYYY-MM-DD date")
    return parsed


def _manifest_of(model, manifest):
    if manifest is not None:
        return manifest
    full = getattr(model, "full", None) or model
    return getattr(full, "manifest", None)


def max_evidence_age(manifest) -> tuple[int, list[str]]:
    """manifest.yaml `max_evidence_age_days`: the age in days past which evidence is stale, and the problems found. An
    invalid value is reported and the default (365) is used, so the staleness check still runs in a known window."""
    if not isinstance(manifest, dict) or manifest.get(MAX_EVIDENCE_AGE_KEY) is None:
        return DEFAULT_MAX_EVIDENCE_AGE_DAYS, []
    value = manifest[MAX_EVIDENCE_AGE_KEY]
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return DEFAULT_MAX_EVIDENCE_AGE_DAYS, [f"`{MAX_EVIDENCE_AGE_KEY}` is {value!r}; give a positive whole number of days (default {DEFAULT_MAX_EVIDENCE_AGE_DAYS})"]
    return value, []


def has_evidence(item: dict) -> bool:
    """Whether an element or relationship states any of the five evidence fields."""
    return isinstance(item, dict) and any(item.get(k) is not None for k in EVIDENCE_FIELDS)


def evidence_in_use(elements, relationships) -> bool:
    """Whether any of `elements` (a mapping by id, or a list) or `relationships` states an evidence field. The plain-data
    form of `uses_evidence`, for callers that hold a mapping rather than a loaded model (v2.6 assessment integrity)."""
    items = elements.values() if isinstance(elements, dict) else (elements or [])
    return any(has_evidence(el) for el in items) or any(has_evidence(r) for r in (relationships or []))


def uses_evidence(model) -> bool:
    """Whether any element or relationship of the model states an evidence field: the switch for Gate `ef`'s evidence item."""
    return evidence_in_use(model.elements, model.relationships)


def relationship_label(rel: dict) -> str:
    label = f":{rel['label']}" if rel.get("label") else ""
    return f"{rel.get('source')} -[{rel.get('type')}{label}]-> {rel.get('target')}"


def evidenced_items(model) -> list[tuple[str, str, dict]]:
    """(kind, id, item) for every element (by id) and relationship (by label) of the model, elements first, each sorted."""
    items = [("element", eid, model.elements[eid]) for eid in sorted(model.elements)]
    rels = sorted(((relationship_label(r), r) for r in model.relationships), key=lambda pair: pair[0])
    return items + [("relationship", label, rel) for label, rel in rels]


def field_problems(item: dict) -> list[str]:
    """Schema problems with an item's evidence fields: enum values, real calendar dates, a non-empty `verified_by`."""
    problems = []
    if item.get("evidence") is not None and item["evidence"] not in EVIDENCE_VALUES:
        problems.append(f"`evidence` is {item['evidence']!r}; use one of {', '.join(EVIDENCE_VALUES)}")
    if item.get("validation") is not None and item["validation"] not in VALIDATION_VALUES:
        problems.append(f"`validation` is {item['validation']!r}; use one of {', '.join(VALIDATION_VALUES)}")
    for key in EVIDENCE_DATE_FIELDS:
        if item.get(key) is not None and parse_iso_date(item[key]) is None:
            problems.append(f"`{key}` is {item[key]!r}; give a real calendar date as YYYY-MM-DD")
    for key in CONFIRMER_FIELDS:
        if item.get(key) is not None and not (isinstance(item[key], str) and item[key].strip()):
            problems.append(f"`{key}` is {item[key]!r}; name who {'verified' if key == 'verified_by' else 'confirmed'} it as non-empty text")
    return problems


def confirmer_of(item: dict) -> str | None:
    """Who confirmed a fact: its `verified_by`, else its `confirmed_by` (Stage 2.2, written by `ingest`), stripped; None
    when neither names anyone."""
    for key in CONFIRMER_FIELDS:
        value = item.get(key) if isinstance(item, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def evidence_age(item: dict, today: dt.date) -> int | None:
    """Days from `evidence_as_of` to today; None when absent or not a date."""
    when = parse_iso_date(item.get("evidence_as_of"))
    return (today - when).days if when is not None else None


def is_stale(item: dict, today: dt.date, max_age: int) -> bool:
    """Evidence gathered strictly more than `max_age` days ago (exactly `max_age` days old is still current)."""
    age = evidence_age(item, today)
    return age is not None and age > max_age


def _where(kind: str, ident: str, item: dict) -> dict:
    where = {"file": item.get("_file")}
    where[kind] = ident
    return where


def _sort_key(f: dict):
    kind = 0 if "element" not in f and "relationship" not in f else 1 if "element" in f else 2
    return (kind, f.get("element") or f.get("relationship") or "", f["rule"], f["message"], f["severity"])


# ---------------------------------------------------------------- check


def validate_evidence(model, manifest=None, today=None) -> list[dict]:
    """The deterministic evidence findings for a model (anything with `.elements` and `.relationships`), sorted by
    subject (manifest, then elements by id, then relationships by label), rule and message:

    - schema (error): an invalid `evidence` or `validation` value, a malformed or impossible date, an empty or
      non-text `verified_by`, or an invalid manifest `max_evidence_age_days`;
    - evidence-accountability (warning): `validation: confirmed` with no `verified_by`;
    - evidence-contradiction (error): `evidence: verified` with `validation: rejected`;
    - evidence-contradiction (warning): `evidence: unknown` with `validation: confirmed`;
    - evidence-stale (warning): `evidence_as_of` more than `max_evidence_age_days` before `today`.

    A model that uses no evidence field gets no finding (beyond an invalid manifest setting)."""
    today = resolve_today(today)
    manifest = _manifest_of(model, manifest)
    max_age, problems = max_evidence_age(manifest)
    findings = [_finding("error", "schema", f"{MANIFEST_NAME}: {p}", file=MANIFEST_NAME) for p in problems]
    for kind, ident, item in evidenced_items(model):
        if not has_evidence(item):
            continue
        where = _where(kind, ident, item)
        bad = field_problems(item)
        for problem in bad:
            findings.append(_finding("error", "schema", problem, **where))
        evidence, validation = item.get("evidence"), item.get("validation")
        if validation == "confirmed" and not confirmer_of(item):
            findings.append(_finding("warning", "evidence-accountability", "`validation: confirmed` names no `verified_by`; record who confirmed it", **where))
        if evidence == "verified" and validation == "rejected":
            findings.append(_finding("error", "evidence-contradiction", "`evidence: verified` contradicts `validation: rejected`; correct the evidence or the review outcome", **where))
        if evidence == "unknown" and validation == "confirmed":
            findings.append(_finding("warning", "evidence-contradiction", "`evidence: unknown` is `validation: confirmed`; state how the confirmed fact is known", **where))
        if is_stale(item, today, max_age):
            age = evidence_age(item, today)
            findings.append(_finding("warning", "evidence-stale", f"evidence as of {parse_iso_date(item['evidence_as_of']).isoformat()} is {age} days old, "
                                     f"older than {max_age} days (`{MAX_EVIDENCE_AGE_KEY}`); re-verify it", **where))
    return sorted(findings, key=_sort_key)


# ---------------------------------------------------------------- Gate ef


def evaluate_evidence_gate(model, manifest=None, today=None) -> dict:
    """Evidence readiness for the Implementation and Migration Plan approval gate (`ef`):

    - not_applicable: no element or relationship states an evidence field (the gate is judged as before);
    - fail: an evidenced item has `validation` rejected or expired;
    - warn: none fails, and one has `evidence: unknown`, is `inferred` and still `pending`, or is stale;
    - pass: every evidenced item is clear of those.

    Returns {status, max_evidence_age_days, today, counts, failed, warned, items}, ids sorted (elements by id, then
    relationships by label); each item {kind, id, status, reasons}."""
    today = resolve_today(today)
    max_age, _ = max_evidence_age(_manifest_of(model, manifest))
    rows = []
    for kind, ident, item in evidenced_items(model):
        if not has_evidence(item):
            continue
        evidence, validation = item.get("evidence"), item.get("validation")
        fails, warns = [], []
        if validation in GATE_FAILING_VALIDATION:
            fails.append(f"validation {validation}")
        if evidence == "unknown":
            warns.append("evidence unknown")
        if evidence == "inferred" and validation == "pending":
            warns.append("inferred, validation pending")
        if is_stale(item, today, max_age):
            warns.append(f"stale ({evidence_age(item, today)} days old)")
        status = "fail" if fails else "warn" if warns else "pass"
        rows.append({"kind": kind, "id": ident, "status": status, "reasons": fails + warns})
    counts = {"evidenced": len(rows), "elements": sum(1 for r in rows if r["kind"] == "element"),
              "relationships": sum(1 for r in rows if r["kind"] == "relationship"),
              **{s: sum(1 for r in rows if r["status"] == s) for s in ("pass", "warn", "fail")}}
    status = "not_applicable" if not rows else "fail" if counts["fail"] else "warn" if counts["warn"] else "pass"
    return {"status": status, "max_evidence_age_days": max_age, "today": today.isoformat(), "counts": counts,
            "failed": [r["id"] for r in rows if r["status"] == "fail"], "warned": [r["id"] for r in rows if r["status"] == "warn"], "items": rows}

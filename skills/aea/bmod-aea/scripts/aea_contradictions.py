#!/usr/bin/env python3
"""aea_contradictions: evidence-aware intake and contradiction detection for `ingest` (v2.7.0).

Before v2.7.0 a discovery source that disagreed with the model on a high-signal fact (an element's owner, lifecycle,
trust zone, criticality, data classification, PII flag, sunset date or TIME quadrant; a relationship's basis or access
mode) either overwrote it silently or, for a relationship already in the model, was dropped as a duplicate. This module
names those disagreements so `plan_ingest` (aea_ingest.py) can list them in the plan's `contradictions`, and
`apply_intake` can refuse to write them when asked (`ingest --strict-contradictions`).

`detect_element_contradictions` compares an existing model element with an incoming intake element; each side's value of
a field is read at the top level first, then under `attributes`, so a top-level `owner` in the model and an
`attributes.owner` in the source are compared, not ignored. `detect_relationship_contradictions` compares two
relationships that share (source, type, target, label) on `basis`, `access`, `evidence`, `evidence_as_of` and every
attribute key both carry. Either side empty, or both values equal once normalized, is no contradiction.
`summarize_contradictions` and `contradictions_markdown` report them. `provenance_problems` and `provenance_of` read the
optional intake provenance keys (`source_excerpt`, `extraction_confidence`), which are reported but never written into
the model. Stage 2.2: `confirmed_by` (who confirmed a fact, non-empty text) is an intake evidence key written into the model.

Pure and deterministic: no I/O, no clock, no import of aea_model (it re-exports every public name here).
"""

from __future__ import annotations

import datetime as dt
import json
import re

HIGH_SIGNAL_ELEMENT_FIELDS = ("owner", "lifecycle", "trust_zone", "criticality", "data_classification", "pii", "sunset_date",
                              "time_quadrant")
RELATIONSHIP_COMPARED_FIELDS = ("basis", "access", "evidence", "evidence_as_of")  # plus every attribute key both carry
INTAKE_EVIDENCE_KEYS = ("evidence", "evidence_as_of", "validation", "confirmed_by")  # written into the model (model-schema.yaml, v2.1; confirmed_by Stage 2.2)
INTAKE_RELATIONSHIP_EVIDENCE_KEYS = ("evidence", "evidence_as_of", "confirmed_by")  # what a relationship's intake writes of them
INTAKE_PROVENANCE_KEYS = ("source_excerpt", "extraction_confidence")  # reported only, never written into the model
CONTRADICTION_KINDS = ("attribute_conflict", "relationship_conflict")


def is_empty(value) -> bool:
    """None, blank text, or an empty list or mapping: a value that states nothing."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return isinstance(value, (list, dict, tuple, set)) and not value


def plain(value):
    """A value as JSON shows it: dates as YYYY-MM-DD, everything else as given."""
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    return value


def normalize(value) -> str:
    """The comparison key of a value: text stripped, case-folded and with runs of whitespace read as one space; booleans
    as `true`/`false`; whole floats as integers; dates as YYYY-MM-DD; lists and mappings as sorted JSON of their parts."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    if isinstance(value, (list, tuple, set)):
        return json.dumps(sorted(normalize(v) for v in value))
    if isinstance(value, dict):
        return json.dumps({str(k): normalize(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}, sort_keys=True)
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def effective_value(record: dict, field: str) -> tuple:
    """(value, where it was read: `field` or `attributes.field`) of a field, the top level first; (None, None) when
    neither states it."""
    if not isinstance(record, dict):
        return None, None
    if not is_empty(record.get(field)):
        return record[field], field
    attrs = record.get("attributes")
    if isinstance(attrs, dict) and not is_empty(attrs.get(field)):
        return attrs[field], f"attributes.{field}"
    return None, None


def provenance_problems(entry: dict) -> list[str]:
    """Schema problems of the optional intake provenance keys: `source_excerpt` is non-empty text; `extraction_confidence`
    is a number from 0 to 1 or non-empty text (such as `high`). Absent: none."""
    problems = []
    excerpt = entry.get("source_excerpt")
    if excerpt is not None and not (isinstance(excerpt, str) and excerpt.strip()):
        problems.append("`source_excerpt` must be non-empty text")
    confidence = entry.get("extraction_confidence")
    if confidence is not None:
        number = isinstance(confidence, (int, float)) and not isinstance(confidence, bool)
        if number and not 0 <= confidence <= 1:
            problems.append(f"`extraction_confidence` is {confidence!r}; give a number from 0 to 1 or text such as high, medium or low")
        elif not number and not (isinstance(confidence, str) and confidence.strip()):
            problems.append("`extraction_confidence` must be a number from 0 to 1 or non-empty text")
    return problems


def provenance_of(entry: dict) -> dict:
    """{incoming_excerpt?, extraction_confidence?}: the provenance an intake entry carries, for reports; {} when none."""
    out = {}
    if isinstance(entry, dict):
        if not is_empty(entry.get("source_excerpt")):
            out["incoming_excerpt"] = entry["source_excerpt"].strip()
        if not is_empty(entry.get("extraction_confidence")):
            out["extraction_confidence"] = entry["extraction_confidence"]
    return out


def detect_element_contradictions(existing: dict, incoming: dict, *, source_label: str = "") -> list[dict]:
    """An `attribute_conflict` for each HIGH_SIGNAL_ELEMENT_FIELDS key both elements state (top level or `attributes`)
    with values that differ once normalized; [] when they agree or either side is silent. Sorted by field."""
    if not isinstance(existing, dict) or not isinstance(incoming, dict):
        return []
    incoming_source = incoming.get("source") if not is_empty(incoming.get("source")) else (source_label or None)
    extra = provenance_of(incoming)
    found = []
    for field in sorted(HIGH_SIGNAL_ELEMENT_FIELDS):
        old, old_at = effective_value(existing, field)
        new, new_at = effective_value(incoming, field)
        if old_at is None or new_at is None or normalize(old) == normalize(new):
            continue
        found.append({"kind": "attribute_conflict", "element_id": existing.get("id") or incoming.get("id"),
                      "element_name": existing.get("name") or incoming.get("name"), "field": field,
                      "existing_value": plain(old), "incoming_value": plain(new), "existing_field": old_at, "incoming_field": new_at,
                      "existing_source": existing.get("source"), "incoming_source": incoming_source, **extra})
    return found


def detect_relationship_contradictions(existing_rel: dict, incoming_rel: dict, *, source_label: str = "") -> list[dict]:
    """A `relationship_conflict` for each of RELATIONSHIP_COMPARED_FIELDS and each attribute key both relationships state
    with values that differ once normalized; [] when the relationships are not the same (source, type, target, label),
    agree, or either side is silent. Sorted by field."""
    if not isinstance(existing_rel, dict) or not isinstance(incoming_rel, dict):
        return []
    signature = [(r.get("source"), r.get("type"), r.get("target"), r.get("label") or None) for r in (existing_rel, incoming_rel)]
    if signature[0] != signature[1]:
        return []
    pairs = [(f, existing_rel.get(f), incoming_rel.get(f)) for f in RELATIONSHIP_COMPARED_FIELDS]
    old_attrs, new_attrs = (r.get("attributes") if isinstance(r.get("attributes"), dict) else {} for r in (existing_rel, incoming_rel))
    pairs += [(f"attributes.{k}", old_attrs[k], new_attrs[k]) for k in sorted(set(old_attrs) & set(new_attrs), key=str)]
    extra = provenance_of(incoming_rel)
    found = []
    for field, old, new in sorted(pairs, key=lambda p: p[0]):
        if is_empty(old) or is_empty(new) or normalize(old) == normalize(new):
            continue
        found.append({"kind": "relationship_conflict", "source": existing_rel.get("source"), "type": existing_rel.get("type"),
                      "target": existing_rel.get("target"), "label": existing_rel.get("label") or None, "field": field,
                      "existing_value": plain(old), "incoming_value": plain(new), "incoming_source": source_label or None, **extra})
    return found


def contradiction_key(item: dict) -> tuple:
    """The deterministic sort key of a contradiction record: kind, then element id or relationship ends, then field."""
    if item.get("kind") == "relationship_conflict":
        subject = (str(item.get("source") or ""), str(item.get("type") or ""), str(item.get("target") or ""), str(item.get("label") or ""))
    else:
        subject = (str(item.get("element_id") or ""), "", "", "")
    return (str(item.get("kind") or ""), *subject, str(item.get("field") or ""), normalize(item.get("incoming_value")))


def sort_contradictions(contradictions) -> list[dict]:
    """Contradiction records in `contradiction_key` order, repeats dropped."""
    out, held = [], set()
    for item in sorted(contradictions or [], key=contradiction_key):
        key = json.dumps(plain(item), sort_keys=True, default=str)
        if key not in held:
            held.add(key)
            out.append(item)
    return out


def contradiction_subject(item: dict) -> str:
    """`element-id` or `source -[type:label]-> target`: what a contradiction is about, as one line of text."""
    if item.get("kind") == "relationship_conflict":
        label = f":{item['label']}" if item.get("label") else ""
        return f"{item.get('source')} -[{item.get('type')}{label}]-> {item.get('target')}"
    return str(item.get("element_id"))


def summarize_contradictions(contradictions) -> dict:
    """{count, by_kind: {kind: n} (every kind, sorted), items: the sorted records}: for JSON and Markdown output."""
    items = sort_contradictions(contradictions)
    by_kind = {kind: sum(1 for c in items if c.get("kind") == kind) for kind in sorted(CONTRADICTION_KINDS)}
    return {"count": len(items), "by_kind": by_kind, "items": items}


def contradictions_markdown(contradictions) -> str:
    """A Markdown table of the contradictions, or one line saying there are none."""
    items = sort_contradictions(contradictions)
    if not items:
        return "No contradictions with the model.\n"

    def cell(value) -> str:
        text = "" if value is None else json.dumps(value, default=str) if not isinstance(value, str) else value
        return text.replace("|", "\\|").replace("\n", " ")

    lines = [f"## Contradictions ({len(items)})", "", "| Kind | Subject | Field | Model | Source | Incoming source |",
             "|---|---|---|---|---|---|"]
    lines += [f"| {cell(c.get('kind'))} | {cell(contradiction_subject(c))} | {cell(c.get('field'))} | {cell(c.get('existing_value'))} "
              f"| {cell(c.get('incoming_value'))} | {cell(c.get('incoming_source'))} |" for c in items]
    return "\n".join(lines) + "\n"

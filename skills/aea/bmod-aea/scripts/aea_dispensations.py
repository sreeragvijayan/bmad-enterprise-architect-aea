#!/usr/bin/env python3
"""aea_dispensations: time-bound local `dispensations:` in manifest.yaml, and the provenance and dispensation records
`check`, `pr-check` (JSON and SARIF 2.1.0) and `publish` surface (v3.1).

A local dispensation lets a repository accept one named finding on one named subject until a date, with an owner and
a rationale on record:

    dispensations:
      - id: DISP-001                 # required: unique label, such as DISP-001
        rule: include-ref-eliminated # required: the finding code it dispenses
        target: cap-kyc              # required: the element (or ADR) id the finding is about
        owner: CTO                   # required: who answers for it
        expires: "2027-06-30"        # required: ISO YYYY-MM-DD; the dispensation covers through this day
        rationale: "Migration scheduled in Q2 work package."   # required

Each error or warning finding whose `rule` and subject (its `element` or its `adr`) match a dispensation that has not
expired is kept, but dispensed: its severity becomes `info`, `dispensed_from` keeps the original severity and
`dispensation` carries {id, owner, expires, rationale}. It no longer fails `check` or `pr-check`, and SARIF reports it
at its original level with an accepted `suppressions` entry. Structural findings (`schema`, the include integrity
codes and the dispensation codes themselves) are never dispensable.

The dispensations raise findings of their own, at `manifest.yaml`: `local-dispensation-expired` (warning: the finding
is enforced again; renew or remove it), `local-dispensation-expiring` (warning: one that dispensed something expires
within EXPIRING_DAYS) and `local-dispensation-unused` (warning: an active dispensation that matched nothing). A
manifest with no `dispensations:` and no baseline-contract include leaves every finding exactly as it was.

Findings about an element read from a v3.1 baseline-contract include also carry its `origin` ({include, source,
ref?, file, via?}), so a SARIF consumer sees which baseline an annotation comes from.

`core` is the aea_model namespace, bound once by `bind`; this module never imports aea_model. aea_model resolves the
manifest list with `resolve_dispensations` while indexing and aea_checks calls `apply_dispensations` once every check
has run; `summary`, `sarif_run_properties`, `governance_tables` and `report_lines` serve the outputs.
"""

from __future__ import annotations

import datetime as dt
import re

core = None  # the aea_model namespace, set by bind()

DISPENSATION_KEYS = ("id", "rule", "target", "owner", "expires", "rationale")
ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:[-_.][A-Za-z0-9]+)*$")
RULE_PATTERN = re.compile(r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EXPIRING_DAYS = 30  # an active dispensation expiring within this many days is flagged `local-dispensation-expiring`
DISPENSABLE_SEVERITIES = ("error", "warning")
NON_DISPENSABLE = frozenset({  # structural integrity: a model that breaks these cannot be judged at all
    "schema", "include-cycle", "include-id-conflict", "include-missing", "include-not-synced", "include-ref-unpinned",
    "include-scope", "include-source-unsupported", "include-sync-conflict", "include-sync-failed"})
NON_DISPENSABLE_PREFIXES = ("dispensation-", "local-dispensation-")
STATES = ("active", "expiring", "expired")
EXPIRED, EXPIRING, UNUSED = "local-dispensation-expired", "local-dispensation-expiring", "local-dispensation-unused"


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


# ---------------------------------------------------------------- small pure helpers


def parse_date(value) -> dt.date | None:
    """A real calendar date from `YYYY-MM-DD` text (or the date YAML already parsed it to); None otherwise."""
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
    """`today` as a date: a date, a datetime, ISO date text, or None for the system date."""
    if today is None:
        return dt.date.today()
    if isinstance(today, dt.datetime):
        return today.date()
    parsed = parse_date(today)
    if parsed is None:
        raise ValueError(f"today {today!r} is not a YYYY-MM-DD date")
    return parsed


def dispensable(rule) -> bool:
    """Whether a finding code may be dispensed: never `schema`, an include integrity code or a dispensation code."""
    return isinstance(rule, str) and rule not in NON_DISPENSABLE and not rule.startswith(NON_DISPENSABLE_PREFIXES)


def state_of(dispensation: dict, today: dt.date, horizon_days: int = EXPIRING_DAYS) -> str:
    """`expired` after its `expires` day, `expiring` within `horizon_days` of it, `active` otherwise."""
    expires = dt.date.fromisoformat(dispensation["expires"])
    if today > expires:
        return "expired"
    return "expiring" if (expires - today).days <= horizon_days else "active"


def manifest_file() -> str:
    return getattr(core, "MANIFEST_FILE", "manifest.yaml") if core is not None else "manifest.yaml"


def make_finding(severity: str, rule: str, message: str, **where) -> dict:
    if core is not None and hasattr(core, "finding"):
        return core.finding(severity, rule, message, **where)
    return {"severity": severity, "rule": rule, "message": message, **{k: v for k, v in where.items() if v is not None}}


# ---------------------------------------------------------------- the manifest list


def entry_problems(entry: dict) -> list[str]:
    """What is wrong with one `dispensations` entry (empty when it is valid)."""
    problems = [f"`{k}` is not a dispensation key; use {', '.join(DISPENSATION_KEYS)}" for k in entry if k not in DISPENSATION_KEYS]
    did, rule, target = entry.get("id"), entry.get("rule"), entry.get("target")
    if not (isinstance(did, str) and ID_PATTERN.match(did)):
        problems.append(f"`id` {did!r} is required: a label such as DISP-001")
    if not (isinstance(rule, str) and RULE_PATTERN.match(rule)):
        problems.append(f"`rule` {rule!r} is required: the finding code it dispenses, such as include-ref-eliminated")
    elif not dispensable(rule):
        problems.append(f"`rule` {rule!r} is a structural check and cannot be dispensed; fix the model instead")
    if not (isinstance(target, str) and target.strip()):
        problems.append(f"`target` {target!r} is required: the id of the element or ADR the finding is about")
    for key in ("owner", "rationale"):
        if not (isinstance(entry.get(key), str) and entry[key].strip()):
            problems.append(f"`{key}` is required and must be non-empty text")
    if parse_date(entry.get("expires")) is None:
        problems.append(f"`expires` {entry.get('expires')!r} is required: a real date as quoted ISO text, such as \"2027-06-30\"")
    return problems


def resolve_dispensations(raw, findings: list, file: str | None = None) -> list[dict]:
    """manifest.yaml `dispensations:` as a list of {id, rule, target, owner, expires (ISO text), rationale}, sorted by id.
    A malformed entry, or an id used twice, is a `schema` error and is not applied."""
    file = file or manifest_file()
    if not isinstance(raw, list):
        findings.append(make_finding("error", "schema", "`dispensations` must be a list of {" + ", ".join(DISPENSATION_KEYS) + "}", file=file))
        return []
    resolved, seen = [], set()
    for i, entry in enumerate(raw):
        if not isinstance(entry, dict):
            findings.append(make_finding("error", "schema", f"dispensations[{i}] must be a mapping of {', '.join(DISPENSATION_KEYS)}", file=file))
            continue
        problems = entry_problems(entry)
        if not problems and entry["id"] in seen:
            problems.append(f"dispensation id {entry['id']!r} is listed twice")
        if problems:
            findings.append(make_finding("error", "schema", f"dispensations[{i}]: " + "; ".join(problems), file=file))
            continue
        seen.add(entry["id"])
        resolved.append({"id": entry["id"], "rule": entry["rule"], "target": entry["target"].strip(), "owner": entry["owner"].strip(),
                         "expires": parse_date(entry["expires"]).isoformat(), "rationale": entry["rationale"].strip()})
    return sorted(resolved, key=lambda d: d["id"])


# ---------------------------------------------------------------- applying them


def dispensations_of(model) -> list[dict]:
    return list(getattr(model, "dispensations", None) or [])


def contract_includes(model) -> list[dict]:
    return [inc for inc in getattr(model, "includes", None) or [] if inc.get("contract")]


def annotate_origins(model, findings: list) -> None:
    """Adds `origin` to each finding about an element read from a baseline-contract include (and not yet carrying one)."""
    if not contract_includes(model):
        return
    elements = getattr(model, "elements", None) or {}
    for f in findings:
        element = elements.get(f.get("element")) if isinstance(f.get("element"), str) else None
        origin = element.get("_origin") if isinstance(element, dict) else None
        if isinstance(origin, dict) and "origin" not in f:
            f["origin"] = dict(origin)


def is_dispensed(item: dict) -> bool:
    return isinstance(item.get("dispensation"), dict)


def matches(dispensation: dict, item: dict) -> bool:
    """Same finding code, and the target is the finding's `element` or its `adr`."""
    return item.get("rule") == dispensation["rule"] and dispensation["target"] in (item.get("element"), item.get("adr"))


def apply_dispensations(model, findings: list, today=None, horizon_days: int = EXPIRING_DAYS, report: bool = True) -> list[dict]:
    """Dispenses, in place, each error or warning in `findings` that a live local dispensation matches, adds the
    dispensations' own findings (unless `report` is False, as at load time, before the checks have run), and stamps
    `origin` on findings about baseline elements. Safe to call twice on one list: a dispensed finding is left as it is,
    and a dispensation's finding is never added twice. Returns the dispensations' findings added by this call."""
    annotate_origins(model, findings)
    entries = dispensations_of(model)
    if not entries:
        return []
    today = resolve_today(today)
    states = {d["id"]: state_of(d, today, horizon_days) for d in entries}
    for f in findings:
        if is_dispensed(f) or f.get("severity") not in DISPENSABLE_SEVERITIES or not dispensable(f.get("rule")):
            continue
        cover = next((d for d in entries if states[d["id"]] != "expired" and matches(d, f)), None)
        if cover is not None:
            f["dispensed_from"] = f["severity"]
            f["severity"] = "info"
            f["dispensation"] = {k: cover[k] for k in ("id", "owner", "expires", "rationale")}
    if not report:
        return []
    present = {(f.get("rule"), f.get("dispensation_id")) for f in findings if f.get("dispensation_id")}
    added = []
    for d in entries:
        dispensed = sum(1 for f in findings if is_dispensed(f) and f["dispensation"]["id"] == d["id"])
        rule, severity, message = None, "warning", ""
        if states[d["id"]] == "expired":
            enforced = sum(1 for f in findings if not is_dispensed(f) and matches(d, f))
            rule = EXPIRED
            message = (f"local dispensation {d['id']} ({d['rule']} on `{d['target']}`, owner {d['owner']}) expired on {d['expires']}; "
                       + (f"{enforced} finding(s) it covered are enforced again; " if enforced else "")
                       + "renew it with a new `expires` or remove it")
        elif dispensed == 0:
            rule = UNUSED
            known = d["target"] in (getattr(model, "elements", None) or {}) or any(a.get("id") == d["target"] for a in getattr(model, "adrs", None) or [])
            message = (f"local dispensation {d['id']} matches no {d['rule']} finding on `{d['target']}`"
                       + ("" if known else f" (no element or ADR `{d['target']}` is in the model)") + "; remove it if it is no longer needed")
        elif states[d["id"]] == "expiring":
            rule = EXPIRING
            message = (f"local dispensation {d['id']} ({d['rule']} on `{d['target']}`, owner {d['owner']}) expires on {d['expires']}; "
                       f"{dispensed} finding(s) will be enforced again after that; resolve them or renew it")
        if rule and (rule, d["id"]) not in present:
            item = make_finding(severity, rule, message, file=manifest_file(), dispensation_id=d["id"], target=d["target"], owner=d["owner"],
                                expires=d["expires"])
            findings.append(item)
            added.append(item)
            present.add((rule, d["id"]))
    return added


# ---------------------------------------------------------------- what the outputs show


def summary(model, findings, today=None, horizon_days: int = EXPIRING_DAYS) -> list[dict] | None:
    """One row per local dispensation, sorted by id: {id, rule, target, owner, expires, rationale, state, dispensed}
    (`dispensed` counts the findings it dispenses in `findings`); None when the manifest lists none."""
    entries = dispensations_of(model)
    if not entries:
        return None
    today = resolve_today(today)
    found = [f for f in findings or [] if isinstance(f, dict)]
    return [{**d, "state": state_of(d, today, horizon_days),
             "dispensed": sum(1 for f in found if is_dispensed(f) and f["dispensation"]["id"] == d["id"])} for d in entries]


def dispensed_findings(findings) -> list[dict]:
    return [f for f in findings or [] if isinstance(f, dict) and is_dispensed(f)]


def baselines(model) -> list[dict] | None:
    """The baseline-contract includes for a result or SARIF run: {id, source, ref?, subdir?, resolved_sha?, scope?, mode,
    via?}, in resolution order; None when there are none."""
    rows = []
    for inc in contract_includes(model):
        row = {"id": inc["alias"]}
        fields = core.aea_includes.contract_fields(inc) if core is not None and hasattr(core, "aea_includes") else {}
        row.update(fields)
        if inc.get("via"):
            row["via"] = inc["via"]
        rows.append(row)
    return rows or None


def sarif_run_properties(model, findings, today=None) -> dict | None:
    """The SARIF run `properties` bag: `baselines` (contract includes) and `dispensations` (local dispensations with
    their state), each only when present; None when neither is, so the log is unchanged."""
    props = {}
    if baselines(model):
        props["baselines"] = baselines(model)
    rows = summary(model, findings, today)
    if rows:
        props["dispensations"] = rows
    return props or None


def governance_tables(model, findings, today=None) -> list[tuple[str, str, list[str], list[list[str]]]]:
    """(heading, intro, header, rows) tables for the Governance and Change Log pack: the upstream baselines the model
    reads and the local dispensations; empty when it has neither."""
    tables = []
    rows = baselines(model)
    if rows:
        tables.append(("Upstream baselines", "Read-only architecture baselines this repository includes, with the revision each was read at. "
                       "Their elements may be referenced here but never redefined.",
                       ["Baseline", "Source", "Ref", "Commit", "Scope", "Via"],
                       [[f"`{r['id']}`", str(r.get("source", "")), str(r.get("ref", "")), str(r.get("resolved_sha", ""))[:12],
                         ", ".join(r.get("scope") or []) or "all layers", f"`{r['via']}`" if r.get("via") else ""] for r in rows]))
    entries = summary(model, findings, today)
    if entries:
        tables.append(("Local finding dispensations", "Findings this repository accepts for a time, from `dispensations:` in manifest.yaml. "
                       "A dispensed finding stays on record at `info`; once its dispensation expires it is enforced again.",
                       ["Dispensation", "Rule", "Target", "Owner", "Expires", "State", "Dispensed", "Rationale"],
                       [[d["id"], d["rule"], f"`{d['target']}`", d["owner"], d["expires"], d["state"], str(d["dispensed"]), d["rationale"]]
                        for d in entries]))
    return tables


def report_lines(result: dict) -> list[str]:
    """Markdown for `check --report`: the local dispensations and what they dispense; empty when there are none."""
    rows = result.get("dispensations") or []
    if not rows:
        return []
    lines = ["## Local dispensations", "", "| Dispensation | Rule | Target | Owner | Expires | State | Dispensed |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {d['id']} | {d['rule']} | `{d['target']}` | {d['owner']} | {d['expires']} | {d['state']} | {d['dispensed']} |" for d in rows]
    return lines + [""]

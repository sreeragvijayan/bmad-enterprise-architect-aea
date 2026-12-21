#!/usr/bin/env python3
"""aea_decision: risk-tiered decision review packs for the aea architecture model (v2.3).

`synthesize_decision(model, target_ids, ...)`, behind `aea_model.py decision-pack`, brings together what is already in
the model about a proposed change and sorts it into one review pack with a risk tier and a review route:

- the multi-hop impact of the change (aea_impact.analyze_impact): what it reaches, the trust zones it crosses, and the
  personal or confidential data it touches;
- the ADRs that govern what it reaches (aea_adr): their status, any Principle or Constraint they depart from, the state
  of the dispensation they rely on (active, expiring within the horizon, expired, closed or missing), and whether they
  are due for review (a passed `review_date`, or, with a baseline snapshot, a material change to what they govern);
- the application portfolio view: each impacted application's TIME disposition (Tolerate, Invest, Migrate, Eliminate),
  as aea_model.time_disposition derives it, and any element whose optional `sunset` date has passed or falls within the
  horizon.

Each finding is a signal from DECISION_SIGNALS (DEC-1 to DEC-12) worth a fixed number of points; a signal counts once,
however many elements raise it. `decision_signals` raises them, for this pack and for aea_preflight alike. The score
sets the tier (TIER_THRESHOLDS), TIER_FLOORS hold some signals at `high` or above, and the tier picks the review route
(REVIEW_ROUTES). Nothing is new or required in the model: `time_disposition`
and `sunset` are optional, and `sunset` counts here only when it is a `YYYY-MM-DD` date. `validate_decision_fields` gives
`check` its three warnings (`sunset-date`, `sunset-passed`, `time-sunset-mismatch`), none unless a `sunset` date or a
stated `time_disposition` is present.

Since v2.6 the pack also carries `assessment` (`assess_completeness`): how completely the model lets the change be
assessed, kept apart from the score, which it never changes. Unknown targets or impact, unverified evidence, or a whole
trust zone or data classification dimension undeclared in scope make it `discovery_required`; a field missing where
others in scope declare it, or (once the model records evidence at all) stale, assumed or missing evidence, make it
`assessment_incomplete`; otherwise it is `complete`. Unless complete, the review route is marked provisional, so an
unannotated model never reads as a clean self-attest. Python reports these facts; judging confidence stays with people.

Every function is pure: it reads what it is given and returns new, sorted data (natural order, so ADR2 before ADR10),
never printing, exiting, writing or changing its input. `core` is the aea_model namespace, bound once by `bind`, so this
module never imports aea_model; it reaches its siblings aea_impact and aea_adr through it. Unbound, it works on a plain
mapping ({elements, relationships, processes, adrs}) and reads only a stated `time_disposition`. Standard library only.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import re
import sys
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
    """Hands this module the aea_model helpers it uses: its globals() (read live) or any namespace object."""
    global core
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace


def _sibling(name: str):
    """A sibling module (aea_impact or aea_adr): from the bound namespace, else already loaded, else loaded from beside
    this file under its own name, as aea_model loads it."""
    if core is not None:
        module = getattr(core, name, None)
        if module is not None:
            return module
    path = str(Path(__file__).resolve().parent / f"{name}.py")
    if name in sys.modules and getattr(sys.modules[name], "__file__", None) == path:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- the rules

RISK_TIERS = ("critical", "high", "moderate", "low")  # worst first
REVIEW_ROUTES = {"critical": "full-board", "high": "board", "moderate": "design-authority", "low": "self-attest"}
TIER_THRESHOLDS = (("critical", 8), ("high", 5), ("moderate", 2), ("low", 0))  # the first whose minimum the score meets
DEFAULT_HORIZON_DAYS = 90
DECISION_FORMATS = ("json", "md")
DECISION_SIGNALS = (  # (rule, points, what raises it), applied in this order
    ("DEC-1", 4, "an active ADR departs from a Principle or Constraint without a live dispensation"),
    ("DEC-2", 3, "a dispensation an ADR relies on is expired or closed"),
    ("DEC-3", 1, "a dispensation an ADR relies on expires within the horizon"),
    ("DEC-4", 3, "the change crosses between declared trust zones"),
    ("DEC-5", 3, "the change reaches personal data, or data classified confidential or restricted"),
    ("DEC-6", 2, "an accepted or reaffirmed ADR the change touches is due for review"),
    ("DEC-7", 2, "an impacted application's TIME disposition is Migrate or Eliminate"),
    ("DEC-8", 3, "an impacted element's sunset date has passed but it is not `gap: eliminated`"),
    ("DEC-9", 1, "an impacted element's sunset date falls within the horizon"),
    ("DEC-10", 2, "breadth: 10 or more direct and indirect elements (1 point from 4)"),
    ("DEC-11", 2, "an impacted element states `criticality` high or critical"),
    ("DEC-12", 1, "the analysis met unknown or unverified impact"),
)
SIGNAL_POINTS = {rule: points for rule, points, _ in DECISION_SIGNALS}
SIGNAL_BASIS = {rule: basis for rule, _, basis in DECISION_SIGNALS}
TIER_FLOORS = ((("DEC-1",), "high"), (("DEC-4", "DEC-5"), "high"))  # every listed signal raised: at least this tier
BLOCKING_SIGNALS = ("DEC-1", "DEC-2", "DEC-8")  # the review checklist marks these `fail`, the other raised signals `warn`
CHECKLIST_ITEMS = (
    ("DEC-1", "Every departure from a Principle or Constraint is covered by a live dispensation"),
    ("DEC-2", "No dispensation relied on has expired or been closed"),
    ("DEC-3", "No dispensation relied on runs out within the horizon"),
    ("DEC-4", "The change stays within one trust zone"),
    ("DEC-5", "The change touches no personal, confidential or restricted data"),
    ("DEC-6", "No governing ADR is due for review"),
    ("DEC-7", "No impacted application is being migrated or eliminated"),
    ("DEC-8", "No impacted element is past its sunset date"),
    ("DEC-9", "No impacted element reaches its sunset date within the horizon"),
    ("DEC-10", "The change reaches fewer than 4 elements directly or indirectly"),
    ("DEC-11", "No impacted element is marked high or critical"),
    ("DEC-12", "Every impact path is known and verified"),
)
CRITICAL_WORDS = {"high", "critical"}
LEAVING_DISPOSITIONS = ("Migrate", "Eliminate")
SUNSET_KEY = "sunset"
TIME_KEY = "time_disposition"
_TIME_WORDS = {"t": "Tolerate", "tolerate": "Tolerate", "i": "Invest", "invest": "Invest",  # unbound fallback only
               "m": "Migrate", "migrate": "Migrate", "e": "Eliminate", "eliminate": "Eliminate"}
_DATE_LIKE = re.compile(r"^\s*\d{4}-\d{1,2}-\d{1,2}\s*$")

# ---- v2.6 assessment integrity: deterministic evidence completeness, kept apart from the risk score
ASSESSMENT_STATUSES = ("discovery_required", "assessment_incomplete", "complete")  # worst first
ASSESSMENT_EFFECTS = ("discovery_required", "assessment_incomplete", "advisory")  # what a reason does to the status
ASSESSMENT_REASONS = (  # (code, effect, what raises it), in report order
    ("unknown-target", "discovery_required", "a target id is not in the model"),
    ("dangling-impact", "discovery_required", "a relationship on the way ends at an element the model does not hold"),
    ("unverified-evidence", "discovery_required", "the element, or a relationship on its path, says `evidence: unknown`"),
    ("no-trust-zone-in-scope", "discovery_required", "no zone-bearing element in scope declares a `trust_zone`"),
    ("no-data-classification-in-scope", "discovery_required", "no data element in scope declares `data_classification` or `pii`"),
    ("missing-trust-zone", "assessment_incomplete", "a zone-bearing element declares no `trust_zone` where others in scope do"),
    ("missing-data-classification", "assessment_incomplete", "a data element declares neither `data_classification` nor `pii` where others in scope do"),
    ("stale-evidence", "assessment_incomplete", "evidence on the element or its path is older than `max_evidence_age_days`"),
    ("assumed-evidence", "assessment_incomplete", "evidence on the element or its path is only assumed"),
    ("missing-evidence", "assessment_incomplete", "the element, or a relationship on its path, states no `evidence`"),
    ("missing-criticality", "advisory", "a zone-bearing element states no `criticality`"),
    ("inferred-evidence", "advisory", "evidence on the element or its path is inferred, not verified"),
)
REASON_EFFECT = {code: effect for code, effect, _ in ASSESSMENT_REASONS}
REASON_BASIS = {code: basis for code, _, basis in ASSESSMENT_REASONS}
EVIDENCE_GATED_REASONS = ("stale-evidence", "assumed-evidence", "missing-evidence")  # advisory unless the model records evidence
_FLAG_REASONS = {"unknown": "unverified-evidence", "stale": "stale-evidence", "assumed": "assumed-evidence",
                 "missing": "missing-evidence", "inferred": "inferred-evidence"}
_EVIDENCE_COUNT_KEYS = ("verified", "inferred", "assumed", "missing", "unknown", "stale")


# ---------------------------------------------------------------- helpers


def _natural(value) -> tuple:
    return _sibling("aea_impact").natural_key(value)


def _finding(severity: str, rule: str, message: str, **where) -> dict:
    if core is not None and hasattr(core, "finding"):
        return core.finding(severity, rule, message, **where)
    item = {"severity": severity, "rule": rule, "message": message}
    item.update({k: v for k, v in where.items() if v is not None})
    return item


def _today(today) -> dt.date:
    return _sibling("aea_adr").resolve_today(today)


def _sunset_date(element: dict) -> dt.date | None:
    """The element's `sunset` as a date (top level or under `attributes`); None when absent or not a date."""
    return _sibling("aea_adr").parse_iso_date(_sibling("aea_impact").element_property(element, SUNSET_KEY))


def _sunset_state(date: dt.date, today: dt.date, horizon_days: int) -> str:
    if date < today:
        return "past"
    return "within-horizon" if date <= today + dt.timedelta(days=horizon_days) else "future"


def _stated_time(element: dict) -> str | None:
    """The disposition a stated `time_disposition` names; None when absent or not recognized."""
    value = _sibling("aea_impact").element_property(element, TIME_KEY)
    words = getattr(core, "TIME_OVERRIDE_WORDS", None) if core is not None else None
    return (words or _TIME_WORDS).get(str(value).strip().lower()) if isinstance(value, str) else None


def _bad_horizon(horizon_days) -> bool:
    return isinstance(horizon_days, bool) or not isinstance(horizon_days, int) or horizon_days < 0


# ---------------------------------------------------------------- portfolio: TIME and sunset


def time_flags(model, pack, ids) -> list[dict]:
    """The TIME disposition of each application among `ids`: {id, name, disposition, rule, basis, stated}, naturally
    sorted. Bound to aea_model with a loaded model and a rule pack, the rows come from its `time_disposition` (TIME-1 to
    TIME-7); otherwise only a stated `time_disposition` is read, from any element."""
    wanted = set(ids)
    if core is not None and pack is not None and not isinstance(model, dict) and hasattr(core, "time_disposition"):
        rows = [{"id": r["id"], "name": r["name"], "disposition": r["disposition"], "rule": r["rule"], "basis": r["basis"],
                 "stated": r["rule"] == "TIME-1"} for r in core.time_disposition(model, pack) if r["id"] in wanted]
    else:
        elements = _sibling("aea_adr").elements_of(model)
        rows = []
        for eid in wanted & set(elements):
            disposition = _stated_time(elements[eid])
            if disposition:
                rows.append({"id": eid, "name": elements[eid].get("name"), "disposition": disposition, "rule": "TIME-1",
                             "basis": f"stated `{TIME_KEY}`", "stated": True})
    return sorted(rows, key=lambda r: _natural(r["id"]))


def sunset_flags(elements: dict, ids, today, horizon_days: int = DEFAULT_HORIZON_DAYS) -> list[dict]:
    """Each element among `ids` with a `sunset` date: {id, name, sunset, state: past | within-horizon | future, gap},
    naturally sorted. A `sunset` that is not a date (a lifecycle word, say) is left out."""
    today = _today(today)
    rows = []
    for eid in set(ids) & set(elements):
        date = _sunset_date(elements[eid])
        if date is not None:
            rows.append({"id": eid, "name": elements[eid].get("name"), "sunset": date.isoformat(),
                         "state": _sunset_state(date, today, horizon_days), "gap": elements[eid].get("gap")})
    return sorted(rows, key=lambda r: _natural(r["id"]))


# ---------------------------------------------------------------- governance: ADRs and dispensations


def _dispensation_view(elements: dict, label, today: dt.date, horizon_days: int) -> dict | None:
    """{label, state: active | expiring | requested | expired | closed | missing, expires, cited} for an ADR's
    `dispensation` (aea_adr.dispensation_status: a requested, unratified waiver is never cover)."""
    adr = _sibling("aea_adr")
    if not (isinstance(label, str) and label.strip()):
        return None
    cited = sorted(adr.dispensations_cited(elements, label), key=_natural)
    statuses = {cid: adr.dispensation_status(elements[cid], today) for cid in cited}
    states = [(cid, statuses[cid]["state"], statuses[cid]["expires"]) for cid in cited]
    if not states:
        return {"label": label, "state": "missing", "expires": None, "cited": []}
    order = {"active": 0, "requested": 1, "expired": 2, "closed": 3}
    _, state, expires = min(states, key=lambda s: (order[s[1]], _natural(s[0])))
    if state == "active" and expires is not None and expires <= today + dt.timedelta(days=horizon_days):
        state = "expiring"
    return {"label": label, "state": state, "expires": expires.isoformat() if expires else None, "cited": cited}


def governance_view(model, adr_ids, today=None, baseline=None, horizon_days: int = DEFAULT_HORIZON_DAYS) -> dict:
    """The ADRs named by `adr_ids`, each with {id, title, status, governs, conflicts_with, dispensation, review_required,
    departs_without_cover}, and the `adr-review-required` findings (aea_adr.flag_adrs_for_review) for those ADRs: a passed
    `review_date`, or, with a `baseline` snapshot, a material change to what they govern. Naturally sorted by ADR id."""
    adr = _sibling("aea_adr")
    today = _today(today)
    wanted = set(adr_ids)
    elements = adr.elements_of(model)
    review = [f for f in adr.flag_adrs_for_review(model, baseline, today) if f.get("adr_id") in wanted]
    due = {f.get("adr_id") for f in review}
    rows, seen = [], set()
    for record in adr.adrs_of(model):
        aid = record.get("id") if isinstance(record, dict) else None
        if aid not in wanted or aid in seen:
            continue
        seen.add(aid)
        conflicts = sorted(adr.as_ids(record.get("conflicts_with")) or [], key=_natural)
        dispensation = _dispensation_view(elements, record.get("dispensation"), today, horizon_days)
        covered = dispensation is not None and dispensation["state"] in adr.DISPENSATION_COVER_STATES
        rows.append({"id": aid, "title": record.get("title"), "status": record.get("status"),
                     "governs": sorted(adr.as_ids(record.get("governs")) or [], key=_natural), "conflicts_with": conflicts,
                     "dispensation": dispensation, "review_required": aid in due,
                     "departs_without_cover": bool(conflicts) and record.get("status") in adr.ADR_ACTIVE_STATUSES and not covered})
    rows.sort(key=lambda r: _natural(r["id"]))
    return {"adrs": rows, "review_required": sorted(review, key=lambda f: (_natural(f.get("adr_id")), f["message"]))}


# ---------------------------------------------------------------- scoring


def score_risk(signals: list[dict]) -> dict:
    """{tier, score, route, floor_applied, signals} for raised signals ({rule, points, ...}). The score is the sum of
    points; the tier is the first of TIER_THRESHOLDS the score meets, raised to a TIER_FLOORS tier when all of its
    signals are present."""
    signals = sorted((dict(s) for s in signals), key=lambda s: _natural(s["rule"]))
    score = sum(int(s.get("points", 0)) for s in signals)
    tier = next(name for name, minimum in TIER_THRESHOLDS if score >= minimum)
    raised = {s["rule"] for s in signals}
    floor_applied = None
    for rules, floor in TIER_FLOORS:
        if set(rules) <= raised and RISK_TIERS.index(floor) < RISK_TIERS.index(tier):
            tier, floor_applied = floor, "+".join(rules)
    return {"tier": tier, "score": score, "route": REVIEW_ROUTES[tier], "floor_applied": floor_applied, "signals": signals}


def _signal(rule: str, element_ids=(), adr_ids=(), points: int | None = None) -> dict:
    return {"rule": rule, "points": SIGNAL_POINTS[rule] if points is None else points, "basis": SIGNAL_BASIS[rule],
            "element_ids": sorted(set(element_ids), key=_natural), "adr_ids": sorted(set(adr_ids), key=_natural)}


def _checklist(signals: list[dict]) -> list[dict]:
    raised = {s["rule"] for s in signals}
    return [{"rule": rule, "item": item,
             "status": ("fail" if rule in BLOCKING_SIGNALS else "warn") if rule in raised else "pass"}
            for rule, item in CHECKLIST_ITEMS]


# ---------------------------------------------------------------- the pack


def synthesize_decision(model, target_ids, *, max_depth=None, direction="both", pack=None, today=None,
                        horizon_days: int = DEFAULT_HORIZON_DAYS, baseline=None) -> dict:
    """The decision review pack for changing `target_ids`, as described in the module docstring: {ok, as_of, horizon_days,
    targets, unknown_targets, risk, impact, governance, portfolio, review_pack, findings}; or {ok: False, error} for a
    bad `max_depth`, `direction`, `horizon_days` or `today`. `baseline` is an optional `snapshot` mapping."""
    impact_module, adr = _sibling("aea_impact"), _sibling("aea_adr")
    if _bad_horizon(horizon_days):
        return {"ok": False, "error": f"horizon_days must be a whole number of 0 or more, not {horizon_days!r}"}
    try:
        today = _today(today)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    analysis = impact_module.analyze_impact(model, target_ids, impact_module.DEFAULT_MAX_DEPTH if max_depth is None else max_depth,
                                            direction, pack=pack, today=today)
    if not analysis.get("ok"):
        return analysis
    elements = impact_module._elements(model)
    impacted = analysis["impacted"]
    reached = [r["id"] for bucket in impacted.values() for r in bucket if r["id"] in elements]
    touched = sorted(set(analysis["targets"]) | set(reached), key=_natural)
    governance = governance_view(model, [a["id"] for a in analysis["affected_adrs"]], today, baseline, horizon_days)
    time_rows = time_flags(model, pack, touched)
    sunset_rows = sunset_flags(elements, touched, today, horizon_days)
    signals = decision_signals(analysis, governance, time_rows, sunset_rows, elements, touched)
    risk = score_risk(signals)
    findings = [f for f in validate_decision_fields(model, today=today) if f.get("element") in set(touched)]
    evidence = _sibling("aea_evidence")
    relationships = impact_module._field(model, "relationships")
    assessment = assess_completeness(analysis, elements, touched, pack=pack, today=today,
                                     max_evidence_age=evidence.max_evidence_age(impact_module._manifest_of(model))[0],
                                     evidence_in_use=evidence.evidence_in_use(elements, relationships if isinstance(relationships, list) else []))
    return {"ok": True, "as_of": today.isoformat(), "horizon_days": horizon_days,
            "targets": list(analysis["targets"]), "unknown_targets": list(analysis["unknown_targets"]),
            "risk": risk,
            "impact": {"max_depth": analysis["max_depth"], "direction": analysis["direction"], "counts": dict(analysis["counts"]),
                       **{c: [r["id"] for r in impacted[c]] for c in impact_module.IMPACT_CLASSIFICATIONS},
                       "trust_zone_crossings": [dict(c) for c in analysis["trust_zone_crossings"]],
                       "data_lineage": [{k: v for k, v in d.items() if k != "path"} for d in analysis["data_lineage"]],
                       "affected_processes": [p["id"] for p in analysis["affected_processes"]]},
            "governance": governance,
            "portfolio": {"time": time_rows, "sunset": sunset_rows},
            "review_pack": {"tier": risk["tier"], "route": risk["route"], "checklist": _checklist(risk["signals"]),
                            "assessment_status": assessment["status"], "provisional": assessment["provisional"]},
            "findings": findings, "assessment": assessment}


# ---------------------------------------------------------------- assessment integrity (v2.6)


def assess_completeness(analysis: dict, elements: dict, touched, *, evidence_in_use: bool, pack=None, today=None,
                        max_evidence_age: int | None = None) -> dict:
    """How completely the model lets one change be assessed, apart from its risk score (which it never changes).

    From an `analyze_impact` result, the elements by id, the touched ids (targets and what they reach), whether the
    model records evidence at all, and the evidence age window. Each element in scope collects ASSESSMENT_REASONS codes:
    an unknown target or dangling end, unverified evidence, a whole dimension undeclared in scope (no zone-bearing
    element with a `trust_zone`; no data element with `data_classification` or `pii`), a field missing where others in
    scope declare it, stale, assumed or missing evidence (advisory unless `evidence_in_use`), and the advisory
    `missing-criticality` and `inferred-evidence`. The status is the worst effect met: `discovery_required`, then
    `assessment_incomplete`, else `complete`; `provisional` is true unless complete.

    Returns {status, provisional, evidence_in_use, scope, reasons: [{code, effect, basis, element_ids}], missing_fields,
    evidence: {counts, unknown, stale, assumed, inferred, missing}}, every id list naturally sorted. Pure."""
    impact, ev = _sibling("aea_impact"), _sibling("aea_evidence")
    today = _today(today)
    max_age = ev.DEFAULT_MAX_EVIDENCE_AGE_DAYS if max_evidence_age is None else max_evidence_age
    touched = [e for e in dict.fromkeys(touched) if e in elements]
    targets = set(analysis.get("targets") or ())
    unknown_targets = list(analysis.get("unknown_targets") or ())
    codes: dict[str, set] = {}

    def add(eid, code):
        codes.setdefault(code, set()).add(eid)

    for t in unknown_targets:
        add(t, "unknown-target")
    rows = {}
    for bucket in analysis["impacted"].values():
        for r in bucket:
            if r["id"] in elements:
                rows[r["id"]] = r
            elif r["id"] not in unknown_targets:
                add(r["id"], "dangling-impact")

    # evidence: a reached element reads its impact row (element and path); a target its own fields
    lists = {k: set() for k in ("unknown", "stale", "assumed", "inferred", "missing")}
    counts = {k: 0 for k in _EVIDENCE_COUNT_KEYS}
    for eid in touched:
        row = rows.get(eid)
        if row is not None and eid not in targets:
            status, flags = row.get("evidence_status") or "missing", set(row.get("evidence_flags") or ())
            if row.get("unverified"):
                flags.add("unknown")
        else:
            el = elements[eid]
            status = impact.evidence_status_of(el)
            flags = ({status} - {"verified"}) | ({"stale"} if ev.is_stale(el, today, max_age) else set())
        counts[status] += 1
        counts["stale"] += "stale" in flags
        for flag in flags:
            if flag in lists:
                lists[flag].add(eid)
                add(eid, _FLAG_REASONS[flag])

    # boundary and data facts
    zone_candidates = [e for e in touched if impact.is_zone_candidate(elements[e], pack)]
    data_candidates = [e for e in touched if impact.is_data_candidate(elements[e], pack)]
    inherited = analysis.get("inherited_trust_zones") or {}  # v3.1.4: a zone taken from the hosting node counts as declared
    unzoned = [e for e in zone_candidates if impact.trust_zone(elements[e]) is None and e not in inherited]
    unclassified = [e for e in data_candidates if impact.data_classification(elements[e]) is None
                    and impact.element_property(elements[e], "pii") is None]
    for eid in unzoned:
        add(eid, "no-trust-zone-in-scope" if len(unzoned) == len(zone_candidates) else "missing-trust-zone")
    for eid in unclassified:
        add(eid, "no-data-classification-in-scope" if len(unclassified) == len(data_candidates) else "missing-data-classification")
    uncritical = [e for e in zone_candidates if impact.element_property(elements[e], "criticality") is None]
    for eid in uncritical:
        add(eid, "missing-criticality")

    reasons = []
    for code, effect, basis in ASSESSMENT_REASONS:
        if code in codes:
            if code in EVIDENCE_GATED_REASONS and not evidence_in_use:
                effect = "advisory"
            reasons.append({"code": code, "effect": effect, "basis": basis, "element_ids": sorted(codes[code], key=_natural)})
    reasons.sort(key=lambda r: ASSESSMENT_EFFECTS.index(r["effect"]))  # stable: report order kept within an effect
    effects = {r["effect"] for r in reasons}
    status = next((s for s in ASSESSMENT_STATUSES[:2] if s in effects), "complete")
    return {"status": status, "provisional": status != "complete", "evidence_in_use": bool(evidence_in_use),
            "scope": {"elements": len(touched) + len(unknown_targets), "zone_candidates": len(zone_candidates),
                      "data_candidates": len(data_candidates)},
            "reasons": reasons,
            "missing_fields": {"trust_zone": sorted(unzoned, key=_natural), "data_classification": sorted(unclassified, key=_natural),
                               "criticality": sorted(uncritical, key=_natural)},
            "evidence": {"counts": counts, **{k: sorted(v, key=_natural) for k, v in lists.items()}}}


def assessment_by_element(assessment: dict) -> dict[str, list[str]]:
    """{element id: its non-advisory reason codes, in ASSESSMENT_REASONS order}, naturally sorted by id: what aea_preflight
    raises PF-40 and PF-41 from."""
    found: dict[str, list[str]] = {}
    order = [code for code, _, _ in ASSESSMENT_REASONS]
    for r in assessment["reasons"]:
        if r["effect"] != "advisory":
            for eid in r["element_ids"]:
                found.setdefault(eid, []).append(r["code"])
    return {eid: sorted(found[eid], key=order.index) for eid in sorted(found, key=_natural)}


def decision_signals(analysis: dict, governance: dict, time_rows: list, sunset_rows: list, elements: dict, touched) -> list[dict]:
    """The DECISION_SIGNALS raised by one change, in DEC order, each {rule, points, basis, element_ids, adr_ids}: from an
    `analyze_impact` result, a `governance_view` of the ADRs it reaches, the `time_flags` and `sunset_flags` rows of
    what it touches, the model's elements by id and the touched ids (the targets and what they reach). Pure; shared by
    `synthesize_decision` and aea_preflight, so both score the same change the same way."""
    impact_module = _sibling("aea_impact")
    impacted = analysis["impacted"]
    signals = []
    uncovered = [a["id"] for a in governance["adrs"] if a["departs_without_cover"]]
    if uncovered:
        signals.append(_signal("DEC-1", adr_ids=uncovered))
    for rule, states in (("DEC-2", ("expired", "closed")), ("DEC-3", ("expiring",))):
        hits = [a for a in governance["adrs"] if a["dispensation"] and a["dispensation"]["state"] in states]
        if hits:
            signals.append(_signal(rule, element_ids=[c for a in hits for c in a["dispensation"]["cited"]], adr_ids=[a["id"] for a in hits]))
    crossings = analysis["trust_zone_crossings"]
    if crossings:
        signals.append(_signal("DEC-4", element_ids=[e for c in crossings for e in (c["from_id"], c["to_id"])]))
    sensitive = [d["id"] for d in analysis["data_lineage"]
                 if d["pii"] or str(d["data_classification"] or "").lower() in impact_module.SENSITIVE_CLASSIFICATIONS]
    if sensitive:
        signals.append(_signal("DEC-5", element_ids=sensitive))
    if governance["review_required"]:
        signals.append(_signal("DEC-6", adr_ids=[f.get("adr_id") for f in governance["review_required"] if f.get("adr_id")]))
    leaving = [r["id"] for r in time_rows if r["disposition"] in LEAVING_DISPOSITIONS]
    if leaving:
        signals.append(_signal("DEC-7", element_ids=leaving))
    overdue = [r["id"] for r in sunset_rows if r["state"] == "past" and r["gap"] != "eliminated"]
    if overdue:
        signals.append(_signal("DEC-8", element_ids=overdue))
    soon = [r["id"] for r in sunset_rows if r["state"] == "within-horizon"]
    if soon:
        signals.append(_signal("DEC-9", element_ids=soon))
    breadth = analysis["counts"]["direct"] + analysis["counts"]["indirect"]
    if breadth >= 4:
        signals.append(_signal("DEC-10", element_ids=[r["id"] for c in ("direct", "indirect") for r in impacted[c]],
                               points=SIGNAL_POINTS["DEC-10"] if breadth >= 10 else 1))
    critical = [e for e in touched if str(impact_module.element_property(elements[e], "criticality") or "").strip().lower() in CRITICAL_WORDS]
    if critical:
        signals.append(_signal("DEC-11", element_ids=critical))
    unverified = [r["id"] for bucket in impacted.values() for r in bucket if r["classification"] == "unknown" or r["unverified"]]
    if unverified:
        signals.append(_signal("DEC-12", element_ids=unverified))
    return signals


# ---------------------------------------------------------------- check


def validate_decision_fields(model, today=None) -> list[dict]:
    """`check` warnings for the optional decision fields, none unless they are present: `sunset-date` for a `sunset` that
    looks like a date but is not a real one; `sunset-passed` for a `sunset` date before `today` on an element that is not
    `gap: eliminated`; `time-sunset-mismatch` for a stated `time_disposition` of invest on an element whose `sunset` date
    has passed or falls within DEFAULT_HORIZON_DAYS. A `sunset` in words (a lifecycle note) raises nothing."""
    impact_module = _sibling("aea_impact")
    today = _today(today)
    findings = []
    elements = _sibling("aea_adr").elements_of(model)
    for eid in sorted(elements, key=_natural):
        el = elements[eid]
        if not isinstance(el, dict):
            continue
        where = {"element": eid, "file": el.get("_file")}
        raw = impact_module.element_property(el, SUNSET_KEY)
        date = _sunset_date(el)
        if date is None:
            if isinstance(raw, str) and _DATE_LIKE.match(raw):
                findings.append(_finding("warning", "sunset-date", f"`{SUNSET_KEY}: {raw.strip()}` is not a real YYYY-MM-DD date; "
                                         "decision-pack ignores it", **where))
            continue
        state = _sunset_state(date, today, DEFAULT_HORIZON_DAYS)
        if state == "past" and el.get("gap") != "eliminated":
            findings.append(_finding("warning", "sunset-passed", f"sunset date {date.isoformat()} has passed but the element is "
                                     "still in the model without `gap: eliminated`; retire it or move the date", **where))
        if state in ("past", "within-horizon") and _stated_time(el) == "Invest":
            findings.append(_finding("warning", "time-sunset-mismatch", f"`{TIME_KEY}` says invest, but the sunset date "
                                     f"{date.isoformat()} has passed or falls within {DEFAULT_HORIZON_DAYS} days", **where))
    return findings


# ---------------------------------------------------------------- Markdown


def _cell(value) -> str:
    return "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")


def _codes(values) -> str:
    return ", ".join(f"`{v}`" for v in values) or "—"


def assessment_headline(assessment: dict) -> str:
    """One bold line: `**Assessment: complete**`, or the status in capitals with the route marked provisional."""
    if assessment["status"] == "complete":
        return "**Assessment: complete**"
    return (f"**Assessment: {assessment['status'].replace('_', ' ').upper()}**: the risk tier and review route are provisional; "
            "the model lacks the facts listed under Assessment integrity")


def assessment_markdown(assessment: dict) -> list[str]:
    """The `## Assessment integrity` section (shared with aea_preflight): the status, the reasons and the evidence counts."""
    counts = assessment["evidence"]["counts"]
    lines = ["## Assessment integrity", "", f"- Status: **{assessment['status']}**"
             + (" (provisional route)" if assessment["provisional"] else ""),
             f"- Scope: {assessment['scope']['elements']} element(s), {assessment['scope']['zone_candidates']} zone-bearing, "
             f"{assessment['scope']['data_candidates']} data",
             f"- Evidence recorded in the model: {'yes' if assessment['evidence_in_use'] else 'no'}; "
             + ", ".join(f"{k} {counts[k]}" for k in _EVIDENCE_COUNT_KEYS), ""]
    if assessment["reasons"]:
        lines += ["| Reason | Effect | What raised it | Elements |", "|---|---|---|---|"]
        lines += [f"| {r['code']} | {r['effect']} | {_cell(r['basis'])} | {_codes(r['element_ids'])} |" for r in assessment["reasons"]]
    else:
        lines.append("Every fact the assessment reads is declared.")
    return lines


def format_decision_markdown(result: dict) -> str:
    """The decision review pack as Markdown."""
    if not result.get("ok"):
        return f"# Decision review pack\n\nError: {_cell(result.get('error'))}\n"
    risk, impact, governance, portfolio = result["risk"], result["impact"], result["governance"], result["portfolio"]
    counts = impact["counts"]
    lines = [f"# Decision review pack: {', '.join(result['targets']) or 'no target found'}", "",
             f"**Risk tier: {risk['tier']}** (score {risk['score']}); review route: **{risk['route']}**"
             + (f"; held at this tier by {risk['floor_applied']}" if risk["floor_applied"] else ""), ""]
    assessment = result.get("assessment")
    if assessment:
        lines += [assessment_headline(assessment), ""]
    lines += [f"- As of {result['as_of']}; horizon {result['horizon_days']} days"]
    if result["unknown_targets"]:
        lines.append(f"- Not in the model: {_codes(result['unknown_targets'])}")
    lines += ["", "## Why this tier", ""]
    if risk["signals"]:
        lines += ["| Signal | Points | What raised it | Elements | ADRs |", "|---|---|---|---|---|"]
        lines += [f"| {s['rule']} | {s['points']} | {_cell(s['basis'])} | {_codes(s['element_ids'])} | {_codes(s['adr_ids'])} |"
                  for s in risk["signals"]]
    else:
        lines.append("No signal raised.")
    lines += ["", "## Impact summary", "",
              f"- Direction {impact['direction']}, max depth {impact['max_depth']}: {counts['total']} reached (direct "
              f"{counts['direct']}, indirect {counts['indirect']}, potential {counts['potential']}, unknown {counts['unknown']})",
              f"- Direct: {_codes(impact['direct'])}", f"- Indirect: {_codes(impact['indirect'])}",
              f"- Trust zone crossings: {len(impact['trust_zone_crossings'])}",
              f"- Sensitive data reached: {_codes(d['id'] for d in impact['data_lineage'] if d['pii'] or str(d['data_classification'] or '').lower() in ('confidential', 'restricted'))}",
              f"- Affected processes: {_codes(impact['affected_processes'])}"]
    lines += ["", "## Governing ADRs and dispensations", ""]
    if governance["adrs"]:
        lines += ["| ADR | Status | Departs from | Dispensation | Review due |", "|---|---|---|---|---|"]
        for a in governance["adrs"]:
            d = a["dispensation"]
            disp = "—" if d is None else f"{_cell(d['label'])}: {d['state']}" + (f" (expires {d['expires']})" if d["expires"] else "")
            lines.append(f"| `{a['id']}` {_cell(a['title'])} | {_cell(a['status'])} | {_codes(a['conflicts_with'])} | {disp} | "
                         f"{'yes' if a['review_required'] else 'no'} |")
    else:
        lines.append("None.")
    lines += ["", "## Portfolio: TIME and sunset", ""]
    lines += [f"- `{r['id']}` {_cell(r['name'])}: {r['disposition']} ({r['rule']}, {_cell(r['basis'])})" for r in portfolio["time"]] or ["No impacted application."]
    lines += [f"- `{r['id']}` {_cell(r['name'])}: sunset {r['sunset']} ({r['state']})" for r in portfolio["sunset"]]
    if assessment:
        lines += [""] + assessment_markdown(assessment)
    lines += ["", "## Review checklist", "", "| Check | Status |", "|---|---|"]
    lines += [f"| {c['rule']}: {_cell(c['item'])} | {c['status']} |" for c in result["review_pack"]["checklist"]]
    if result["findings"]:
        lines += ["", "## Model warnings", ""]
        lines += [f"- {f['rule']} `{f.get('element')}`: {_cell(f['message'])}" for f in result["findings"]]
    lines += ["", "_A decision aid generated from the model; the review board decides. TOGAF® and ArchiMate® are registered "
              "trademarks of The Open Group; aea is an independent project not affiliated with The Open Group._"]
    return "\n".join(lines) + "\n"

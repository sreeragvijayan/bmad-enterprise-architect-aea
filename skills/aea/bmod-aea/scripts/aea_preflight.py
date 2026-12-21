#!/usr/bin/env python3
"""aea_preflight: the pre-flight spec linter for the aea architecture model (v2.3).

`preflight(model, target_ids, proposal, ...)`, behind `aea_model.py preflight`, checks a proposed change before anyone
builds it. The change is named by element ids (`--target`), by a small proposal payload, or both. A proposal can restate
some properties of existing elements, add elements and add relationships; it is laid over a copy of the model, never
written into it. The linter then reads the result in four sections:

  principles  the ADRs that govern what the change reaches (or that the proposal cites): a departure from a Principle or
              Constraint with no live dispensation, a dispensation that has expired, been closed or runs out soon, an
              ADR that is due for review or would be put up for review by the proposal, and one not yet decided
  drift       what changed materially since a `--baseline` snapshot, what the proposal changes without declaring a
              `gap`, and any reliance on an element that is already `gap: eliminated`
  boundaries  the trust zones the change crosses, the personal, confidential or restricted data it reaches, that data
              reached across a trust zone boundary, and any proposed change to `trust_zone`, `data_classification` or `pii`
  sunset      what the change reaches that is past its `sunset` date, close to it, or whose TIME disposition is
              Eliminate or Migrate

Each finding is a `PF-n` rule from PREFLIGHT_RULES with a severity, its section and, where one applies, the decision
pack signal (`DEC-n`) it shares its basis with, so the two reports can be read side by side. The same change is also
scored as aea_decision scores it (`decision_signals`, then `score_risk`), so the risk tier and review route match
`decision-pack`. PF findings are never added to `check` or `pr-check`: a model gets no new finding from this module
unless someone runs `preflight`.

Since v2.6 the result also carries `assessment`, aea_decision's `assess_completeness` read from the model as the
proposal leaves it, and each element it names gets one cross-cutting warning (no section): PF-40 when the change cannot
be fully assessed (`discovery_required`), PF-41 when the assessment is incomplete. So an unannotated or unverified
change warns visibly when lenient and fails under `--strict`, instead of passing silently; the score never changes.

Every function is pure: it reads what it is given and returns new, sorted data (natural order, so ADR2 before ADR10 and
PF-2 before PF-10), never printing, exiting, writing or changing its input. `core` is the aea_model namespace, bound
once by `bind`, so this module never imports aea_model; it reaches its siblings aea_impact, aea_adr and aea_decision
through it, or loads them from beside this file. Unbound, it works on a plain mapping ({elements, relationships,
processes, adrs}). Standard library only.
"""

from __future__ import annotations

import copy
import importlib.util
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
    """A sibling module (aea_impact, aea_adr, aea_decision or aea_evidence): from the bound namespace, else already loaded, else loaded
    from beside this file under its own name, as aea_model loads it."""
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

PREFLIGHT_FORMATS = ("json", "md", "sarif")
PREFLIGHT_SECTIONS = ("principles", "drift", "boundaries", "sunset")
PREFLIGHT_RULES = (  # (rule, severity, section, decision pack signal or None, what raises it)
    ("PF-0", "info", None, None, "a proposal key is not recognized and is ignored"),
    ("PF-1", "error", "principles", "DEC-1", "an active ADR departs from a Principle or Constraint without a live dispensation"),
    ("PF-2", "error", "principles", "DEC-2", "a dispensation an ADR relies on has expired or been closed"),
    ("PF-3", "warning", "principles", "DEC-3", "a dispensation an ADR relies on expires within the horizon"),
    ("PF-4", "warning", "principles", "DEC-6", "a governing ADR is due for review, or the proposal would put it up for review"),
    ("PF-5", "info", "principles", None, "a governing ADR is still proposed or under review"),
    ("PF-10", "warning", "drift", None, "a touched element changed materially since the baseline snapshot"),
    ("PF-11", "warning", "drift", None, "the proposal changes an element materially but declares no gap for it"),
    ("PF-12", "error", "drift", None, "the change targets, or adds a relationship to, an element that is `gap: eliminated`"),
    ("PF-20", "warning", "boundaries", "DEC-4", "the change crosses between declared trust zones"),
    ("PF-21", "warning", "boundaries", "DEC-5", "the change reaches personal data, or data classified confidential or restricted"),
    ("PF-22", "error", "boundaries", None, "that sensitive data is reached across a trust zone boundary (v3.1.4: a warning when every "
                                           "crossing is encrypted or tokenized but not yet security reviewed, info when it is both)"),
    ("PF-23", "warning", "boundaries", None, "the proposal changes a `trust_zone`, `data_classification` or `pii`"),
    ("PF-30", "error", "sunset", "DEC-8", "a reached element is past its sunset date but not `gap: eliminated`"),
    ("PF-31", "warning", "sunset", "DEC-7", "a reached application's TIME disposition is Eliminate"),
    ("PF-32", "info", "sunset", "DEC-7", "a reached application's TIME disposition is Migrate"),
    ("PF-33", "warning", "sunset", "DEC-9", "a reached element's sunset date falls within the horizon"),
    ("PF-40", "warning", None, None, "the change cannot be fully assessed: an unknown target or impact, unverified evidence, or "
                                     "no trust zone or data classification declared on what it reaches"),
    ("PF-41", "warning", None, None, "the assessment is incomplete: a reached element lacks a trust zone or data classification, "
                                     "or (where the model records evidence) its evidence is stale, assumed or missing"),
)
ASSESSMENT_RULES = {"discovery_required": "PF-40", "assessment_incomplete": "PF-41"}  # v2.6 assessment integrity
RULE_SEVERITY = {rule: severity for rule, severity, _, _, _ in PREFLIGHT_RULES}
RULE_SECTION = {rule: section for rule, _, section, _, _ in PREFLIGHT_RULES}
RULE_SIGNAL = {rule: signal for rule, _, _, signal, _ in PREFLIGHT_RULES}
RULE_BASIS = {rule: basis for rule, _, _, _, basis in PREFLIGHT_RULES}
PROPOSAL_KEYS = ("id", "title", "targets", "changes", "new_elements", "add_relationships", "cites_adrs")
CHANGE_KEYS = ("gap", "trust_zone", "data_classification", "pii", "sunset", "time_disposition", "lifecycle")
CHANGE_ALIASES = {"trust_zone": ("trust_zone", "zone")}  # a change is written wherever the element already holds the key
BOUNDARY_KEYS = ("trust_zone", "data_classification", "pii")
UNDECLARED_GAPS = ("", "unchanged")
PENDING_ADR_STATUSES = ("proposed", "under_review")
SEVERITY_RANK = {"error": 0, "warning": 1, "info": 2}
SECTION_STATES = ("pass", "warn", "fail")
GROUPED_RULES = ("PF-40", "PF-41")  # v3.1.4: one Markdown row per (rule, reason) group; the JSON findings stay one per element
GROUP_SAMPLE = 5
REVIEW_ROUTES = ("full-board", "design-authority")  # a PASS on these routes is qualified in Markdown


# ---------------------------------------------------------------- helpers


def _natural(value) -> tuple:
    return _sibling("aea_impact").natural_key(value)


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _id_list(value, field: str) -> list[str]:
    """One id or a list of ids, stripped, first occurrence kept; ValueError for anything else."""
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(_text(v) for v in value):
        raise ValueError(f"`{field}` must be an element id or a list of them")
    return list(dict.fromkeys(v.strip() for v in value))


def _empty_proposal() -> dict:
    return {"id": None, "title": None, "targets": [], "changes": {}, "new_elements": [], "add_relationships": [], "cites_adrs": []}


def _rel_label(rel: dict) -> str:
    return f"{rel['source']} -[{rel['type']}]-> {rel['target']}"


def _file(item) -> str | None:
    value = item.get("_file") if isinstance(item, dict) else None
    return None if value in (None, "") else str(value)


# ---------------------------------------------------------------- the proposal


def normalize_proposal(proposal) -> dict:
    """{ok: True, proposal, ignored_keys} with every PROPOSAL_KEYS key present (copied, never shared with the input), or
    {ok: False, error} for a payload of the wrong shape. None is an empty proposal. A key outside PROPOSAL_KEYS, or a
    change key outside CHANGE_KEYS (listed as `changes.<id>.<key>`), is ignored and listed in `ignored_keys`; but a
    non-empty mapping with no PROPOSAL_KEYS key at all is refused ({ok: False, error, unrecognized_keys, expected_keys}),
    since it is almost always another file (an intake `elements:` / `relationships:` payload) passed by mistake."""
    if proposal is None:
        return {"ok": True, "proposal": _empty_proposal(), "ignored_keys": []}
    if not isinstance(proposal, dict):
        return {"ok": False, "error": "a proposal must be a mapping of " + ", ".join(PROPOSAL_KEYS)}
    out, ignored = _empty_proposal(), sorted((str(k) for k in proposal if k not in PROPOSAL_KEYS), key=_natural)
    if proposal and not any(k in PROPOSAL_KEYS for k in proposal):  # v3.1.4: e.g. an intake-shaped `elements:` file
        return {"ok": False, "error": "invalid proposal: no recognized proposal key (found "
                                      + ", ".join(f"`{k}`" for k in ignored) + "); expected one or more of "
                                      + ", ".join(f"`{k}`" for k in PROPOSAL_KEYS)
                                      + ". An intake file (`elements:` / `relationships:`) is not a proposal: name the change "
                                      "with `targets`, `new_elements`, `add_relationships` or `changes`",
                "unrecognized_keys": ignored, "expected_keys": list(PROPOSAL_KEYS)}
    try:
        for key in ("id", "title"):
            value = proposal.get(key)
            if value is not None and not isinstance(value, (str, int)) or isinstance(value, bool):
                raise ValueError(f"`{key}` must be text")
            out[key] = None if value is None else str(value)
        out["targets"] = _id_list(proposal.get("targets"), "targets")
        out["cites_adrs"] = _id_list(proposal.get("cites_adrs"), "cites_adrs")
        changes = proposal.get("changes") or {}
        if not isinstance(changes, dict):
            raise ValueError("`changes` must map element ids to the properties they change")
        for eid in sorted(changes, key=_natural):
            fields = changes[eid]
            if not _text(eid) or not isinstance(fields, dict):
                raise ValueError(f"`changes.{eid}` must be a mapping of {', '.join(CHANGE_KEYS)}")
            kept = {}
            for key in sorted(fields, key=str):
                value = fields[key]
                if key not in CHANGE_KEYS:
                    ignored.append(f"changes.{eid}.{key}")
                elif key == "pii" and not isinstance(value, bool):
                    raise ValueError(f"`changes.{eid}.pii` must be true or false")
                elif key != "pii" and (value is None or isinstance(value, (bool, dict, list))):
                    raise ValueError(f"`changes.{eid}.{key}` must be a single value")
                else:
                    kept[key] = copy.deepcopy(value)
            out["changes"][eid.strip()] = kept
        new = proposal.get("new_elements") or []
        if not isinstance(new, list):
            raise ValueError("`new_elements` must be a list of elements")
        seen = set()
        for i, el in enumerate(new):
            if not isinstance(el, dict) or not _text(el.get("id")) or not _text(el.get("type")):
                raise ValueError(f"`new_elements[{i}]` must be a mapping with a text `id` and `type`")
            if el["id"] in seen:
                raise ValueError(f"`new_elements` lists {el['id']!r} twice")
            seen.add(el["id"])
            out["new_elements"].append(copy.deepcopy(el))
        rels = proposal.get("add_relationships") or []
        if not isinstance(rels, list):
            raise ValueError("`add_relationships` must be a list of relationships")
        for i, rel in enumerate(rels):
            if not isinstance(rel, dict) or not all(_text(rel.get(k)) for k in ("source", "type", "target")):
                raise ValueError(f"`add_relationships[{i}]` must be a mapping with a text `source`, `type` and `target`")
            out["add_relationships"].append(copy.deepcopy(rel))
    except ValueError as exc:
        return {"ok": False, "error": f"invalid proposal: {exc}"}
    return {"ok": True, "proposal": out, "ignored_keys": sorted(ignored, key=_natural)}


def _reference_problems(model, proposal: dict) -> list[str]:
    """What a normalized proposal names that the model does not hold (or holds already, for a new element)."""
    elements = _sibling("aea_impact")._elements(model)
    new_ids = {el["id"] for el in proposal["new_elements"]}
    adr_ids = {a.get("id") for a in _sibling("aea_adr").adrs_of(model) if isinstance(a, dict)}
    problems = [f"new element {eid!r} is already in the model" for eid in sorted(new_ids & set(elements), key=_natural)]
    problems += [f"`changes` names {eid!r}, which is not in the model" for eid in proposal["changes"] if eid not in elements]
    for rel in proposal["add_relationships"]:
        missing = [rel[end] for end in ("source", "target") if rel[end] not in elements and rel[end] not in new_ids]
        if missing:
            problems.append(f"relationship {_rel_label(rel)} names {', '.join(repr(m) for m in missing)}, not in the model or `new_elements`")
    problems += [f"`cites_adrs` names {aid!r}, which is not an ADR of the model" for aid in proposal["cites_adrs"] if aid not in adr_ids]
    return problems


def _set_property(element: dict, key: str, value) -> None:
    """Writes `key` wherever the element already holds it (top level, `attributes`, or both, under any alias), so every
    reader sees the new value; at the top level when it holds it nowhere."""
    attributes = element.get("attributes") if isinstance(element.get("attributes"), dict) else None
    written = False
    for name in CHANGE_ALIASES.get(key, (key,)):
        if element.get(name) not in (None, ""):
            element[name], written = copy.deepcopy(value), True
        if attributes is not None and attributes.get(name) not in (None, ""):
            attributes[name], written = copy.deepcopy(value), True
    if not written:
        element[key] = copy.deepcopy(value)


def _overlay(model, proposal: dict) -> dict:
    impact, adr = _sibling("aea_impact"), _sibling("aea_adr")
    elements = {eid: copy.deepcopy(el) for eid, el in impact._elements(model).items()}
    for eid, fields in proposal["changes"].items():
        for key, value in fields.items():
            _set_property(elements[eid], key, value)
    for el in proposal["new_elements"]:
        elements[el["id"]] = copy.deepcopy(el)
    relationships = impact._field(model, "relationships")
    relationships = [copy.deepcopy(r) for r in relationships if isinstance(r, dict)] if isinstance(relationships, list) else []
    relationships += [copy.deepcopy(r) for r in proposal["add_relationships"]]
    return {"elements": elements, "relationships": relationships,
            "processes": copy.deepcopy(impact._records(model, "processes")), "adrs": copy.deepcopy(adr.adrs_of(model))}


def apply_proposal(model, proposal) -> dict:
    """A new plain mapping {elements, relationships, processes, adrs}: a copy of `model` with the proposal laid over it
    (its `changes` written onto copies of the elements, its `new_elements` and `add_relationships` added). Existing
    elements keep their `_file`. ValueError for a proposal of the wrong shape or one that names what the model lacks."""
    normalized = normalize_proposal(proposal)
    if not normalized["ok"]:
        raise ValueError(normalized["error"])
    problems = _reference_problems(model, normalized["proposal"])
    if problems:
        raise ValueError("invalid proposal: " + "; ".join(problems))
    return _overlay(model, normalized["proposal"])


# ---------------------------------------------------------------- the linter


# v3.1.5: a PF-22 error or warning names the attributes that clear it, so no one has to read this source to find them
PF22_HINT = (" (attest `encryption`/`tokenized` and `security_reviewed` via `ingest-decision` `flow_controls` "
             "or relationship `attributes`)")


def _crossing_controls(relationships: list, crossed: list[dict]) -> tuple[str, list[str]]:
    """v3.1.4 flow-level control attestation for PF-22: reads every relationship behind the crossed steps (either direction,
    of the step's type, including a proposal's `add_relationships`) with aea_portfolio._relationship_controls, the keys and
    words `trust_zone_crossings` and `ingest-decision` use. ("attested", controls) when every one is encrypted or tokenized
    and security reviewed; ("protected", controls) when every one is encrypted or tokenized but a review is pending;
    ("none", []) otherwise, the unmitigated case that stays an error."""
    portfolio = _sibling("aea_portfolio")
    states = []
    for step in crossed:
        ends, typ = {step["from"], step["to"]}, step["relationship_type"]
        rels = [r for r in relationships if isinstance(r, dict) and str(r.get("type") or "") == typ and {r.get("source"), r.get("target")} == ends]
        states += [portfolio._relationship_controls(r) for r in rels] or [None]
    if not states or any(c is None or c["protected"] != "yes" for c in states):
        return "none", []
    names = ("encrypted", "tokenized", "security reviewed")
    controls = [n for n in names if any(n in c["controls"] for c in states)]
    return ("attested" if all(c["review"] == "yes" for c in states) else "protected"), controls


def _pf(rule: str, message: str, **where) -> dict:
    item = {"severity": RULE_SEVERITY[rule], "rule": rule, "section": RULE_SECTION[rule], "message": message}
    if RULE_SIGNAL[rule]:
        item["signal"] = RULE_SIGNAL[rule]
    item.update({k: v for k, v in where.items() if v not in (None, [], {})})
    if item["section"] is None:
        del item["section"]
    return item


def _finding_key(f: dict) -> tuple:
    section = f.get("section")
    return (SEVERITY_RANK[f["severity"]], PREFLIGHT_SECTIONS.index(section) if section in PREFLIGHT_SECTIONS else len(PREFLIGHT_SECTIONS),
            _natural(f["rule"]), _natural(f.get("element") or f.get("adr") or ""), f["message"])


def _governance_findings(governance: dict, induced: list[dict], adr_files: dict, horizon_days: int) -> list[dict]:
    found = []
    for a in governance["adrs"]:
        aid, where = a["id"], {"adr": a["id"], "file": adr_files.get(a["id"])}
        d = a["dispensation"]
        if a["departs_without_cover"]:
            why = "it names no dispensation" if d is None else f"its dispensation {d['label']} is {d['state']}"
            found.append(_pf("PF-1", f"{aid} departs from {', '.join(a['conflicts_with'])} but {why}; grant or renew a "
                                     "dispensation, or change the decision", **where))
        if d is not None and d["state"] in ("expired", "closed"):
            found.append(_pf("PF-2", f"{aid} relies on dispensation {d['label']}, which is {d['state']}"
                                     + (f" (expired {d['expires']})" if d["state"] == "expired" and d["expires"] else ""),
                             dispensations=d["cited"], **where))
        if d is not None and d["state"] == "expiring":
            found.append(_pf("PF-3", f"{aid} relies on dispensation {d['label']}, which expires on {d['expires']}, within "
                                     f"{horizon_days} days", dispensations=d["cited"], **where))
        if a["status"] == "review_required":
            found.append(_pf("PF-4", f"{aid} is already `review_required`; settle the review before building on it",
                             trigger="status", **where))
        if a["status"] in PENDING_ADR_STATUSES:
            found.append(_pf("PF-5", f"{aid} is still {a['status']}; the change rests on a decision not yet taken", **where))
    for f in governance["review_required"]:  # a passed review_date, or a material change since the baseline
        aid = f.get("adr_id")
        found.append(_pf("PF-4", f["message"], adr=aid, file=adr_files.get(aid), trigger=f.get("trigger")))
    for f in induced:  # what the proposal itself would change
        aid, changed = f.get("adr_id"), f.get("changed_elements") or []
        detail = "; ".join(f"`{e}` ({', '.join(f['reasons'][e])})" for e in changed)
        found.append(_pf("PF-4", f"{aid}: the proposal would change governed element{'s' if len(changed) != 1 else ''} {detail} "
                                 f"materially; the {f.get('status') or 'decided'} decision would need review",
                         adr=aid, file=adr_files.get(aid), trigger="proposed-change", changed_elements=changed))
    return found


def preflight(model, target_ids=(), proposal=None, *, pack=None, baseline=None, max_depth=None, direction="both",
              today=None, horizon_days: int | None = None, strict: bool = False) -> dict:
    """Lints a proposed change, as described in the module docstring. `target_ids` is one id or several; `proposal` an
    optional payload (PROPOSAL_KEYS). The targets are `target_ids` and the proposal's `targets`; when the proposal names
    none, the elements it changes or adds stand in for them. `baseline` is an optional `snapshot` mapping.

    Returns {ok, verdict: pass | fail, strict, as_of, horizon_days, max_depth, direction, proposal, targets,
    unknown_targets, counts, risk, sections, principles_in_play, drift, boundaries, findings, assessment}; or {ok: False, error} for
    bad arguments, a bad proposal, no target, or no target in the model. The verdict fails on any error finding, and with
    `strict` on any warning too."""
    impact, adr, decision = _sibling("aea_impact"), _sibling("aea_adr"), _sibling("aea_decision")
    horizon_days = decision.DEFAULT_HORIZON_DAYS if horizon_days is None else horizon_days
    if decision._bad_horizon(horizon_days):
        return {"ok": False, "error": f"horizon_days must be a whole number of 0 or more, not {horizon_days!r}"}
    try:
        today = adr.resolve_today(today)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    normalized = normalize_proposal(proposal)
    if not normalized["ok"]:
        return normalized
    p = normalized["proposal"]
    problems = _reference_problems(model, p)
    if problems:
        return {"ok": False, "error": "invalid proposal: " + "; ".join(problems)}
    try:
        requested = _id_list(list(target_ids) if isinstance(target_ids, (list, tuple, set)) else target_ids, "targets")
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    implied = list(p["changes"]) + [el["id"] for el in p["new_elements"]] if not p["targets"] else []
    wanted = list(dict.fromkeys(requested + p["targets"] + implied))
    if not wanted:
        return {"ok": False, "error": "name at least one target: element ids, or a proposal with targets, changes or new elements"}

    overlay = _overlay(model, p)
    # The overlay is a plain mapping with no manifest: the evidence age window is read from the model itself.
    max_age, _ = _sibling("aea_evidence").max_evidence_age(impact._manifest_of(model))
    analysis = impact.analyze_impact(overlay, wanted, impact.DEFAULT_MAX_DEPTH if max_depth is None else max_depth, direction, pack=pack,
                                   today=today, max_evidence_age=max_age)
    if not analysis.get("ok"):
        return analysis
    if not analysis["targets"]:
        return {"ok": False, "error": "no target is in the model: " + ", ".join(analysis["unknown_targets"]),
                "unknown_targets": list(analysis["unknown_targets"])}
    base_elements, elements = impact._elements(model), overlay["elements"]
    impacted = analysis["impacted"]
    reached = [r["id"] for bucket in impacted.values() for r in bucket if r["id"] in elements]
    touched = sorted(set(analysis["targets"]) | set(reached), key=_natural)
    adr_records = {a.get("id"): a for a in adr.adrs_of(model) if isinstance(a, dict) and isinstance(a.get("id"), str)}
    adr_files = {aid: _file(a) for aid, a in adr_records.items()}
    governing = sorted({a["id"] for a in analysis["affected_adrs"]} | set(p["cites_adrs"]), key=_natural)

    # the scores decision-pack would give the change, read from the model as the proposal leaves it
    governance = decision.governance_view(model, governing, today, baseline, horizon_days)
    time_rows = {r["id"]: r for r in decision.time_flags(model, pack, [t for t in touched if t in base_elements])}
    restated = {eid for eid, fields in p["changes"].items() if "time_disposition" in fields}
    restated |= {el["id"] for el in p["new_elements"] if impact.element_property(el, "time_disposition") is not None}
    for eid in restated & set(touched):
        time_rows.pop(eid, None)
    time_rows.update({r["id"]: r for r in decision.time_flags(overlay, None, restated & set(touched))})
    time_rows = [time_rows[k] for k in sorted(time_rows, key=_natural)]
    sunset_rows = decision.sunset_flags(elements, touched, today, horizon_days)
    signals = decision.decision_signals(analysis, governance, time_rows, sunset_rows, elements, touched)
    risk = decision.score_risk(signals)

    # drift: since the baseline snapshot, and what the proposal itself would change
    relationships = impact._field(model, "relationships")
    current = {"elements": base_elements, "relationships": relationships if isinstance(relationships, list) else [],
               "adrs": adr.adrs_of(model)}
    since_baseline = None
    if baseline is not None:
        since_baseline = {eid: reasons for eid, reasons in adr.detect_material_changes(baseline, current).items() if eid in touched}
    proposed = adr.detect_material_changes(current, overlay)
    induced = [f for f in adr.flag_adrs_for_review(overlay, current, today)
               if f.get("trigger") == "material-change" and f.get("adr_id") in governing]
    for f in induced:
        f["status"] = adr_records.get(f.get("adr_id"), {}).get("status")

    findings = [_pf("PF-0", f"proposal key `{key}` is not recognized and was ignored", key=key) for key in normalized["ignored_keys"]]
    findings += _governance_findings(governance, induced, adr_files, horizon_days)
    for eid, reasons in (since_baseline or {}).items():
        findings.append(_pf("PF-10", f"`{eid}` changed materially since the baseline snapshot ({', '.join(reasons)})",
                            element=eid, file=_file(elements.get(eid)), reasons=reasons))
    for eid, reasons in proposed.items():
        if eid in base_elements and eid in elements and "gap" not in reasons and "removed" not in reasons \
                and str(elements[eid].get("gap") or "").strip().lower() in UNDECLARED_GAPS:
            findings.append(_pf("PF-11", f"the proposal changes `{eid}` materially ({', '.join(reasons)}) but its gap is "
                                         f"{elements[eid].get('gap') or 'unset'}; declare it new, enhanced or eliminated",
                                element=eid, file=_file(elements[eid]), reasons=reasons))
    for t in analysis["targets"]:
        if base_elements.get(t, {}).get("gap") == "eliminated" and elements[t].get("gap") == "eliminated":
            findings.append(_pf("PF-12", f"the change targets `{t}`, which is `gap: eliminated`", element=t, file=_file(elements[t])))
    flagged = set()
    for rel in p["add_relationships"]:
        for end in (rel["source"], rel["target"]):
            if elements[end].get("gap") == "eliminated" and (end, _rel_label(rel)) not in flagged:
                flagged.add((end, _rel_label(rel)))
                findings.append(_pf("PF-12", f"the proposal adds {_rel_label(rel)} to `{end}`, which is `gap: eliminated`",
                                    element=end, file=_file(elements[end]), relationship=_rel_label(rel)))

    # boundaries: trust zones and sensitive data
    crossings = [dict(c) for c in analysis["trust_zone_crossings"]]
    crossing_keys = {(c["from_id"], c["to_id"], c["relationship_type"]) for c in crossings}
    for c in crossings:
        findings.append(_pf("PF-20", f"`{c['from_id']}` ({c['from_zone']}) to `{c['to_id']}` ({c['to_zone']}) over "
                                     f"{c['relationship_type']}, hop {c['hop']}", element=c["to_id"], file=_file(elements.get(c["to_id"])),
                            path=[{"from": c["from_id"], "to": c["to_id"], "relationship_type": c["relationship_type"]}]))
    sensitive = []
    for d in analysis["data_lineage"]:
        if not (d["pii"] or str(d["data_classification"] or "").lower() in impact.SENSITIVE_CLASSIFICATIONS):
            continue
        crossed = [s for s in d["path"] if (s["from"], s["to"], s["relationship_type"]) in crossing_keys]
        what = "personal data" if d["pii"] else f"{d['data_classification']} data"
        sensitive.append({k: d[k] for k in ("id", "name", "type", "pii", "data_classification", "trust_zone", "hop")} | {"crosses_zone": bool(crossed)})
        where = {"element": d["id"], "file": _file(elements.get(d["id"])), "path": [dict(s) for s in d["path"]]}
        findings.append(_pf("PF-21", f"the change reaches `{d['id']}`, {what}, at hop {d['hop']}", **where))
        if crossed:
            hops = "; ".join(f"{s['from']} -> {s['to']}" for s in crossed)
            state, controls = _crossing_controls(overlay["relationships"], crossed)
            message = f"`{d['id']}`, {what}, is reached across a trust zone boundary ({hops})"
            if state == "none":
                findings.append(_pf("PF-22", message + PF22_HINT, **where))
            else:  # v3.1.4: controls attested on every crossing soften the finding
                done = ", ".join(controls)
                tail = f"; every crossing attests {done}" if state == "attested" else f"; the crossings are {done} but the security review is pending{PF22_HINT}"
                finding = _pf("PF-22", message + tail, **where, controls=controls)
                finding["severity"] = "info" if state == "attested" else "warning"
                findings.append(finding)
    for eid, fields in p["changes"].items():
        for key in BOUNDARY_KEYS:
            if key not in fields:
                continue
            read = {"trust_zone": impact.trust_zone, "data_classification": impact.data_classification, "pii": impact.is_pii}[key]
            before, after = read(base_elements[eid]), read(elements[eid])
            if before != after:
                findings.append(_pf("PF-23", f"the proposal changes `{key}` of `{eid}` from {before if before not in (None, '') else 'unset'} "
                                             f"to {after}", element=eid, file=_file(elements[eid]), key=key))

    # sunset and TIME
    for r in sunset_rows:
        where = {"element": r["id"], "file": _file(elements.get(r["id"]))}
        if r["state"] == "past" and r["gap"] != "eliminated":
            findings.append(_pf("PF-30", f"`{r['id']}` passed its sunset date {r['sunset']} but is not `gap: eliminated`", **where))
        elif r["state"] == "within-horizon":
            findings.append(_pf("PF-33", f"`{r['id']}` reaches its sunset date {r['sunset']} within {horizon_days} days", **where))
    for r in time_rows:
        if r["disposition"] in ("Eliminate", "Migrate"):
            findings.append(_pf("PF-31" if r["disposition"] == "Eliminate" else "PF-32",
                                f"`{r['id']}` is marked {r['disposition']} ({r['rule']}, {r['basis']}); the change depends on it",
                                element=r["id"], file=_file(elements.get(r["id"]))))

    # assessment integrity: what the model, as the proposal leaves it, lacks to assess the change (never the score)
    assessment = decision.assess_completeness(analysis, elements, touched, pack=pack, today=today, max_evidence_age=max_age,
                                              evidence_in_use=_sibling("aea_evidence").evidence_in_use(elements, overlay["relationships"]))
    for eid, codes in decision.assessment_by_element(assessment).items():  # advisory codes (and ungated evidence) excluded
        worst = min((decision.REASON_EFFECT[c] for c in codes), key=decision.ASSESSMENT_EFFECTS.index)
        findings.append(_pf(ASSESSMENT_RULES[worst], f"`{eid}` cannot be fully assessed ({', '.join(codes)}); the risk tier and "
                                                    "review route are provisional until the model declares it",
                            element=eid, file=_file(elements.get(eid)), reasons=codes, assessment_status=assessment["status"]))

    findings.sort(key=_finding_key)
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITY_RANK}
    sections = {}
    for section in PREFLIGHT_SECTIONS:
        severities = {f["severity"] for f in findings if f.get("section") == section}
        sections[section] = "fail" if "error" in severities else "warn" if "warning" in severities else "pass"
    verdict = "fail" if counts["error"] or (strict and counts["warning"]) else "pass"
    return {"ok": True, "verdict": verdict, "strict": bool(strict), "as_of": today.isoformat(), "horizon_days": horizon_days,
            "max_depth": analysis["max_depth"], "direction": analysis["direction"],
            "proposal": {"id": p["id"], "title": p["title"]} if proposal is not None else None,
            "targets": list(analysis["targets"]), "unknown_targets": list(analysis["unknown_targets"]), "counts": counts,
            "risk": {"tier": risk["tier"], "score": risk["score"], "route": risk["route"], "floor_applied": risk["floor_applied"],
                     "signals": [s["rule"] for s in risk["signals"]]},
            "sections": sections,
            "principles_in_play": _principles_in_play(elements, overlay["relationships"], analysis["targets"],
                                                      [adr_records[a] for a in governing if a in adr_records]),
            "drift": {"since_baseline": since_baseline, "proposed": proposed},
            "boundaries": {"trust_zone_crossings": crossings, "sensitive_data": sensitive},
            "findings": findings, "assessment": assessment}


def _principles_in_play(elements: dict, relationships: list, targets: list, adr_records: list) -> list[dict]:
    """The Principles and Constraints one relationship from a target, or named by a governing ADR's `principles` or
    `conflicts_with`: {id, type, name, code?}, naturally sorted."""
    adr = _sibling("aea_adr")
    wanted = set(targets)
    linked = {r.get("target") if r.get("source") in wanted else r.get("source") for r in relationships
              if isinstance(r, dict) and (r.get("source") in wanted or r.get("target") in wanted)}
    for record in adr_records:
        for field in ("principles", "conflicts_with"):
            linked.update(adr.as_ids(record.get(field)) or [])
    rows = []
    for pid in sorted((i for i in linked if isinstance(i, str)), key=_natural):
        el = elements.get(pid)
        if not isinstance(el, dict) or el.get("type") not in adr.PRINCIPLE_TYPES:
            continue
        row = {"id": pid, "type": el["type"], "name": el.get("name")}
        code = _sibling("aea_impact").element_property(el, "code")
        if code is not None:
            row["code"] = str(code)
        rows.append(row)
    return rows


# ---------------------------------------------------------------- Markdown


def _cell(value) -> str:
    return "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")


def _verdict_label(result: dict) -> str:
    """PASS or FAIL; a PASS whose review route still needs a board is qualified, so it never reads as no review."""
    label = result["verdict"].upper()
    route = (result.get("risk") or {}).get("route")
    if result["verdict"] == "pass" and route in REVIEW_ROUTES:
        label += f" (review required: {route})"
    return label


def _finding_rows(findings: list[dict]) -> list[str]:
    """Markdown table rows: one per finding, except GROUPED_RULES, folded into one row per (rule, reasons) group at
    the place of its first member, with the count and up to GROUP_SAMPLE element ids."""
    groups: dict[tuple, list[dict]] = {}
    for f in findings:
        if f["rule"] in GROUPED_RULES:
            groups.setdefault((f["rule"], tuple(f.get("reasons") or ())), []).append(f)
    rows, emitted = [], set()
    for f in findings:
        if f["rule"] not in GROUPED_RULES:
            subject = f.get("element") or f.get("adr") or f.get("key") or ""
            rows.append(f"| {f['severity']} | {f['rule']}{' (' + f['signal'] + ')' if f.get('signal') else ''} | {f.get('section') or ''} | "
                        f"{'`' + _cell(subject) + '`' if subject else ''} | {_cell(f['message'])} |")
            continue
        key = (f["rule"], tuple(f.get("reasons") or ()))
        if key in emitted:
            continue
        emitted.add(key)
        members = groups[key]
        if len(members) == 1:
            rows.append(f"| {f['severity']} | {f['rule']} |  | `{_cell(f.get('element') or '')}` | {_cell(f['message'])} |")
            continue
        ids = [m.get("element") or "" for m in members]
        sample = ", ".join(f"`{_cell(i)}`" for i in ids[:GROUP_SAMPLE]) + (f" +{len(ids) - GROUP_SAMPLE} more" if len(ids) > GROUP_SAMPLE else "")
        reason = ", ".join(key[1]) or "unspecified"
        rows.append(f"| {f['severity']} | {f['rule']} (x{len(ids)}) |  | {sample} | {len(ids)} elements cannot be fully assessed "
                    f"({_cell(reason)}); the risk tier and review route are provisional until the model declares it |")
    return rows


def format_preflight_markdown(result: dict) -> str:
    """The pre-flight result as Markdown: the verdict, the four sections, the findings and the principles in play.
    PF-40 and PF-41 rows are grouped by reason (the JSON keeps one finding per element), and a PASS that still routes to
    a board says so."""
    if not result.get("ok"):
        return f"# Pre-flight\n\nError: {_cell(result.get('error'))}\n"
    proposal, counts, risk = result.get("proposal") or {}, result["counts"], result["risk"]
    subject = " ".join(x for x in (proposal.get("id"), proposal.get("title")) if x) or ", ".join(result["targets"])
    lines = [f"# Pre-flight: {_cell(subject)}", "",
             f"**Verdict: {_verdict_label(result)}**{' (strict)' if result['strict'] else ''}: {counts['error']} error(s), "
             f"{counts['warning']} warning(s), {counts['info']} info. Risk tier **{risk['tier']}** (score {risk['score']}), "
             f"review route **{risk['route']}**" + (f", held at this tier by {risk['floor_applied']}" if risk["floor_applied"] else ""), "",
             f"- Targets: {', '.join(f'`{t}`' for t in result['targets'])}",
             f"- As of {result['as_of']}; horizon {result['horizon_days']} days; direction {result['direction']}, max depth {result['max_depth']}"]
    assessment = result.get("assessment")
    if assessment:
        lines.append(f"- Assessment **{assessment['status']}**"
                     + (": the risk tier and review route are provisional" if assessment["provisional"] else ""))
    if result["unknown_targets"]:
        lines.append(f"- Not in the model: {', '.join(f'`{t}`' for t in result['unknown_targets'])}")
    lines += ["", "## Sections", "", "| Section | Status | Findings |", "|---|---|---|"]
    for section in PREFLIGHT_SECTIONS:
        n = sum(1 for f in result["findings"] if f.get("section") == section)
        lines.append(f"| {section} | {result['sections'][section]} | {n} |")
    if assessment:
        lines += [""] + _sibling("aea_decision").assessment_markdown(assessment)
    lines += ["", "## Findings", ""]
    if result["findings"]:
        lines += ["| Severity | Rule | Section | Subject | Message |", "|---|---|---|---|---|"]
        lines += _finding_rows(result["findings"])
    else:
        lines.append("No finding.")
    lines += ["", "## Principles and constraints in play", ""]
    lines += [f"- `{r['id']}` {_cell(r['name'])} ({r['type']}{', ' + _cell(r['code']) if r.get('code') else ''})"
              for r in result["principles_in_play"]] or ["None."]
    lines += ["", "_A pre-flight aid generated from the model; the review board decides. TOGAF® and ArchiMate® are registered "
              "trademarks of The Open Group; aea is an independent project not affiliated with The Open Group._"]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- rule explanations (v3.1.5, `rules <RULE_ID> --explain`)

RULE_IDS = tuple(rule for rule, _, _, _, _ in PREFLIGHT_RULES)
RULE_REMEDIATION = {  # one concrete next step per rule; PF-22 is detailed in _pf22_details
    "PF-0": "Remove or rename the key; a proposal takes " + ", ".join(f"`{k}`" for k in PROPOSAL_KEYS) + ".",
    "PF-1": "Record a dispensation (waiver) for the ADR through `ingest-decision` `waivers:`, or revise the ADR so it no longer departs from the principle.",
    "PF-2": "Renew the dispensation with a new `expires` through `ingest-decision` `waivers:`, or bring the design back into line with the principle.",
    "PF-3": "Renew the dispensation before it expires, or plan the work that removes the need for it.",
    "PF-4": "Settle the ADR review (record the outcome through `ingest-decision` `decisions:`) before building on it.",
    "PF-5": "Decide the ADR (status accepted or rejected) through `ingest-decision` `decisions:`.",
    "PF-10": "Review what changed since the baseline snapshot and confirm the proposal still holds; take a new `snapshot` once accepted.",
    "PF-11": "Declare the element's `gap` (new, enhanced or eliminated) in the proposal's `changes`.",
    "PF-12": "Retarget the change to the element that replaces the eliminated one, or revisit the `gap: eliminated` decision.",
    "PF-20": "Confirm the crossing is intended and attest its controls (see `rules PF-22 --explain`).",
    "PF-21": "Confirm the data handling is intended; keep `pii` and `data_classification` accurate on the data entity.",
    "PF-23": "Have the security owner review the `trust_zone`, `data_classification` or `pii` change before it is built.",
    "PF-30": "Mark the element `gap: eliminated`, extend its `sunset`, or move the dependency to its replacement.",
    "PF-31": "Avoid building on an application with TIME disposition Eliminate; depend on its successor instead.",
    "PF-32": "Plan the dependency around the application's migration.",
    "PF-33": "Plan for the element's sunset date: depend on its successor or confirm the retirement plan.",
    "PF-40": "Declare the missing `trust_zone` / `data_classification`, resolve unknown targets, or verify the evidence, then rerun `preflight`.",
    "PF-41": "Fill in the missing trust zone or data classification, or refresh the stale or assumed evidence, then rerun `preflight`.",
}


def _pf22_details() -> dict:
    """PF-22 read from the code that raises it: _crossing_controls over aea_portfolio._relationship_controls, its keys and words."""
    portfolio, receipts = _sibling("aea_portfolio"), "`ingest-decision` `flow_controls:`"
    words = lambda s: ", ".join(sorted(s))
    return {
        "evaluated_attributes": [
            {"attribute": "encryption", "aliases": list(portfolio.ENCRYPTION_KEYS), "meaning": "the flow is encrypted in transit"},
            {"attribute": "tokenized", "aliases": list(portfolio._TOKENIZATION_KEYS), "meaning": "the sensitive data is tokenized; counts as protection, as encryption does"},
            {"attribute": "security_reviewed", "aliases": list(portfolio.REVIEW_KEYS), "meaning": "the flow passed a security review"}],
        "where_read": "every relationship of the crossed step's type between its two elements (either direction, including a proposal's "
                      "`add_relationships`): the first alias found under its `attributes`, else on the relationship itself",
        "accepted_values": {
            "yes": f"true, or any other non-empty text, e.g. {words(portfolio.YES_WORDS)}, a protocol (TLS 1.3) or a review reference (SR-42)",
            "no": f"false, or one of {words(portfolio.NO_WORDS)}",
            "unknown": "missing, null or empty: treated as not attested",
            "ingest_decision": f"{receipts} is stricter: `tokenized` takes true or false; `encryption` true/false, a yes/no word or a protocol "
                               f"or cipher, optionally versioned ({', '.join(portfolio._CONTROL_PROTOCOL_WORDS)}); `security_reviewed` "
                               "true/false, a yes/no word or a review reference with a number (SR-42). Anything else is refused."},
        "severity_levels": [
            {"severity": "error", "when": "no qualifying mitigation: some relationship on a crossed step is neither encrypted nor tokenized (or none is found)"},
            {"severity": "warning", "when": "every relationship on every crossed step is encrypted or tokenized, but the security review is not yet yes"},
            {"severity": "info", "when": "every relationship on every crossed step is encrypted or tokenized and security reviewed; the finding no longer fails `preflight`"}],
        "remediation": [
            f"Attest the flow's controls through a return receipt: {receipts} `{{source, target, type?, encryption?, tokenized?, security_reviewed?, note?}}`, "
            "checked with `ingest-decision --dry-run`, then applied without it.",
            "Or, for a relationship the proposal adds, set the controls under its `add_relationships` `attributes`.",
            "Rerun `preflight`: PF-22 becomes a warning once encrypted or tokenized, and info once also security reviewed."],
        "examples": {
            "flow_controls": "flow_controls:\n  - {source: <source-id>, target: <target-id>, type: flow, encryption: TLS 1.3, security_reviewed: SR-42}",
            "add_relationships": '{"add_relationships": [{"source": "<source-id>", "type": "flow", "target": "<target-id>", '
                                 '"attributes": {"tokenized": true, "security_reviewed": true}}]}'},
    }


def explain_rule(rule_id) -> dict:
    """What a PF rule checks, its default severity, section and decision pack signal, how to read its severities and how to
    clear it; rich detail for PF-22. Case-insensitive; an unknown id is {ok: False, error, valid_rules}."""
    rule = str(rule_id or "").strip().upper()
    if rule not in RULE_SEVERITY:
        return {"ok": False, "error": f"unknown rule id {str(rule_id)!r}; valid preflight rule ids: {', '.join(RULE_IDS)} "
                                      "(run `rules` with no id to list the rule pack)", "valid_rules": list(RULE_IDS)}
    result = {"ok": True, "rule": rule, "command": "preflight", "default_severity": RULE_SEVERITY[rule], "section": RULE_SECTION[rule],
              "signal": RULE_SIGNAL[rule], "checks": RULE_BASIS[rule],
              "severity_levels": [{"severity": RULE_SEVERITY[rule], "when": RULE_BASIS[rule]}], "remediation": [RULE_REMEDIATION[rule]] if rule in RULE_REMEDIATION else []}
    if rule == "PF-22":
        result.update(_pf22_details())
    return result


def format_rule_explanation_markdown(result: dict) -> str:
    """An explain_rule result as Markdown."""
    lines = [f"# {result['rule']} ({result['command']})", "", f"**Checks:** {result['checks']}", "",
             f"- Default severity: {result['default_severity']}", f"- Section: {result['section'] or 'cross-cutting'}"]
    if result["signal"]:
        lines.append(f"- Decision pack signal: {result['signal']}")
    if result.get("evaluated_attributes"):
        lines += ["", "## Evaluated relationship attributes", "", "| Attribute | Also read as | Meaning |", "|---|---|---|"]
        lines += [f"| `{a['attribute']}` | {', '.join(f'`{k}`' for k in a['aliases'] if k != a['attribute'])} | {a['meaning']} |"
                  for a in result["evaluated_attributes"]]
        lines += ["", f"Read from {result['where_read']}.", "", "## Accepted values", ""]
        lines += [f"- **{k.replace('_', '-')}**: {v}" for k, v in result["accepted_values"].items()]
    lines += ["", "## Severity", "", "| Severity | When |", "|---|---|"] + [f"| {s['severity']} | {s['when']} |" for s in result["severity_levels"]]
    lines += ["", "## Remediation", ""] + [f"{i}. {step}" for i, step in enumerate(result["remediation"], 1)]
    for name, example in (result.get("examples") or {}).items():
        lines += ["", f"Example (`{name}`):", "", "```" + ("yaml" if name == "flow_controls" else "json"), example, "```"]
    return "\n".join(lines) + "\n"

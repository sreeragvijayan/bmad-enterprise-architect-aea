#!/usr/bin/env python3
"""aea_ci: the v2.1 CI and agent context layer for the aea architecture model.

Three pure functions sit on top of the checks aea_model.py already runs:

  findings_to_sarif   turns check findings into a SARIF 2.1.0 log, so a code host can show them as PR annotations
  run_pr_check_core   the deterministic PR gate: every `check` rule, plus (with a baseline snapshot) the material
                      changes since then and the ADRs those changes put up for review; `ok` is the pass/fail verdict
  query_touches       a small, size-capped context slice about the elements a change touches, for a delivery agent
                      (ids, types, gaps, trust zones, one hop of neighbours, governing ADRs and their dispensations,
                      the Principles and Constraints in play, and evidence warnings), never prose or diagrams

`aea_model.py pr-check` and `aea_model.py query` wrap them. Every function here is pure: it reads what it is given and
returns sorted data, never printing, exiting or writing a file.

`core` is the aea_model namespace (its helper functions and constants), bound once by `bind` so this module never
imports aea_model. Standard library only.
"""

from __future__ import annotations

import copy
import json
from pathlib import PurePath

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"
TOOL_NAME = "bmad-aea"
TOOL_URI = "https://github.com/sreeragvijayan/bmad-enterprise-architect-aea"
SARIF_LEVELS = {"error": "error", "warning": "warning", "info": "note"}
SEVERITIES = ("error", "warning", "info")
SEVERITY_RANK = {"error": 0, "warning": 1, "info": 2}
SRCROOT = "%SRCROOT%"
FINDING_CORE_KEYS = ("severity", "rule", "message", "file")
PR_CHECK_FORMATS = ("json", "sarif", "text")
QUERY_FORMATS = ("json", "md")
DEFAULT_MAX_BYTES = 2048
PRINCIPLE_TYPES = ("Principle", "Constraint")
NAME_TRIM = 24  # characters kept of a Principle or Constraint name when the slice is over budget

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


def _json_safe(value):
    """A value json.dumps writes as-is: dates as ISO text, tuples and sets as sorted or ordered lists."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, set):
        return sorted(_json_safe(v) for v in value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _compact(data) -> str:
    return json.dumps(data, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def _size(data) -> int:
    return len(_compact(data).encode("utf-8"))


def _finding_sort_key(f: dict) -> tuple:
    return (SEVERITY_RANK.get(f.get("severity"), 9), str(f.get("file") or ""), str(f.get("rule")), str(f.get("element") or f.get("adr") or f.get("relationship") or ""), str(f.get("message")))


def count_severities(findings) -> dict:
    return {s: sum(1 for f in findings if f.get("severity") == s) for s in SEVERITIES}


# ---------------------------------------------------------------- SARIF 2.1.0


def _uri(file, repo_root=None) -> str:
    """The finding's file as a forward-slash URI, relative to `repo_root` when it lies under it."""
    text = str(file).replace("\\", "/")
    if repo_root is not None:
        root = str(repo_root).replace("\\", "/").rstrip("/")
        if root and text.lower().startswith(root.lower() + "/"):
            text = text[len(root) + 1:]
    return text


def _root_uri(repo_root) -> str:
    text = str(repo_root).replace("\\", "/").rstrip("/") + "/"
    path = PurePath(str(repo_root))
    if path.is_absolute() or (len(text) > 1 and text[1] == ":"):
        return "file:///" + text.lstrip("/")
    return text


def findings_to_sarif(findings, tool_version: str = "3.1.3", repo_root=None, run_properties=None) -> dict:
    """A SARIF 2.1.0 log of `findings` (aea finding dicts: severity, rule, message, and file, element, relationship, adr
    and the like where known). One run, tool `bmad-aea`; each rule seen once in `rules`, sorted by id; each finding a
    result whose level maps error -> error, warning -> warning, info -> note, its `file` (forward slashes, relative to
    `repo_root` when given) the artifact location, and every other key it carries kept under `properties`. Results
    are sorted by file, rule, level, element and message, so the same findings always give the same log. A mapping
    `run_properties` (v2.6; preflight passes its assessment) becomes the run's `properties` bag; None leaves the log as
    before. A finding a v3.1 local dispensation covers (`dispensation` and `dispensed_from`) keeps its original level and
    carries an accepted external `suppressions` entry."""
    findings = [f for f in (findings or []) if isinstance(f, dict)]
    rule_ids = sorted({str(f.get("rule") or "aea") for f in findings})
    worst = {}
    for f in findings:
        rid = str(f.get("rule") or "aea")
        sev = f.get("dispensed_from") if isinstance(f.get("dispensation"), dict) and f.get("dispensed_from") in SARIF_LEVELS else f.get("severity")
        sev = sev if sev in SARIF_LEVELS else "warning"
        if rid not in worst or SEVERITY_RANK[sev] < SEVERITY_RANK[worst[rid]]:
            worst[rid] = sev
    rules = [{"id": rid, "name": rid, "shortDescription": {"text": f"aea rule `{rid}`"},
              "defaultConfiguration": {"level": SARIF_LEVELS[worst[rid]]}} for rid in rule_ids]
    index = {rid: i for i, rid in enumerate(rule_ids)}
    results = []
    for f in findings:
        rid = str(f.get("rule") or "aea")
        dispensed = isinstance(f.get("dispensation"), dict) and f.get("dispensed_from") in SARIF_LEVELS
        level = SARIF_LEVELS.get(f.get("dispensed_from") if dispensed else f.get("severity"), "warning")
        result = {"ruleId": rid, "ruleIndex": index[rid], "level": level, "message": {"text": str(f.get("message") or rid)}}
        if f.get("file"):
            location = {"artifactLocation": {"uri": _uri(f["file"], repo_root)}}
            if repo_root is not None:
                location["artifactLocation"]["uriBaseId"] = SRCROOT
            result["locations"] = [{"physicalLocation": location}]
        logical = f.get("element") or f.get("adr") or f.get("relationship")
        if logical:
            kind = "element" if f.get("element") else "adr" if f.get("adr") else "relationship"
            result.setdefault("locations", [{}])[0]["logicalLocations"] = [{"name": str(logical), "kind": kind}]
        props = {k: _json_safe(v) for k, v in sorted(f.items()) if k not in FINDING_CORE_KEYS and v is not None}
        if props:
            result["properties"] = props
        if dispensed:  # v3.1: a locally dispensed finding keeps its level and is reported as an accepted suppression
            d = f["dispensation"]
            result["suppressions"] = [{"kind": "external", "status": "accepted",
                                       "justification": f"{d.get('id')} (owner {d.get('owner')}, expires {d.get('expires')}): {d.get('rationale')}"}]
        results.append(result)
    results.sort(key=lambda r: (r.get("locations", [{}])[0].get("physicalLocation", {}).get("artifactLocation", {}).get("uri", ""),
                                r["ruleId"], r["level"], _compact(r.get("properties", {})), r["message"]["text"]))
    run = {"tool": {"driver": {"name": TOOL_NAME, "version": str(tool_version), "informationUri": TOOL_URI, "rules": rules}},
           "columnKind": "unicodeCodePoints", "results": results}
    if repo_root is not None:
        run["originalUriBaseIds"] = {SRCROOT: {"uri": _root_uri(repo_root)}}
    if isinstance(run_properties, dict) and run_properties:
        run["properties"] = _json_safe(run_properties)
    return {"$schema": SARIF_SCHEMA, "version": SARIF_VERSION, "runs": [run]}


# ---------------------------------------------------------------- pr-check


def run_pr_check_core(model, pack, baseline_state=None, strict: bool = False, today=None, findings=None) -> dict:
    """The PR gate verdict for a loaded model: every check `check` runs (schema, rule pack, gaps, initiatives, flows,
    dispensations, evidence and ADRs), added to `findings` (the load-time findings `load` returned, if any). With a
    `baseline_state` (a `snapshot` JSON mapping), the elements changed materially since then are listed and each
    accepted or reaffirmed ADR governing one is flagged `adr-review-required` (warning). Findings on read-only upstream
    includes that are not errors are left out, as `check` leaves them out of its verdict.

    `ok` is False when any error is found, or with `strict` when any warning is; True otherwise. Returns {ok, strict,
    counts, findings} plus, with a baseline, {material_changes, adrs_requiring_review}; findings sorted by severity,
    file, rule, subject and message."""
    today = core.aea_adr.resolve_today(today) if today is not None else None
    found = [dict(f) for f in (findings or [])]
    core.run_checks(model, pack, None, found, today=today)
    adrs_requiring_review = None
    material = None
    if baseline_state is not None:
        after = core.state_of(model)
        material = core.detect_material_changes(baseline_state, after)
        adrs_requiring_review = core.flag_adrs_for_review(model, baseline_state, today)
        # the overdue-review_date flags are already in `found` (validate_adrs); add only the material-change ones
        found += [f for f in adrs_requiring_review if f.get("trigger") == "material-change"]
    if hasattr(core, "split_upstream_findings") and getattr(model, "includes", None):
        found, _ = core.split_upstream_findings(model, found)
    found = sorted((_json_safe(f) for f in found), key=_finding_sort_key)
    counts = count_severities(found)
    ok = counts["error"] == 0 and not (strict and counts["warning"] > 0)
    result = {"ok": ok, "strict": bool(strict), "counts": counts, "findings": found}
    if baseline_state is not None:
        result["material_changes"] = _json_safe(material)
        result["adrs_requiring_review"] = sorted((_json_safe(f) for f in adrs_requiring_review), key=_finding_sort_key)
    return result


def pr_check_text(result: dict) -> str:
    """A plain-text summary of a pr-check result, one line a finding."""
    c = result["counts"]
    lines = [f"aea pr-check: {'PASS' if result['ok'] else 'FAIL'}{' (strict)' if result.get('strict') else ''} - "
             f"{c['error']} error(s), {c['warning']} warning(s), {c['info']} info"]
    for f in result["findings"]:
        subject = f.get("element") or f.get("adr") or f.get("relationship") or ""
        where = f.get("file") or ""
        lines.append(f"  {f['severity'].upper():7} {f['rule']}" + (f" [{subject}]" if subject else "") + (f" {where}" if where else "") + f": {f['message']}")
    if "material_changes" in result:
        lines.append(f"material changes since baseline: {len(result['material_changes'])}")
        for eid, reasons in result["material_changes"].items():
            lines.append(f"  {eid}: {', '.join(reasons)}")
        lines.append(f"ADRs requiring review: {len(result['adrs_requiring_review'])}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- query --touches


def _ids(value) -> list:
    if isinstance(value, str):
        return [value]
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _zone(el: dict):
    if hasattr(core, "own_zone"):
        return core.own_zone(el)
    attrs = el.get("attributes") if isinstance(el.get("attributes"), dict) else {}
    return attrs.get("trust_zone") or el.get("trust_zone")


def _neighbours(model, eid: str) -> list:
    seen = set()
    for r in getattr(model, "relationships", None) or []:
        if not isinstance(r, dict):
            continue
        if r.get("source") == eid:
            seen.add((str(r.get("target")), str(r.get("type")), "out"))
        if r.get("target") == eid:
            seen.add((str(r.get("source")), str(r.get("type")), "in"))
    return [{"id": i, "rel": t, "dir": d} for i, t, d in sorted(seen)]


def _dispensation_state(elements: dict, label: str, today) -> str:
    """active, requested, expired or closed (aea_adr.dispensation_status) for the dispensation an ADR cites (the most
    favourable when several match), missing when none of the model's dispensations is cited by it."""
    adr = core.aea_adr
    cited = adr.dispensations_cited(elements, label)
    if not cited:
        return "missing"
    states = {adr.dispensation_status(elements[c], today)["state"] for c in cited}
    return next(s for s in ("active", "requested", "expired", "closed") if s in states)


def query_touches(model, touched_ids, max_bytes: int = DEFAULT_MAX_BYTES, today=None) -> dict:
    """A compact context slice about the elements `touched_ids` names, for a delivery agent about to change them:

    - elements: per found element {id, type, name, layer, gap?, trust_zone?, evidence?, validation?, neighbors}, the
      neighbors one hop away as sorted {id, rel, dir: in | out};
    - adrs: ADRs whose `governs` names a touched element {id, title, status, dispensation?, dispensation_state?,
      conflicts_with?};
    - constraints_and_principles: Principles and Constraints one hop from a touched element or named by those ADRs
      (`principles`, `conflicts_with`) {id, type, name, code?};
    - evidence_alerts: evidence findings on the touched elements and the relationships they are an end of;
    - missing_ids: requested ids the model lacks (never an error).

    Ids are deduplicated and sorted. The slice is serialised compactly (sorted keys, no spaces); when that is over
    `max_bytes` (UTF-8), it is trimmed in a fixed order until it fits: neighbors per element, then evidence alert
    details (kept as counts by rule), then Principle and Constraint names, then element and ADR names, and as a last
    resort a minimal {ok, truncated, touched, bytes}. `truncated` says whether anything was cut and `bytes` is the
    serialised size of the dict returned."""
    today = core.aea_adr.resolve_today(today)
    wanted = sorted({str(i).strip() for i in (touched_ids or []) if str(i).strip()})
    elements = core.aea_adr.elements_of(model)
    found = [i for i in wanted if i in elements]
    missing = [i for i in wanted if i not in elements]
    touched = set(found)

    rows = []
    for eid in found:
        el = elements[eid]
        row = {"id": eid, "type": el.get("type"), "name": el.get("name", ""), "layer": el.get("_layer") or el.get("layer")}
        for key, value in (("gap", el.get("gap")), ("trust_zone", _zone(el)), ("evidence", el.get("evidence")), ("validation", el.get("validation"))):
            if value not in (None, ""):
                row[key] = _json_safe(value)
        row["neighbors"] = _neighbours(model, eid)
        rows.append(row)

    adrs, referenced = [], set()
    for adr in core.aea_adr.adrs_of(model):
        if not isinstance(adr, dict) or not touched.intersection(_ids(adr.get("governs"))):
            continue
        item = {"id": adr.get("id"), "title": adr.get("title", ""), "status": adr.get("status")}
        if isinstance(adr.get("dispensation"), str) and adr["dispensation"].strip():
            item["dispensation"] = adr["dispensation"]
            item["dispensation_state"] = _dispensation_state(elements, adr["dispensation"], today)
        conflicts = sorted(set(_ids(adr.get("conflicts_with"))))
        if conflicts:
            item["conflicts_with"] = conflicts
        referenced.update(_ids(adr.get("principles")))
        referenced.update(conflicts)
        adrs.append(item)
    adrs.sort(key=lambda a: core.aea_adr.adr_sort_key(a.get("id")))

    linked = {n["id"] for row in rows for n in row["neighbors"]} | referenced
    principles = []
    for pid in sorted(linked - touched):
        el = elements.get(pid)
        if not isinstance(el, dict) or el.get("type") not in PRINCIPLE_TYPES:
            continue
        item = {"id": pid, "type": el["type"], "name": el.get("name", "")}
        attrs = el.get("attributes") if isinstance(el.get("attributes"), dict) else {}
        code = el.get("code") if el.get("code") not in (None, "") else attrs.get("code")
        if code not in (None, ""):
            item["code"] = _json_safe(code)
        principles.append(item)

    rel_labels = {core.aea_evidence.relationship_label(r) for r in getattr(model, "relationships", None) or []
                  if isinstance(r, dict) and (r.get("source") in touched or r.get("target") in touched)}
    alerts = []
    if touched:
        for f in core.validate_evidence(model, today=today):
            if f.get("element") in touched or f.get("relationship") in rel_labels:
                alert = {"severity": f["severity"], "rule": f["rule"], "message": f["message"]}
                alert.update({k: f[k] for k in ("element", "relationship") if f.get(k)})
                alerts.append(alert)

    result = {"ok": not missing, "touched": wanted, "missing_ids": missing, "elements": rows, "adrs": adrs,
              "constraints_and_principles": principles, "evidence_alerts": alerts, "truncated": False}
    return _fit(result, max_bytes)


def _with_bytes(result: dict) -> dict:
    """`result` with `bytes` set to its own serialised size (the count includes the `bytes` field itself)."""
    result["bytes"] = 0
    for _ in range(4):
        size = _size(result)
        if size == result["bytes"]:
            break
        result["bytes"] = size
    return result


def _fits(result: dict, max_bytes: int) -> bool:
    return _with_bytes(result)["bytes"] <= max_bytes


def _fit(result: dict, max_bytes: int) -> dict:
    """Trim `result` deterministically until its compact serialisation is at most `max_bytes`."""
    if _fits(result, max_bytes):
        return result
    out = copy.deepcopy(result)
    out["truncated"] = True
    # 1. neighbors per element: the same cap for every element, lowered one at a time; omitted counts are kept
    full = {row["id"]: row["neighbors"] for row in out["elements"]}
    for cap in range(max((len(n) for n in full.values()), default=0) - 1, -1, -1):
        for row in out["elements"]:
            kept = full[row["id"]][:cap]
            row["neighbors"] = kept
            omitted = len(full[row["id"]]) - len(kept)
            if omitted:
                row["neighbors_omitted"] = omitted
        if _fits(out, max_bytes):
            return out
    # 2. evidence alert details become counts by rule
    if isinstance(out["evidence_alerts"], list) and out["evidence_alerts"]:
        by_rule = {}
        for a in out["evidence_alerts"]:
            by_rule[a["rule"]] = by_rule.get(a["rule"], 0) + 1
        out["evidence_alerts"] = {"count": sum(by_rule.values()), "by_rule": dict(sorted(by_rule.items()))}
        if _fits(out, max_bytes):
            return out
    # 3. Principle and Constraint names: shortened, then dropped
    for trim in (NAME_TRIM, 0):
        for item in out["constraints_and_principles"]:
            if trim:
                if len(item.get("name", "")) > trim:
                    item["name"] = item["name"][:trim - 1] + "…"
            else:
                item.pop("name", None)
        if _fits(out, max_bytes):
            return out
    # 4. element names, ADR titles and neighbors_omitted detail
    for row in out["elements"]:
        row.pop("name", None)
    for adr in out["adrs"]:
        adr.pop("title", None)
    if _fits(out, max_bytes):
        return out
    # 5. lists cut to ids: Principles and Constraints, then ADRs, then elements
    out["constraints_and_principles"] = [p["id"] for p in out["constraints_and_principles"]]
    if _fits(out, max_bytes):
        return out
    out["adrs"] = [{"id": a.get("id"), "status": a.get("status")} for a in out["adrs"]]
    if _fits(out, max_bytes):
        return out
    out["elements"] = [{k: row[k] for k in ("id", "type", "gap", "trust_zone") if k in row} for row in out["elements"]]
    if _fits(out, max_bytes):
        return out
    minimal = {"ok": result["ok"], "truncated": True, "touched": result["touched"]}
    if result["missing_ids"]:
        minimal["missing_ids"] = result["missing_ids"]
        if not _fits(minimal, max_bytes):
            minimal.pop("missing_ids")
    return _with_bytes(minimal)


def query_markdown(result: dict) -> str:
    """The context slice as terse Markdown (the same content as the JSON, for pasting into an agent prompt)."""
    lines = [f"# aea context: {', '.join(result.get('touched', []))}" + (" (truncated)" if result.get("truncated") else "")]
    if result.get("missing_ids"):
        lines.append(f"- missing: {', '.join(result['missing_ids'])}")
    for row in result.get("elements", []):
        if isinstance(row, str):
            lines.append(f"- {row}")
            continue
        extras = ", ".join(f"{k} {row[k]}" for k in ("layer", "gap", "trust_zone", "evidence", "validation") if row.get(k))
        lines.append(f"## {row['id']} ({row.get('type')})" + (f" {row['name']}" if row.get("name") else ""))
        if extras:
            lines.append(f"- {extras}")
        for n in row.get("neighbors", []):
            lines.append(f"- {'->' if n['dir'] == 'out' else '<-'} {n['rel']} {n['id']}")
        if row.get("neighbors_omitted"):
            lines.append(f"- (+{row['neighbors_omitted']} more neighbors)")
    if result.get("adrs"):
        lines.append("## ADRs")
        for a in result["adrs"]:
            text = f"- {a.get('id')} [{a.get('status')}]" + (f" {a['title']}" if a.get("title") else "")
            if a.get("dispensation"):
                text += f"; dispensation {a['dispensation']} ({a.get('dispensation_state')})"
            if a.get("conflicts_with"):
                text += f"; conflicts with {', '.join(a['conflicts_with'])}"
            lines.append(text)
    if result.get("constraints_and_principles"):
        lines.append("## Principles and constraints")
        for p in result["constraints_and_principles"]:
            if isinstance(p, str):
                lines.append(f"- {p}")
            else:
                lines.append(f"- {p['id']} ({p['type']})" + (f" {p['code']}" if p.get("code") else "") + (f": {p['name']}" if p.get("name") else ""))
    alerts = result.get("evidence_alerts")
    if alerts:
        lines.append("## Evidence alerts")
        if isinstance(alerts, dict):
            lines += [f"- {rule}: {n}" for rule, n in alerts["by_rule"].items()]
        else:
            lines += [f"- {a['severity']} {a['rule']} [{a.get('element') or a.get('relationship')}]: {a['message']}" for a in alerts]
    return "\n".join(lines) + "\n"

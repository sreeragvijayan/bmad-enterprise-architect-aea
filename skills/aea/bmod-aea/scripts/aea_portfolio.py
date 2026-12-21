#!/usr/bin/env python3
"""aea_portfolio: the application portfolio, traceability and business case views of `aea_model.py`.

`time_disposition` sorts every application (ArchiMate® Application Component) into Gartner's TIME model (Tolerate,
Invest, Migrate, Eliminate) by deterministic rules (`TIME_RULES`) read from what the model already holds, and
`time_counts` sums them. `element_zones` places each element in a trust zone (stated, from a linked Location or carried
along placement relationships) and `trust_zone_crossings` lists the interfaces, services and data flows that cross a zone
boundary, with their encryption, review, sensitivity and risk. `traceability` walks each Driver, Goal, Requirement and
Constraint (`TRACE_ROWS`) down the motivation line of sight to the architecture realizing it, the Gaps and the Work
Packages delivering it. `business_case` reads the enterprise and initiative business cases and each Work Package's cost
(`amount_value`, `money`), benefit and readiness (`readiness_class`), rolled up by Plateau and by initiative. The views
portfolio-time.md, traceability.md and business-case.md are rendered here; `GAP_MATRIX_TYPES` and `GAP_MATRIX_MAX` size
the gap analysis matrix that `RulePack.gap_types` and `render_gap_analysis` read.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every public
name here, so `aea_model.time_disposition`, `core.trust_zone_crossings` (aea_audit.py, aea_decision.py), `core.business_case`
and `core.traceability` (aea_gates.py), `render`, `publish` and the CLI work as before.
"""

from __future__ import annotations

import re
from collections import defaultdict, deque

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


# ---------------------------------------------------------------- gap analysis matrix

GAP_MATRIX_TYPES = ("Business Capability", "Value Stream", "Organization Unit", "Business Service", "Function", "Process")
GAP_MATRIX_MAX = 15  # beyond this many assessed elements of one type, a list reads better than a matrix


# ---------------------------------------------------------------- application TIME disposition and trust-zone crossings

# Gartner's TIME model sorts an application portfolio into Tolerate, Invest, Migrate and Eliminate. aea derives the
# disposition from what the model already holds, by the first of these rules that applies; nothing new is required.
TIME_DISPOSITIONS = ("Tolerate", "Invest", "Migrate", "Eliminate")
TIME_OVERRIDE_KEY = "time_disposition"  # optional, on the element or under its `attributes`; never required
TIME_OVERRIDE_WORDS = {"t": "Tolerate", "tolerate": "Tolerate", "i": "Invest", "invest": "Invest",
                       "m": "Migrate", "migrate": "Migrate", "e": "Eliminate", "eliminate": "Eliminate"}
LIFECYCLE_KEYS = ("lifecycle", "lifecycle_status", "status")
RETIRING_WORDS = {"retire", "retiring", "retired", "to be retired", "sunset", "sunsetting", "sunsetted", "decommission", "decommissioning",
                  "decommissioned", "end of life", "end-of-life", "eol", "deprecated", "phase out", "phase-out", "phasing out", "phased out", "obsolete"}
SUCCEEDS_LABELS = {"replaces", "supersedes", "retires", "succeeds"}  # on a relationship from the successor to the application it replaces
SUCCEEDED_BY_LABELS = {"replaced by", "superseded by", "migrates to", "migrated to", "succeeded by"}  # from the application to its successor
TIME_RULES = (
    ("TIME-1", "as stated", "An explicit `time_disposition` (tolerate, invest, migrate or eliminate; or T, I, M or E), on the element or under its "
                            "`attributes`, wins. It is optional and never required; an unrecognized value is ignored and reported."),
    ("TIME-2", "Migrate", "Retiring (`gap: eliminated`, or a `lifecycle`, `lifecycle_status` or `status` such as retiring, sunset, decommissioned, "
                          "end of life or deprecated) and a successor exists: another application, not itself retiring, that replaces it "
                          "(a relationship labelled replaces, supersedes, retires or succeeds from it, or replaced by, superseded by, migrates to "
                          "or succeeded by towards it), or that is `new` or `enhanced` and realizes something this application realizes."),
    ("TIME-3", "Eliminate", "Retiring, with no successor: switched off without a replacement."),
    ("TIME-4", "Migrate", "Not marked retiring, but another application replaces it by one of the labels in TIME-2."),
    ("TIME-5", "Invest", "`gap: new` or `gap: enhanced`: the target builds or extends it."),
    ("TIME-6", "Invest", "`target_maturity` above `baseline_maturity` on the application itself."),
    ("TIME-7", "Tolerate", "Otherwise: `gap: unchanged` or not assessed, no maturity uplift and no retirement signal; kept as it is."),
)
TRUST_ZONE_KEYS = ("trust_zone", "zone", "security_zone", "network_zone")  # the keys the deployment diagram reads
CROSSING_TYPES = ("flow", "triggering", "serving", "access")
ENCRYPTION_KEYS = ("encrypted", "encryption", "tls", "mtls", "in_transit_encryption", "encryption_in_transit")
REVIEW_KEYS = ("security_review", "reviewed", "review", "review_status", "security_reviewed")
_TOKENIZATION_KEYS = ("tokenized", "tokenised", "tokenization", "tokenisation")  # v3.1.4: a data-protection control alongside encryption
CLASSIFICATION_KEYS = ("classification", "data_classification", "sensitivity")
YES_WORDS = {"true", "yes", "y", "on", "required", "enforced", "enabled", "approved", "passed", "pass", "done", "complete", "completed", "reviewed", "signed off"}
NO_WORDS = {"false", "no", "n", "off", "none", "plaintext", "plain text", "unencrypted", "disabled", "pending", "open", "not reviewed", "failed", "fail", "rejected", "tbd"}
# v3.1.5: the protocols and ciphers `ingest-decision` `flow_controls` accepts as `encryption` text, alone or with a version (TLS 1.3, AES-256)
_CONTROL_PROTOCOL_WORDS = ("tls", "mtls", "ssl", "https", "ipsec", "ssh", "sftp", "aes", "pgp", "gpg", "vpn", "wireguard", "kms")
SENSITIVE_WORDS = ("confidential", "restricted", "secret", "sensitive", "pii", "personal", "pci", "cardholder", "special category")
CROSSING_RISKS = ("high", "medium", "low")
INFRA_TYPES = ("Node", "Device", "System Software")


def is_application(model: core.Model, pack: core.RulePack, eid: str) -> bool:
    return core.archimate_type(model.elements[eid], pack) == "Application Component"


def stated_value(el: dict, keys: tuple):
    """The first of `keys` on the element itself or under its `attributes`, as stripped lower-case text."""
    values = core.attributes_of(el)
    for key in keys:
        for source in (el, values):
            value = source.get(key)
            if value not in (None, "", [], {}):
                return core.attribute_value(value).strip().lower()
    return None


def retiring_signal(el: dict) -> str | None:
    if el.get("gap") == "eliminated":
        return "`gap: eliminated`"
    word = stated_value(el, LIFECYCLE_KEYS)
    return f"lifecycle {word!r}" if word in RETIRING_WORDS else None


def application_successors(model: core.Model, pack: core.RulePack, apps: list[str]) -> tuple[dict, dict]:
    """For each application: the applications that replace it by label, and those (new or enhanced) that realize
    something it realizes. Applications that are themselves retiring never count as successors."""
    by_label, by_overlap = defaultdict(set), defaultdict(set)
    app_set = set(apps)
    retiring = {a for a in apps if retiring_signal(model.elements[a])}
    realizes = defaultdict(set)
    for rel in model.relationships:
        s, t, label = rel.get("source"), rel.get("target"), str(rel.get("label") or "").strip().lower()
        if s in app_set and t in app_set and s != t:
            if label in SUCCEEDS_LABELS and s not in retiring:
                by_label[t].add(s)
            elif label in SUCCEEDED_BY_LABELS and t not in retiring:
                by_label[s].add(t)
        if s in app_set and t in model.elements and rel.get("type") == "realization" and core.archimate_type(model.elements[t], pack) not in core.IMPLEMENTATION_TYPES \
                and model.elements[t].get("_layer") != "motivation":
            realizes[s].add(t)
    for a in apps:
        for b in apps:
            if a != b and b not in retiring and model.elements[b].get("gap") in ("new", "enhanced") and realizes[a] & realizes[b]:
                by_overlap[a].add(b)
    return by_label, by_overlap


def number_or_none(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def time_disposition(model: core.Model, pack: core.RulePack) -> list[dict]:
    """Each application (ArchiMate® Application Component, logical or physical) with its TIME disposition, the rule
    that decided it (TIME_RULES) and why: id, name, type, gap, disposition, rule, basis, successors, capabilities it
    realizes, owners and, when stated, an override that was not recognized. Deterministic: rules apply in order."""
    apps = sorted((e for e in model.elements if is_application(model, pack, e)), key=lambda e: (core.name(model, e), e))
    by_label, by_overlap = application_successors(model, pack, apps)
    owned = core.owners(model, pack)
    rows = []
    for eid in apps:
        el = model.elements[eid]
        values = core.attributes_of(el)
        override = stated_value(el, (TIME_OVERRIDE_KEY,))
        retiring = retiring_signal(el)
        successors = sorted(by_label[eid] | by_overlap[eid], key=lambda e: (core.name(model, e), e))
        low, high = number_or_none(values.get("baseline_maturity")), number_or_none(values.get("target_maturity"))
        note = None
        if override in TIME_OVERRIDE_WORDS:
            disposition, rule, basis = TIME_OVERRIDE_WORDS[override], "TIME-1", f"stated `time_disposition: {override}`"
        else:
            if override is not None:
                note = f"`time_disposition: {override}` is not tolerate, invest, migrate or eliminate; ignored"
            if retiring and successors:
                disposition, rule = "Migrate", "TIME-2"
                basis = f"{retiring}; succeeded by " + ", ".join(core.name(model, s) for s in successors)
            elif retiring:
                disposition, rule, basis = "Eliminate", "TIME-3", f"{retiring}; no successor in the model"
            elif by_label[eid]:
                disposition, rule = "Migrate", "TIME-4"
                basis = "replaced by " + ", ".join(core.name(model, s) for s in sorted(by_label[eid], key=lambda e: (core.name(model, e), e)))
            elif el.get("gap") in ("new", "enhanced"):
                disposition, rule, basis = "Invest", "TIME-5", f"`gap: {el['gap']}`"
            elif low is not None and high is not None and high > low:
                disposition, rule, basis = "Invest", "TIME-6", f"maturity {low:g} to {high:g}"
            else:
                disposition, rule = "Tolerate", "TIME-7"
                basis = "`gap: unchanged`" if el.get("gap") == "unchanged" else "gap not assessed"
        capabilities = sorted({t for rel in model.relationships if rel.get("source") == eid and rel.get("type") == "realization"
                               for t in [rel.get("target")] if t in model.elements and core.archimate_type(model.elements[t], pack) == "Capability"},
                              key=lambda e: (core.name(model, e), e))
        app_owners = [o for c in capabilities for o in owned.get(c, [])]
        app_owners += [rel["source"] for rel in model.relationships if rel.get("target") == eid and rel.get("label") == "owns" and rel.get("source") in model.elements]
        owner_names = list(dict.fromkeys(core.name(model, o) for o in app_owners))
        if isinstance(values.get("owner"), str) and values["owner"] not in owner_names:
            owner_names.append(values["owner"])
        rows.append({"id": eid, "name": core.name(model, eid), "type": el["type"], "gap": el.get("gap"), "disposition": disposition, "rule": rule,
                     "basis": basis, "successors": successors, "capabilities": capabilities, "owners": owner_names, "note": note})
    return rows


def time_counts(rows: list[dict]) -> dict:
    return {d: sum(1 for r in rows if r["disposition"] == d) for d in TIME_DISPOSITIONS}


def own_zone(el: dict):
    values = core.attributes_of(el)
    zone = next((values[k] for k in TRUST_ZONE_KEYS if k in values), None)
    return core.attribute_value(zone) if zone is not None else None


def element_zones(model: core.Model, pack: core.RulePack) -> dict[str, tuple[str, str]]:
    """Each element's trust zone and how it is known: stated (`trust_zone`, `zone`, `security_zone` or
    `network_zone`), from a linked Location, or carried along placement relationships from what hosts it: a Node,
    Device or System Software from the infrastructure that composes it, an Artifact or Technology Function from the
    infrastructure assigned to it, what infrastructure, an Artifact or a Technology Function realizes, an application
    from the application realizing it or, failing those, from a Technology Service serving it, and an application's
    interfaces, services, functions and data from the application. Where two zones reach one element, the first by
    name is taken and the other recorded. Nothing is guessed beyond these relationships."""
    kind = {e: core.archimate_type(el, pack) for e, el in model.elements.items()}
    zones: dict[str, tuple[str, str]] = {}
    for eid, el in model.elements.items():
        zone = own_zone(el)
        if zone:
            zones[eid] = (zone, "stated")
    for rel in model.relationships:  # a Location linked either way, as the deployment diagram reads it
        s, t = rel.get("source"), rel.get("target")
        if s in model.elements and t in model.elements:
            for near, far in ((s, t), (t, s)):
                if kind[far] == "Location" and near not in zones and kind[near] not in core.IMPLEMENTATION_TYPES and model.elements[near].get("_layer") != "motivation":
                    zones[near] = (core.name(model, far), f"located at {core.name(model, far)}")
    hosting = INFRA_TYPES + ("Artifact", "Technology Function")
    app_parts = ("Application Interface", "Application Service", "Application Function", "Application Process", "Application Event", "Data Object")

    def placement(rel: dict) -> tuple[str, str, int] | None:
        """(from, to, tier) when `to` takes its zone from `from`: tier 1 hosting and composition, tier 2 serving."""
        s, t, typ = rel.get("source"), rel.get("target"), rel.get("type")
        if s not in model.elements or t not in model.elements or s == t:
            return None
        ks, kt = kind[s], kind[t]
        if typ in ("composition", "aggregation") and ks in INFRA_TYPES and kt in INFRA_TYPES:
            return s, t, 1
        if typ == "assignment" and ks in INFRA_TYPES and kt in ("Artifact", "Technology Function", "System Software"):
            return s, t, 1
        if typ == "realization" and ks in hosting and kt in ("Technology Service", "Application Component", "Data Object", "Technology Interface"):
            return s, t, 1
        if typ == "realization" and ks == "Application Component" and kt == "Application Component":
            return s, t, 1
        if typ in ("composition", "aggregation", "assignment", "realization") and ks == "Application Component" and kt in app_parts:
            return s, t, 1
        if typ == "realization" and ks in ("Application Function", "Application Process") and kt == "Application Service":
            return s, t, 1
        if typ in ("composition", "aggregation") and ks == "Data Object" and kt == "Data Object":
            return s, t, 1
        if typ == "serving" and ks == "Technology Service" and kt == "Application Component":
            return s, t, 2
        return None

    edges = [p for p in (placement(r) for r in model.relationships) if p]

    def spread(tier: int) -> bool:
        """One pass placing every unzoned element that a zoned element reaches along a `tier` edge."""
        found = defaultdict(set)
        for s, t, k in edges:
            if k == tier and s in zones and t not in zones:
                found[t].add((zones[s][0], core.name(model, s)))
        for eid, options in found.items():
            zone, via = sorted(options)[0]
            others = sorted({z for z, _ in options} - {zone})
            zones[eid] = (zone, f"via {via}" + (f" (also {', '.join(others)})" if others else ""))
        return bool(found)

    while True:  # hosting and composition first, to a fixed point; a serving Technology Service only for what is left
        while spread(1):
            pass
        if not spread(2):
            return zones


def word_state(value) -> str:
    """yes, no or unknown from an attribute value: booleans, yes and no words, or any other text (a cipher suite, a
    review reference) as yes."""
    if value is None:
        return "unknown"
    if isinstance(value, bool):
        return "yes" if value else "no"
    text = core.attribute_value(value).strip().lower()
    if text in NO_WORDS:
        return "no"
    return "yes" if text else "unknown"


def first_attribute(items: list[dict], keys: tuple):
    for item in items:
        values = core.attributes_of(item)
        for key in keys:
            if key in values:
                return values[key]
            if item.get(key) not in (None, "", [], {}):
                return item[key]
    return None


def _relationship_controls(rel: dict) -> dict:
    """v3.1.4: the flow-level security controls a relationship attests, read as trust_zone_crossings reads them (the first
    ENCRYPTION_KEYS, _TOKENIZATION_KEYS and REVIEW_KEYS value on the relationship or under its `attributes`, through
    word_state's yes and no words): {encryption, tokenized, review: yes | no | unknown, protected: yes when encrypted or
    tokenized, no when stated unencrypted and not tokenized, else unknown, controls: the attested ones by name}. Needs no
    bound `core`, so aea_preflight reads crossings with the very same keys and words."""
    values = rel.get("attributes") if isinstance(rel.get("attributes"), dict) else {}
    values = {str(k): v for k, v in values.items() if v not in (None, "", [], {})}

    def state(keys: tuple) -> str:
        value = next((values[k] if k in values else rel[k] for k in keys if k in values or rel.get(k) not in (None, "", [], {})), None)
        if value is None:
            return "unknown"
        if isinstance(value, bool):
            return "yes" if value else "no"
        text = (core.attribute_value(value) if core is not None else str(value)).strip().lower()
        return "no" if text in NO_WORDS else "yes" if text else "unknown"

    encryption, tokenized, review = state(ENCRYPTION_KEYS), state(_TOKENIZATION_KEYS), state(REVIEW_KEYS)
    protected = "yes" if "yes" in (encryption, tokenized) else "no" if encryption == "no" else "unknown"
    controls = [name for name, s in (("encrypted", encryption), ("tokenized", tokenized), ("security reviewed", review)) if s == "yes"]
    return {"encryption": encryption, "tokenized": tokenized, "review": review, "protected": protected, "controls": controls}


def sensitivity(items: list[dict]) -> str | None:
    value = first_attribute(items, CLASSIFICATION_KEYS)
    if value is not None and any(w in core.attribute_value(value).lower() for w in SENSITIVE_WORDS):
        return core.attribute_value(value)
    for item in items:
        values = core.attributes_of(item)
        for key in ("pci", "pii", "personal_data"):
            if values.get(key) is True:
                return key.upper() if key != "personal_data" else "personal data"
    return None


def trust_zone_crossings(model: core.Model, pack: core.RulePack) -> dict:
    """The interfaces, services and data flows that cross a trust-zone boundary: every `flow`, `triggering`, `serving`
    or `access` relationship whose two ends sit in different zones (element_zones). Each crossing carries its kind
    (interface, service, data flow, data access or trigger), whether it is encrypted and security reviewed (from the
    relationship's `attributes`: encrypted, encryption, tls, mtls...; tokenized (v3.1.4, a data-protection control that
    counts as encryption does); security_review, reviewed, review_status...; _relationship_controls),
    whether it touches sensitive data (a classification such as confidential or PCI on either end or the link), whether
    either end changes (`gap` new, enhanced or eliminated), its flags and a risk: high when stated unencrypted, or when
    encryption is not stated, it is not reviewed and it is gap-affected or touches sensitive data; low when encrypted
    and reviewed; medium otherwise. Also the zones found, and the links with one zoned and one unzoned end among the
    application and technology layers (`unresolved`), which cannot be judged yet."""
    zones = element_zones(model, pack)
    kind = {e: core.archimate_type(el, pack) for e, el in model.elements.items()}
    crossings, unresolved, seen = [], [], set()
    for rel in model.relationships:
        s, t, typ = rel.get("source"), rel.get("target"), rel.get("type")
        if typ not in CROSSING_TYPES or s not in model.elements or t not in model.elements or s == t:
            continue
        if kind[s] in core.IMPLEMENTATION_TYPES or kind[t] in core.IMPLEMENTATION_TYPES or "motivation" in (model.elements[s].get("_layer"), model.elements[t].get("_layer")):
            continue
        key = (s, typ, t, rel.get("label"))
        if key in seen:
            continue
        seen.add(key)
        zs, zt = zones.get(s), zones.get(t)
        if not zs or not zt:
            if (zs or zt) and {model.elements[s].get("_layer"), model.elements[t].get("_layer")} <= {"application", "technology"}:
                unresolved.append({"source": s, "target": t, "type": typ, "zoned": s if zs else t, "zone": (zs or zt)[0]})
            continue
        if zs[0] == zt[0]:
            continue
        if "Interface" in (kind[s] or "") or "Interface" in (kind[t] or ""):
            what = "interface"
        else:
            what = {"flow": "data flow", "access": "data access", "serving": "service", "triggering": "trigger"}[typ]
        controls = _relationship_controls(rel)
        encryption, review, protected = controls["encryption"], controls["review"], controls["protected"]
        sensitive = sensitivity([rel, model.elements[s], model.elements[t]])
        changing = [e for e in (s, t) if model.elements[e].get("gap") in ("new", "enhanced", "eliminated")]
        flags = []
        if protected == "no":
            flags.append("unencrypted")
        elif protected == "unknown":
            flags.append("encryption not stated")
        elif controls["tokenized"] == "yes" and encryption != "yes":
            flags.append("tokenized")
        if review == "no":
            flags.append("review not passed")
        elif review == "unknown":
            flags.append("not reviewed")
        if changing:
            flags.append("gap-affected")
        if sensitive:
            flags.append(f"sensitive data ({sensitive})")
        if protected == "no" or (protected == "unknown" and review != "yes" and (changing or sensitive)):
            risk = "high"
        elif protected == "yes" and review == "yes":
            risk = "low"
        else:
            risk = "medium"
        crossings.append({"source": s, "target": t, "type": typ, "label": rel.get("label") or "", "access": rel.get("access") or "", "kind": what,
                          "source_zone": zs[0], "target_zone": zt[0], "source_basis": zs[1], "target_basis": zt[1], "encryption": encryption,
                          "tokenized": controls["tokenized"], "controls": controls["controls"], "review": review, "sensitive": sensitive, "gap_affected": changing, "flags": flags, "risk": risk})
    order = {r: i for i, r in enumerate(CROSSING_RISKS)}
    crossings.sort(key=lambda c: (order[c["risk"]], c["source_zone"], c["target_zone"], core.name(model, c["source"]), core.name(model, c["target"]), c["type"]))
    unresolved.sort(key=lambda u: (core.name(model, u["source"]), core.name(model, u["target"]), u["type"]))
    zone_names = sorted({z for z, _ in zones.values()})
    boundaries = sorted({tuple(sorted((c["source_zone"], c["target_zone"]))) for c in crossings})
    return {"zones": zone_names, "placed": zones, "crossings": crossings, "unresolved": unresolved, "boundaries": boundaries,
            "counts": {r: sum(1 for c in crossings if c["risk"] == r) for r in CROSSING_RISKS}}


def has_applications(model: core.Model, pack: core.RulePack) -> bool:
    return any(is_application(model, pack, e) for e in model.elements)


def time_rules_markdown() -> list[str]:
    lines = ["| Rule | Disposition | Applies when |", "|---|---|---|"]
    return lines + [f"| {code} | {disp} | {core.cell_text(text)} |" for code, disp, text in TIME_RULES]


def render_portfolio_time(model: core.Model, pack: core.RulePack) -> str:
    """portfolio-time.md: every application's TIME disposition with the rule and reason, a summary by disposition,
    the deterministic rules, and the cross-trust-zone interface and data summary."""
    rows = time_disposition(model, pack)
    counts = time_counts(rows)
    lines = ["# Application portfolio: TIME disposition and trust-zone crossings", "", core.GENERATED_NOTE.format(command="render"), "",
             "Each application's disposition (**T**olerate, **I**nvest, **M**igrate, **E**liminate), derived from what the model already holds: "
             "its `gap`, `baseline_maturity` and `target_maturity`, an optional `lifecycle` or `status`, and its relationships to other applications. "
             "An optional `time_disposition` overrides the derivation; no new field is required. The first rule that applies decides.", "",
             "## Summary", "", "| Disposition | Applications | Names |", "|---|---|---|"]
    for d in TIME_DISPOSITIONS:
        names = [r["name"] for r in rows if r["disposition"] == d]
        lines.append(f"| {d} | {counts[d]} | {core.cell_text(', '.join(names)) or '—'} |")
    lines += ["", "## Applications", ""]
    if rows:
        lines += ["| Application | Type | Gap | Disposition | Rule | Why | Capabilities | Owner |", "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            why = r["basis"] + (f" ({r['note']})" if r["note"] else "")
            lines.append(f"| {core.cell_text(r['name'])} `{r['id']}` | {r['type']} | {r['gap'] or 'not assessed'} | **{r['disposition']}** | {r['rule']} | {core.cell_text(why)} | "
                         f"{core.names_of(model, r['capabilities']) or '—'} | {core.cell_text(', '.join(r['owners'])) or '—'} |")
    else:
        lines.append("No application (Logical or Physical Application Component) is modelled yet.")
    lines += ["", "## Classification rules", ""] + time_rules_markdown()
    lines += [""] + trust_zone_markdown(model, pack)
    return "\n".join(lines) + "\n"


def trust_zone_markdown(model: core.Model, pack: core.RulePack, heading: str = "##") -> list[str]:
    result = trust_zone_crossings(model, pack)
    lines = [f"{heading} Cross-trust-zone interfaces and data", "",
             "Interfaces, services and data flows (`flow`, `triggering`, `serving` and `access` relationships) whose two ends sit in different trust zones. "
             "A zone is stated (`trust_zone`, `zone`, `security_zone` or `network_zone`), taken from a linked Location, or carried from what hosts an "
             "element (infrastructure, artifacts, technology services, the application an interface or service belongs to). Encryption and review come "
             "from the relationship's `attributes` (`encrypted`, `encryption`, `tls` or `mtls`; `security_review`, `reviewed` or `review_status`). "
             "Risk is **high** when a crossing is stated unencrypted, or when its encryption is not stated, it is not reviewed and it changes (`gap`) "
             "or touches sensitive data; **low** when encrypted and reviewed; **medium** otherwise.", ""]
    if not result["zones"]:
        lines.append("No trust zone is recorded yet: give nodes (or applications) a `trust_zone` attribute, or link them to a Location, to find boundary crossings.")
        return lines
    c = result["counts"]
    lines += [f"Zones: {', '.join(result['zones'])}. Boundary crossings: {len(result['crossings'])} (high {c['high']}, medium {c['medium']}, low {c['low']}) "
              f"across {len(result['boundaries'])} zone boundar{'ies' if len(result['boundaries']) != 1 else 'y'}.", ""]
    if result["crossings"]:
        lines += ["| Risk | From | Zone | To | Zone | Kind | Encrypted | Reviewed | Flags |", "|---|---|---|---|---|---|---|---|---|"]
        for x in result["crossings"]:
            kind_text = x["kind"] + (f" ({x['access']})" if x["access"] else "") + (f", {x['label']}" if x["label"] else "")
            lines.append(f"| **{x['risk']}** | {core.cell_text(core.name(model, x['source']))} `{x['source']}` | {core.cell_text(x['source_zone'])} | {core.cell_text(core.name(model, x['target']))} `{x['target']}` | "
                         f"{core.cell_text(x['target_zone'])} | {kind_text} | {x['encryption']} | {x['review']} | {core.cell_text(', '.join(x['flags'])) or '—'} |")
    else:
        lines.append("No interface, service or data flow crosses a zone boundary.")
    if result["unresolved"]:
        lines += ["", f"{heading}# Links with one unzoned end", "",
                  "One end has a zone and the other none, so whether the link crosses a boundary cannot be judged yet.", "",
                  "| From | To | Relationship | Zoned end in |", "|---|---|---|---|"]
        lines += [f"| {core.cell_text(core.name(model, u['source']))} `{u['source']}` | {core.cell_text(core.name(model, u['target']))} `{u['target']}` | {u['type']} | {core.cell_text(u['zone'])} |" for u in result["unresolved"]]
    zoned = sorted(result["placed"].items(), key=lambda kv: (kv[1][0], core.name(model, kv[0])))
    lines += ["", f"{heading}# Where each element sits", "", "| Zone | Element | How it is known |", "|---|---|---|"]
    lines += [f"| {core.cell_text(z)} | {core.cell_text(core.name(model, e))} `{e}` | {core.cell_text(basis)} |" for e, (z, basis) in zoned]
    return lines


# ---------------------------------------------------------------- requirements and motivation traceability

# Motivation elements by how far down the line of sight they sit: a Driver (or Assessment) leads to Goals, Goals to
# Outcomes, and those to the Principles, Requirements and Constraints a design must meet. Tracing walks downwards.
MOTIVATION_RANK = {"Driver": 0, "Assessment": 0, "Goal": 1, "Outcome": 2, "Principle": 3, "Requirement": 3, "Constraint": 3}
TRACE_ROWS = ("Driver", "Goal", "Requirement", "Constraint")  # ArchiMate® element types with a row in traceability.md
TRACE_LINKS = {"realization", "influence", "association", "aggregation", "composition"}
TRACE_STATUSES = ("work package", "gap only", "realized, not scheduled", "not addressed")


def has_traceability(model: core.Model, pack: core.RulePack) -> bool:
    return any(core.archimate_type(el, pack) in TRACE_ROWS for el in model.elements.values())


def traceability(model: core.Model, pack: core.RulePack) -> list[dict]:
    """One row per Driver, Goal, Requirement and Constraint: the motivation elements it leads down to, the architecture
    elements realizing any of them, the Gaps and Work Packages linked (directly, through a Deliverable, or through what
    they deliver) and the Plateaus those Work Packages complete towards, with a status: `work package` when a Work
    Package is linked, `gap only` when only a Gap is, `realized, not scheduled` when only architecture elements realize
    it, else `not addressed`."""
    kind = {e: core.archimate_type(el, pack) for e, el in model.elements.items()}
    motive = lambda e: kind.get(e) in MOTIVATION_RANK
    is_arch = lambda e: kind.get(e) is not None and kind[e] not in core.IMPLEMENTATION_TYPES and not motive(e) and model.elements[e].get("_layer") != "motivation"
    sequence = core.plateau_sequence(model, pack)
    placed, rank = core.work_package_plateaus(model, pack, sequence), {p: i for i, p in enumerate(sequence)}
    wp_ids = [e for e in model.elements if kind[e] == "Work Package"]
    deliverable_wps = defaultdict(set)
    for wp in wp_ids:
        for d in core.targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
            deliverable_wps[d].add(wp)
    direct_wps, direct_gaps, realizers, down = (defaultdict(set) for _ in range(4))
    gap_of = defaultdict(set)  # architecture element -> Gaps associated with it
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if s not in model.elements or t not in model.elements or s == t:
            continue
        if rel.get("type") == "association":
            for g, e in ((s, t), (t, s)):
                if kind[g] == "Gap" and is_arch(e):
                    gap_of[e].add(g)
        for m, other, m_is_target in ((t, s, True), (s, t, False)):
            if not motive(m):
                continue
            k = kind[other]
            if k == "Work Package":
                direct_wps[m].add(other)
            elif k == "Deliverable":
                direct_wps[m] |= deliverable_wps[other]
            elif k == "Gap":
                direct_gaps[m].add(other)
            elif motive(other):
                if MOTIVATION_RANK[kind[other]] > MOTIVATION_RANK[kind[m]] and rel.get("type") in TRACE_LINKS:
                    down[m].add(other)
            elif is_arch(other) and ((rel.get("type") in ("realization", "influence") and m_is_target) or rel.get("type") == "association"):
                realizers[m].add(other)
    delivers = defaultdict(set)
    for wp in wp_ids:
        for e, _ in core.realized_by_work_package(model, pack, wp):
            delivers[e].add(wp)
    by_name = lambda ids: sorted(ids, key=lambda e: (core.name(model, e), e))
    rows = []
    subjects = sorted((e for e in model.elements if kind[e] in TRACE_ROWS), key=lambda e: (MOTIVATION_RANK[kind[e]], TRACE_ROWS.index(kind[e]), core.name(model, e), e))
    for eid in subjects:
        reached, queue = {eid}, deque([eid])
        while queue:
            for nxt in down[queue.popleft()]:
                if nxt not in reached:
                    reached.add(nxt)
                    queue.append(nxt)
        arch = set().union(*(realizers[m] for m in reached))
        wps = set().union(*(direct_wps[m] for m in reached), *(delivers[e] for e in arch))
        gaps = set().union(*(direct_gaps[m] for m in reached), *(gap_of[e] for e in arch))
        plateaus = sorted({placed[w] for w in wps if placed.get(w)}, key=rank.get)
        status = "work package" if wps else "gap only" if gaps else "realized, not scheduled" if arch else "not addressed"
        rows.append({"id": eid, "name": core.name(model, eid), "type": model.elements[eid]["type"], "kind": kind[eid],
                     "through": by_name(reached - {eid}), "realized_by": by_name(arch), "gaps": by_name(gaps),
                     "work_packages": by_name(wps), "plateaus": plateaus, "status": status})
    return rows


def render_traceability(model: core.Model, pack: core.RulePack) -> str:
    rows = traceability(model, pack)
    lines = ["# Requirements and motivation traceability", "", core.GENERATED_NOTE.format(command="render"), "",
             "Each Driver, Goal, Requirement and Constraint traced down the motivation line of sight (realization, influence, association, "
             "aggregation or composition to Goals, Outcomes, Requirements and Constraints) to the architecture elements realizing it, the Gaps "
             "concerning those, and the Work Packages that deliver them (directly, through a Deliverable, or through a Gap), with the Plateau each "
             "Work Package completes towards.", "", "## Summary", "", "| Type | Elements | Work package | Gap only | Realized, not scheduled | Not addressed |", "|---|---|---|---|---|---|"]
    for kind in TRACE_ROWS:
        of_kind = [r for r in rows if r["kind"] == kind]
        if of_kind:
            lines.append(f"| {kind} | {len(of_kind)} | " + " | ".join(str(sum(1 for r in of_kind if r["status"] == s)) for s in TRACE_STATUSES) + " |")
    lines += ["", "## Matrix", "", "| Element | Type | Traces through | Realized by | Gaps | Work packages | Plateaus | Status |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        status = f"**{r['status']}**" if r["status"] == "not addressed" else r["status"]
        lines.append(f"| {core.cell_text(r['name'])} `{r['id']}` | {r['type']} | {core.names_of(model, r['through'])} | {core.names_of(model, r['realized_by'])} | "
                     f"{core.names_of(model, r['gaps'])} | {core.names_of(model, r['work_packages'])} | {core.names_of(model, r['plateaus'])} | {status} |")
    open_items = [r for r in rows if r["kind"] == "Requirement" and not r["work_packages"] and not r["gaps"]]
    lines += ["", "## Requirements with no work package or gap", ""]
    lines += [f"- {core.cell_text(r['name'])} `{r['id']}`" + (f": realized by {core.names_of(model, r['realized_by'])}, but no Work Package delivers it" if r["realized_by"] else "")
              for r in open_items] or ["Every requirement is linked to a work package or a gap."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- business case and value realization

READY_WORDS = {"ready", "go", "green", "yes", "approved"}
AT_RISK_WORDS = {"conditional", "at risk", "at-risk", "amber", "partial", "partially ready"}
NOT_READY_WORDS = {"not ready", "not-ready", "blocked", "no", "red", "no go", "no-go"}
AMOUNT = re.compile(r"^\s*([^\d\s.,+-]*)\s*([+-]?\d[\d,]*(?:\.\d+)?)\s*(k|m|mn|bn|b)?\b", re.IGNORECASE)
AMOUNT_SCALE = {"k": 1e3, "m": 1e6, "mn": 1e6, "b": 1e9, "bn": 1e9}


def amount_value(value) -> float | None:
    """A cost or benefit figure as a number: a number as is, text such as `GBP 1.2m` or `450k` scaled; else None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = AMOUNT.match(str(value))
    if not match:
        return None
    return float(match.group(2).replace(",", "")) * AMOUNT_SCALE.get((match.group(3) or "").lower(), 1)


def money(total: float, currency: str | None) -> str:
    text = f"{total:,.0f}" if float(total).is_integer() or abs(total) >= 1000 else f"{total:,.2f}"
    return f"{currency} {text}" if currency else text


def readiness_class(value) -> str | None:
    """`ready`, `at risk` or `not ready` for a recognised readiness word; `stated` for any other text; None when absent."""
    if value in (None, ""):
        return None
    text = " ".join(str(value).strip().lower().split())
    if text in NOT_READY_WORDS or text.startswith(("not ready", "blocked")):
        return "not ready"
    if text in AT_RISK_WORDS or text.startswith(("conditional", "at risk")):
        return "at risk"
    return "ready" if text in READY_WORDS or text.startswith("ready") else "stated"


def manifest_entries(model: core.Model) -> list[dict]:
    manifest = (model.full or model).manifest
    entries = manifest.get("initiatives") if isinstance(manifest, dict) else None
    return [e for e in entries or [] if isinstance(e, dict) and isinstance(e.get("id"), str)]


def initiative_cases(model: core.Model) -> dict[str, dict]:
    """Each registry initiative's `business_case`, by id, for those that carry one."""
    return {e["id"]: e["business_case"] for e in manifest_entries(model) if isinstance(e.get("business_case"), dict)}


def enterprise_case(model: core.Model) -> dict | None:
    manifest = (model.full or model).manifest
    case = manifest.get("business_case") if isinstance(manifest, dict) else None
    return case if isinstance(case, dict) else None


def has_business_case(model: core.Model) -> bool:
    """Whether business-case.md and the pack section are written: a `business_case` on the manifest or on an initiative in
    scope, or an element carrying `cost_estimate`, `benefit_summary` or `readiness`."""
    cases = initiative_cases(model)
    scoped = (model.initiative or {}).get("id")
    return bool(enterprise_case(model) or (cases.get(scoped) if scoped else cases) or any(core.business_values(el) for el in model.elements.values()))


def business_case(model: core.Model, pack: core.RulePack) -> dict:
    """The business case read from the model: the enterprise and initiative cases (strategic intent, outcomes, stated
    investment and benefits, risks), each Work Package's cost, benefit and readiness on its Plateau, roll-ups by Plateau
    and by initiative, the Goals and Outcomes with their benefit and the Work Packages tracing to them, and the readiness
    concerns. Costs add up only where they read as numbers; the rest are counted as not priced."""
    scoped = (model.initiative or {}).get("id")
    whole = model.full or model
    case = enterprise_case(model) or {}
    cases = initiative_cases(model)
    if scoped:
        cases = {scoped: cases[scoped]} if scoped in cases else {}
    currency = case.get("currency") or next((c.get("currency") for c in cases.values() if c.get("currency")), None)
    sequence = core.plateau_sequence(model, pack)
    placed = core.work_package_plateaus(model, pack, sequence)
    by_trigger = {w: i for i, w in enumerate(core.triggering_order(model, list(placed)))}
    rank = {p: i for i, p in enumerate(sequence)}
    work = []
    for wp in sorted(placed, key=lambda w: (rank.get(placed[w], len(rank)), by_trigger[w])):
        values = core.business_values(model.elements[wp])
        work.append({"id": wp, "name": core.name(model, wp), "plateau": placed[wp], "initiatives": core.initiatives_of(model.elements[wp]),
                     "cost": values.get("cost_estimate"), "cost_value": amount_value(values.get("cost_estimate")),
                     "benefit": values.get("benefit_summary"), "readiness": values.get("readiness"),
                     "readiness_class": readiness_class(values.get("readiness"))})

    def rollup(items: list[dict]) -> dict:
        priced = [w["cost_value"] for w in items if w["cost_value"] is not None]
        return {"work_packages": [w["id"] for w in items], "total": sum(priced) if priced else None, "priced": len(priced),
                "not_priced": len(items) - len(priced), "not_ready": sum(1 for w in items if w["readiness_class"] == "not ready"),
                "at_risk": sum(1 for w in items if w["readiness_class"] == "at risk")}

    plateaus = [{"id": p, "name": core.name(model, p) if p else "Not placed on a Plateau", **rollup([w for w in work if w["plateau"] == p])}
                for p in list(sequence) + [None] if any(w["plateau"] == p for w in work)]
    ids = [scoped] if scoped else list(dict.fromkeys([e["id"] for e in manifest_entries(model)] + [i for w in work for i in w["initiatives"]]))
    initiatives = []
    for iid in ids + ([None] if any(not w["initiatives"] for w in work) else []):
        items = [w for w in work if (iid in w["initiatives"] if iid else not w["initiatives"])]
        own = cases.get(iid) or {} if iid else {}
        if iid and not items and not own:
            continue
        entry = whole.initiatives.get(iid) or {"id": iid} if iid else {"id": None}
        initiatives.append({"id": iid, "name": entry.get("name") or iid or "Shared (no initiative)", "status": entry.get("status") if iid else None,
                            "investment": own.get("investment"), "benefits": own.get("benefits"), **rollup(items)})
    trace = {r["id"]: r for r in traceability(model, pack)} if has_traceability(model, pack) else {}
    goals = []
    for eid in sorted((e for e, el in model.elements.items() if core.archimate_type(el, pack) in ("Goal", "Outcome")), key=lambda e: (core.archimate_type(model.elements[e], pack) != "Goal", core.name(model, e), e)):
        values = core.business_values(model.elements[eid])
        goals.append({"id": eid, "name": core.name(model, eid), "type": model.elements[eid]["type"], "benefit": values.get("benefit_summary"),
                      "readiness": values.get("readiness"), "work_packages": (trace.get(eid) or {}).get("work_packages", [])})
    risks = [{"source": "enterprise", "text": t} for t in case.get("risks") or []]
    risks += [{"source": iid, "text": t} for iid, c in cases.items() for t in c.get("risks") or []]
    concerns = [f"`{w['id']}` is {w['readiness_class']} ({w['readiness']})" for w in work if w["readiness_class"] in ("not ready", "at risk")]
    unpriced = [w["id"] for w in work if w["cost_value"] is None]
    if unpriced and len(unpriced) < len(work):
        concerns.append(f"{len(unpriced)} Work Package{'s' if len(unpriced) != 1 else ''} carry no cost estimate: " + ", ".join(f"`{w}`" for w in unpriced))
    total = rollup(work)
    return {"currency": currency, "enterprise": case, "initiative_cases": cases, "work_packages": work, "plateaus": plateaus,
            "initiatives": initiatives, "goals": goals, "risks": risks, "concerns": concerns, "total": total}


def case_text(value) -> str:
    return "; ".join(map(str, value)) if isinstance(value, list) else str(value)


def render_business_case(model: core.Model, pack: core.RulePack) -> str:
    bc = business_case(model, pack)
    cur = bc["currency"]
    total = lambda r: (money(r["total"], cur) + (f" (+{r['not_priced']} not priced)" if r["not_priced"] else "")) if r["total"] is not None else ("not priced" if r["work_packages"] else "")
    lines = ["# Business case and value realization", "", core.GENERATED_NOTE.format(command="render"), "",
             "The strategic intent, expected outcomes and benefits, the investment the Work Packages carry rolled up by Plateau and by initiative, "
             "and the readiness concerns, read from `business_case` in manifest.yaml and `cost_estimate`, `benefit_summary` and `readiness` on Work "
             "Packages and Goals. Costs add up only where they read as numbers.", ""]
    lines += ["## Strategic intent and outcomes", ""]
    stated = False
    for title, case in [("Enterprise", bc["enterprise"])] + [(f"Initiative `{iid}`", c) for iid, c in bc["initiative_cases"].items()]:
        parts = [(label, case.get(key)) for key, label in (("strategic_intent", "Strategic intent"), ("summary", "Summary"), ("sponsor", "Sponsor"),
                                                           ("investment", "Investment stated"), ("benefits", "Benefits stated"), ("readiness", "Readiness"))]
        parts = [(label, value) for label, value in parts if value not in (None, "", [])]
        if not parts and not case.get("outcomes"):
            continue
        stated = True
        lines += [f"### {title}", ""] + [f"- **{label}:** {case_text(value)}" for label, value in parts]
        lines += [f"- **Outcome:** {o}" for o in case.get("outcomes") or []] + [""]
    if not stated:
        lines += ["No `business_case` is recorded in manifest.yaml.", ""]
    lines += ["## Investment by plateau", ""]
    if bc["plateaus"]:
        lines += ["| Plateau | Work packages | Investment | Not ready | At risk |", "|---|---|---|---|---|"]
        lines += [f"| {core.cell_text(p['name'])}{' `' + p['id'] + '`' if p['id'] else ''} | {len(p['work_packages'])} | {total(p)} | {p['not_ready']} | {p['at_risk']} |" for p in bc["plateaus"]]
        lines.append(f"| **Total** | {len(bc['work_packages'])} | {total(bc['total'])} | {bc['total']['not_ready']} | {bc['total']['at_risk']} |")
    else:
        lines.append("No Work Package in the model yet.")
    if any(i["id"] for i in bc["initiatives"]):
        lines += ["", "## Investment by initiative", "", "| Initiative | Status | Work packages | Investment (work packages) | Investment stated | Benefits stated |", "|---|---|---|---|---|---|"]
        lines += [f"| {core.cell_text(i['name'])}{' `' + i['id'] + '`' if i['id'] else ''} | {i['status'] or ''} | {len(i['work_packages'])} | {total(i)} | "
                  f"{core.cell_text(case_text(i['investment'])) if i['investment'] is not None else ''} | {core.cell_text(case_text(i['benefits'])) if i['benefits'] is not None else ''} |" for i in bc["initiatives"]]
    if bc["work_packages"]:
        lines += ["", "## Work packages", "", "| Work package | Plateau | Initiative | Cost estimate | Benefit | Readiness |", "|---|---|---|---|---|---|"]
        lines += [f"| {core.cell_text(w['name'])} `{w['id']}` | {core.names_of(model, [w['plateau']] if w['plateau'] else [])} | {', '.join(w['initiatives'])} | "
                  f"{core.cell_text(w['cost']) if w['cost'] is not None else ''} | {core.cell_text(w['benefit'] or '')} | {core.cell_text(w['readiness'] or '')} |" for w in bc["work_packages"]]
    if bc["goals"]:
        lines += ["", "## Goals and outcomes", "", "| Goal or outcome | Type | Benefit | Readiness | Work packages |", "|---|---|---|---|---|"]
        lines += [f"| {core.cell_text(g['name'])} `{g['id']}` | {g['type']} | {core.cell_text(g['benefit'] or '')} | {core.cell_text(g['readiness'] or '')} | {core.names_of(model, g['work_packages'])} |" for g in bc["goals"]]
    lines += ["", "## Readiness and risks", ""]
    items = [f"Risk ({r['source']}): {r['text']}" for r in bc["risks"]] + bc["concerns"]
    lines += [f"- {core.cell_text(i)}" for i in items] or ["No risk or readiness concern is recorded."]
    return "\n".join(lines) + "\n"

#!/usr/bin/env python3
"""aea_tier: the v2.2 adaptive engagement tiers and intent-led tier routing for the aea architecture model.

Not every architecture engagement needs the same ceremony. A one-team prototype is served by a handful of questions and
two layers; a regulated, multi-domain transformation needs every layer, recorded evidence and board governance. This
module names three engagement tiers and routes a request to one of them from a few plain signals, so the Chief
Architect can size discovery before asking heavy questions:

  lite        rapid scoping, a single team or a greenfield prototype
  initiative  a multi-team programme, brownfield modernisation or delivery across several systems
  enterprise  a regulated organisation, a multi-domain portfolio or an enterprise-wide transformation

An optional `tier:` in manifest.yaml (lite | initiative | enterprise) records the tier chosen for the repository. A
manifest without one checks exactly as before; any other value is a `tier-invalid` error. `classify_tier` is the
router `aea_model.py tier` prints, `format_tier_markdown` its Markdown view. The tier is advice on depth, not a filter:
it never hides elements or relaxes a check (`tailoring:` does that, when the user configures it).

Every function is pure: it reads what it is given and returns new data in a fixed order, never printing, exiting,
writing or mutating input. `core` is the aea_model namespace, bound once by `bind` so this module never imports
aea_model. Standard library only.
"""

from __future__ import annotations

import copy

TIERS = ("lite", "initiative", "enterprise")
TIER_RULES = ("tier-invalid",)
MANIFEST_FILE = "manifest.yaml"
ALL_LAYERS = ("motivation", "strategy", "business", "application", "technology", "implementation")
SIGNAL_DEFAULTS = {"explicit_tier": None, "regulated": False, "brownfield": False, "domains": 1, "stakeholder_groups": 1,
                   "multi_team": False, "compliance_frameworks": [], "horizon_months": None}
ENTERPRISE_WEIGHT = 3  # each signal that alone calls for the enterprise tier
INITIATIVE_WEIGHT = 1  # each signal that alone calls for the initiative tier

TIER_PROFILES = {
    "lite": {
        "tier": "lite",
        "label": "Lite",
        "summary": "Rapid scoping for a single team or a greenfield prototype: just enough architecture to align on intent "
                   "and the applications that deliver it.",
        "fits": ["greenfield prototype", "rapid scoping", "single team"],
        "layers": {"required": ["motivation", "application"], "optional": ["technology"]},
        "discovery": {"questions": "3-5", "depth": "targeted",
                      "focus": ["the outcome sought and who wants it", "the applications and data it touches",
                                "any hard constraint (budget, date, platform)"]},
        "governance": {"ceremony": "minimal", "adrs": "only for a decision that is hard to reverse", "evidence": "optional",
                       "dispensations": False, "review_board": False},
        "artifacts": ["architecture vision (short)", "application landscape", "open questions with owners"],
    },
    "initiative": {
        "tier": "initiative",
        "label": "Initiative",
        "summary": "A multi-team programme or brownfield modernisation: baseline and target across the core layers, with "
                   "recorded decisions and a roadmap of work packages.",
        "fits": ["brownfield modernisation", "cross-system delivery", "multi-team programme"],
        "layers": {"required": ["motivation", "strategy", "business", "application", "technology", "implementation"],
                   "optional": []},
        "discovery": {"questions": "6-10", "depth": "structured",
                      "focus": ["drivers, goals and the stakeholders behind them", "baseline systems and their pain points",
                                "target capabilities and the gaps between", "sequencing and dependencies between teams"]},
        "governance": {"ceremony": "moderate", "adrs": "for every enterprise-significant decision",
                       "evidence": "recommended for baseline facts", "dispensations": False, "review_board": "at milestones"},
        "artifacts": ["architecture vision", "baseline and target process delta", "gap analysis", "ADRs",
                      "roadmap and work packages"],
    },
    "enterprise": {
        "tier": "enterprise",
        "label": "Enterprise",
        "summary": "A regulated organisation, multi-domain portfolio or enterprise-wide transformation: every layer, "
                   "accountable evidence, a full decision lifecycle and board governance.",
        "fits": ["enterprise-wide transformation", "multi-domain portfolio", "regulated organisation"],
        "layers": {"required": list(ALL_LAYERS), "optional": []},
        "discovery": {"questions": "10+", "depth": "comprehensive",
                      "focus": ["regulatory and compliance obligations", "principles and who ratifies them",
                                "every affected domain's baseline and target", "governance bodies and decision rights",
                                "transition plateaus and investment"]},
        "governance": {"ceremony": "full", "adrs": "full lifecycle with periodic review",
                       "evidence": "required: every fact states its evidence and who verified it", "dispensations": True,
                       "review_board": "at every gate"},
        "artifacts": ["architecture vision", "architecture definition across all layers", "ADRs with options and reviews",
                      "dispensation register", "migration roadmap with plateaus", "review board packs"],
    },
}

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


def _finding(severity: str, rule: str, message: str, **where) -> dict:
    if core is not None and hasattr(core, "finding"):
        return core.finding(severity, rule, message, **where)
    item = {"severity": severity, "rule": rule, "message": message}
    item.update({k: v for k, v in where.items() if v is not None})
    return item


# ---------------------------------------------------------------- profiles


def get_tier_profile(tier) -> dict:
    """A fresh deep copy of the named tier's profile; ValueError for any name outside lite, initiative, enterprise."""
    if not isinstance(tier, str) or tier not in TIER_PROFILES:
        raise ValueError(f"tier {tier!r} is not one of {', '.join(TIERS)}")
    return copy.deepcopy(TIER_PROFILES[tier])


def _normal_tier(value):
    """A tier name trimmed and lower-cased; None for None or blank text; the value itself when it is not text."""
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip().lower() or None
    return value


# ---------------------------------------------------------------- routing


def _error(message: str, **extra) -> dict:
    return {"ok": False, "error": message, "valid_tiers": list(TIERS), **extra}


def _count(name: str, value, minimum: int):
    """(value, None) for a whole number at least `minimum`, else (None, problem)."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"`{name}` must be a whole number, not {value!r}"
    if value < minimum:
        return None, f"`{name}` must be {minimum} or more, not {value}"
    return value, None


def _normalise_signals(signals) -> tuple[dict | None, list[str], list[str]]:
    """(normalised signals, problems, ignored keys). Defaults fill what is absent; nothing in `signals` is changed."""
    if signals is None:
        signals = {}
    if not isinstance(signals, dict):
        return None, [f"signals must be a mapping, not {type(signals).__name__}"], []
    out, problems = dict(SIGNAL_DEFAULTS), []
    for key in ("regulated", "brownfield", "multi_team"):
        value = signals.get(key)
        if value is not None:
            if isinstance(value, bool):
                out[key] = value
            else:
                problems.append(f"`{key}` must be true or false, not {value!r}")
    for key, minimum in (("domains", 1), ("stakeholder_groups", 1), ("horizon_months", 0)):
        if signals.get(key) is not None:
            value, problem = _count(key, signals[key], minimum)
            out[key] = value if problem is None else out[key]
            problems += [problem] if problem else []
    frameworks = signals.get("compliance_frameworks")
    if frameworks is not None:
        if isinstance(frameworks, list) and all(isinstance(f, str) for f in frameworks):
            out["compliance_frameworks"] = sorted({f.strip() for f in frameworks if f.strip()}, key=lambda f: (f.casefold(), f))
        else:
            problems.append("`compliance_frameworks` must be a list of names")
    out["explicit_tier"] = _normal_tier(signals.get("explicit_tier"))
    ignored = sorted(str(k) for k in signals if k not in SIGNAL_DEFAULTS)
    return out, problems, ignored


def _triggers(s: dict) -> tuple[list[str], list[str]]:
    """The reasons that call for enterprise and for initiative, each in a fixed order."""
    enterprise, initiative = [], []
    if s["regulated"]:
        enterprise.append("regulated organisation: evidence and governance must be accountable")
    if s["compliance_frameworks"]:
        enterprise.append(f"compliance frameworks in scope: {', '.join(s['compliance_frameworks'])}")
    if s["domains"] >= 3:
        enterprise.append(f"{s['domains']} domains affected (3 or more is a multi-domain portfolio)")
    if s["stakeholder_groups"] >= 4:
        enterprise.append(f"{s['stakeholder_groups']} stakeholder groups (4 or more need board-level governance)")
    if s["brownfield"]:
        initiative.append("brownfield modernisation: a baseline must be captured beside the target")
    if s["multi_team"]:
        initiative.append("several delivery teams need a shared roadmap")
    if s["domains"] == 2:
        initiative.append("2 domains affected")
    if 2 <= s["stakeholder_groups"] < 4:
        initiative.append(f"{s['stakeholder_groups']} stakeholder groups to align")
    if s["horizon_months"] is not None and s["horizon_months"] >= 6:
        initiative.append(f"{s['horizon_months']}-month horizon (6 or more calls for planned transitions)")
    return enterprise, initiative


def classify_tier(signals=None) -> dict:
    """Routes an engagement to lite, initiative or enterprise from optional signals (see SIGNAL_DEFAULTS):

    - a valid `explicit_tier` wins (`source: explicit`); the tier the signals alone suggest is kept as `classified_tier`;
    - else any of: regulated, a compliance framework, 3+ domains, 4+ stakeholder groups -> enterprise;
    - else any of: brownfield, multi-team, 2 domains, 2-3 stakeholder groups, a 6+ month horizon -> initiative;
    - else lite.

    `score` adds ENTERPRISE_WEIGHT per enterprise signal and INITIATIVE_WEIGHT per initiative signal: how strongly the
    signals point, for explanation only. Bad input returns {ok: False, error, valid_tiers} instead of raising."""
    s, problems, ignored = _normalise_signals(signals)
    if problems:
        return _error("; ".join(problems))
    explicit = s["explicit_tier"]
    if explicit is not None and explicit not in TIERS:
        return _error(f"explicit tier {explicit!r} is not one of {', '.join(TIERS)}")
    enterprise, initiative = _triggers(s)
    score = ENTERPRISE_WEIGHT * len(enterprise) + INITIATIVE_WEIGHT * len(initiative)
    classified = "enterprise" if enterprise else "initiative" if initiative else "lite"
    if classified == "lite":
        reasons = ["no signal of regulation, several domains, several teams or a brownfield baseline: lightweight scoping fits"]
    else:
        reasons = enterprise if classified == "enterprise" else initiative
        reasons = sorted(reasons) + sorted(f"also: {r}" for r in initiative if classified == "enterprise")
    tier = explicit or classified
    if explicit is not None:
        note = f"the signals alone suggest {classified}" if classified != explicit else "the signals agree"
        reasons = [f"explicit tier {explicit!r} requested; it overrides the signals ({note})"] + reasons
    result = {"ok": True, "tier": tier, "source": "explicit" if explicit else "classified", "score": score,
              "reasons": reasons, "profile": get_tier_profile(tier), "signals": {k: copy.deepcopy(v) for k, v in sorted(s.items())}}
    if explicit is not None:
        result["classified_tier"] = classified
    if ignored:
        result["ignored_signals"] = ignored
    return result


# ---------------------------------------------------------------- manifest


def _manifest_of(model):
    """The manifest mapping: a Model's (or its full model's) `manifest`, a mapping's `manifest` key, or the mapping."""
    if isinstance(model, dict):
        return model.get("manifest", model)
    source = getattr(model, "full", None) or model
    return getattr(source, "manifest", None)


def manifest_tier(model):
    """The raw `tier` value the manifest states; None when there is no manifest or no `tier`."""
    manifest = _manifest_of(model)
    return manifest.get("tier") if isinstance(manifest, dict) else None


def validate_tier_config(model) -> list[dict]:
    """The `tier-invalid` finding (error) when manifest.yaml states a `tier` that is not exactly lite, initiative or
    enterprise; [] when it states none (every repository written before v2.2) or a valid one."""
    tier = manifest_tier(model)
    if tier is None or (isinstance(tier, str) and tier in TIERS):
        return []
    hint = f" (did you mean {_normal_tier(tier)!r}?)" if isinstance(tier, str) and _normal_tier(tier) in TIERS else ""
    return [_finding("error", "tier-invalid", f"`tier` is {tier!r}; use one of {', '.join(TIERS)}{hint}", file=MANIFEST_FILE)]


# ---------------------------------------------------------------- Markdown


def _cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def format_tier_markdown(result: dict) -> str:
    """A concise, deterministic Markdown view of a classify_tier result: the tier and why, then what it asks for."""
    if not isinstance(result, dict) or not result.get("ok"):
        error = result.get("error", "unknown error") if isinstance(result, dict) else "no result"
        return f"# Engagement tier\n\n**Not classified:** {_cell(error)}\n\nValid tiers: {', '.join(TIERS)}.\n"
    profile = result.get("profile") or {}
    lines = ["# Engagement tier", "", f"**Tier:** {result['tier']} ({result.get('source', 'classified')}, score {result.get('score', 0)})"]
    if result.get("classified_tier") and result["classified_tier"] != result["tier"]:
        lines.append(f"**Signals alone suggest:** {result['classified_tier']}")
    lines += ["", _cell(profile.get("summary", "")), "", "## Why", ""]
    lines += [f"- {_cell(r)}" for r in result.get("reasons", [])]
    layers = profile.get("layers", {})
    discovery = profile.get("discovery", {})
    governance = profile.get("governance", {})
    lines += ["", "## What this tier asks for", "",
              f"- Required layers: {', '.join(layers.get('required', [])) or 'none'}",
              f"- Optional layers: {', '.join(layers.get('optional', [])) or 'none'}",
              f"- Discovery: {discovery.get('questions', '?')} questions, {discovery.get('depth', '?')}",
              f"- Governance: {governance.get('ceremony', '?')} ceremony; ADRs {governance.get('adrs', '?')}; evidence {governance.get('evidence', '?')}"]
    if discovery.get("focus"):
        lines += ["", "## Discovery focus", ""] + [f"- {_cell(f)}" for f in discovery["focus"]]
    if profile.get("artifacts"):
        lines += ["", "## Artifacts", ""] + [f"- {_cell(a)}" for a in profile["artifacts"]]
    if result.get("ignored_signals"):
        lines += ["", f"_Ignored signals: {', '.join(result['ignored_signals'])}_"]
    return "\n".join(lines) + "\n"

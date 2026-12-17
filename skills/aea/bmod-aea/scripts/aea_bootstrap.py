#!/usr/bin/env python3
"""aea_bootstrap: the Phase A trace, repository scaffolding and architecture-first routing rule of `aea_model.py`.

`run_trace` is `trace`: it reads a TOGAF® ADM Phase A Architecture Vision (`vision_items`, `vision_section`,
`label_prefix_fits`), finds its labelled stakeholders, drivers, goals, objectives, principles, constraints, capabilities
and value streams, and checks that the model cites each one in the right section with a fitting ArchiMate® element type
and that every open decision has a matching open question. `run_init` is `init`: it scaffolds a repository's model/,
views/ and docs/ folders with one empty file per rule pack layer (`layer_file`), never overwriting a model file, and
with `--with-routing-rule` appends the architecture-first routing rule (`routing_rule`, `install_routing_rule`) to
CLAUDE.md and AGENTS.md.

Extracted from aea_model.py in v2.5.0 without a change in behaviour. `core` is the aea_model namespace (its helper
functions and constants), bound once by `bind` so this module never imports aea_model. aea_model re-exports every
public name here, so `aea_model.run_trace`, `core.layer_file` in aea_xml.py and the CLI work as before.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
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
    """Hands this module the aea_model helpers and constants it uses: its globals() (read live) or any namespace object."""
    global core
    core = _Namespace(namespace) if isinstance(namespace, dict) else namespace


# ---------------------------------------------------------------- trace (Phase A)

LABEL = r"(?:CAP|VS|D|G|O|P|C|S)\d+(?:\.\d+)?"
VISION_SOURCE = re.compile(rf"^(?:Architecture Vision, [^,]+, {LABEL}|assumption)$", re.IGNORECASE)
VISION_SECTIONS = {"stakeholders": "S", "drivers": "D", "goals": "G", "objectives": "O", "principles": "P", "constraints": "C", "capabilities in scope": "CAP", "value streams": "VS"}
OPTIONAL_SECTIONS = ("principles", "value streams")
SECTION_TYPES = {
    "stakeholders": {"Stakeholder"}, "drivers": {"Driver", "Assessment"}, "goals": {"Goal"}, "objectives": {"Objective"},
    "principles": {"Principle"}, "constraints": {"Constraint"}, "capabilities in scope": {"Business Capability"},
    "value streams": {"Value Stream"},  # stages as the vision states them, for Phase B to model
}
PHASE_A_TYPES = set().union(*SECTION_TYPES.values())  # Requirements may cite any section: Controls and later phases' needs
BOLD_LABEL = re.compile(rf"\*\*({LABEL})\b", re.IGNORECASE)
ANY_LABEL = re.compile(rf"\b({LABEL})\b", re.IGNORECASE)
SOURCE_LABEL = re.compile(rf"^Architecture Vision, ([^,]+), ({LABEL})$", re.IGNORECASE)
TOP_ITEM = re.compile(r"^(?:[-*+]|\d+\.)\s+\S")


def vision_section(heading: str) -> str:
    """A vision section heading or citation, lower case; any `Value stream...` heading, such as
    `Value stream (handover to Phase B)`, is the value streams section."""
    section = heading.strip().lower()
    return "value streams" if section.startswith("value stream") else section


def label_prefix_fits(label: str, prefix: str) -> bool:
    return label.startswith(prefix) and not (prefix == "C" and label.startswith("CAP"))


def vision_items(text: str):
    """Labelled items (label -> section), duplicate labels, missing sections, and top-level open decisions."""
    labels, duplicates, decisions, seen_sections, section = {}, [], [], set(), None
    table_rows, table_seen_separator, decision_text = [], [False], [False]
    for line in text.splitlines():
        if line.startswith("## "):
            section = vision_section(line[3:])
            seen_sections.add(section)
            continue
        if section in VISION_SECTIONS:
            prefix = VISION_SECTIONS[section]
            for raw in BOLD_LABEL.findall(line):
                label = raw.upper()
                if label_prefix_fits(label, prefix):
                    if label in labels:
                        duplicates.append(label)
                    else:
                        labels[label] = section
                    break  # one item per line: the first label of this section's kind
        elif section == "open decisions":
            stripped = line.strip()
            if stripped.startswith("|"):
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                if all(set(c) <= set("-: ") for c in cells):
                    table_rows.pop() if table_rows and not table_seen_separator[0] else None  # the row above a separator is the header
                    table_seen_separator[0] = True
                    continue
                table_rows.append(stripped)
            elif TOP_ITEM.match(line):
                decisions.append(stripped)
            elif decisions and stripped and line[:1].isspace():
                decisions[-1] += " " + stripped  # sub-bullets and continuation lines belong to their decision
            if stripped and not stripped.startswith("<!--"):
                decision_text[0] = True
    decisions += table_rows
    missing_sections = [s for s in list(VISION_SECTIONS) + ["open decisions"] if s not in seen_sections and s not in OPTIONAL_SECTIONS]
    unparsed = decision_text[0] and not decisions  # the section has content trace could not read as decisions
    return labels, duplicates, missing_sections, decisions, unparsed


def run_trace(args) -> int:
    try:
        text = Path(args.vision).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise core.InputError(f"cannot read vision {args.vision}: {exc}") from exc
    labels, duplicates, missing_sections, decisions, unparsed = vision_items(text)
    _, model, findings = core.load(args.repository, args.rule_pack)
    schema_errors = [f for f in findings if f["severity"] == "error"]
    cited, unknown, misfiled, label_of = defaultdict(list), [], [], {}
    for eid, el in model.elements.items():
        m = SOURCE_LABEL.match(str(el.get("source", "")).strip())
        if not m:
            continue
        cited_section, label = vision_section(m.group(1)), m.group(2).upper()
        label_of[eid] = label
        if label not in labels:
            unknown.append({"element": eid, "source": el["source"]})
            continue
        cited[label].append(eid)
        section = labels[label]
        problems = []
        if cited_section != section:
            problems.append(f"cites section {m.group(1).strip()!r} but {label} is under {section!r}")
        if el.get("type") in PHASE_A_TYPES and el.get("type") not in SECTION_TYPES[section]:  # later phases may derive other types from a label
            problems.append(f"is a {el.get('type')} but {label} is in {section!r}")
        if problems:
            misfiled.append({"element": eid, "source": el["source"], "problem": "; ".join(problems)})
    asked = defaultdict(int)
    for q in model.open_questions:
        asked[label_of.get(q["about"], "model")] += 1
    unmatched = []
    for item in decisions:
        found = [lab.upper() for lab in ANY_LABEL.findall(item) if lab.upper() in labels]
        key = found[0] if found else "model"
        if asked[key] > 0:
            asked[key] -= 1
        else:
            unmatched.append(item)
    missing = [{"label": lab, "section": sec} for lab, sec in labels.items() if lab not in cited]
    result = {
        "ok": not (missing or unknown or misfiled or unmatched or duplicates or missing_sections or schema_errors or unparsed),
        "vision": args.vision,
        "vision_labels": len(labels),
        "missing_in_model": missing,
        "unknown_citations": unknown,
        "misfiled_citations": misfiled,
        "open_decisions": len(decisions),
        "unmatched_open_decisions": unmatched,
        "open_decisions_unreadable": unparsed,
        "duplicate_labels": duplicates,
        "sections_not_found": missing_sections,
        "schema_errors": schema_errors,
    }
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def layer_file(layer: str, pack: core.RulePack) -> str:
    writers = [p for p, spec in pack.phases.items() if layer in spec["layers"]]
    return "\n".join([
        f"# {layer}.yaml: the {layer} layer of the architecture model. Shape: `aea_model.py schema`.",
        f"# Written by phase{'s' if len(writers) > 1 else ''} {', '.join(writers)} of the rule pack." if writers else "# No phase in the rule pack writes this layer yet.",
        f"layer: {layer}",
        "elements: []",
        "relationships: []",
        "open_questions: []",
        "",
    ])


def run_init(args) -> int:
    pack = core.load_pack(args.rule_pack)
    repository = Path(args.repository)
    layers = [s.strip() for s in args.layers.split(",") if s.strip()] if args.layers else list(pack.layers)
    unknown = [layer for layer in layers if layer not in pack.layers]
    if unknown or not layers:
        raise core.InputError(f"--layers {', '.join(unknown) or '(none)'}: not a layer in the rule pack; it defines {', '.join(pack.layers)}")
    if repository.exists() and not repository.is_dir():
        raise core.InputError(f"{repository} exists and is not a folder")
    created, kept = [], []
    try:
        for folder in ("model", "views", "docs"):
            (repository / folder).mkdir(parents=True, exist_ok=True)
        for layer in layers:
            path = repository / "model" / f"{layer}.yaml"
            if path.exists():
                kept.append(str(path))  # never overwrite a model file
                continue
            path.write_text(layer_file(layer, pack), encoding="utf-8", newline="\n")
            created.append(str(path))
    except OSError as exc:
        raise core.InputError(f"cannot scaffold {repository}: {exc}") from exc
    result = {"ok": True, "repository": str(repository), "rule_pack": str(pack.path), "created": created, "kept": kept,
              "folders": [str(repository / f) for f in ("model", "views", "docs")]}
    if args.with_routing_rule:
        workspace = Path(args.workspace) if args.workspace else repository.resolve().parent
        result["routing_rule"] = install_routing_rule(workspace, repository, args.with_routing_rule)
    core.with_pack_warning(result, pack)
    print(json.dumps(result, indent=2))
    return 0


# ---------------------------------------------------------------- architecture-first routing rule (v1.5)

ROUTING_START = "<!-- aea:architecture-first-routing:start -->"
ROUTING_END = "<!-- aea:architecture-first-routing:end -->"
ROUTING_FILES = {"claude": ("CLAUDE.md",), "agents": ("AGENTS.md",), "both": ("CLAUDE.md", "AGENTS.md")}


def routing_rule(repository: str) -> str:
    return "\n".join([
        ROUTING_START,
        "## Architecture-First Routing Rule (aea)",
        "",
        f"This workspace keeps a governed enterprise architecture model in `{repository}/`. Before any other BMad agent starts work, invoke "
        "Vijay, the Chief Enterprise Architect (`aea-agent-chief-architect`), when either is true:",
        "",
        f"- `{repository}/manifest.yaml` exists, or",
        "- a request starts an initiative that spans more than one system, application, team or value stream.",
        "",
        "Then route by role, always from what the model says:",
        "",
        f"- Mary (`bmad-agent-analyst`) and John (`bmad-agent-pm`) start from the EA guardrails pack: `aea_model.py handoff --repository {repository} "
        "--target ba` (or `--target pm`) `--out _bmad-output/planning-artifacts/ea-guardrails.md`.",
        f"- Winston (`bmad-agent-architect`) starts from the work package handoff with its Phase G must-pass conformance checklist: "
        f"`aea_model.py handoff --repository {repository} --target sa --work-package <id>`.",
        f"- Discovery findings come back through `aea_model.py ingest --repository {repository} --source <file.json|file.csv> --dry-run`; ADRs, "
        "building block selections, waivers and work package status come back through `aea_model.py ingest-decision`. No agent edits "
        f"`{repository}/model/*.yaml` by hand.",
        ROUTING_END,
        "",
    ])


def install_routing_rule(workspace: Path, repository: Path, which: str) -> dict:
    """Appends the routing rule block to CLAUDE.md and AGENTS.md in `workspace` (auto: whichever exist, both when neither
    does); a file already holding the block is left as it is. Never rewrites anything else in the file."""
    try:
        shown = repository.resolve().relative_to(workspace.resolve()).as_posix() or "."
    except ValueError:
        shown = repository.as_posix()
    names = ROUTING_FILES.get(which) or (tuple(n for n in ("CLAUDE.md", "AGENTS.md") if (workspace / n).is_file()) or ("CLAUDE.md", "AGENTS.md"))
    block = routing_rule(shown)
    done = {"workspace": str(workspace), "created": [], "appended": [], "kept": []}
    try:
        workspace.mkdir(parents=True, exist_ok=True)
        for n in names:
            path = workspace / n
            if not path.is_file():
                path.write_text(f"# {n[:-3]}\n\n" + block, encoding="utf-8", newline="\n")
                done["created"].append(str(path))
                continue
            text = path.read_text(encoding="utf-8")
            if ROUTING_START in text:
                done["kept"].append(str(path))
                continue
            with path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(("" if text.endswith("\n\n") else "\n" if text.endswith("\n") else "\n\n") + block)
            done["appended"].append(str(path))
    except (OSError, UnicodeDecodeError) as exc:
        raise core.InputError(f"cannot write the routing rule in {workspace}: {exc}") from exc
    return done

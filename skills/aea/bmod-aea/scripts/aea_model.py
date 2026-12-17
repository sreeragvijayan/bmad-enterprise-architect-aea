#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""aea_model: check, render, export and compare the aea enterprise architecture model.

The model is one YAML file per ArchiMate® layer in <repository>/model/ (shape in model-schema.yaml
beside this script, printed by `schema`). The rule pack (aea-rules.yaml beside this script, or
--rule-pack) maps TOGAF® entity names to ArchiMate® 3.2 element types and lists the allowed
relationships, each with a rationale and a sign-off. TOGAF® and ArchiMate® are registered trademarks
of The Open Group; this project is not affiliated with it.

Commands, each printing one JSON object on stdout:
  init      scaffolds <repository>/model/ with one empty, check-clean layer file per rule pack layer
            (--layers narrows them), plus views/ and docs/; never overwrites a file that exists.
            --with-routing-rule [auto|claude|agents|both] also appends the Architecture-First Routing Rule
            block to the workspace's CLAUDE.md and AGENTS.md (--workspace, default the repository's parent):
            invoke Vijay (aea-agent-chief-architect) first when <repository>/manifest.yaml exists or a
            multi-system initiative begins; a file already holding the block is left as it is
  check     schema, relationship and (with --phase, any phase the rule pack defines) completeness
            checks; --report writes Markdown. With --phase, the warnings the earlier phases' checks
            still raise (an owner pending, say) are rolled up as `prior_phase_findings`, apart from
            the phase's own findings, so a later report does not hide open items
  render    writes Markdown views, gap analysis included, to <repository>/views/, plus roadmap.md and
            gaps.md when the model holds Phase E/F implementation elements, plus each view in the
            rule pack's `views` whose row types the model holds, plus attributes.md when any element
            or relationship carries `attributes`; refuses a model with schema errors. Also writes the
            phase-appropriate diagrams (aea_diagrams.py beside this script) as Mermaid and SVG to
            views/diagrams/, with views/diagrams.md and views/diagrams.html; --no-diagrams skips them
  export    --format archimate-xml: an ArchiMate® 3.2 Model Exchange File Format file (elements and
            relationships, no diagrams) to <repository>/exports/archimate-model.xml or --out;
            refuses a model that fails `check`. An `access` relationship's `access` mode becomes
            its `accessType`; with none, the attribute is left out (the schema default, Access).
            Element and relationship `attributes` become <properties>, one property definition per key
  rules    lists rule pack entries with their ids; --status filters by status (--unverified is
            --status unverified), --entities lists the TOGAF® entity types a model may use
  snapshot  saves the model's elements and open questions to --out, for a later diff
  diff      elements added, removed, renamed and changed, and open questions resolved, since --since;
            with --phase, what was added or changed outside that phase's layers and types; with --phase h,
            `change_attribution` splits those into change_ref-tagged (CR-attributed) items and unattributed
            drift; --format json (default) | text | md, --out writes it to a file
  schema    prints the shape of a layer file (not JSON: the annotated YAML itself)
  publish   consolidated Word (.docx) packs from the model and its diagrams (aea_publish.py beside this script) to
            <repository>/publish/ or --out: `executive` (Architecture-Definition-and-Roadmap.docx, for the
            architecture review board) and `governance` (Governance-and-Change-Log.docx, Phase G and H records
            and drift) and `brief` (Executive-Decision-Brief.docx, a two-to-three page leadership brief with no
            model ids: vision and outcomes, the target operating model picture, the application TIME and trust-zone
            risk scorecard, decisions needed by owner, and the plateau and investment timeline); --pack all (the
            default) writes all three, the governance pack only when the model holds implementation or governance
            records; --pack brief writes the brief alone. Diagrams are embedded as PNG pictures, rasterized by
            cairosvg, a headless Edge or Chrome browser, or svglib, whichever is found first (--rasterizer
            picks one; with none, each diagram is named with the path of its SVG file instead). --pdf auto
            (the default) also writes a PDF through Microsoft Word on Windows or LibreOffice when one is
            installed, and otherwise writes the .docx only, with a `notice` saying so
  handoff   --work-package <id>, --all or --list: a scoped context package for one Work Package, holding only
            the model elements, relationships, requirements, constraints, principles, open questions,
            dispensations, open change requests and diagrams tied to it, as Handoff-<id>.md (for language models and review) and
            Handoff-<id>.docx (and .pdf as for publish) in <repository>/handoff/<id>/ or --out. --target sa adds the
            Phase G must-pass conformance checklist (principles, constraints in scope, trust-zone boundaries crossed,
            non-functional attributes, dispensation expiries); --target pm with --work-package, --all or --list
            adds a PM/PO planning focus (scope boundaries, dependencies and plateau, open questions, tied change
            requests with their open questions and answers) instead. --out may name the .md file for a single
            work package. Every handoff ends with a Return receipt (ingest-decision) block: the receipt shape and
            the --dry-run step to validate it before applying. --target ba, or pm with no work package, writes the EA Guardrails & Capability
            Context Pack, ea-guardrails.md, for Mary or John instead (drivers and outcomes, capability boundaries and
            gaps, value streams, principles, active constraints and dispensations, open decisions, open change
            requests), to --out as a .md file or folder, default <repository>/handoff/. A Phase H change request
            (CR<n>) is open unless its status is implemented or rejected; a work package's handoff lists those it
            implements (`implemented by`) or that apply to (`applies to`) an element in its scope
  ingest    --source <file.json|file.csv> [--dry-run]: discovery findings (elements, relationships, open questions)
            merged into model/*.yaml with ids normalized or derived, duplicates by id or by type and name updated
            rather than added, and relationship ends resolved by id or name; the merged model must pass `check` or
            nothing is written. --dry-run prints the plan, a YAML diff and the check, and writes nothing
  import-archimate  <path.xml> [--dry-run]: an Open Group ArchiMate® Model Exchange File (3.0, 3.1 or 3.2 namespace), such
            as `export --format archimate-xml` or Archi writes, merged into model/*.yaml like `ingest`: each element is routed
            to the layer file of its TOGAF® entity (the `togaf_entity` property when the rule pack maps it to the element's
            ArchiMate® type, else the first entity the pack maps to that type) and matched by id (an `id-` prefix dropped)
            or by type and name; relationships are matched by source, type, target and name, their ends resolved by
            exchange identifier, model id or unique name. The `source`, `gap`, `gap_note`, `basis` and business field
            properties are restored as fields, other properties as `attributes` (a value `export` wrote for the model's
            own list or number is kept as it is). Malformed XML or a missing `identifier`, `source`, `target` or `xsi:type`
            exits 2; element types the pack cannot map, and relationships to them, are skipped and listed. The merged model
            must pass `check` or nothing is written; model/ is archived to history/pre-import-archimate-<timestamp>/ first.
            --dry-run prints the plan, a YAML diff and the check, and writes nothing
  ingest-decision  --source <file.json|file.yaml> [--dry-run]: a return receipt from Winston (sa), Sofia (po) or the
            review board (arb): ADRs and building block selections, waivers with expiries, work package status
            (planned -> in_progress -> completed) and closed open questions, written as Phase G governance records,
            and change requests ({id, title, kind: incremental | targeted_update | new_cycle, status: raised |
            under_review | approved | rejected | deferred | implemented, rationale, driver, work_package, applies_to}),
            written as Phase H Change Management records (Requirements cited `Change Management, Change requests,
            CR<n>`, numbered after the CRs already recorded) with association links to their drivers ("driven by"),
            work packages ("implemented by") and applies_to elements ("applies to"); strict validation, then the
            post-merge check and gate-check summary
  migrate-rules  [--workspace <dir>] [--repository <dir>] [--dry-run]: rewrites every `rule_pack` reference to the
            legacy togaf-archimate-rules.yaml in <workspace>/_bmad/config.toml and <repository>/manifest.yaml (default
            <workspace>/architecture) to aea-rules.yaml, line by line so comments and layout are kept, and reports
            each file and line it updated (`updated`), the files scanned with nothing to change (`unchanged`) and those
            absent (`missing`); a `rule-pack-target-missing` warning names a rewritten path with no aea-rules.yaml at it.
            --extract-custom [<pack.yaml>] [--out <overlay.yaml>]: also reads a legacy or tailored rule pack (default: the
            legacy-named pack beside a rewritten reference, or _bmad/aea/) and reports (`extract`) its organisation-
            specific content as an aea-rules.yaml overlay: house rules and rules the bundled pack does not hold, in the
            current schema (legacy keys dropped; a house rule without verified_by/verified_on becomes unverified and is
            listed in `needs_signoff`), and custom entity aliases as `entity_aliases: {alias: TOGAF® entity}`. The bundled
            pack with the overlay merged must load (`valid`), else exit 1; --out writes the overlay unless --dry-run
  trace     --vision: which labelled items of a Phase A Architecture Vision the model holds, and
            which model sources or open decisions do not line up with it. v0.1 limit: open decisions
            match open questions by the label they mention (or `model`) and by count, not by question
            wording or owner, so a reworded or reassigned decision still lines up
  promote   makes the delivered target the new baseline: elements in scope with `gap: new | enhanced` lose their
            `gap`, `gap_note` and initiative tags (a `target_maturity` becomes the `baseline_maturity`), and those
            with `gap: eliminated` are removed with every relationship and open question about them. --initiative
            <id> promotes only that initiative's changes and marks it completed in manifest.yaml; --plateau <id> only
            the changes landing on or before that Plateau. The result must pass `check` or nothing is written; the
            model and manifest are first copied to <repository>/history/pre-promote-<timestamp>/ (or
            --snapshot-dir) with model-state.json for `diff --since` and the promotion summary (JSON and Markdown).
            --dry-run reports the plan only. Rewritten layer files are re-serialized: YAML comments are not kept
  gate-check  readiness checklists for the TOGAF® ADM governance gates an architecture review board holds: `a`
            (Architecture Vision approval), `bcd` (Architecture Definition review), `ef` (Implementation and Migration
            Plan approval) and `gh` (implementation governance and change review); --gate picks one. Each item is pass,
            warn or fail: scope and charter, business case, open decisions (unowned ones fail), architecture coverage,
            gap assessment, capability ownership, requirements realized or addressed, target changes scheduled, Gaps and
            Work Packages placed, Work Package readiness and cost, active dispensations, compliance, undecided change
            requests, drift, `plateau-sequence` and `initiative-collision` findings, and, at the latest gate reached, the
            rule check of its phase. A gate not reached yet is `not-started`. --report writes Markdown; publish carries
            the same result as the ARB gate readiness summary; an item's `elements` names each id once
  impact    <element-id>: what a change to one element touches. Walks the relationships upstream (what it depends on:
            serving, realization, assignment, triggering, flow, influence and association sources; access, composition,
            aggregation and specialization targets) and downstream (the reverse), to --depth steps or without limit (actors,
            roles, stakeholders and Plateaus are reported but not walked through), and
            summarizes the affected capabilities, value streams and services, processes, channels, applications, data
            objects, technology nodes, work packages and deliverables and transition plateaus, with each element's
            shortest path, the trust zones and channel tags of everything affected, and the Plateaus the affected Work
            Packages complete towards. --initiative scopes the model first; --format json (default), text or md;
            --out writes to a file. Reads the model as it is: no schema additions. An unknown id exits 2
            --target <id[,id...]> (v2.3, aea_impact.py) instead walks the relationships as written, --direction
            downstream, upstream or both (default), to --max-depth hops (default 3), and sorts what it reaches into
            direct, indirect, potential and unknown impact, with trust zone crossings, data lineage and PII exposure,
            and the processes and ADRs that reference it; --format json or md. Unknown target ids are reported;
            if none is in the model it exits 2. `impact --help` contrasts the two direction rules
  decision-pack  (v2.3, aea_decision.py) --target <id[,id...]>: a risk-tiered review pack for a proposed change,
            from its impact, the ADRs and dispensations governing what it reaches, and the optional TIME disposition
            and `sunset` date of what it reaches; tier critical, high, moderate or low, each with a review route.
            --max-depth, --direction, --baseline <snapshot>, --horizon-days (default 90); --format json or md; --out
  preflight  (v2.3, aea_preflight.py) --target <id[,id...]> and/or --proposal <file.json|file.yaml>: lints a proposed
            change before it is built, laying the proposal over a copy of the model (nothing is written). PF-n findings
            in four sections: principles (ADRs, departures and dispensations), drift (since --baseline <snapshot>, and
            undeclared gaps), boundaries (trust zone crossings, sensitive data) and sunset (sunset dates, Eliminate and
            Migrate dispositions), with the decision-pack risk tier. --max-depth, --direction (upstream gives what the
            targets rely on), --horizon-days; --format json, md or sarif; --out. Exit 1 on an error finding (or a
            warning with --strict), 2 on bad arguments, an unusable proposal or no target in the model
  explore   (v2.3, aea_explorer.py) writes one self-contained, offline HTML page (no network, inline CSS and
            script) to <repository>/views/explorer.html, or --out: a model browser filtered by layer, type, gap,
            trust zone, personal data, TIME and sunset; the L1-L5 process tree, baseline or target; an impact walk
            from any element with trust zone crossings and sensitive data; and the ADRs, principles and
            dispensations. --as-of fixes the date (the same date gives the same file), --horizon-days, --max-depth,
            --title, --initiative. Exit 1 on schema errors, 2 on bad arguments
  audit  drift between the model and a codebase --workspace (default: the repository's parent folder):
            `unmodeled-service` (services/* and apps/* folders, package.json, pyproject.toml, Cargo.toml, go.mod,
            pom.xml, Dockerfile and docker-compose services matching no Application Component or Node by id, name
            or alias attribute), `contract-drift` and `iac-drift` (ar-* references, aea_element names and trust-zone
            declarations in OpenAPI/AsyncAPI contracts and .tf, .tfvars, compose and infra/, iac/, terraform/, k8s/,
            deploy/ YAML or JSON that the model does not hold), `trust-zone-violation` (cardholder data indicators
            outside a restricted or CDE zone, zones contradicting the model's, artifacts linking zones no modeled
            relationship crosses; error when unencrypted or a restricted boundary is involved) and
            `stale-work-package` (a planned Work Package whose new elements the workspace already implements, a
            completed one whose eliminated elements are still there). Hidden folders, virtual environments,
            node_modules, build output, history/ and views/ are skipped. --format json (default), text or md; --out
            writes to a file. Exit 1 on error findings or a model with schema errors
  pr-check  the CI / pull request gate (aea_ci.py): every check `check` runs and, with --baseline <snapshot.json>, the
            material changes since that snapshot and the ADRs they put up for review (`adr-review-required`).
            --format json (default), sarif (SARIF 2.1.0, for code scanning annotations) or text; --out writes to a
            file. Exit 1 on any error, or with --strict on any warning too
  query     --touches <id[,id...]>: a compact JSON (or --format md) context slice for a delivery agent about the
            touched elements: ids, types, gaps, trust zones, one hop of neighbours, governing ADRs and their
            dispensations, the Principles and Constraints in play and evidence alerts, trimmed to --max-bytes
            (default 2048). Unknown ids are listed in `missing_ids` and exit 1
  process   the lightweight business process architecture (aea_process.py): the optional `processes:` lists of the
            layer files as an L1-L5 hierarchy, --state all (default), baseline or target, with the baseline / target
            summary and the `process-*` findings. --format json (default) or md. Exit 1 on a process error finding
  tier      the adaptive engagement tier (aea_tier.py): lite, initiative or enterprise, from --explicit or the signal
            flags (--regulated, --brownfield, --multi-team, --domains, --stakeholder-groups, --compliance,
            --horizon-months); --repository reads manifest.yaml `tier` as the explicit tier unless --explicit is given.
            --format json (default) or md. Exit 1 on an invalid tier or signal, 2 on a repository folder that is missing

check, gate-check, impact, render, publish and handoff take --initiative <id>: the model cut to the shared enterprise elements (tagged with
no `initiative` or `initiatives`) plus those tagged with <id>, an id from the `initiatives` registry in
<repository>/manifest.yaml when there is one ({id, name, status: active | proposed | completed, owner}). Views, packs and
handoffs then say so, and go to views/, publish/ or handoff/ under initiatives/<id>/. Without it, the whole repository,
as before. Every check also warns when two or more active initiatives change the same capability, application,
technology node or baseline element (`initiative-collision`; info when one of them is completed or proposed), and when
a Work Package that triggers, flows to or feeds a Deliverable to another lands on a later Plateau than it
(`plateau-sequence`). render also writes operating-model.md, the baseline against the target operating model across
capabilities and maturity, value streams and business services, processes and functions, channels (interfaces, and any
element tagged with an optional `channel` or `channels`) and locations and trust zones, then the enablers: organization
and people, technology and platforms, data, and governance, when any architecture element carries a `gap` (with the operating
model transition diagram, views/diagrams/operating-model-transition.svg, a four-tier interaction model of channels, processes,
capabilities and enablers, at its top unless --no-diagrams, and an End-to-end interaction matrix from the same graph); traceability.md, each
Driver, Goal, Requirement and Constraint traced to the Gaps, Work Packages and Plateaus that address it, with the
requirements nothing addresses, when the model holds one; and business-case.md, the strategic intent, outcomes,
investment by Plateau and initiative, and readiness and risks, when manifest.yaml or an initiative carries a
`business_case` or an element carries `cost_estimate`, `benefit_summary` or `readiness` (all optional); and
portfolio-time.md, once the model holds an application or a zoned element: each application's TIME disposition
(Tolerate, Invest, Migrate, Eliminate) by the first of the deterministic rules in TIME_RULES (an optional
`time_disposition` override, then retirement with or without a successor, replacement by label, `gap` new or enhanced,
maturity uplift, else Tolerate), and the cross-trust-zone interface and data summary: every flow, triggering, serving
or access relationship whose ends sit in different trust zones (stated, from a Location, or carried from what hosts an
element), rated high, medium or low from its optional `encrypted` and `security_review` attributes, whether either end
changes, and whether it touches sensitive data. Nothing new is required in the YAML. The executive pack carries both;
`publish --pack brief` puts their scorecard in the Executive Decision Brief.

v2.0 tailoring: an optional `tailoring:` block in manifest.yaml ({preset: lite | standard | enterprise, domains, depth,
plateaus, breadth, deliverables}; shape in model-schema.yaml) scopes check, gate-check and handoff to the BDAT domains in
play, lets `plateaus: single_target` roadmaps go straight from Baseline to Target, and keeps a `lite` model that leaves
motivation or strategy empty free of findings about them. An optional `s2e_state: draft | confirmed` on an element or a
layer file passes the early phases and gates, and warns from Phases E and F on (`s2e-draft`, `s2e-confirmed`). Without
either, every command behaves as in v1.9.

v2.0 poly-repo: an optional `includes:` list in manifest.yaml ({path, alias?, readonly?: true}; a bare string is a path)
reads other architecture repositories, such as a shared enterprise baseline, as upstream context: their elements and
relationships join the model, so local relationships may reference them by id, but a local element may not redefine one
and nothing is ever written into them. Their own includes are followed; cycles are skipped (`include-cycle`) and a
missing one is an error (`include-missing`). With readonly (the default), warnings on upstream files are reported apart
as `upstream_findings` and never fail this repository. An optional `schema_version` ("2.0"; "1.0" when absent, as for
every v1.x repository) is printed by check and gate-check when stated, with the resolved `includes`.

A --rule-pack named togaf-archimate-rules.yaml (the pack's name before v0.2) that is missing or no longer loads
never fails the load: aea-rules.yaml beside it is used when it loads, else the bundled aea-rules.yaml beside this
script, with a `notice` and a structured warning ({code: legacy-rule-pack, severity, requested, used, bundled,
reason, skipped, action}) on stderr and in the `warnings` of check, init, rules, gate-check, ingest and
ingest-decision.

Exit 0 on success (check and audit: no errors; gate-check: no gate fails), 1 when check, audit, gate-check, render, export, publish,
handoff or trace finds problems, 2 on a usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import tomllib
from collections import Counter, defaultdict, deque
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import yaml

DEFAULT_RULE_PACK = Path(__file__).resolve().parent / "aea-rules.yaml"
LEGACY_RULE_PACK_NAME = "togaf-archimate-rules.yaml"  # the pack's name before v0.2.0; old installs still point at it
LEGACY_RULE_PACK_WARNING = "legacy-rule-pack"
MODEL_SCHEMA = Path(__file__).resolve().parent / "model-schema.yaml"
DIAGRAMS_SCRIPT = Path(__file__).resolve().parent / "aea_diagrams.py"  # optional: render skips diagrams, with a notice, without it
PUBLISH_SCRIPT = Path(__file__).resolve().parent / "aea_publish.py"  # needed by publish and handoff only
LATEST_PHASE_LAYERS = (("implementation", "ef"), ("technology", "d"), ("application", "c"), ("business", "b"), ("strategy", "a"), ("motivation", "preliminary"))
RELATIONSHIP_TYPES = {
    "composition", "aggregation", "assignment", "realization", "serving", "access",
    "influence", "triggering", "flow", "specialization", "association",
}
ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RELATIONSHIP_BASES = ("stated", "inferred", "assumed")
ACCESS_TYPES = {"access": "Access", "read": "Read", "write": "Write", "readwrite": "ReadWrite"}  # YAML -> exchange accessType
CHECK_KINDS = ("related", "reaches")  # generic completeness checks, configured entirely in the rule pack
VIEW_KINDS = ("catalog", "matrix")
VIEW_FIELDS = ("name", "id", "type", "description", "source", "gap", "gap_note", "attributes")
BUILT_IN_VIEWS = ("capability-map.md", "value-streams.md", "ownership.md", "motivation-trace.md", "gap-analysis.md", "roadmap.md", "gaps.md", "attributes.md", "operating-model.md",
                  "traceability.md", "portfolio-time.md", "business-case.md", "check-report.md", "diagrams.md")
IMPLEMENTATION_VIEW_TYPES = ("Work Package", "Plateau", "Gap")  # roadmap.md and gaps.md are written only when the model holds one
# ArchiMate implementation and migration elements plan change; they are not part of the architecture they plan, so
# capability realization, motivation traces, roadmap grouping and gap consistency never pass through them.
IMPLEMENTATION_TYPES = {"Work Package", "Deliverable", "Implementation Event", "Plateau", "Gap"}
VIEW_FILE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
GAP_STATUSES = ("unchanged", "enhanced", "new", "eliminated")
XML_SCRIPT = Path(__file__).resolve().parent / "aea_xml.py"  # export and import-archimate (ArchiMate® Model Exchange File Format)


def load_xml_module():
    """aea_xml.py beside this script, loaded once under the name `aea_xml` (it never imports this module)."""
    if "aea_xml" in sys.modules and getattr(sys.modules["aea_xml"], "__file__", None) == str(XML_SCRIPT):
        return sys.modules["aea_xml"]
    spec = importlib.util.spec_from_file_location("aea_xml", XML_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


aea_xml = load_xml_module()
EVIDENCE_SCRIPT = Path(__file__).resolve().parent / "aea_evidence.py"  # v2.1 evidence and provenance fields, check and Gate ef


def load_evidence_module():
    """aea_evidence.py beside this script, loaded once under the name `aea_evidence` (it never imports this module)."""
    if "aea_evidence" in sys.modules and getattr(sys.modules["aea_evidence"], "__file__", None) == str(EVIDENCE_SCRIPT):
        return sys.modules["aea_evidence"]
    spec = importlib.util.spec_from_file_location("aea_evidence", EVIDENCE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.1 evidence and provenance model lives in aea_evidence.py beside this script; it reads this module's helpers
# through `bind`, never by importing it. Its public names are re-exported here.
aea_evidence = load_evidence_module()
aea_evidence.bind(globals())
from aea_evidence import (  # noqa: E402  (re-exports)
    DEFAULT_MAX_EVIDENCE_AGE_DAYS, EVIDENCE_FIELDS, EVIDENCE_VALUES, VALIDATION_VALUES, evaluate_evidence_gate, validate_evidence,
)
ADR_SCRIPT = Path(__file__).resolve().parent / "aea_adr.py"  # v2.1 first-class ADRn records, lifecycle and options


def load_adr_module():
    """aea_adr.py beside this script, loaded once under the name `aea_adr` (it never imports this module)."""
    if "aea_adr" in sys.modules and getattr(sys.modules["aea_adr"], "__file__", None) == str(ADR_SCRIPT):
        return sys.modules["aea_adr"]
    spec = importlib.util.spec_from_file_location("aea_adr", ADR_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.1 ADRn model (an optional `adrs:` list in any layer file) lives in aea_adr.py beside this script; it reads this
# module's helpers through `bind`, never by importing it. Its public names are re-exported here.
aea_adr = load_adr_module()
aea_adr.bind(globals())
from aea_adr import (  # noqa: E402  (re-exports)
    ADR_STATUSES, ADR_TRANSITIONS, OPTION_STATUSES, detect_material_changes, flag_adrs_for_review, transition_adr,
    validate_adr_transition, validate_adrs,
)
CI_SCRIPT = Path(__file__).resolve().parent / "aea_ci.py"  # v2.1 pr-check (SARIF 2.1.0) and query --touches


def load_ci_module():
    """aea_ci.py beside this script, loaded once under the name `aea_ci` (it never imports this module)."""
    if "aea_ci" in sys.modules and getattr(sys.modules["aea_ci"], "__file__", None) == str(CI_SCRIPT):
        return sys.modules["aea_ci"]
    spec = importlib.util.spec_from_file_location("aea_ci", CI_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.1 CI gate and agent context slice live in aea_ci.py beside this script; it reads this module's helpers through
# `bind`, never by importing it. Its public names are re-exported here.
aea_ci = load_ci_module()
aea_ci.bind(globals())
from aea_ci import findings_to_sarif, query_touches, run_pr_check_core  # noqa: E402  (re-exports)
PROCESS_SCRIPT = Path(__file__).resolve().parent / "aea_process.py"  # v2.2 lightweight business process architecture


def load_process_module():
    """aea_process.py beside this script, loaded once under the name `aea_process` (it never imports this module)."""
    if "aea_process" in sys.modules and getattr(sys.modules["aea_process"], "__file__", None) == str(PROCESS_SCRIPT):
        return sys.modules["aea_process"]
    spec = importlib.util.spec_from_file_location("aea_process", PROCESS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.2 process hierarchy (an optional `processes:` list in any layer file) lives in aea_process.py beside this
# script; it reads this module's helpers through `bind`, never by importing it. Its public names are re-exported here.
aea_process = load_process_module()
aea_process.bind(globals())
from aea_process import (  # noqa: E402  (re-exports)
    build_process_tree, format_process_markdown, get_processes, summarize_process_states, validate_processes,
)
TIER_SCRIPT = Path(__file__).resolve().parent / "aea_tier.py"  # v2.2 adaptive engagement tiers and tier routing


def load_tier_module():
    """aea_tier.py beside this script, loaded once under the name `aea_tier` (it never imports this module)."""
    if "aea_tier" in sys.modules and getattr(sys.modules["aea_tier"], "__file__", None) == str(TIER_SCRIPT):
        return sys.modules["aea_tier"]
    spec = importlib.util.spec_from_file_location("aea_tier", TIER_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.2 engagement tiers (an optional `tier:` in manifest.yaml) live in aea_tier.py beside this script; it reads this
# module's helpers through `bind`, never by importing it. Its public names are re-exported here.
aea_tier = load_tier_module()
aea_tier.bind(globals())
from aea_tier import classify_tier, format_tier_markdown, get_tier_profile, validate_tier_config  # noqa: E402  (re-exports)
IMPACT_SCRIPT = Path(__file__).resolve().parent / "aea_impact.py"  # v1.4 and v2.3 impact analysis


def load_impact_module():
    """aea_impact.py beside this script, loaded once under the name `aea_impact` (it never imports this module)."""
    if "aea_impact" in sys.modules and getattr(sys.modules["aea_impact"], "__file__", None) == str(IMPACT_SCRIPT):
        return sys.modules["aea_impact"]
    spec = importlib.util.spec_from_file_location("aea_impact", IMPACT_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module

ARCHIMATE_NS, XSI_NS, XML_LANG = aea_xml.ARCHIMATE_NS, aea_xml.XSI_NS, aea_xml.XML_LANG
GENERATED_NOTE = "_Generated by `aea_model.py {command}` from `model/*.yaml`. Edit the YAML, not this file._"
REQUIRED_KEYS = {
    "elements": ("togaf",),
    "relationships": ("source", "type", "target"),
    "forbidden": ("source", "type", "target", "why"),
    "completeness": ("check",),
}
RULE_STATUSES = ("unverified", "verified", "house-rule")
SETTLED = ("verified", "house-rule")
RULE_ID = re.compile(r"^[ERG]\d{2,}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LEGACY_RULE_KEYS = ("verified", "ref", "between_layer", "decision", "citation")
VERIFIED_VIA = {"verified": ("practitioner-review", "archi-import"), "house-rule": ("house-rule",)}
MANIFEST_FILE = "manifest.yaml"  # optional, beside model/: the `initiatives` registry
INITIATIVE_STATUSES = ("active", "proposed", "completed")
INITIATIVE_KEYS = ("initiative", "initiatives")  # either or both, on an element, relationship or open question
# What two initiatives may not change at once without a decision: capabilities, applications and technology nodes,
# and any element the baseline already holds (its `gap` is not `new`).
COLLISION_TYPES = {"Capability", "Application Component", "Node", "Device", "System Software", "Technology Service"}
CHANGE_LABELS = {"replaces", "retires", "modifies"}  # a relationship with one of these labels changes its target
# Optional business case metadata: on any element (read on Work Packages and Goals), top level or under `attributes`;
# and `business_case` on manifest.yaml and on each `initiatives` entry. None is required; a model without them is unchanged.
BUSINESS_FIELDS = ("cost_estimate", "benefit_summary", "readiness")
BUSINESS_CASE_TEXT = ("strategic_intent", "summary", "sponsor", "currency", "readiness")
BUSINESS_CASE_LISTS = ("outcomes", "risks")
# v2.0 tailoring (optional `tailoring:` in manifest.yaml): a preset and overrides along the four TOGAF® scoping
# dimensions, plus the deliverables in play. Absent, the model is judged exactly as before (the `standard` scope).
TAILORING_DOMAINS = ("business", "data", "application", "technology")  # the BDAT architecture domains
TAILORING_DEPTHS = ("strategic", "segment", "capability")
TAILORING_PLATEAUS = ("single_target", "multi_transition")
TAILORING_BREADTHS = ("enterprise", "domain", "initiative")
TAILORING_PRESETS = {
    "lite": {"domains": ["business", "application"], "depth": "strategic", "plateaus": "single_target", "breadth": "initiative"},
    "standard": {"domains": list(TAILORING_DOMAINS), "depth": "capability", "plateaus": "multi_transition", "breadth": "enterprise"},
    "enterprise": {"domains": list(TAILORING_DOMAINS), "depth": "capability", "plateaus": "multi_transition", "breadth": "enterprise"},
}
TAILORING_KEYS = ("preset", "domains", "depth", "plateaus", "breadth", "deliverables")
LITE_OPTIONAL_LAYERS = ("motivation", "strategy")  # non-core layers a `lite` team may leave unmodelled without warnings
DATA_DOMAIN_TYPES = {"Data Object"}  # ArchiMate® types of the data domain; the rule pack keeps them in application.yaml
# Progressive S2E (strategy to execution) state on an element, or on a whole layer file as its elements' default.
S2E_STATES = ("draft", "confirmed")
S2E_KEYS = ("s2e_state", "readiness_state")
S2E_LATE_PHASES = ("ef", "g", "h")  # phases whose checks warn on elements still in draft
# v2.0 manifest schema version and poly-repo includes. A manifest stating no `schema_version` is read as 1.0 (every v1.x
# repository), with no change in behaviour; `includes:` lists other architecture repositories read as upstream context.
SCHEMA_VERSION = "2.0"  # the newest manifest schema this aea reads
LEGACY_SCHEMA_VERSION = "1.0"  # assumed when manifest.yaml states none
SCHEMA_VERSION_PATTERN = re.compile(r"^(\d+)\.(\d+)$")
INCLUDE_KEYS = ("path", "alias", "readonly")
INCLUDE_SEPARATOR = ":"  # an included file is labelled `<alias>:model/<layer>.yaml` in findings and views


class InputError(Exception):
    """A file that cannot be read, parsed or used; reported with exit 2."""


# ---------------------------------------------------------------- loading


def load_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise InputError(f"not found: {path}") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    except (yaml.YAMLError, ValueError) as exc:  # ValueError: an unquoted impossible date such as 2027-02-30
        raise InputError(f"invalid YAML in {path}: {exc}") from exc


def entries_of(data: dict, section: str, path: Path, required: tuple) -> list[dict]:
    items = data.get(section) or []
    if not isinstance(items, list):
        raise InputError(f"rule pack {path}: `{section}` must be a list")
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise InputError(f"rule pack {path}: {section}[{i}] must be a mapping")
        missing = [k for k in required if k not in item]
        if missing:
            raise InputError(f"rule pack {path}: {section}[{i}] lacks {', '.join(missing)}")
    return items


def as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def rule_problems(entry: dict) -> list[str]:
    """What stops one rule from counting: its id, status and the evidence its status needs."""
    problems = [f"`{k}` is an earlier rule pack schema; use `status`, `rationale`, `verified_via`, `verified_by` and `verified_on`" for k in LEGACY_RULE_KEYS if k in entry]
    if not isinstance(entry.get("id"), str) or not RULE_ID.match(entry["id"]):
        problems.append("`id` must be E, R or G followed by a number, such as R07")
    status = entry.get("status")
    if status not in RULE_STATUSES:
        problems.append(f"`status` is {status!r}; use one of {', '.join(RULE_STATUSES)}")
    if not isinstance(entry.get("rationale"), str) or not entry["rationale"].strip():
        problems.append("`rationale` must be one sentence of what the rule is for")
    if status in VERIFIED_VIA:
        via = entry.get("verified_via")
        methods = via if isinstance(via, list) else [via]  # one method, or a list such as [practitioner-review, archi-import]
        if not methods or len(set(map(str, methods))) != len(methods) or any(m not in VERIFIED_VIA[status] for m in methods):
            problems.append(f"a {status} rule needs `verified_via`: {' or '.join(VERIFIED_VIA[status])}, or a list of them without repeats")
    if status in SETTLED:
        if not isinstance(entry.get("verified_by"), str) or not entry["verified_by"].strip():
            problems.append(f"a {status} rule needs `verified_by`")
        if not isinstance(entry.get("verified_on"), str) or not DATE.match(entry["verified_on"]):
            problems.append(f"a {status} rule needs `verified_on` as a quoted YYYY-MM-DD date")
    return problems


def settled(entry: dict) -> bool:
    return entry.get("status") in SETTLED


def load_pack(rule_pack: str | None) -> "RulePack":
    """The rule pack at `rule_pack`, or the default beside this script. A pack still named
    togaf-archimate-rules.yaml that is missing or fails to load is a stale config from before the
    v0.2.0 rename: it never fails the load. aea-rules.yaml beside it is used when that loads, else the
    bundled aea-rules.yaml beside this script, with `warning` (structured) and `notice` (one line) set."""
    path = Path(rule_pack) if rule_pack else DEFAULT_RULE_PACK
    if path.name != LEGACY_RULE_PACK_NAME:
        return RulePack(load_yaml(path), path)
    try:
        return RulePack(load_yaml(path), path)  # a legacy-named pack migrated to the current schema still counts
    except InputError as exc:
        reason = str(exc)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:  # a v0.1 pack can be malformed in ways the schema checks do not name
        reason = f"rule pack {path} is malformed ({type(exc).__name__}: {exc})"
    skipped, pack = [], None
    for candidate in dict.fromkeys((path.with_name(DEFAULT_RULE_PACK.name), DEFAULT_RULE_PACK)):
        if not candidate.is_file():
            continue
        try:
            pack = RulePack(load_yaml(candidate), candidate)
            break
        except InputError as exc:
            skipped.append({"path": str(candidate), "reason": str(exc)})
    if pack is None:  # only when the bundled pack itself is broken or gone: the install, not the config, is at fault
        raise InputError((f"{path} is the rule pack's name before v0.2.0 and does not load ({reason}), and no aea-rules.yaml loads in its place: "
                         + "; ".join(f"{s['path']}: {s['reason']}" for s in skipped)) if skipped else f"{DEFAULT_RULE_PACK} is missing; reinstall the aea module")
    action = f"Point modules.aea.rule_pack in _bmad/config.toml at {pack.path}, or migrate your tailored copy."
    pack.warning = {"code": LEGACY_RULE_PACK_WARNING, "severity": "warning", "requested": str(path), "used": str(pack.path),
                    "bundled": pack.path == DEFAULT_RULE_PACK, "reason": reason, "skipped": skipped, "action": action}
    pack.notice = f"{path} is the rule pack's name before v0.2.0 and does not load ({reason}); used {pack.path} instead. {action}"
    print(json.dumps({"warning": pack.warning, "notice": pack.notice}), file=sys.stderr)
    return pack


def with_pack_warning(result: dict, pack: "RulePack") -> dict:
    """Carries a replaced rule pack's `notice` and structured `warnings` into a command's JSON result."""
    if pack.notice:
        result["notice"] = pack.notice
    if pack.warning:
        result["warnings"] = [pack.warning]
    return result


class RulePack:
    notice: str | None = None  # set by load_pack when it replaced a stale pack
    warning: dict | None = None  # the same, structured: {code, severity, requested, used, bundled, reason, skipped, action}

    def __init__(self, data, path: Path):
        if not isinstance(data, dict):
            raise InputError(f"rule pack {path} is not a mapping")
        self.path = path
        self.layers = list(data.get("layers") or [])
        self.elements, self.unmapped = {}, {}
        for e in entries_of(data, "elements", path, REQUIRED_KEYS["elements"]):
            if "model_as" in e:
                self.unmapped[e["togaf"]] = e
            elif "archimate" in e and "layer" in e:
                self.elements[e["togaf"]] = e
            else:
                raise InputError(f"rule pack {path}: {e.get('id', e['togaf'])} needs `archimate` and `layer`, or `model_as`")
        self.relationships = entries_of(data, "relationships", path, REQUIRED_KEYS["relationships"])
        self.phases = {}
        for phase, spec in (data.get("phases") or {}).items():
            spec = spec if isinstance(spec, dict) else {}
            types = spec.get("types") or {}
            if not isinstance(types, dict) or any(not isinstance(v, list) for v in types.values()):
                raise InputError(f"rule pack {path}: phases.{phase}.types must map a layer to a list of TOGAF® entity types")
            self.phases[str(phase)] = {
                "layers": list(spec.get("layers") or []),
                "types": {str(k): list(v) for k, v in types.items()},
                "append_only": list(spec.get("append_only") or []),
                "append_relationships": list(spec.get("append_relationships") or []),
                "gap_types": list(spec.get("gap_types") or []),
                "source_pattern": None,
                "source_hint": spec.get("source_hint") or "",
                "forbidden": entries_of(spec, "forbidden", path, REQUIRED_KEYS["forbidden"]),
                "completeness": entries_of(spec, "completeness", path, REQUIRED_KEYS["completeness"]),
            }
            if spec.get("source_pattern") is not None:
                if not isinstance(spec["source_pattern"], str) or not isinstance(spec.get("source_hint"), str) or not spec["source_hint"]:
                    raise InputError(f"rule pack {path}: phases.{phase}.source_pattern must be a regular expression, with a `source_hint` saying the form in words")
                try:
                    self.phases[str(phase)]["source_pattern"] = re.compile(spec["source_pattern"], re.IGNORECASE)
                except re.error as exc:
                    raise InputError(f"rule pack {path}: phases.{phase}.source_pattern: {exc}") from exc
            for allowance in self.phases[str(phase)]["append_relationships"]:
                if not isinstance(allowance, dict) or not isinstance(allowance.get("layer"), str) or allowance.get("type") not in RELATIONSHIP_TYPES or (allowance.get("label") is not None and not isinstance(allowance["label"], str)):
                    raise InputError(f"rule pack {path}: phases.{phase}.append_relationships entries are {{layer, type, label?}}")
            for entry in self.phases[str(phase)]["completeness"]:
                problems = generic_check_problems(entry)
                if problems:
                    raise InputError(f"rule pack {path}: phases.{phase} check {entry.get('id', entry['check'])}: " + "; ".join(problems))
        self.views = parse_views(data.get("views"), path)
        self.entity_aliases = parse_entity_aliases(data.get(ENTITY_ALIASES_KEY), self, path)
        seen = {}
        for _, entry in self.entries():
            label = entry.get("id") or entry.get("togaf") or entry.get("check") or f"{entry.get('source')} {entry.get('type')} {entry.get('target')}"
            problems = rule_problems(entry)
            if problems:
                raise InputError(f"rule pack {path}: rule {label}: " + "; ".join(problems))
            if entry["id"] in seen:
                raise InputError(f"rule pack {path}: rule id {entry['id']} is used twice")
            seen[entry["id"]] = entry

    def entries(self):
        for entry in list(self.elements.values()) + list(self.unmapped.values()):
            yield "elements", entry
        for entry in self.relationships:
            yield "relationships", entry
        for phase, spec in self.phases.items():
            for kind in ("forbidden", "completeness"):
                for entry in spec[kind]:
                    yield f"phases.{phase}.{kind}", entry

    def allowing_rule(self, source_type: str, rel_type: str, target_type: str, source_layer: str):
        """The rule that allows this relationship between ArchiMate types, or None. Typed rules first."""
        for rule in self.relationships:
            if rule["source"] != "any" and rule["source"] == source_type and rel_type in as_list(rule["type"]) and target_type in as_list(rule["target"]):
                return rule
        for rule in self.relationships:
            if rule["source"] != "any" or rel_type not in as_list(rule["type"]):
                continue
            if rule.get("same_type") and source_type != target_type:
                continue
            if rule.get("source_layers") and source_layer not in rule["source_layers"]:
                continue
            if source_type in (rule.get("source_exclude") or []):
                continue
            if rule.get("target_types") and target_type not in rule["target_types"]:
                continue
            return rule
        return None

    def forbidding_rule(self, phase: str, source_type: str, rel_type: str, target_type: str):
        for rule in (self.phases.get(phase) or {}).get("forbidden", []):
            if rule["source"] == source_type and rule["type"] == rel_type and rule["target"] == target_type:
                return rule
        return None

    def completeness(self, phase: str) -> dict[str, dict]:
        return {c["check"]: c for c in (self.phases.get(phase) or {}).get("completeness", [])}

    def gap_types(self) -> tuple:
        """TOGAF types the gap analysis covers: every phase's `gap_types` in pack order, or the v0.1 set."""
        found = []
        for spec in self.phases.values():
            found += [t for t in spec["gap_types"] if t not in found]
        return tuple(found) or GAP_MATRIX_TYPES


def names_list(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) and v for v in value)


def generic_check_problems(entry: dict) -> list[str]:
    """Shape problems of a `kind: related | reaches` completeness check; none for a built-in check."""
    kind = entry.get("kind")
    if kind is None:
        return []
    if kind not in CHECK_KINDS:
        return [f"`kind` is {kind!r}; use one of {', '.join(CHECK_KINDS)}, or leave it out for a built-in check"]
    problems = [] if names_list(entry.get("subject")) else ["`subject` must be a list of TOGAF® entity or ArchiMate® element type names"]
    if entry.get("pending") is not None and not isinstance(entry["pending"], bool):
        problems.append("`pending` must be true or false")
    if entry.get("subject_gap") is not None and (not isinstance(entry["subject_gap"], list) or not entry["subject_gap"] or any(g not in GAP_STATUSES for g in entry["subject_gap"])):
        problems.append(f"`subject_gap` must be a list of gap values: {', '.join(GAP_STATUSES)}")
    if kind == "related":
        if entry.get("direction") not in ("out", "in"):
            problems.append("`direction` must be `out` (subject is the source) or `in` (subject is the target)")
        if not all(r in RELATIONSHIP_TYPES for r in as_list(entry.get("relationship"))) or not entry.get("relationship"):
            problems.append("`relationship` must be a relationship type or a list of them")
        if not names_list(entry.get("other")):
            problems.append("`other` must be a list of TOGAF® entity or ArchiMate® element type names")
        for key in ("min", "max"):
            value = entry.get(key)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                problems.append(f"`{key}` must be a whole number, 0 or more")
        if entry.get("label") is not None and not isinstance(entry["label"], str):
            problems.append("`label` must be text")
    else:
        along = entry.get("along")
        if not isinstance(along, list) or not along or any(not isinstance(s, dict) or s.get("relationship") not in RELATIONSHIP_TYPES or s.get("direction") not in ("out", "in") for s in along):
            problems.append("`along` must be a list of {relationship, direction: out | in}")
        if not names_list(entry.get("anchors")):
            problems.append("`anchors` must be a list of TOGAF® entity or ArchiMate® element type names")
        value = entry.get("max_steps")
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
            problems.append("`max_steps` must be a whole number, 1 or more")
    return problems


def parse_views(views, path: Path) -> list[dict]:
    """The rule pack's top-level `views`: generated catalogs and matrices, kept apart from the rules."""
    if views is None:
        return []
    if not isinstance(views, list):
        raise InputError(f"rule pack {path}: `views` must be a list")
    seen = set()
    for i, view in enumerate(views):
        where = f"rule pack {path}: views[{i}]"
        if not isinstance(view, dict):
            raise InputError(f"{where} must be a mapping")
        file = view.get("file")
        if not isinstance(file, str) or not VIEW_FILE.match(file) or file in BUILT_IN_VIEWS or file in seen:
            raise InputError(f"{where}: `file` must be a unique kebab-case .md name, not one of {', '.join(BUILT_IN_VIEWS)}")
        seen.add(file)
        if view.get("kind") not in VIEW_KINDS:
            raise InputError(f"{where}: `kind` must be one of {', '.join(VIEW_KINDS)}")
        if not isinstance(view.get("title"), str) or not names_list(view.get("rows")):
            raise InputError(f"{where}: needs a `title` and `rows`, a list of type names")
        if view.get("intro") is not None and not isinstance(view["intro"], str):
            raise InputError(f"{where}: `intro` must be text")
        if view["kind"] == "catalog":
            columns = view.get("columns")
            if not isinstance(columns, list) or not columns:
                raise InputError(f"{where}: a catalog needs `columns`")
            for column in columns:
                ok = isinstance(column, dict) and isinstance(column.get("heading"), str)
                if ok and "field" in column:
                    ok = column["field"] in VIEW_FIELDS
                elif ok and "attribute" in column:
                    ok = isinstance(column["attribute"], str) and bool(column["attribute"])
                elif ok:
                    ok = column.get("relationship") in RELATIONSHIP_TYPES and column.get("direction") in ("out", "in") and names_list(column.get("other"))
                if not ok:
                    raise InputError(f"{where}: each column is {{heading, field: {' | '.join(VIEW_FIELDS)}}}, {{heading, attribute: <name>}} or {{heading, relationship, direction: out | in, other, label?}}")
        else:
            paths = view.get("paths")
            if not names_list(view.get("columns")) or not isinstance(paths, list) or not paths or any(
                not isinstance(p, list) or not p or any(not isinstance(s, dict) or s.get("relationship") not in RELATIONSHIP_TYPES or s.get("direction") not in ("out", "in") for s in p) for p in paths
            ):
                raise InputError(f"{where}: a matrix needs `columns` (type names) and `paths`, a list of step lists {{relationship, direction}}")
            if view.get("cell", "mark") not in ("mark", "access"):
                raise InputError(f"{where}: `cell` must be `mark` or `access`")
    return views


def bad_fields(item: dict, strings: tuple, required: tuple = (), integers: tuple = ()) -> list[str]:
    """Field problems that would break checking or rendering: missing, or the wrong scalar type."""
    problems = [f"`{k}` is missing" for k in required if item.get(k) in (None, "")]
    for key in strings:
        if item.get(key) is not None and not isinstance(item[key], str):
            problems.append(f"`{key}` must be text")
    for key in integers:
        value = item.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
            problems.append(f"`{key}` must be a whole number")
    return problems


class Model:
    def __init__(self, repository: Path, allow_missing: bool = False):
        self.repository = repository
        model_dir = repository / "model"
        self.files: dict[str, object] = {}
        self.elements: dict[str, dict] = {}
        self.relationships: list[dict] = []
        self.open_questions: list[dict] = []
        self.adrs: list[dict] = []  # v2.1 ADRn records from any layer file's `adrs:` (aea_adr.py)
        self.processes: list = []  # v2.2 process records from any layer file's `processes:` (aea_process.py)
        self.manifest = None  # manifest.yaml beside model/, when there is one
        self.initiatives: dict[str, dict] = {}  # its `initiatives` registry, by id
        self.initiative: dict | None = None  # set on a copy scoped by `scope_to_initiative`
        self.full: "Model | None" = None  # the whole model a scoped copy was cut from
        self.tailoring: dict = default_tailoring()  # manifest.yaml `tailoring:`, resolved; the standard scope when absent
        self.schema_version: dict = {"value": LEGACY_SCHEMA_VERSION, "declared": False}  # manifest.yaml `schema_version`
        self.includes: list[dict] = []  # manifest.yaml `includes:`, resolved: upstream repositories read as context
        if not model_dir.is_dir():
            if not allow_missing:
                raise InputError(f"no model folder at {model_dir}")
            return
        for path in sorted(model_dir.glob("*.yaml")):
            self.files[path.stem] = load_yaml(path) or {}
        if (repository / MANIFEST_FILE).is_file():
            self.manifest = load_yaml(repository / MANIFEST_FILE) or {}

    def index_manifest(self, findings: list):
        """The manifest's `initiatives` registry: each entry {id, name?, status?, owner?}, ids unique and kebab-case."""
        if self.manifest is None:
            return
        if not isinstance(self.manifest, dict):
            findings.append(finding("error", "schema", f"{MANIFEST_FILE} is not a mapping", file=MANIFEST_FILE))
            return
        if self.manifest.get("schema_version") is not None:
            self.schema_version, problems, notes = resolve_schema_version(self.manifest["schema_version"])
            for problem in problems:
                findings.append(finding("error", "schema", f"schema_version: {problem}", file=MANIFEST_FILE))
            for note in notes:
                findings.append(finding("warning", "schema-version", note, file=MANIFEST_FILE))
        if self.manifest.get("includes") is not None:
            if self.schema_version["declared"] and schema_major(self.schema_version["value"]) < 2:
                findings.append(finding("error", "schema", f"`includes` needs schema_version {SCHEMA_VERSION} or later; this manifest states "
                                        f"{self.schema_version['value']}", file=MANIFEST_FILE))
            else:
                self.includes = resolve_includes(self.repository, self.manifest["includes"], findings)
        if self.manifest.get("tailoring") is not None:
            self.tailoring, problems = resolve_tailoring(self.manifest["tailoring"])
            if problems:
                findings.append(finding("error", "schema", "tailoring: " + "; ".join(problems), file=MANIFEST_FILE))
        entries = self.manifest.get("initiatives") or []
        if not isinstance(entries, list):
            findings.append(finding("error", "schema", "`initiatives` must be a list", file=MANIFEST_FILE))
            return
        if self.manifest.get("business_case") is not None:
            problems = business_case_problems(self.manifest["business_case"], "business_case")
            if problems:
                findings.append(finding("error", "schema", "; ".join(problems), file=MANIFEST_FILE))
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict):
                findings.append(finding("error", "schema", f"initiatives[{i}] must be a mapping", file=MANIFEST_FILE))
                continue
            iid = entry.get("id")
            problems = [] if isinstance(iid, str) and ID_PATTERN.match(iid) else [f"id {iid!r} is missing or not kebab-case"]
            problems += bad_fields(entry, strings=("name", "status", "owner", "description"))
            if entry.get("business_case") is not None:
                problems += business_case_problems(entry["business_case"], "business_case")
            if not problems and entry.get("status") is not None and entry["status"] not in INITIATIVE_STATUSES:
                problems.append(f"`status` is {entry['status']!r}; use one of {', '.join(INITIATIVE_STATUSES)}")
            if not problems and iid in self.initiatives:
                problems.append(f"initiative id {iid!r} is listed twice")
            if problems:
                findings.append(finding("error", "schema", f"initiatives[{i}]: " + "; ".join(problems), file=MANIFEST_FILE))
                continue
            self.initiatives[iid] = {"id": iid, **{k: entry[k] for k in ("name", "status", "owner") if entry.get(k) is not None}}

    def index(self, findings: list, pack: RulePack):
        self.schema_version = {"value": LEGACY_SCHEMA_VERSION, "declared": False}
        self.includes = []
        self.adrs = []
        self.processes = []
        self.index_manifest(findings)
        # Upstream includes first, so a local element redefining an upstream id is the one reported.
        for include in self.includes:
            for layer, data in include["files"].items():
                self._index_file(layer, data, f"{include['alias']}{INCLUDE_SEPARATOR}model/{layer}.yaml", findings, pack, include)
        for layer, data in self.files.items():
            self._index_file(layer, data, f"model/{layer}.yaml", findings, pack, None)

    def _index_file(self, layer: str, data, file: str, findings: list, pack: RulePack, include: dict | None):
        """Index one layer file: the repository's own, or an included repository's (its items tagged `_included`)."""
        if not isinstance(data, dict):
            findings.append(finding("error", "schema", f"{file} is not a mapping", file=file))
            return
        if data.get("layer") != layer:
            findings.append(finding("error", "schema", f"`layer` is {data.get('layer')!r}, expected {layer!r} to match the file name", file=file))
        if layer not in pack.layers:
            findings.append(finding("error", "schema", f"{layer!r} is not a layer in the rule pack", file=file))
        problems = s2e_problems(data)
        if problems:
            findings.append(finding("error", "schema", "; ".join(problems), file=file))
        for section in ("elements", "relationships", "open_questions"):
            items = data.get(section) or []
            if not isinstance(items, list):
                findings.append(finding("error", "schema", f"`{section}` must be a list", file=file))
                continue
            if include and include["readonly"] and section == "open_questions":
                continue  # a read-only upstream's open questions are its own to answer
            for i, item in enumerate(items):
                if not isinstance(item, dict):
                    findings.append(finding("error", "schema", f"{section}[{i}] must be a mapping", file=file))
                    continue
                item = dict(item)
                if include and section != "open_questions":
                    item["_included"] = include["alias"]
                getattr(self, f"_add_{section}")(item, file, layer, findings)
        self._add_adrs(data.get("adrs"), file, findings, include)
        self._add_processes(data.get("processes"), file, findings, include)

    def _add_processes(self, items, file: str, findings: list, include: dict | None):
        """A layer file's optional `processes:` list, each mapping tagged with its file (other entries kept as given);
        validate_processes checks the records."""
        if items is None:
            return
        if not isinstance(items, list):
            findings.append(finding("error", "process-schema", "`processes` must be a list", file=file))
            return
        for item in items:
            if isinstance(item, dict):
                item = {**item, "_file": file, **({"_included": include["alias"]} if include else {})}
            self.processes.append(item)

    def _add_adrs(self, items, file: str, findings: list, include: dict | None):
        """A layer file's optional `adrs:` list, each record tagged with its file; validate_adrs checks the records."""
        if items is None:
            return
        if not isinstance(items, list):
            findings.append(finding("error", "schema", "`adrs` must be a list", file=file))
            return
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                findings.append(finding("error", "schema", f"adrs[{i}] must be a mapping", file=file))
                continue
            item = {**item, "_file": file}
            if include:
                item["_included"] = include["alias"]
            self.adrs.append(item)

    def _add_elements(self, element: dict, file: str, layer: str, findings: list):
        element["_file"], element["_layer"] = file, layer
        eid = element.get("id")
        if not isinstance(eid, str) or not ID_PATTERN.match(eid):
            findings.append(finding("error", "schema", f"element id {eid!r} is missing or not kebab-case", file=file))
            return
        problems = bad_fields(element, strings=("type", "name", "description", "source", "gap", "gap_note"), required=("type",), integers=("order",))
        if not problems and element.get("gap") is not None and element["gap"] not in GAP_STATUSES:
            problems.append(f"`gap` is {element['gap']!r}; use one of {', '.join(GAP_STATUSES)}")
        sensitivity_errors, sensitivity_warnings = sensitivity_problems(element) if not attribute_problems(element) else ([], [])
        problems += attribute_problems(element) + initiative_problems(element) + business_field_problems(element) + s2e_problems(element)
        problems += sensitivity_errors
        if problems:
            findings.append(finding("error", "schema", "; ".join(problems), file=file, element=eid))
            return
        if eid in self.elements:
            other = self.elements[eid]
            if other.get("_included") and not element.get("_included"):
                findings.append(finding("error", "schema", f"element id {eid!r} is already defined upstream in {other['_file']} (include "
                                        f"`{other['_included']}`); reference it by id instead of redefining it here", file=file, element=eid))
                return
            findings.append(finding("error", "schema", f"duplicate element id {eid!r} (also in {other['_file']})", file=file, element=eid))
            return
        self.elements[eid] = element
        findings += [finding("warning", "sensitivity-attribute", w, file=file, element=eid) for w in sensitivity_warnings]

    def _add_relationships(self, rel: dict, file: str, layer: str, findings: list):
        rel["_file"], rel["_layer"] = file, layer
        problems = bad_fields(rel, strings=("source", "type", "target", "label", "basis", "access"), required=("source", "type", "target"))
        if not problems and rel.get("basis") is not None and rel["basis"] not in RELATIONSHIP_BASES:
            problems.append(f"`basis` is {rel['basis']!r}; use one of {', '.join(RELATIONSHIP_BASES)}")
        if not problems and rel.get("access") is not None:
            if rel["type"] != "access":
                problems.append("`access` applies only to an `access` relationship")
            elif rel["access"] not in ACCESS_TYPES:
                problems.append(f"`access` is {rel['access']!r}; use one of {', '.join(ACCESS_TYPES)}")
        problems += attribute_problems(rel) + initiative_problems(rel)
        if problems:
            findings.append(finding("error", "schema", f"relationship {rel.get('source')!r} -> {rel.get('target')!r}: " + "; ".join(problems), file=file))
            return
        self.relationships.append(rel)

    def _add_open_questions(self, question: dict, file: str, layer: str, findings: list):
        problems = bad_fields(question, strings=("about", "question", "owner", "change_request"), required=("question",)) + initiative_problems(question)
        if problems:
            findings.append(finding("error", "schema", "open question: " + "; ".join(problems), file=file))
            return
        entry = {"about": question.get("about", "model"), "question": question.get("question", ""), "owner": question.get("owner"), "file": file}
        if question.get("change_request"):  # only when given, so unlinked models print exactly as before
            entry["change_request"] = question["change_request"]
        if initiatives_of(question):  # only when tagged, so untagged models print exactly as before
            entry["initiatives"] = initiatives_of(question)
        self.open_questions.append(entry)


def initiative_problems(item: dict) -> list[str]:
    """`initiative` is one kebab-case initiative id; `initiatives` a list of them. Both are optional."""
    problems = []
    one, many = item.get("initiative"), item.get("initiatives")
    if one is not None and not (isinstance(one, str) and ID_PATTERN.match(one)):
        problems.append("`initiative` must be one kebab-case initiative id")
    if many is not None and not (isinstance(many, list) and all(isinstance(i, str) and ID_PATTERN.match(i) for i in many)):
        problems.append("`initiatives` must be a list of kebab-case initiative ids")
    return problems


def initiatives_of(item: dict) -> list[str]:
    """The initiatives an element, relationship or open question belongs to, in the order written; none = shared."""
    found = [item["initiative"]] if isinstance(item.get("initiative"), str) else []
    found += [i for i in item.get("initiatives") or [] if isinstance(i, str)] if isinstance(item.get("initiatives"), list) else []
    return list(dict.fromkeys(found))


def in_initiative(item: dict, initiative: str) -> bool:
    """Whether an item is in an initiative's scope: shared (tagged with no initiative), or tagged with this one."""
    tags = initiatives_of(item)
    return not tags or initiative in tags


def initiative_status(model: "Model", initiative: str) -> str:
    """An initiative's registry status; one the registry does not list (or with no status) counts as active."""
    return (model.initiatives.get(initiative) or {}).get("status") or "active"


def initiative_label(entry: dict) -> str:
    """`Name (`id`), status, owner X` for a scope stamp on views, packs and handoffs."""
    text = f"{entry['name']} (`{entry['id']}`)" if entry.get("name") else f"`{entry['id']}`"
    return text + "".join(f", {part}" for part in (entry.get("status"), f"owner {entry['owner']}" if entry.get("owner") else None) if part)


def initiative_stamp(entry: dict) -> str:
    return f"_Initiative scope: {initiative_label(entry)}. Shared enterprise elements, plus those tagged for this initiative; other initiatives' work is left out._"


def resolve_initiative(model: "Model", initiative: str) -> dict:
    """The registry entry for `--initiative`; refused when the registry does not list it, or, with no registry,
    when nothing in the model is tagged with it."""
    if not ID_PATTERN.match(initiative):
        raise InputError(f"--initiative {initiative!r} is not a kebab-case initiative id")
    if initiative in model.initiatives:
        return model.initiatives[initiative]
    if model.initiatives:
        raise InputError(f"--initiative {initiative!r} is not in the `initiatives` registry of {MANIFEST_FILE}; it lists {', '.join(sorted(model.initiatives))}")
    items = list(model.elements.values()) + model.relationships + model.open_questions
    if not any(initiative in initiatives_of(item) for item in items):
        raise InputError(f"--initiative {initiative!r}: no element, relationship or open question is tagged with it, and there is no {MANIFEST_FILE} registry")
    return {"id": initiative}


def scope_to_initiative(model: "Model", initiative: str) -> "Model":
    """A copy of the model holding the shared enterprise elements and those of one initiative: elements tagged with
    no initiative or with this one, the relationships (in scope themselves) among them, and the open questions in
    scope about them. A relationship to an element the whole model lacks stays, so `check` still reports it dangling."""
    entry = resolve_initiative(model, initiative)
    scoped = object.__new__(Model)
    scoped.repository, scoped.files, scoped.manifest, scoped.initiatives = model.repository, model.files, model.manifest, model.initiatives
    scoped.initiative, scoped.full = entry, model
    scoped.tailoring = model.tailoring
    scoped.schema_version, scoped.includes = model.schema_version, model.includes
    scoped.elements = {e: el for e, el in model.elements.items() if in_initiative(el, initiative)}
    kept = lambda eid: eid in scoped.elements or eid not in model.elements
    scoped.relationships = [r for r in model.relationships if in_initiative(r, initiative) and kept(r.get("source")) and kept(r.get("target"))]
    scoped.open_questions = [q for q in model.open_questions if in_initiative(q, initiative) and kept(q.get("about"))]
    scoped.adrs = getattr(model, "adrs", [])  # decisions are enterprise-wide: never cut by initiative
    scoped.processes = getattr(model, "processes", [])  # so is the process hierarchy
    return scoped


# ---------------------------------------------------------------- schema version and poly-repo includes (v2.0)


def schema_major(value: str) -> int:
    match = SCHEMA_VERSION_PATTERN.match(value or "")
    return int(match.group(1)) if match else 0


def resolve_schema_version(raw) -> tuple[dict, list[str], list[str]]:
    """manifest.yaml `schema_version` as `MAJOR.MINOR` text, the problems (errors) and notes (warnings) found. A bare
    number is read as text (`2` and `2.0` are both 2.0). A newer major version than this aea reads is refused; a newer
    minor version of a known major is read, with a warning."""
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
        return {"value": LEGACY_SCHEMA_VERSION, "declared": False}, [f"must be a version such as \"{SCHEMA_VERSION}\", not {raw!r}"], []
    text = f"{raw}.0" if isinstance(raw, int) else str(raw).strip()
    match = SCHEMA_VERSION_PATTERN.match(text)
    if not match:
        return {"value": LEGACY_SCHEMA_VERSION, "declared": False}, [f"{raw!r} is not a MAJOR.MINOR version such as \"{SCHEMA_VERSION}\""], []
    major, minor = int(match.group(1)), int(match.group(2))
    text = f"{major}.{minor}"
    newest_major, newest_minor = (int(p) for p in SCHEMA_VERSION.split("."))
    version = {"value": text, "declared": True}
    if major < 1:
        return version, [f"{text} is not a schema version; the first is {LEGACY_SCHEMA_VERSION}"], []
    if major > newest_major:
        return version, [f"{text} is newer than this aea reads ({SCHEMA_VERSION}); upgrade aea to read this repository"], []
    if major == newest_major and minor > newest_minor:
        return version, [], [f"schema_version {text} is newer than {SCHEMA_VERSION}; keys this aea does not know are ignored"]
    return version, [], []


def include_alias(raw_path: str) -> str:
    """The default alias of an include: its folder's name, or the parent's when the folder is called `architecture`."""
    path = Path(raw_path)
    stem = path.name if path.name.lower() not in ("architecture", "") else path.parent.name
    return re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-") or "upstream"


def resolve_includes(repository: Path, raw, findings: list, chain: tuple = (), seen: dict | None = None, via: str | None = None) -> list[dict]:
    """manifest.yaml `includes:` resolved to upstream repositories, each {alias, path, declared, readonly, via, files}.
    Paths are absolute or relative to the repository naming them; an included repository's own includes are followed
    (`via` names the include that brought one in). The same repository reached twice is read once; a cycle is skipped
    with an `include-cycle` warning. Nothing is ever written into an included repository."""
    seen = {} if seen is None else seen
    here = repository.resolve()
    chain = chain or (here,)
    source = MANIFEST_FILE if via is None else f"{via}{INCLUDE_SEPARATOR}{MANIFEST_FILE}"
    if not isinstance(raw, list):
        findings.append(finding("error", "schema", "`includes` must be a list of {path, alias?, readonly?}", file=source))
        return []
    resolved = []
    for i, entry in enumerate(raw):
        entry = {"path": entry} if isinstance(entry, str) else entry
        if not isinstance(entry, dict):
            findings.append(finding("error", "schema", f"includes[{i}] must be a mapping of path, alias and readonly", file=source))
            continue
        problems = [f"`{k}` is not an include key; use {', '.join(INCLUDE_KEYS)}" for k in entry if k not in INCLUDE_KEYS]
        raw_path, alias, readonly = entry.get("path"), entry.get("alias"), entry.get("readonly", True)
        if not isinstance(raw_path, str) or not raw_path.strip():
            problems.append("`path` is required: the included repository's folder, absolute or relative to this one")
        if alias is not None and not (isinstance(alias, str) and ID_PATTERN.match(alias)):
            problems.append(f"`alias` {alias!r} must be kebab-case")
        if not isinstance(readonly, bool):
            problems.append("`readonly` must be true or false")
        if problems:
            findings.append(finding("error", "schema", f"includes[{i}]: " + "; ".join(problems), file=source))
            continue
        alias = alias or include_alias(raw_path)
        target = Path(raw_path).expanduser()
        target = (target if target.is_absolute() else repository / target).resolve()
        if target in chain:
            findings.append(finding("warning", "include-cycle", f"includes[{i}] (`{alias}`) leads back to {target}, which is already being read; skipped",
                                    file=source))
            continue
        if target in seen:
            continue  # reached twice (a diamond): read once
        if not (target / "model").is_dir():
            findings.append(finding("error", "include-missing", f"includes[{i}] (`{alias}`): no model folder at {target / 'model'}", file=source))
            continue
        if any(other["alias"] == alias for other in seen.values()):
            findings.append(finding("error", "schema", f"includes[{i}]: alias `{alias}` is used by another include; give each a unique `alias`", file=source))
            continue
        try:
            files = {p.stem: (load_yaml(p) or {}) for p in sorted((target / "model").glob("*.yaml"))}
            manifest = load_yaml(target / MANIFEST_FILE) if (target / MANIFEST_FILE).is_file() else None
        except InputError as exc:
            findings.append(finding("error", "include-missing", f"includes[{i}] (`{alias}`): {exc}", file=source))
            continue
        include = {"alias": alias, "path": str(target), "declared": raw_path, "readonly": readonly, "files": files}
        if via:
            include["via"] = via
        if isinstance(manifest, dict) and manifest.get("schema_version") is not None:
            version, problems, _ = resolve_schema_version(manifest["schema_version"])
            include["schema_version"] = version["value"]
            for problem in problems:
                findings.append(finding("error", "schema", f"include `{alias}` schema_version: {problem}", file=f"{alias}{INCLUDE_SEPARATOR}{MANIFEST_FILE}"))
        seen[target] = include
        resolved.append(include)
        if isinstance(manifest, dict) and manifest.get("includes") is not None:
            resolved += resolve_includes(target, manifest["includes"], findings, chain + (target,), seen, alias)
    return resolved


def readonly_aliases(model: "Model") -> set[str]:
    return {i["alias"] for i in getattr(model, "includes", None) or [] if i["readonly"]}


def split_upstream_findings(model: "Model", findings: list) -> tuple[list, list]:
    """Findings split into the repository's own and those about read-only upstream files: warnings and info raised on an
    included file are the upstream's to fix, so they are reported apart and never fail this repository. Errors stay."""
    aliases = readonly_aliases(model)
    if not aliases:
        return findings, []
    upstream = lambda f: f["severity"] != "error" and str(f.get("file", "")).split(INCLUDE_SEPARATOR, 1)[0] in aliases \
        and INCLUDE_SEPARATOR in str(f.get("file", ""))
    return [f for f in findings if not upstream(f)], [f for f in findings if upstream(f)]


def includes_summary(model: "Model") -> list[dict] | None:
    """The resolved includes for a command's JSON result, with what each contributes; None when there are none."""
    includes = getattr(model, "includes", None) or []
    if not includes:
        return None
    full = getattr(model, "full", None) or model
    out = []
    for inc in includes:
        entry = {k: inc[k] for k in ("alias", "path", "declared", "readonly", "via", "schema_version") if k in inc}
        entry["elements"] = sum(1 for el in full.elements.values() if el.get("_included") == inc["alias"])
        entry["relationships"] = sum(1 for r in full.relationships if r.get("_included") == inc["alias"])
        out.append(entry)
    return out


def manifest_summary(model: "Model", result: dict) -> dict:
    """Adds `schema_version` (when manifest.yaml states one) and `includes` (when it has any) to a command's result."""
    version = getattr(model, "schema_version", None) or {}
    if version.get("declared"):
        result["schema_version"] = version["value"]
    if includes_summary(model):
        result["includes"] = includes_summary(model)
    return result


# ---------------------------------------------------------------- tailoring (v2.0)


def default_tailoring() -> dict:
    """The scope a model without `tailoring:` is judged in: the `standard` preset, marked not configured."""
    return {"preset": "standard", **{k: list(v) if isinstance(v, list) else v for k, v in TAILORING_PRESETS["standard"].items()},
            "deliverables": None, "overrides": [], "configured": False}


def resolve_tailoring(raw) -> tuple[dict, list[str]]:
    """manifest.yaml `tailoring:` resolved against its preset (`standard` when none is named), and the problems found.
    A value that fails validation keeps the preset's value, so later checks still run in a known scope."""
    resolved = default_tailoring()
    resolved["configured"] = True
    if not isinstance(raw, dict):
        return resolved, ["`tailoring` must be a mapping of preset, domains, depth, plateaus, breadth and deliverables"]
    problems = [f"`{k}` is not a tailoring key; use {', '.join(TAILORING_KEYS)}" for k in raw if k not in TAILORING_KEYS]
    preset = raw.get("preset")
    if preset is not None and preset not in TAILORING_PRESETS:
        problems.append(f"`preset` is {preset!r}; use one of {', '.join(TAILORING_PRESETS)}")
        preset = None
    resolved["preset"] = preset or "standard"
    resolved.update({k: list(v) if isinstance(v, list) else v for k, v in TAILORING_PRESETS[resolved["preset"]].items()})
    domains = raw.get("domains")
    if domains is not None:
        if not isinstance(domains, list) or not domains or any(not isinstance(d, str) or d not in TAILORING_DOMAINS for d in domains):
            problems.append(f"`domains` must be a non-empty list of {', '.join(TAILORING_DOMAINS)}")
        else:
            resolved["domains"] = [d for d in TAILORING_DOMAINS if d in domains]
            resolved["overrides"].append("domains")
    for key, allowed in (("depth", TAILORING_DEPTHS), ("plateaus", TAILORING_PLATEAUS), ("breadth", TAILORING_BREADTHS)):
        value = raw.get(key)
        if value is None:
            continue
        if value not in allowed:
            problems.append(f"`{key}` is {value!r}; use one of {', '.join(allowed)}")
        else:
            resolved[key] = value
            resolved["overrides"].append(key)
    deliverables = raw.get("deliverables")
    if deliverables is not None:
        if not isinstance(deliverables, list) or any(not isinstance(d, str) or not d.strip() for d in deliverables):
            problems.append("`deliverables` must be a list of non-empty deliverable or view names")
        else:
            resolved["deliverables"] = list(dict.fromkeys(d.strip() for d in deliverables))
            resolved["overrides"].append("deliverables")
    return resolved, problems


def tailoring_of(model: "Model") -> dict:
    return getattr(model, "tailoring", None) or default_tailoring()


def tailoring_summary(model: "Model") -> dict | None:
    """The resolved tailoring for a command's JSON result; None when manifest.yaml configures none."""
    t = tailoring_of(model)
    if not t["configured"]:
        return None
    return {**{k: t[k] for k in ("preset", "domains", "depth", "plateaus", "breadth", "deliverables", "overrides")},
            "excluded_domains": excluded_domains(model)}


def excluded_domains(model: "Model") -> list[str]:
    active = tailoring_of(model)["domains"]
    return [d for d in TAILORING_DOMAINS if d not in active]


def domain_of(layer: str | None, kind: str | None) -> str | None:
    """The BDAT domain of an element by its layer and ArchiMate® type; None outside them (motivation, strategy,
    implementation, other), which tailoring never excludes."""
    if layer == "application" and kind in DATA_DOMAIN_TYPES:
        return "data"
    return layer if layer in ("business", "application", "technology") else None


def element_domain(element: dict, pack: "RulePack") -> str | None:
    return domain_of(element.get("_layer"), archimate_type(element, pack))


def out_of_domain(model: "Model", pack: "RulePack", eid) -> bool:
    """Whether an element sits in a BDAT domain the tailoring leaves out."""
    el = model.elements.get(eid) if isinstance(eid, str) else None
    return el is not None and element_domain(el, pack) in excluded_domains(model)


def lite_omitted_layers(model: "Model") -> set[str]:
    """Under the `lite` preset, the non-core layers (motivation, strategy) the model leaves empty."""
    if tailoring_of(model)["preset"] != "lite" or not tailoring_of(model)["configured"]:
        return set()
    held = {el.get("_layer") for el in model.elements.values()}
    return {layer for layer in LITE_OPTIONAL_LAYERS if layer not in held}


def type_out_of_scope(model: "Model", pack: "RulePack", name: str) -> bool:
    """Whether every rule pack type matching `name` (a TOGAF® entity or ArchiMate® type) lies outside the tailored scope:
    in an excluded BDAT domain, or in a non-core layer a `lite` model leaves empty. Unknown names are in scope."""
    entries = [e for t, e in pack.elements.items() if t == name or e.get("archimate") == name]
    if not entries:
        return False
    excluded, omitted = set(excluded_domains(model)), lite_omitted_layers(model)
    return all(domain_of(e["layer"], e["archimate"]) in excluded or e["layer"] in omitted for e in entries)


def check_out_of_scope(model: "Model", pack: "RulePack", check: dict) -> bool:
    """A generic completeness check every one of whose required `other` or `anchors` types is outside the tailored
    scope: it cannot be met inside the scope, so it is not run."""
    if check.get("kind") == "related":
        names = check.get("other") or []
        if (check.get("min") if check.get("min") is not None else 1) == 0:
            return False
    elif check.get("kind") == "reaches":
        names = check.get("anchors") or []
    else:
        return False
    return bool(names) and all(type_out_of_scope(model, pack, n) for n in names)


def scope_to_tailoring(model: "Model", pack: "RulePack") -> "Model":
    """A copy of the model without the elements of excluded BDAT domains, the relationships touching them and the open
    questions about them, so a handoff carries only the active domains; the model itself when nothing is excluded."""
    if not excluded_domains(model):
        return model
    scoped = object.__new__(Model)
    scoped.__dict__.update(model.__dict__)
    scoped.elements = {e: el for e, el in model.elements.items() if not out_of_domain(model, pack, e)}
    dropped = set(model.elements) - set(scoped.elements)
    scoped.relationships = [r for r in model.relationships if r.get("source") not in dropped and r.get("target") not in dropped]
    scoped.open_questions = [q for q in model.open_questions if q.get("about") not in dropped]
    return scoped


def s2e_problems(item: dict) -> list[str]:
    """`s2e_state` (or `readiness_state`) on an element or a layer file: draft | confirmed, the two agreeing if both given."""
    values = {k: item[k] for k in S2E_KEYS if item.get(k) is not None}
    problems = [f"`{k}` is {v!r}; use one of {', '.join(S2E_STATES)}" for k, v in values.items() if v not in S2E_STATES]
    if not problems and len(set(values.values())) > 1:
        problems.append("`s2e_state` and `readiness_state` disagree; give one")
    return problems


def s2e_state(model: "Model", element: dict) -> str | None:
    """An element's S2E state: its own `s2e_state` or `readiness_state`, else its layer file's; None when neither states
    one (read as confirmed)."""
    for source in (element, layer_file_of(model, element)):
        if isinstance(source, dict):
            value = next((source[k] for k in S2E_KEYS if source.get(k) in S2E_STATES), None)
            if value:
                return value
    return None


def layer_file_of(model: "Model", element: dict) -> dict:
    """The layer file an element was read from: the repository's own, or an included repository's."""
    alias = element.get("_included")
    if alias:
        include = next((i for i in getattr(model, "includes", None) or [] if i["alias"] == alias), None)
        return ((include or {}).get("files") or {}).get(element.get("_layer")) or {}
    return model.files.get(element.get("_layer")) or {}


def draft_elements(model: "Model", pack: "RulePack") -> list[str]:
    """Elements in the tailored scope still in draft (eliminated ones aside), in id order."""
    return sorted(e for e, el in model.elements.items()
                  if s2e_state(model, el) == "draft" and not eliminated(model, e) and not out_of_domain(model, pack, e))


def tracks_s2e(model: "Model") -> bool:
    return any(s2e_state(model, el) for el in model.elements.values())


def attribute_problems(item: dict) -> list[str]:
    """`attributes` is an optional free map on an element or a relationship; anything else breaks rendering and export."""
    if item.get("attributes") is not None and not isinstance(item["attributes"], dict):
        return ["`attributes` must be a mapping of names to values"]
    return []


DATA_CLASSIFICATIONS = ("public", "internal", "confidential", "restricted")  # data_classification values check knows
PII_TEXT = {"true": True, "yes": True, "false": False, "no": False}  # quoted text impact reads as pii, with a warning


def sensitivity_problems(element: dict) -> tuple[list[str], list[str]]:
    """The optional v2.3 sensitivity properties, read at the top level of an element or under its `attributes` (as
    `impact --target` reads them): `trust_zone` and its alias `zone` are any text; `data_classification` is text, and
    one of DATA_CLASSIFICATIONS (any case) or a warning; `pii` is true or false, quoted text such as "yes" a warning.
    Returns (errors, warnings). Absent or empty values are not checked, so a model without them checks as before."""
    errors, warnings, zones = [], [], {}
    attributes = element.get("attributes") if isinstance(element.get("attributes"), dict) else {}
    for where, source in (("", element), ("attributes.", attributes)):
        for key in ("trust_zone", "zone", "data_classification", "pii"):
            value = source.get(key)
            if value is None or value == "":
                continue
            field = f"`{where}{key}`"
            if key in ("trust_zone", "zone"):
                if not isinstance(value, str):
                    errors.append(f"{field} must be text naming a trust zone, such as internal or dmz, not {value!r}")
                elif value.strip():
                    zones[f"{where}{key}"] = value.strip()
            elif key == "data_classification":
                if not isinstance(value, str):
                    errors.append(f"{field} must be text, one of {', '.join(DATA_CLASSIFICATIONS)}, not {value!r}")
                elif value.strip().lower() not in DATA_CLASSIFICATIONS:
                    warnings.append(f"{field} is {value!r}; impact analysis treats only confidential and restricted as sensitive. "
                                    f"Use one of {', '.join(DATA_CLASSIFICATIONS)}")
            elif not isinstance(value, bool):
                if isinstance(value, str) and value.strip().lower() in PII_TEXT:
                    warnings.append(f"{field} is the text {value!r}; write it unquoted as {str(PII_TEXT[value.strip().lower()]).lower()}")
                else:
                    errors.append(f"{field} must be true or false, not {value!r}")
    if len(set(zones.values())) > 1:
        warnings.append("trust zone declared differently in " + ", ".join(f"`{k}` ({v!r})" for k, v in zones.items())
                        + "; `impact --target` reads `trust_zone` before `zone`, each at the top level before `attributes`")
    return errors, warnings


def is_amount(value) -> bool:
    """A cost or benefit figure: a number, or text such as `GBP 1.2m`."""
    return isinstance(value, (int, float, str)) and not isinstance(value, bool)


def business_field_problems(item: dict) -> list[str]:
    """`cost_estimate` is a number or text; `benefit_summary` and `readiness` are text. All optional."""
    problems = []
    if item.get("cost_estimate") is not None and not is_amount(item["cost_estimate"]):
        problems.append("`cost_estimate` must be a number or text, such as 1200000 or \"GBP 1.2m\"")
    for key in ("benefit_summary", "readiness"):
        if item.get(key) is not None and not isinstance(item[key], str):
            problems.append(f"`{key}` must be text")
    return problems


def business_case_problems(case, where: str) -> list[str]:
    """A `business_case` mapping: text fields, `outcomes` and `risks` lists of text, `investment` a figure and
    `benefits` a figure, text or a list of text. Other keys are kept and ignored."""
    if not isinstance(case, dict):
        return [f"`{where}` must be a mapping"]
    problems = [f"`{where}.{k}` must be text" for k in BUSINESS_CASE_TEXT if case.get(k) is not None and not isinstance(case[k], str)]
    problems += [f"`{where}.{k}` must be a list of text" for k in BUSINESS_CASE_LISTS
                 if case.get(k) is not None and not (isinstance(case[k], list) and all(isinstance(v, str) for v in case[k]))]
    if case.get("investment") is not None and not is_amount(case["investment"]):
        problems.append(f"`{where}.investment` must be a number or text")
    benefits = case.get("benefits")
    if benefits is not None and not (is_amount(benefits) or (isinstance(benefits, list) and all(isinstance(v, str) for v in benefits))):
        problems.append(f"`{where}.benefits` must be a number, text or a list of text")
    return problems


def business_values(item: dict) -> dict:
    """An element's `cost_estimate`, `benefit_summary` and `readiness`: the top-level field, else the same `attributes` key."""
    values = attributes_of(item)
    found = {}
    for key in BUSINESS_FIELDS:
        value = item.get(key) if item.get(key) not in (None, "") else values.get(key)
        if value not in (None, ""):
            found[key] = value
    return found


def exported_attributes(item: dict) -> dict:
    """What the exchange file carries as properties for an item: top-level business fields, then its `attributes`."""
    top = {k: item[k] for k in BUSINESS_FIELDS if item.get(k) not in (None, "")}
    return {**top, **attributes_of(item)}


def attributes_of(item: dict) -> dict:
    """An element's or relationship's `attributes`, keys as text, without empty values."""
    values = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
    return {str(k): v for k, v in values.items() if v not in (None, "", [], {})}


# UTF-8 arrows read back as cp1252 or Latin-1 text: "â†’" (cp1252) and "\u00e2\u0086\u0092" (Latin-1) are both a mangled "→".
MOJIBAKE = {"\u00e2\u2020\u2019": "\u2192", "\u00e2\u0086\u0092": "\u2192"}


def repair_text(text) -> str:
    """`text` as a str with mojibake arrows (MOJIBAKE) put back as the characters they were."""
    text = str(text)
    if "\u00e2" in text:
        for bad, good in MOJIBAKE.items():
            text = text.replace(bad, good)
    return text


def attribute_value(value, separator: str = ", ") -> str:
    """One attribute value as text: a list joined by `separator`, a mapping as JSON, a boolean as YAML writes it;
    mojibake arrows repaired (repair_text)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return separator.join(attribute_value(v, separator) for v in value if v not in (None, ""))
    if isinstance(value, dict):
        return repair_text(json.dumps(value, ensure_ascii=False, default=str))
    return repair_text(value)


def finding(severity: str, rule: str, message: str, **where) -> dict:
    item = {"severity": severity, "rule": rule, "message": message}
    item.update({k: v for k, v in where.items() if v is not None})
    return item


def in_phase(spec: dict, element: dict) -> bool:
    """Whether a phase writes this element: its layer is the phase's, and its type is listed if the layer narrows types."""
    layer = element.get("_layer") or element.get("layer")
    types = spec.get("types") or {}
    return layer in (spec.get("layers") or []) and (layer not in types or element.get("type") in types[layer])


def require_phase(pack: RulePack, phase: str | None):
    if phase is not None and phase not in pack.phases:
        raise InputError(f"phase {phase!r} is not in the rule pack; it defines {', '.join(sorted(pack.phases)) or 'none'}")


def load(repository: str, rule_pack: str | None, allow_missing: bool = False):
    pack = load_pack(rule_pack)
    model = Model(Path(repository), allow_missing)
    findings: list[dict] = []
    model.index(findings, pack)
    return pack, model, findings


def archimate_type(element: dict, pack: RulePack) -> str | None:
    entry = pack.elements.get(element.get("type"))
    return entry["archimate"] if entry else None


def ends(model: Model, rel: dict):
    return model.elements.get(rel.get("source")), model.elements.get(rel.get("target"))


def plans_change(model: Model, pack: RulePack, rel: dict) -> bool:
    """Whether either end of a relationship is an implementation and migration element."""
    return any(el is not None and archimate_type(el, pack) in IMPLEMENTATION_TYPES for el in ends(model, rel))


# ---------------------------------------------------------------- check


def check_elements(model: Model, pack: RulePack, phase: str | None, findings: list):
    untraced = "error" if phase and "source-traced" in pack.completeness(phase) else "warning"
    for eid, element in model.elements.items():
        file, togaf = element["_file"], element["type"]
        if not element.get("name"):
            findings.append(finding("error", "schema", "element has no `name`", file=file, element=eid))
        if togaf in pack.unmapped:
            entry = pack.unmapped[togaf]
            findings.append(finding("error", "unmapped-entity", f"{togaf} has no ArchiMate® element type; model it as {entry['model_as']}", file=file, element=eid, rule_id=entry["id"], unverified_rule=not settled(entry)))
            continue
        entry = pack.elements.get(togaf)
        if entry is None:
            findings.append(finding("error", "unknown-type", f"{togaf!r} is not a TOGAF® entity type in the rule pack", file=file, element=eid))
            continue
        if entry["layer"] != element["_layer"]:
            findings.append(finding("error", "wrong-layer", f"{togaf} belongs in {entry['layer']}.yaml, not {element['_layer']}.yaml", file=file, element=eid))
        spec = pack.phases.get(phase) or {}
        if spec.get("source_pattern") and element.get("source") and "source-traced" in pack.completeness(phase) and in_phase(spec, element) and not spec["source_pattern"].match(str(element["source"]).strip()):
            findings.append(finding("error", "source-traced", f"`source` {element['source']!r} must be {spec['source_hint']}", file=file, element=eid))
        if not element.get("source") and not out_of_domain(model, pack, eid):
            findings.append(finding(untraced, "source-traced", "element has no `source` tracing it to the input", file=file, element=eid))


def check_relationships(model: Model, pack: RulePack, phase: str | None, findings: list):
    for rel in model.relationships:
        file = rel["_file"]
        label = f"{rel.get('source')} -[{rel.get('type')}]-> {rel.get('target')}"
        source, target = ends(model, rel)
        if rel.get("type") not in RELATIONSHIP_TYPES:
            findings.append(finding("error", "schema", f"{label}: unknown relationship type", file=file, relationship=label))
            continue
        missing = [end for end, el in (("source", source), ("target", target)) if el is None]
        if missing:
            findings.append(finding("error", "dangling", f"{label}: {' and '.join(missing)} not found in the model", file=file, relationship=label))
            continue
        if source["_layer"] != rel["_layer"]:
            findings.append(finding("warning", "relationship-file", f"{label}: kept in {file} but its source is in {source['_file']}", file=file, relationship=label))
        s_type, t_type = archimate_type(source, pack), archimate_type(target, pack)
        if s_type is None or t_type is None:
            continue  # reported by check_elements
        if phase:
            forbidden = pack.forbidding_rule(phase, s_type, rel["type"], t_type)
            if forbidden:
                findings.append(finding("error", f"phase-{phase}-forbidden", f"{label}: {forbidden['why']}", file=file, relationship=label, rule_id=forbidden["id"], unverified_rule=not settled(forbidden)))
                continue
        allowed = pack.allowing_rule(s_type, rel["type"], t_type, source["_layer"])
        if allowed is None:
            findings.append(finding("error", "not-in-rule-pack", f"{label}: {s_type} -[{rel['type']}]-> {t_type} is not in the rule pack; if it is a valid ArchiMate® 3.2 relationship, add it to the pack with its rationale and sign-off", file=file, relationship=label))
        elif not settled(allowed):
            findings.append(finding("info", "unverified-rule", f"{label}: allowed by rule {allowed['id']}, not yet signed off ({allowed['rationale']})", file=file, relationship=label, rule_id=allowed["id"], unverified_rule=True))


def value_stream_parents(model: Model, pack: RulePack) -> dict[str, str]:
    parents = {}
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and rel.get("type") == "composition" and archimate_type(s, pack) == "Value Stream" and archimate_type(t, pack) == "Value Stream":
            parents[t["id"]] = s["id"]
    return parents


def owners(model: Model, pack: RulePack) -> dict[str, list[str]]:
    owned = defaultdict(list)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and rel.get("type") == "association" and rel.get("label") == "owns" and s.get("type") == "Organization Unit" and archimate_type(t, pack) == "Capability":
            owned[t["id"]].append(s["id"])
    return owned


def trace_edges(model: Model, pack: RulePack) -> dict[str, set]:
    """Directed steps that carry a motivation trace; associations carry none."""
    steps = defaultdict(set)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if not (s and t) or plans_change(model, pack, rel):
            continue
        kind = rel.get("type")
        if kind in {"realization", "influence"}:
            steps[s["id"]].add(t["id"])
        elif kind in {"composition", "aggregation"}:
            steps[s["id"]].add(t["id"])
            steps[t["id"]].add(s["id"])
        elif kind == "serving" and archimate_type(s, pack) == "Capability" and archimate_type(t, pack) == "Value Stream":
            steps[t["id"]].add(s["id"])
    return steps


def nearest_motivation(model: Model, pack: RulePack, start: str, steps, anchors: set) -> list[str]:
    seen, queue, found, depth_found = {start}, deque([(start, 0)]), [], None
    while queue:
        node, depth = queue.popleft()
        if depth_found is not None and depth > depth_found:
            break
        if node != start and archimate_type(model.elements[node], pack) in anchors:
            found.append(node)
            depth_found = depth
            continue
        for nxt in sorted(steps[node]):
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, depth + 1))
    return found


def trace_anchors(pack: RulePack, phase: str = "b") -> set:
    checks = pack.completeness(phase)
    rule = checks.get("motivation-trace") or checks.get("vision-traced") or {}
    return set(rule.get("trace_to") or ["Driver", "Goal", "Outcome"])


def eliminated(model: Model, eid: str) -> bool:
    return model.elements[eid].get("gap") == "eliminated"


def check_gaps(model: Model, pack: RulePack, findings: list):
    """Target-state elements that rely only on elements being eliminated."""
    served, realized, parent_cap = defaultdict(list), defaultdict(list), {}
    for rel in model.relationships:
        s, t = ends(model, rel)
        if not (s and t) or plans_change(model, pack, rel):
            continue
        s_kind, t_kind = archimate_type(s, pack), archimate_type(t, pack)
        if rel.get("type") == "serving" and s_kind == "Capability" and t_kind == "Value Stream":
            served[t["id"]].append(s["id"])
        if rel.get("type") == "realization" and t_kind == "Capability":
            realized[t["id"]].append(s["id"])
        if rel.get("type") in {"composition", "aggregation"} and s_kind == t_kind == "Capability":
            parent_cap[t["id"]] = s["id"]
    for eid in model.elements:
        if eliminated(model, eid):
            continue
        el = model.elements[eid]
        if served[eid] and all(eliminated(model, c) for c in served[eid]):
            findings.append(finding("warning", "gap-consistency", "every capability serving this stage is eliminated", file=el["_file"], element=eid))
        if realized[eid] and all(eliminated(model, r) for r in realized[eid]):
            findings.append(finding("warning", "gap-consistency", "every element realizing this capability is eliminated", file=el["_file"], element=eid))
        if eid in parent_cap and eliminated(model, parent_cap[eid]):
            findings.append(finding("warning", "gap-consistency", f"its parent capability {parent_cap[eid]} is eliminated", file=el["_file"], element=eid))


def check_initiative_tags(model: Model, findings: list):
    """With an `initiatives` registry, every initiative an item is tagged with must be in it."""
    if not model.initiatives:
        return
    items = ([(el, {"element": eid}) for eid, el in model.elements.items()]
             + [(r, {"relationship": f"{r['source']} -[{r['type']}]-> {r['target']}"}) for r in model.relationships]
             + [(q, {"element": q["about"]}) for q in model.open_questions])
    for item, where in items:
        unknown = [i for i in initiatives_of(item) if i not in model.initiatives]
        if unknown:
            findings.append(finding("warning", "initiative-unknown", f"tagged with {', '.join(unknown)}, not in the `initiatives` registry of {MANIFEST_FILE}",
                                    file=item.get("_file") or item.get("file"), hint=f"Add {'them' if len(unknown) > 1 else 'it'} to {MANIFEST_FILE} with a status and owner, or fix the tag.", **where))


def realized_by_work_package(model: Model, pack: RulePack, wp: str) -> list[tuple[str, str]]:
    """(element, deliverable or gap) pairs a Work Package reaches: through a Deliverable that realizes the element, or a Gap
    both are associated with. Implementation and motivation elements are left out: planning and why, not change."""
    reached = []
    for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
        reached += [(t, d) for t in targets(model, pack, d, ("realization",))]
    for gap in targets(model, pack, wp, ("association",), "out", ("Gap",)) + targets(model, pack, wp, ("association",), "in", ("Gap",)):
        reached += [(t, gap) for t in targets(model, pack, gap, ("association",), "out") + targets(model, pack, gap, ("association",), "in")]
    return [(e, via) for e, via in reached if archimate_type(model.elements[e], pack) not in IMPLEMENTATION_TYPES and model.elements[e].get("_layer") != "motivation"]


def initiative_touches(model: Model, pack: RulePack) -> dict[str, dict[str, set]]:
    """For each element, the initiatives that change it and how: it is tagged with one and `enhanced` or `eliminated`;
    a relationship labelled `replaces`, `retires` or `modifies` from an element of one points at it; or a Work Package of
    one delivers it, through a Deliverable or a Gap."""
    touches = defaultdict(lambda: defaultdict(set))
    for eid, el in model.elements.items():
        if el.get("gap") in ("enhanced", "eliminated"):
            for i in initiatives_of(el):
                touches[eid][i].add("retires it" if el["gap"] == "eliminated" else "modifies it")
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and str(rel.get("label") or "").strip().lower() in CHANGE_LABELS:
            for i in initiatives_of(rel) or initiatives_of(s):
                touches[t["id"]][i].add(f"{str(rel['label']).strip().lower()} it through `{s['id']}`")
    for wp in sorted(e for e in model.elements if of_type(model, pack, e, "Work Package")):
        for e, via in realized_by_work_package(model, pack, wp):
            for i in initiatives_of(model.elements[wp]) or initiatives_of(model.elements[via]):
                touches[e][i].add(f"schedules Work Package `{wp}`")
    return touches


def check_initiative_collisions(model: Model, pack: RulePack, findings: list):
    """Two or more initiatives changing the same capability, application, technology node or baseline element: a
    warning when at least two are active, else (a completed or proposed one among them) an info. Judged on the whole
    model; a scoped copy reports only the collisions its initiative is part of."""
    whole = model.full or model
    scope = (model.initiative or {}).get("id")
    for eid, by_initiative in sorted(initiative_touches(whole, pack).items()):
        el = whole.elements[eid]
        if len(by_initiative) < 2 or (scope and scope not in by_initiative):
            continue
        if not (archimate_type(el, pack) in COLLISION_TYPES or el.get("gap") != "new"):
            continue
        ids = sorted(by_initiative)
        statuses = {i: initiative_status(whole, i) for i in ids}
        active = [i for i in ids if statuses[i] == "active"]
        parts = [f"`{i}` ({statuses[i]}) {' and '.join(sorted(by_initiative[i]))}" for i in ids]
        severity = "warning" if len(active) >= 2 else "info"
        hint = ("Agree which initiative owns the change: sequence their Work Packages with a `triggering` between them, merge the work into one "
                "initiative, or record the decision as an open question for the architecture review board." if severity == "warning" else
                "One of them is not active; confirm the later change builds on the earlier one, then retag or close the finished initiative.")
        findings.append(finding(severity, "initiative-collision", f"{len(ids)} initiatives change this {el['type']}: " + "; ".join(parts),
                                file=el["_file"], element=eid, initiatives=ids, hint=hint))


def work_package_dependencies(model: Model, pack: RulePack) -> list[tuple[str, str, str]]:
    """(before, after, how) for each Work Package that must come before another: it triggers or flows to it, or the
    other is associated with a Deliverable it realizes (takes that Deliverable as an input). In model order."""
    is_wp = lambda e: e in model.elements and of_type(model, pack, e, "Work Package")
    found = {}
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if rel.get("type") in ("triggering", "flow") and is_wp(s) and is_wp(t) and s != t:
            found.setdefault((s, t), "triggers" if rel["type"] == "triggering" else "flows to")
    for wp in (e for e in model.elements if is_wp(e)):
        for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
            for user in targets(model, pack, d, ("association",), "out") + targets(model, pack, d, ("association",), "in"):
                if is_wp(user) and user != wp:
                    found.setdefault((wp, user), f"feeds Deliverable `{d}` to")
    return [(a, b, how) for (a, b), how in found.items()]


def check_plateau_sequence(model: Model, pack: RulePack, findings: list):
    """A Work Package that comes before another (triggers it, flows to it, or feeds it a Deliverable) but completes
    towards a later Plateau than it. Judged on the whole model; a scoped copy reports those touching its scope."""
    whole = model.full or model
    sequence = plateau_sequence(whole, pack)
    if len(sequence) < 2:
        return
    placed, rank = work_package_plateaus(whole, pack, sequence), {p: i for i, p in enumerate(sequence)}
    for a, b, how in sorted(work_package_dependencies(whole, pack)):
        if model.full is not None and a not in model.elements and b not in model.elements:
            continue
        pa, pb = placed.get(a), placed.get(b)
        if pa and pb and rank[pa] > rank[pb]:
            findings.append(finding(
                "warning", "plateau-sequence",
                f"`{a}` {how} `{b}`, but `{a}` completes towards Plateau `{pa}` (#{rank[pa] + 1}), after `{b}`'s Plateau `{pb}` (#{rank[pb] + 1})",
                file=whole.elements[a]["_file"], element=a, relationship=f"{a} -> {b}",
                hint=f"Move `{a}`'s Deliverables to Plateau `{pb}` or earlier, move `{b}` later, or drop the dependency if `{b}` does not need `{a}` first."))


# Typed `flow` attributes: each typed key, then the aliases read when it is absent, first present wins.
FLOW_ATTRIBUTE_ALIASES = {
    "message_key": ("message_key", "message_type", "message", "topic"),
    "contract_id": ("contract_id", "contract"),
    "latency_budget": ("latency_budget", "latency_budget_ms", "hop_latency_ms", "hop_latency"),
}
HOP_LATENCY_KEYS = ("latency_ms", "hop_latency_ms", "hop_latency")  # a flow's own hop latency, first present wins
BUDGET_KEYS = ("latency_budget_ms", "max_latency_ms", "target_latency_ms", "latency_budget")  # an end-to-end budget
CONTRACT_PREFIX = "ar-"
HOP_WALK_LIMIT = 20000  # path expansions per budget, so a dense flow graph cannot stall `check`
_DURATION = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*(ms|s)?\s*$", re.IGNORECASE)


def duration_ms(value) -> float | None:
    """A latency as milliseconds: a number (taken as ms), or text such as `250`, `250ms`, `250 ms` or `1.5s`; None when
    it does not parse (booleans, lists, other units)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = _DURATION.match(value)
        if m:
            return float(m.group(1)) * (1000.0 if (m.group(2) or "ms").lower() == "s" else 1.0)
    return None


def first_present(attrs: dict, keys: tuple):
    """(key, value) for the first of `keys` set in `attrs`, else (None, None)."""
    return next(((k, attrs[k]) for k in keys if k in attrs), (None, None))


def flow_attributes(rel: dict) -> dict:
    """A `flow` relationship's typed attributes, aliases resolved: `message_key` and `contract_id` as given, and
    `latency_budget` in milliseconds (None when absent or unparseable). Empty for any other relationship type."""
    if rel.get("type") != "flow":
        return {}
    attrs = attributes_of(rel)
    typed = {}
    for key in ("message_key", "contract_id"):
        _, value = first_present(attrs, FLOW_ATTRIBUTE_ALIASES[key])
        if value is not None:
            typed[key] = value
    _, budget = first_present(attrs, FLOW_ATTRIBUTE_ALIASES["latency_budget"])
    if budget is not None:
        typed["latency_budget"] = duration_ms(budget)
    return typed


def hop_ms(rel: dict) -> float:
    """A flow's hop latency in milliseconds (`latency_ms`, else `hop_latency_ms` / `hop_latency`); 0 when not stated
    or not a non-negative duration (the malformed value is reported by check_flow_relationships)."""
    _, value = first_present(attributes_of(rel), HOP_LATENCY_KEYS)
    ms = duration_ms(value) if value is not None else None
    return ms if ms is not None and ms >= 0 else 0.0


def budget_of(item: dict) -> tuple[str | None, float | None]:
    """(key, milliseconds) of the end-to-end latency budget an element or flow states, first of BUDGET_KEYS; the
    milliseconds are None when the value is not a positive duration."""
    key, value = first_present(attributes_of(item), BUDGET_KEYS)
    if key is None:
        return None, None
    ms = duration_ms(value)
    return key, (ms if ms is not None and ms > 0 else None)


def rel_label(rel: dict) -> str:
    return f"{rel.get('source')} -[{rel.get('type')}]-> {rel.get('target')}"


def known_identifiers(model: Model) -> set[str]:
    """Every element id and every text element attribute value (lists flattened), lower-cased: what a flow's
    `contract_id` may name."""
    found = set()
    def add(value):
        if isinstance(value, (list, tuple, set)):
            for v in value:
                add(v)
        elif isinstance(value, dict):
            for v in value.values():
                add(v)
        elif isinstance(value, str) and value.strip():
            found.add(value.strip().lower())
    for eid, el in model.elements.items():
        found.add(str(eid).strip().lower())
        add(list(attributes_of(el).values()))
    return found


def longest_hop_chain(out_edges: dict, start: str, allowed: set | None = None, avoid: frozenset = frozenset()) -> tuple[float, list[dict]]:
    """The slowest simple path of flows from `start` (summed hop_ms, the flows on it), each node visited at most once
    per path so a cyclic flow graph ends; `allowed` limits the nodes a path may enter and `avoid` names nodes it may
    never enter. Iterative, with a cap on path
    expansions (HOP_WALK_LIMIT)."""
    best: tuple[float, list[dict]] = (0.0, [])
    stack = [(start, 0.0, [], frozenset([start]) | avoid)]
    expansions = 0
    while stack and expansions < HOP_WALK_LIMIT:
        node, total, path, seen = stack.pop()
        expansions += 1
        if total > best[0]:
            best = (total, path)
        for rel in out_edges.get(node, ()):
            nxt = rel["target"]
            if nxt in seen or (allowed is not None and nxt not in allowed):
                continue
            stack.append((nxt, total + hop_ms(rel), path + [rel], seen | {nxt}))
    return best


def scope_members(model: Model, parent: str) -> set[str]:
    """`parent` and everything it composes or aggregates, transitively (cycle-safe)."""
    members, queue = {parent}, [parent]
    while queue:
        node = queue.pop()
        for rel in model.relationships:
            if rel.get("source") == node and rel.get("type") in ("composition", "aggregation") and rel.get("target") in model.elements and rel["target"] not in members:
                members.add(rel["target"])
                queue.append(rel["target"])
    return members


def check_flow_relationships(model: Model, findings: list):
    """Typed `flow` attributes and hop budgets. Each latency attribute on a flow must be a positive duration
    (`flow-latency`); a `contract_id` naming an `ar-` contract must match an element id or element attribute
    (`flow-contract`); and a chain of flows whose summed hop latency (`latency_ms`) exceeds the budget its parent
    element (over the flows among what it composes or aggregates, or downstream of it when it composes nothing) or
    its first flow states is reported (`flow-hop-budget`). Flows without these attributes raise nothing."""
    flows = [r for r in model.relationships if r.get("type") == "flow" and r.get("source") in model.elements and r.get("target") in model.elements]
    if not flows:
        return
    identifiers = None
    for rel in flows:
        attrs, label, file = attributes_of(rel), rel_label(rel), rel.get("_file")
        for key in dict.fromkeys(FLOW_ATTRIBUTE_ALIASES["latency_budget"] + BUDGET_KEYS + HOP_LATENCY_KEYS):
            if key not in attrs:
                continue
            ms = duration_ms(attrs[key])
            if ms is None or ms <= 0:
                findings.append(finding(
                    "warning", "flow-latency", f"{label}: `{key}` {attrs[key]!r} is not a positive duration",
                    file=file, relationship=label,
                    hint="Give a number of milliseconds greater than 0, or text such as `250ms` or `1.5s`."))
        typed = flow_attributes(rel)
        for key in ("message_key", "contract_id"):
            if key in typed and not isinstance(typed[key], (str, int, float)):
                findings.append(finding("warning", "flow-attribute", f"{label}: `{key}` should be a single identifier, not {type(typed[key]).__name__}", file=file, relationship=label))
        contract = typed.get("contract_id")
        if isinstance(contract, str) and contract.strip().lower().startswith(CONTRACT_PREFIX):
            if identifiers is None:
                identifiers = known_identifiers(model.full or model)
            if contract.strip().lower() not in identifiers:
                findings.append(finding(
                    "warning", "flow-contract", f"{label}: contract `{contract}` is not modeled: no element id or element attribute names it",
                    file=file, relationship=label,
                    hint=f"Model the contract's element or record `{contract}` in its provider's attributes (say `ar_id`), or correct the id."))

    out_edges: dict[str, list[dict]] = {}
    for rel in flows:
        out_edges.setdefault(rel["source"], []).append(rel)

    def report(total, path, budget_key, budget, **where):
        hops = " → ".join([path[0]["source"]] + [r["target"] for r in path])
        findings.append(finding(
            "warning", "flow-hop-budget",
            f"{where.pop('subject')}: hop latency {total:g} ms along {hops} exceeds its `{budget_key}` of {budget:g} ms",
            hop_latency_ms=total, budget_ms=budget, path=[rel_label(r) for r in path],
            hint="Cut a hop's latency, drop a hop, or raise the budget if the target has changed.", **where))

    for eid, el in model.elements.items():
        key, budget = budget_of(el)
        if key is not None and budget is None:
            findings.append(finding(
                "warning", "flow-latency", f"`{eid}`: `{key}` {attributes_of(el)[key]!r} is not a positive duration",
                file=el["_file"], element=eid, hint="Give a number of milliseconds greater than 0, or text such as `250ms` or `1.5s`."))
        if budget is None:
            continue
        members = scope_members(model, eid)
        if len(members) > 1:
            starts, allowed = sorted(n for n in members if n in out_edges), members
        else:
            starts, allowed = [eid], None
        total, path = max((longest_hop_chain(out_edges, s, allowed) for s in starts), key=lambda r: r[0], default=(0.0, []))
        if path and total > budget:
            report(total, path, key, budget, subject=f"`{eid}`", file=el["_file"], element=eid)

    for rel in flows:
        key, budget = budget_of(rel)
        if budget is None:
            continue
        rest, tail = longest_hop_chain(out_edges, rel["target"], None, frozenset([rel["source"]]))
        total, path = hop_ms(rel) + rest, [rel] + tail
        if total > budget:
            label = rel_label(rel)
            report(total, path, key, budget, subject=label, file=rel.get("_file"), relationship=label)


def matches(element: dict, names, pack: RulePack) -> bool:
    """A rule pack type list names TOGAF entities (the model's `type`) or ArchiMate elements."""
    return element.get("type") in names or archimate_type(element, pack) in names


def is_subject(model: Model, pack: RulePack, check: dict, eid: str) -> bool:
    """A generic check's subject: not being eliminated, of a `subject` type, and of a `subject_gap` value when one is set."""
    el = model.elements[eid]
    if eliminated(model, eid) or not matches(el, check["subject"], pack):
        return False
    return check.get("subject_gap") is None or el.get("gap") in check["subject_gap"]


def pending_or_error(model: Model, check: dict, eid: str, message: str, asked_about: set, findings: list):
    el = model.elements[eid]
    if check.get("pending") and eid in asked_about:
        findings.append(finding("warning", f"{check['check']}-pending", f"{message}; an open question about it is recorded", file=el["_file"], element=eid, rule_id=check["id"]))
    else:
        findings.append(finding("error", check["check"], message, file=el["_file"], element=eid, rule_id=check["id"]))


def check_related(model: Model, pack: RulePack, check: dict, asked_about: set, findings: list):
    """`kind: related`: each subject has between `min` and `max` relationships of the given type to or from `other`."""
    kinds, out = as_list(check["relationship"]), check["direction"] == "out"
    low, high = check.get("min", 1), check.get("max")
    linked = defaultdict(set)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if not (s and t) or rel.get("type") not in kinds or (check.get("label") is not None and rel.get("label") != check["label"]):
            continue
        subject, other = (s, t) if out else (t, s)
        if matches(other, check["other"], pack):
            linked[subject["id"]].add(other["id"])
    arrow = f"-[{'|'.join(kinds)}{':' + check['label'] if check.get('label') else ''}]->"
    shape = f"{arrow} {' or '.join(check['other'])}" if out else f"{' or '.join(check['other'])} {arrow} it"
    for eid in sorted(model.elements):
        el = model.elements[eid]
        if not is_subject(model, pack, check, eid):
            continue
        count = len(linked[eid])
        if count < low:
            pending_or_error(model, check, eid, f"{el['type']} has {count} of {shape}; needs at least {low}", asked_about, findings)
        elif high is not None and count > high:
            findings.append(finding("error", check["check"], f"{el['type']} has {count} of {shape} ({', '.join(sorted(linked[eid]))}); allows at most {high}", file=el["_file"], element=eid, rule_id=check["id"]))


def check_reaches(model: Model, pack: RulePack, check: dict, asked_about: set, findings: list):
    """`kind: reaches`: each subject reaches an `anchors` element along the `along` steps, in any order, within `max_steps` when set."""
    steps = defaultdict(set)
    allowed = {(s["relationship"], s["direction"]) for s in check["along"]}
    for rel in model.relationships:
        s, t = ends(model, rel)
        if not (s and t):
            continue
        if (rel.get("type"), "out") in allowed:
            steps[s["id"]].add(t["id"])
        if (rel.get("type"), "in") in allowed:
            steps[t["id"]].add(s["id"])
    path = ", ".join(f"{s['relationship']} {s['direction']}" for s in check["along"])
    limit = check.get("max_steps")
    within = f" within {limit} steps" if limit else ""
    for eid in sorted(model.elements):
        el = model.elements[eid]
        if not is_subject(model, pack, check, eid):
            continue
        seen, queue, found = {eid}, deque([(eid, 0)]), False
        while queue and not found:
            node, depth = queue.popleft()
            if limit and depth >= limit:
                continue
            for nxt in sorted(steps[node]):
                if nxt in seen:
                    continue
                if matches(model.elements[nxt], check["anchors"], pack):
                    found = True
                    break
                seen.add(nxt)
                queue.append((nxt, depth + 1))
        if not found:
            pending_or_error(model, check, eid, f"{el['type']} reaches no {', '.join(check['anchors'])} along {path}{within}", asked_about, findings)


# Built-in completeness checks that need a motivation element to reach: not run when a `lite` model leaves motivation empty.
MOTIVATION_CHECKS = ("motivation-trace", "vision-traced", "goal-driven")


def check_completeness(model: Model, pack: RulePack, phase: str, findings: list):
    """The phase's completeness checks, inside the tailored scope: findings about elements of excluded BDAT domains are
    dropped, and checks that cannot be met inside the scope are not run. Untailored, every check runs as before."""
    found: list = []
    completeness_checks(model, pack, phase, found)
    findings.extend(f for f in found if not out_of_domain(model, pack, f.get("element")))


def completeness_checks(model: Model, pack: RulePack, phase: str, findings: list):
    every = {name: c for name, c in pack.completeness(phase).items() if not check_out_of_scope(model, pack, c)}
    if "motivation" in lite_omitted_layers(model):
        every = {name: c for name, c in every.items() if name not in MOTIVATION_CHECKS}
    checks = {name: c for name, c in every.items() if not c.get("kind")}  # built-in checks, by name
    for check in every.values():
        if check.get("kind") == "related":
            check_related(model, pack, check, {q["about"] for q in model.open_questions}, findings)
        elif check.get("kind") == "reaches":
            check_reaches(model, pack, check, {q["about"] for q in model.open_questions}, findings)
    if "stage-ordered" in checks:
        by_stream = defaultdict(list)
        for stage, parent in value_stream_parents(model, pack).items():
            if not eliminated(model, stage):
                by_stream[parent].append(stage)
        for parent, stages in by_stream.items():
            seen = defaultdict(list)
            for stage in stages:
                order = model.elements[stage].get("order")
                if order is None:
                    findings.append(finding("error", "stage-ordered", "value stream stage has no `order`", file=model.elements[stage]["_file"], element=stage))
                else:
                    seen[order].append(stage)
            for order, same in seen.items():
                if len(same) > 1:
                    findings.append(finding("error", "stage-ordered", f"stages {', '.join(sorted(same))} share order {order}", file=model.elements[parent]["_file"], element=parent))
    if "stage-served" in checks:
        served = defaultdict(list)
        for rel in model.relationships:
            s, t = ends(model, rel)
            if s and t and rel.get("type") == "serving" and archimate_type(s, pack) == "Capability" and archimate_type(t, pack) == "Value Stream":
                served[t["id"]].append(s["id"])
        for stage in value_stream_parents(model, pack):
            if not served[stage] and not eliminated(model, stage):
                findings.append(finding("error", "stage-served", "value stream stage is served by no Capability", file=model.elements[stage]["_file"], element=stage))
    if "objective-measured" in checks:
        owned_question = {q["about"] for q in model.open_questions if q.get("owner")}
        for eid, el in model.elements.items():
            if el.get("type") != "Objective" or eliminated(model, eid):
                continue
            attributes = el.get("attributes") if isinstance(el.get("attributes"), dict) else {}
            measures = attributes.get("measures")
            if isinstance(measures, list) and any(isinstance(m, str) and m.strip() for m in measures):
                continue
            if eid in owned_question:
                findings.append(finding("warning", "measure-pending", "Objective has no measure yet; an open question about it names who owns setting one", file=el["_file"], element=eid))
            else:
                findings.append(finding("error", "objective-measured", "Objective has no `measures` and no open question about it naming an `owner` for setting one", file=el["_file"], element=eid))
    if "goal-driven" in checks:
        driven, assessment_goals, assessed_drivers = set(), defaultdict(set), set()
        for rel in model.relationships:
            s, t = ends(model, rel)
            if not (s and t):
                continue
            kinds = (archimate_type(s, pack), archimate_type(t, pack))
            if rel.get("type") == "influence" and kinds == ("Driver", "Goal"):
                driven.add(t["id"])
            elif rel.get("type") == "influence" and kinds == ("Assessment", "Goal"):
                assessment_goals[s["id"]].add(t["id"])
            elif rel.get("type") == "association" and set(kinds) == {"Assessment", "Driver"}:
                assessed_drivers.add(s["id"] if kinds[0] == "Assessment" else t["id"])
        for assessment, goals in assessment_goals.items():
            if assessment in assessed_drivers:
                driven |= goals
        for eid, el in model.elements.items():
            if archimate_type(el, pack) == "Goal" and not eliminated(model, eid) and eid not in driven:
                findings.append(finding("error", "goal-driven", "Goal is influenced by no Driver, directly or through an Assessment associated to one", file=el["_file"], element=eid))
    if "question-owned" in checks:
        for q in model.open_questions:
            if not q.get("owner"):
                findings.append(finding("error", "question-owned", f"open question about `{q['about']}` names no `owner`: {q['question']}", file=q["file"], element=q["about"]))
    if "phase-a-scope" in checks and not any(el["_layer"] == "business" for el in model.elements.values()):
        for eid, el in model.elements.items():
            if archimate_type(el, pack) == "Value Stream":
                findings.append(finding("error", "phase-a-scope", "Value Stream before Phase B: value streams are Phase B's work", file=el["_file"], element=eid))
        for rel in model.relationships:
            s, t = ends(model, rel)
            if s and t and rel.get("type") in {"composition", "aggregation"} and archimate_type(s, pack) == archimate_type(t, pack) == "Capability":
                findings.append(finding("error", "phase-a-scope", f"{s['id']} -[{rel['type']}]-> {t['id']}: capability decomposition is Phase B's work; keep Phase A capabilities top level", file=rel["_file"], relationship=f"{s['id']} -[{rel['type']}]-> {t['id']}"))
    owned = owners(model, pack)
    asked_about = {q["about"] for q in model.open_questions}
    steps = trace_edges(model, pack)
    anchors = trace_anchors(pack, phase)
    if "vision-traced" in checks:
        realizes_goal = set()
        for rel in model.relationships:
            s, t = ends(model, rel)
            if s and t and rel.get("type") == "realization" and s.get("type") == "Objective" and archimate_type(t, pack) == "Goal":
                realizes_goal.add(s["id"])
        for eid, el in model.elements.items():
            if eliminated(model, eid):
                continue
            if el.get("type") == "Objective" and eid not in realizes_goal:
                findings.append(finding("error", "vision-traced", "Objective realizes no Goal", file=el["_file"], element=eid))
            if archimate_type(el, pack) == "Capability" and not nearest_motivation(model, pack, eid, steps, anchors):
                findings.append(finding("error", "vision-traced", f"Capability reaches no {', '.join(sorted(anchors))} along realization, influence, composition or aggregation", file=el["_file"], element=eid))
    for eid, element in model.elements.items():
        if eliminated(model, eid):
            continue  # being retired: needs no owner or motivation in the target state
        kind = archimate_type(element, pack)
        if kind == "Capability" and "capability-owned" in checks:
            if not owned[eid] and eid in asked_about:
                findings.append(finding("warning", "owner-pending", "Capability has no owner yet; an open question about it is recorded", file=element["_file"], element=eid))
            elif not owned[eid]:
                findings.append(finding("error", "capability-owned", "Capability has no Organization Unit associated to it with label `owns`, and no open question about who should own it", file=element["_file"], element=eid))
            elif len(owned[eid]) > 1:
                findings.append(finding("error", "capability-owned", f"Capability has {len(owned[eid])} owners ({', '.join(owned[eid])}); give it one and assign the others to its Functions or Processes", file=element["_file"], element=eid))
        if kind in {"Capability", "Value Stream"} and "motivation-trace" in checks and not nearest_motivation(model, pack, eid, steps, anchors):
            findings.append(finding("error", "motivation-trace", f"{kind} reaches no {', '.join(sorted(anchors))} along realization, influence, composition, aggregation or serving", file=element["_file"], element=eid))


def finding_key(f: dict) -> tuple:
    return (f["rule"], f.get("element"), f.get("relationship"), f["message"])


def prior_phase_findings(model: Model, pack: RulePack, phase: str, findings: list) -> list[dict]:
    """Warnings the completeness checks of the phases before `phase` (in rule pack order) still raise,
    each tagged with its `phase`, leaving out any the phase's own checks already report. Errors stay
    with their own phase's check: a later phase may legitimately fail an earlier phase's scope rules."""
    order = list(pack.phases)
    seen, rolled = {finding_key(f) for f in findings}, []
    for earlier in order[:order.index(phase)]:
        found = []
        check_completeness(model, pack, earlier, found)
        for f in found:
            if f["severity"] == "warning" and finding_key(f) not in seen:
                seen.add(finding_key(f))
                rolled.append({**f, "phase": earlier})
    return rolled


def run_checks(model: Model, pack: RulePack, phase: str | None, findings: list, today=None) -> list[dict]:
    """Every check `check` runs, appended to `findings`; returns the earlier phases' warnings rolled up. `today` (default
    the system date) is the date dispensation expiry, evidence age and ADR review dates are judged against."""
    check_elements(model, pack, phase, findings)
    check_relationships(model, pack, phase, findings)
    check_gaps(model, pack, findings)
    check_initiative_tags(model, findings)
    check_initiative_collisions(model, pack, findings)
    check_plateau_sequence(model, pack, findings)
    check_flow_relationships(model, findings)
    check_dispensations(model, findings, today)
    check_plateau_transitions(model, pack, findings)
    findings += validate_evidence(model, today=today)  # none unless the model uses the v2.1 evidence fields
    findings += validate_adrs(model, today=today)  # none unless a layer file holds v2.1 `adrs:`
    findings += validate_processes(model)  # none unless a layer file holds v2.2 `processes:`
    findings += validate_tier_config(model)  # none unless manifest.yaml states a v2.2 `tier:` that is not valid
    findings += validate_decision_fields(model, today=today)  # none unless sunset dates or a stated time_disposition are present
    if not phase:
        return []
    check_completeness(model, pack, phase, findings)
    check_s2e_state(model, pack, phase, findings)
    return prior_phase_findings(model, pack, phase, findings)


def check_plateau_transitions(model: Model, pack: RulePack, findings: list):
    """With a configured `plateaus: multi_transition`, a roadmap going straight from Baseline to Target (two Plateaus,
    no Transition Architecture between) is noted (info). `single_target` allows that roadmap; untailored, nothing."""
    t = tailoring_of(model)
    if not t["configured"] or t["plateaus"] != "multi_transition":
        return
    sequence = plateau_sequence(model.full or model, pack)
    if len(sequence) == 2 and any(of_type(model, pack, e, "Work Package") for e in model.elements):
        first, last = sequence
        findings.append(finding("info", "plateau-transition", f"the roadmap goes straight from Plateau `{first}` to `{last}` with no Transition Architecture "
                                "between; the tailoring asks for `plateaus: multi_transition` (set `single_target` if one step is intended)",
                                file=model.elements[last]["_file"], element=last))


def check_s2e_state(model: Model, pack: RulePack, phase: str, findings: list):
    """Elements still in `draft` S2E state: allowed through the early phases; a warning from Phases E and F on, where the
    transition and governance work needs confirmed architecture."""
    if phase not in S2E_LATE_PHASES:
        return
    for eid in draft_elements(model, pack):
        findings.append(finding("warning", "s2e-draft", f"element is still in draft S2E state at Phase {phase.upper()}; confirm it (`s2e_state: confirmed`) "
                                "before the transition and governance gates", file=model.elements[eid]["_file"], element=eid))


def latest_phase(model: Model, pack: RulePack) -> str | None:
    """The latest ADM phase whose layer the model holds (`ef` for implementation.yaml down to `preliminary` for
    motivation.yaml alone, `a` when none), the phase a model is judged by; None when the rule pack lacks it."""
    phase = next((p for layer, p in LATEST_PHASE_LAYERS if layer in model.files), "a")
    return phase if phase in pack.phases else None


def scoped_load(args, require_clean: bool = False):
    """`load`, then the model cut to `--initiative` when one is given. Schema errors anywhere in the repository are kept
    (a scoped run must not hide a broken file); the registry and scope are resolved only when the load succeeds."""
    pack, model, findings = load(args.repository, args.rule_pack)
    initiative = getattr(args, "initiative", None)
    if initiative and not (require_clean and any(f["severity"] == "error" for f in findings)):
        model = scope_to_initiative(model, initiative)
    return pack, model, findings


def run_check(args) -> int:
    pack, model, findings = scoped_load(args)
    require_phase(pack, args.phase)
    prior = run_checks(model, pack, args.phase, findings)
    findings, upstream = split_upstream_findings(model, findings)
    prior, upstream_prior = split_upstream_findings(model, prior)
    by_status = {status: sum(1 for _, entry in pack.entries() if entry["status"] == status) for status in RULE_STATUSES}
    unverified = by_status["unverified"]
    gap_counts = {status: sum(1 for el in model.elements.values() if el.get("gap") == status) for status in GAP_STATUSES}
    gap_types = pack.gap_types()
    gap_counts["not_assessed"] = sum(1 for el in model.elements.values() if el.get("gap") is None and el["type"] in gap_types)
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in ("error", "warning", "info")}
    result = {
        "ok": counts["error"] == 0,
        "phase": args.phase,
        "repository": str(model.repository),
        "rule_pack": str(pack.path),
        "counts": {**counts, "prior_phase_warnings": len(prior), "elements": len(model.elements), "relationships": len(model.relationships), "open_questions": len(model.open_questions), "unverified_rules_in_pack": unverified},
        "rules_by_status": by_status,
        "gaps": gap_counts,
        "assumptions": [{"id": e, "name": el.get("name", ""), "file": el["_file"]} for e, el in model.elements.items() if str(el.get("source", "")).strip().lower() == "assumption"],
        "relationship_assumptions": [{"relationship": f"{r['source']} -[{r['type']}{':' + r['label'] if r.get('label') else ''}]-> {r['target']}", "basis": r["basis"], "file": r["_file"]} for r in model.relationships if r.get("basis") in ("inferred", "assumed")],
        "open_questions": model.open_questions,
        "findings": findings,
        "prior_phase_findings": prior,
    }
    if model.initiative:
        result["initiative"] = model.initiative
    if tailoring_summary(model):
        result["tailoring"] = tailoring_summary(model)
    manifest_summary(model, result)
    if model.includes:
        result["counts"]["upstream_elements"] = sum(1 for el in model.elements.values() if el.get("_included"))
        result["upstream_findings"] = upstream + upstream_prior
    with_pack_warning(result, pack)
    if args.report:
        try:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(report_markdown(result), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise InputError(f"cannot write report {args.report}: {exc}") from exc
        result["report"] = args.report
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def report_markdown(result: dict) -> str:
    c = result["counts"]
    lines = [
        "# Architecture check report", "", GENERATED_NOTE.format(command="check"), "",
        f"- Phase: {result['phase'] or 'none (schema and relationships only)'}",
    ] + ([f"- Initiative scope: {initiative_label(result['initiative'])}; shared enterprise elements plus those tagged for it"] if result.get("initiative") else []) + [
        f"- Result: {'pass' if result['ok'] else 'FAIL'}: {c['error']} errors, {c['warning']} warnings"
        + (f", plus {c['prior_phase_warnings']} open warnings from earlier phases" if c.get("prior_phase_warnings") else ""),
        f"- Model: {c['elements']} elements, {c['relationships']} relationships, {c['open_questions']} open questions",
        f"- Rule pack: `{Path(result['rule_pack']).name}`, {c['unverified_rules_in_pack']} rules not yet signed off",
    ] + ([f"- Manifest schema version: {result['schema_version']}"] if result.get("schema_version") else []) + [
        f"- Upstream include `{i['alias']}` ({'read-only' if i['readonly'] else 'read-write findings'}): {i['elements']} elements, "
        f"{i['relationships']} relationships from `{i['declared']}`" for i in result.get("includes") or []
    ] + ([f"- Upstream findings (not counted here): {len(result['upstream_findings'])}"] if result.get("upstream_findings") else []) + [
        "",
    ]
    for severity, title in (("error", "Errors"), ("warning", "Warnings")):
        rows = [f for f in result["findings"] if f["severity"] == severity]
        if rows:
            lines += [f"## {title}", "", "| Rule | Where | Finding |", "|---|---|---|"]
            for f in rows:
                where = f.get("element") or f.get("relationship") or f.get("adr") or f.get("file", "")
                note = " (unverified rule)" if f.get("unverified_rule") else ""
                note += f" Fix: {f['hint']}" if f.get("hint") else ""
                lines.append(f"| {f['rule']} | `{where}` | {f['message']}{note} |")
            lines.append("")
    prior = result.get("prior_phase_findings") or []
    if prior:
        lines += ["## Open warnings from earlier phases", "", f"Still raised by the checks of phases before {result['phase']}; they do not change this phase's result.", "",
                  "| Phase | Rule | Where | Finding |", "|---|---|---|---|"]
        for f in prior:
            lines.append(f"| {f['phase']} | {f['rule']} | `{f.get('element') or f.get('relationship') or f.get('adr') or f.get('file', '')}` | {cell_text(f['message'])} |")
        lines.append("")
    unverified_used = sum(1 for f in result["findings"] if f["rule"] == "unverified-rule")
    if unverified_used:
        lines += [f"{unverified_used} relationships pass only on unverified rules; `aea_model.py rules --status unverified` lists the rules to check.", ""]
    if result["assumptions"]:
        lines += ["## Elements resting on assumptions", ""] + [f"- {a['name']} `{a['id']}`" for a in result["assumptions"]] + [""]
    if result["relationship_assumptions"]:
        lines += ["## Relationships not stated in the input", ""] + [f"- `{r['relationship']}` ({r['basis']})" for r in result["relationship_assumptions"]] + [""]
    if result["open_questions"]:
        lines += ["## Open questions", ""] + [f"- `{q['about']}`: {q['question']}" + (f" (owner: {q['owner']})" if q.get("owner") else "") for q in result["open_questions"]] + [""]
    return "\n".join(lines)


# ---------------------------------------------------------------- render


def name(model: Model, eid: str) -> str:
    return model.elements[eid].get("name") or eid


def attribute_parts(item: dict) -> list[str]:
    """`key: value` texts for a view; `baseline_maturity` and `target_maturity` together read as one `maturity: a → b`."""
    values = attributes_of(item)
    parts = []
    if "baseline_maturity" in values and "target_maturity" in values:
        parts.append(f"maturity: {attribute_value(values.pop('baseline_maturity'))} → {attribute_value(values.pop('target_maturity'))}")
    return parts + [f"{k}: {attribute_value(v)}" for k, v in values.items()]


def render_capability_map(model: Model, pack: RulePack) -> str:
    caps = [e for e, el in model.elements.items() if archimate_type(el, pack) == "Capability"]
    children, has_parent, realizers = defaultdict(list), set(), defaultdict(list)
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if s in caps and t in caps and rel.get("type") in {"composition", "aggregation"}:
            children[s].append(t)
            has_parent.add(t)
        if t in caps and s in model.elements and rel.get("type") == "realization" and not plans_change(model, pack, rel):
            realizers[t].append(s)
    owned = owners(model, pack)
    lines = ["# Capability map", "", GENERATED_NOTE.format(command="render"), ""]

    def walk(eid: str, depth: int, trail: set):
        extra = []
        if owned[eid]:
            extra.append("owner: " + ", ".join(name(model, o) for o in owned[eid]))
        if realizers[eid]:
            extra.append("realized by: " + ", ".join(name(model, r) for r in realizers[eid]))
        extra = (extra or ["no owner"]) + attribute_parts(model.elements[eid])
        suffix = f" ({'; '.join(extra)})"
        lines.append(f"{'  ' * depth}- **{name(model, eid)}** `{eid}`{suffix}")
        for child in sorted(children[eid], key=lambda c: name(model, c)):
            if child not in trail:
                walk(child, depth + 1, trail | {child})

    for root in sorted((c for c in caps if c not in has_parent), key=lambda c: name(model, c)):
        walk(root, 0, {root})
    if not caps:
        lines.append("No capabilities modelled yet.")
    return "\n".join(lines) + "\n"


def render_value_streams(model: Model, pack: RulePack) -> str:
    parents = value_stream_parents(model, pack)
    stages, serving = defaultdict(list), defaultdict(list)
    for stage, parent in parents.items():
        stages[parent].append(stage)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and rel.get("type") == "serving" and archimate_type(s, pack) == "Capability":
            serving[t["id"]].append(s["id"])
    streams = [e for e, el in model.elements.items() if archimate_type(el, pack) == "Value Stream" and e not in parents]
    lines = ["# Value streams", "", GENERATED_NOTE.format(command="render"), ""]
    for vs in sorted(streams, key=lambda v: name(model, v)):
        lines += [f"## {name(model, vs)} `{vs}`", ""]
        ordered = sorted(stages[vs], key=lambda s: (model.elements[s].get("order", 10**6), name(model, s)))
        if not ordered:
            lines += ["No stages modelled.", ""]
            continue
        described = any(attributes_of(model.elements[s]) for s in ordered)  # a stage's stakeholders, value items and the like
        lines += ["| # | Stage | Enabling capabilities |" + (" Stage attributes |" if described else ""), "|---|---|---|" + ("---|" if described else "")]
        for i, stage in enumerate(ordered, 1):
            caps = ", ".join(name(model, c) for c in serving[stage]) or "**none**"
            notes = f" {cell_text('; '.join(attribute_parts(model.elements[stage])))} |" if described else ""
            lines.append(f"| {model.elements[stage].get('order', i)} | {name(model, stage)} `{stage}` | {caps} |{notes}")
        lines.append("")
    if not streams:
        lines.append("No value streams modelled yet.")
    return "\n".join(lines) + "\n"


def render_ownership(model: Model, pack: RulePack) -> str:
    owned = owners(model, pack)
    by_unit = defaultdict(list)
    for cap, units in owned.items():
        for unit in units:
            by_unit[unit].append(cap)
    units = [e for e, el in model.elements.items() if el.get("type") == "Organization Unit"]
    lines = ["# Capability ownership", "", GENERATED_NOTE.format(command="render"), "", "| Organization Unit | Owns |", "|---|---|"]
    for unit in sorted(units, key=lambda u: name(model, u)):
        caps = ", ".join(sorted(name(model, c) for c in by_unit[unit])) or "nothing yet"
        lines.append(f"| {name(model, unit)} `{unit}` | {caps} |")
    orphans = [e for e, el in model.elements.items() if archimate_type(el, pack) == "Capability" and not owned[e]]
    if orphans:
        lines += ["", "## Capabilities with no owner", ""] + [f"- {name(model, c)} `{c}`" for c in sorted(orphans)]
    return "\n".join(lines) + "\n"


def render_motivation_trace(model: Model, pack: RulePack) -> str:
    steps, anchors = trace_edges(model, pack), trace_anchors(pack)
    lines = ["# Motivation trace", "", GENERATED_NOTE.format(command="render"), "", "Each capability and value stream with the nearest motivation element it traces to.", "", "| Element | Kind | Traces to |", "|---|---|---|"]
    for eid, el in sorted(model.elements.items(), key=lambda kv: (archimate_type(kv[1], pack) or "", kv[1].get("name", ""))):
        if archimate_type(el, pack) not in {"Capability", "Value Stream"}:
            continue
        found = nearest_motivation(model, pack, eid, steps, anchors)
        trace = ", ".join(f"{name(model, a)} ({model.elements[a]['type']})" for a in found) or "**untraced**"
        lines.append(f"| {name(model, eid)} `{eid}` | {el['type']} | {trace} |")
    return "\n".join(lines) + "\n"


GAP_MATRIX_TYPES = ("Business Capability", "Value Stream", "Organization Unit", "Business Service", "Function", "Process")
GAP_MATRIX_MAX = 15  # beyond this many assessed elements of one type, a list reads better than a matrix


def capability_parents(model: Model, pack: RulePack) -> dict[str, str]:
    parents = {}
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and rel.get("type") in {"composition", "aggregation"} and archimate_type(s, pack) == archimate_type(t, pack) == "Capability":
            parents[t["id"]] = s["id"]
    return parents


def roadmap_groups(model: Model, pack: RulePack) -> dict[str, list[str]]:
    """Each changed element under the top-level capability it is closest to."""
    steps = trace_edges(model, pack)
    for rel in model.relationships:
        s, t = ends(model, rel)
        if s and t and not plans_change(model, pack, rel) and (rel.get("type") == "assignment" or (rel.get("type") == "association" and rel.get("label") == "owns")):
            steps[s["id"]].add(t["id"])
            steps[t["id"]].add(s["id"])
    parents = capability_parents(model, pack)
    groups = defaultdict(list)
    for eid, el in model.elements.items():
        if el.get("gap") not in {"enhanced", "new", "eliminated"}:
            continue
        seen, queue, anchor = {eid}, deque([eid]), None
        while queue:
            node = queue.popleft()
            if archimate_type(model.elements[node], pack) == "Capability":
                anchor = node
                break
            for nxt in sorted(steps[node]):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        trail = set()
        while anchor in parents and anchor not in trail:
            trail.add(anchor)
            anchor = parents[anchor]
        groups[anchor or ""].append(eid)
    return groups


def gap_matrix(model: Model, ids: list[str]) -> list[str]:
    status = {e: model.elements[e]["gap"] for e in ids}
    order = sorted(ids, key=lambda e: name(model, e))
    rows = [e for e in order if status[e] != "new"] + ["New"]
    cols = [e for e in order if status[e] != "eliminated"] + ["Eliminated"]
    label = lambda e: e if e in ("New", "Eliminated") else name(model, e)
    lines = ["| Baseline \\ Target | " + " | ".join(label(c) for c in cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for r in rows:
        cells = []
        for c in cols:
            if r == c:
                cells.append("Included" if status[r] == "unchanged" else "Enhanced")
            elif r != "New" and c == "Eliminated" and status[r] == "eliminated":
                cells.append("Eliminated")
            elif r == "New" and c != "Eliminated" and status[c] == "new":
                cells.append("New")
            else:
                cells.append("")
        lines.append(f"| {label(r)} | " + " | ".join(cells) + " |")
    return lines


def render_gap_analysis(model: Model, pack: RulePack) -> str:
    lines = ["# Gap analysis", "", GENERATED_NOTE.format(command="render"), "", "Baseline to target, in the TOGAF® gap matrix layout: baseline elements are rows, target elements columns. Elements with no `gap` are not assessed and stay out of the matrix.", ""]
    for togaf in pack.gap_types():
        ids = [e for e, el in model.elements.items() if el.get("type") == togaf]
        if not ids:
            continue
        assessed = [e for e in ids if model.elements[e].get("gap")]
        pending = sorted(name(model, e) for e in ids if not model.elements[e].get("gap"))
        lines += [f"## {togaf}", ""]
        if not assessed:
            lines += [f"Not assessed yet: {', '.join(pending)}.", ""]
            continue
        if len(assessed) <= GAP_MATRIX_MAX:
            lines += gap_matrix(model, assessed)
        else:
            lines += ["| Element | Gap | Note |", "|---|---|---|"]
            lines += [f"| {name(model, e)} `{e}` | {model.elements[e]['gap']} | {model.elements[e].get('gap_note', '')} |" for e in sorted(assessed, key=lambda e: name(model, e))]
        if pending:
            lines += ["", f"Not assessed: {', '.join(pending)}."]
        lines.append("")
    groups = roadmap_groups(model, pack)
    lines += ["## Candidate roadmap components", "", "Every enhanced, new or eliminated element, grouped under the top-level capability it is closest to. Each group is a candidate work package; naming and sequencing them is the architect's call.", ""]
    if not groups:
        lines.append("No gaps assessed as enhanced, new or eliminated yet.")
    rank = {"new": 0, "enhanced": 1, "eliminated": 2}
    for anchor in sorted(groups, key=lambda a: (a == "", name(model, a) if a else "")):
        lines += [f"### {name(model, anchor) + ' `' + anchor + '`' if anchor else 'Not linked to a capability'}", ""]
        for e in sorted(groups[anchor], key=lambda e: (rank[model.elements[e]["gap"]], name(model, e))):
            el = model.elements[e]
            note = f": {el['gap_note']}" if el.get("gap_note") else ""
            lines.append(f"- **{el['gap']}** {el['type']} {name(model, e)} `{e}`{note}")
        lines.append("")
    return "\n".join(lines)


def cell_text(text: str) -> str:
    return repair_text(text).replace("|", "\\|").replace("\n", " ")


def linked_ids(model: Model, pack: RulePack, eid: str, relationship: str, direction: str, other=None, label=None) -> list[tuple[str, dict]]:
    """(other id, relationship) pairs one step from `eid`, sorted by the other end's name."""
    found = []
    for rel in model.relationships:
        if rel.get("type") != relationship or (label is not None and rel.get("label") != label):
            continue
        near, far = (rel.get("source"), rel.get("target")) if direction == "out" else (rel.get("target"), rel.get("source"))
        if near == eid and far in model.elements and (other is None or matches(model.elements[far], other, pack)):
            found.append((far, rel))
    return sorted(found, key=lambda pair: (name(model, pair[0]), pair[0], pair[1].get("access") or ""))


def render_pack_view(model: Model, pack: RulePack, view: dict) -> str:
    """A rule pack `views` entry: a catalog (one row per element) or a matrix (rows against columns)."""
    by_name = lambda ids: sorted(ids, key=lambda e: (name(model, e), e))
    rows = by_name(e for e, el in model.elements.items() if matches(el, view["rows"], pack))
    lines = [f"# {view['title']}", "", GENERATED_NOTE.format(command="render"), ""]
    if view.get("intro"):
        lines += [view["intro"], ""]
    if view["kind"] == "catalog":
        lines += ["| " + " | ".join(c["heading"] for c in view["columns"]) + " |", "|---" * len(view["columns"]) + "|"]
        for eid in rows:
            el, cells = model.elements[eid], []
            for column in view["columns"]:
                if column.get("field") == "name":
                    cells.append(f"{cell_text(name(model, eid))} `{eid}`")
                elif column.get("field") == "attributes":
                    cells.append(cell_text("; ".join(attribute_parts(el))))
                elif "attribute" in column:
                    value = attributes_of(el).get(column["attribute"])
                    cells.append(cell_text(attribute_value(value)) if value is not None else "")
                elif "field" in column:
                    cells.append(cell_text(eid if column["field"] == "id" else el.get(column["field"]) or ""))
                else:
                    pairs = linked_ids(model, pack, eid, column["relationship"], column["direction"], column["other"], column.get("label"))
                    cells.append(", ".join(dict.fromkeys(cell_text(name(model, o)) for o, _ in pairs)))
            lines.append("| " + " | ".join(cells) + " |")
        return "\n".join(lines) + "\n"
    cols = by_name(e for e, el in model.elements.items() if matches(el, view["columns"], pack))
    if not cols:
        return "\n".join(lines + [f"No {' or '.join(view['columns'])} in the model yet."]) + "\n"
    marks = defaultdict(set)
    for eid in rows:
        for path in view["paths"]:
            frontier = [(eid, None)]
            for step in path:
                frontier = [(o, rel) for node, _ in frontier for o, rel in linked_ids(model, pack, node, step["relationship"], step["direction"])]
            for o, rel in frontier:
                if o in cols:
                    access = ACCESS_TYPES.get(rel.get("access") or "access") if view.get("cell") == "access" and len(path) == 1 else None
                    marks[(eid, o)].add({"Access": "A", "Read": "R", "Write": "W", "ReadWrite": "RW"}[access] if access else "x")
    lines += ["| | " + " | ".join(f"{cell_text(name(model, c))} `{c}`" for c in cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for eid in rows:
        lines.append(f"| {cell_text(name(model, eid))} `{eid}` | " + " | ".join("/".join(sorted(marks[(eid, c)])) for c in cols) + " |")
    if view.get("cell") == "access":
        lines += ["", "A access (mode not stated), R read, W write, RW read and write."]
    return "\n".join(lines) + "\n"


def has_attributes(model: Model) -> bool:
    return any(attributes_of(item) for item in list(model.elements.values()) + model.relationships)


def render_attributes(model: Model, pack: RulePack) -> str:
    """Every element and relationship `attributes` value, so none is lost between the YAML and the review board."""
    lines = ["# Attributes", "", GENERATED_NOTE.format(command="render"), "",
             "Every `attributes` value in the model: elements by type, then relationships. The ArchiMate® export carries the same values as properties.", ""]
    described = sorted((e for e, el in model.elements.items() if attributes_of(el)), key=lambda e: (model.elements[e]["type"], name(model, e), e))
    if described:
        lines += ["## Elements", ""]
        for togaf in dict.fromkeys(model.elements[e]["type"] for e in described):
            lines += [f"### {togaf}", "", "| Element | Attribute | Value |", "|---|---|---|"]
            for eid in (e for e in described if model.elements[e]["type"] == togaf):
                for key, value in attributes_of(model.elements[eid]).items():
                    lines.append(f"| {cell_text(name(model, eid))} `{eid}` | {cell_text(key)} | {cell_text(attribute_value(value))} |")
            lines.append("")
    rels = sorted((r for r in model.relationships if attributes_of(r)), key=lambda r: (r["source"], r["type"], r["target"], r.get("label") or ""))
    if rels:
        lines += ["## Relationships", "", "| Relationship | Attribute | Value |", "|---|---|---|"]
        for rel in rels:
            end = lambda e: f"{cell_text(name(model, e))} `{e}`" if e in model.elements else f"`{e}`"
            text = f"{end(rel['source'])} -[{rel['type']}{': ' + cell_text(rel['label']) if rel.get('label') else ''}]-> {end(rel['target'])}"
            for key, value in attributes_of(rel).items():
                lines.append(f"| {text} | {cell_text(key)} | {cell_text(attribute_value(value))} |")
        lines.append("")
    if not (described or rels):
        lines.append("No element or relationship carries `attributes` yet.")
    return "\n".join(lines).rstrip("\n") + "\n"


# ---------------------------------------------------------------- Phase E/F views


def of_type(model: Model, pack: RulePack, eid: str, kind: str) -> bool:
    return archimate_type(model.elements[eid], pack) == kind


def plateau_sequence(model: Model, pack: RulePack) -> list[str]:
    """Plateaus in migration order: by `order` where set, then along `triggering`, then by name."""
    return triggering_order(model, [e for e in model.elements if of_type(model, pack, e, "Plateau")])


def triggering_order(model: Model, ids: list[str]) -> list[str]:
    """`ids` ordered so each comes after what triggers it among them; ties by `order`, then name. A cycle keeps the rest by order and name."""
    nxt, waiting = defaultdict(set), {p: 0 for p in ids}
    for rel in model.relationships:
        if rel.get("type") == "triggering" and rel.get("source") in waiting and rel.get("target") in waiting and rel["source"] != rel["target"]:
            if rel["target"] not in nxt[rel["source"]]:
                nxt[rel["source"]].add(rel["target"])
                waiting[rel["target"]] += 1
    key = lambda p: (model.elements[p].get("order") if isinstance(model.elements[p].get("order"), int) else float("inf"), name(model, p), p)
    ready, ordered = sorted((p for p in ids if not waiting[p]), key=key), []
    while ready:
        p = ready.pop(0)
        ordered.append(p)
        for q in nxt[p]:
            waiting[q] -= 1
            if not waiting[q]:
                ready = sorted(ready + [q], key=key)
    return ordered + sorted((p for p in ids if p not in ordered), key=key)


def targets(model: Model, pack: RulePack, eid: str, relationships: tuple, direction: str = "out", kinds: tuple | None = None) -> list[str]:
    found = []
    for relationship in relationships:
        found += [o for o, _ in linked_ids(model, pack, eid, relationship, direction) if kinds is None or archimate_type(model.elements[o], pack) in kinds]
    return list(dict.fromkeys(found))


def names_of(model: Model, ids) -> str:
    return ", ".join(f"{cell_text(name(model, e))} `{e}`" for e in ids)


def baseline_plateau(model: Model, pack: RulePack, sequence: list[str], holds: dict[str, set]) -> str | None:
    """The first Plateau in migration order when it is a baseline: there is a later one, and it holds no `new` element."""
    if len(sequence) < 2 or any(model.elements[e].get("gap") == "new" for e in holds[sequence[0]]):
        return None
    return sequence[0]


def arrival_plateau(model: Model, eid: str, sequence: list[str], holds: dict[str, set], baseline: str | None) -> str | None:
    """The Plateau where a change to `eid` lands. An eliminated element is gone in the Plateau after the last one
    holding it; any other lands in the first Plateau holding it other than the baseline, which holds the element
    before the change (an enhanced element sits in both)."""
    holding = [p for p in sequence if eid in holds[p]]
    if model.elements[eid].get("gap") == "eliminated":
        after = sequence.index(holding[-1]) + 1 if holding else len(sequence)
        return sequence[after] if after < len(sequence) else None
    return next((p for p in holding if p != baseline), None)


def work_package_plateaus(model: Model, pack: RulePack, sequence: list[str]) -> dict[str, str | None]:
    """Each Work Package on the Plateau it completes towards: the latest Plateau its Deliverables realize, or else the
    latest Plateau where something its Deliverables realize arrives (`arrival_plateau`), so an element carried
    forward unchanged does not pull it earlier. Nothing is delivered towards the baseline."""
    holds = {p: set(targets(model, pack, p, ("aggregation", "composition"))) for p in sequence}
    baseline = baseline_plateau(model, pack, sequence, holds)
    rank = {p: i for i, p in enumerate(sequence)}
    placed = {}
    for wp in (e for e in model.elements if of_type(model, pack, e, "Work Package")):
        realized = {t for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)) for t in targets(model, pack, d, ("realization",))}
        direct = [p for p in realized if p in rank]
        candidates = direct or [a for a in (arrival_plateau(model, e, sequence, holds, baseline) for e in realized if e not in rank) if a]
        placed[wp] = max(candidates, key=rank.get) if candidates else None
    return placed


def delivered(model: Model, pack: RulePack) -> set[str]:
    """Elements a Work Package reaches: through a Deliverable that realizes them, or a Gap both are associated with."""
    reached = set()
    for wp in (e for e in model.elements if of_type(model, pack, e, "Work Package")):
        for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
            reached |= set(targets(model, pack, d, ("realization",)))
        for gap in targets(model, pack, wp, ("association",), "out", ("Gap",)) + targets(model, pack, wp, ("association",), "in", ("Gap",)):
            reached |= set(targets(model, pack, gap, ("association",), "out") + targets(model, pack, gap, ("association",), "in"))
    return reached


def render_roadmap(model: Model, pack: RulePack) -> str:
    sequence = plateau_sequence(model, pack)
    placed = work_package_plateaus(model, pack, sequence)
    lines = ["# Migration roadmap", "", GENERATED_NOTE.format(command="render"), "",
             "Plateaus in migration order (by `order` where set, then along `triggering`, then by name), each Work Package under the Plateau it completes towards: the latest one its Deliverables realize, or by which everything they realize has arrived (never the baseline, which holds what is there before the change), in the order `triggering` sets among them.", ""]
    lines += ["## Plateaus", ""]
    if not sequence:
        lines += ["No Plateau in the model yet.", ""]
    else:
        lines += ["| # | Plateau | Holds | Next |", "|---|---|---|---|"]
        for i, p in enumerate(sequence, 1):
            held = targets(model, pack, p, ("aggregation", "composition"))
            following = targets(model, pack, p, ("triggering",), kinds=("Plateau",))
            lines.append(f"| {i} | {cell_text(name(model, p))} `{p}` | {len(held)} element{'' if len(held) == 1 else 's'} | {names_of(model, following)} |")
        lines.append("")
    by_trigger = {w: i for i, w in enumerate(triggering_order(model, list(placed)))}
    rows = sorted(placed, key=lambda w: (sequence.index(placed[w]) if placed[w] else len(sequence), by_trigger[w]))
    lines += ["## Work packages", ""]
    if not rows:
        lines += ["No Work Package in the model yet.", ""]
    for plateau in list(dict.fromkeys(placed[w] for w in rows)):
        lines += [f"### {'Towards ' + name(model, plateau) + ' `' + plateau + '`' if plateau else 'Not placed on a Plateau'}", "",
                  "| Work package | Carried out by | Deliverables | Realizes | Triggered by | Triggers |", "|---|---|---|---|---|---|"]
        for wp in (w for w in rows if placed[w] == plateau):
            deliverables = targets(model, pack, wp, ("realization",), kinds=("Deliverable",))
            realized = list(dict.fromkeys(t for d in deliverables for t in targets(model, pack, d, ("realization",))))
            lines.append("| " + " | ".join([
                f"{cell_text(name(model, wp))} `{wp}`",
                names_of(model, targets(model, pack, wp, ("assignment",), "in")),
                names_of(model, deliverables),
                names_of(model, realized),
                names_of(model, targets(model, pack, wp, ("triggering",), "in")),
                names_of(model, targets(model, pack, wp, ("triggering",), "out")),
            ]) + " |")
        lines.append("")
    events = sorted((e for e in model.elements if of_type(model, pack, e, "Implementation Event")), key=lambda e: (name(model, e), e))
    if events:
        lines += ["## Implementation events", "", "| Event | Triggered by | Triggers |", "|---|---|---|"]
        lines += [f"| {cell_text(name(model, e))} `{e}` | {names_of(model, targets(model, pack, e, ('triggering',), 'in'))} | {names_of(model, targets(model, pack, e, ('triggering',), 'out'))} |" for e in events]
        lines.append("")
    reached, gap_types = delivered(model, pack), set(pack.gap_types())
    missing = sorted((e for e, el in model.elements.items() if el.get("gap") in ("new", "enhanced") and el["type"] in gap_types and e not in reached), key=lambda e: (name(model, e), e))
    lines += ["## Not on the roadmap yet", ""]
    lines += [f"- **{model.elements[e]['gap']}** {model.elements[e]['type']} {name(model, e)} `{e}`" for e in missing] or ["Every new or enhanced element is reached by a Work Package."]
    return "\n".join(lines) + "\n"


def render_gaps(model: Model, pack: RulePack) -> str:
    sequence = plateau_sequence(model, pack)
    rank = {p: i for i, p in enumerate(sequence)}
    lines = ["# Gaps", "", GENERATED_NOTE.format(command="render"), "",
             "Each Gap between two Plateaus (in migration order), the elements it concerns and the Work Packages that close it: those associated with the Gap, or whose Deliverables realize an element it concerns.", ""]
    gaps = []
    for g in (e for e in model.elements if of_type(model, pack, e, "Gap")):
        linked = targets(model, pack, g, ("association",), "out") + targets(model, pack, g, ("association",), "in")
        plateaus = sorted((e for e in linked if e in rank), key=rank.get)
        gaps.append((g, plateaus, [e for e in linked if e not in rank and not of_type(model, pack, e, "Work Package")], [e for e in linked if of_type(model, pack, e, "Work Package")]))
    gaps.sort(key=lambda x: (rank.get(x[1][0], len(rank)) if x[1] else len(rank), name(model, x[0]), x[0]))
    if not gaps:
        return "\n".join(lines + ["No Gap in the model yet."]) + "\n"
    lines += ["| Gap | From | To | Concerns | Closed by |", "|---|---|---|---|---|"]
    for g, plateaus, concerns, wps in gaps:
        closing = list(wps)
        for wp in (e for e in model.elements if of_type(model, pack, e, "Work Package")):
            realized = {t for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)) for t in targets(model, pack, d, ("realization",))}
            if realized & set(concerns) and wp not in closing:
                closing.append(wp)
        start = names_of(model, plateaus[:1]) if plateaus else ""
        end = names_of(model, plateaus[1:]) if len(plateaus) > 1 else ""
        concern_text = names_of(model, concerns)
        if model.elements[g].get("description"):
            concern_text = cell_text(model.elements[g]["description"]) + (f" ({concern_text})" if concern_text else "")
        lines.append(f"| {cell_text(name(model, g))} `{g}` | {start} | {end} | {concern_text} | {names_of(model, sorted(closing, key=lambda w: (name(model, w), w)))} |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- operating model (baseline vs target)

# The nine dimensions of the operating-model comparison: five of the operating model itself and four enablers, each
# (key, title, short label, group, the ArchiMate® element types it covers). The types never overlap, so an element sits
# in one dimension only. Read from the model alone: an element's `gap` places it in the baseline (unchanged, enhanced,
# eliminated), the target (unchanged, enhanced, new) or both; one with no `gap` is in both, marked not assessed.
# Channels also hold any other architecture element tagged with an optional `channel` or `channels` (top level or
# under `attributes`) whose type no dimension covers; nothing new is required of a model.
OPERATING_MODEL_DIMENSIONS = (
    ("capabilities", "Capabilities and maturity uplift", "Capabilities", "operating model", ("Capability",)),
    ("value-streams-and-services", "Value streams and business services", "Value streams and services", "operating model", ("Value Stream", "Business Service")),
    ("processes", "Processes and functions", "Processes and functions", "operating model", ("Business Process", "Business Function")),
    ("channels", "Channels", "Channels", "operating model", ("Business Interface", "Application Interface")),
    ("locations", "Locations and trust zones", "Locations and trust zones", "operating model", ("Location",)),
    ("enabler-organization", "Enabler: organization and people", "Organization and people", "enablers", ("Business Actor", "Business Role")),
    ("enabler-technology", "Enabler: technology, applications and platforms", "Technology and platforms", "enablers",
     ("Application Component", "Application Service", "Node", "Device", "System Software", "Technology Service", "Communication Network", "Path")),
    ("enabler-data", "Enabler: data", "Data", "enablers", ("Data Object", "Business Object")),
    ("enabler-governance", "Enabler: governance", "Governance", "enablers", ("Principle", "Constraint")),
)
OPERATING_MODEL_GROUPS = (("operating model", "Operating model"), ("enablers", "Enablers"))
OPERATING_MODEL_CHANGES = ("new", "enhanced", "eliminated", "unchanged", "not assessed")
IN_BASELINE = (None, "unchanged", "enhanced", "eliminated")
IN_TARGET = (None, "unchanged", "enhanced", "new")
CHANNEL_KEYS = ("channel", "channels")
ZONE_ATTRIBUTES = ("trust_zone", "zone")


def has_assessed_gaps(model: Model, pack: RulePack) -> bool:
    """Whether any architecture element (not an implementation and migration one) carries a `gap`: only then do the
    baseline and target operating models differ, and operating-model.md and the pack section get written."""
    return any(el.get("gap") and archimate_type(el, pack) not in IMPLEMENTATION_TYPES for el in model.elements.values())


def maturity_text(value) -> str:
    return f"maturity {attribute_value(value)}"


def channel_tags(el: dict) -> list[str]:
    """The channels an element names, from an optional `channel` (text) or `channels` (a list of text), at the top
    level or under `attributes`, in the order written; anything else is ignored."""
    found = []
    for source in (el, attributes_of(el)):
        for key in CHANNEL_KEYS:
            value = source.get(key)
            for item in ([value] if isinstance(value, str) else value if isinstance(value, list) else []):
                if isinstance(item, str) and item.strip() and item.strip() not in found:
                    found.append(item.strip())
    return found


def trust_zone_of(el: dict):
    values = attributes_of(el)
    zone = next((values[k] for k in ZONE_ATTRIBUTES if k in values), None)
    return attribute_value(zone) if zone is not None else None


def operating_model(model: Model, pack: RulePack) -> list[dict]:
    """The baseline and target operating models, dimension by dimension: for each, its key, title, short label and
    group (operating model or enablers), its rows (one per element: id, name, type, baseline and target state, change,
    detail) and counts; a dimension the model holds nothing for has no rows and zero counts. Everything comes from the
    model: `gap`, `gap_note`, `baseline_maturity` and `target_maturity`, `trust_zone` or `zone`, optional `channel` or
    `channels` tags, value stream composition, `owns` links and the relationships between elements."""
    owned, stream_parent = owners(model, pack), value_stream_parents(model, pack)
    kind = {e: archimate_type(el, pack) for e, el in model.elements.items()}
    owns = defaultdict(list)
    for cap, units in owned.items():
        for unit in units:
            owns[unit].append(cap)
    neighbours = defaultdict(set)  # element -> (relationship type, other end) either direction
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        if s in model.elements and t in model.elements and s != t:
            neighbours[s].add((rel.get("type"), t, "out"))
            neighbours[t].add((rel.get("type"), s, "in"))
    near = lambda eid, kinds, types=None, direction=None: sorted({o for typ, o, d in neighbours[eid] if kind[o] in kinds and (types is None or typ in types) and (direction is None or d == direction)},
                                                               key=lambda o: (name(model, o), o))
    names = lambda ids: ", ".join(name(model, i) for i in ids)
    covered = {k for *_, kinds in OPERATING_MODEL_DIMENSIONS for k in kinds}
    placed_kinds = covered | IMPLEMENTATION_TYPES
    tagged_channels = [e for e, el in model.elements.items() if kind[e] not in placed_kinds and el.get("_layer") != "motivation" and channel_tags(el)]
    actors = ("Business Actor", "Business Role")
    dimensions = []
    for key, title, short, group, kinds in OPERATING_MODEL_DIMENSIONS:
        members = [e for e in model.elements if kind[e] in kinds] + (tagged_channels if key == "channels" else [])
        rank = lambda e: kinds.index(kind[e]) if kind[e] in kinds else len(kinds)
        ids = sorted(members, key=lambda e: (rank(e), name(model, e), e))
        rows, counts = [], {"baseline": 0, "target": 0, **{c: 0 for c in OPERATING_MODEL_CHANGES}}
        for eid in ids:
            el, gap = model.elements[eid], model.elements[eid].get("gap")
            values = attributes_of(el)
            present = "present" if gap else "present (not assessed)"
            baseline = present if gap in IN_BASELINE else "—"
            target = present if gap in IN_TARGET else ("retired" if gap == "eliminated" else "—")
            detail = []
            if key == "capabilities":
                if "baseline_maturity" in values and baseline != "—":
                    baseline = maturity_text(values["baseline_maturity"])
                if "target_maturity" in values and target not in ("—", "retired"):
                    target = maturity_text(values["target_maturity"])
                elif "baseline_maturity" in values and gap in (None, "unchanged"):
                    target = maturity_text(values["baseline_maturity"])
                low, high = values.get("baseline_maturity"), values.get("target_maturity")
                if isinstance(low, (int, float)) and isinstance(high, (int, float)) and not isinstance(low, bool) and not isinstance(high, bool) and gap != "eliminated":
                    detail.append(f"uplift {high - low:+g}")
                if owned.get(eid):
                    detail.append("owner: " + ", ".join(name(model, o) for o in owned[eid]))
                else:
                    detail.append("no owner")
            elif key == "value-streams-and-services" and eid in stream_parent:
                detail.append(f"stage of {name(model, stream_parent[eid])}" + (f" (order {el['order']})" if isinstance(el.get("order"), int) else ""))
            elif key == "processes":
                if near(eid, ("Capability",)):
                    detail.append("capabilities: " + names(near(eid, ("Capability",))))
                if near(eid, actors, ("assignment",), "in"):
                    detail.append("performed by: " + names(near(eid, actors, ("assignment",), "in")))
            elif key == "channels":
                providers = near(eid, ("Application Component",) + actors, ("composition", "aggregation", "assignment"))
                if providers and kind[eid] in kinds:
                    detail.append("interface of: " + names(providers))
            elif key == "locations":
                located = [o for o in near(eid, covered) if kind[o] != "Location"]
                if located:
                    detail.append("located here: " + names(located))
            elif key == "enabler-organization" and owns.get(eid):
                detail.append("owns: " + ", ".join(sorted(name(model, c) for c in owns[eid])))
            if channel_tags(el):
                detail.append("channels: " + ", ".join(channel_tags(el)))
            if trust_zone_of(el):
                detail.append(f"trust zone: {trust_zone_of(el)}")
            if isinstance(values.get("owner"), str):
                detail.append(f"owner: {values['owner']}")
            if el.get("gap_note"):
                detail.append(el["gap_note"])
            change = gap or "not assessed"
            counts[change] += 1
            counts["baseline"] += gap in IN_BASELINE
            counts["target"] += gap in IN_TARGET
            rows.append({"id": eid, "name": name(model, eid), "type": el["type"], "baseline": baseline, "target": target, "change": change, "detail": "; ".join(detail)})
        entry = {"key": key, "title": title, "short": short, "group": group, "types": list(kinds), "rows": rows, "counts": counts}
        if key == "capabilities":
            caps = {r["id"]: r for r in rows}
            entry["unowned"] = {"baseline": sorted(c for c in caps if model.elements[c].get("gap") in IN_BASELINE and not owned.get(c)),
                                "target": sorted(c for c in caps if model.elements[c].get("gap") in IN_TARGET and not owned.get(c))}
        dimensions.append(entry)
    in_rows = [r["id"] for d in dimensions for r in d["rows"]]
    by_key = {d["key"]: d for d in dimensions}
    for key, field, read in (("locations", "trust_zones", lambda el: [trust_zone_of(el)] if trust_zone_of(el) else []), ("channels", "channels", channel_tags)):
        by_key[key][field] = {side: sorted({v for e in in_rows if model.elements[e].get("gap") in states for v in read(model.elements[e])})
                              for side, states in (("baseline", IN_BASELINE), ("target", IN_TARGET))}
    return dimensions


# ---------------------------------------------------------------- operating model: four-tier interaction graph

# The four tiers of the operational interaction model, read top to bottom: (key, title, short label, the ArchiMate®
# element types it holds). Tier 1 also holds external-facing touchpoints (a Stakeholder, Business Actor or Business
# Role, not an Organization Unit, with an interaction relationship to a channel or a Tier 2 element) and any element
# tagged with an optional `channel` or `channels` whose type no tier covers. A value stream with stages is shown by
# its stages. Nothing new is required of a model: every tier and edge is read from elements and relationships.
INTERACTION_TIERS = (
    ("channels", "Tier 1 — Channels and touchpoints", "Channels", ("Business Interface", "Application Interface")),
    ("processes", "Tier 2 — Value streams and core processes", "Value streams and processes", ("Value Stream", "Business Process", "Business Function", "Business Service")),
    ("capabilities", "Tier 3 — Business capabilities", "Capabilities", ("Capability",)),
    ("enablers", "Tier 4 — Enablers: platforms, core applications and shared data", "Enablers",
     ("Application Component", "Application Service", "Data Object", "Business Object", "Technology Service", "Node", "System Software")),
)
TOUCHPOINT_KINDS = ("Stakeholder", "Business Actor", "Business Role")
INTERACTION_TYPES = ("flow", "triggering", "serving", "realization", "access", "association")  # drawn as edges, in this order of precedence
STRUCTURE_TYPES = ("assignment", "composition", "aggregation")  # an interface's provider or the service it offers; a hop of a collapsed path
# Elements no tier draws that a two-step path may pass through, collapsed into one edge "via" them: behaviour and
# deployment detail behind an enabler. People, motivation, locations and implementation elements never bridge.
BRIDGE_KINDS = {"Application Function", "Application Process", "Application Interaction", "Application Event", "Technology Function",
                "Technology Process", "Technology Interaction", "Technology Event", "Technology Interface", "Artifact", "Device",
                "Business Event", "Business Interaction", "Contract", "Representation", "Product"}
# Cross-tier edges point towards the work being done: channels into processes, capabilities into the processes and
# stages they enable, enablers into capabilities, processes and channels. An edge runs from the higher rank to the lower.
TIER_FLOW_RANK = {"enablers": 3, "channels": 2, "capabilities": 1, "processes": 0}
CHANGE_WORD = {"new": "new", "enhanced": "enhanced", "eliminated": "retiring"}


def operating_interactions(model: Model, pack: RulePack, cap: int | None = None) -> dict:
    """The operating model as four tiers of interacting elements, and the directed edges between them, read from the
    model's serving, triggering, flow, realization, access and association relationships (and an interface's
    assignment, composition or aggregation). A two-step path through an element no tier draws collapses into one
    edge, `via` that element. With `cap`, a tier holding more than `cap` elements first rolls sub-capabilities up into
    their top-level capability (value stream stages into their value stream), then keeps the `cap - 1` elements with a
    roadmap delta or cross-tier edges first; the rest are omitted, and paths through them collapse as above."""
    kind = {e: archimate_type(el, pack) for e, el in model.elements.items()}
    stream_parent, cap_parent = value_stream_parents(model, pack), capability_parents(model, pack)
    tier_kinds = {k: key for key, _, _, kinds in INTERACTION_TIERS for k in kinds}
    rels = [r for r in model.relationships if r.get("source") in model.elements and r.get("target") in model.elements and r.get("source") != r.get("target")
            and kind[r["source"]] not in IMPLEMENTATION_TYPES and kind[r["target"]] not in IMPLEMENTATION_TYPES]
    staged = set(stream_parent.values())
    tier = {e: tier_kinds[kind[e]] for e in model.elements if kind[e] in tier_kinds and e not in staged}
    for e, el in model.elements.items():
        if kind[e] not in tier_kinds and kind[e] not in IMPLEMENTATION_TYPES and kind[e] not in TOUCHPOINT_KINDS and el.get("_layer") != "motivation" and channel_tags(el):
            tier[e] = "channels"
    for rel in rels:
        if rel.get("type") not in INTERACTION_TYPES:
            continue
        for near, far in ((rel["source"], rel["target"]), (rel["target"], rel["source"])):
            if kind[near] in TOUCHPOINT_KINDS and model.elements[near].get("type") != "Organization Unit" and tier.get(far) in ("channels", "processes") and kind[far] not in TOUCHPOINT_KINDS:
                tier[near] = "channels"

    def top(e, parents):
        trail = {e}
        while e in parents and parents[e] not in trail:
            e = parents[e]
            trail.add(e)
        return e

    alias, rolled = {}, set()  # rolled-up element -> the element drawn for it
    if cap:
        for key, parents, kinds in (("capabilities", cap_parent, ("Capability",)), ("processes", stream_parent, ("Value Stream",))):
            members = [e for e, t in tier.items() if t == key]
            if len(members) > cap and any(e in parents for e in members):
                rolled.add(key)
                for e in members:
                    if e in parents:
                        alias[e] = top(e, parents)
                for e in set(alias.values()):
                    if kind[e] in kinds:
                        tier[e] = key
                for e in alias:
                    tier.pop(e, None)
    end = lambda e: alias.get(e, e)

    def edges_for(drawn: set) -> list[dict]:
        found, out = {}, defaultdict(list)

        def orient(s, t):
            if tier[s] != tier[t] and TIER_FLOW_RANK[tier[s]] < TIER_FLOW_RANK[tier[t]]:
                return t, s
            return s, t

        for rel in rels:
            typ = rel.get("type")
            if typ in INTERACTION_TYPES + STRUCTURE_TYPES:
                out[rel["source"]].append((typ, rel["target"]))
            s, t = end(rel["source"]), end(rel["target"])
            if s == t or s not in drawn or t not in drawn:
                continue
            if typ in INTERACTION_TYPES or (typ in STRUCTURE_TYPES and "channels" in (tier[s], tier[t]) and tier[s] != tier[t]):
                s, t = orient(s, t)
                edge = found.setdefault((s, t), {"source": s, "target": t, "types": [], "via": [], "derived": False})
                if typ not in edge["types"]:
                    edge["types"].append(typ)
                edge["via"] += [v for v in (rel["source"], rel["target"]) if v in alias and v not in edge["via"]]
        linked = {frozenset((e["source"], e["target"])) for e in found.values()}
        # an omitted tier element (capped out) or a bridge kind; a rolled-up element is drawn as its parent instead
        bridges = {e for e in model.elements if e not in drawn and e not in alias and (kind[e] in BRIDGE_KINDS or e in tier)}
        for a in sorted(model.elements):
            for r1, m in out[a]:
                if m not in bridges:
                    continue
                for r2, b in out[m]:
                    s, t = end(a), end(b)
                    if s == t or s not in drawn or t not in drawn or frozenset((s, t)) in linked or not ({r1, r2} & set(INTERACTION_TYPES)):
                        continue
                    s, t = orient(s, t)
                    edge = found.setdefault((s, t), {"source": s, "target": t, "types": [], "via": [], "derived": True})
                    typ = r2 if r2 in INTERACTION_TYPES else r1
                    if typ not in edge["types"]:
                        edge["types"].append(typ)
                    if m not in edge["via"]:
                        edge["via"].append(m)
        # Channel reach: a channel offering a service that serves a Tier 2 element reaches that element, even when the
        # service is drawn, so the diagram shows channels feeding processes and not only the services between them.
        for c in sorted(e for e in drawn if tier[e] == "channels"):
            for r1, m in out[c]:
                if kind[m] in TOUCHPOINT_KINDS or end(m) == c:
                    continue
                for r2, b in out[m]:
                    p = end(b)
                    if p in drawn and tier[p] == "processes" and r2 in INTERACTION_TYPES and frozenset((c, p)) not in linked:
                        edge = found.setdefault((c, p), {"source": c, "target": p, "types": [], "via": [], "derived": True})
                        if r2 not in edge["types"]:
                            edge["types"].append(r2)
                        if m not in edge["via"]:
                            edge["via"].append(m)
        # a channel's assignment to the service it offers is shown by the reach edge through that service instead
        reach_via = {(e["source"], v) for e in found.values() if e["derived"] and tier[e["source"]] == "channels" for v in e["via"]}
        for k in [k for k, e in found.items() if not e["derived"] and set(e["types"]) <= set(STRUCTURE_TYPES)
                  and ((k[0], k[1]) in reach_via or (k[1], k[0]) in reach_via)]:
            del found[k]
        edges = []
        for edge in found.values():
            edge["types"].sort(key=(INTERACTION_TYPES + STRUCTURE_TYPES).index)
            edge["type"] = edge["types"][0]
            edge["cross"] = tier[edge["source"]] != tier[edge["target"]]
            edges.append(edge)
        return sorted(edges, key=lambda e: ([k for k, *_ in INTERACTION_TIERS].index(tier[e["source"]]), name(model, e["source"]), name(model, e["target"]), e["source"], e["target"]))

    candidates = set(tier)
    first = edges_for(candidates)
    cross, degree = Counter(), Counter()
    for e in first:
        for n in (e["source"], e["target"]):
            degree[n] += 1
            cross[n] += e["cross"]
    stage_rank = lambda e: (0, name(model, stream_parent[e]), model.elements[e]["order"] if isinstance(model.elements[e].get("order"), int) else 10**6) if e in stream_parent else (1, "", 0)
    tiers, drawn = [], set()
    for key, title, short, kinds in INTERACTION_TIERS:
        members = [e for e, t in tier.items() if t == key]
        type_rank = lambda e: kinds.index(kind[e]) if kind[e] in kinds else len(kinds)
        members.sort(key=lambda e: (stage_rank(e), type_rank(e), name(model, e), e))
        shown, omitted = members, []
        if cap and len(members) > cap:
            delta = lambda e: model.elements[e].get("gap") in CHANGE_WORD
            ranked = sorted(members, key=lambda e: (-(2 * delta(e) + bool(cross[e])), -cross[e], -degree[e], name(model, e), e))
            keep = set(ranked[:cap - 1])
            shown, omitted = [e for e in members if e in keep], [e for e in members if e not in keep]
        drawn |= set(shown)
        elements = len(members) + sum(p in members for p in alias.values())  # before any roll-up
        tiers.append({"key": key, "title": title, "short": short, "types": list(kinds), "ids": shown, "omitted": omitted, "elements": elements, "rolled_up": key in rolled})
    edges = edges_for(drawn) if drawn != candidates else first
    rolled_into = defaultdict(list)
    for child, parent in alias.items():
        rolled_into[parent].append(child)
    for t in tiers:
        nodes = []
        for e in t["ids"]:
            el, gap = model.elements[e], model.elements[e].get("gap")
            detail = []
            if e in stream_parent:
                detail.append(f"stage of {name(model, stream_parent[e])}")
            children = sorted(rolled_into.get(e, []), key=lambda c: (name(model, c), c))
            if children:
                moved = Counter(model.elements[c].get("gap") for c in children if model.elements[c].get("gap") in CHANGE_WORD)
                detail.append(f"rolls up {len(children)}" + (": " + ", ".join(f"{moved[g]} {CHANGE_WORD[g]}" for g in CHANGE_WORD if moved[g]) if moved else ""))
            if t["key"] == "channels" and kind[e] not in ("Business Interface", "Application Interface") and channel_tags(el):
                detail.append("channels: " + ", ".join(channel_tags(el)))
            nodes.append({"id": e, "name": name(model, e), "type": el.get("type", kind[e]), "kind": kind[e], "tier": t["key"], "change": gap or "not assessed",
                          "detail": "; ".join(detail), "members": children})
        t["nodes"] = nodes
        del t["ids"]
    return {"tiers": tiers, "edges": edges, "capped": bool(cap), "tier_of": {e: tier[e] for e in drawn}, "alias": alias}


def change_suffix(model: Model, eid: str) -> str:
    word = CHANGE_WORD.get(model.elements[eid].get("gap"))
    return f" ({word})" if word else ""


def interaction_matrix(model: Model, graph: dict) -> list[dict]:
    """One row per Tier 2 element: the channels that reach it, the capabilities it is linked to, and the enablers
    linked to it or to those capabilities, all read from the edges of `graph` (`operating_interactions`)."""
    tier_of = graph["tier_of"]
    near = defaultdict(set)
    for e in graph["edges"]:
        near[e["source"]].add(e["target"])
        near[e["target"]].add(e["source"])
    by_name = lambda ids: sorted(ids, key=lambda i: (name(model, i), i))
    rows = []
    processes = next(t for t in graph["tiers"] if t["key"] == "processes")["nodes"]
    for node in processes:
        p = node["id"]
        caps = {n for n in near[p] if tier_of.get(n) == "capabilities"}
        rows.append({"id": p, "channels": by_name(n for n in near[p] if tier_of.get(n) == "channels"), "capabilities": by_name(caps),
                     "enablers": by_name({n for x in caps | {p} for n in near[x] if tier_of.get(n) == "enablers"})})
    return rows


def render_interactions(model: Model, pack: RulePack) -> list[str]:
    """The End-to-end interaction matrix section of operating-model.md: the whole four-tier graph, never capped."""
    graph = operating_interactions(model, pack)
    if not any(t["nodes"] for t in graph["tiers"]):
        return []
    label = lambda e: f"{cell_text(name(model, e))}{change_suffix(model, e)}"
    labels = lambda ids: "; ".join(label(e) for e in ids) or "—"
    lines = ["", "## End-to-end interaction matrix", "",
             "How the operating model interacts, channel to process to capability to enabler: the four tiers of the operating model transition diagram, "
             "read from the model's serving, triggering, flow, realization, access and association relationships. A two-step path through an element "
             "no tier shows (an application function, an artifact, a device) counts as one link, named under Via. "
             "Changes from baseline to target are marked (new), (enhanced) or (retiring).", "",
             "| Tier | Elements | New | Enhanced | Retiring |", "|---|---|---|---|---|"]
    for t in graph["tiers"]:
        moved = Counter(n["change"] for n in t["nodes"])
        lines.append(f"| {t['title']} | {len(t['nodes'])} | {moved['new']} | {moved['enhanced']} | {moved['eliminated']} |")
    rows = interaction_matrix(model, graph)
    if rows:
        lines += ["", "| Channel (Tier 1) | Value stream or process (Tier 2) | Capability (Tier 3) | Enabler (Tier 4) |", "|---|---|---|---|"]
        lines += [f"| {labels(r['channels'])} | {label(r['id'])} `{r['id']}` | {labels(r['capabilities'])} | {labels(r['enablers'])} |" for r in rows]
    near = defaultdict(set)
    for e in graph["edges"]:
        near[e["source"]].add(e["target"])
        near[e["target"]].add(e["source"])
    reached, queue = {r["id"] for r in rows}, deque(r["id"] for r in rows)  # anything connected, however indirectly, to Tier 2
    while queue:
        for n in near[queue.popleft()] - reached:
            reached.add(n)
            queue.append(n)
    loose = [n["id"] for t in graph["tiers"] if t["key"] != "processes" for n in t["nodes"] if n["id"] not in reached]
    if loose:
        lines += ["", "Not connected to any value stream or process yet: " + ", ".join(label(e) for e in loose) + "."]
    tier_title = {t["key"]: t["title"].split(" — ")[0] for t in graph["tiers"]}
    if graph["edges"]:
        lines += ["", "### Interactions", "", "| From | To | Relationship | Via |", "|---|---|---|---|"]
        for e in graph["edges"]:
            s, t = e["source"], e["target"]
            lines.append(f"| {label(s)} ({tier_title[graph['tier_of'][s]]}) | {label(t)} ({tier_title[graph['tier_of'][t]]}) | "
                         f"{', '.join(e['types'])}{' (collapsed path)' if e['derived'] else ''} | {', '.join(cell_text(name(model, v)) for v in e['via']) or '—'} |")
    return lines


def dimension_types_text(d: dict) -> str:
    types = d["types"]
    return ", ".join(types[:-1]) + " or " + types[-1] if len(types) > 1 else types[0]


OPERATING_MODEL_DIAGRAM = "operating-model-transition"  # aea_diagrams' picture of this view, embedded when render writes it


def operating_model_notes(d: dict) -> list[str]:
    """The sentences under a dimension's table: unowned capabilities, trust zones and named channels, baseline and target."""
    notes = []
    if "unowned" in d and d["rows"]:
        notes.append(f"Capabilities with no owner: {len(d['unowned']['baseline'])} in the baseline, {len(d['unowned']['target'])} in the target.")
    for field, label in (("trust_zones", "Trust zones"), ("channels", "Channels named")):
        if field in d and (d[field]["baseline"] or d[field]["target"]):
            notes.append(f"{label}: baseline {', '.join(d[field]['baseline']) or 'none'}; target {', '.join(d[field]['target']) or 'none'}.")
    return notes


def render_operating_model(model: Model, pack: RulePack, diagram: bool = False) -> str:
    """operating-model.md; with `diagram`, the operating model transition picture (views/diagrams/, written by the
    same render) goes at the top, before the Summary table."""
    dimensions = operating_model(model, pack)
    groups = dict(OPERATING_MODEL_GROUPS)
    lines = ["# Baseline and target operating model", "", GENERATED_NOTE.format(command="render"), "",
             "The baseline operating model (elements whose `gap` is unchanged, enhanced or eliminated) against the target (unchanged, enhanced or new), "
             "across nine dimensions: capabilities, value streams and services, processes, channels and locations, then the enablers "
             "(organization and people, technology and platforms, data, governance). Elements with no `gap` are in both, marked not assessed. "
             "Maturity, trust zones, channels and ownership come from the model's `baseline_maturity` and `target_maturity`, `trust_zone` or `zone`, "
             "optional `channel` or `channels` tags and `owns` links; nothing is inferred.", ""]
    if diagram:
        lines += [f"![Operating model transition](diagrams/{OPERATING_MODEL_DIAGRAM}.svg)", "",
                  f"_The four tiers of the operating model (channels, value streams and processes, capabilities, enablers), how they interact, "
                  f"and what is new, enhanced or retiring. [Mermaid source](diagrams/{OPERATING_MODEL_DIAGRAM}.mmd); all diagrams in [diagrams.md](diagrams.md)._", ""]
    lines += ["## Summary", "", "| Dimension | Group | Baseline | Target | New | Enhanced | Retired | Unchanged | Not assessed |", "|---|---|---|---|---|---|---|---|---|"]
    for d in dimensions:
        c = d["counts"]
        lines.append(f"| {d['title']} | {groups[d['group']]} | {c['baseline']} | {c['target']} | {c['new']} | {c['enhanced']} | {c['eliminated']} | {c['unchanged']} | {c['not assessed']} |")
    empty = [d["short"] for d in dimensions if not d["rows"]]
    if empty:
        lines += ["", f"Not modelled yet: {', '.join(empty)}."]
    lines += render_interactions(model, pack)
    for i, d in enumerate(dimensions, 1):
        lines += ["", f"## {i}. {d['title']}", ""]
        if not d["rows"]:
            lines.append(f"No {dimension_types_text(d)} modelled yet" + (", and no other element is tagged with a `channel` or `channels`." if d["key"] == "channels" else "."))
        else:
            lines += ["| Element | Type | Baseline | Target | Change | Detail |", "|---|---|---|---|---|---|"]
            lines += [f"| {cell_text(r['name'])} `{r['id']}` | {r['type']} | {r['baseline']} | {r['target']} | {r['change']} | {cell_text(r['detail'])} |" for r in d["rows"]]
        notes = operating_model_notes(d)
        if notes:
            lines += [""] + notes
    return "\n".join(lines) + "\n"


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
CLASSIFICATION_KEYS = ("classification", "data_classification", "sensitivity")
YES_WORDS = {"true", "yes", "y", "on", "required", "enforced", "enabled", "approved", "passed", "pass", "done", "complete", "completed", "reviewed", "signed off"}
NO_WORDS = {"false", "no", "n", "off", "none", "plaintext", "plain text", "unencrypted", "disabled", "pending", "open", "not reviewed", "failed", "fail", "rejected", "tbd"}
SENSITIVE_WORDS = ("confidential", "restricted", "secret", "sensitive", "pii", "personal", "pci", "cardholder", "special category")
CROSSING_RISKS = ("high", "medium", "low")
INFRA_TYPES = ("Node", "Device", "System Software")


def is_application(model: Model, pack: RulePack, eid: str) -> bool:
    return archimate_type(model.elements[eid], pack) == "Application Component"


def stated_value(el: dict, keys: tuple):
    """The first of `keys` on the element itself or under its `attributes`, as stripped lower-case text."""
    values = attributes_of(el)
    for key in keys:
        for source in (el, values):
            value = source.get(key)
            if value not in (None, "", [], {}):
                return attribute_value(value).strip().lower()
    return None


def retiring_signal(el: dict) -> str | None:
    if el.get("gap") == "eliminated":
        return "`gap: eliminated`"
    word = stated_value(el, LIFECYCLE_KEYS)
    return f"lifecycle {word!r}" if word in RETIRING_WORDS else None


def application_successors(model: Model, pack: RulePack, apps: list[str]) -> tuple[dict, dict]:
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
        if s in app_set and t in model.elements and rel.get("type") == "realization" and archimate_type(model.elements[t], pack) not in IMPLEMENTATION_TYPES \
                and model.elements[t].get("_layer") != "motivation":
            realizes[s].add(t)
    for a in apps:
        for b in apps:
            if a != b and b not in retiring and model.elements[b].get("gap") in ("new", "enhanced") and realizes[a] & realizes[b]:
                by_overlap[a].add(b)
    return by_label, by_overlap


def number_or_none(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def time_disposition(model: Model, pack: RulePack) -> list[dict]:
    """Each application (ArchiMate® Application Component, logical or physical) with its TIME disposition, the rule
    that decided it (TIME_RULES) and why: id, name, type, gap, disposition, rule, basis, successors, capabilities it
    realizes, owners and, when stated, an override that was not recognized. Deterministic: rules apply in order."""
    apps = sorted((e for e in model.elements if is_application(model, pack, e)), key=lambda e: (name(model, e), e))
    by_label, by_overlap = application_successors(model, pack, apps)
    owned = owners(model, pack)
    rows = []
    for eid in apps:
        el = model.elements[eid]
        values = attributes_of(el)
        override = stated_value(el, (TIME_OVERRIDE_KEY,))
        retiring = retiring_signal(el)
        successors = sorted(by_label[eid] | by_overlap[eid], key=lambda e: (name(model, e), e))
        low, high = number_or_none(values.get("baseline_maturity")), number_or_none(values.get("target_maturity"))
        note = None
        if override in TIME_OVERRIDE_WORDS:
            disposition, rule, basis = TIME_OVERRIDE_WORDS[override], "TIME-1", f"stated `time_disposition: {override}`"
        else:
            if override is not None:
                note = f"`time_disposition: {override}` is not tolerate, invest, migrate or eliminate; ignored"
            if retiring and successors:
                disposition, rule = "Migrate", "TIME-2"
                basis = f"{retiring}; succeeded by " + ", ".join(name(model, s) for s in successors)
            elif retiring:
                disposition, rule, basis = "Eliminate", "TIME-3", f"{retiring}; no successor in the model"
            elif by_label[eid]:
                disposition, rule = "Migrate", "TIME-4"
                basis = "replaced by " + ", ".join(name(model, s) for s in sorted(by_label[eid], key=lambda e: (name(model, e), e)))
            elif el.get("gap") in ("new", "enhanced"):
                disposition, rule, basis = "Invest", "TIME-5", f"`gap: {el['gap']}`"
            elif low is not None and high is not None and high > low:
                disposition, rule, basis = "Invest", "TIME-6", f"maturity {low:g} to {high:g}"
            else:
                disposition, rule = "Tolerate", "TIME-7"
                basis = "`gap: unchanged`" if el.get("gap") == "unchanged" else "gap not assessed"
        capabilities = sorted({t for rel in model.relationships if rel.get("source") == eid and rel.get("type") == "realization"
                               for t in [rel.get("target")] if t in model.elements and archimate_type(model.elements[t], pack) == "Capability"},
                              key=lambda e: (name(model, e), e))
        app_owners = [o for c in capabilities for o in owned.get(c, [])]
        app_owners += [rel["source"] for rel in model.relationships if rel.get("target") == eid and rel.get("label") == "owns" and rel.get("source") in model.elements]
        owner_names = list(dict.fromkeys(name(model, o) for o in app_owners))
        if isinstance(values.get("owner"), str) and values["owner"] not in owner_names:
            owner_names.append(values["owner"])
        rows.append({"id": eid, "name": name(model, eid), "type": el["type"], "gap": el.get("gap"), "disposition": disposition, "rule": rule,
                     "basis": basis, "successors": successors, "capabilities": capabilities, "owners": owner_names, "note": note})
    return rows


def time_counts(rows: list[dict]) -> dict:
    return {d: sum(1 for r in rows if r["disposition"] == d) for d in TIME_DISPOSITIONS}


def own_zone(el: dict):
    values = attributes_of(el)
    zone = next((values[k] for k in TRUST_ZONE_KEYS if k in values), None)
    return attribute_value(zone) if zone is not None else None


def element_zones(model: Model, pack: RulePack) -> dict[str, tuple[str, str]]:
    """Each element's trust zone and how it is known: stated (`trust_zone`, `zone`, `security_zone` or
    `network_zone`), from a linked Location, or carried along placement relationships from what hosts it: a Node,
    Device or System Software from the infrastructure that composes it, an Artifact or Technology Function from the
    infrastructure assigned to it, what infrastructure, an Artifact or a Technology Function realizes, an application
    from the application realizing it or, failing those, from a Technology Service serving it, and an application's
    interfaces, services, functions and data from the application. Where two zones reach one element, the first by
    name is taken and the other recorded. Nothing is guessed beyond these relationships."""
    kind = {e: archimate_type(el, pack) for e, el in model.elements.items()}
    zones: dict[str, tuple[str, str]] = {}
    for eid, el in model.elements.items():
        zone = own_zone(el)
        if zone:
            zones[eid] = (zone, "stated")
    for rel in model.relationships:  # a Location linked either way, as the deployment diagram reads it
        s, t = rel.get("source"), rel.get("target")
        if s in model.elements and t in model.elements:
            for near, far in ((s, t), (t, s)):
                if kind[far] == "Location" and near not in zones and kind[near] not in IMPLEMENTATION_TYPES and model.elements[near].get("_layer") != "motivation":
                    zones[near] = (name(model, far), f"located at {name(model, far)}")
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
                found[t].add((zones[s][0], name(model, s)))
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
    text = attribute_value(value).strip().lower()
    if text in NO_WORDS:
        return "no"
    return "yes" if text else "unknown"


def first_attribute(items: list[dict], keys: tuple):
    for item in items:
        values = attributes_of(item)
        for key in keys:
            if key in values:
                return values[key]
            if item.get(key) not in (None, "", [], {}):
                return item[key]
    return None


def sensitivity(items: list[dict]) -> str | None:
    value = first_attribute(items, CLASSIFICATION_KEYS)
    if value is not None and any(w in attribute_value(value).lower() for w in SENSITIVE_WORDS):
        return attribute_value(value)
    for item in items:
        values = attributes_of(item)
        for key in ("pci", "pii", "personal_data"):
            if values.get(key) is True:
                return key.upper() if key != "personal_data" else "personal data"
    return None


def trust_zone_crossings(model: Model, pack: RulePack) -> dict:
    """The interfaces, services and data flows that cross a trust-zone boundary: every `flow`, `triggering`, `serving`
    or `access` relationship whose two ends sit in different zones (element_zones). Each crossing carries its kind
    (interface, service, data flow, data access or trigger), whether it is encrypted and security reviewed (from the
    relationship's `attributes`: encrypted, encryption, tls, mtls...; security_review, reviewed, review_status...),
    whether it touches sensitive data (a classification such as confidential or PCI on either end or the link), whether
    either end changes (`gap` new, enhanced or eliminated), its flags and a risk: high when stated unencrypted, or when
    encryption is not stated, it is not reviewed and it is gap-affected or touches sensitive data; low when encrypted
    and reviewed; medium otherwise. Also the zones found, and the links with one zoned and one unzoned end among the
    application and technology layers (`unresolved`), which cannot be judged yet."""
    zones = element_zones(model, pack)
    kind = {e: archimate_type(el, pack) for e, el in model.elements.items()}
    crossings, unresolved, seen = [], [], set()
    for rel in model.relationships:
        s, t, typ = rel.get("source"), rel.get("target"), rel.get("type")
        if typ not in CROSSING_TYPES or s not in model.elements or t not in model.elements or s == t:
            continue
        if kind[s] in IMPLEMENTATION_TYPES or kind[t] in IMPLEMENTATION_TYPES or "motivation" in (model.elements[s].get("_layer"), model.elements[t].get("_layer")):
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
        encryption = word_state(first_attribute([rel], ENCRYPTION_KEYS))
        review = word_state(first_attribute([rel], REVIEW_KEYS))
        sensitive = sensitivity([rel, model.elements[s], model.elements[t]])
        changing = [e for e in (s, t) if model.elements[e].get("gap") in ("new", "enhanced", "eliminated")]
        flags = []
        if encryption == "no":
            flags.append("unencrypted")
        elif encryption == "unknown":
            flags.append("encryption not stated")
        if review == "no":
            flags.append("review not passed")
        elif review == "unknown":
            flags.append("not reviewed")
        if changing:
            flags.append("gap-affected")
        if sensitive:
            flags.append(f"sensitive data ({sensitive})")
        if encryption == "no" or (encryption == "unknown" and review != "yes" and (changing or sensitive)):
            risk = "high"
        elif encryption == "yes" and review == "yes":
            risk = "low"
        else:
            risk = "medium"
        crossings.append({"source": s, "target": t, "type": typ, "label": rel.get("label") or "", "access": rel.get("access") or "", "kind": what,
                          "source_zone": zs[0], "target_zone": zt[0], "source_basis": zs[1], "target_basis": zt[1], "encryption": encryption,
                          "review": review, "sensitive": sensitive, "gap_affected": changing, "flags": flags, "risk": risk})
    order = {r: i for i, r in enumerate(CROSSING_RISKS)}
    crossings.sort(key=lambda c: (order[c["risk"]], c["source_zone"], c["target_zone"], name(model, c["source"]), name(model, c["target"]), c["type"]))
    unresolved.sort(key=lambda u: (name(model, u["source"]), name(model, u["target"]), u["type"]))
    zone_names = sorted({z for z, _ in zones.values()})
    boundaries = sorted({tuple(sorted((c["source_zone"], c["target_zone"]))) for c in crossings})
    return {"zones": zone_names, "placed": zones, "crossings": crossings, "unresolved": unresolved, "boundaries": boundaries,
            "counts": {r: sum(1 for c in crossings if c["risk"] == r) for r in CROSSING_RISKS}}


def has_applications(model: Model, pack: RulePack) -> bool:
    return any(is_application(model, pack, e) for e in model.elements)


def time_rules_markdown() -> list[str]:
    lines = ["| Rule | Disposition | Applies when |", "|---|---|---|"]
    return lines + [f"| {code} | {disp} | {cell_text(text)} |" for code, disp, text in TIME_RULES]


def render_portfolio_time(model: Model, pack: RulePack) -> str:
    """portfolio-time.md: every application's TIME disposition with the rule and reason, a summary by disposition,
    the deterministic rules, and the cross-trust-zone interface and data summary."""
    rows = time_disposition(model, pack)
    counts = time_counts(rows)
    lines = ["# Application portfolio: TIME disposition and trust-zone crossings", "", GENERATED_NOTE.format(command="render"), "",
             "Each application's disposition (**T**olerate, **I**nvest, **M**igrate, **E**liminate), derived from what the model already holds: "
             "its `gap`, `baseline_maturity` and `target_maturity`, an optional `lifecycle` or `status`, and its relationships to other applications. "
             "An optional `time_disposition` overrides the derivation; no new field is required. The first rule that applies decides.", "",
             "## Summary", "", "| Disposition | Applications | Names |", "|---|---|---|"]
    for d in TIME_DISPOSITIONS:
        names = [r["name"] for r in rows if r["disposition"] == d]
        lines.append(f"| {d} | {counts[d]} | {cell_text(', '.join(names)) or '—'} |")
    lines += ["", "## Applications", ""]
    if rows:
        lines += ["| Application | Type | Gap | Disposition | Rule | Why | Capabilities | Owner |", "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            why = r["basis"] + (f" ({r['note']})" if r["note"] else "")
            lines.append(f"| {cell_text(r['name'])} `{r['id']}` | {r['type']} | {r['gap'] or 'not assessed'} | **{r['disposition']}** | {r['rule']} | {cell_text(why)} | "
                         f"{names_of(model, r['capabilities']) or '—'} | {cell_text(', '.join(r['owners'])) or '—'} |")
    else:
        lines.append("No application (Logical or Physical Application Component) is modelled yet.")
    lines += ["", "## Classification rules", ""] + time_rules_markdown()
    lines += [""] + trust_zone_markdown(model, pack)
    return "\n".join(lines) + "\n"


def trust_zone_markdown(model: Model, pack: RulePack, heading: str = "##") -> list[str]:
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
            lines.append(f"| **{x['risk']}** | {cell_text(name(model, x['source']))} `{x['source']}` | {cell_text(x['source_zone'])} | {cell_text(name(model, x['target']))} `{x['target']}` | "
                         f"{cell_text(x['target_zone'])} | {kind_text} | {x['encryption']} | {x['review']} | {cell_text(', '.join(x['flags'])) or '—'} |")
    else:
        lines.append("No interface, service or data flow crosses a zone boundary.")
    if result["unresolved"]:
        lines += ["", f"{heading}# Links with one unzoned end", "",
                  "One end has a zone and the other none, so whether the link crosses a boundary cannot be judged yet.", "",
                  "| From | To | Relationship | Zoned end in |", "|---|---|---|---|"]
        lines += [f"| {cell_text(name(model, u['source']))} `{u['source']}` | {cell_text(name(model, u['target']))} `{u['target']}` | {u['type']} | {cell_text(u['zone'])} |" for u in result["unresolved"]]
    zoned = sorted(result["placed"].items(), key=lambda kv: (kv[1][0], name(model, kv[0])))
    lines += ["", f"{heading}# Where each element sits", "", "| Zone | Element | How it is known |", "|---|---|---|"]
    lines += [f"| {cell_text(z)} | {cell_text(name(model, e))} `{e}` | {cell_text(basis)} |" for e, (z, basis) in zoned]
    return lines


# ---------------------------------------------------------------- requirements and motivation traceability

# Motivation elements by how far down the line of sight they sit: a Driver (or Assessment) leads to Goals, Goals to
# Outcomes, and those to the Principles, Requirements and Constraints a design must meet. Tracing walks downwards.
MOTIVATION_RANK = {"Driver": 0, "Assessment": 0, "Goal": 1, "Outcome": 2, "Principle": 3, "Requirement": 3, "Constraint": 3}
TRACE_ROWS = ("Driver", "Goal", "Requirement", "Constraint")  # ArchiMate® element types with a row in traceability.md
TRACE_LINKS = {"realization", "influence", "association", "aggregation", "composition"}
TRACE_STATUSES = ("work package", "gap only", "realized, not scheduled", "not addressed")


def has_traceability(model: Model, pack: RulePack) -> bool:
    return any(archimate_type(el, pack) in TRACE_ROWS for el in model.elements.values())


def traceability(model: Model, pack: RulePack) -> list[dict]:
    """One row per Driver, Goal, Requirement and Constraint: the motivation elements it leads down to, the architecture
    elements realizing any of them, the Gaps and Work Packages linked (directly, through a Deliverable, or through what
    they deliver) and the Plateaus those Work Packages complete towards, with a status: `work package` when a Work
    Package is linked, `gap only` when only a Gap is, `realized, not scheduled` when only architecture elements realize
    it, else `not addressed`."""
    kind = {e: archimate_type(el, pack) for e, el in model.elements.items()}
    motive = lambda e: kind.get(e) in MOTIVATION_RANK
    is_arch = lambda e: kind.get(e) is not None and kind[e] not in IMPLEMENTATION_TYPES and not motive(e) and model.elements[e].get("_layer") != "motivation"
    sequence = plateau_sequence(model, pack)
    placed, rank = work_package_plateaus(model, pack, sequence), {p: i for i, p in enumerate(sequence)}
    wp_ids = [e for e in model.elements if kind[e] == "Work Package"]
    deliverable_wps = defaultdict(set)
    for wp in wp_ids:
        for d in targets(model, pack, wp, ("realization",), kinds=("Deliverable",)):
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
        for e, _ in realized_by_work_package(model, pack, wp):
            delivers[e].add(wp)
    by_name = lambda ids: sorted(ids, key=lambda e: (name(model, e), e))
    rows = []
    subjects = sorted((e for e in model.elements if kind[e] in TRACE_ROWS), key=lambda e: (MOTIVATION_RANK[kind[e]], TRACE_ROWS.index(kind[e]), name(model, e), e))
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
        rows.append({"id": eid, "name": name(model, eid), "type": model.elements[eid]["type"], "kind": kind[eid],
                     "through": by_name(reached - {eid}), "realized_by": by_name(arch), "gaps": by_name(gaps),
                     "work_packages": by_name(wps), "plateaus": plateaus, "status": status})
    return rows


def render_traceability(model: Model, pack: RulePack) -> str:
    rows = traceability(model, pack)
    lines = ["# Requirements and motivation traceability", "", GENERATED_NOTE.format(command="render"), "",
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
        lines.append(f"| {cell_text(r['name'])} `{r['id']}` | {r['type']} | {names_of(model, r['through'])} | {names_of(model, r['realized_by'])} | "
                     f"{names_of(model, r['gaps'])} | {names_of(model, r['work_packages'])} | {names_of(model, r['plateaus'])} | {status} |")
    open_items = [r for r in rows if r["kind"] == "Requirement" and not r["work_packages"] and not r["gaps"]]
    lines += ["", "## Requirements with no work package or gap", ""]
    lines += [f"- {cell_text(r['name'])} `{r['id']}`" + (f": realized by {names_of(model, r['realized_by'])}, but no Work Package delivers it" if r["realized_by"] else "")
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


def manifest_entries(model: Model) -> list[dict]:
    manifest = (model.full or model).manifest
    entries = manifest.get("initiatives") if isinstance(manifest, dict) else None
    return [e for e in entries or [] if isinstance(e, dict) and isinstance(e.get("id"), str)]


def initiative_cases(model: Model) -> dict[str, dict]:
    """Each registry initiative's `business_case`, by id, for those that carry one."""
    return {e["id"]: e["business_case"] for e in manifest_entries(model) if isinstance(e.get("business_case"), dict)}


def enterprise_case(model: Model) -> dict | None:
    manifest = (model.full or model).manifest
    case = manifest.get("business_case") if isinstance(manifest, dict) else None
    return case if isinstance(case, dict) else None


def has_business_case(model: Model) -> bool:
    """Whether business-case.md and the pack section are written: a `business_case` on the manifest or on an initiative in
    scope, or an element carrying `cost_estimate`, `benefit_summary` or `readiness`."""
    cases = initiative_cases(model)
    scoped = (model.initiative or {}).get("id")
    return bool(enterprise_case(model) or (cases.get(scoped) if scoped else cases) or any(business_values(el) for el in model.elements.values()))


def business_case(model: Model, pack: RulePack) -> dict:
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
    sequence = plateau_sequence(model, pack)
    placed = work_package_plateaus(model, pack, sequence)
    by_trigger = {w: i for i, w in enumerate(triggering_order(model, list(placed)))}
    rank = {p: i for i, p in enumerate(sequence)}
    work = []
    for wp in sorted(placed, key=lambda w: (rank.get(placed[w], len(rank)), by_trigger[w])):
        values = business_values(model.elements[wp])
        work.append({"id": wp, "name": name(model, wp), "plateau": placed[wp], "initiatives": initiatives_of(model.elements[wp]),
                     "cost": values.get("cost_estimate"), "cost_value": amount_value(values.get("cost_estimate")),
                     "benefit": values.get("benefit_summary"), "readiness": values.get("readiness"),
                     "readiness_class": readiness_class(values.get("readiness"))})

    def rollup(items: list[dict]) -> dict:
        priced = [w["cost_value"] for w in items if w["cost_value"] is not None]
        return {"work_packages": [w["id"] for w in items], "total": sum(priced) if priced else None, "priced": len(priced),
                "not_priced": len(items) - len(priced), "not_ready": sum(1 for w in items if w["readiness_class"] == "not ready"),
                "at_risk": sum(1 for w in items if w["readiness_class"] == "at risk")}

    plateaus = [{"id": p, "name": name(model, p) if p else "Not placed on a Plateau", **rollup([w for w in work if w["plateau"] == p])}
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
    for eid in sorted((e for e, el in model.elements.items() if archimate_type(el, pack) in ("Goal", "Outcome")), key=lambda e: (archimate_type(model.elements[e], pack) != "Goal", name(model, e), e)):
        values = business_values(model.elements[eid])
        goals.append({"id": eid, "name": name(model, eid), "type": model.elements[eid]["type"], "benefit": values.get("benefit_summary"),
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


def render_business_case(model: Model, pack: RulePack) -> str:
    bc = business_case(model, pack)
    cur = bc["currency"]
    total = lambda r: (money(r["total"], cur) + (f" (+{r['not_priced']} not priced)" if r["not_priced"] else "")) if r["total"] is not None else ("not priced" if r["work_packages"] else "")
    lines = ["# Business case and value realization", "", GENERATED_NOTE.format(command="render"), "",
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
        lines += [f"| {cell_text(p['name'])}{' `' + p['id'] + '`' if p['id'] else ''} | {len(p['work_packages'])} | {total(p)} | {p['not_ready']} | {p['at_risk']} |" for p in bc["plateaus"]]
        lines.append(f"| **Total** | {len(bc['work_packages'])} | {total(bc['total'])} | {bc['total']['not_ready']} | {bc['total']['at_risk']} |")
    else:
        lines.append("No Work Package in the model yet.")
    if any(i["id"] for i in bc["initiatives"]):
        lines += ["", "## Investment by initiative", "", "| Initiative | Status | Work packages | Investment (work packages) | Investment stated | Benefits stated |", "|---|---|---|---|---|---|"]
        lines += [f"| {cell_text(i['name'])}{' `' + i['id'] + '`' if i['id'] else ''} | {i['status'] or ''} | {len(i['work_packages'])} | {total(i)} | "
                  f"{cell_text(case_text(i['investment'])) if i['investment'] is not None else ''} | {cell_text(case_text(i['benefits'])) if i['benefits'] is not None else ''} |" for i in bc["initiatives"]]
    if bc["work_packages"]:
        lines += ["", "## Work packages", "", "| Work package | Plateau | Initiative | Cost estimate | Benefit | Readiness |", "|---|---|---|---|---|---|"]
        lines += [f"| {cell_text(w['name'])} `{w['id']}` | {names_of(model, [w['plateau']] if w['plateau'] else [])} | {', '.join(w['initiatives'])} | "
                  f"{cell_text(w['cost']) if w['cost'] is not None else ''} | {cell_text(w['benefit'] or '')} | {cell_text(w['readiness'] or '')} |" for w in bc["work_packages"]]
    if bc["goals"]:
        lines += ["", "## Goals and outcomes", "", "| Goal or outcome | Type | Benefit | Readiness | Work packages |", "|---|---|---|---|---|"]
        lines += [f"| {cell_text(g['name'])} `{g['id']}` | {g['type']} | {cell_text(g['benefit'] or '')} | {cell_text(g['readiness'] or '')} | {names_of(model, g['work_packages'])} |" for g in bc["goals"]]
    lines += ["", "## Readiness and risks", ""]
    items = [f"Risk ({r['source']}): {r['text']}" for r in bc["risks"]] + bc["concerns"]
    lines += [f"- {cell_text(i)}" for i in items] or ["No risk or readiness concern is recorded."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- ARB gate readiness

# The TOGAF® ADM governance gates an architecture review board holds, each with the model layers its open decisions
# concern. `gh` is reached once the model holds a Phase G or H record; the others once a layer of theirs holds an element.
GATES = (
    ("a", "Architecture Vision approval", "Phase A", ("motivation", "strategy")),
    ("bcd", "Architecture Definition review", "Phases B, C and D", ("strategy", "business", "application", "technology", "other")),
    ("ef", "Implementation and Migration Plan approval", "Phases E and F", ("implementation",)),
    ("gh", "Implementation governance and change review", "Phases G and H", ()),
)
GATE_IDS = tuple(g[0] for g in GATES)
GATE_STATUSES = ("pass", "warn", "fail")
GOVERNANCE_SOURCES = {"implementation governance": "g", "change management": "h"}
RECORD_INACTIVE = {"closed", "expired", "revoked", "withdrawn", "resolved", "rejected", "retired", "lifted", "superseded", "done", "complete", "completed"}
RECORD_EXPIRY_KEYS = ("expires", "expiry", "expiry_date", "until", "valid_until", "end", "end_date")
RECORD_STATUS_KEYS = ("status", "state", "compliance", "outcome", "decision", "triage", "result")
NON_COMPLIANT = re.compile(r"\bnon[- ]?compliant\b|\bnot compliant\b|\bfail", re.IGNORECASE)
UNDECIDED = re.compile(r"\b(?:pending|open|proposed|under[ _-]review|tbd|to be decided|new|raised)\b", re.IGNORECASE)


def governance_section(element: dict) -> tuple[str, str] | None:
    """(`g` or `h`, section in lower case) for an element Phase G or H wrote, from its `source`; else None."""
    parts = [p.strip() for p in str(element.get("source", "")).split(",")]
    phase = GOVERNANCE_SOURCES.get(parts[0].lower()) if parts else None
    return (phase, parts[1].lower() if len(parts) > 1 else "") if phase else None


def record_words(element: dict) -> str:
    values = attributes_of(element)
    return " ".join(str(values[k]).strip().lower() for k in RECORD_STATUS_KEYS if k in values)


def record_expiry(element: dict):
    import datetime as dt
    values = attributes_of(element)
    for key in RECORD_EXPIRY_KEYS:
        value = values.get(key)
        if isinstance(value, dt.datetime):
            return value.date()
        if isinstance(value, dt.date):
            return value
        if isinstance(value, str):
            try:
                return dt.date.fromisoformat(value.strip()[:10])
            except ValueError:
                continue
    return None


def record_active(element: dict, today) -> bool:
    """A dispensation is active unless its status says it is over or its expiry date has passed (as the governance pack)."""
    values = attributes_of(element)
    words = {str(values[k]).strip().lower() for k in ("status", "state") if k in values}
    expires = record_expiry(element)
    return not (words & RECORD_INACTIVE) and not (expires and expires < today)


# First-class dispensations (v1.9.0): a DSn record may carry `principle`, `granted_by`, `conditions`, `expires` and `status`
# (top level or under `attributes`). `check` warns when one has lapsed or was never ratified; a bare legacy record is left alone.
DISPENSATION_FIELDS = ("principle", "principles", "granted_by", "conditions", "expires", "expiry", "status")
DISPENSATION_APPROVER_KEYS = ("granted_by", "decided_by", "approved_by", "ratified_by")
DISPENSATION_UNRATIFIED = {"unratified", "pending_ratification", "pending-ratification", "pending ratification", "requested", "pending", "proposed"}
DISPENSATION_CLOSED = RECORD_INACTIVE - {"expired"}
DISPENSATION_REF = re.compile(r"^DS-?\d+$", re.IGNORECASE)


def is_dispensation(element: dict) -> bool:
    """A Phase G or H dispensation or waiver (governance_kind), or any record whose source names a `DSn` label."""
    if governance_kind(element) == "dispensation":
        return True
    return any(DISPENSATION_REF.match(p.strip()) for p in str(element.get("source", "")).split(","))


def dispensation_fields(element: dict) -> dict:
    """The dispensation's own fields, read from the top level and then `attributes` (which wins)."""
    top = {k: element[k] for k in DISPENSATION_FIELDS + DISPENSATION_APPROVER_KEYS if element.get(k) not in (None, "", [], {})}
    return {**top, **attributes_of(element)}


def check_dispensations(model: Model, findings: list, today=None):
    """`dispensation-expired` for a dispensation past its `expires` date or with status `expired`; `dispensation-unratified`
    for a live one whose status awaits ratification or that names no approver (`granted_by`, or `decided_by`, `approved_by`,
    `ratified_by`). Revoked or otherwise closed dispensations, and records carrying none of the dispensation fields, raise nothing."""
    import datetime as dt
    today = today or dt.date.today()
    for eid, el in model.elements.items():
        if not is_dispensation(el):
            continue
        fields = dispensation_fields(el)
        if not any(k in fields for k in DISPENSATION_FIELDS + DISPENSATION_APPROVER_KEYS):
            continue  # a legacy record with no dispensation metadata
        status = str(fields.get("status", "")).strip().lower()
        expires = record_expiry({"attributes": fields})
        if status in DISPENSATION_CLOSED:
            continue
        if status == "expired" or (expires and expires < today):
            when = f" on {expires.isoformat()}" if expires and expires < today else ""
            findings.append(finding("warning", "dispensation-expired", f"Dispensation expired{when}" + (f" (status `{status}`)" if status else "")
                                    + "; renew it through the Architecture Board, or revoke it and bring the work back into compliance",
                                    file=el["_file"], element=eid))
            continue
        approver = next((fields[k] for k in DISPENSATION_APPROVER_KEYS if fields.get(k) not in (None, "")), None)
        if status in DISPENSATION_UNRATIFIED or approver is None:
            reason = f"its status is `{status}`" if status in DISPENSATION_UNRATIFIED else "it names no approver (`granted_by`)"
            findings.append(finding("warning", "dispensation-unratified", f"Dispensation is not ratified: {reason}; record who granted it and set `status: active`",
                                    file=el["_file"], element=eid))


def gate_item(check: str, title: str, status: str, detail: str, elements=None) -> dict:
    item = {"check": check, "title": title, "status": status, "detail": detail}
    if elements:
        item["elements"] = list(dict.fromkeys(elements))  # each id once, in the order first named
    return item


def id_list(ids, limit: int = 8) -> str:
    ids = list(ids)
    text = ", ".join(f"`{i}`" for i in ids[:limit])
    return text + (f" and {len(ids) - limit} more" if len(ids) > limit else "")


def every(n: int, one: str, many: str, verb_one: str = "has", verb_many: str = "have") -> str:
    """`The 1 requirement is` or `All 3 requirements are`, for a passing item's detail."""
    return f"The {one} {verb_one}" if n == 1 else f"All {n} {many} {verb_many}"


def worst(statuses) -> str:
    statuses = list(statuses)
    return "fail" if "fail" in statuses else "warn" if "warn" in statuses else "pass"


def gate_reached(model: Model, pack: RulePack, gate: str) -> bool:
    if gate == "gh":
        return any(governance_section(el) for el in model.elements.values())
    layers = dict((g[0], g[3]) for g in GATES)[gate]
    if gate == "ef":
        return any(archimate_type(el, pack) in IMPLEMENTATION_TYPES and not governance_section(el) for el in model.elements.values())
    return any(el.get("_layer") in layers and not governance_section(el) and (gate != "a" or el.get("_layer") == "motivation" or archimate_type(el, pack) == "Capability")
               for el in model.elements.values())


def current_gate(model: Model, pack: RulePack) -> str | None:
    """The latest gate the model has reached: the one its rule check is judged at."""
    return next((g for g in reversed(GATE_IDS) if gate_reached(model, pack, g)), None)


def gate_check_phase(model: Model, pack: RulePack, gate: str) -> str | None:
    """The rule pack phase whose checks the current gate runs."""
    if gate == "gh":
        phase = "h" if any((governance_section(el) or ("",))[0] == "h" for el in model.elements.values()) else "g"
    elif gate == "a":
        phase = "a" if "strategy" in model.files or "a" in pack.phases else "preliminary"
    else:
        phase = latest_phase(model, pack)
    return phase if phase in pack.phases else None


def decisions_item(model: Model, gate: str, layers: tuple, current: bool, records: set) -> dict:
    """Open decisions the gate's board should table: about an element of its layers (a governance record at `gh`), or
    about the model as a whole at the current gate. Unowned ones fail the gate; owned ones are a warning to table."""
    def concerns(q):
        about = q.get("about")
        if about not in model.elements:
            return current
        el = model.elements[about]
        return about in records if gate == "gh" else (el.get("_layer") in layers and about not in records)
    questions = [q for q in model.open_questions if concerns(q)]
    unowned = [q for q in questions if not q.get("owner")]
    if unowned:
        return gate_item("open-decisions", "Open decisions and questions", "fail",
                         f"{len(unowned)} of {len(questions)} open decision{'s' if len(questions) != 1 else ''} name no owner; give each a role to settle it before the board", [q["about"] for q in unowned])
    if questions:
        owners_ = sorted({q["owner"] for q in questions})
        return gate_item("open-decisions", "Open decisions and questions", "warn",
                         f"{len(questions)} open decision{'s' if len(questions) != 1 else ''} to table, owned by {', '.join(owners_)}", [q["about"] for q in questions])
    return gate_item("open-decisions", "Open decisions and questions", "pass", "No open decision stands against this gate.")


def collision_item(findings: list) -> dict:
    hits = [f for f in findings if f["rule"] == "initiative-collision"]
    warn = [f for f in hits if f["severity"] == "warning"]
    if warn:
        return gate_item("initiative-collision", "Cross-initiative collisions", "fail",
                         f"{len(warn)} element{'s' if len(warn) != 1 else ''} changed by two or more active initiatives: {id_list(f['element'] for f in warn)}; agree which initiative owns each change",
                         [f["element"] for f in warn])
    if hits:
        return gate_item("initiative-collision", "Cross-initiative collisions", "warn",
                         f"{len(hits)} element{'s' if len(hits) != 1 else ''} also changed by a completed or proposed initiative: {id_list(f['element'] for f in hits)}", [f["element"] for f in hits])
    return gate_item("initiative-collision", "Cross-initiative collisions", "pass", "No two initiatives change the same element.")


def sequence_item(findings: list) -> dict:
    hits = [f for f in findings if f["rule"] == "plateau-sequence"]
    if hits:
        return gate_item("plateau-sequence", "Plateau sequencing", "fail",
                         f"{len(hits)} Work Package dependenc{'ies' if len(hits) != 1 else 'y'} run against the Plateau order: " + "; ".join(f["message"] for f in hits[:3]),
                         [f["element"] for f in hits])
    return gate_item("plateau-sequence", "Plateau sequencing", "pass", "Every Work Package lands on or before the Plateau of the Work Packages that depend on it.")


def rule_check_item(model: Model, pack: RulePack, phase: str | None, base_findings: list) -> dict:
    if phase is None:
        return gate_item("rule-check", "Rule check", "warn", "The rule pack defines no phase for this gate; the rule check was not run.")
    findings = [f for f in base_findings if f["severity"] == "error"]
    run_checks(model, pack, phase, findings)
    errors = [f for f in findings if f["severity"] == "error"]
    warnings = [f for f in findings if f["severity"] == "warning" and f["rule"] not in ("initiative-collision", "plateau-sequence", "s2e-draft")]
    if errors:
        rules = sorted({f["rule"] for f in errors})
        return gate_item("rule-check", "Rule check", "fail", f"`check --phase {phase}` reports {len(errors)} error{'s' if len(errors) != 1 else ''} ({', '.join(rules)})",
                         sorted({f["element"] for f in errors if f.get("element")}))
    if warnings:
        return gate_item("rule-check", "Rule check", "warn", f"`check --phase {phase}` reports no error and {len(warnings)} warning{'s' if len(warnings) != 1 else ''} ({', '.join(sorted({f['rule'] for f in warnings}))})")
    return gate_item("rule-check", "Rule check", "pass", f"`check --phase {phase}` reports no error or warning.")


def gate_a_items(model: Model, pack: RulePack) -> list[dict]:
    of = lambda *kinds: sorted(e for e, el in model.elements.items() if archimate_type(el, pack) in kinds)
    drivers, goals, stakeholders = of("Driver", "Assessment"), of("Goal"), of("Stakeholder")
    missing = [label for label, ids in (("Driver", drivers), ("Goal", goals)) if not ids]
    if missing and "motivation" in lite_omitted_layers(model):
        scope = gate_item("scope-charter", "Scope and charter", "pass", "Lite tailoring: the motivation layer is not modelled, so the vision's drivers and goals are not required here.")
    elif missing:
        scope = gate_item("scope-charter", "Scope and charter", "fail", f"The vision states no {' or '.join(missing)}: the architecture has no stated reason or aim to approve.")
    else:
        gaps = (["no Stakeholder is named"] if not stakeholders else []) + (["the initiative has no owner in manifest.yaml"] if model.initiative and not model.initiative.get("owner") else [])
        detail = f"{len(drivers)} driver{'s' if len(drivers) != 1 else ''}, {len(goals)} goal{'s' if len(goals) != 1 else ''}, {len(stakeholders)} stakeholder{'s' if len(stakeholders) != 1 else ''}"
        detail += f"; scope: initiative `{model.initiative['id']}`" + (f", owner {model.initiative['owner']}" if model.initiative.get("owner") else "") if model.initiative else ""
        scope = gate_item("scope-charter", "Scope and charter", "warn" if gaps else "pass", detail + ("; " + "; ".join(gaps) if gaps else "") + ".")
    cases = initiative_cases(model)
    scoped = (model.initiative or {}).get("id")
    case = cases.get(scoped) if scoped else None
    case = case or enterprise_case(model)
    if case and (case.get("strategic_intent") or case.get("summary")):
        bc = gate_item("business-case", "Business case", "pass", f"Strategic intent recorded{', sponsor ' + case['sponsor'] if case.get('sponsor') else ''}"
                       + (f"; {len(case['outcomes'])} outcome{'s' if len(case['outcomes']) != 1 else ''} stated" if case.get("outcomes") else "") + ".")
    elif case:
        bc = gate_item("business-case", "Business case", "warn", "A `business_case` is recorded but states no `strategic_intent` or `summary`.")
    else:
        bc = gate_item("business-case", "Business case", "warn", "No `business_case` in manifest.yaml: the board approves the vision without a recorded strategic intent or investment case.")
    return [scope, bc]


def gate_bcd_items(model: Model, pack: RulePack, records: set) -> list[dict]:
    layers = {el.get("_layer") for e, el in model.elements.items() if e not in records}
    excluded = excluded_domains(model)
    required = [layer for layer in ("business", "application", "technology") if layer not in excluded]
    missing = [layer for layer in required if layer not in layers]
    note = f" ({', '.join(excluded)} out of the tailored scope)" if excluded else ""
    if not required:
        coverage = gate_item("architecture-coverage", "Architecture domains defined", "pass", f"The tailored scope needs no business, application or technology layer{note}.")
    else:
        done = (" and ".join(required) if len(required) < 3 else "Business, application and technology").capitalize()
        coverage = gate_item("architecture-coverage", "Architecture domains defined", "fail" if missing and len(missing) == len(required) else "warn" if missing else "pass",
                             (f"{done} layer{'s' if len(required) != 1 else ''} {'all hold' if len(required) == 3 else 'hold' if len(required) != 1 else 'holds'} elements{note}." if not missing
                              else f"No element yet in the {', '.join(missing)} layer{'s' if len(missing) != 1 else ''}{note}."))
    gap_types = set(pack.gap_types())
    pending = sorted(e for e, el in model.elements.items() if el["type"] in gap_types and el.get("gap") is None and e not in records and not out_of_domain(model, pack, e))
    assessed = gate_item("gaps-assessed", "Baseline to target gaps assessed", "warn" if pending else "pass",
                         f"{len(pending)} element{'s' if len(pending) != 1 else ''} with no `gap`: {id_list(pending)}" if pending else "Every element the gap analysis covers carries a `gap`.", pending)
    owned, asked = owners(model, pack), {q["about"] for q in model.open_questions}
    caps = [e for e, el in model.elements.items() if archimate_type(el, pack) == "Capability" and el.get("gap") != "eliminated"]
    orphans, pending_owner = sorted(c for c in caps if not owned[c] and c not in asked), sorted(c for c in caps if not owned[c] and c in asked)
    ownership = gate_item("capability-ownership", "Capability ownership", "fail" if orphans else "warn" if pending_owner else "pass",
                          f"{len(orphans)} capabilit{'ies' if len(orphans) != 1 else 'y'} with no owner and no open question: {id_list(orphans)}" if orphans else
                          f"{len(pending_owner)} capabilit{'ies' if len(pending_owner) != 1 else 'y'} awaiting an owner decision: {id_list(pending_owner)}" if pending_owner else
                          f"{every(len(caps), 'capability', 'capabilities')} one owner." if caps else "No capability modelled.", orphans or pending_owner)
    rows = [r for r in traceability(model, pack) if r["kind"] == "Requirement" and r["id"] not in records] if has_traceability(model, pack) else []
    loose = [r["id"] for r in rows if r["status"] == "not addressed"]
    realized = gate_item("requirements-realized", "Requirements realized", "warn" if loose else "pass",
                         f"{len(loose)} requirement{'s' if len(loose) != 1 else ''} no architecture element, Gap or Work Package answers: {id_list(loose)}" if loose else
                         f"{every(len(rows), 'requirement', 'requirements', 'is', 'are')} realized or scheduled." if rows else "No requirement modelled.", loose)
    return [coverage, assessed, ownership, realized]


def gate_ef_items(model: Model, pack: RulePack, findings: list, today=None) -> list[dict]:
    kind = {e: archimate_type(el, pack) for e, el in model.elements.items()}
    wps = sorted(e for e in model.elements if kind[e] == "Work Package")
    items = [gate_item("work-packages", "Work packages planned", "pass" if wps else "fail",
                       f"{len(wps)} Work Package{'s' if len(wps) != 1 else ''} planned." if wps else "No Work Package plans the change yet.")]
    reached, gap_types = delivered(model, pack), set(pack.gap_types())
    unscheduled = sorted(e for e, el in model.elements.items() if el.get("gap") in ("new", "enhanced") and el["type"] in gap_types and e not in reached and not out_of_domain(model, pack, e))
    items.append(gate_item("changes-scheduled", "Target changes scheduled", "fail" if unscheduled else "pass",
                           f"{len(unscheduled)} new or enhanced element{'s' if len(unscheduled) != 1 else ''} no Work Package delivers: {id_list(unscheduled)}" if unscheduled else
                           "Every new or enhanced element is delivered by a Work Package.", unscheduled))
    rows = [r for r in traceability(model, pack) if r["kind"] == "Requirement"] if has_traceability(model, pack) else []
    open_reqs = [r["id"] for r in rows if not r["work_packages"] and not r["gaps"]]
    items.append(gate_item("requirements-addressed", "Requirements addressed", "warn" if open_reqs else "pass",
                           f"{len(open_reqs)} requirement{'s' if len(open_reqs) != 1 else ''} with no Work Package or Gap: {id_list(open_reqs)}" if open_reqs else
                           f"{every(len(rows), 'requirement', 'requirements', 'is', 'are')} linked to a Work Package or Gap." if rows else "No requirement modelled.", open_reqs))
    sequence = plateau_sequence(model, pack)
    placed = work_package_plateaus(model, pack, sequence)
    unplaced = sorted(w for w in wps if not placed.get(w)) if sequence else []
    gaps = sorted(e for e in model.elements if kind[e] == "Gap")
    unclosed = [g for g in gaps if not any(kind.get(o) == "Work Package" for o in targets(model, pack, g, ("association",), "out") + targets(model, pack, g, ("association",), "in"))
                and not any({t for d in targets(model, pack, w, ("realization",), kinds=("Deliverable",)) for t in targets(model, pack, d, ("realization",))}
                            & set(targets(model, pack, g, ("association",), "out") + targets(model, pack, g, ("association",), "in")) for w in wps)]
    problems = ([f"{len(unclosed)} Gap{'s' if len(unclosed) != 1 else ''} no Work Package closes: {id_list(unclosed)}"] if unclosed else []) + \
               ([f"{len(unplaced)} Work Package{'s' if len(unplaced) != 1 else ''} on no Plateau: {id_list(unplaced)}"] if unplaced else [])
    items.append(gate_item("gaps-scheduled", "Gaps and work packages scheduled", "warn" if problems else "pass",
                           "; ".join(problems) if problems else "Every Gap has a Work Package closing it, and every Work Package lands on a Plateau.", unclosed + unplaced))
    items.append(sequence_item(findings))
    if has_business_case(model):
        bc = business_case(model, pack)
        blocked = [w["id"] for w in bc["work_packages"] if w["readiness_class"] == "not ready"]
        at_risk = [w["id"] for w in bc["work_packages"] if w["readiness_class"] == "at risk"]
        unpriced = [w["id"] for w in bc["work_packages"] if w["cost_value"] is None]
        status = "fail" if blocked else "warn" if at_risk or unpriced else "pass"
        detail = "; ".join(filter(None, [f"not ready: {id_list(blocked)}" if blocked else "", f"at risk: {id_list(at_risk)}" if at_risk else "",
                                         f"no cost estimate: {id_list(unpriced)}" if unpriced else ""]))
        total = bc["total"]["total"]
        items.append(gate_item("business-case-readiness", "Business case and readiness", status,
                               detail or (f"Every Work Package is priced ({money(total, bc['currency'])} in all) and none is marked not ready." if total is not None else "No Work Package to price."),
                               blocked + at_risk + unpriced))
    if tracks_s2e(model):
        items.append(s2e_item(model, pack, "ef"))
    evidence = evaluate_evidence_gate(model, today=today)
    if evidence["status"] != "not_applicable":  # only once the model uses the v2.1 evidence fields: older models gate as before
        items.append(evidence_item(evidence))
    return items


def evidence_item(evidence: dict) -> dict:
    """Gate `ef`'s evidence and provenance item, from `evaluate_evidence_gate`."""
    counts, rows = evidence["counts"], evidence["items"]
    flagged = [r for r in rows if r["status"] in ("fail", "warn")]
    if flagged:
        detail = "; ".join(f"{r['status']}: `{r['id']}` ({', '.join(r['reasons'])})" for r in flagged[:8]) + (f"; and {len(flagged) - 8} more" if len(flagged) > 8 else "")
    else:
        detail = f"{every(counts['evidenced'], 'evidenced item', 'evidenced items', 'is', 'are')} confirmed and current (within {evidence['max_evidence_age_days']} days)."
    return gate_item("evidence-provenance", "Evidence and provenance", evidence["status"], detail, [r["id"] for r in flagged])


def s2e_item(model: Model, pack: RulePack, gate: str) -> dict:
    """Elements still in draft S2E state at a transition or governance gate (warn), once the model tracks the state."""
    drafts = draft_elements(model, pack)
    return gate_item("s2e-confirmed", "Architecture confirmed (S2E state)", "warn" if drafts else "pass",
                     f"{len(drafts)} element{'s' if len(drafts) != 1 else ''} still in draft at the `{gate}` gate: {id_list(drafts)}; confirm or descope them" if drafts
                     else "No element in scope is still in draft.", drafts)


def change_request_status(element: dict) -> str | None:
    """A change request's status word: its `status` attribute; else the first of its other status keys."""
    values = attributes_of(element)
    return next((status_word(values[k]) for k in CHANGE_REQUEST_STATUS_KEYS if k in values), None)


def change_request_undecided(element: dict) -> bool:
    """No decision recorded: the `status` attribute says raised or under review (or another undecided word); with no
    `status`, the record's status words are empty or undecided."""
    status = attributes_of(element).get("status")
    if status is not None:
        word = status_word(status)
        return word in CHANGE_REQUEST_UNDECIDED or (word not in CHANGE_REQUEST_STATUSES and bool(UNDECIDED.search(word.replace("_", " "))))
    return not record_words(element) or bool(UNDECIDED.search(record_words(element)))


def gate_gh_items(model: Model, pack: RulePack, records: dict, findings: list, today) -> list[dict]:
    section = lambda e: records[e][1]
    dispensations = sorted(e for e in records if section(e).startswith(("dispensation", "waiver")))
    active = [e for e in dispensations if record_active(model.elements[e], today)]
    expiry = lambda e: record_expiry(model.elements[e])
    items = [gate_item("dispensations", "Active dispensations and waivers", "warn" if active else "pass",
                       f"{len(active)} active of {len(dispensations)}: " + ", ".join(f"`{e}`" + (f" (expires {expiry(e).isoformat()})" if expiry(e) else " (no expiry)") for e in active)
                       if active else f"No dispensation is active ({len(dispensations)} recorded, all closed or expired)." if dispensations else "No dispensation is recorded.", active)]
    compliance = sorted(e for e in records if section(e).startswith("compliance"))
    failing = [e for e in compliance if NON_COMPLIANT.search(record_words(model.elements[e]))]
    conditional = [e for e in compliance if e not in failing and "condition" in record_words(model.elements[e])]
    items.append(gate_item("compliance", "Compliance assessments", "fail" if failing else "warn" if conditional else "pass",
                           f"non-compliant: {id_list(failing)}" if failing else f"compliant with conditions: {id_list(conditional)}" if conditional else
                           f"{len(compliance)} assessment{'s' if len(compliance) != 1 else ''}, none non-compliant." if compliance else "No compliance assessment is recorded.", failing or conditional))
    changes = sorted(e for e in records if section(e).startswith(("change request", "change requirement", "triage")))
    undecided = [e for e in changes if change_request_undecided(model.elements[e])]
    detail = (f"{len(undecided)} of {len(changes)} change request{'s' if len(changes) != 1 else ''} with no decision recorded: {id_list(undecided)}" if undecided else
              f"{every(len(changes), 'change request', 'change requests', 'carries', 'carry')} a decision." if changes else "No change request is recorded.")
    linked = change_request_questions(model)
    unsettled = [c for c in changes if c in linked and change_request_status(model.elements[c]) in CHANGE_REQUEST_DECIDED]
    if unsettled:
        detail += " Decided change request" + ("s" if len(unsettled) != 1 else "") + " still with linked open questions: " + "; ".join(
            f"`{c}` ({change_request_status(model.elements[c])}): " + ", ".join(f"{q['question']!r}" for q in linked[c]) for c in unsettled)
    items.append(gate_item("change-requests", "Change requests decided", "warn" if undecided or unsettled else "pass", detail, undecided + unsettled))
    sequence = plateau_sequence(model, pack)
    reached, gap_types = delivered(model, pack), set(pack.gap_types())
    unreached = sorted(e for e, el in model.elements.items() if el.get("gap") in ("new", "enhanced") and el["type"] in gap_types and e not in reached and not out_of_domain(model, pack, e))
    final = set(targets(model, pack, sequence[-1], ("aggregation", "composition"))) if len(sequence) > 1 else set()
    lingering = sorted(e for e in final if model.elements[e].get("gap") == "eliminated")
    drift = ([f"{len(unreached)} new or enhanced element{'s' if len(unreached) != 1 else ''} no Work Package reaches: {id_list(unreached)}"] if unreached else []) + \
            ([f"{len(lingering)} eliminated element{'s' if len(lingering) != 1 else ''} still in the target Plateau: {id_list(lingering)}"] if lingering else [])
    items.append(gate_item("drift", "Drift between model and roadmap", "warn" if drift else "pass", "; ".join(drift) or "The model and its roadmap line up.", unreached + lingering))
    items.append(sequence_item(findings))
    if tracks_s2e(model):
        items.append(s2e_item(model, pack, "gh"))
    return items


def gate_readiness(model: Model, pack: RulePack, gates=None, base_findings: list | None = None, today=None) -> dict:
    """Readiness for each TOGAF® ADM governance gate the board holds (or those in `gates`): per gate, its checklist items
    (check, title, status pass | warn | fail, detail, elements) and an overall status, the worst of its items. A gate the
    model has not reached is `not-started` unless asked for by name. The current gate (the latest reached) also carries
    the rule check of its phase. Collisions and sequencing are judged on the whole repository."""
    import datetime as dt
    today = today or dt.date.today()
    wanted = list(gates) if gates else list(GATE_IDS)
    records = {e: s for e, s in ((e, governance_section(el)) for e, el in model.elements.items()) if s}
    findings: list = []
    check_initiative_collisions(model, pack, findings)
    check_plateau_sequence(model, pack, findings)
    current = current_gate(model, pack)
    result = []
    for gate, title, phases, layers in GATES:
        if gate not in wanted:
            continue
        reached = gate_reached(model, pack, gate)
        entry = {"gate": gate, "title": title, "phases": phases, "reached": reached, "current": gate == current}
        if not reached and not gates:
            result.append({**entry, "status": "not-started", "counts": {s: 0 for s in GATE_STATUSES}, "items": []})
            continue
        if gate == "a":
            items = gate_a_items(model, pack)
        elif gate == "bcd":
            items = gate_bcd_items(model, pack, set(records)) + [collision_item(findings)]
        elif gate == "ef":
            items = gate_ef_items(model, pack, findings, today) + [collision_item(findings)]
        else:
            items = gate_gh_items(model, pack, records, findings, today) + [collision_item(findings)]
        items.append(decisions_item(model, gate, layers, gate == current, set(records)))
        if gate == current:
            items.append(rule_check_item(model, pack, gate_check_phase(model, pack, gate), base_findings or []))
        result.append({**entry, "status": worst(i["status"] for i in items), "counts": {s: sum(1 for i in items if i["status"] == s) for s in GATE_STATUSES}, "items": items})
    summary = {s: sum(1 for g in result if g["status"] == s) for s in GATE_STATUSES + ("not-started",)}
    out = {"ok": summary["fail"] == 0, "current_gate": current, "gates": result, "summary": summary}
    if tailoring_summary(model):
        out["tailoring"] = tailoring_summary(model)
    return out


def gate_report_markdown(result: dict) -> str:
    lines = ["# ARB gate readiness", "", "_Generated by `aea_model.py gate-check` from `model/*.yaml`. Edit the YAML, not this file._", ""]
    if result.get("initiative"):
        lines += [f"- Initiative scope: {initiative_label(result['initiative'])}; shared enterprise elements plus those tagged for it"]
    lines += [f"- Result: {'ready' if result['ok'] else 'NOT READY'}: " + ", ".join(f"{n} gate{'s' if n != 1 else ''} {s}" for s, n in result["summary"].items() if n),
              f"- Current gate: {result['current_gate'] or 'none (the model is empty)'}", "",
              "| Gate | Phases | Status | Pass | Warn | Fail |", "|---|---|---|---|---|---|"]
    for g in result["gates"]:
        lines.append(f"| {g['title']} (`{g['gate']}`) | {g['phases']} | {'**' + g['status'] + '**' if g['status'] == 'fail' else g['status']} | {g['counts']['pass']} | {g['counts']['warn']} | {g['counts']['fail']} |")
    for g in result["gates"]:
        if not g["items"]:
            continue
        lines += ["", f"## {g['title']} (`{g['gate']}`): {g['status']}", "", "| Status | Check | Detail |", "|---|---|---|"]
        lines += [f"| {i['status']} | {i['title']} | {cell_text(i['detail'])} |" for i in g["items"]]
    return "\n".join(lines) + "\n"


def run_gate_check(args) -> int:
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before a gate check", "findings": errors}, indent=2))
        return 1
    findings, _ = split_upstream_findings(model, findings)
    result = gate_readiness(model, pack, [args.gate] if args.gate else None, findings)
    result = manifest_summary(model, {"ok": result["ok"], "repository": str(model.repository), **({"initiative": model.initiative} if model.initiative else {}), **result})
    if args.report:
        try:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(gate_report_markdown(result), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise InputError(f"cannot write report {args.report}: {exc}") from exc
        result["report"] = args.report
    print(json.dumps(with_pack_warning(result, pack), indent=2, default=str))
    return 0 if result["ok"] else 1


# ---------------------------------------------------------------- impact

# The single-element (v1.4) and multi-hop typed-graph (v2.3) impact analyses live in aea_impact.py beside this script; it
# reads this module's helpers through `bind`, never by importing it. Its public names are re-exported here.
aea_impact = load_impact_module()
aea_impact.bind(globals())
from aea_impact import (  # noqa: E402  (re-exports)
    DEFAULT_MAX_DEPTH, IMPACT_CATEGORIES, IMPACT_CLASSIFICATIONS, IMPACT_DIRECTIONS, IMPACT_FORMATS, IMPACT_PROVIDER_END,
    IMPACT_TERMINAL_TYPES, STRONG_RELATIONSHIPS, WEAK_RELATIONSHIPS, analyze_impact, data_classification, element_property,
    format_impact_markdown, impact_analysis, impact_category, impact_graph, impact_markdown, impact_path_text, impact_text,
    impact_walk, is_pii, trust_zone,
)

IMPACT_HELP_DESCRIPTION = """What a change to one or more elements touches. Two forms, which read relationship direction differently:

  impact <id>                 the single-element form (v1.4). Follows dependency rules, not the arrow as written:
                              a change to a provider reaches its dependents. Serving, realization, assignment,
                              triggering, flow, influence and association run source -> target; access, composition,
                              aggregation and specialization run target -> source (the accessor, the whole and the
                              specialized element depend on the data, the part and the general element). Upstream is
                              what it depends on, downstream what depends on it; --depth, --format json|text|md.

  impact --target <id[,id]>   the multi-hop typed-graph form (v2.3). Follows each relationship as written, whatever
                              its type: --direction downstream walks source -> target, upstream target -> source, both
                              (default) either way, to --max-depth hops (default 3). Sorts what it reaches into direct,
                              indirect, potential and unknown impact, with trust zone crossings, data lineage and PII
                              exposure, and the processes and ADRs that reference it; --format json|md.

So for `app -access-> data`, `impact app` lists data UPSTREAM (the app depends on it), while
`impact --target app --direction downstream` lists data DOWNSTREAM (the arrow points to it)."""
IMPACT_HELP_EPILOG = """exit codes:
  0  the analysis ran. With --target, at least one target is in the model; ids it does not hold are listed in
     `unknown_targets` and in the unknown bucket
  1  the model has schema errors; fix them first
  2  bad arguments, an unknown element id (single-element form), or no --target id in the model (or in the
     --initiative scope); the error suggests near matches

examples:
  impact app-kyc --repository architecture --depth 2 --format md
  impact --repository architecture --target app-kyc,data-customer --direction downstream --max-depth 2
  impact --repository architecture --target app-kyc --format md --out views/impact-app-kyc.md"""


def unknown_targets_error(model: Model, targets: list[str]) -> InputError:
    """Every --target id missing from the (scoped) model: one exit-2 error naming each, with near matches and scope."""
    import difflib
    parts = []
    for t in targets:
        if model.full is not None and t in model.full.elements:
            parts.append(f"{t!r} is not in the scope of initiative {model.initiative['id']!r}")
            continue
        near = difflib.get_close_matches(t, sorted(model.elements), n=3)
        parts.append(f"{t!r}" + (f" (did you mean {', '.join(near)}?)" if near else ""))
    return InputError("no --target id is in the model: " + "; ".join(parts))


def run_impact(args) -> int:
    if args.depth is not None and args.depth < 1:
        raise InputError(f"--depth must be 1 or more, not {args.depth}")
    targets = [t.strip() for t in (getattr(args, "target", None) or "").split(",") if t.strip()]
    if args.element is None and not targets:
        raise InputError("name an element id, or one or more with --target <id[,id...]>")
    if targets and args.element is not None:
        raise InputError("give the element id or --target, not both")
    if targets and args.format == "text":
        raise InputError("--target writes json or md; --format text is for the single-element form")
    max_depth, direction = getattr(args, "max_depth", None), getattr(args, "direction", None)
    if targets and args.depth is not None:
        raise InputError("--depth is for the single-element form; with --target use --max-depth")
    if not targets and (max_depth is not None or direction is not None):
        raise InputError("--max-depth and --direction go with --target; the single-element form uses --depth and walks both ways")
    max_depth, direction = (DEFAULT_MAX_DEPTH if max_depth is None else max_depth), (direction or "both")
    if max_depth < 1:
        raise InputError(f"--max-depth must be 1 or more, not {max_depth}")
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before an impact analysis", "findings": errors}, indent=2))
        return 1
    if targets:  # v2.3 multi-hop typed-graph impact (aea_impact.analyze_impact); unknown ids are reported, not refused,
        # unless none resolves: then there is nothing to analyse, and exit 2 matches the single-element form's unknown id
        if not any(t in model.elements for t in targets):
            raise unknown_targets_error(model, list(dict.fromkeys(targets)))
        analysis = analyze_impact(model, targets, max_depth, direction, pack=pack)
        result = {"ok": analysis["ok"], "repository": str(model.repository), **({"initiative": model.initiative} if model.initiative else {}), **analysis}
        text = json.dumps(result, indent=2, default=str) + "\n" if args.format == "json" else format_impact_markdown(result)
        return emit_impact(args, text, {"targets": result["targets"], "unknown_targets": result["unknown_targets"], "counts": result.get("counts")})
    eid = args.element
    if eid not in model.elements:
        if model.full is not None and eid in model.full.elements:
            tags = initiatives_of(model.full.elements[eid])
            raise InputError(f"element {eid!r} is not in the scope of initiative {model.initiative['id']!r}; it is tagged for {', '.join(tags)}")
        import difflib
        near = difflib.get_close_matches(eid, sorted(model.elements), n=3)
        raise InputError(f"element {eid!r} is not in the model" + (f"; did you mean {', '.join(near)}?" if near else ""))
    result = {"ok": True, "repository": str(model.repository), **({"initiative": model.initiative} if model.initiative else {}),
              **impact_analysis(model, pack, eid, args.depth)}
    text = {"json": lambda r: json.dumps(r, indent=2, default=str) + "\n", "text": impact_text, "md": impact_markdown}[args.format](result)
    return emit_impact(args, text, {"element": eid, "counts": result["counts"]})


def emit_impact(args, text: str, summary: dict) -> int:
    """Writes an impact result to stdout, or to --out with a short JSON summary on stdout."""
    if not args.out:
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # names and dashes are not always in the console's code page
        except (AttributeError, ValueError):
            pass
        sys.stdout.write(text)
        return 0
    try:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise InputError(f"cannot write {args.out}: {exc}") from exc
    print(json.dumps({"ok": True, **{k: v for k, v in summary.items() if k != "counts"}, "format": args.format, "out": args.out,
                      "counts": summary["counts"]}, indent=2))
    return 0


# ---------------------------------------------------------------- decision-pack (aea_decision.py)

DECISION_SCRIPT = Path(__file__).resolve().parent / "aea_decision.py"  # v2.3 risk-tiered decision review packs


def load_decision_module():
    """aea_decision.py beside this script, loaded once under the name `aea_decision` (it never imports this module)."""
    if "aea_decision" in sys.modules and getattr(sys.modules["aea_decision"], "__file__", None) == str(DECISION_SCRIPT):
        return sys.modules["aea_decision"]
    spec = importlib.util.spec_from_file_location("aea_decision", DECISION_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.3 decision review packs live in aea_decision.py beside this script; it reads this module's helpers (and the
# aea_impact and aea_adr modules) through `bind`, never by importing it. Its public names are re-exported here.
aea_decision = load_decision_module()
aea_decision.bind(globals())
from aea_decision import (  # noqa: E402  (re-exports)
    DECISION_FORMATS, DECISION_SIGNALS, DEFAULT_HORIZON_DAYS, REVIEW_ROUTES, RISK_TIERS, TIER_FLOORS, TIER_THRESHOLDS,
    decision_signals, format_decision_markdown, governance_view, score_risk, sunset_flags, synthesize_decision, time_flags, validate_decision_fields,
)


def run_decision_pack(args) -> int:
    """`decision-pack`: the risk-tiered review pack (aea_decision.py). Exit 0, 1 on schema errors, 2 on bad arguments."""
    targets = [t.strip() for t in (args.target or "").split(",") if t.strip()]
    if not targets:
        raise InputError("name one or more element ids with --target <id[,id...]>")
    max_depth = DEFAULT_MAX_DEPTH if args.max_depth is None else args.max_depth
    if max_depth < 1:
        raise InputError(f"--max-depth must be 1 or more, not {max_depth}")
    if args.horizon_days < 0:
        raise InputError(f"--horizon-days must be 0 or more, not {args.horizon_days}")
    baseline = None
    if args.baseline:
        try:
            baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InputError(f"cannot read baseline snapshot {args.baseline}: {exc}") from exc
        if not isinstance(baseline, dict) or not isinstance(baseline.get("elements"), dict):
            raise InputError(f"baseline {args.baseline} is not a `snapshot` JSON file (no `elements` mapping)")
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before a decision pack", "findings": errors}, indent=2))
        return 1
    if not any(t in model.elements for t in targets):
        raise unknown_targets_error(model, list(dict.fromkeys(targets)))
    pack_result = synthesize_decision(model, targets, max_depth=max_depth, direction=args.direction, pack=pack,
                                      horizon_days=args.horizon_days, baseline=baseline)
    if not pack_result["ok"]:
        raise InputError(pack_result["error"])
    result = {"ok": True, "repository": str(model.repository), **({"initiative": model.initiative} if model.initiative else {}), **pack_result}
    text = json.dumps(result, indent=2, default=str) + "\n" if args.format == "json" else format_decision_markdown(result)
    return emit_impact(args, text, {"targets": result["targets"], "unknown_targets": result["unknown_targets"],
                                    "tier": result["risk"]["tier"], "route": result["risk"]["route"], "counts": result["impact"]["counts"]})


# ---------------------------------------------------------------- preflight (aea_preflight.py)

PREFLIGHT_SCRIPT = Path(__file__).resolve().parent / "aea_preflight.py"  # v2.3 pre-flight spec linter


def load_preflight_module():
    """aea_preflight.py beside this script, loaded once under the name `aea_preflight` (it never imports this module)."""
    if "aea_preflight" in sys.modules and getattr(sys.modules["aea_preflight"], "__file__", None) == str(PREFLIGHT_SCRIPT):
        return sys.modules["aea_preflight"]
    spec = importlib.util.spec_from_file_location("aea_preflight", PREFLIGHT_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.3 pre-flight spec linter lives in aea_preflight.py beside this script; it reads this module's helpers (and the
# aea_impact, aea_adr and aea_decision modules) through `bind`, never by importing it. Its public names are re-exported here.
aea_preflight = load_preflight_module()
aea_preflight.bind(globals())
from aea_preflight import (  # noqa: E402  (re-exports)
    CHANGE_KEYS, PREFLIGHT_FORMATS, PREFLIGHT_RULES, PREFLIGHT_SECTIONS, PROPOSAL_KEYS, apply_proposal, format_preflight_markdown,
    normalize_proposal, preflight,
)


def read_json_or_yaml(path: str, what: str):
    """A .json file as JSON, anything else as YAML (InputError when it cannot be read or parsed)."""
    if Path(path).suffix.lower() != ".json":
        return load_yaml(Path(path))
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read {what} {path}: {exc}") from exc


def run_preflight(args) -> int:
    """`preflight`: the pre-flight spec linter (aea_preflight.py). Exit 0 when it passes, 1 when it fails (any error, or
    any warning with --strict) or the model has schema errors, 2 on bad arguments or an unusable proposal."""
    targets = [t.strip() for t in (args.target or "").split(",") if t.strip()]
    if not targets and not args.proposal:
        raise InputError("name one or more element ids with --target <id[,id...]>, a --proposal file, or both")
    if args.max_depth is not None and args.max_depth < 1:
        raise InputError(f"--max-depth must be 1 or more, not {args.max_depth}")
    if args.horizon_days < 0:
        raise InputError(f"--horizon-days must be 0 or more, not {args.horizon_days}")
    proposal = read_json_or_yaml(args.proposal, "proposal") if args.proposal else None
    if args.proposal and not isinstance(proposal, dict):
        raise InputError(f"proposal {args.proposal} is not a mapping of {', '.join(PROPOSAL_KEYS)}")
    baseline = read_json_or_yaml(args.baseline, "baseline snapshot") if args.baseline else None
    if args.baseline and (not isinstance(baseline, dict) or not isinstance(baseline.get("elements"), dict)):
        raise InputError(f"baseline {args.baseline} is not a `snapshot` JSON file (no `elements` mapping)")
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before a pre-flight", "findings": errors}, indent=2))
        return 1
    result = preflight(model, targets, proposal, pack=pack, baseline=baseline, max_depth=args.max_depth, direction=args.direction,
                       horizon_days=args.horizon_days, strict=args.strict)
    if not result["ok"]:
        raise unknown_targets_error(model, result["unknown_targets"]) if "unknown_targets" in result else InputError(result["error"])
    result = {"ok": True, "repository": str(model.repository), **({"initiative": model.initiative} if model.initiative else {}), **result}
    if args.format == "sarif":
        text = json.dumps(findings_to_sarif(result["findings"], tool_version=module_version(), repo_root=None), indent=2) + "\n"
    else:
        text = json.dumps(result, indent=2, default=str) + "\n" if args.format == "json" else format_preflight_markdown(result)
    write_or_print(text, args.out, {"ok": True, "verdict": result["verdict"], "strict": result["strict"], "format": args.format,
                                    "out": args.out, "counts": result["counts"], "tier": result["risk"]["tier"]})
    return 0 if result["verdict"] == "pass" else 1


# ---------------------------------------------------------------- explore (aea_explorer.py)

EXPLORER_SCRIPT = Path(__file__).resolve().parent / "aea_explorer.py"  # v2.3 offline interactive HTML explorer


def load_explorer_module():
    """aea_explorer.py beside this script, loaded once under the name `aea_explorer` (it never imports this module)."""
    if "aea_explorer" in sys.modules and getattr(sys.modules["aea_explorer"], "__file__", None) == str(EXPLORER_SCRIPT):
        return sys.modules["aea_explorer"]
    spec = importlib.util.spec_from_file_location("aea_explorer", EXPLORER_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.3 HTML explorer lives in aea_explorer.py beside this script; it reads this module's helpers (and the aea_impact,
# aea_process, aea_adr and aea_decision modules) through `bind`, never by importing it. Its public names are re-exported here.
aea_explorer = load_explorer_module()
aea_explorer.bind(globals())
from aea_explorer import (  # noqa: E402  (re-exports)
    EXPLORER_SCHEMA, EXPLORER_VIEWS, build_explorer_data, embed_json, explorer_html, explorer_reach, render_explorer,
)


def run_explore(args) -> int:
    """`explore`: write the offline HTML explorer (aea_explorer.py). Exit 0 when written, 1 on schema errors, 2 on bad
    arguments or a file that cannot be written."""
    if args.max_depth < 1:
        raise InputError(f"--max-depth must be 1 or more, not {args.max_depth}")
    if args.horizon_days < 0:
        raise InputError(f"--horizon-days must be 0 or more, not {args.horizon_days}")
    today = None
    if args.as_of is not None:
        today = aea_adr.parse_iso_date(args.as_of)
        if today is None:
            raise InputError(f"--as-of must be a YYYY-MM-DD date, not {args.as_of!r}")
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before exploring it", "findings": errors}, indent=2))
        return 1
    result = render_explorer(model, pack, today=today, horizon_days=args.horizon_days, max_depth=args.max_depth,
                             scope={"initiative": model.initiative["id"]} if model.initiative else None, title=args.title)
    if not result["ok"]:
        raise InputError(result["error"])
    out = args.out or str(initiative_folder(Path(args.repository) / "views", model) / "explorer.html")
    write_or_print(result["html"], out, {"ok": True, "written": out, "as_of": result["as_of"], "counts": result["counts"],
                                         "bytes": len(result["html"].encode("utf-8"))})
    return 0


# ---------------------------------------------------------------- export and import-archimate (aea_xml.py)

# The ArchiMate® Model Exchange File Format lives in aea_xml.py beside this script; it reads this module's helpers through
# `bind`, never by importing it. Its public names are re-exported here, so `aea_model.archimate_xml` and the CLI work as before.
aea_xml.bind(globals())
from aea_xml import (  # noqa: E402  (re-exports)
    ARCHIMATE_NAMESPACE, ELEMENT_TOP_KEYS, EXCHANGE_PROPERTIES, GOVERNANCE_KEYS, STRUCTURAL_KEYS, archimate_togaf, archimate_xml,
    attribute_property_ids, exchange_properties, exchange_scalar, exchange_text, kept_value, plan_import_archimate, read_exchange,
    run_export, run_import_archimate, text_child, xml_id,
)


def initiative_folder(base: Path, model: Model) -> Path:
    """Where a command scoped by `--initiative` writes by default: <base>/initiatives/<id>/, so it never overwrites the
    whole repository's views, packs or handoffs."""
    return base / "initiatives" / model.initiative["id"] if model.initiative else base


def run_render(args) -> int:
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before rendering", "findings": errors}, indent=2))
        return 1
    views = initiative_folder(Path(args.repository) / "views", model)
    note = GENERATED_NOTE.format(command="render")
    stamped = note + ("\n\n" + initiative_stamp(model.initiative) if model.initiative else "")
    written = []

    def write(file: str, text: str):
        (views / file).write_text(text.replace(note, stamped, 1), encoding="utf-8", newline="\n")
        written.append(str(views / file))

    result, diagrams_module, diagrams = {"ok": True, "written": written}, None, []
    if not getattr(args, "no_diagrams", False):
        diagrams_module = load_diagrams_module()
        if diagrams_module is None:
            result["notice"] = f"{DIAGRAMS_SCRIPT.name} is not beside {Path(__file__).name}; diagrams were not written"
        else:  # built before the views, so operating-model.md embeds its picture only when render writes it
            diagrams = diagrams_module.build_diagrams(model, pack, diagram_core())
    try:
        views.mkdir(parents=True, exist_ok=True)
        for file, render in (("capability-map.md", render_capability_map), ("value-streams.md", render_value_streams), ("ownership.md", render_ownership), ("motivation-trace.md", render_motivation_trace), ("gap-analysis.md", render_gap_analysis)):
            write(file, render(model, pack))
        if any(el["type"] in IMPLEMENTATION_VIEW_TYPES for el in model.elements.values()):
            for file, render in (("roadmap.md", render_roadmap), ("gaps.md", render_gaps)):
                write(file, render(model, pack))
        if has_attributes(model):
            write("attributes.md", render_attributes(model, pack))
        if has_assessed_gaps(model, pack):
            write("operating-model.md", render_operating_model(model, pack, any(d.slug == OPERATING_MODEL_DIAGRAM for d in diagrams)))
        if has_traceability(model, pack):
            write("traceability.md", render_traceability(model, pack))
        if has_applications(model, pack) or any(own_zone(el) for el in model.elements.values()):
            write("portfolio-time.md", render_portfolio_time(model, pack))
        if has_business_case(model):
            write("business-case.md", render_business_case(model, pack))
        if change_requests(model):
            write("change-requests.md", render_change_requests(model, pack))
        for view in pack.views:
            if any(matches(el, view["rows"], pack) for el in model.elements.values()):
                write(view["file"], render_pack_view(model, pack, view))
        if model.initiative:
            result["initiative"] = model.initiative
        if diagrams_module is not None:
            plain = initiative_stamp(model.initiative).strip("_").replace("`", "") if model.initiative else None
            written += diagrams_module.write_diagrams(views, diagrams, stamped, plain)
            result["diagrams"] = [d.slug for d in diagrams]
    except OSError as exc:
        raise InputError(f"cannot write views in {views}: {exc}") from exc
    print(json.dumps(result, indent=2))
    return 0


@lru_cache(maxsize=1)
def load_diagrams_module():
    """aea_diagrams.py beside this script, or None when an older install lacks it."""
    if not DIAGRAMS_SCRIPT.is_file():
        return None
    spec = importlib.util.spec_from_file_location("aea_diagrams", DIAGRAMS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their annotations through sys.modules
    spec.loader.exec_module(module)
    return module


def diagram_core() -> SimpleNamespace:
    """This module's helpers and constants, handed to aea_diagrams so it never imports this script."""
    return SimpleNamespace(**globals())


def build_diagrams(model: Model, pack: RulePack) -> list:
    """Every phase-appropriate diagram for the model (aea_diagrams.Diagram: slug, title, phase, summary, mermaid,
    svg); the entry point for publishers. Empty when aea_diagrams.py is missing."""
    module = load_diagrams_module()
    return module.build_diagrams(model, pack, diagram_core()) if module else []


# ---------------------------------------------------------------- publish and handoff


@lru_cache(maxsize=1)
def load_publish_module():
    """aea_publish.py beside this script; publish and handoff refuse without it."""
    if not PUBLISH_SCRIPT.is_file():
        raise InputError(f"{PUBLISH_SCRIPT.name} is not beside {Path(__file__).name}; reinstall the aea module to publish")
    if load_diagrams_module() is None:
        raise InputError(f"{DIAGRAMS_SCRIPT.name} is not beside {Path(__file__).name}; reinstall the aea module to publish")
    spec = importlib.util.spec_from_file_location("aea_publish", PUBLISH_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_for_publishing(args):
    """The model and rule pack (cut to `--initiative` when given), refused on schema errors like `render`; with the publish module."""
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        return None, None, None, findings, {"ok": False, "reason": "the model has schema errors; fix them before publishing", "findings": errors}
    return pack, model, load_publish_module(), findings, None


def model_label(args, model: Model) -> str:
    """--name, else the repository folder's name, or its parent's when the folder is just `architecture`."""
    if args.name:
        return args.name
    folder = Path(model.repository).resolve()
    label = (folder.parent.name if folder.name.lower() in ("architecture", "architecture-repository", "model") else folder.name).replace("-", " ").replace("_", " ").strip()
    return (label[:1].upper() + label[1:]) if label else "Enterprise architecture model"


def run_publish(args) -> int:
    pack, model, publisher, findings, refusal = load_for_publishing(args)
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    phase = latest_phase(model, pack)
    gates = gate_readiness(model, pack, base_findings=findings)
    prior = run_checks(model, pack, phase, findings)
    gap_types = pack.gap_types()
    gaps = {status: sum(1 for el in model.elements.values() if el.get("gap") == status) for status in GAP_STATUSES}
    gaps["not_assessed"] = sum(1 for el in model.elements.values() if el.get("gap") is None and el["type"] in gap_types)
    check = {"phase": phase, "findings": findings, "prior_phase_findings": prior, "gaps": gaps, "gates": gates,
             "counts": {**{s: sum(1 for f in findings if f["severity"] == s) for s in ("error", "warning", "info")},
                        "unverified_rules_in_pack": sum(1 for _, entry in pack.entries() if entry["status"] == "unverified")}}
    drift, snapshot = None, Path(args.repository) / "views" / ".snapshot.json"
    if snapshot.is_file():
        try:
            before = json.loads(snapshot.read_text(encoding="utf-8"))
            drift = state_changes(scoped_state(before, model) if model.initiative else before, state_of(model))
            drift["_taken"] = before.get("taken") or "the last snapshot"
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError):
            drift = None
    packs = tuple(publisher.PACKS) if args.pack == "all" else (args.pack,)
    out = Path(args.out) if args.out else initiative_folder(Path(args.repository) / "publish", model)
    try:
        result = publisher.publish(model, pack, diagram_core(), load_diagrams_module(), out, packs, check, drift, model_label(args, model),
                                   rasterizer=args.rasterizer, pdf=args.pdf, initiative=model.initiative)
    except publisher.PublishError as exc:
        raise InputError(str(exc)) from exc
    except OSError as exc:
        raise InputError(f"cannot write the packs in {out}: {exc}") from exc
    result["check"] = {"phase": phase, **check["counts"]}
    result["gate_readiness"] = {"ok": gates["ok"], "current_gate": gates["current_gate"], **{g["gate"]: g["status"] for g in gates["gates"]}}
    if model.initiative:
        result["initiative"] = model.initiative
    print(json.dumps(result, indent=2))
    return 0


def run_handoff(args) -> int:
    target = getattr(args, "target", None)
    if target == "ba" or (target == "pm" and not (args.work_package or args.all or args.list)):
        return run_guardrails(args)
    pack, model, publisher, findings, refusal = load_for_publishing(args)
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    model = scope_to_tailoring(model, pack)
    available = publisher.list_work_packages(model, pack, diagram_core(), load_diagrams_module())
    scoped = {"initiative": model.initiative} if model.initiative else {}
    if tailoring_summary(model):
        scoped["tailoring"] = tailoring_summary(model)
    if args.list:
        print(json.dumps({"ok": True, **scoped, "work_packages": available}, indent=2))
        return 0
    if not available:
        raise InputError(f"initiative {model.initiative['id']!r} holds no Work Package; tag one with it, or leave out --initiative" if model.initiative
                         else "the model holds no Work Package yet; run Phases E and F (aea-phase-ef-migration) first")
    wanted = [w["id"] for w in available] if args.all else [args.work_package]
    unknown = [w for w in wanted if w not in {x["id"] for x in available}]
    if unknown:
        where = f"initiative {model.initiative['id']!r}" if model.initiative else "the model"
        raise InputError(f"{', '.join(map(repr, unknown))} is not a Work Package in {where}; it holds {', '.join(w['id'] for w in available)}")
    out = Path(args.out) if args.out else initiative_folder(Path(args.repository) / "handoff", model)
    if out.suffix.lower() == ".md" and len(wanted) != 1:
        raise InputError(f"--out {args.out} names one Markdown file, but --all writes a handoff for each work package; give --out a folder")
    try:
        result = publisher.handoff(model, pack, diagram_core(), load_diagrams_module(), out, wanted, model_label(args, model),
                                   rasterizer=args.rasterizer, pdf=args.pdf, docx=not args.markdown_only, initiative=model.initiative,
                                   target=target)
    except publisher.PublishError as exc:
        raise InputError(str(exc)) from exc
    except OSError as exc:
        raise InputError(f"cannot write the handoff in {out}: {exc}") from exc
    result.update(scoped)
    print(json.dumps(result, indent=2))
    return 0


# ---------------------------------------------------------------- rules


def run_rules(args) -> int:
    pack = load_pack(args.rule_pack)
    path = pack.path
    if args.entities:
        result = {
            "rule_pack": str(path),
            "entities": [{"id": e["id"], "togaf": e["togaf"], "archimate": e["archimate"], "layer": e["layer"]} for e in pack.elements.values()],
            "unmapped": [{"id": e["id"], "togaf": e["togaf"], "model_as": e["model_as"]} for e in pack.unmapped.values()],
        }
    else:
        status = "unverified" if args.unverified else args.status
        entries = [{"section": section, **entry} for section, entry in pack.entries() if status is None or entry["status"] == status]
        result = {"rule_pack": str(path), "count": len(entries), "entries": entries}
    print(json.dumps(with_pack_warning(result, pack), indent=2))
    return 0


# ---------------------------------------------------------------- snapshot and diff


def element_digest(element: dict) -> str:
    """Fingerprint of everything written for an element, so `diff` sees any edit, not just a rename."""
    content = {k: v for k, v in element.items() if not k.startswith("_")}
    return hashlib.sha1(json.dumps(content, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def model_state(repository: str, rule_pack: str | None, allow_missing: bool = False) -> dict:
    _, model, _ = load(repository, rule_pack, allow_missing)
    return state_of(model)


def scoped_state(before: dict, model: Model) -> dict:
    """A whole-repository snapshot cut to a scoped model's view: its elements in scope, plus those the whole model no
    longer holds (removed since); relationships among those. Other initiatives' elements then read as unchanged, not removed."""
    whole = model.full or model
    keep = lambda eid: eid in model.elements or eid not in whole.elements
    cut = {**before, "elements": {e: v for e, v in (before.get("elements") or {}).items() if keep(e)}}
    if "relationships" in before:
        out_of_scope = {relationship_key(r) for r in state_of(whole)["relationships"]} - {relationship_key(r) for r in state_of(model)["relationships"]}
        cut["relationships"] = [r for r in before["relationships"] if keep(r.get("source")) and keep(r.get("target")) and relationship_key(r) not in out_of_scope]
    return cut


def change_ref_of(item: dict) -> str | None:
    """The change request an element or relationship is attributed to: `change_ref` at the top level, else
    `attributes.change_ref`; None when neither is stated."""
    value = item.get("change_ref")
    if value in (None, ""):
        value = attributes_of(item).get("change_ref")
    if value in (None, ""):
        return None
    return str(value).strip() or None


def with_change_ref(entry: dict, item: dict) -> dict:
    """`entry` with the item's `change_ref` added when it has one (snapshots without any stay as before)."""
    ref = change_ref_of(item)
    return {**entry, "change_ref": ref} if ref else entry


def state_of(model: Model) -> dict:
    return {
        "elements": {e: with_change_ref({"name": el.get("name", ""), "type": el["type"], "file": el["_file"], "layer": el["_layer"], "gap": el.get("gap"), "digest": element_digest(el)}, el) for e, el in model.elements.items()},
        "open_questions": [{"about": q["about"], "question": q["question"], "owner": q.get("owner")} for q in model.open_questions],
        "relationships": sorted((with_change_ref({"source": r["source"], "type": r["type"], "target": r["target"], "label": r.get("label"), "access": r.get("access"), "layer": r["_layer"]}, r) for r in model.relationships), key=relationship_key),
        "material": aea_adr.material_state(model),  # v2.1: trust_zone, lifecycle and sunset, for diff's material changes
    }


def relationship_key(rel: dict) -> tuple:
    return (rel["source"], rel["type"], rel["target"], rel.get("label") or "", rel.get("access") or "", rel["layer"])


def relationship_text(rel: dict) -> str:
    return f"{rel['source']} -[{rel['type']}{':' + rel['label'] if rel.get('label') else ''}]-> {rel['target']}"


def run_snapshot(args) -> int:
    state = model_state(args.repository, args.rule_pack, allow_missing=True)
    try:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(state, indent=2), encoding="utf-8", newline="\n")
    except OSError as exc:
        raise InputError(f"cannot write snapshot {args.out}: {exc}") from exc
    print(json.dumps({"ok": True, "snapshot": args.out, "elements": len(state["elements"]), "open_questions": len(state["open_questions"])}))
    return 0


# ---------------------------------------------------------------- promote (target becomes the new baseline)

CHANGE_GAPS = ("new", "enhanced", "eliminated")
PROMOTE_HISTORY = "history"  # <repository>/history/pre-promote-<timestamp>/ holds the model before each promotion


def model_from_files(repository: Path, files: dict, manifest, pack: RulePack, findings: list) -> Model:
    """A Model indexed from in-memory layer files and manifest, as `load` would read them from disk."""
    model = object.__new__(Model)
    model.repository, model.files, model.manifest = repository, files, manifest
    model.elements, model.relationships, model.open_questions, model.initiatives = {}, [], [], {}
    model.adrs = []
    model.processes = []
    model.initiative, model.full = None, None
    model.tailoring = default_tailoring()
    model.schema_version, model.includes = {"value": LEGACY_SCHEMA_VERSION, "declared": False}, []
    model.index(findings, pack)
    return model


def change_plateau(model: Model, pack: RulePack, eid: str, sequence: list[str], holds: dict, baseline: str | None, placed: dict) -> str | None:
    """The Plateau where the change to `eid` lands: where the Plateaus hold it (`arrival_plateau`), or else the latest
    Plateau a Work Package delivering it completes towards."""
    arrival = arrival_plateau(model, eid, sequence, holds, baseline)
    if arrival:
        return arrival
    rank = {p: i for i, p in enumerate(sequence)}
    reached = [placed.get(wp) for wp in model.elements if of_type(model, pack, wp, "Work Package") and eid in {e for e, _ in realized_by_work_package(model, pack, wp)}]
    reached = [p for p in reached if p]
    return max(reached, key=rank.get) if reached else None


def promotion_scope(model: Model, pack: RulePack, initiative: str | None, plateau: str | None) -> tuple[list[str], list[dict]]:
    """The elements whose change is promoted (`gap` new, enhanced or eliminated; implementation and migration elements
    never), and those left out with the reason: another initiative's, or landing after `--plateau`."""
    touches = initiative_touches(model, pack) if initiative else {}
    sequence = plateau_sequence(model, pack)
    rank = {p: i for i, p in enumerate(sequence)}
    if plateau:
        holds = {p: set(targets(model, pack, p, ("aggregation", "composition"))) for p in sequence}
        baseline, placed = baseline_plateau(model, pack, sequence, holds), work_package_plateaus(model, pack, sequence)
    chosen, held_back = [], []
    for eid, el in model.elements.items():
        if el.get("gap") not in CHANGE_GAPS or archimate_type(el, pack) in IMPLEMENTATION_TYPES:
            continue
        if el.get("_included"):
            held_back.append({"id": eid, "gap": el["gap"], "reason": f"read-only upstream element (include `{el['_included']}`); promote it in its own repository"})
            continue
        if initiative and initiative not in initiatives_of(el) and initiative not in touches.get(eid, {}):
            continue
        tags = initiatives_of(el)
        if not initiative and tags and all(initiative_status(model, i) == "proposed" for i in tags):
            held_back.append({"id": eid, "gap": el["gap"], "reason": f"belongs only to proposed initiative{'s' if len(tags) > 1 else ''} {', '.join(tags)}"})
            continue
        if plateau:
            lands = change_plateau(model, pack, eid, sequence, holds, baseline, placed)
            if lands is None or rank[lands] > rank[plateau]:
                held_back.append({"id": eid, "gap": el["gap"], "reason": f"lands on Plateau `{lands}`, after `{plateau}`" if lands else "no Plateau or Work Package places it"})
                continue
        chosen.append(eid)
    return chosen, held_back


def plan_promotion(model: Model, pack: RulePack, initiative: str | None, plateau: str | None) -> dict:
    """The new layer files and manifest after promoting, plus what changes: elements made baseline or retired,
    relationships and open questions removed with retired elements, tags stripped, and the initiative's status."""
    import copy
    files, manifest = copy.deepcopy(model.files), copy.deepcopy(model.manifest)
    chosen, held_back = promotion_scope(model, pack, initiative, plateau)
    raw = {}  # element id -> its dict in the copied files
    for layer, data in files.items():
        for item in (data.get("elements") or []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                raw.setdefault(item["id"], (layer, item))
    retired = {e for e in chosen if model.elements[e]["gap"] == "eliminated"}
    plan = {"baseline": [], "retired": [], "relationships_removed": [], "relationships_promoted": [], "open_questions_removed": [], "held_back": held_back, "changed_files": set()}
    for eid in chosen:
        layer, item = raw[eid]
        entry = {"id": eid, "name": name(model, eid), "type": item["type"], "file": f"model/{layer}.yaml", "gap": item["gap"]}
        if initiatives_of(item):
            entry["initiatives_cleared"] = initiatives_of(item)
        plan["changed_files"].add(layer)
        if eid in retired:
            files[layer]["elements"] = [x for x in files[layer]["elements"] if x is not item]
            plan["retired"].append(entry)
            continue
        for key in ("gap", "gap_note", *INITIATIVE_KEYS):
            item.pop(key, None)
        values = item.get("attributes")
        if isinstance(values, dict) and "target_maturity" in values:
            entry["maturity"] = {"from": values.get("baseline_maturity"), "to": values["target_maturity"]}
            values["baseline_maturity"] = values.pop("target_maturity")
        plan["baseline"].append(entry)
    implementation = {e for e, el in model.elements.items() if archimate_type(el, pack) in IMPLEMENTATION_TYPES}
    shared_after = lambda e: e in raw and e not in retired and e not in implementation and not initiatives_of(raw[e][1])
    for layer, data in files.items():
        if not isinstance(data, dict):
            continue
        kept = []
        for r in data.get("relationships") or []:
            if not isinstance(r, dict):
                kept.append(r)
                continue
            text = f"{r.get('source')} -[{r.get('type')}{':' + str(r['label']) if r.get('label') else ''}]-> {r.get('target')}"
            if r.get("source") in retired or r.get("target") in retired:
                plan["relationships_removed"].append({"relationship": text, "file": f"model/{layer}.yaml"})
                plan["changed_files"].add(layer)
                continue
            tags = initiatives_of(r)
            if tags and (initiative is None or initiative in tags) and shared_after(r.get("source")) and shared_after(r.get("target")) \
                    and (r.get("source") in chosen or r.get("target") in chosen):
                for key in INITIATIVE_KEYS:
                    r.pop(key, None)
                plan["relationships_promoted"].append({"relationship": text, "file": f"model/{layer}.yaml", "initiatives_cleared": tags})
                plan["changed_files"].add(layer)
            kept.append(r)
        if "relationships" in data:
            data["relationships"] = kept
        questions = []
        for q in data.get("open_questions") or []:
            if isinstance(q, dict) and q.get("about") in retired:
                plan["open_questions_removed"].append({"about": q["about"], "question": q.get("question", ""), "file": f"model/{layer}.yaml"})
                plan["changed_files"].add(layer)
                continue
            questions.append(q)
        if "open_questions" in data:
            data["open_questions"] = questions
    if initiative:
        remaining = held_back
        status_before = initiative_status(model, initiative) if initiative in model.initiatives else None
        plan["initiative"] = {"id": initiative, "status_before": status_before, "status_after": status_before}
        if initiative not in model.initiatives:
            plan["initiative"]["notice"] = f"{initiative!r} is not in a {MANIFEST_FILE} registry; no status to update"
        elif remaining:
            plan["initiative"]["notice"] = f"{len(remaining)} of its changes land after Plateau `{plateau}`; its status stays {status_before}"
        elif status_before != "completed":
            for entry in manifest.get("initiatives") or []:
                if isinstance(entry, dict) and entry.get("id") == initiative:
                    entry["status"] = "completed"
            plan["initiative"]["status_after"] = "completed"
            plan["manifest_changed"] = True
    plan["changed_files"] = sorted(plan["changed_files"])
    plan["files"], plan["manifest"] = files, manifest
    return plan


class PromoteDumper(yaml.SafeDumper):
    """Block-style YAML with lists indented under their key, as the model files are written by hand."""

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def dump_yaml(data) -> str:
    return yaml.dump(data, Dumper=PromoteDumper, sort_keys=False, allow_unicode=True, default_flow_style=False, width=1000)


def promotion_markdown(result: dict) -> str:
    scope = ", ".join(filter(None, [f"initiative `{result['initiative']['id']}`" if result.get("initiative") else None,
                                    f"up to Plateau `{result['plateau']}`" if result.get("plateau") else None])) or "the whole repository"
    s = result["summary"]
    lines = ["# Target-to-baseline promotion", "", "_Generated by `aea_model.py promote`. The pre-promotion model is kept in the snapshot folder._", "",
             f"- Scope: {scope}", f"- Mode: {'dry run (nothing written)' if result['dry_run'] else 'applied'}",
             f"- Taken: {result['taken']}"]
    if result.get("snapshot"):
        lines.append(f"- Snapshot: `{result['snapshot']}`")
    lines += [f"- Result: {s['baseline']} element{'s' if s['baseline'] != 1 else ''} made baseline, {s['retired']} retired, "
              f"{s['relationships_removed']} relationship{'s' if s['relationships_removed'] != 1 else ''} removed with them, "
              f"{s['relationships_promoted']} relationship{'s' if s['relationships_promoted'] != 1 else ''} made shared, "
              f"{s['open_questions_removed']} open question{'s' if s['open_questions_removed'] != 1 else ''} closed with them",
              f"- Check after promotion: {result['check']['error']} errors, {result['check']['warning']} warnings"]
    if result.get("initiative"):
        i = result["initiative"]
        lines.append(f"- Initiative status: {i.get('status_before') or 'not registered'} → {i.get('status_after') or 'not registered'}" + (f" ({i['notice']})" if i.get("notice") else ""))
    sections = (("Made baseline", "baseline", lambda e: f"| `{e['id']}` | {cell_text(e['name'])} | {e['type']} | {e['gap']} | " + "; ".join(filter(None, [
                    f"maturity {e['maturity']['from']} → {e['maturity']['to']}" if e.get("maturity") else "",
                    f"initiative tags cleared: {', '.join(e['initiatives_cleared'])}" if e.get("initiatives_cleared") else ""])) + " |"),
                ("Retired and removed", "retired", lambda e: f"| `{e['id']}` | {cell_text(e['name'])} | {e['type']} | {e['gap']} | removed from {e['file']} |"))
    for title, key, row in sections:
        lines += ["", f"## {title}", ""]
        lines += ["| Id | Name | Type | Gap | Note |", "|---|---|---|---|---|"] + [row(e) for e in result[key]] if result[key] else ["None."]
    for title, key in (("Relationships removed with retired elements", "relationships_removed"), ("Relationships made shared", "relationships_promoted")):
        if result[key]:
            lines += ["", f"## {title}", ""] + [f"- `{r['relationship']}` ({r['file']})" for r in result[key]]
    if result["open_questions_removed"]:
        lines += ["", "## Open questions closed with retired elements", ""] + [f"- `{q['about']}`: {q['question']}" for q in result["open_questions_removed"]]
    if result["held_back"]:
        lines += ["", "## Held back", ""] + [f"- `{h['id']}` ({h['gap']}): {h['reason']}" for h in result["held_back"]]
    return "\n".join(lines) + "\n"


def run_promote(args) -> int:
    import datetime as dt
    import shutil
    repository = Path(args.repository)
    pack, model, findings = load(args.repository, args.rule_pack)
    if not (repository / "model").is_dir():
        raise InputError(f"no model folder at {repository / 'model'}")
    run_checks(model, pack, None, findings)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model fails `check` before promotion; fix it first", "findings": errors}, indent=2))
        return 1
    if args.initiative:
        resolve_initiative(model, args.initiative)
    if args.plateau and not (args.plateau in model.elements and of_type(model, pack, args.plateau, "Plateau")):
        raise InputError(f"--plateau {args.plateau!r} is not a Plateau in the model; it holds {', '.join(plateau_sequence(model, pack)) or 'none'}")
    plan = plan_promotion(model, pack, args.initiative, args.plateau)
    after_findings: list = []
    promoted = model_from_files(repository, plan["files"], plan["manifest"], pack, after_findings)
    run_checks(promoted, pack, None, after_findings)
    counts = {s: sum(1 for f in after_findings if f["severity"] == s) for s in ("error", "warning", "info")}
    now = dt.datetime.now(dt.timezone.utc)
    result = {"ok": counts["error"] == 0, "dry_run": bool(args.dry_run), "taken": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
              **({"initiative": plan["initiative"]} if args.initiative else {}), **({"plateau": args.plateau} if args.plateau else {}),
              "summary": {k: len(plan[k]) for k in ("baseline", "retired", "relationships_removed", "relationships_promoted", "open_questions_removed", "held_back")},
              "changed_files": [f"model/{layer}.yaml" for layer in plan["changed_files"]] + ([MANIFEST_FILE] if plan.get("manifest_changed") else []),
              **{k: plan[k] for k in ("baseline", "retired", "relationships_removed", "relationships_promoted", "open_questions_removed", "held_back")},
              "check": counts}
    if counts["error"]:
        result["reason"] = "the promoted model would fail `check`; nothing was written"
        result["findings"] = [f for f in after_findings if f["severity"] == "error"]
        print(json.dumps(result, indent=2))
        return 1
    if not result["changed_files"]:
        result["notice"] = "nothing to promote: no element in scope is new, enhanced or eliminated; nothing was written"
    elif not args.dry_run:
        folder = Path(args.snapshot_dir) if args.snapshot_dir else repository / PROMOTE_HISTORY / f"pre-promote-{now.strftime('%Y%m%dT%H%M%SZ')}"
        suffix = 2
        base_folder = folder
        while folder.exists() and any(folder.iterdir()):
            folder, suffix = base_folder.with_name(f"{base_folder.name}-{suffix}"), suffix + 1
        result["snapshot"] = str(folder)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copytree(repository / "model", folder / "model", dirs_exist_ok=True)
            if (repository / MANIFEST_FILE).is_file():
                shutil.copy2(repository / MANIFEST_FILE, folder / MANIFEST_FILE)
            (folder / "model-state.json").write_text(json.dumps(state_of(model), indent=2), encoding="utf-8", newline="\n")
            for layer in plan["changed_files"]:
                (repository / "model" / f"{layer}.yaml").write_text(dump_yaml(plan["files"][layer]), encoding="utf-8", newline="\n")
            if plan.get("manifest_changed"):
                (repository / MANIFEST_FILE).write_text(dump_yaml(plan["manifest"]), encoding="utf-8", newline="\n")
            (folder / "promotion-summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8", newline="\n")
            (folder / "promotion-summary.md").write_text(promotion_markdown(result), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise InputError(f"cannot write the promotion (snapshot in {folder}): {exc}") from exc
    if args.report:
        try:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
            Path(args.report).write_text(promotion_markdown(result), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise InputError(f"cannot write report {args.report}: {exc}") from exc
        result["report"] = args.report
    print(json.dumps(result, indent=2))
    return 0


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
        raise InputError(f"cannot read vision {args.vision}: {exc}") from exc
    labels, duplicates, missing_sections, decisions, unparsed = vision_items(text)
    _, model, findings = load(args.repository, args.rule_pack)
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


def layer_file(layer: str, pack: RulePack) -> str:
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
    pack = load_pack(args.rule_pack)
    repository = Path(args.repository)
    layers = [s.strip() for s in args.layers.split(",") if s.strip()] if args.layers else list(pack.layers)
    unknown = [layer for layer in layers if layer not in pack.layers]
    if unknown or not layers:
        raise InputError(f"--layers {', '.join(unknown) or '(none)'}: not a layer in the rule pack; it defines {', '.join(pack.layers)}")
    if repository.exists() and not repository.is_dir():
        raise InputError(f"{repository} exists and is not a folder")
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
        raise InputError(f"cannot scaffold {repository}: {exc}") from exc
    result = {"ok": True, "repository": str(repository), "rule_pack": str(pack.path), "created": created, "kept": kept,
              "folders": [str(repository / f) for f in ("model", "views", "docs")]}
    if args.with_routing_rule:
        workspace = Path(args.workspace) if args.workspace else repository.resolve().parent
        result["routing_rule"] = install_routing_rule(workspace, repository, args.with_routing_rule)
    with_pack_warning(result, pack)
    print(json.dumps(result, indent=2))
    return 0


# ---------------------------------------------------------------- rule pack migration (v1.6)

MIGRATION_CONFIG = Path("_bmad") / "config.toml"
# A `rule_pack` key (bare, dotted as modules.aea.rule_pack, or quoted) in TOML (`=`) or YAML (`:`), whose value names the old pack.
RULE_PACK_LINE = re.compile(r"""^(?P<key>\s*(?:[\w"'-]+\.)*["']?rule_pack["']?\s*[=:]\s*)(?P<value>.*)$""")


def resolve_reference(value: str, workspace: Path, base: Path) -> Path | None:
    """The file a `rule_pack` value names, with {project-root} read as the workspace and a relative path read from `base`
    (the folder of the file holding it); None for an unresolved placeholder."""
    text = value.replace("{project-root}", str(workspace))
    if "{" in text:
        return None
    path = Path(text)
    return path if path.is_absolute() else base / path


def migrate_file(path: Path, workspace: Path, base: Path, dry_run: bool) -> dict | None:
    """Rewrites each legacy rule-pack reference in one file, line by line, so comments and layout are kept. None when nothing changes."""
    try:
        text = path.read_bytes().decode("utf-8")  # bytes, so CRLF line endings are kept as they are
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    lines, changes = text.splitlines(keepends=True), []
    for n, line in enumerate(lines, 1):
        body = line.rstrip("\r\n")
        m = RULE_PACK_LINE.match(body)
        if not m or LEGACY_RULE_PACK_NAME not in m.group("value"):
            continue
        value = m.group("value").replace(LEGACY_RULE_PACK_NAME, DEFAULT_RULE_PACK.name)
        lines[n - 1] = m.group("key") + value + line[len(body):]
        reference = re.match(r"""\s*["']?([^"'#]*)""", value).group(1).strip()
        target = resolve_reference(reference, workspace, base)
        changes.append({"line": n, "from": body.strip(), "to": (m.group("key") + value).strip(), "rule_pack": reference,
                        **({"target_exists": target.is_file()} if target is not None else {})})
    if not changes:
        return None
    if not dry_run:
        try:
            path.write_bytes("".join(lines).encode("utf-8"))
        except OSError as exc:
            raise InputError(f"cannot write {path}: {exc}") from exc
    return {"file": str(path), "changes": changes}


def run_migrate_rules(args) -> int:
    workspace = Path(args.workspace)
    if not workspace.is_dir():
        raise InputError(f"no workspace folder at {workspace}")
    repository = Path(args.repository) if args.repository else workspace / "architecture"
    candidates = {workspace / MIGRATION_CONFIG: workspace, repository / MANIFEST_FILE: repository}  # relative paths read from the workspace, or the repository
    result = {"ok": True, "dry_run": bool(args.dry_run), "workspace": str(workspace), "scanned": [], "missing": [], "updated": [], "unchanged": [], "warnings": []}
    for path, base in candidates.items():
        if not path.is_file():
            result["missing"].append(str(path))
            continue
        result["scanned"].append(str(path))
        migrated = migrate_file(path, workspace, base, args.dry_run)
        if migrated:
            result["updated"].append(migrated)
            for change in migrated["changes"]:
                if change.get("target_exists") is False:
                    old = resolve_reference(change["rule_pack"], workspace, base).with_name(LEGACY_RULE_PACK_NAME)
                    result["warnings"].append({"code": "rule-pack-target-missing", "file": migrated["file"], "line": change["line"], "rule_pack": change["rule_pack"],
                                               "action": f"rename your tailored copy {old} to {DEFAULT_RULE_PACK.name}" if old.is_file() else
                                               f"point it at {DEFAULT_RULE_PACK.name} where the aea module is installed (_bmad/aea/scripts/)"})
        else:
            result["unchanged"].append(str(path))
    if getattr(args, "extract_custom", None) is not None:
        sources = [Path(args.extract_custom)] if args.extract_custom else legacy_pack_sources(result, workspace, repository)
        if not sources:
            raise InputError(f"--extract-custom found no legacy {LEGACY_RULE_PACK_NAME} beside a rule_pack reference in {MIGRATION_CONFIG} "
                             f"or {MANIFEST_FILE}, nor at {workspace / '_bmad' / 'aea' / LEGACY_RULE_PACK_NAME}; pass its path: --extract-custom <pack.yaml>")
        result["extract"] = extract_custom_rules(sources[0], getattr(args, "out", None), args.dry_run)
        if not result["extract"]["valid"]:
            result["ok"] = False
    if not result["warnings"]:
        del result["warnings"]
    result["summary"] = {"files_updated": len(result["updated"]), "references_rewritten": sum(len(u["changes"]) for u in result["updated"])}
    if "extract" in result:
        result["summary"].update({k: len(result["extract"][k]) for k in ("house_rules", "custom_rules", "entity_aliases")})
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


# ---------------------------------------------------------------- house-rule extraction (v2.0, migrate-rules --extract-custom)

ENTITY_ALIASES_KEY = "entity_aliases"  # optional top-level rule pack map: an organisation's name for an entity -> its TOGAF® entity
ENTRY_ALIAS_KEYS = ("aliases", "alias", "synonyms")  # the same on a legacy element entry: other names for its `togaf` entity
LEGACY_ALIAS_SECTIONS = ("entity_aliases", "aliases", "custom_entities", "entity_mappings")  # top-level alias maps in legacy packs
RULE_SERIES = {"elements": "E", "relationships": "R"}  # phase checks are G
RULE_BOOKKEEPING = ("id", "status", "rationale", "verified_via", "verified_by", "verified_on", "house_rule") + LEGACY_RULE_KEYS + ENTRY_ALIAS_KEYS


def parse_entity_aliases(value, pack: "RulePack", path: Path) -> dict[str, str]:
    """`entity_aliases`: {alias: TOGAF® entity}, each entity mapped (or listed as model_as) by the pack. Absent: {}."""
    if value is None:
        return {}
    if not isinstance(value, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in value.items()):
        raise InputError(f"rule pack {path}: `{ENTITY_ALIASES_KEY}` must map an alias to a TOGAF® entity name")
    unknown = sorted(v for v in set(value.values()) if v not in pack.elements and v not in pack.unmapped)
    if unknown:
        raise InputError(f"rule pack {path}: `{ENTITY_ALIASES_KEY}` names {', '.join(map(repr, unknown))}, not a TOGAF® entity in the pack")
    return dict(value)


def legacy_pack_sources(result: dict, workspace: Path, repository: Path) -> list[Path]:
    """The legacy-named packs `migrate-rules` can extract from: beside each rule_pack reference it rewrote or scanned,
    then <workspace>/_bmad/aea/; existing files only, without repeats."""
    found = []
    for update in result["updated"]:
        base = workspace if Path(update["file"]).name == MIGRATION_CONFIG.name else repository
        for change in update["changes"]:
            target = resolve_reference(change["rule_pack"], workspace, base)
            if target is not None:
                found.append(target.with_name(LEGACY_RULE_PACK_NAME))
    found.append(workspace / "_bmad" / "aea" / LEGACY_RULE_PACK_NAME)
    return [p for p in dict.fromkeys(found) if p.is_file()]


def raw_rule_entries(data: dict) -> list[tuple[str, dict]]:
    """(section, entry) for every rule of a raw rule pack mapping: elements, relationships, then each phase's
    `forbidden` and `completeness` checks (section `phases.<phase>.<kind>`); entries that are not mappings are skipped."""
    found = [(section, e) for section in ("elements", "relationships") for e in (data.get(section) or []) if isinstance(e, dict)]
    for phase, spec in (data.get("phases") or {}).items():
        if isinstance(spec, dict):
            found += [(f"phases.{phase}.{kind}", e) for kind in ("forbidden", "completeness") for e in (spec.get(kind) or []) if isinstance(e, dict)]
    return found


def rule_body(entry: dict) -> dict:
    """What a rule says, without its id, sign-off, legacy bookkeeping or aliases: two packs agree on a rule when this matches."""
    return {k: v for k, v in entry.items() if k not in RULE_BOOKKEEPING}


def is_house_rule(entry: dict) -> bool:
    """An organisation policy: `status: house-rule` (or house_rule), `verified_via: house-rule`, `house_rule: true`, or a
    legacy `decision` that says house rule."""
    status = str(entry.get("status") or "").strip().lower().replace("_", "-").replace(" ", "-")
    via = [str(v).strip().lower() for v in as_list(entry.get("verified_via"))]
    decision = entry.get("decision")
    return status == "house-rule" or "house-rule" in via or entry.get("house_rule") is True or \
        (isinstance(decision, str) and re.search(r"house[\s_-]*rule", decision, re.IGNORECASE) is not None)


def entry_aliases(entry: dict) -> list[str]:
    return [str(a).strip() for key in ENTRY_ALIAS_KEYS for a in as_list(entry.get(key) or []) if str(a).strip()]


def legacy_aliases(data: dict) -> dict[str, str]:
    """{alias: TOGAF® entity} from a legacy pack's top-level alias maps ({alias: entity}, or a list of {alias|name, togaf})
    and its element entries' `aliases`."""
    found = {}
    for key in LEGACY_ALIAS_SECTIONS:
        value = data.get(key)
        if isinstance(value, dict):
            found.update({str(k): str(v) for k, v in value.items() if isinstance(v, str)})
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict) and isinstance(item.get("togaf"), str):
                    for alias in as_list(item.get("alias") or item.get("aliases") or item.get("name") or []):
                        found[str(alias)] = item["togaf"]
    for section, entry in raw_rule_entries(data):
        if section == "elements" and isinstance(entry.get("togaf"), str):
            found.update({alias: entry["togaf"] for alias in entry_aliases(entry)})
    return {k: v for k, v in found.items() if k.strip() and k != v}


def current_schema_rule(entry: dict, house: bool, origin: str) -> tuple[dict, list[str]]:
    """The entry in the current rule pack schema, and what it still needs. A house rule keeps `status: house-rule` when it
    names who adopted it and when (`verified_by`, `verified_on`); a rule without that sign-off becomes `unverified`, as
    sign-off is never invented. Legacy keys are dropped; a missing `rationale` is drawn from the legacy `decision` or
    `citation`, else says where the rule came from."""
    rule = {"id": entry.get("id"), **rule_body(entry)}
    legacy_note = next((str(entry[k]).strip() for k in ("decision", "citation", "ref") if isinstance(entry.get(k), str) and entry[k].strip()), "")
    rationale = entry.get("rationale") if isinstance(entry.get("rationale"), str) and entry["rationale"].strip() else \
        (f"Carried over from {origin}: {legacy_note}." if legacy_note else f"Organisation rule carried over from {origin}; state its intent in one sentence.")
    needs = []
    signed = isinstance(entry.get("verified_by"), str) and entry["verified_by"].strip() and isinstance(entry.get("verified_on"), str) and DATE.match(entry["verified_on"])
    if house and signed:
        rule.update({"status": "house-rule", "rationale": rationale, "verified_via": "house-rule", "verified_by": entry["verified_by"], "verified_on": entry["verified_on"]})
    elif not house and entry.get("status") in RULE_STATUSES and not rule_problems({**entry, "id": "E01", "rationale": rationale}):
        rule.update({"status": entry["status"], "rationale": rationale, **{k: entry[k] for k in ("verified_via", "verified_by", "verified_on") if k in entry}})
    else:
        rule.update({"status": "unverified", "rationale": rationale})
        needs.append("house-rule sign-off: add verified_by and verified_on, then set status: house-rule and verified_via: house-rule" if house else
                     "sign-off: verify it, then set status, verified_via, verified_by and verified_on")
    if not entry.get("rationale"):
        needs.append("rationale: restate the rule's intent in one sentence")
    return rule, needs


def extract_custom_rules(source: Path, out: str | None, dry_run: bool) -> dict:
    """The organisation-specific content of a legacy or tailored rule pack, as an aea-rules.yaml overlay: house rules and
    rules the bundled pack does not hold (by what they say, not by id), in the current schema, with element ids kept
    unless the bundled pack uses them for another rule; plus `entity_aliases`. Checked by loading the bundled pack with
    the overlay merged in (same id replaces, new id appends); written to `out` as YAML unless `dry_run`."""
    data = load_yaml(source)
    if not isinstance(data, dict):
        raise InputError(f"rule pack {source} is not a mapping")
    bundled = load_yaml(DEFAULT_RULE_PACK)
    bundled_entries = raw_rule_entries(bundled)
    bodies = {(section, json.dumps(rule_body(e), sort_keys=True, default=str)) for section, e in bundled_entries}
    by_togaf = {e["togaf"]: e for section, e in bundled_entries if section == "elements" and isinstance(e.get("togaf"), str)}
    bundled_ids = {str(e.get("id")): (section, e) for section, e in bundled_entries}
    used_ids = set(bundled_ids)
    origin = source.name
    overlay = {"version": f"{bundled.get('version', '0')}+custom", "togaf": bundled.get("togaf"), "archimate": bundled.get("archimate"),
               "elements": [], "relationships": [], "phases": {}, ENTITY_ALIASES_KEY: {}}
    report = {"source": str(source), "house_rules": [], "custom_rules": [], "renumbered": [], "needs_signoff": [], "entity_aliases": [], "unresolved_aliases": []}
    for section, entry in raw_rule_entries(data):
        house = is_house_rule(entry)
        same = (section, json.dumps(rule_body(entry), sort_keys=True, default=str)) in bodies
        known_entity = section == "elements" and entry.get("togaf") in by_togaf
        if same or (known_entity and not house):
            continue  # the bundled pack already says this
        rule, needs = current_schema_rule(entry, house, origin)
        series = RULE_SERIES.get(section, "G")
        rid = str(rule.get("id") or "")
        if known_entity:
            rid = str(by_togaf[entry["togaf"]]["id"])  # a house rule remapping a bundled entity replaces the bundled entry
        elif not RULE_ID.match(rid) or rid[0] != series or rid in used_ids:
            new = f"{series}{max([int(i[1:]) for i in used_ids if RULE_ID.match(i) and i[0] == series] + [0]) + 1:02d}"
            report["renumbered"].append({"section": section, "from": rid or None, "to": new})
            rid = new
        used_ids.add(rid)
        rule["id"] = rid
        if section.startswith("phases."):
            _, phase, kind = section.split(".", 2)
            spec = overlay["phases"].setdefault(phase, {})
            if phase not in (bundled.get("phases") or {}):
                spec.update({k: v for k, v in (data["phases"][phase] or {}).items() if k not in ("forbidden", "completeness")})
            spec.setdefault(kind, []).append(rule)
        else:
            overlay[section].append(rule)
        line = {"id": rid, "section": section, **({"togaf": entry["togaf"]} if section == "elements" else {}), "status": rule["status"]}
        report["house_rules" if house else "custom_rules"].append(line)
        if needs:
            report["needs_signoff"].append({"id": rid, "section": section, "needs": needs})
    merged = merge_rule_overlay(bundled, overlay)
    entities = {e["togaf"] for section, e in raw_rule_entries(merged) if section == "elements" and isinstance(e.get("togaf"), str)}
    for alias, togaf in sorted(legacy_aliases(data).items()):
        if togaf in entities and alias not in entities:
            overlay[ENTITY_ALIASES_KEY][alias] = togaf
            report["entity_aliases"].append({"alias": alias, "togaf": togaf})
        else:
            report["unresolved_aliases"].append({"alias": alias, "togaf": togaf, "reason": "already a TOGAF® entity name" if alias in entities else "not a TOGAF® entity in the bundled pack or the extracted rules"})
    for key in ("elements", "relationships", "phases", ENTITY_ALIASES_KEY):
        if not overlay[key]:
            del overlay[key]
    merged = merge_rule_overlay(bundled, overlay)
    try:
        RulePack(merged, source)
        report["valid"] = True
    except InputError as exc:
        report.update({"valid": False, "error": str(exc)})
    report["overlay"] = overlay
    if out and not dry_run and report["valid"]:
        header = (f"# aea rule pack overlay: the organisation-specific rules and entity aliases `migrate-rules --extract-custom` found in\n"
                  f"# {origin}, in the aea-rules.yaml schema. Merge it into your tailored copy of aea-rules.yaml: an entry whose id is\n"
                  f"# already there replaces it, the rest are appended. Rules marked unverified still need their sign-off.\n\n")
        try:
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_text(header + yaml.safe_dump(overlay, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise InputError(f"cannot write {out}: {exc}") from exc
        report["written"] = str(out)
    return report


def merge_rule_overlay(base: dict, overlay: dict) -> dict:
    """`base` (a rule pack mapping, copied) with `overlay` merged in: in each rule list an entry with an id already there
    replaces it and the rest are appended; overlay phases the base lacks are added whole; `entity_aliases` are combined."""
    import copy
    merged = copy.deepcopy(base)

    def merge_list(target: list, extra: list):
        index = {str(e.get("id")): i for i, e in enumerate(target) if isinstance(e, dict)}
        for entry in extra:
            if str(entry.get("id")) in index:
                target[index[str(entry["id"])]] = entry
            else:
                target.append(entry)

    for section in ("elements", "relationships"):
        merged[section] = list(merged.get(section) or [])
        merge_list(merged[section], overlay.get(section) or [])
    phases = merged.setdefault("phases", {})
    for phase, spec in (overlay.get("phases") or {}).items():
        if phase not in phases:
            phases[phase] = copy.deepcopy(spec)
            continue
        for kind in ("forbidden", "completeness"):
            if spec.get(kind):
                phases[phase][kind] = list(phases[phase].get(kind) or [])
                merge_list(phases[phase][kind], spec[kind])
    if overlay.get(ENTITY_ALIASES_KEY):
        merged[ENTITY_ALIASES_KEY] = {**(merged.get(ENTITY_ALIASES_KEY) or {}), **overlay[ENTITY_ALIASES_KEY]}
    return merged


def run_schema(args) -> int:
    try:
        print(MODEL_SCHEMA.read_text(encoding="utf-8"), end="")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {MODEL_SCHEMA}: {exc}") from exc
    return 0


def run_diff(args) -> int:
    try:
        before = json.loads(Path(args.since).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read snapshot {args.since}: {exc}") from exc
    _, current, _ = load(args.repository, args.rule_pack)
    after = state_of(current)
    result = state_changes(before, after)
    material = detect_material_changes(before, after)
    if material or aea_adr.adrs_of(current):  # v2.1: extra keys only when there is something to say
        result["material_changes"] = material
        result["adrs_requiring_review"] = flag_adrs_for_review(current, before)
    b, a = before.get("elements", {}), after["elements"]
    tracked = "relationships" in before  # snapshots before 0.2.0 hold no relationships
    rels_before = {relationship_key(r): r for r in before.get("relationships", [])}
    rels_after = {relationship_key(r): r for r in after["relationships"]}
    if args.phase:
        pack = load_pack(args.rule_pack)
        require_phase(pack, args.phase)
        spec = pack.phases[args.phase]
        layers, types, append_only = spec["layers"], spec["types"], spec["append_only"]
        outside = lambda el: bool(layers) and (el["layer"] not in layers or (el["layer"] in types and el["type"] not in types[el["layer"]]))
        result["added_outside_phase"] = [e for e in result["added"] if outside(a[e["id"]])]
        touched = sorted({e["id"] for e in result["removed"]} | {e["id"] for key in ("renamed", "retyped", "gap_changes", "changed") for e in result[key]})
        # Elements this phase may not edit: outside its layers or types, or in a layer it may only append to.
        result["changed_outside_phase"] = [
            with_change_ref({"id": e, "type": (a.get(e) or b[e])["type"], "layer": (a.get(e) or b[e])["layer"], "removed": e not in a}, a.get(e) or b[e])
            for e in touched if layers and (outside(b.get(e) or a[e]) or (b.get(e) or a[e])["layer"] in append_only)
        ]
        if tracked:
            # Relationships this phase may not add or remove: outside its layers, unless an
            # `append_relationships` allowance lets it add that kind; any removal in an append-only layer.
            allowed = lambda r: any(r["layer"] == x["layer"] and r["type"] == x["type"] and (x.get("label") is None or r.get("label") == x["label"]) for x in spec["append_relationships"])
            result["relationships_outside_phase"] = [
                with_change_ref({"relationship": relationship_text(r), "layer": r["layer"], "removed": removed}, r)
                for removed, keys, pool in ((False, sorted(rels_after.keys() - rels_before.keys()), rels_after), (True, sorted(rels_before.keys() - rels_after.keys()), rels_before))
                for r in (pool[k] for k in keys)
                if layers and ((r["layer"] not in layers and (removed or not allowed(r))) or (removed and r["layer"] in append_only))
            ]
        if args.phase == "h":
            result["change_attribution"] = change_attribution(result)
    fmt = getattr(args, "format", None) or "json"
    text = {"json": lambda r: json.dumps(r, indent=2) + "\n", "text": diff_text, "md": diff_markdown}[fmt](result)
    out = getattr(args, "out", None)
    if not out:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        sys.stdout.write(text)
        return 0
    try:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise InputError(f"cannot write {out}: {exc}") from exc
    summary = {"ok": True, "format": fmt, "out": out, "counts": diff_counts(result)}
    if "change_attribution" in result:
        summary["change_attribution"] = result["change_attribution"]["counts"]
    print(json.dumps(summary, indent=2))
    return 0


def write_or_print(text: str, out: str | None, summary: dict) -> None:
    """`text` to stdout, or to `out` (folders made) with `summary` as one JSON line on stdout."""
    if not out:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        sys.stdout.write(text)
        return
    try:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise InputError(f"cannot write {out}: {exc}") from exc
    print(json.dumps(summary))


def run_pr_check(args) -> int:
    """`pr-check`: the CI gate (aea_ci.py). Exit 0 when it passes, 1 when it fails."""
    baseline = None
    if args.baseline:
        try:
            baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InputError(f"cannot read baseline snapshot {args.baseline}: {exc}") from exc
        if not isinstance(baseline, dict) or not isinstance(baseline.get("elements"), dict):
            raise InputError(f"baseline {args.baseline} is not a `snapshot` JSON file (no `elements` mapping)")
    pack, model, findings = load(args.repository, args.rule_pack)
    result = run_pr_check_core(model, pack, baseline_state=baseline, strict=args.strict, findings=findings)
    if args.format == "sarif":
        text = json.dumps(findings_to_sarif(result["findings"], tool_version=module_version(), repo_root=None), indent=2) + "\n"
    elif args.format == "text":
        text = aea_ci.pr_check_text(result)
    else:
        text = json.dumps(result, indent=2) + "\n"
    write_or_print(text, args.out, {"ok": result["ok"], "strict": result["strict"], "format": args.format, "out": args.out, "counts": result["counts"]})
    return 0 if result["ok"] else 1


def run_query(args) -> int:
    """`query --touches`: the size-capped context slice for the touched elements (aea_ci.py). Exit 0, or 1 when an id is unknown."""
    if args.max_bytes is not None and args.max_bytes <= 0:
        raise InputError("--max-bytes must be a positive number of bytes")
    ids = [part.strip() for value in args.touches for part in value.split(",") if part.strip()]
    if not ids:
        raise InputError("--touches needs at least one element id")
    _, model, _ = load(args.repository, args.rule_pack)
    result = query_touches(model, ids, max_bytes=args.max_bytes)
    text = aea_ci.query_markdown(result) if args.format == "md" else aea_ci._compact(result) + "\n"
    write_or_print(text, None, {})
    return 0 if result["ok"] else 1


def run_process(args) -> int:
    """`process`: the process hierarchy, baseline / target summary and process findings (aea_process.py). Exit 0, or 1
    on a process error finding."""
    _, model, _ = load(args.repository, args.rule_pack)
    tree = build_process_tree(model, None if args.state == "all" else args.state)
    summary = summarize_process_states(model)
    findings = validate_processes(model)
    ok = not any(f["severity"] == "error" for f in findings)
    if args.format == "md":
        text = format_process_markdown(tree, summary)
        if findings:
            text += "\n## Findings\n\n" + "".join(f"- {f['severity']} `{f['rule']}`: {cell_text(f['message'])}\n" for f in findings)
    else:
        text = json.dumps({"ok": ok, "state": tree["state"], "summary": summary, "tree": tree["roots"], "findings": findings}, indent=2) + "\n"
    write_or_print(text, None, {})
    return 0 if ok else 1


def run_tier(args) -> int:
    """`tier`: the engagement tier from the signal flags, --explicit or the repository's manifest.yaml `tier`
    (aea_tier.py). Exit 0, 1 on an invalid tier or signal, 2 (InputError) on a missing repository folder."""
    signals = {"regulated": args.regulated, "brownfield": args.brownfield, "multi_team": args.multi_team, "domains": args.domains,
               "stakeholder_groups": args.stakeholder_groups, "horizon_months": args.horizon_months, "explicit_tier": args.explicit,
               "compliance_frameworks": [c for c in (args.compliance or "").split(",") if c.strip()] or None}
    if args.repository:
        repository = Path(args.repository)
        if not repository.is_dir():
            raise InputError(f"no repository folder at {repository}")
        manifest = load_yaml(repository / MANIFEST_FILE) if (repository / MANIFEST_FILE).is_file() else None
        if args.explicit is None and aea_tier.manifest_tier({"manifest": manifest}) is not None:
            signals["explicit_tier"] = aea_tier.manifest_tier({"manifest": manifest})
    result = classify_tier(signals)
    if args.repository:
        result["repository"] = str(Path(args.repository))
    text = format_tier_markdown(result) if args.format == "md" else json.dumps(result, indent=2) + "\n"
    write_or_print(text, None, {})
    return 0 if result["ok"] else 1


def module_version() -> str:
    """The aea module version bmod.toml states (the SARIF tool version); 2.3.0 when bmod.toml is not beside the scripts."""
    try:
        return tomllib.loads((Path(__file__).resolve().parent.parent / "bmod.toml").read_text(encoding="utf-8"))["bmod"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "2.3.0"


DIFF_FORMATS = ("json", "text", "md")
DIFF_SECTIONS = ("added", "removed", "renamed", "retyped", "gap_changes", "changed", "relationships_added", "relationships_removed",
                 "open_questions_new", "open_questions_resolved", "open_question_owner_changes")
OUTSIDE_SECTIONS = (("added_outside_phase", "element", "added"), ("changed_outside_phase", "element", "changed"),
                    ("relationships_outside_phase", "relationship", "added"))


def change_attribution(result: dict) -> dict:
    """Phase H: the items a diff finds outside the phase's scope, split into those a change request accounts for (a
    `change_ref`) and unattributed drift, with counts and a tally per change request."""
    attributed, drift = [], []
    for section, kind, change in OUTSIDE_SECTIONS:
        for item in result.get(section) or []:
            entry = {"kind": kind, "change": "removed" if item.get("removed") else change,
                     **({"id": item["id"]} if kind == "element" else {"relationship": item["relationship"]}), "layer": item.get("layer")}
            if item.get("change_ref"):
                attributed.append({**entry, "change_ref": item["change_ref"]})
            else:
                drift.append(entry)
    by_ref = {}
    for item in attributed:
        by_ref[item["change_ref"]] = by_ref.get(item["change_ref"], 0) + 1
    return {"counts": {"cr_attributed": len(attributed), "unattributed": len(drift), "by_change_ref": dict(sorted(by_ref.items()))},
            "cr_attributed": attributed, "unattributed": drift}


def diff_counts(result: dict) -> dict:
    counts = {k: len(result[k]) for k in DIFF_SECTIONS if k in result}
    counts.update({k: len(result[k]) for k, _, _ in OUTSIDE_SECTIONS if k in result})
    return counts


def diff_item_text(item: dict) -> str:
    where = item.get("id") or item.get("relationship") or f"{item.get('about')}: {item.get('question')}"
    extra = []
    if "from" in item or "to" in item:
        extra.append(f"{item.get('from')} -> {item.get('to')}")
    if item.get("removed"):
        extra.append("removed")
    if item.get("change_ref"):
        extra.append(f"change_ref {item['change_ref']}")
    return where + (f" ({'; '.join(str(x) for x in extra)})" if extra else "")


def diff_text(result: dict) -> str:
    counts = diff_counts(result)
    lines = ["Model diff since snapshot", "Counts: " + ", ".join(f"{k} {v}" for k, v in counts.items())]
    for key in DIFF_SECTIONS + tuple(k for k, _, _ in OUTSIDE_SECTIONS):
        if result.get(key):
            lines += ["", f"{key.replace('_', ' ').capitalize()}:"] + [f"  - {diff_item_text(i)}" for i in result[key]]
    attribution = result.get("change_attribution")
    if attribution:
        c = attribution["counts"]
        lines += ["", f"Phase H change attribution: {c['cr_attributed']} attributed to a change request, {c['unattributed']} unattributed drift"]
        lines += [f"  {ref}: {n}" for ref, n in c["by_change_ref"].items()]
        if attribution["cr_attributed"]:
            lines += ["CR-attributed:"] + [f"  - {i['kind']} {i.get('id') or i.get('relationship')} ({i['change']}) -> {i['change_ref']}" for i in attribution["cr_attributed"]]
        if attribution["unattributed"]:
            lines += ["Unattributed drift:"] + [f"  - {i['kind']} {i.get('id') or i.get('relationship')} ({i['change']})" for i in attribution["unattributed"]]
    if result.get("material_changes"):
        lines += ["", "Material changes:"] + [f"  - {e} ({', '.join(r)})" for e, r in result["material_changes"].items()]
    if result.get("adrs_requiring_review"):
        lines += ["", "ADRs requiring review:"] + [f"  - {f['message']}" for f in result["adrs_requiring_review"]]
    return "\n".join(lines) + "\n"


def diff_markdown(result: dict) -> str:
    counts = diff_counts(result)
    lines = ["# Model diff", "", GENERATED_NOTE.format(command="diff"), "", "| Change | Count |", "|---|---|"]
    lines += [f"| {k.replace('_', ' ')} | {v} |" for k, v in counts.items()]
    for key in DIFF_SECTIONS + tuple(k for k, _, _ in OUTSIDE_SECTIONS):
        if result.get(key):
            lines += ["", f"## {key.replace('_', ' ').capitalize()}", ""] + [f"- {cell_text(diff_item_text(i))}" for i in result[key]]
    attribution = result.get("change_attribution")
    if attribution:
        c = attribution["counts"]
        lines += ["", "## Phase H change attribution", "",
                  f"{c['cr_attributed']} item{'s' if c['cr_attributed'] != 1 else ''} outside Phase H scope carry a `change_ref`; "
                  f"{c['unattributed']} {'are' if c['unattributed'] != 1 else 'is'} unattributed drift.", ""]
        if attribution["cr_attributed"]:
            lines += ["### CR-attributed", "", "| Kind | Item | Change | Change request |", "|---|---|---|---|"]
            lines += [f"| {i['kind']} | `{cell_text(i.get('id') or i.get('relationship'))}` | {i['change']} | {cell_text(i['change_ref'])} |" for i in attribution["cr_attributed"]]
            lines.append("")
        if attribution["unattributed"]:
            lines += ["### Unattributed drift", "", "| Kind | Item | Change |", "|---|---|---|"]
            lines += [f"| {i['kind']} | `{cell_text(i.get('id') or i.get('relationship'))}` | {i['change']} |" for i in attribution["unattributed"]]
    if result.get("material_changes"):
        lines += ["", "## Material changes", ""] + [f"- `{e}`: {', '.join(r)}" for e, r in result["material_changes"].items()]
    if result.get("adrs_requiring_review"):
        lines += ["", "## ADRs requiring review", ""] + [f"- {cell_text(f['message'])}" for f in result["adrs_requiring_review"]]
    return "\n".join(lines).rstrip("\n") + "\n"


def state_changes(before: dict, after: dict) -> dict:
    """What changed between two `model_state` snapshots: elements, open questions and (when the earlier one
    tracks them) relationships; `diff` and the governance pack's drift summary both read it."""
    b, a = before.get("elements", {}), after["elements"]
    key = lambda q: (q.get("about"), q.get("question"))
    owners_before = {key(q): q.get("owner") for q in before.get("open_questions", [])}
    owners_after = {key(q): q.get("owner") for q in after["open_questions"]}
    still_open = {key(q) for q in after["open_questions"]}
    previously = {key(q) for q in before.get("open_questions", [])}
    result = {
        "added": [{"id": e, **a[e]} for e in sorted(a.keys() - b.keys())],
        "removed": [{"id": e, **b[e]} for e in sorted(b.keys() - a.keys())],
        "renamed": [{"id": e, "from": b[e]["name"], "to": a[e]["name"]} for e in sorted(a.keys() & b.keys()) if b[e]["name"] != a[e]["name"]],
        "retyped": [{"id": e, "from": b[e]["type"], "to": a[e]["type"]} for e in sorted(a.keys() & b.keys()) if b[e]["type"] != a[e]["type"]],
        "gap_changes": [{"id": e, "from": b[e].get("gap"), "to": a[e]["gap"]} for e in sorted(a.keys() & b.keys()) if b[e].get("gap") != a[e]["gap"]],
        "changed": [{"id": e, "type": a[e]["type"], "layer": a[e]["layer"]} for e in sorted(a.keys() & b.keys()) if b[e].get("digest") and b[e]["digest"] != a[e]["digest"]],
        "open_questions_resolved": [{"about": q[0], "question": q[1], "owner": owners_before.get(q)} for q in sorted(previously - still_open, key=str)],
        "open_questions_new": [{"about": q[0], "question": q[1], "owner": owners_after.get(q)} for q in sorted(still_open - previously, key=str)],
        "open_question_owner_changes": [{"about": q[0], "question": q[1], "from": owners_before.get(q), "to": owners_after.get(q)} for q in sorted(previously & still_open, key=str) if owners_before.get(q) != owners_after.get(q)],
    }
    tracked = "relationships" in before  # snapshots before 0.2.0 hold no relationships
    rels_before = {relationship_key(r): r for r in before.get("relationships", [])}
    rels_after = {relationship_key(r): r for r in after["relationships"]}
    if tracked:
        result["relationships_added"] = [with_change_ref({"relationship": relationship_text(rels_after[k]), "layer": k[-1]}, rels_after[k]) for k in sorted(rels_after.keys() - rels_before.keys())]
        result["relationships_removed"] = [with_change_ref({"relationship": relationship_text(rels_before[k]), "layer": k[-1]}, rels_before[k]) for k in sorted(rels_before.keys() - rels_after.keys())]
    return result


# ---------------------------------------------------------------- role-targeted handoffs (v1.5)

HANDOFF_TARGETS = ("ba", "pm", "sa")
GUARDRAILS_FILE = "ea-guardrails.md"
TARGET_AGENTS = {"ba": ("Mary, the Business Analyst", "bmad-agent-analyst"), "pm": ("John, the Product Manager", "bmad-agent-pm"),
                 "sa": ("Winston, the Solution Architect", "bmad-agent-architect")}
DRIVER_TYPES = ("Driver", "Assessment")
OUTCOME_TYPES = ("Goal", "Objective", "Outcome")


def governance_kind(element: dict) -> str | None:
    """`dispensation` for a Phase G or H dispensation or waiver, `record` for any other governance record, else None."""
    found = governance_section(element)
    if not found:
        return None
    return "dispensation" if found[1].startswith(("dispensation", "waiver")) else "record"


CHANGE_REQUEST_CLOSED = ("implemented", "rejected")
CHANGE_REQUEST_LABEL = re.compile(r"^CR-?\d+$", re.IGNORECASE)
CHANGE_REQUEST_STATUS_KEYS = ("status", "state", "decision", "outcome", "triage")
CHANGE_REQUEST_LINKS = {"driven by": "drivers", "implemented by": "work_packages", "applies to": "applies_to"}
CHANGE_REQUEST_FIELDS = {"drivers": ("driver", "drivers"), "work_packages": ("work_package", "work_packages"), "applies_to": ("applies_to",)}


def change_request_ref(element: dict) -> str | None:
    """The `CR<n>` label in an element's `source`, when it has one."""
    return next((p.strip() for p in str(element.get("source", "")).split(",") if CHANGE_REQUEST_LABEL.match(p.strip())), None)


def is_change_request(element: dict) -> bool:
    """A Phase H change request: a Change Management record in the `Change requests` section, or any record cited `CR<n>`."""
    return governance_section(element) == ("h", "change requests") or change_request_ref(element) is not None


CHANGE_REQUEST_CITATION = re.compile(r"\bCR-?\d+\b", re.IGNORECASE)
CHANGE_REQUEST_DECIDED = ("approved", "rejected", "implemented")


def change_request_key(value) -> str:
    """A change request reference as compared: case ignored, `CR-2` read as `cr2`."""
    return re.sub(r"^cr-?(\d+)$", r"cr\1", str(value).strip().casefold())


def change_request_index(elements) -> dict[str, str]:
    """{id or `CR<n>` ref, as change_request_key reads it: change request id} over (id, element) pairs."""
    index = {}
    for eid, element in elements:
        if isinstance(element, dict) and is_change_request(element):
            index[change_request_key(eid)] = eid
            if change_request_ref(element):
                index.setdefault(change_request_key(change_request_ref(element)), eid)
    return index


def question_change_request(question: dict, index: dict[str, str]) -> str | None:
    """The change request an open question is linked to, first match wins: its `change_request` field, then an `about`
    naming a change request's id or ref, then a `CR<n>` cited in its text. An explicit `change_request` that names no
    change request links it to none. `applies_to` and descriptions never link a question."""
    explicit = question.get("change_request")
    if isinstance(explicit, str) and explicit.strip():
        return index.get(change_request_key(explicit))
    about = question.get("about")
    if isinstance(about, str) and change_request_key(about) in index:
        return index[change_request_key(about)]
    for cited in CHANGE_REQUEST_CITATION.findall(str(question.get("question") or "")):
        if change_request_key(cited) in index:
            return index[change_request_key(cited)]
    return None


def change_request_questions(model: Model) -> dict[str, list[dict]]:
    """{change request id: the open questions linked to it} for every change request with at least one."""
    index = change_request_index(model.elements.items())
    linked: dict[str, list[dict]] = {}
    for q in model.open_questions:
        cr = question_change_request(q, index)
        if cr:
            linked.setdefault(cr, []).append(q)
    return linked


def change_requests(model: Model, open_only: bool = False) -> list[dict]:
    """Every change request in the model, in CR order: {id, name, ref, status, kind, drivers, work_packages, applies_to, open, answers}.
    Drivers, work packages and the elements it applies to come from its `driven by`, `implemented by` and `applies to`
    associations (either direction), a Work Package that realizes it, and its `driver`, `work_package` and `applies_to`
    attributes. A change request is open (active) unless its status is `implemented` or `rejected`. `answers` are the
    closed questions recorded on it (`attributes.answers`)."""
    el = model.elements
    found = [e for e, x in el.items() if is_change_request(x)]
    links = {e: {key: [] for key in CHANGE_REQUEST_FIELDS} for e in found}
    for rel in model.relationships:
        s, t = rel.get("source"), rel.get("target")
        key = CHANGE_REQUEST_LINKS.get(str(rel.get("label") or "").strip().lower())
        if key and s in links and t in el:
            links[s][key].append(t)
        elif key and t in links and s in el:
            links[t][key].append(s)
        elif t in links and rel.get("type") == "realization" and el.get(s, {}).get("type") == "Work Package":
            links[t]["work_packages"].append(s)
    rows = []
    for e in found:
        values = attributes_of(el[e])
        for key, fields in CHANGE_REQUEST_FIELDS.items():
            for f in fields:
                links[e][key] += [str(v) for v in as_list(values.get(f) or []) if str(v).strip()]
        status = next((status_word(values[k]) for k in CHANGE_REQUEST_STATUS_KEYS if values.get(k) not in (None, "")), None)
        kind = values.get("kind")
        answers = values.get("answers")
        rows.append({"id": e, "name": name(model, e), "ref": change_request_ref(el[e]), "status": status, "kind": str(kind) if kind else None,
                     **{key: list(dict.fromkeys(v)) for key, v in links[e].items()}, "open": status not in CHANGE_REQUEST_CLOSED,
                     "answers": [a for a in answers if isinstance(a, dict)] if isinstance(answers, list) else []})
    number = lambda c: int(re.sub(r"\D", "", c["ref"])) if c["ref"] else float("inf")
    rows.sort(key=lambda c: (number(c), c["name"].casefold(), c["id"]))
    return [c for c in rows if c["open"]] if open_only else rows


def change_request_qa(c: dict, linked: dict[str, list[dict]]) -> list[str]:
    """A change request's linked open questions (`Open: ...`, with owner) then its recorded answers (`Answered: ... → ...`),
    as plain text items; `linked` is change_request_questions(model)."""
    items = [f"Open: {q['question']}" + (f" (owner: {q['owner']})" if q.get("owner") else "") for q in linked.get(c["id"], [])]
    for a in c.get("answers") or []:
        question, answer = str(a.get("question") or "").strip(), a.get("answer")
        items.append(f"Answered: {question}" + (f" \u2192 {attribute_value(answer)}" if answer not in (None, "") else "")
                     + (f" ({a['closed_on']})" if a.get("closed_on") else ""))
    return [repair_text(i) for i in items]


def change_request_rows(model: Model, crs: list[dict]) -> list[str]:
    """A Markdown table of change requests, as the guardrails pack and views/change-requests.md print them, with each
    one's linked open questions and recorded answers."""
    ref = lambda e: f"{cell_text(name(model, e))} `{e}`" if e in model.elements else f"`{e}`"
    linked = change_request_questions(model)
    lines = ["| Ref | Change request | Kind | Status | Driven by | Implemented by | Applies to | Open Questions & Answers |", "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {c['ref'] or ''} | {ref(c['id'])} | {c['kind'] or ''} | {c['status'] or 'not stated'} | {', '.join(ref(x) for x in c['drivers'])} | "
              f"{', '.join(ref(x) for x in c['work_packages'])} | {', '.join(ref(x) for x in c['applies_to'])} | "
              f"{'; '.join(cell_text(i) for i in change_request_qa(c, linked))} |" for c in crs]
    return lines


def render_change_requests(model: Model, pack: RulePack) -> str:
    """views/change-requests.md: every Phase H change request, open (active) first, then implemented or rejected, each
    with what drives it, the work packages that implement it, what it applies to, and its open questions and answers."""
    crs = change_requests(model)
    active = [c for c in crs if c["open"]]
    closed = [c for c in crs if not c["open"]]
    questions = sum(len(v) for v in change_request_questions(model).values())
    answers = sum(len(c["answers"]) for c in crs)
    lines = ["# Change requests", "", GENERATED_NOTE.format(command="render"), "",
             f"{len(crs)} change request{'s' if len(crs) != 1 else ''}: {len(active)} open or active, {len(closed)} implemented or rejected; "
             f"{questions} linked open question{'s' if questions != 1 else ''}, {answers} recorded answer{'s' if answers != 1 else ''}.", "",
             "## Open / active", ""]
    lines += change_request_rows(model, active) if active else ["No change request is open."]
    if closed:
        lines += ["", "## Implemented or rejected", ""] + change_request_rows(model, closed)
    return "\n".join(lines) + "\n"


def ordered_by_name(model: Model, ids) -> list[str]:
    return sorted(ids, key=lambda e: (name(model, e).casefold(), e))


def ids_of_types(model: Model, types: tuple) -> list[str]:
    return ordered_by_name(model, [e for e, el in model.elements.items() if el.get("type") in types])


def guardrails(model: Model, pack: RulePack, today=None) -> dict:
    """What the business analyst and product manager must plan inside: the drivers and outcomes, the target capability
    boundaries and gaps, the value streams, the enterprise principles, the constraints and dispensations still in force and
    the open decisions. Reads the model as it is; nothing in it is required."""
    import datetime as dt
    today = today or dt.date.today()
    owned = owners(model, pack)
    parents = capability_parents(model, pack)
    stage_parent = value_stream_parents(model, pack)
    capabilities = []
    for e in ids_of_types(model, ("Business Capability",)):
        el, values = model.elements[e], attributes_of(model.elements[e])
        capabilities.append({"id": e, "name": name(model, e), "gap": el.get("gap"), "gap_note": el.get("gap_note") or "", "parent": parents.get(e),
                             "owners": owned.get(e, []), "baseline_maturity": values.get("baseline_maturity"), "target_maturity": values.get("target_maturity")})
    streams = []
    for e in ids_of_types(model, ("Value Stream",)):
        if e in stage_parent:
            continue
        stages = sorted((s for s, p in stage_parent.items() if p == e), key=lambda s: (model.elements[s].get("order") or 0, name(model, s)))
        streams.append({"id": e, "name": name(model, e), "gap": model.elements[e].get("gap"), "stages": stages})
    constraints, dispensations = [], []
    for e in ids_of_types(model, ("Constraint", "Requirement")):
        kind = governance_kind(model.elements[e])
        if kind == "dispensation":
            if record_active(model.elements[e], today):
                expires = record_expiry(model.elements[e])
                dispensations.append({"id": e, "name": name(model, e), "expires": expires.isoformat() if expires else None})
        elif kind is None and model.elements[e]["type"] == "Constraint":
            constraints.append(e)
    case = enterprise_case(model) or {}
    return {
        "drivers": ids_of_types(model, DRIVER_TYPES), "outcomes": ids_of_types(model, OUTCOME_TYPES),
        "strategic_intent": case.get("strategic_intent"), "case_outcomes": [str(o) for o in as_list(case.get("outcomes") or [])],
        "capabilities": capabilities, "gaps": ids_of_types(model, ("Gap",)), "value_streams": streams,
        "principles": ids_of_types(model, ("Principle",)), "constraints": constraints, "dispensations": dispensations,
        "open_questions": model.open_questions, "change_requests": change_requests(model, open_only=True),
    }


RETURN_RECEIPT_ORIGIN = {"ba": "po", "pm": "po", "po": "po", "sa": "sa", "arb": "arb"}


def return_receipt_template(origin: str, work_package: str | None = None) -> str:
    """The `ingest-decision` return receipt shape as YAML, for a handoff to show the agent how to report back. Every key
    is one `plan_decisions` accepts; the values in angle brackets are placeholders to fill from the model's ids."""
    wp = work_package or "<work-package-id>"
    return "\n".join([
        f"from: {origin}                  # sa (Winston) | po (Sofia) | arb (review board)",
        f"by: {DECISION_ORIGINS.get(origin, '<name>')}",
        "date: <YYYY-MM-DD>",
        f"work_package: {wp}         # the default for entries that name none",
        "decisions:                # Phase G: kind adr (architecture decision) or sbb (building block selection, needs product)",
        "  - {kind: adr, title: <title>, status: accepted, decision: <what was decided>, rationale: <why>,",
        "     applies_to: [<element-id>], principles: [<principle-id>]}",
        "waivers:                  # dispensation requests; status requested, an approved one needs expires",
        "  - {title: <title>, status: requested, expires: <YYYY-MM-DD>, principles: [<principle-id>],",
        "     applies_to: [<element-id>], rationale: <why>, conditions: <exit plan>}",
        "change_requests:          # Phase H: kind incremental | targeted_update | new_cycle; status raised | under_review | approved | rejected | deferred | implemented",
        "  - {title: <title>, kind: incremental, status: raised, rationale: <why>, driver: <driver-id>,",
        f"     work_package: {wp}, applies_to: [<element-id>], close_questions: none}}   # none | linked | [{{about, question}}], decided CRs only",
        "work_packages:            # status planned -> in_progress -> completed, never back",
        f"  - {{id: {wp}, status: in_progress, note: <note>}}",
        "questions_closed:         # answers an open question recorded in the model",
        "  - {about: <element-id>, question: <the open question as recorded>, answer: <the answer>}",
    ]) + "\n"


RETURN_RECEIPT_STEPS = [
    "Report decisions back as one JSON or YAML receipt in this shape; keep only the sections you need, at least one of `decisions`, "
    "`waivers`, `change_requests`, `work_packages` or `questions_closed`.",
    "Validate it first, writing nothing: `aea_model.py ingest-decision --repository <repo> --source <receipt.json> --dry-run`. "
    "Fix every problem it reports, then rerun without `--dry-run` to apply it.",
    "A change request that closes questions records each answer under its `attributes.answers`; never edit `model/*.yaml` directly.",
]


def return_receipt_markdown(origin: str, work_package: str | None = None) -> list[str]:
    """The **Return receipt (`ingest-decision`)** section of a handoff, as Markdown lines."""
    return (["## Return receipt (`ingest-decision`)", ""] + [f"- {s}" for s in RETURN_RECEIPT_STEPS]
            + ["", "```yaml", *return_receipt_template(origin, work_package).rstrip("\n").split("\n"), "```"])


def guardrails_markdown(model: Model, g: dict, target: str, label: str, initiative: dict | None = None) -> str:
    who, skill = TARGET_AGENTS[target]
    el = model.elements
    ref = lambda e: f"{cell_text(name(model, e))} `{e}`"
    lines = ["# EA Guardrails & Capability Context Pack", "",
             f"_Generated by `aea_model.py handoff --target {target}` from `model/*.yaml`. Edit the YAML, not this file._", "",
             f"- Model: {label}", f"- For: {who} (`{skill}`)"]
    if initiative:
        lines.append(f"- Initiative scope: {initiative_label(initiative)}")
    lines += ["", "## How to use this pack", ""]
    if target == "ba":
        lines += ["- Frame the product brief and discovery inside the capability boundaries below: name the capability each finding concerns, by id.",
                  "- Treat the principles and active constraints as given; record a finding that challenges one as an open question for Vijay.",
                  "- Return discovery findings (new capabilities, actors, processes, applications) as JSON or CSV for `aea_model.py ingest`, never by editing the model."]
    else:
        lines += ["- Trace every PRD goal and epic to a driver, goal or outcome below, and every functional area to a capability, by id.",
                  "- Carry the principles and active constraints into the PRD as non-functional requirements; a dispensation is temporary and has an expiry.",
                  "- Scope changes that add or drop a capability, or cross a value stream boundary, go back to Vijay as findings for `aea_model.py ingest`."]
    lines += ["", "## Strategic drivers and outcomes", ""]
    if g["strategic_intent"]:
        lines += [f"**Strategic intent:** {g['strategic_intent']}", ""]
    rows = [(e, "") for e in g["drivers"] + g["outcomes"]]
    if rows:
        lines += ["| Kind | Driver or outcome | Measures |", "|---|---|---|"]
        lines += [f"| {el[e]['type']} | {ref(e)} | {cell_text(attribute_value(attributes_of(el[e]).get('measures', '')))} |" for e, _ in rows]
    lines += [f"- Business case outcome: {cell_text(o)}" for o in g["case_outcomes"]]
    if not rows and not g["case_outcomes"]:
        lines.append("The model records no driver, goal or outcome yet.")
    lines += ["", "## Target capability boundaries and gaps", ""]
    if g["capabilities"]:
        lines += ["| Capability | Within | Change | Maturity | Owner | Note |", "|---|---|---|---|---|---|"]
        for c in g["capabilities"]:
            maturity = " → ".join(str(v) for v in (c["baseline_maturity"], c["target_maturity"]) if v is not None)
            lines.append(f"| {ref(c['id'])} | {ref(c['parent']) if c['parent'] else ''} | {c['gap'] or 'not assessed'} | {maturity} | "
                         f"{', '.join(name(model, o) for o in c['owners'])} | {cell_text(c['gap_note'])} |")
    else:
        lines.append("The model records no business capability yet.")
    if g["gaps"]:
        lines += ["", "Gaps the roadmap closes:", ""] + [f"- {ref(e)}: {cell_text(el[e].get('description') or '')}".rstrip(": ") for e in g["gaps"]]
    lines += ["", "## Value streams", ""]
    lines += [f"- {ref(v['id'])}" + (f": {' → '.join(cell_text(name(model, s)) for s in v['stages'])}" if v["stages"] else "") + (f" ({v['gap']})" if v["gap"] else "")
              for v in g["value_streams"]] or ["The model records no value stream yet."]
    lines += ["", "## Enterprise principles", ""]
    lines += [f"- {ref(e)}" + (f": {cell_text(el[e]['description'])}" if el[e].get("description") else "") for e in g["principles"]] or ["The model records no architecture principle yet."]
    lines += ["", "## Active constraints", ""]
    lines += [f"- {ref(e)}" + (f": {cell_text(el[e]['description'])}" if el[e].get("description") else "") for e in g["constraints"]] or ["No constraint is recorded."]
    if g["dispensations"]:
        lines += ["", "Active dispensations (temporary, plan without relying on them past expiry):", ""]
        lines += [f"- {ref(d['id'])}, " + (f"expires {d['expires']}" if d["expires"] else "no expiry stated") for d in g["dispensations"]]
    lines += ["", "## Open decisions", ""]
    lines += [f"- `{q['about']}`: {cell_text(q['question'])}" + (f" (owner: {cell_text(q['owner'])})" if q.get("owner") else " (no owner yet)") for q in g["open_questions"]] or ["None."]
    crs = g.get("change_requests") or []
    if crs:
        lines += ["", "## Open / active change requests", "",
                  "Phase H change requests not yet implemented or rejected: the architecture they touch may still change, so plan around them "
                  "and check with Vijay before committing scope that depends on it.", ""] + change_request_rows(model, crs)
    lines += ["", "## Boundary", "",
              "The capability map, value streams, principles and constraints stay with the enterprise model and Vijay, the Chief Enterprise Architect "
              "(`aea-agent-chief-architect`). Product scope inside them is yours. Anything that adds, splits or drops a capability, changes a value stream, "
              "or cannot meet a principle or constraint goes back to Vijay: as findings for `aea_model.py ingest`, or as a dispensation request for "
              "`aea_model.py ingest-decision`.", ""]
    lines += return_receipt_markdown(RETURN_RECEIPT_ORIGIN.get(target, "po"))
    lines += ["", "## Guardrail manifest", "", "```yaml", f"target: {target}"]
    if initiative:
        lines.append(f"initiative: {initiative['id']}")
    manifest = {"drivers": g["drivers"], "outcomes": g["outcomes"], "capabilities": [c["id"] for c in g["capabilities"]], "gaps": g["gaps"],
                "value_streams": [v["id"] for v in g["value_streams"]], "principles": g["principles"], "constraints": g["constraints"],
                "dispensations": [d["id"] for d in g["dispensations"]]}
    if crs:
        manifest["change_requests"] = [c["id"] for c in crs]
    lines +=[f"{k}: [{', '.join(v)}]" for k, v in manifest.items()] + [f"open_questions: {len(g['open_questions'])}", "```"]
    return "\n".join(lines) + "\n"


def guardrails_path(args, model: Model) -> Path:
    """--out as a .md file, or a folder for ea-guardrails.md; default <repository>/handoff/ (initiatives/<id>/ under it)."""
    if args.out:
        out = Path(args.out)
        return out if out.suffix.lower() == ".md" else out / GUARDRAILS_FILE
    return initiative_folder(Path(args.repository) / "handoff", model) / GUARDRAILS_FILE


def run_guardrails(args) -> int:
    if args.work_package or args.all or args.list:
        raise InputError(f"--target {args.target} writes the enterprise guardrails pack ({GUARDRAILS_FILE}) and takes no --work-package, --all or --list; "
                         "use --target pm or sa for a work package")
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before handing off", "findings": errors}, indent=2))
        return 1
    model = scope_to_tailoring(model, pack)
    g = guardrails(model, pack)
    path = guardrails_path(args, model)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(guardrails_markdown(model, g, args.target, model_label(args, model), model.initiative), encoding="utf-8", newline="\n")
    except OSError as exc:
        raise InputError(f"cannot write {path}: {exc}") from exc
    who, skill = TARGET_AGENTS[args.target]
    result = {"ok": True, "target": args.target, "for": {"agent": who, "skill": skill}, "written": [str(path)],
              "counts": {"drivers": len(g["drivers"]), "outcomes": len(g["outcomes"]), "capabilities": len(g["capabilities"]), "gaps": len(g["gaps"]),
                         "value_streams": len(g["value_streams"]), "principles": len(g["principles"]), "constraints": len(g["constraints"]),
                         "dispensations": len(g["dispensations"]), "open_questions": len(g["open_questions"]),
                         "change_requests": len(g["change_requests"])}}
    if model.initiative:
        result["initiative"] = model.initiative
    if tailoring_summary(model):
        result["tailoring"] = tailoring_summary(model)
    print(json.dumps(result, indent=2))
    return 0


# ---------------------------------------------------------------- inbound intake: ingest and ingest-decision (v1.5)


class IntakeError(InputError):
    """An intake source that fails validation; every problem is listed, and nothing is written (exit 2)."""

    def __init__(self, source: str, problems: list[str]):
        super().__init__(f"{source}: {len(problems)} problem{'s' if len(problems) != 1 else ''} in the intake source; nothing was written")
        self.problems = problems


INTAKE_TOP_KEYS = {"source", "description", "elements", "relationships", "open_questions"}
INTAKE_ELEMENT_KEYS = {"id", "type", "name", "description", "source", "gap", "gap_note", "attributes", "initiative", "initiatives", "order"}
INTAKE_RELATIONSHIP_KEYS = {"source", "from", "type", "relationship", "target", "to", "label", "basis", "access", "attributes", "initiative", "initiatives"}
INTAKE_QUESTION_KEYS = {"about", "question", "owner", "change_request", "initiative", "initiatives"}
INTAKE_CSV_COLUMNS = {"record", "id", "type", "name", "description", "source", "gap", "gap_note", "initiative", "order",
                      "from", "relationship", "to", "label", "basis", "access", "about", "question", "owner"}
INTAKE_RECORDS = ("element", "relationship", "open_question")
INTAKE_HISTORY = "history"
TYPE_PREFIXES = {
    "Business Capability": "cap", "Value Stream": "vs", "Course of Action": "coa", "Stakeholder": "stk", "Driver": "drv", "Goal": "goal",
    "Objective": "obj", "Principle": "pr", "Requirement": "req", "Constraint": "con", "Assessment": "asm", "Organization Unit": "ou",
    "Actor": "actor", "Role": "role", "Business Service": "bsvc", "Function": "fn", "Process": "proc", "Event": "evt", "Product": "prod",
    "Contract": "ctr", "Business Information": "binfo", "Location": "loc", "Data Entity": "data", "Logical Application Component": "app",
    "Physical Application Component": "app", "Information System Service": "asvc", "Technology Service": "tsvc",
    "Logical Technology Component": "tech", "Physical Technology Component": "node", "Application Interface": "aif",
    "Technology Interface": "tif", "Device": "dev", "Artifact": "art", "Work Package": "wp", "Deliverable": "dlv", "Plateau": "pl",
    "Gap": "gap", "Implementation Event": "iev", "Outcome": "out",
}


def slug(text) -> str:
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9]+", "-", str(text).strip().lower())).strip("-")


def derived_id(type_: str, label: str) -> str:
    prefix = TYPE_PREFIXES.get(type_) or slug(type_) or "el"
    body = slug(label)
    if len(body) > 48:
        body = body[:48].rsplit("-", 1)[0] or body[:48]
    return f"{prefix}-{body}" if body else prefix


def read_intake(path: Path, allowed: tuple) -> object:
    """A JSON, YAML or (for `ingest`) CSV intake source."""
    suffix = path.suffix.lower()
    if suffix not in allowed:
        raise InputError(f"--source {path}: use a {' or '.join(allowed)} file")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise InputError(f"not found: {path}") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    try:
        if suffix == ".json":
            return json.loads(text)
        if suffix in (".yaml", ".yml"):
            return yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise InputError(f"invalid {suffix[1:].upper()} in {path}: {exc}") from exc
    return csv_intake(text, path)


def csv_cell(value: str):
    value = value.strip()
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    return int(value) if re.fullmatch(r"-?\d+", value) else value


def csv_intake(text: str, path: Path) -> dict:
    """One record a row: `record` (element, relationship or open_question; inferred from the filled columns when left out),
    the element columns (id, type, name, description, source, gap, gap_note, initiative, order, and attr.<key> for attributes),
    the relationship columns (from, relationship, to, label, basis, access) or the open question columns (about, question, owner)."""
    import csv
    import io
    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    unknown = [h for h in headers if h not in INTAKE_CSV_COLUMNS and not h.startswith(("attr.", "attributes."))]
    if unknown:
        raise IntakeError(str(path), [f"column {h!r} is not an intake column; use {', '.join(sorted(INTAKE_CSV_COLUMNS))} or attr.<key>" for h in unknown])
    data = {"elements": [], "relationships": [], "open_questions": []}
    problems = []
    for n, raw in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None}
        row = {k: v for k, v in row.items() if v != ""}
        if not row:
            continue
        record = row.pop("record", None) or ("relationship" if "from" in row or "to" in row else "open_question" if "question" in row else "element")
        if record not in INTAKE_RECORDS:
            problems.append(f"row {n}: `record` is {record!r}; use one of {', '.join(INTAKE_RECORDS)}")
            continue
        attrs = {k.split(".", 1)[1]: csv_cell(row.pop(k)) for k in list(row) if k.startswith(("attr.", "attributes."))}
        if record == "element":
            entry = {k: (csv_cell(v) if k == "order" else v) for k, v in row.items()}
            if attrs:
                entry["attributes"] = attrs
            entry["_row"] = n
            data["elements"].append(entry)
        elif record == "relationship":
            entry = {"source" if k == "from" else "target" if k == "to" else "type" if k == "relationship" else k: v for k, v in row.items()}
            if attrs:
                entry["attributes"] = attrs
            entry["_row"] = n
            data["relationships"].append(entry)
        else:
            data["open_questions"].append({**row, "_row": n})
    if problems:
        raise IntakeError(str(path), problems)
    return data


def model_index(files: dict) -> tuple[dict, dict]:
    """Element id -> (layer, the element's dict in `files`), and (type, name folded) -> id, from raw layer files."""
    by_id, by_name = {}, {}
    for layer, data in files.items():
        for item in (data.get("elements") or []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                by_id.setdefault(item["id"], (layer, item))
                if isinstance(item.get("name"), str):
                    by_name.setdefault((item.get("type"), item["name"].strip().casefold()), item["id"])
    return by_id, by_name


def layer_data(files: dict, layer: str) -> dict:
    if layer not in files or not isinstance(files[layer], dict):
        files[layer] = {"layer": layer, "elements": [], "relationships": [], "open_questions": []}
    for section in ("elements", "relationships", "open_questions"):
        if not isinstance(files[layer].get(section), list):
            files[layer][section] = []
    return files[layer]


def relationship_signature(rel: dict) -> tuple:
    return (rel.get("source"), rel.get("type"), rel.get("target"), rel.get("label") or None)


def existing_relationships(files: dict) -> set:
    return {relationship_signature(r) for data in files.values() if isinstance(data, dict) for r in (data.get("relationships") or []) if isinstance(r, dict)}


def where(entry: dict, section: str, i: int) -> str:
    return f"{section}[{i}]" + (f" (row {entry['_row']})" if "_row" in entry else "")


def merge_fields(target: dict, entry: dict, fields: tuple) -> dict:
    """Sets each field `entry` carries on `target` (attributes key by key); returns {field: {from, to}} for what changed."""
    changes = {}
    for key in fields:
        if key not in entry or entry[key] in (None, ""):
            continue
        if key == "attributes":
            if not isinstance(target.get("attributes"), dict):
                target["attributes"] = {}
            attrs = target["attributes"]
            for k, v in entry["attributes"].items():
                if attrs.get(k) != v:
                    changes[f"attributes.{k}"] = {"from": attrs.get(k), "to": v}
                    attrs[k] = v
            if not attrs:
                target.pop("attributes", None)
        elif target.get(key) != entry[key]:
            changes[key] = {"from": target.get(key), "to": entry[key]}
            target[key] = entry[key]
    return changes


class Resolver:
    """Element references in an intake source: an id in the model or the source, the id it normalizes to, or a unique name."""

    def __init__(self, by_id: dict, aliases: dict, names: dict):
        self.by_id, self.aliases, self.names = by_id, aliases, names

    def __call__(self, ref) -> str | None:
        if not isinstance(ref, str) or not ref.strip():
            return None
        if ref in self.by_id:
            return ref
        for key in (ref, slug(ref)):
            if key in self.aliases:
                return self.aliases[key]
        if slug(ref) in self.by_id:
            return slug(ref)
        found = self.names.get(ref.strip().casefold())
        return found if isinstance(found, str) else None


def plan_ingest(model: Model, pack: RulePack, data, label: str) -> dict:
    """The additions and updates a discovery source makes to the raw layer files (copied, never changed in place)."""
    import copy
    problems: list[str] = []
    if isinstance(data, list):
        data = {"elements": data}
    if not isinstance(data, dict):
        raise IntakeError(label, ["the source must be a mapping with `elements`, `relationships` and `open_questions`, or a list of elements"])
    problems += [f"top-level key {k!r} is not an intake key; use {', '.join(sorted(INTAKE_TOP_KEYS))}" for k in data if k not in INTAKE_TOP_KEYS]
    sections = {}
    for section in ("elements", "relationships", "open_questions"):
        items = data.get(section) or []
        if not isinstance(items, list):
            problems.append(f"`{section}` must be a list")
            items = []
        sections[section] = items
    default_source = data.get("source") if isinstance(data.get("source"), str) and data["source"].strip() else f"Discovery intake, {label}"
    files = copy.deepcopy(model.files)
    by_id, by_name = model_index(files)
    plan = {"files": files, "changed": set(), "added": [], "updated": [], "unchanged": [], "normalized": [], "duplicates": [],
            "relationships_added": [], "relationships_skipped": [], "open_questions_added": [], "open_questions_skipped": []}
    aliases, names, seen = {}, defaultdict(set), {}
    for eid, (_, item) in by_id.items():
        if isinstance(item.get("name"), str):
            names[item["name"].strip().casefold()].add(eid)
    for i, entry in enumerate(sections["elements"]):
        at = where(entry, "elements", i) if isinstance(entry, dict) else f"elements[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{at}: must be a mapping")
            continue
        entry = {k: v for k, v in entry.items() if k != "_row"}
        bad = [k for k in entry if k not in INTAKE_ELEMENT_KEYS]
        bad_problems = [f"{at}: key {k!r} is not an element key; use {', '.join(sorted(INTAKE_ELEMENT_KEYS))}" for k in bad]
        type_, label_ = entry.get("type"), entry.get("name")
        if not isinstance(type_, str) or not type_.strip():
            bad_problems.append(f"{at}: `type` is required (a TOGAF® entity name; `aea_model.py rules --entities` lists them)")
        elif type_ in pack.unmapped:
            bad_problems.append(f"{at}: {type_} has no ArchiMate® element type; model it as {pack.unmapped[type_]['model_as']}")
        elif type_ not in pack.elements:
            bad_problems.append(f"{at}: {type_!r} is not a TOGAF® entity type in the rule pack (`aea_model.py rules --entities` lists them)")
        if not isinstance(label_, str) or not label_.strip():
            bad_problems.append(f"{at}: `name` is required")
        bad_problems += [f"{at}: {p}" for p in bad_fields(entry, strings=("id", "description", "source", "gap", "gap_note"), integers=("order",)) + attribute_problems(entry) + initiative_problems(entry)]
        if entry.get("gap") is not None and entry["gap"] not in GAP_STATUSES:
            bad_problems.append(f"{at}: `gap` is {entry['gap']!r}; use one of {', '.join(GAP_STATUSES)}")
        if bad_problems:
            problems += bad_problems
            continue
        raw_id = entry.get("id")
        eid = slug(raw_id) if raw_id else derived_id(type_, label_)
        if not eid:
            problems.append(f"{at}: id {raw_id!r} has no letters or digits to make a kebab-case id from")
            continue
        if raw_id and eid != raw_id:
            plan["normalized"].append({"from": raw_id, "to": eid})
        if eid in seen:
            plan["duplicates"].append({"id": eid, "existing": seen[eid], "reason": "listed more than once in the source; the first entry is kept"})
            continue
        existing = None
        if eid in by_id:
            if by_id[eid][1].get("type") != type_:
                if raw_id:
                    problems.append(f"{at}: id {eid!r} is already a {by_id[eid][1].get('type')} in model/{by_id[eid][0]}.yaml; give this {type_} another id")
                    continue
                n = 2
                while f"{eid}-{n}" in by_id:
                    n += 1
                eid = f"{eid}-{n}"
            else:
                existing = eid
        if existing is None:
            match = by_name.get((type_, label_.strip().casefold()))
            if match:
                plan["duplicates"].append({"id": eid, "existing": match, "reason": f"a {type_} named {label_.strip()!r} is already in the model"})
                existing = match
        if raw_id:
            aliases[raw_id] = existing or eid
        aliases[eid] = existing or eid
        seen[eid] = existing or eid
        if existing:
            layer, item = by_id[existing]
            changes = merge_fields(item, entry, ("name", "description", "source", "gap", "gap_note", "order", "initiative", "initiatives", "attributes"))
            if changes:
                plan["updated"].append({"id": existing, "type": type_, "layer": layer, "changes": changes})
                plan["changed"].add(layer)
            else:
                plan["unchanged"].append(existing)
            continue
        layer = pack.elements[type_]["layer"]
        item = {"id": eid, "type": type_, "name": label_.strip()}
        for key in ("description", "order", "gap", "gap_note", "initiative", "initiatives", "attributes"):
            if entry.get(key) not in (None, "", {}, []):
                item[key] = entry[key]
        item["source"] = entry.get("source") or default_source
        layer_data(files, layer)["elements"].append(item)
        by_id[eid] = (layer, item)
        names[item["name"].casefold()].add(eid)
        plan["added"].append({"id": eid, "type": type_, "name": item["name"], "layer": layer})
        plan["changed"].add(layer)
    resolve = Resolver(by_id, aliases, {n: next(iter(ids)) for n, ids in names.items() if len(ids) == 1})
    known = existing_relationships(files)
    for i, entry in enumerate(sections["relationships"]):
        at = where(entry, "relationships", i) if isinstance(entry, dict) else f"relationships[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{at}: must be a mapping")
            continue
        entry = {k: v for k, v in entry.items() if k != "_row"}
        bad = [f"{at}: key {k!r} is not a relationship key; use {', '.join(sorted(INTAKE_RELATIONSHIP_KEYS))}" for k in entry if k not in INTAKE_RELATIONSHIP_KEYS]
        s_ref, t_ref = entry.get("source", entry.get("from")), entry.get("target", entry.get("to"))
        typ = entry.get("type", entry.get("relationship"))
        if typ not in RELATIONSHIP_TYPES:
            bad.append(f"{at}: relationship type {typ!r} is not one of {', '.join(sorted(RELATIONSHIP_TYPES))}")
        s, t = resolve(s_ref), resolve(t_ref)
        for end, ref, found in (("source", s_ref, s), ("target", t_ref, t)):
            if found is None:
                bad.append(f"{at}: {end} {ref!r} is not an element id or unique name in the model or the source")
        rel = {"source": s, "type": typ, "target": t, **{k: entry[k] for k in ("label", "basis", "access", "attributes", "initiative", "initiatives") if entry.get(k) not in (None, "", {}, [])}}
        bad += [f"{at}: {p}" for p in bad_fields(rel, strings=("label", "basis", "access")) + attribute_problems(rel) + initiative_problems(rel)]
        if rel.get("basis") is not None and rel["basis"] not in RELATIONSHIP_BASES:
            bad.append(f"{at}: `basis` is {rel['basis']!r}; use one of {', '.join(RELATIONSHIP_BASES)}")
        if bad:
            problems += bad
            continue
        text = f"{s} -[{typ}{':' + rel['label'] if rel.get('label') else ''}]-> {t}"
        if relationship_signature(rel) in known:
            plan["relationships_skipped"].append({"relationship": text, "reason": "already in the model or listed twice"})
            continue
        known.add(relationship_signature(rel))
        layer = by_id[s][0]
        layer_data(files, layer)["relationships"].append(rel)
        plan["relationships_added"].append({"relationship": text, "layer": layer})
        plan["changed"].add(layer)
    asked = {(q.get("about", "model"), str(q.get("question", "")).strip().casefold()) for data in files.values() if isinstance(data, dict)
             for q in (data.get("open_questions") or []) if isinstance(q, dict)}
    for i, entry in enumerate(sections["open_questions"]):
        at = where(entry, "open_questions", i) if isinstance(entry, dict) else f"open_questions[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{at}: must be a mapping")
            continue
        entry = {k: v for k, v in entry.items() if k != "_row"}
        bad = [f"{at}: key {k!r} is not an open question key; use {', '.join(sorted(INTAKE_QUESTION_KEYS))}" for k in entry if k not in INTAKE_QUESTION_KEYS]
        bad += [f"{at}: {p}" for p in bad_fields(entry, strings=("about", "question", "owner", "change_request"), required=("question",)) + initiative_problems(entry)]
        about = entry.get("about", "model")
        target = "model" if about == "model" else resolve(about)
        if target is None:
            bad.append(f"{at}: about {about!r} is not an element id or unique name in the model or the source")
        if bad:
            problems += bad
            continue
        key = (target, entry["question"].strip().casefold())
        if key in asked:
            plan["open_questions_skipped"].append({"about": target, "question": entry["question"], "reason": "already open in the model"})
            continue
        asked.add(key)
        layer = by_id[target][0] if target != "model" else ("motivation" if "motivation" in files else next(iter(files), "motivation"))
        question = {"about": target, "question": entry["question"].strip(), **{k: entry[k] for k in ("owner", "change_request", "initiative", "initiatives") if entry.get(k)}}
        layer_data(files, layer)["open_questions"].append(question)
        plan["open_questions_added"].append({k: question[k] for k in ("about", "question")} | ({"owner": question["owner"]} if question.get("owner") else {}))
        plan["changed"].add(layer)
    if problems:
        raise IntakeError(label, problems)
    return plan


def require_clean_model(repository: Path, pack: RulePack, model: Model, findings: list, command: str):
    if not (repository / "model").is_dir():
        raise InputError(f"no model folder at {repository / 'model'}; run `aea_model.py init` first")
    run_checks(model, pack, None, findings)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        return {"ok": False, "reason": f"the model fails `check` before {command}; fix it first", "findings": errors}
    return None


def yaml_preview(before: dict, after: dict, layers) -> dict:
    """A unified diff of each changed layer file, as `dump_yaml` writes it, for a dry run."""
    import difflib
    preview = {}
    for layer in sorted(layers):
        old = dump_yaml(before[layer]).splitlines(keepends=True) if layer in before else []
        new = dump_yaml(after[layer]).splitlines(keepends=True)
        preview[f"model/{layer}.yaml"] = "".join(difflib.unified_diff(old, new, f"a/model/{layer}.yaml", f"b/model/{layer}.yaml"))
    return preview


def archive_model(repository: Path, prefix: str, now) -> Path:
    import shutil
    base = repository / INTAKE_HISTORY / f"{prefix}-{now.strftime('%Y%m%dT%H%M%SZ')}"
    folder, n = base, 2
    while folder.exists() and any(folder.iterdir()):
        folder, n = base.with_name(f"{base.name}-{n}"), n + 1
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copytree(repository / "model", folder / "model", dirs_exist_ok=True)
    if (repository / MANIFEST_FILE).is_file():
        shutil.copy2(repository / MANIFEST_FILE, folder / MANIFEST_FILE)
    return folder


def apply_intake(repository: Path, pack: RulePack, model: Model, plan: dict, dry_run: bool, prefix: str, result: dict, gates: bool = False) -> int:
    """Checks the merged model against the rule pack; writes the changed layer files (after archiving model/) unless it fails or
    this is a dry run. Fills in `result` and prints it."""
    import datetime as dt
    after: list = []
    merged = model_from_files(repository, plan["files"], model.manifest, pack, after)
    run_checks(merged, pack, None, after)
    counts = {s: sum(1 for f in after if f["severity"] == s) for s in ("error", "warning", "info")}
    result["changed_files"] = [f"model/{layer}.yaml" for layer in sorted(plan["changed"])]
    result["check"] = {"ok": counts["error"] == 0, **counts}
    if gates:
        readiness = gate_readiness(merged, pack, base_findings=after)
        result["gate_readiness"] = {"ok": readiness["ok"], "current_gate": readiness["current_gate"], **{g["gate"]: g["status"] for g in readiness["gates"]}}
    if counts["error"]:
        result["ok"] = False
        result["reason"] = "the merged model would fail `check`; nothing was written"
        result["findings"] = [f for f in after if f["severity"] == "error"]
        print(json.dumps(with_pack_warning(result, pack), indent=2, default=str))
        return 1
    if dry_run:
        result["preview"] = yaml_preview(model.files, plan["files"], plan["changed"])
    elif plan["changed"]:
        now = dt.datetime.now(dt.timezone.utc)
        try:
            folder = archive_model(repository, prefix, now)
            for layer in sorted(plan["changed"]):
                (repository / "model" / f"{layer}.yaml").write_text(dump_yaml(plan["files"][layer]), encoding="utf-8", newline="\n")
        except OSError as exc:
            raise InputError(f"cannot write the {prefix.split('-', 1)[1]} into {repository / 'model'}: {exc}") from exc
        result["snapshot"] = str(folder)
        result["notice"] = "rewritten layer files are re-serialized: YAML comments in them are not kept (the originals are in the snapshot folder)"
    else:
        result["notice"] = "nothing to change: every entry is already in the model; nothing was written"
    if pack.warning:
        result["warnings"] = [pack.warning]
    print(json.dumps(result, indent=2, default=str))
    return 0


def run_ingest(args) -> int:
    repository, source = Path(args.repository), Path(args.source)
    pack, model, findings = load(args.repository, args.rule_pack)
    refusal = require_clean_model(repository, pack, model, findings, "ingest")
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    plan = plan_ingest(model, pack, read_intake(source, (".json", ".csv", ".yaml", ".yml")), source.name)
    result = {"ok": True, "dry_run": bool(args.dry_run), "source": str(source),
              "summary": {"elements_added": len(plan["added"]), "elements_updated": len(plan["updated"]), "elements_unchanged": len(plan["unchanged"]),
                          "duplicates": len(plan["duplicates"]), "ids_normalized": len(plan["normalized"]), "relationships_added": len(plan["relationships_added"]),
                          "relationships_skipped": len(plan["relationships_skipped"]), "open_questions_added": len(plan["open_questions_added"]),
                          "open_questions_skipped": len(plan["open_questions_skipped"])},
              **{k: plan[k] for k in ("added", "updated", "unchanged", "duplicates", "normalized", "relationships_added", "relationships_skipped",
                                      "open_questions_added", "open_questions_skipped")}}
    return apply_intake(repository, pack, model, plan, args.dry_run, "pre-ingest", result)


DECISION_ORIGINS = {"sa": "Winston (Solution Architect)", "po": "Sofia (Product Owner)", "arb": "Architecture Review Board"}
DECISION_TOP_KEYS = {"from", "by", "date", "work_package", "summary", "decisions", "waivers", "change_requests", "work_packages", "questions_closed"}
DECISION_SECTIONS = ("decisions", "waivers", "change_requests", "work_packages", "questions_closed")
DECISION_KEYS = {"kind", "id", "ref", "title", "status", "decision", "rationale", "product", "applies_to", "principles", "date"}
WAIVER_KEYS = {"id", "ref", "title", "status", "expires", "principles", "applies_to", "rationale", "conditions", "date"}
WP_STATUS_KEYS = {"id", "status", "note"}
QUESTION_CLOSE_KEYS = {"about", "question", "answer"}
CHANGE_REQUEST_KEYS = {"id", "ref", "title", "kind", "status", "rationale", "driver", "work_package", "applies_to", "date", "close_questions"}
# Phase H triage: an incremental change the current architecture absorbs, a targeted update to the phase that owns it, or the
# trigger for a new ADM cycle. TOGAF's simplification and re-architecting change classes are accepted as their nearest kind.
CHANGE_REQUEST_KINDS = ("incremental", "targeted_update", "new_cycle")
CHANGE_REQUEST_KIND_ALIASES = {"simplification": "incremental", "re_architecting": "new_cycle", "rearchitecting": "new_cycle"}
CHANGE_REQUEST_STATUSES = ("raised", "under_review", "approved", "rejected", "deferred", "implemented")
CHANGE_REQUEST_UNDECIDED = ("raised", "under_review")
# Status moves forward only; rejected and implemented are final.
CHANGE_REQUEST_TRANSITIONS = {
    "raised": ("raised", "under_review", "approved", "rejected", "deferred"),
    "under_review": ("under_review", "approved", "rejected", "deferred"),
    "deferred": ("deferred", "under_review"),
    "approved": ("approved", "implemented"),
    "rejected": ("rejected",),
    "implemented": ("implemented",),
}
DECISION_KINDS = {"adr": ("Architecture decisions", "ADR", "con-adr"), "sbb": ("Building block selections", "SBB", "con-sbb")}
DECISION_STATUSES = ("proposed", "accepted", "rejected", "superseded")
WAIVER_STATUSES = ("requested", "approved", "rejected", "revoked", "expired", "closed")
WORK_PACKAGE_STATUSES = ("planned", "in_progress", "completed")


def iso_date(value) -> str | None:
    import datetime as dt
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, str) and DATE.match(value.strip()):
        try:
            return dt.date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            return None
    return None


def status_word(value) -> str:
    return re.sub(r"[\s-]+", "_", str(value).strip().lower())


def record_label(files: dict, section: str, prefix: str) -> str:
    """The next `<prefix><n>` label among the governance records of one section, such as ADR3."""
    taken = []
    for data in files.values():
        for item in (data.get("elements") or []) if isinstance(data, dict) else []:
            parts = [p.strip() for p in str(item.get("source", "")).split(",")] if isinstance(item, dict) else []
            if len(parts) > 2 and parts[1].lower() == section.lower():
                m = re.match(rf"^{prefix}-?(\d+)$", parts[2], re.IGNORECASE)
                if m:
                    taken.append(int(m.group(1)))
    return f"{prefix}{max(taken, default=0) + 1}"


def plan_decisions(model: Model, pack: RulePack, data, label: str, today: str) -> dict:
    """The governance records, work-package status changes and closed questions a return receipt makes."""
    import copy
    if not isinstance(data, dict):
        raise IntakeError(label, ["the receipt must be a mapping with `from` and at least one of " + ", ".join(DECISION_SECTIONS)])
    problems = [f"top-level key {k!r} is not a receipt key; use {', '.join(sorted(DECISION_TOP_KEYS))}" for k in data if k not in DECISION_TOP_KEYS]
    origin = data.get("from")
    if origin not in DECISION_ORIGINS:
        problems.append(f"`from` is {origin!r}; use one of {', '.join(DECISION_ORIGINS)} (Winston the solution architect, Sofia the product owner, or the architecture review board)")
    date = iso_date(data["date"]) if data.get("date") is not None else today
    if date is None:
        problems.append(f"`date` is {data.get('date')!r}; use a YYYY-MM-DD date")
    by = data.get("by") if isinstance(data.get("by"), str) and data["by"].strip() else DECISION_ORIGINS.get(origin, "")
    sections = {}
    for key in DECISION_SECTIONS:
        items = data.get(key) or []
        if not isinstance(items, list):
            problems.append(f"`{key}` must be a list")
            items = []
        sections[key] = items
    if not any(sections.values()) and not problems:
        problems.append("the receipt holds no " + ", ".join(DECISION_SECTIONS[:-1]) + " or " + DECISION_SECTIONS[-1])
    files = copy.deepcopy(model.files)
    by_id, by_name = model_index(files)
    kind_of = lambda e: by_id[e][1].get("type") if e in by_id else None
    default_wp = data.get("work_package")
    if default_wp is not None and kind_of(default_wp) != "Work Package":
        problems.append(f"`work_package` {default_wp!r} is not a Work Package in the model")
    plan = {"files": files, "changed": set(), "records_added": [], "records_updated": [], "relationships_added": [], "work_packages": [],
            "questions_closed": [], "unchanged": []}
    known = existing_relationships(files)

    def refs(at: str, entry: dict, key: str, kind: str | None = None) -> list[str]:
        values = entry.get(key) or []
        values = [values] if isinstance(values, str) else values
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            problems.append(f"{at}: `{key}` must be a list of element ids")
            return []
        for v in values:
            if v not in by_id:
                problems.append(f"{at}: `{key}` names {v!r}, which is not an element in the model")
            elif kind and kind_of(v) != kind:
                problems.append(f"{at}: `{key}` names {v!r}, a {kind_of(v)}, not a {kind}")
        return [v for v in values if v in by_id]

    def existing_record(entry: dict, id_prefix: str, type_: str) -> tuple[str, str | None]:
        """(the id a receipt item writes to, the id of the element already there by that id or by type and title, or None)."""
        title = entry["title"].strip()
        eid = slug(entry["id"]) if entry.get("id") else f"{id_prefix}-{slug(title)}"[:64].rstrip("-")
        return eid, (eid if eid in by_id else by_name.get((type_, title.casefold())))

    def record(at: str, entry: dict, section: str, prefix: str, id_prefix: str, attrs: dict, links: list[tuple[str, str]], description,
               type_: str = "Constraint", document: str = "Implementation Governance") -> str | None:
        title = entry["title"].strip()
        eid, existing = existing_record(entry, id_prefix, type_)
        if existing and (kind_of(existing) != type_ or not governance_section(by_id[existing][1])):
            problems.append(f"{at}: id {existing!r} is already a {kind_of(existing)} in the model that is not a governance record; give it another id")
            return None
        attrs = {k: v for k, v in attrs.items() if v not in (None, "", [])}
        if existing:
            layer, item = by_id[existing]
            changes = merge_fields(item, {"attributes": attrs, **({"description": description} if description else {})}, ("description", "attributes"))
            eid = existing
            if changes:
                plan["records_updated"].append({"id": eid, "section": section, "changes": changes})
                plan["changed"].add(layer)
        else:
            ref = entry.get("ref") or record_label(files, section, prefix)
            item = {"id": eid, "type": type_, "name": title, **({"description": description} if description else {}),
                    "source": f"{document}, {section}, {ref}", "attributes": attrs}
            layer_data(files, "motivation")["elements"].append(item)
            by_id[eid] = ("motivation", item)
            plan["records_added"].append({"id": eid, "section": section, "ref": ref, "name": title, "status": attrs.get("status")})
            plan["changed"].add("motivation")
        layer = by_id[eid][0]
        added_links = False
        for target, link in links:
            rel = {"source": eid, "type": "association", "target": target, "label": link}
            if relationship_signature(rel) not in known:
                known.add(relationship_signature(rel))
                layer_data(files, layer)["relationships"].append(rel)
                plan["relationships_added"].append({"relationship": f"{eid} -[association:{link}]-> {target}", "layer": layer})
                plan["changed"].add(layer)
                added_links = True
        if existing and not added_links and not any(u["id"] == eid for u in plan["records_updated"]):
            plan["unchanged"].append(eid)
        return eid

    def open_in_files():
        for layer, layer_file_data in files.items():
            for q in (layer_file_data.get("open_questions") or []) if isinstance(layer_file_data, dict) else []:
                if isinstance(q, dict):
                    yield layer, q

    def find_question(at: str, about, question):
        """The one open question (layer, question) `about` and `question` name; `about` alone names the one open about it."""
        if not isinstance(about, str) or not about.strip() or (question is not None and not isinstance(question, str)):
            problems.append(f"{at}: `about` is required, and `question` (text) as the open question is written in the model, unless it is the only one open about it")
            return None
        if isinstance(question, str) and question.strip():
            found = next(((layer, q) for layer, q in open_in_files()
                          if q.get("about", "model") == about and str(q.get("question", "")).strip().casefold() == question.strip().casefold()), None)
            if not found:
                open_here = [q["question"] for q in model.open_questions if q["about"] == about]
                problems.append(f"{at}: no open question about {about!r} reads {question!r}" + (f"; open about it: {'; '.join(open_here)}" if open_here else ""))
            return found
        candidates = [(layer, q) for layer, q in open_in_files() if q.get("about", "model") == about]
        if not candidates:
            problems.append(f"{at}: no open question about {about!r} is open in the model")
            return None
        if len(candidates) > 1:
            problems.append(f"{at}: {len(candidates)} open questions are about {about!r}, so `about` alone is ambiguous; give `question`, one of: "
                            + "; ".join(str(q.get("question", "")) for _, q in candidates))
            return None
        return candidates[0]

    def record_answer(cr: str, question: str, answer, on: str):
        """Keeps a closed question's answer on its change request, `attributes.answers` (one entry per question, latest wins)."""
        layer, item = by_id[cr]
        if not isinstance(item.get("attributes"), dict):
            item["attributes"] = {}
        attrs = item["attributes"]
        before = copy.deepcopy(attrs.get("answers"))
        kept = [a for a in (attrs.get("answers") if isinstance(attrs.get("answers"), list) else [])
                if not (isinstance(a, dict) and str(a.get("question", "")).strip().casefold() == question.strip().casefold())]
        attrs["answers"] = kept + [{"question": question, "answer": answer, "closed_on": on, "closed_by": by}]
        plan["changed"].add(layer)
        update = next((u for u in plan["records_updated"] if u["id"] == cr), None)
        if update is None:
            update = {"id": cr, "section": "Change requests", "changes": {}}
            plan["records_updated"].append(update)
        update["changes"].setdefault("attributes.answers", {"from": before})["to"] = copy.deepcopy(attrs["answers"])
        if cr in plan["unchanged"]:
            plan["unchanged"].remove(cr)

    def close_question(layer: str, q: dict, answer, cr: str | None, on: str):
        files[layer]["open_questions"].remove(q)
        about, text = q.get("about", "model"), str(q.get("question", ""))
        plan["questions_closed"].append({"about": about, "question": q.get("question"), "answer": answer, "file": f"model/{layer}.yaml",
                                         **({"change_request": cr} if cr else {})})
        plan["changed"].add(layer)
        if cr:
            record_answer(cr, text, answer, on)

    def cr_index() -> dict[str, str]:
        return change_request_index((e, item) for e, (_, item) in by_id.items())

    def common(at: str, entry: dict, keys: set) -> bool:
        before = len(problems)
        if not isinstance(entry, dict):
            problems.append(f"{at}: must be a mapping")
            return False
        problems.extend(f"{at}: key {k!r} is not allowed here; use {', '.join(sorted(keys))}" for k in entry if k not in keys)
        problems.extend(f"{at}: {p}" for p in bad_fields(entry, strings=tuple(k for k in ("id", "ref", "title", "decision", "rationale", "product", "conditions", "note", "kind") if k in keys)))
        if "title" in keys and (not isinstance(entry.get("title"), str) or not entry["title"].strip()):
            problems.append(f"{at}: `title` is required")
        if entry.get("date") is not None and iso_date(entry["date"]) is None:
            problems.append(f"{at}: `date` is {entry['date']!r}; use a YYYY-MM-DD date")
        return len(problems) == before

    for i, entry in enumerate(sections["decisions"]):
        at = f"decisions[{i}]"
        if not common(at, entry, DECISION_KEYS):
            continue
        kind = status_word(entry.get("kind", "adr"))
        status = status_word(entry.get("status", "accepted"))
        if kind not in DECISION_KINDS:
            problems.append(f"{at}: `kind` is {entry.get('kind')!r}; use adr (an architecture decision record) or sbb (a solution building block selection)")
            continue
        if status not in DECISION_STATUSES:
            problems.append(f"{at}: `status` is {entry.get('status')!r}; use one of {', '.join(DECISION_STATUSES)}")
            continue
        if kind == "sbb" and not entry.get("product"):
            problems.append(f"{at}: a building block selection needs `product`, the solution building block chosen")
            continue
        n = len(problems)
        applies = refs(at, entry, "applies_to") or ([default_wp] if default_wp in by_id else [])
        principles = refs(at, entry, "principles", "Principle")
        if len(problems) > n:
            continue
        section, prefix, id_prefix = DECISION_KINDS[kind]
        attrs = {"kind": kind, "status": status, "product": entry.get("product"), "rationale": entry.get("rationale"), "decided_by": by,
                 "decided_on": iso_date(entry["date"]) if entry.get("date") else date}
        record(at, entry, section, prefix, id_prefix, attrs, [(a, "applies to") for a in applies] + [(p, "upholds") for p in principles], entry.get("decision"))
    for i, entry in enumerate(sections["waivers"]):
        at = f"waivers[{i}]"
        if not common(at, entry, WAIVER_KEYS):
            continue
        status = status_word(entry.get("status", ""))
        if status not in WAIVER_STATUSES:
            problems.append(f"{at}: `status` is {entry.get('status')!r}; use one of {', '.join(WAIVER_STATUSES)}")
            continue
        expires = iso_date(entry["expires"]) if entry.get("expires") is not None else None
        if entry.get("expires") is not None and expires is None:
            problems.append(f"{at}: `expires` is {entry['expires']!r}; use a YYYY-MM-DD date")
            continue
        if status == "approved" and not expires:
            problems.append(f"{at}: an approved waiver needs `expires`, the date it lapses")
            continue
        n = len(problems)
        applies = refs(at, entry, "applies_to") or ([default_wp] if default_wp in by_id else [])
        principles = refs(at, entry, "principles", "Principle")
        if len(problems) > n:
            continue
        if not applies and not principles:
            problems.append(f"{at}: a waiver needs `principles` it waives or `applies_to` elements (or a top-level `work_package`)")
            continue
        attrs = {"status": status, "expires": expires, "conditions": entry.get("conditions"), "rationale": entry.get("rationale"),
                 "decided_by" if status != "requested" else "requested_by": by, "decided_on" if status != "requested" else "requested_on": iso_date(entry["date"]) if entry.get("date") else date}
        record(at, entry, "Dispensations", "DS", "con-waiver", attrs, [(a, "applies to") for a in applies] + [(p, "waives") for p in principles], entry.get("rationale"))
    for i, entry in enumerate(sections["change_requests"]):
        at = f"change_requests[{i}]"
        if not common(at, entry, CHANGE_REQUEST_KEYS):
            continue
        status = status_word(entry.get("status", "raised"))
        if status not in CHANGE_REQUEST_STATUSES:
            problems.append(f"{at}: `status` is {entry.get('status')!r}; use one of {', '.join(CHANGE_REQUEST_STATUSES)}")
            continue
        kind = None
        if entry.get("kind") is not None:
            kind = status_word(entry["kind"])
            kind = CHANGE_REQUEST_KIND_ALIASES.get(kind, kind)
            if kind not in CHANGE_REQUEST_KINDS:
                problems.append(f"{at}: `kind` is {entry['kind']!r}; use incremental (absorbed by the current architecture), targeted_update "
                                f"(a targeted update to the phase that owns it) or new_cycle (the trigger for a new ADM cycle)")
                continue
        n = len(problems)
        drivers = refs(at, entry, "driver", "Driver")
        packages = refs(at, entry, "work_package", "Work Package") or ([default_wp] if default_wp in by_id and "work_package" not in entry else [])
        applies = refs(at, entry, "applies_to")
        if len(problems) > n:
            continue
        closing = entry.get("close_questions", "none")
        closing = status_word(closing) if isinstance(closing, str) else closing
        if isinstance(closing, list):
            if not closing or not all(isinstance(c, dict) and set(c) <= QUESTION_CLOSE_KEYS and "about" in c for c in closing):
                problems.append(f"{at}: `close_questions` as a list names open questions to close, each a mapping with `about` and `question`")
                continue
        elif closing not in ("none", "linked"):
            problems.append(f"{at}: `close_questions` is {entry.get('close_questions')!r}; use none, linked, or a list of {{about, question}}")
            continue
        if closing != "none" and status not in CHANGE_REQUEST_DECIDED:
            problems.append(f"{at}: `close_questions` needs a decided change request (approved, rejected or implemented), not one that is {status}")
            continue
        _, existing = existing_record(entry, "req-cr", "Requirement")
        current = change_request_status(by_id[existing][1]) if existing and kind_of(existing) == "Requirement" else None
        if current in CHANGE_REQUEST_TRANSITIONS and status not in CHANGE_REQUEST_TRANSITIONS[current]:
            allowed = [s for s in CHANGE_REQUEST_TRANSITIONS[current] if s != current]
            problems.append(f"{at}: {existing} is {current}; a change request cannot move from {current} to {status}"
                            + (f" (from {current} it can move to {', '.join(allowed)})" if allowed else f" ({current} is final)"))
            continue
        undecided = status in CHANGE_REQUEST_UNDECIDED
        on = iso_date(entry["date"]) if entry.get("date") else date
        attrs = {"kind": kind, "status": status, "rationale": entry.get("rationale"),
                 "raised_by" if undecided else "decided_by": by, "raised_on" if undecided else "decided_on": on}
        links = [(d, "driven by") for d in drivers] + [(w, "implemented by") for w in packages] + [(a, "applies to") for a in applies]
        eid = record(at, entry, "Change requests", "CR", "req-cr", attrs, links, entry.get("rationale"), type_="Requirement", document="Change Management")
        if eid is None or closing == "none":
            continue
        settled = entry.get("rationale") or f"Settled by change request {change_request_ref(by_id[eid][1]) or eid} ({status})."
        if closing == "linked":
            index = cr_index()
            for layer, q in [(layer, q) for layer, q in open_in_files() if question_change_request(q, index) == eid]:
                close_question(layer, q, settled, eid, on)
            continue
        for j, item in enumerate(closing):
            found = find_question(f"{at}.close_questions[{j}]", item.get("about"), item.get("question"))
            if found:
                close_question(found[0], found[1], item.get("answer") or settled, eid, on)
    rank = {s: n for n, s in enumerate(WORK_PACKAGE_STATUSES)}
    for i, entry in enumerate(sections["work_packages"]):
        at = f"work_packages[{i}]"
        if not common(at, entry, WP_STATUS_KEYS):
            continue
        wp, status = entry.get("id"), status_word(entry.get("status", ""))
        if kind_of(wp) != "Work Package":
            problems.append(f"{at}: {wp!r} is not a Work Package in the model")
            continue
        if status not in WORK_PACKAGE_STATUSES:
            problems.append(f"{at}: `status` is {entry.get('status')!r}; use one of {', '.join(WORK_PACKAGE_STATUSES)} (planned -> in_progress -> completed)")
            continue
        layer, item = by_id[wp]
        current = status_word(attributes_of(item).get("status", "")) or None
        if current in rank and rank[status] < rank[current]:
            problems.append(f"{at}: {wp} is {current}; a status moves planned -> in_progress -> completed and cannot go back to {status}")
            continue
        if current == status:
            plan["unchanged"].append(wp)
            continue
        merge_fields(item, {"attributes": {"status": status}}, ("attributes",))
        plan["work_packages"].append({"id": wp, "from": current, "to": status, **({"note": entry["note"]} if entry.get("note") else {})})
        plan["changed"].add(layer)
    for i, entry in enumerate(sections["questions_closed"]):
        at = f"questions_closed[{i}]"
        if not common(at, entry, QUESTION_CLOSE_KEYS):
            continue
        found = find_question(at, entry.get("about"), entry.get("question"))
        if not found:
            continue
        close_question(found[0], found[1], entry.get("answer"), question_change_request(found[1], cr_index()), date)
    if problems:
        raise IntakeError(label, problems)
    plan["origin"] = {"from": origin, "by": by, "date": date}
    return plan


def run_ingest_decision(args) -> int:
    import datetime as dt
    repository, source = Path(args.repository), Path(args.source)
    pack, model, findings = load(args.repository, args.rule_pack)
    refusal = require_clean_model(repository, pack, model, findings, "ingest-decision")
    if refusal:
        print(json.dumps(refusal, indent=2))
        return 1
    plan = plan_decisions(model, pack, read_intake(source, (".json", ".yaml", ".yml")), source.name, dt.date.today().isoformat())
    keys = ("records_added", "records_updated", "relationships_added", "work_packages", "questions_closed", "unchanged")
    result = {"ok": True, "dry_run": bool(args.dry_run), "source": str(source), "receipt": plan["origin"],
              "summary": {k: len(plan[k]) for k in keys}, **{k: plan[k] for k in keys}}
    return apply_intake(repository, pack, model, plan, args.dry_run, "pre-decision", result, gates=True)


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
        raise InputError(f"cannot write the routing rule in {workspace}: {exc}") from exc
    return done


# ---------------------------------------------------------------- audit


AUDIT_FORMATS = ("json", "text", "md")
AUDIT_CATEGORIES = {  # in report order
    "unmodeled-service": "Unmodeled services",
    "contract-drift": "Contract drift",
    "iac-drift": "Infrastructure-as-code drift",
    "trust-zone-violation": "Trust-zone boundary violations",
    "stale-work-package": "Stale work packages",
}
AUDIT_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "history", "views", "dist", "build", "target", "site-packages"}
AUDIT_MAX_BYTES = 2 * 1024 * 1024  # larger files are generated or data, not manifests or contracts
SERVICE_MANIFESTS = ("package.json", "pyproject.toml", "Cargo.toml", "go.mod", "pom.xml", "Dockerfile")
COMPOSE_FILE = re.compile(r"^(?:docker-)?compose[\w.-]*\.ya?ml$", re.I)
SERVICE_ROOTS = ("services", "apps")
CONTRACT_DIRS = ("contracts", "openapi", "asyncapi")
IAC_DIRS = ("infra", "iac", "terraform", "k8s", "kubernetes", "helm", "deploy")
IAC_SUFFIXES = (".tf", ".tfvars")
DATA_SUFFIXES = (".yaml", ".yml", ".json")
SERVICE_TYPES = ("Application Component", "Node")  # what a deployable service is modeled as
SERVICE_SUFFIXES = ("-service", "-svc", "-api", "-app", "-server", "-worker")
ELEMENT_PREFIX = re.compile(r"^(?:app|apc|ac|svc|srv|service|comp|tn|node|tech|sys)-")
AUDIT_ALIAS_KEYS = ("service", "service_name", "services", "repo", "repository", "package", "alias", "aliases", "code", "deployment", "image", "path")
AR_REF = re.compile(r"(?<![A-Za-z0-9_-])ar-[a-z0-9]+(?:-[a-z0-9]+)*(?![A-Za-z0-9_])")
ELEMENT_REF = re.compile(r"""(?i)(?<![A-Za-z0-9])(?:x-)?aea[_-]?element["']?\s*[:=]\s*["']?([a-z0-9]+(?:-[a-z0-9]+)*)""")
ZONE_DECL = re.compile(r"""(?im)(?:^|[\s{,"'./])(?:trust|security|network)[_-]?zone["']?\s*[:=]\s*["']?([A-Za-z0-9][A-Za-z0-9 ._-]*?)["']?\s*(?:[,}#\]]|$)""")
CONTRACT_SNIFF = re.compile(r"""^\s*["']?(openapi|asyncapi|swagger)["']?\s*:""", re.M)
PCI_WORDS = re.compile(r"(?i)(?<![A-Za-z0-9])(pan|pci(?:[-_ ]?dss)?|cardholder(?:[-_ ]?data)?|card[-_ ]?numbers?|primary[-_ ]?account[-_ ]?numbers?|cde)(?![A-Za-z0-9])")
UNENCRYPTED = re.compile(r"""(?i)(?:encrypt(?:ed|ion)?|tls|mtls|ssl)["']?\s*[:=]\s*["']?(?:false|no|none|off|disabled|plaintext)\b|\bhttp://(?!localhost|127\.0\.0\.1)""")
RESTRICTED_ZONE_WORDS = ("cde", "pci", "cardholder", "restricted")


def audit_key(text) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def service_keys(text) -> set[str]:
    """A service name's comparison keys: normalized, also without a trailing -service, -api... and as its last path segment."""
    text = str(text).strip().rstrip("/")
    keys = set()
    for t in {text, text.rsplit("/", 1)[-1]}:
        key = audit_key(t)
        if key:
            keys.add(key)
            keys.update(key[: -len(s)] for s in SERVICE_SUFFIXES if key.endswith(s) and len(key) > len(s))
    return keys


def element_keys(el: dict) -> set[str]:
    texts = [el.get("id", ""), el.get("name", ""), ELEMENT_PREFIX.sub("", audit_key(el.get("id", "")))]
    values = attributes_of(el)
    for key in AUDIT_ALIAS_KEYS:
        value = values.get(key)
        texts += [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str)]
    return set().union(*(service_keys(t) for t in texts if t))


def attribute_strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [s for v in value for s in attribute_strings(v)]
    if isinstance(value, dict):
        return [s for v in value.values() for s in attribute_strings(v)]
    return []


def read_small(path: Path) -> str | None:
    try:
        if path.stat().st_size > AUDIT_MAX_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def manifest_service_name(path: Path, text: str) -> str | None:
    """The service a manifest names: package, project or module name, artifactId; a Dockerfile's folder."""
    n = path.name
    try:
        if n == "package.json":
            value = json.loads(text).get("name")
            return value.rsplit("/", 1)[-1] if isinstance(value, str) else None
        if n in ("pyproject.toml", "Cargo.toml"):
            data = tomllib.loads(text)
            value = (data.get("project") or {}).get("name") or ((data.get("tool") or {}).get("poetry") or {}).get("name") or (data.get("package") or {}).get("name")
            return value if isinstance(value, str) else None
        if n == "go.mod":
            m = re.search(r"^module\s+(\S+)", text, re.M)
            parts = m.group(1).rstrip("/").split("/") if m else []
            while parts and re.fullmatch(r"v\d+", parts[-1]):
                parts.pop()
            return parts[-1] if parts else None
        if n == "pom.xml":
            m = re.search(r"<artifactId>\s*([^<\s]+)\s*</artifactId>", re.sub(r"(?s)<parent>.*?</parent>|<dependencies>.*", "", text))
            return m.group(1) if m else None
        if n == "Dockerfile":
            return path.parent.name
    except (ValueError, AttributeError):
        return None
    return None


def compose_services(text: str) -> list[str]:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return []
    services = data.get("services") if isinstance(data, dict) else None
    return [str(k) for k in services] if isinstance(services, dict) else []


def scan_artifact(path: Path, rel: str, kind: str, text: str) -> dict:
    zones = []
    for m in ZONE_DECL.finditer(text):
        value = m.group(1).strip()
        if value and not re.match(r"(?i)(var|local|module|data|each)\.", value) and value not in zones:
            zones.append(value)
    pci = sorted({m.group(1).lower() for m in PCI_WORDS.finditer(text)})
    return {"path": rel, "kind": kind, "refs": sorted(set(AR_REF.findall(text))), "element_refs": sorted({m.group(1).lower() for m in ELEMENT_REF.finditer(text)}),
            "zones": zones, "pci": pci, "unencrypted": bool(UNENCRYPTED.search(text)), "services": []}


def scan_workspace(workspace: Path, skip: set[Path]) -> dict:
    """What the workspace holds: services (from services/* and apps/* folders, service manifests in subfolders and
    compose files), contracts (OpenAPI, AsyncAPI and files under contracts/, openapi/, asyncapi/) and IaC files
    (.tf, .tfvars, compose files, YAML and JSON under infra/, iac/, terraform/, k8s/, deploy/...). Hidden folders,
    virtual environments, dependencies, build output, history/ and views/ are skipped; so is the repository itself."""
    services: dict[str, dict] = {}
    folders: dict[Path, str] = {}  # a service's folder -> its key, so manifests below it merge into it
    artifacts: list[dict] = []
    resolved_workspace = workspace.resolve()

    def relative(path: Path) -> str:
        try:
            return path.resolve().relative_to(resolved_workspace).as_posix()
        except ValueError:
            return path.as_posix()

    def add_service(name: str, path: Path, via: str, folder: Path | None = None) -> str | None:
        key = None
        probe = folder
        while probe is not None and key is None and probe != resolved_workspace and resolved_workspace in probe.parents:
            key, probe = folders.get(probe), probe.parent
        key = key or audit_key(name)
        if not key:
            return None
        entry = services.setdefault(key, {"name": name, "aliases": set(), "paths": [], "via": []})
        entry["aliases"].add(name)
        for field, value in (("paths", relative(path)), ("via", via)):
            if value not in entry[field]:
                entry[field].append(value)
        if folder is not None:
            folders.setdefault(folder, key)
        return key

    for root, dirs, files in os.walk(workspace):
        here = Path(root).resolve()
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in AUDIT_SKIP_DIRS and (here / d).resolve() not in skip)
        parts = set(Path(relative(here)).parts) if here != resolved_workspace else set()
        if here.name in SERVICE_ROOTS and here != resolved_workspace:
            for d in dirs:
                add_service(d, here / d, "folder", here / d)
        for f in sorted(files):
            path = here / f
            rel = relative(path)
            suffix = path.suffix.lower()
            if COMPOSE_FILE.match(f):
                text = read_small(path)
                if text is None:
                    continue
                artifact = scan_artifact(path, rel, "iac", text)
                artifact["services"] = [k for k in (add_service(s, path, "compose") for s in compose_services(text)) if k]
                artifacts.append(artifact)
            elif f in SERVICE_MANIFESTS:
                if here == resolved_workspace:
                    continue  # a workspace root manifest is monorepo tooling, not a service
                text = read_small(path)
                if text is None:
                    continue
                key = add_service(manifest_service_name(path, text) or here.name, path, f, here)
                artifact = scan_artifact(path, rel, "manifest", text)
                artifact["services"] = [key] if key else []
                artifacts.append(artifact)
            elif suffix in IAC_SUFFIXES or (suffix in DATA_SUFFIXES and parts & set(IAC_DIRS)):
                text = read_small(path)
                if text is not None:
                    artifacts.append(scan_artifact(path, rel, "iac", text))
            elif suffix in DATA_SUFFIXES:
                in_contracts = bool(parts & set(CONTRACT_DIRS)) or re.search(r"(?i)openapi|asyncapi|swagger", f)
                text = read_small(path)
                if text is not None and (in_contracts or CONTRACT_SNIFF.search(text[:4096])):
                    artifacts.append(scan_artifact(path, rel, "contract", text))
    return {"services": services, "artifacts": artifacts}


def restricted_zone(zone: str, sensitive_zones: set[str]) -> bool:
    key = audit_key(zone)
    return key in sensitive_zones or any(w in key.split("-") for w in RESTRICTED_ZONE_WORDS)


def audit_finding(severity: str, category: str, message: str, **where) -> dict:
    return finding(severity, category, message, category=category, **where)


def audit(model: Model, pack: RulePack, scan: dict) -> list[dict]:
    """Drift between the model and the workspace: services nothing models, contract and IaC references and zones the
    model does not hold, trust-zone boundaries the artifacts cross or contradict, and Work Packages whose status the
    artifacts contradict. `model` may be scoped to an initiative: names, ids and zones are matched against the whole
    repository (model.full), and only the scoped model's Work Packages are judged."""
    whole = model.full or model
    findings: list[dict] = []
    kind = {e: archimate_type(el, pack) for e, el in whole.elements.items()}
    # what the model holds: service keys, references (ids and attribute values) and trust zones
    service_index: dict[str, set[str]] = defaultdict(set)
    for eid, el in whole.elements.items():
        if kind[eid] in SERVICE_TYPES:
            for key in element_keys(el):
                service_index[key].add(eid)
    ref_index: dict[str, str] = {}
    for eid, el in whole.elements.items():
        ref_index.setdefault(eid, eid)
        for value in attribute_strings(el.get("attributes")):
            for ref in AR_REF.findall(value.lower()):
                ref_index.setdefault(ref, eid)
    zones = element_zones(whole, pack)
    crossings = trust_zone_crossings(whole, pack)
    zone_names = {audit_key(z) for z, _ in zones.values()} | {audit_key(z) for z in crossings["zones"]}
    sensitive_zones = {audit_key(zones[e][0]) for e, el in whole.elements.items() if e in zones and PCI_WORDS.search(sensitivity([el]) or "")}
    crossing_of = {}
    for c in crossings["crossings"]:
        crossing_of.setdefault(frozenset((c["source"], c["target"])), c)

    def matched(service: dict) -> set[str]:
        return set().union(*(service_index.get(k, set()) for a in service["aliases"] for k in service_keys(a)))

    service_elements = {}
    for key, service in sorted(scan["services"].items()):
        service_elements[key] = matched(service)
        if not service_elements[key]:
            findings.append(audit_finding("warning", "unmodeled-service", f"service {service['name']!r} ({', '.join(service['via'])}) matches no modeled Application Component or Node",
                                          path=service["paths"][0], service=service["name"]))

    for art in scan["artifacts"]:
        category = {"contract": "contract-drift", "iac": "iac-drift"}.get(art["kind"])
        explicit = set()
        if category:
            for ref in art["refs"]:
                if ref in ref_index:
                    explicit.add(ref_index[ref])
                else:
                    findings.append(audit_finding("warning", category, f"{art['path']} references {ref}, which is no element id or attribute in the model", path=art["path"], ref=ref))
            for ref in art["element_refs"]:
                if ref in whole.elements:
                    explicit.add(ref)
                else:
                    findings.append(audit_finding("warning", category, f"{art['path']} names element {ref!r}, which the model does not hold", path=art["path"], ref=ref))
            for zone in art["zones"]:
                if audit_key(zone) not in zone_names:
                    findings.append(audit_finding("warning", category, f"{art['path']} declares trust zone {zone!r}, which no modeled element sits in"
                                                  + (f" (the model's zones: {', '.join(sorted(crossings['zones']))})" if crossings["zones"] else ""), path=art["path"], zone=zone))
        linked = explicit | set().union(*(service_elements.get(k, set()) for k in art["services"]))
        modeled = {e: zones[e][0] for e in sorted(linked) if e in zones}
        declared = {audit_key(z): z for z in art["zones"]}
        here = set(art["zones"]) | set(modeled.values())
        pci = bool(art["pci"])
        # declared zone against the zone the model places a linked element in
        if declared:
            for eid, zone in modeled.items():
                if audit_key(zone) not in declared:
                    hot = restricted_zone(zone, sensitive_zones) or any(restricted_zone(z, sensitive_zones) for z in art["zones"])
                    findings.append(audit_finding("error" if hot and (pci or restricted_zone(zone, sensitive_zones)) else "warning", "trust-zone-violation",
                                                  f"{art['path']} places {name(whole, eid)} in {', '.join(art['zones'])}, but the model places it in {zone}",
                                                  path=art["path"], element=eid, zone=zone))
        # one artifact reaching elements in different zones: the model must hold that crossing
        if art["kind"] != "manifest":
            ids = sorted(e for e in explicit if e in zones)
            for i, a in enumerate(ids):
                for b in ids[i + 1:]:
                    za, zb = zones[a][0], zones[b][0]
                    if audit_key(za) == audit_key(zb):
                        continue
                    hot = restricted_zone(za, sensitive_zones) or restricted_zone(zb, sensitive_zones)
                    crossing = crossing_of.get(frozenset((a, b)))
                    if crossing is None:
                        findings.append(audit_finding("error" if hot and (pci or art["unencrypted"]) else "warning", "trust-zone-violation",
                                                      f"{art['path']} links {name(whole, a)} ({za}) and {name(whole, b)} ({zb}), but no modeled relationship crosses that boundary",
                                                      path=art["path"], element=a, zone=f"{za} / {zb}"))
                    elif crossing["encryption"] == "no" or (hot and art["unencrypted"]):
                        findings.append(audit_finding("error", "trust-zone-violation",
                                                      f"{art['path']} links {name(whole, a)} ({za}) and {name(whole, b)} ({zb}) across a boundary the model or the artifact leaves unencrypted",
                                                      path=art["path"], element=a, zone=f"{za} / {zb}"))
        # cardholder data outside a restricted (CDE) zone, or unencrypted at one
        if pci:
            words = ", ".join(art["pci"])
            if not any(restricted_zone(z, sensitive_zones) for z in here):
                findings.append(audit_finding("error" if (art["unencrypted"] or here) else "warning", "trust-zone-violation",
                                              f"{art['path']} carries cardholder data indicators ({words}) " + (f"in {', '.join(sorted(here))}, not a restricted (CDE) zone" if here else "but sits in no restricted (CDE) zone the model or the file names")
                                              + ("; encryption is disabled" if art["unencrypted"] else ""), path=art["path"]))
            elif art["unencrypted"]:
                findings.append(audit_finding("error", "trust-zone-violation", f"{art['path']} carries cardholder data indicators ({words}) at a restricted zone with encryption disabled", path=art["path"]))

    # Work Package status against what the workspace already holds
    evidence: dict[str, list[str]] = defaultdict(list)
    for key, eids in service_elements.items():
        for eid in eids:
            evidence[eid].append(scan["services"][key]["paths"][0])
    for art in scan["artifacts"]:
        for ref in art["refs"] + art["element_refs"]:
            eid = ref_index.get(ref) or (ref if ref in whole.elements else None)
            if eid and art["path"] not in evidence[eid]:
                evidence[eid].append(art["path"])
    for wp in sorted(e for e in model.elements if kind.get(e) == "Work Package"):
        status = status_word(attributes_of(model.elements[wp]).get("status", ""))
        reached = sorted({e for e, _ in realized_by_work_package(whole, pack, wp)})
        if status == "planned":
            built = [e for e in reached if whole.elements[e].get("gap") == "new" and evidence.get(e)]
            seen = sorted({p for e in [wp] + built for p in evidence.get(e, [])})
            if seen:
                what = ", ".join(name(whole, e) for e in built) or name(whole, wp)
                findings.append(audit_finding("warning", "stale-work-package", f"{name(whole, wp)} is planned, but the workspace already implements {what} ({', '.join(seen[:4])})",
                                              path=seen[0], element=wp))
        elif status == "completed":
            for e in reached:
                if whole.elements[e].get("gap") == "eliminated" and evidence.get(e):
                    findings.append(audit_finding("warning", "stale-work-package", f"{name(whole, wp)} is completed, but {name(whole, e)}, which it eliminates, is still in the workspace ({evidence[e][0]})",
                                                  path=evidence[e][0], element=wp))
    order = {c: i for i, c in enumerate(AUDIT_CATEGORIES)}
    unique = {json.dumps(f, sort_keys=True): f for f in findings}
    return sorted(unique.values(), key=lambda f: (order[f["category"]], f["severity"] != "error", f.get("path", ""), f["message"]))


def audit_markdown(result: dict) -> str:
    c = result["counts"]
    lines = ["# Architecture drift audit", "", GENERATED_NOTE.format(command="audit"), "",
             f"- Repository: `{result['repository']}`", f"- Workspace: `{result['workspace']}`"]
    if result.get("initiative"):
        lines.append(f"- Initiative: {initiative_label(result['initiative'])}")
    lines += [f"- Scanned: {c['services']} services, {c['contracts']} contracts, {c['iac_files']} IaC files, {c['manifests']} service manifests",
              f"- Findings: {c['findings']} ({c['error']} errors, {c['warning']} warnings)", ""]
    if not result["findings"]:
        return "\n".join(lines + ["No drift found: the workspace matches the model.", ""])
    lines += ["## Summary", "", "| Category | Errors | Warnings | Total |", "|---|---|---|---|"]
    lines += [f"| {s['title']} | {s['error']} | {s['warning']} | {s['count']} |" for s in result["summary"]]
    for s in result["summary"]:
        items = [f for f in result["findings"] if f["category"] == s["category"]]
        if not items:
            continue
        lines += ["", f"## {s['title']} ({len(items)})", "", "| Severity | Path | Element | Finding |", "|---|---|---|---|"]
        lines += [f"| {f['severity']} | `{f.get('path', '')}` | {f.get('element', '')} | {cell_text(f['message'])} |" for f in items]
    return "\n".join(lines) + "\n"


def audit_text(result: dict) -> str:
    c = result["counts"]
    lines = [f"Architecture drift audit: {result['repository']}", f"Workspace: {result['workspace']}"]
    if result.get("initiative"):
        lines.append(f"Initiative: {initiative_label(result['initiative'])}")
    lines += [f"Scanned: {c['services']} services, {c['contracts']} contracts, {c['iac_files']} IaC files, {c['manifests']} service manifests",
              f"Findings: {c['findings']} ({c['error']} errors, {c['warning']} warnings)"]
    if not result["findings"]:
        return "\n".join(lines + ["", "No drift found: the workspace matches the model."]) + "\n"
    for s in result["summary"]:
        items = [f for f in result["findings"] if f["category"] == s["category"]]
        if items:
            lines += ["", f"{s['title']} ({len(items)}):"]
            lines += [f"  [{f['severity']}] {f['message']}" for f in items]
    return "\n".join(lines) + "\n"


def run_audit(args) -> int:
    repository = Path(args.repository)
    if not repository.is_dir():
        raise InputError(f"no repository folder at {repository}")
    workspace = Path(args.workspace) if args.workspace else repository.resolve().parent
    if not workspace.is_dir():
        raise InputError(f"no workspace folder at {workspace}")
    pack, model, findings = scoped_load(args, require_clean=True)
    errors = [f for f in findings if f["severity"] == "error"]
    if errors:
        print(json.dumps({"ok": False, "reason": "the model has schema errors; fix them before an audit", "findings": errors}, indent=2))
        return 1
    scan = scan_workspace(workspace, {repository.resolve()})
    found = audit(model, pack, scan)
    kinds = Counter(a["kind"] for a in scan["artifacts"])
    summary = [{"category": cat, "title": title, "count": sum(1 for f in found if f["category"] == cat),
                **{s: sum(1 for f in found if f["category"] == cat and f["severity"] == s) for s in ("error", "warning")}} for cat, title in AUDIT_CATEGORIES.items()]
    counts = {"findings": len(found), **{s: sum(1 for f in found if f["severity"] == s) for s in ("error", "warning", "info")},
              **{s["category"]: s["count"] for s in summary}, "services": len(scan["services"]), "contracts": kinds["contract"],
              "iac_files": kinds["iac"], "manifests": kinds["manifest"], "work_packages": sum(1 for el in model.elements.values() if archimate_type(el, pack) == "Work Package")}
    result = {"ok": counts["error"] == 0, "repository": str(model.repository), "workspace": str(workspace),
              **({"initiative": model.initiative} if model.initiative else {}), "counts": counts, "summary": summary, "findings": found}
    code = 0 if result["ok"] else 1
    text = {"json": lambda r: json.dumps(r, indent=2, default=str) + "\n", "text": audit_text, "md": audit_markdown}[args.format](result)
    if not args.out:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        sys.stdout.write(text)
        return code
    try:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise InputError(f"cannot write {args.out}: {exc}") from exc
    print(json.dumps({"ok": result["ok"], "format": args.format, "out": args.out, "counts": counts}, indent=2))
    return code


INITIATIVE_HELP = "scope to one initiative: the shared enterprise elements (tagged with no initiative) plus those tagged with this id; an id from the `initiatives` registry in manifest.yaml when there is one"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="scaffold an empty architecture repository: model/<layer>.yaml for each rule pack layer, views/ and docs/")
    init.add_argument("--repository", required=True, help="architecture repository folder to create or complete")
    init.add_argument("--rule-pack")
    init.add_argument("--layers", help="comma-separated layers to scaffold (default: every layer in the rule pack)")
    init.add_argument("--with-routing-rule", nargs="?", const="auto", choices=["auto", "claude", "agents", "both"],
                      help="also append the Architecture-First Routing Rule block to the workspace's CLAUDE.md and AGENTS.md (auto, the default: "
                           "whichever exist, both when neither does; claude, agents or both to choose); a file already holding the block is left as it is")
    init.add_argument("--workspace", help="workspace folder for --with-routing-rule (default: the repository's parent folder)")
    migrate = sub.add_parser("migrate-rules", help=f"rewrite legacy {LEGACY_RULE_PACK_NAME} rule_pack references in _bmad/config.toml and <repository>/manifest.yaml to {DEFAULT_RULE_PACK.name}")
    migrate.add_argument("--workspace", default=".", help="the project root holding _bmad/ (default: the current folder)")
    migrate.add_argument("--repository", help="architecture repository holding manifest.yaml (default: <workspace>/architecture)")
    migrate.add_argument("--dry-run", action="store_true", help="report the rewrites without changing any file")
    migrate.add_argument("--extract-custom", nargs="?", const="", metavar="PACK", help=f"also extract the house rules, custom rules and entity aliases of a legacy rule pack (default: the {LEGACY_RULE_PACK_NAME} beside a rewritten reference) as an aea-rules.yaml overlay")
    migrate.add_argument("--out", help="with --extract-custom: write the overlay YAML here (default: JSON only)")
    check = sub.add_parser("check", help="check the model against the schema and rule pack")
    check.add_argument("--repository", required=True, help="architecture repository folder holding model/")
    check.add_argument("--rule-pack", help="rule pack YAML (default: the one beside this script)")
    check.add_argument("--phase", help="also apply this ADM phase's forbidden relationships and completeness (any phase in the rule pack, such as preliminary, a, b, c, d or ef), and roll up the warnings earlier phases' checks still raise")
    check.add_argument("--report", help="write the findings as Markdown to this file")
    check.add_argument("--initiative", help=INITIATIVE_HELP + "; collisions and sequencing are still judged against the whole repository")
    gate = sub.add_parser("gate-check", help="ARB readiness checklists for the TOGAF® ADM governance gates: pass, warn or fail per item")
    gate.add_argument("--repository", required=True)
    gate.add_argument("--rule-pack")
    gate.add_argument("--initiative", help=INITIATIVE_HELP + "; collisions and sequencing are still judged against the whole repository")
    gate.add_argument("--gate", choices=list(GATE_IDS), help="one gate: a (Architecture Vision), bcd (Architecture Definition), ef (Implementation and Migration Plan), gh (implementation governance and change); default every gate")
    gate.add_argument("--report", help="also write the checklist as Markdown to this file")
    render = sub.add_parser("render", help="write Markdown views, and Mermaid and SVG diagrams, to <repository>/views/")
    render.add_argument("--repository", required=True)
    render.add_argument("--rule-pack")
    render.add_argument("--no-diagrams", action="store_true", help="write the Markdown views only, not views/diagrams/, diagrams.md or diagrams.html")
    render.add_argument("--initiative", help=INITIATIVE_HELP + "; writes to <repository>/views/initiatives/<id>/")
    export = sub.add_parser("export", help="write the model in an exchange format")
    export.add_argument("--repository", required=True)
    export.add_argument("--rule-pack")
    export.add_argument("--format", required=True, choices=["archimate-xml"], help="archimate-xml: ArchiMate® Model Exchange File Format XML")
    export.add_argument("--out", help="file to write (default: <repository>/exports/archimate-model.xml)")
    export.add_argument("--name", default="Enterprise architecture model", help="model name in the export")
    rules = sub.add_parser("rules", help="list rule pack entries")
    rules.add_argument("--rule-pack")
    rules.add_argument("--status", choices=list(RULE_STATUSES), help="only entries with this status")
    rules.add_argument("--unverified", action="store_true", help="same as --status unverified")
    rules.add_argument("--entities", action="store_true", help="only the TOGAF® entity names a model may use, and the unmapped ones")
    snapshot = sub.add_parser("snapshot", help="save the model's elements and open questions for a later diff")
    snapshot.add_argument("--repository", required=True)
    snapshot.add_argument("--rule-pack")
    snapshot.add_argument("--out", required=True, help="JSON file to write")
    sub.add_parser("schema", help="print the annotated shape of a model layer file")
    output_options = argparse.ArgumentParser(add_help=False)
    output_options.add_argument("--repository", required=True)
    output_options.add_argument("--rule-pack")
    output_options.add_argument("--out", help="folder to write to (default: <repository>/publish or <repository>/handoff, with initiatives/<id>/ under it for --initiative)")
    output_options.add_argument("--initiative", help=INITIATIVE_HELP)
    output_options.add_argument("--name", help="model name on the cover (default: the repository's parent folder name)")
    output_options.add_argument("--pdf", default="auto", choices=["auto", "never", "word", "libreoffice"], help="also write PDF: auto uses Microsoft Word or LibreOffice when installed (default auto)")
    output_options.add_argument("--rasterizer", default="auto", choices=["auto", "none", "cairosvg", "browser", "svglib"], help="how diagrams become PNG pictures in Word (default: the first that works)")
    publish = sub.add_parser("publish", parents=[output_options], help="write consolidated Word (and PDF) packs: executive and review board, governance and change, and the executive decision brief")
    publish.add_argument("--pack", default="all", choices=["all", "executive", "governance", "brief"],
                         help="which pack: executive (Architecture-Definition-and-Roadmap.docx), governance (Governance-and-Change-Log.docx), "
                              "brief (Executive-Decision-Brief.docx, a two-to-three page leadership brief with no model ids), or all of them (default all)")
    handoff = sub.add_parser("handoff", parents=[output_options], help="write a scoped context package for one Work Package (Markdown, Word, PDF)")
    which = handoff.add_mutually_exclusive_group()
    which.add_argument("--work-package", help="the Work Package id (--out may then name the .md file)")
    which.add_argument("--all", action="store_true", help="every Work Package, in roadmap order")
    which.add_argument("--list", action="store_true", help="list the Work Packages and the Plateau each completes towards; write nothing")
    handoff.add_argument("--markdown-only", action="store_true", help="write Handoff-<id>.md only, no Word or PDF")
    handoff.add_argument("--target", choices=list(HANDOFF_TARGETS),
                         help="who the package is for: ba (Mary), or pm (John) with no work package, write the EA Guardrails & Capability Context Pack, "
                              "ea-guardrails.md (--out may name the .md file, such as _bmad-output/planning-artifacts/ea-guardrails.md); pm with --work-package, "
                              "--all or --list adds a PM/PO planning focus to the work package handoff; sa (Winston) adds the Phase G must-pass conformance "
                              "checklist to it. Default: the work package handoff as before")
    ingest = sub.add_parser("ingest", help="import discovery findings (product briefs, PRDs, brownfield inventories) from JSON or CSV into model/*.yaml, checked against the rule pack")
    ingest.add_argument("--repository", required=True)
    ingest.add_argument("--rule-pack")
    ingest.add_argument("--source", required=True, help="JSON (or YAML) {source?, elements, relationships, open_questions}, or CSV with one record a row")
    ingest.add_argument("--dry-run", action="store_true", help="preview the additions, updates and duplicates with a YAML diff and the post-merge check; write nothing")
    archimate_import = sub.add_parser("import-archimate", help="merge an Open Group ArchiMate® Model Exchange File (3.0, 3.1 or 3.2) into model/*.yaml, checked against the rule pack")
    archimate_import.add_argument("source", metavar="path.xml", help="the exchange file, such as one `export --format archimate-xml` or Archi wrote")
    archimate_import.add_argument("--repository", required=True)
    archimate_import.add_argument("--rule-pack")
    archimate_import.add_argument("--dry-run", action="store_true", help="preview the additions and updates with a YAML diff and the post-merge check; write nothing")
    decision = sub.add_parser("ingest-decision", help="import a return receipt (ADRs, building block selections, waivers, change requests, work package status, closed questions) from Winston, Sofia or the review board")
    decision.add_argument("--repository", required=True)
    decision.add_argument("--rule-pack")
    decision.add_argument("--source", required=True, help="JSON or YAML receipt: {from: sa | po | arb, by?, date?, work_package?, decisions, waivers, change_requests, work_packages, questions_closed}")
    decision.add_argument("--dry-run", action="store_true", help="preview the records and status changes with a YAML diff, the post-merge check and gate readiness; write nothing")
    trace = sub.add_parser("trace", help="line a Phase A Architecture Vision up with the model")
    trace.add_argument("--repository", required=True)
    trace.add_argument("--rule-pack")
    trace.add_argument("--vision", required=True, help="the Architecture Vision document (markdown)")
    diff = sub.add_parser("diff", help="what changed since a snapshot")
    diff.add_argument("--repository", required=True)
    diff.add_argument("--rule-pack")
    diff.add_argument("--since", required=True, help="snapshot JSON written by `snapshot`")
    diff.add_argument("--phase", help="also list elements added or changed outside this phase's layers and types (any phase in the rule pack); "
                      "with h, split them into change_ref-tagged (CR-attributed) items and unattributed drift")
    diff.add_argument("--format", default="json", choices=list(DIFF_FORMATS), help="json (the default), text or md")
    diff.add_argument("--out", help="write the result to this file; stdout then carries a short JSON summary")
    impact = sub.add_parser("impact", help="what a change to one or more elements touches: upstream and downstream elements, by operating model category (one element), or direct, indirect, potential and unknown impact (--target)",
                            description=IMPACT_HELP_DESCRIPTION, epilog=IMPACT_HELP_EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    impact.add_argument("element", nargs="?", help="the element id (the single-element form; dependency rules, see above)")
    impact.add_argument("--target", help="one or more element ids, comma separated: the multi-hop typed-graph form (v2.3; edges as written, "
                                         "see above)")
    impact.add_argument("--max-depth", type=int, help="with --target: follow at most this many hops (default 3)")
    impact.add_argument("--direction", choices=list(IMPACT_DIRECTIONS),
                        help="with --target only: downstream follows each relationship source -> target as written, upstream "
                             "target -> source, both (default) either way. Not the single-element form's dependency direction")
    impact.add_argument("--repository", required=True)
    impact.add_argument("--rule-pack")
    impact.add_argument("--initiative", help=INITIATIVE_HELP + "; the element must be in that scope")
    impact.add_argument("--depth", type=int, help="single-element form only: follow at most this many relationships out from the element "
                                                  "(default: no limit); --target uses --max-depth")
    impact.add_argument("--format", default="json", choices=list(IMPACT_FORMATS),
                        help="json (the default), text or md; --target writes json or md")
    impact.add_argument("--out", help="write the result to this file; stdout then carries a short JSON summary")
    decision_pack = sub.add_parser("decision-pack", help="a risk-tiered review pack for a proposed change: its impact, the ADRs and dispensations governing what it reaches, and the TIME disposition and sunset dates of what it reaches")
    decision_pack.add_argument("--repository", required=True)
    decision_pack.add_argument("--rule-pack")
    decision_pack.add_argument("--initiative", help=INITIATIVE_HELP + "; the targets must be in that scope")
    decision_pack.add_argument("--target", required=True, help="one or more element ids, comma separated: the elements the change touches")
    decision_pack.add_argument("--max-depth", type=int, help="follow at most this many hops from the targets (default 3)")
    decision_pack.add_argument("--direction", default="both", choices=list(IMPACT_DIRECTIONS),
                               help="downstream follows each relationship source -> target as written, upstream target -> source, both (default) either way")
    decision_pack.add_argument("--baseline", help="snapshot JSON written by `snapshot`: also flag the ADRs whose governed elements changed materially since it")
    decision_pack.add_argument("--horizon-days", type=int, default=DEFAULT_HORIZON_DAYS,
                               help=f"how many days ahead a dispensation expiry or sunset date counts as close (default {DEFAULT_HORIZON_DAYS})")
    decision_pack.add_argument("--format", default="json", choices=list(DECISION_FORMATS), help="json (the default) or md")
    decision_pack.add_argument("--out", help="write the pack to this file; stdout then carries a short JSON summary")
    preflight_cmd = sub.add_parser("preflight", help="lint a proposed change before it is built: principles and ADRs, drift, trust zone and sensitive data boundaries, and sunset dependencies")
    preflight_cmd.add_argument("--repository", required=True)
    preflight_cmd.add_argument("--rule-pack")
    preflight_cmd.add_argument("--initiative", help=INITIATIVE_HELP + "; the targets must be in that scope")
    preflight_cmd.add_argument("--target", help="one or more element ids, comma separated: the elements the change touches (combined with the proposal's targets)")
    preflight_cmd.add_argument("--proposal", help="JSON or YAML proposal: {id, title, targets, changes: {<id>: {gap, trust_zone, data_classification, pii, sunset, "
                                                  "time_disposition, lifecycle}}, new_elements, add_relationships, cites_adrs}; laid over a copy of the model, never written")
    preflight_cmd.add_argument("--baseline", help="snapshot JSON written by `snapshot`: also report what the change reaches that changed materially since it")
    preflight_cmd.add_argument("--max-depth", type=int, help="follow at most this many hops from the targets (default 3)")
    preflight_cmd.add_argument("--direction", default="both", choices=list(IMPACT_DIRECTIONS),
                               help="downstream follows each relationship source -> target as written, upstream target -> source (what the targets rely on), both (default) either way")
    preflight_cmd.add_argument("--horizon-days", type=int, default=DEFAULT_HORIZON_DAYS,
                               help=f"how many days ahead a dispensation expiry or sunset date counts as close (default {DEFAULT_HORIZON_DAYS})")
    preflight_cmd.add_argument("--format", default="json", choices=list(PREFLIGHT_FORMATS), help="json (the default), md or sarif (SARIF 2.1.0, for code scanning)")
    preflight_cmd.add_argument("--out", help="write the result to this file; stdout then carries a short JSON summary")
    preflight_cmd.add_argument("--strict", action="store_true", help="fail on warnings as well as errors")
    explore = sub.add_parser("explore", help="write a self-contained, offline HTML explorer: model browser, process tree, impact walk and governance panel")
    explore.add_argument("--repository", required=True)
    explore.add_argument("--rule-pack")
    explore.add_argument("--initiative", help=INITIATIVE_HELP + "; writes to <repository>/views/initiatives/<id>/explorer.html")
    explore.add_argument("--out", help="HTML file to write (default: <repository>/views/explorer.html)")
    explore.add_argument("--as-of", help="the date (YYYY-MM-DD) sunset and dispensation states are judged on (default: today); the same date gives the same file")
    explore.add_argument("--horizon-days", type=int, default=DEFAULT_HORIZON_DAYS,
                         help=f"how many days ahead a dispensation expiry or sunset date counts as close (default {DEFAULT_HORIZON_DAYS})")
    explore.add_argument("--max-depth", type=int, default=3, help="the impact view's starting depth (default 3; the page lets you change it)")
    explore.add_argument("--title", default=aea_explorer.DEFAULT_TITLE, help=f"page title (default {aea_explorer.DEFAULT_TITLE!r})")
    audit = sub.add_parser("audit", help="drift between the model and a codebase workspace: unmodeled services, contract and IaC drift, trust-zone boundary violations, stale work packages")
    audit.add_argument("--repository", required=True, help="architecture repository folder holding model/")
    audit.add_argument("--workspace", help="codebase folder to scan (default: the repository's parent folder)")
    audit.add_argument("--rule-pack")
    audit.add_argument("--initiative", help=INITIATIVE_HELP + "; names and zones are still matched against the whole repository")
    audit.add_argument("--format", default="json", choices=list(AUDIT_FORMATS), help="json (the default), text or md")
    audit.add_argument("--out", help="write the report to this file; stdout then carries a short JSON summary")
    promote = sub.add_parser("promote", help="make delivered target elements the new baseline: clear `gap: new | enhanced`, remove `gap: eliminated` elements and their relationships, after archiving the model")
    promote.add_argument("--repository", required=True)
    promote.add_argument("--rule-pack")
    promote.add_argument("--initiative", help="promote only the changes this initiative makes (tagged with it, or its Work Packages deliver them), clear the promoted elements' initiative tags, and mark it completed in manifest.yaml")
    promote.add_argument("--plateau", help="promote only the changes that land on this Plateau or an earlier one")
    promote.add_argument("--dry-run", action="store_true", help="report the plan and the post-promotion check; write nothing")
    promote.add_argument("--snapshot-dir", help="folder for the pre-promotion copy of model/ and manifest.yaml (default: <repository>/history/pre-promote-<UTC timestamp>/)")
    promote.add_argument("--report", help="also write the Markdown promotion summary to this file (works with --dry-run)")
    pr_check = sub.add_parser("pr-check", help="CI / pull request gate: every check, plus material changes and ADRs to review since a baseline snapshot; json, SARIF 2.1.0 or text")
    pr_check.add_argument("--repository", required=True)
    pr_check.add_argument("--rule-pack")
    pr_check.add_argument("--baseline", help="snapshot JSON written by `snapshot` (on the base branch): also report material changes since it and flag the ADRs governing them")
    pr_check.add_argument("--format", default="json", choices=list(aea_ci.PR_CHECK_FORMATS), help="json (the default), sarif (SARIF 2.1.0 for code scanning) or text")
    pr_check.add_argument("--out", help="write the result to this file; stdout then carries a short JSON summary")
    pr_check.add_argument("--strict", action="store_true", help="fail on warnings as well as errors")
    query = sub.add_parser("query", help="a compact, size-capped context slice about the elements a change touches, for a delivery agent")
    query.add_argument("--repository", required=True)
    query.add_argument("--rule-pack")
    query.add_argument("--touches", required=True, action="append", help="element ids, comma-separated or repeated")
    query.add_argument("--max-bytes", type=int, default=aea_ci.DEFAULT_MAX_BYTES, help=f"the most UTF-8 bytes the compact JSON may take (default {aea_ci.DEFAULT_MAX_BYTES})")
    query.add_argument("--format", default="json", choices=list(aea_ci.QUERY_FORMATS), help="json (compact, the default) or md")
    process = sub.add_parser("process", help="the lightweight business process architecture: the L1-L5 process hierarchy, baseline / target summary and process findings")
    process.add_argument("--repository", required=True)
    process.add_argument("--rule-pack")
    process.add_argument("--state", default="all", choices=list(aea_process.TREE_STATES), help="all (the default), baseline or target")
    process.add_argument("--format", default="json", choices=["json", "md"], help="json (the default) or md")
    tier = sub.add_parser("tier", help="the adaptive engagement tier (lite, initiative or enterprise) from intent signals or manifest.yaml `tier`")
    tier.add_argument("--repository", help="architecture repository whose manifest.yaml `tier` is the explicit tier unless --explicit is given")
    tier.add_argument("--explicit", help="the tier the user asked for: lite, initiative or enterprise")
    for flag, what in (("--regulated", "a regulated organisation"), ("--brownfield", "modernising existing systems"), ("--multi-team", "several delivery teams")):
        tier.add_argument(flag, action="store_true", default=None, help=what)
    tier.add_argument("--domains", type=int, help="number of business or architecture domains affected (default 1)")
    tier.add_argument("--stakeholder-groups", type=int, help="number of distinct stakeholder or governance groups (default 1)")
    tier.add_argument("--compliance", help="comma-separated compliance frameworks in scope, such as PCI-DSS,SOC2")
    tier.add_argument("--horizon-months", type=int, help="planning horizon in months")
    tier.add_argument("--format", default="json", choices=["json", "md"], help="json (the default) or md")
    args = parser.parse_args(argv)
    if args.command == "handoff" and args.target not in ("ba", "pm") and not (args.work_package or args.all or args.list):
        handoff.error("one of the arguments --work-package --all --list is required (or --target ba or --target pm)")
    commands = {"init": run_init, "check": run_check, "render": run_render, "export": run_export, "rules": run_rules, "snapshot": run_snapshot, "diff": run_diff, "trace": run_trace, "schema": run_schema, "publish": run_publish, "handoff": run_handoff, "promote": run_promote, "gate-check": run_gate_check, "impact": run_impact, "audit": run_audit,
                "ingest": run_ingest, "import-archimate": run_import_archimate, "ingest-decision": run_ingest_decision, "migrate-rules": run_migrate_rules,
                "pr-check": run_pr_check, "query": run_query, "process": run_process, "tier": run_tier, "decision-pack": run_decision_pack,
                "preflight": run_preflight, "explore": run_explore}
    try:
        return commands[args.command](args)
    except InputError as exc:
        print(json.dumps({"ok": False, "error": str(exc), **({"problems": exc.problems} if isinstance(exc, IntakeError) else {})}, indent=2 if isinstance(exc, IntakeError) else None), file=sys.stderr)
        return 2
    except Exception as exc:  # a model shape the checks above did not foresee; still a reason, not a traceback
        print(json.dumps({"ok": False, "error": f"unexpected {type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

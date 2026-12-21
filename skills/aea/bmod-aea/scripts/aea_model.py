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
            (v3.1.5) `rules <RULE_ID> --explain [--format md|json]` explains one preflight PF rule instead: what it
            checks, the attributes it reads, its severities and how to clear it; an unknown id exits 2 listing the valid ids.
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
  ingest    --source <file.json|file.csv> [--dry-run] [--strict-contradictions] [--changeset-out <file.md>]: discovery findings (elements, relationships, open questions)
            merged into model/*.yaml with ids normalized or derived, duplicates by id or by type and name updated
            rather than added, and relationship ends resolved by id or name; the merged model must pass `check` or
            nothing is written. --dry-run prints the plan, a YAML diff and the check, and writes nothing
  import-archimate  <path.xml> [--dry-run] [--changeset-out <file.md>]: an Open Group ArchiMate® Model Exchange File (3.0, 3.1 or 3.2 namespace), such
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
  ingest-decision  --source <file.json|file.yaml> [--dry-run] [--allow-stale] [--changeset-out <file.md>]: a return receipt from Winston (sa), Sofia (po) or the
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
            --target <id[,id...]> (v2.3, aea_impact.py) walks by the same dependency rule (v2.6), --direction
            downstream, upstream or both (default), to --max-depth hops (default 3), and sorts what it reaches into
            direct, indirect, potential and unknown impact, with an evidence summary on each row (status, flags,
            staleness as of --as-of), trust zone crossings, data lineage and PII exposure, and the processes and ADRs
            that reference it; --format json or md. Unknown target ids are reported;
            if none is in the model it exits 2. `impact --help` states the shared direction rule
  decision-pack  (v2.3, aea_decision.py) --target <id[,id...]>: a risk-tiered review pack for a proposed change,
            from its impact, the ADRs and dispensations governing what it reaches, and the optional TIME disposition
            and `sunset` date of what it reaches; tier critical, high, moderate or low, each with a review route.
            --max-depth, --direction, --baseline <snapshot>, --horizon-days (default 90); --format json or md; --out.
            v2.6: an `assessment` block (complete, assessment_incomplete or discovery_required) lists missing trust
            zones, data classifications and weak evidence; unless complete, the review route is provisional
  preflight  (v2.3, aea_preflight.py) --target <id[,id...]> and/or --proposal <file.json|file.yaml>: lints a proposed
            change before it is built, laying the proposal over a copy of the model (nothing is written). PF-n findings
            in four sections: principles (ADRs, departures and dispensations), drift (since --baseline <snapshot>, and
            undeclared gaps), boundaries (trust zone crossings, sensitive data) and sunset (sunset dates, Eliminate and
            Migrate dispositions), with the decision-pack risk tier and assessment; PF-40 / PF-41 warn on each element
            the change cannot fully assess (v2.6). --max-depth, --direction (upstream gives what the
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
  sync      fetch every git `includes:` baseline (source https://, http://, ssh://, git@, file:// or *.git; `ref` pinned
            to a tag or a full 40-character SHA; optional `subdir`) into <repository>/.aea-cache/includes/<id>/ with an
            .aea-sync.json record. The only command that runs git: check, preflight and pr-check read the cache and
            report `include-not-synced` when it is missing or stale. --format json (default) or md. Exit 1 on an error
            finding (`include-ref-unpinned`, `include-sync-failed`, ...), 2 on a repository folder that is missing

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
import importlib.util
import json
import re
import sys
import tomllib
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
    DISPENSATION_STATES, DISPENSATION_COVER_STATES, dispensation_status, dispensation_covers,  # v2.6.0 one dispensation-state contract
    legacy_adr_label, legacy_adrs, adr_representation_findings,  # v2.6.0 adr-duplicate / adr-id-conflict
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

    def allowed_relationship_types(self, source_type: str, target_type: str, source_layer: str) -> list[str]:
        """Stage 2.4: the relationship types the pack allows from `source_type` to `target_type` (sorted), for hints."""
        return sorted(t for t in RELATIONSHIP_TYPES if self.allowing_rule(source_type, t, target_type, source_layer) is not None)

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
        self.dispensations: list[dict] = []  # v3.1 manifest.yaml `dispensations:`, resolved (aea_dispensations.py)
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
        if self.manifest.get("dispensations") is not None:
            self.dispensations = aea_dispensations.resolve_dispensations(self.manifest["dispensations"], findings)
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
        self.dispensations = []
        self.adrs = []
        self.processes = []
        self.index_manifest(findings)
        aea_includes.scope_findings(self, pack, findings)
        # Upstream includes first, so a local element redefining an upstream id is the one reported.
        for include in self.includes:
            for layer, data in include["files"].items():
                self._index_file(layer, data, f"{include['alias']}{INCLUDE_SEPARATOR}model/{layer}.yaml", findings, pack, include)
        for layer, data in self.files.items():
            self._index_file(layer, data, f"model/{layer}.yaml", findings, pack, None)
        aea_includes.stamp_origins(self)
        aea_includes.lifecycle_findings(self, findings)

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
        problems += sensitivity_errors + alias_problems(element)  # v2.6.0 optional `aliases` (aea_ingest.py)
        if problems:
            findings.append(finding("error", "schema", "; ".join(problems), file=file, element=eid))
            return
        if eid in self.elements:
            findings.append(aea_includes.id_conflict(self, self.elements[eid], element, eid, file))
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
    scoped.dispensations = getattr(model, "dispensations", [])  # local dispensations are repository-wide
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


INCLUDES_SCRIPT = Path(__file__).resolve().parent / "aea_includes.py"  # v3.1 baseline includes: resolution, cycles, id conflicts, origin


def load_includes_module():
    """aea_includes.py beside this script, loaded once under the name `aea_includes` (it never imports this module)."""
    if "aea_includes" in sys.modules and getattr(sys.modules["aea_includes"], "__file__", None) == str(INCLUDES_SCRIPT):
        return sys.modules["aea_includes"]
    spec = importlib.util.spec_from_file_location("aea_includes", INCLUDES_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# `includes:` resolution (the v2.0 `{path, alias, readonly}` shape and the v3.1 `{id, source, ref, scope, mode}` baseline
# contract), DAG cycle detection, read-only id conflicts and `_origin` provenance live in aea_includes.py beside this
# script; it reads this module's helpers through `bind`, never by importing it.
aea_includes = load_includes_module()
aea_includes.bind(globals())
from aea_includes import include_alias, resolve_includes  # noqa: E402  (re-exports)

DISPENSATIONS_SCRIPT = Path(__file__).resolve().parent / "aea_dispensations.py"  # v3.1 local time-bound dispensations, provenance surfacing


def load_dispensations_module():
    """aea_dispensations.py beside this script, loaded once under the name `aea_dispensations` (it never imports this module)."""
    if "aea_dispensations" in sys.modules and getattr(sys.modules["aea_dispensations"], "__file__", None) == str(DISPENSATIONS_SCRIPT):
        return sys.modules["aea_dispensations"]
    spec = importlib.util.spec_from_file_location("aea_dispensations", DISPENSATIONS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# manifest.yaml `dispensations:` (time-bound local acceptance of one finding on one subject) and the provenance and
# dispensation records check, pr-check (JSON and SARIF) and publish surface live in aea_dispensations.py.
aea_dispensations = load_dispensations_module()
aea_dispensations.bind(globals())
from aea_dispensations import apply_dispensations  # noqa: E402  (re-export; aea_checks.run_checks calls it)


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
        entry.update(aea_includes.contract_fields(inc))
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


def dispensation_summary(model: "Model", result: dict, findings: list, today=None) -> dict:
    """Adds `dispensations` (one row per local dispensation, with its state and how many findings it dispenses) and
    `counts.dispensed` to a command's result when manifest.yaml lists any; leaves the result as it is otherwise."""
    rows = aea_dispensations.summary(model, findings, today)
    if rows:
        result["dispensations"] = rows
        if isinstance(result.get("counts"), dict):
            result["counts"]["dispensed"] = len(aea_dispensations.dispensed_findings(findings))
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
    scoped.untailored = model  # the model before tailoring, as model_fingerprint reads it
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
    # v3.1: dispense load-time findings (such as include-ref-eliminated) now, so the commands that refuse a model with
    # errors honour a live local dispensation; the dispensations' own findings are added once every check has run.
    aea_dispensations.apply_dispensations(model, findings, report=False)
    return pack, model, findings


MODEL_FINGERPRINT_LENGTH = 12  # hex characters of SHA-256 kept (48 bits): enough to tell model versions apart


def _fingerprint_value(value):
    """A record as canonical JSON-ready data: mappings without the loader's `_file`/`_layer`-style bookkeeping keys."""
    if isinstance(value, dict):
        return {str(k): _fingerprint_value(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, (list, tuple)):
        return [_fingerprint_value(v) for v in value]
    return value


def model_fingerprint(model) -> str:
    """A stable short fingerprint of a model's content (v2.7.1, Stage 2.1): the first 12 hex characters of SHA-256 over
    canonical JSON of its elements (by id), relationships and ADR records (each list sorted by its canonical form). It
    reads the parsed records, so YAML formatting, key order, comments, line endings and the file a record sits in do not
    change it; any change to an element, relationship or ADR does. A scoped copy (`--initiative`) is fingerprinted as the
    whole model it was cut from, and a tailored copy (`scope_to_tailoring`) as the model before tailoring: the one
    `ingest-decision` loads."""
    import hashlib
    while getattr(model, "untailored", None) is not None:
        model = model.untailored
    model = getattr(model, "full", None) or model
    canonical = lambda v: json.dumps(_fingerprint_value(v), sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    payload = {
        "elements": {str(e): _fingerprint_value(el) for e, el in sorted((getattr(model, "elements", None) or {}).items(), key=lambda kv: str(kv[0]))},
        "relationships": sorted(canonical(r) for r in (getattr(model, "relationships", None) or [])),
        "adrs": sorted(canonical(a) for a in (getattr(model, "adrs", None) or [])),
    }
    return hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()[:MODEL_FINGERPRINT_LENGTH]


def archimate_type(element: dict, pack: RulePack) -> str | None:
    entry = pack.elements.get(element.get("type"))
    return entry["archimate"] if entry else None


def ends(model: Model, rel: dict):
    return model.elements.get(rel.get("source")), model.elements.get(rel.get("target"))


def plans_change(model: Model, pack: RulePack, rel: dict) -> bool:
    """Whether either end of a relationship is an implementation and migration element."""
    return any(el is not None and archimate_type(el, pack) in IMPLEMENTATION_TYPES for el in ends(model, rel))


# ---------------------------------------------------------------- check (aea_checks.py)

CHECKS_SCRIPT = Path(__file__).resolve().parent / "aea_checks.py"  # v2.5 the `check` command and its check engine


def load_checks_module():
    """aea_checks.py beside this script, loaded once under the name `aea_checks` (it never imports this module)."""
    if "aea_checks" in sys.modules and getattr(sys.modules["aea_checks"], "__file__", None) == str(CHECKS_SCRIPT):
        return sys.modules["aea_checks"]
    spec = importlib.util.spec_from_file_location("aea_checks", CHECKS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The element and relationship checks, the model-wide and completeness checks, `run_checks`, the `check` command and its
# report live in aea_checks.py beside this script; it reads this module's helpers through `bind`, never by importing it.
# Its names are re-exported here, before the sibling modules below are loaded, so `core.run_checks`, `core.scoped_load`,
# `core.latest_phase`, `core.owners`, `core.trace_edges` and the other helpers (the sibling modules and `diagram_core()`),
# `main`'s `check` dispatch and the CLI work as before.
aea_checks = load_checks_module()
aea_checks.bind(globals())
from aea_checks import (  # noqa: E402  (re-exports)
    check_elements, check_relationships, value_stream_parents, owners, trace_edges, nearest_motivation,
    trace_anchors, eliminated, check_gaps, check_initiative_tags, realized_by_work_package, initiative_touches,
    check_initiative_collisions, work_package_dependencies, check_plateau_sequence, FLOW_ATTRIBUTE_ALIASES,
    HOP_LATENCY_KEYS, BUDGET_KEYS, CONTRACT_PREFIX, HOP_WALK_LIMIT, _DURATION, duration_ms, first_present,
    flow_attributes, hop_ms, budget_of, rel_label, known_identifiers, longest_hop_chain, scope_members,
    check_flow_relationships, matches, is_subject, pending_or_error, check_related, check_reaches,
    MOTIVATION_CHECKS, check_completeness, completeness_checks, finding_key, prior_phase_findings, run_checks,
    check_plateau_transitions, check_s2e_state, latest_phase, scoped_load, run_check, report_markdown,
)


# ---------------------------------------------------------------- render and Phase E/F views (aea_views.py)

VIEWS_SCRIPT = Path(__file__).resolve().parent / "aea_views.py"  # v2.5 rendered views and the Phase E/F migration views


def load_views_module():
    """aea_views.py beside this script, loaded once under the name `aea_views` (it never imports this module)."""
    if "aea_views" in sys.modules and getattr(sys.modules["aea_views"], "__file__", None) == str(VIEWS_SCRIPT):
        return sys.modules["aea_views"]
    spec = importlib.util.spec_from_file_location("aea_views", VIEWS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The built-in Markdown views, rule pack views and the Phase E/F roadmap and gaps views live in aea_views.py beside this
# script; it reads this module's helpers through `bind`, never by importing it. Its public names are re-exported here,
# before the sibling modules below are loaded, so `core.name`, `core.cell_text`, `core.targets`, `core.plateau_sequence`
# and `core.work_package_plateaus` (the sibling modules and `diagram_core()`), `report_markdown`, `render` and the CLI
# work as before.
aea_views = load_views_module()
aea_views.bind(globals())
from aea_views import (  # noqa: E402  (re-exports)
    name, attribute_parts, render_capability_map, render_value_streams, render_ownership, render_motivation_trace,
    capability_parents, roadmap_groups, gap_matrix, render_gap_analysis, cell_text, linked_ids, render_pack_view,
    has_attributes, render_attributes, of_type, plateau_sequence, triggering_order, targets, names_of, baseline_plateau,
    arrival_plateau, work_package_plateaus, delivered, render_roadmap, render_gaps,
)


# ---------------------------------------------------------------- operating model and four-tier interactions (aea_opmodel.py)

OPMODEL_SCRIPT = Path(__file__).resolve().parent / "aea_opmodel.py"  # v2.5 baseline and target operating model, four-tier interaction graph


def load_opmodel_module():
    """aea_opmodel.py beside this script, loaded once under the name `aea_opmodel` (it never imports this module)."""
    if "aea_opmodel" in sys.modules and getattr(sys.modules["aea_opmodel"], "__file__", None) == str(OPMODEL_SCRIPT):
        return sys.modules["aea_opmodel"]
    spec = importlib.util.spec_from_file_location("aea_opmodel", OPMODEL_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The baseline and target operating model (nine dimensions) and its four-tier interaction graph (channels, value streams
# and processes, capabilities, enablers) live in aea_opmodel.py beside this script; it reads this module's helpers through
# `bind`, never by importing it. Its public names are re-exported here, so `core.operating_interactions` and
# `core.has_assessed_gaps` (aea_diagrams.py), `core.operating_model` and `core.operating_model_notes` (aea_publish.py),
# `core.channel_tags` and `core.trust_zone_of` (aea_impact.py), `render` and the CLI work as before.
aea_opmodel = load_opmodel_module()
aea_opmodel.bind(globals())
from aea_opmodel import (  # noqa: E402  (re-exports)
    OPERATING_MODEL_DIMENSIONS, OPERATING_MODEL_GROUPS, OPERATING_MODEL_CHANGES, IN_BASELINE, IN_TARGET, CHANNEL_KEYS,
    ZONE_ATTRIBUTES, has_assessed_gaps, maturity_text, channel_tags, trust_zone_of, operating_model, INTERACTION_TIERS,
    TOUCHPOINT_KINDS, INTERACTION_TYPES, STRUCTURE_TYPES, BRIDGE_KINDS, TIER_FLOW_RANK, CHANGE_WORD, operating_interactions,
    change_suffix, interaction_matrix, render_interactions, dimension_types_text, OPERATING_MODEL_DIAGRAM,
    operating_model_notes, render_operating_model,
)


# ---------------------------------------------------------------- application portfolio, traceability and business case (aea_portfolio.py)

PORTFOLIO_SCRIPT = Path(__file__).resolve().parent / "aea_portfolio.py"  # v2.5 TIME disposition, trust zones, traceability, business case


def load_portfolio_module():
    """aea_portfolio.py beside this script, loaded once under the name `aea_portfolio` (it never imports this module)."""
    if "aea_portfolio" in sys.modules and getattr(sys.modules["aea_portfolio"], "__file__", None) == str(PORTFOLIO_SCRIPT):
        return sys.modules["aea_portfolio"]
    spec = importlib.util.spec_from_file_location("aea_portfolio", PORTFOLIO_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The application TIME disposition, trust-zone crossings, requirements traceability, business case and the gap analysis
# matrix sizes live in aea_portfolio.py beside this script; it reads this module's helpers through `bind`, never by
# importing it. Its public names are re-exported here, so `aea_model.time_disposition`, `core.trust_zone_crossings`
# (aea_audit.py, aea_decision.py), `core.business_case` (aea_gates.py), `render`, `publish` and the CLI work as before.
aea_portfolio = load_portfolio_module()
aea_portfolio.bind(globals())
from aea_portfolio import (  # noqa: E402  (re-exports)
    GAP_MATRIX_TYPES, GAP_MATRIX_MAX, TIME_DISPOSITIONS, TIME_OVERRIDE_KEY, TIME_OVERRIDE_WORDS, LIFECYCLE_KEYS,
    RETIRING_WORDS, SUCCEEDS_LABELS, SUCCEEDED_BY_LABELS, TIME_RULES, TRUST_ZONE_KEYS, CROSSING_TYPES, ENCRYPTION_KEYS,
    REVIEW_KEYS, CLASSIFICATION_KEYS, YES_WORDS, NO_WORDS, SENSITIVE_WORDS, CROSSING_RISKS, INFRA_TYPES, is_application,
    stated_value, retiring_signal, application_successors, number_or_none, time_disposition, time_counts, own_zone,
    element_zones, word_state, first_attribute, sensitivity, trust_zone_crossings, has_applications,
    time_rules_markdown, render_portfolio_time, trust_zone_markdown, MOTIVATION_RANK, TRACE_ROWS, TRACE_LINKS,
    TRACE_STATUSES, has_traceability, traceability, render_traceability, READY_WORDS, AT_RISK_WORDS, NOT_READY_WORDS,
    AMOUNT, AMOUNT_SCALE, amount_value, money, readiness_class, manifest_entries, initiative_cases, enterprise_case,
    has_business_case, business_case, case_text, render_business_case,
)


# ---------------------------------------------------------------- ARB gate readiness (aea_gates.py)

GATES_SCRIPT = Path(__file__).resolve().parent / "aea_gates.py"  # v2.5 ARB gate readiness, gate-check and dispensations


def load_gates_module():
    """aea_gates.py beside this script, loaded once under the name `aea_gates` (it never imports this module)."""
    if "aea_gates" in sys.modules and getattr(sys.modules["aea_gates"], "__file__", None) == str(GATES_SCRIPT):
        return sys.modules["aea_gates"]
    spec = importlib.util.spec_from_file_location("aea_gates", GATES_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The TOGAF® ADM governance gate checklists, the gate-check command and first-class dispensations live in aea_gates.py
# beside this script; it reads this module's helpers through `bind`, never by importing it. Its public names are
# re-exported here, so `aea_model.gate_readiness`, `core.is_dispensation` (aea_adr.py) and the CLI work as before.
aea_gates = load_gates_module()
aea_gates.bind(globals())
from aea_gates import (  # noqa: E402  (re-exports)
    GATES, GATE_IDS, GATE_STATUSES, GOVERNANCE_SOURCES, RECORD_INACTIVE, RECORD_EXPIRY_KEYS, RECORD_STATUS_KEYS,
    NON_COMPLIANT, UNDECIDED, DISPENSATION_FIELDS, DISPENSATION_APPROVER_KEYS, DISPENSATION_UNRATIFIED,
    DISPENSATION_CLOSED, DISPENSATION_REF,
    governance_section, record_words, record_expiry, record_active, is_dispensation, dispensation_fields,
    check_dispensations, dispensation_in_force, gate_item, id_list, every, worst, gate_reached, current_gate, gate_check_phase,
    decisions_item, collision_item, sequence_item, rule_check_item, gate_a_items, gate_bcd_items, gate_ef_items,
    evidence_item, s2e_item, change_request_status, change_request_undecided, gate_gh_items, gate_readiness,
    gate_report_markdown, run_gate_check,
)


# ---------------------------------------------------------------- impact

# The single-element (v1.4) and multi-hop typed-graph (v2.3) impact analyses live in aea_impact.py beside this script; it
# reads this module's helpers through `bind`, never by importing it. Its public names are re-exported here.
aea_impact = load_impact_module()
aea_impact.bind(globals())
from aea_impact import (  # noqa: E402  (re-exports)
    DEFAULT_MAX_DEPTH, EVIDENCE_STATUSES, IMPACT_CATEGORIES, IMPACT_CLASSIFICATIONS, IMPACT_DIRECTION_SEMANTICS,
    IMPACT_DIRECTIONS, IMPACT_FORMATS, IMPACT_PROVIDER_END, IMPACT_TERMINAL_TYPES, STRONG_RELATIONSHIPS, WEAK_RELATIONSHIPS,
    analyze_impact, data_classification, dependency_ends, element_property, evidence_status_of, format_impact_markdown,
    impact_analysis, impact_category, impact_graph, impact_markdown, impact_path_text, impact_text, impact_walk, is_pii,
    trust_zone,
)

IMPACT_HELP_DESCRIPTION = """What a change to one or more elements touches. Both forms follow one dependency direction
rule (v2.6), not the arrow as written: a change to a provider reaches its dependents. Serving, realization,
assignment, triggering, flow, influence and association run source -> target; access, composition, aggregation and
specialization run target -> source (the accessor, the whole and the specialized element depend on the data, the
part and the general element). Downstream is what depends on the target; upstream is what the target depends on.

  impact <id>                 the single-element form (v1.4): upstream and downstream as two separate walks, to
                              --depth steps (default: no limit), not walking on through actors, roles, stakeholders
                              and Plateaus, summarized by operating model category; --format json|text|md.

  impact --target <id[,id]>   the multi-hop typed-graph form (v2.3): --direction downstream or upstream, or both
                              (default), where each hop may go either way, to --max-depth hops (default 3). Sorts what
                              it reaches into direct, indirect, potential and unknown impact; each row also carries an
                              evidence summary (evidence_status, evidence_flags; stale is judged as of --as-of,
                              default today) that never changes its bucket. With trust zone crossings, data lineage and
                              PII exposure, and the processes and ADRs that reference it; --format json|md. The JSON
                              states `direction_semantics: dependency`.

So for `app -access-> data`, both `impact app` and `impact --target app --direction upstream` list data UPSTREAM
(the app depends on it), and `--direction downstream` from data lists the app."""
IMPACT_HELP_EPILOG = """exit codes:
  0  the analysis ran. With --target, at least one target is in the model; ids it does not hold are listed in
     `unknown_targets` and in the unknown bucket
  1  the model has schema errors; fix them first
  2  bad arguments, an unknown element id (single-element form), or no --target id in the model (or in the
     --initiative scope); the error suggests near matches

examples:
  impact app-kyc --repository architecture --depth 2 --format md
  impact --repository architecture --target app-kyc,data-customer --direction downstream --max-depth 2
  impact --repository architecture --target app-kyc --format md --out views/impact-app-kyc.md
  impact --repository architecture --target app-kyc --as-of 2026-12-31"""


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
    as_of = getattr(args, "as_of", None)
    if targets and args.depth is not None:
        raise InputError("--depth is for the single-element form; with --target use --max-depth")
    if not targets and (max_depth is not None or direction is not None):
        raise InputError("--max-depth and --direction go with --target; the single-element form uses --depth and walks both ways")
    if not targets and as_of is not None:
        raise InputError("--as-of goes with --target; the single-element form reports no evidence staleness")
    if as_of is not None and aea_evidence.parse_iso_date(as_of) is None:
        raise InputError(f"--as-of must be a YYYY-MM-DD date, not {as_of!r}")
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
        analysis = analyze_impact(model, targets, max_depth, direction, pack=pack, today=as_of)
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
    ASSESSMENT_REASONS, ASSESSMENT_STATUSES, DECISION_FORMATS, DECISION_SIGNALS, DEFAULT_HORIZON_DAYS, REVIEW_ROUTES, RISK_TIERS,
    TIER_FLOORS, TIER_THRESHOLDS, assess_completeness, decision_signals, format_decision_markdown, governance_view, score_risk, sunset_flags, synthesize_decision, time_flags, validate_decision_fields,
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
                                    "tier": result["risk"]["tier"], "route": result["risk"]["route"], "counts": result["impact"]["counts"],
                                    "assessment": result["assessment"]["status"]})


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


def run_rules_command(args) -> int:
    """`rules`: the rule pack list (aea_rulepack.run_rules), or with RULE_ID (v3.1.5) one preflight rule explained by aea_preflight."""
    if args.rule_id is None and not args.explain:
        return run_rules(args)
    result = aea_preflight.explain_rule(args.rule_id) if args.rule_id is not None else {
        "ok": False, "error": "--explain needs a rule id, e.g. `rules PF-22 --explain`", "valid_rules": list(aea_preflight.RULE_IDS)}
    if not result["ok"]:
        print(json.dumps(result), file=sys.stderr)
        return 2
    write_or_print(json.dumps(result, indent=2) + "\n" if args.format == "json" else aea_preflight.format_rule_explanation_markdown(result), None, {})
    return 0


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
        assessment = result["assessment"]
        run_properties = {"aea": {"assessment": {"status": assessment["status"], "provisional": assessment["provisional"],
                                                 "reasons": [r["code"] for r in assessment["reasons"] if r["effect"] != "advisory"]}}}
        text = json.dumps(findings_to_sarif(result["findings"], tool_version=module_version(), repo_root=None,
                                            run_properties=run_properties), indent=2) + "\n"
    else:
        text = json.dumps(result, indent=2, default=str) + "\n" if args.format == "json" else format_preflight_markdown(result)
    write_or_print(text, args.out, {"ok": True, "verdict": result["verdict"], "strict": result["strict"], "format": args.format,
                                    "out": args.out, "counts": result["counts"], "tier": result["risk"]["tier"],
                                    "assessment": result["assessment"]["status"]})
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
    if aea_dispensations.baselines(model):
        result["baselines"] = aea_dispensations.baselines(model)
    if aea_dispensations.summary(model, findings):
        result["dispensations"] = aea_dispensations.summary(model, findings)
        result["check"]["dispensed"] = len(aea_dispensations.dispensed_findings(findings))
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
    fingerprint = model_fingerprint(model)  # the whole model's version, before any tailoring cut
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
                                   target=target, model_fingerprint=fingerprint)
    except publisher.PublishError as exc:
        raise InputError(str(exc)) from exc
    except OSError as exc:
        raise InputError(f"cannot write the handoff in {out}: {exc}") from exc
    result.update(scoped)
    print(json.dumps(result, indent=2))
    return 0


# ---------------------------------------------------------------- snapshot, promote and diff (aea_lifecycle.py)

LIFECYCLE_SCRIPT = Path(__file__).resolve().parent / "aea_lifecycle.py"  # v2.5 snapshot, promotion helpers and diff


def load_lifecycle_module():
    """aea_lifecycle.py beside this script, loaded once under the name `aea_lifecycle` (it never imports this module)."""
    if "aea_lifecycle" in sys.modules and getattr(sys.modules["aea_lifecycle"], "__file__", None) == str(LIFECYCLE_SCRIPT):
        return sys.modules["aea_lifecycle"]
    spec = importlib.util.spec_from_file_location("aea_lifecycle", LIFECYCLE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# `snapshot`, the target-to-baseline promotion helpers and `diff` live in aea_lifecycle.py beside this script; it reads
# this module's helpers through `bind`, never by importing it. Its public names are re-exported here, so
# `aea_model.state_of`, `core.state_of` (aea_ci.py), `core.dump_yaml` and `core.model_from_files` (aea_ingest.py),
# `publish` and the CLI work as before. `run_promote` stays below and calls `plan_promotion` through this module's
# globals, so a test may patch `aea_model.plan_promotion`.
aea_lifecycle = load_lifecycle_module()
aea_lifecycle.bind(globals())
from aea_lifecycle import (  # noqa: E402  (re-exports)
    CHANGE_GAPS, PROMOTE_HISTORY, DIFF_FORMATS, DIFF_SECTIONS, OUTSIDE_SECTIONS,
    element_digest, model_state, scoped_state, change_ref_of, with_change_ref, state_of, relationship_key,
    relationship_text, run_snapshot, model_from_files, change_plateau, promotion_scope, plan_promotion, PromoteDumper,
    dump_yaml, promotion_markdown, change_attribution, diff_counts, diff_item_text, diff_text, diff_markdown, state_changes,
    run_diff,
)


# ---------------------------------------------------------------- promote (target becomes the new baseline)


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


# ---------------------------------------------------------------- trace (Phase A), init and the routing rule (aea_bootstrap.py)

BOOTSTRAP_SCRIPT = Path(__file__).resolve().parent / "aea_bootstrap.py"  # v2.5 Phase A trace, init scaffolding and the routing rule


def load_bootstrap_module():
    """aea_bootstrap.py beside this script, loaded once under the name `aea_bootstrap` (it never imports this module)."""
    if "aea_bootstrap" in sys.modules and getattr(sys.modules["aea_bootstrap"], "__file__", None) == str(BOOTSTRAP_SCRIPT):
        return sys.modules["aea_bootstrap"]
    spec = importlib.util.spec_from_file_location("aea_bootstrap", BOOTSTRAP_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The Phase A trace, the init scaffolding and the architecture-first routing rule live in aea_bootstrap.py beside this
# script; it reads this module's helpers through `bind`, never by importing it. Its public names are re-exported here,
# so `aea_model.run_trace`, `core.layer_file` (aea_xml.py) and the CLI work as before.
aea_bootstrap = load_bootstrap_module()
aea_bootstrap.bind(globals())
from aea_bootstrap import (  # noqa: E402  (re-exports)
    LABEL, VISION_SOURCE, VISION_SECTIONS, OPTIONAL_SECTIONS, SECTION_TYPES, PHASE_A_TYPES, BOLD_LABEL, ANY_LABEL,
    SOURCE_LABEL, TOP_ITEM, ROUTING_START, ROUTING_END, ROUTING_FILES,
    vision_section, label_prefix_fits, vision_items, run_trace, layer_file, run_init, routing_rule, install_routing_rule,
)


# ---------------------------------------------------------------- rules, schema and rule pack migration (aea_rulepack.py)

RULEPACK_SCRIPT = Path(__file__).resolve().parent / "aea_rulepack.py"  # v2.5 rules, schema, migrate-rules and --extract-custom


def load_rulepack_module():
    """aea_rulepack.py beside this script, loaded once under the name `aea_rulepack` (it never imports this module)."""
    if "aea_rulepack" in sys.modules and getattr(sys.modules["aea_rulepack"], "__file__", None) == str(RULEPACK_SCRIPT):
        return sys.modules["aea_rulepack"]
    spec = importlib.util.spec_from_file_location("aea_rulepack", RULEPACK_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The rule pack commands, legacy rule pack migration and house-rule extraction live in aea_rulepack.py beside this script;
# it reads this module's helpers through `bind`, never by importing it. Its public names are re-exported here, so
# `aea_model.merge_rule_overlay`, `RulePack` (through `parse_entity_aliases`) and the CLI work as before.
aea_rulepack = load_rulepack_module()
aea_rulepack.bind(globals())
from aea_rulepack import (  # noqa: E402  (re-exports)
    MIGRATION_CONFIG, RULE_PACK_LINE, ENTITY_ALIASES_KEY, ENTRY_ALIAS_KEYS, LEGACY_ALIAS_SECTIONS, RULE_SERIES, RULE_BOOKKEEPING,
    run_rules, resolve_reference, migrate_file, run_migrate_rules, parse_entity_aliases, legacy_pack_sources, raw_rule_entries,
    rule_body, is_house_rule, entry_aliases, legacy_aliases, current_schema_rule, extract_custom_rules, merge_rule_overlay, run_schema,
)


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
        run_properties = aea_dispensations.sarif_run_properties(model, result["findings"])
        text = json.dumps(findings_to_sarif(result["findings"], tool_version=module_version(), repo_root=None, run_properties=run_properties),
                          indent=2) + "\n"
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


def run_sync(args) -> int:
    """`sync`: fetch the pinned git `includes:` baselines into <repository>/.aea-cache/includes/ (aea_includes.py), the
    only command that runs git. Exit 0, 1 on an error finding, 2 (InputError) on a missing repository folder."""
    repository = Path(args.repository)
    if not repository.is_dir():
        raise InputError(f"no repository folder at {repository}")
    manifest = load_yaml(repository / MANIFEST_FILE) if (repository / MANIFEST_FILE).is_file() else None
    result = aea_includes.sync_repository(repository, manifest)
    write_or_print(aea_includes.format_sync_markdown(result) if args.format == "md" else json.dumps(result, indent=2) + "\n", None, {})
    return 0 if result["ok"] else 1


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
    """The aea module version bmod.toml states (the SARIF tool version); 3.1.5 when bmod.toml is not beside the scripts."""
    try:
        return tomllib.loads((Path(__file__).resolve().parent.parent / "bmod.toml").read_text(encoding="utf-8"))["bmod"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "3.1.5"


# ---------------------------------------------------------------- role-targeted handoffs (aea_handoffs.py)

HANDOFFS_SCRIPT = Path(__file__).resolve().parent / "aea_handoffs.py"  # v2.5 role-targeted handoffs and Phase H change requests


def load_handoffs_module():
    """aea_handoffs.py beside this script, loaded once under the name `aea_handoffs` (it never imports this module)."""
    if "aea_handoffs" in sys.modules and getattr(sys.modules["aea_handoffs"], "__file__", None) == str(HANDOFFS_SCRIPT):
        return sys.modules["aea_handoffs"]
    spec = importlib.util.spec_from_file_location("aea_handoffs", HANDOFFS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The role-targeted handoffs (the EA guardrails pack), the Phase H change requests and the return receipt template live
# in aea_handoffs.py beside this script; it reads this module's helpers through `bind`, never by importing it. Its public
# names are re-exported here, so `aea_model.change_requests`, `core.governance_kind` (aea_gates.py), aea_publish.py and
# the CLI work as before.
aea_handoffs = load_handoffs_module()
aea_handoffs.bind(globals())
from aea_handoffs import (  # noqa: E402  (re-exports)
    HANDOFF_TARGETS, GUARDRAILS_FILE, TARGET_AGENTS, DRIVER_TYPES, OUTCOME_TYPES, CHANGE_REQUEST_CLOSED,
    CHANGE_REQUEST_LABEL, CHANGE_REQUEST_STATUS_KEYS, CHANGE_REQUEST_LINKS, CHANGE_REQUEST_FIELDS,
    CHANGE_REQUEST_CITATION, CHANGE_REQUEST_DECIDED, RETURN_RECEIPT_ORIGIN, RETURN_RECEIPT_STEPS,
    governance_kind, change_request_ref, is_change_request, change_request_key, change_request_index,
    question_change_request, change_request_questions, change_requests, change_request_qa, change_request_rows,
    render_change_requests, ordered_by_name, ids_of_types, guardrails, return_receipt_template, return_receipt_markdown,
    guardrails_markdown, guardrails_path, run_guardrails,
)


# ---------------------------------------------------------------- inbound intake: ingest (aea_ingest.py)


class IntakeError(InputError):
    """An intake source that fails validation; every problem is listed, and nothing is written (exit 2)."""

    def __init__(self, source: str, problems: list[str]):
        super().__init__(f"{source}: {len(problems)} problem{'s' if len(problems) != 1 else ''} in the intake source; nothing was written")
        self.problems = problems


CONTRADICTIONS_SCRIPT = Path(__file__).resolve().parent / "aea_contradictions.py"  # v2.7 evidence-aware intake contradictions


def load_contradictions_module():
    """aea_contradictions.py beside this script, loaded once under the name `aea_contradictions` (pure: it imports nothing of ours)."""
    if "aea_contradictions" in sys.modules and getattr(sys.modules["aea_contradictions"], "__file__", None) == str(CONTRADICTIONS_SCRIPT):
        return sys.modules["aea_contradictions"]
    spec = importlib.util.spec_from_file_location("aea_contradictions", CONTRADICTIONS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The v2.7.0 contradiction detection `ingest` uses (high-signal element facts, relationship basis/access/evidence) lives in
# aea_contradictions.py beside this script. It is pure (no `bind`); aea_ingest.py reads it through `core`. Its public
# names are re-exported here.
aea_contradictions = load_contradictions_module()
from aea_contradictions import (  # noqa: E402  (re-exports)
    HIGH_SIGNAL_ELEMENT_FIELDS, RELATIONSHIP_COMPARED_FIELDS, INTAKE_EVIDENCE_KEYS, INTAKE_RELATIONSHIP_EVIDENCE_KEYS, INTAKE_PROVENANCE_KEYS, CONTRADICTION_KINDS,
    provenance_problems, provenance_of, detect_element_contradictions, detect_relationship_contradictions, contradiction_key,
    sort_contradictions, contradiction_subject, summarize_contradictions, contradictions_markdown,
)
INGEST_SCRIPT = Path(__file__).resolve().parent / "aea_ingest.py"  # v2.5 discovery intake and the intake helpers it shares


def load_ingest_module():
    """aea_ingest.py beside this script, loaded once under the name `aea_ingest` (it never imports this module)."""
    if "aea_ingest" in sys.modules and getattr(sys.modules["aea_ingest"], "__file__", None) == str(INGEST_SCRIPT):
        return sys.modules["aea_ingest"]
    spec = importlib.util.spec_from_file_location("aea_ingest", INGEST_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The `ingest` discovery intake and the intake helpers `ingest-decision` and `import-archimate` share live in aea_ingest.py
# beside this script; it reads this module's helpers (IntakeError among them) through `bind`, never by importing it. Its
# public names are re-exported here, so `aea_model.run_ingest`, `core.apply_intake` (aea_xml.py) and the CLI work as before.
aea_ingest = load_ingest_module()
aea_ingest.bind(globals())
from aea_ingest import (  # noqa: E402  (re-exports)
    INTAKE_TOP_KEYS, INTAKE_ELEMENT_KEYS, INTAKE_RELATIONSHIP_KEYS, INTAKE_QUESTION_KEYS, INTAKE_CSV_COLUMNS,
    INTAKE_RECORDS, INTAKE_HISTORY, TYPE_PREFIXES,
    slug, derived_id, read_intake, csv_cell, csv_intake, model_index, layer_data, relationship_signature,
    existing_relationships, where, merge_fields, Resolver, plan_ingest, require_clean_model, yaml_preview,
    archive_model, apply_intake, run_ingest,
    # v2.6.0 brownfield reconciliation: entity-alias types, element `aliases`, identity matching and ambiguity
    CSV_ALIAS_SEPARATOR, IDENTITY_AMBIGUITY_KINDS, ALIAS_CONFLICT_RULE, ident_key, norm_type, type_resolver, alias_list,
    alias_problems, IdentityIndex, identity_index, merge_aliases, alias_conflicts,
)


# ---------------------------------------------------------------- inbound intake: ingest-decision (aea_receipts.py)

RECEIPTS_SCRIPT = Path(__file__).resolve().parent / "aea_receipts.py"  # v2.5 return receipts (ingest-decision)


def load_receipts_module():
    """aea_receipts.py beside this script, loaded once under the name `aea_receipts` (it never imports this module)."""
    if "aea_receipts" in sys.modules and getattr(sys.modules["aea_receipts"], "__file__", None) == str(RECEIPTS_SCRIPT):
        return sys.modules["aea_receipts"]
    spec = importlib.util.spec_from_file_location("aea_receipts", RECEIPTS_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The `ingest-decision` return receipts (decisions, waivers, change requests, work package status and closed questions) live
# in aea_receipts.py beside this script; it reads this module's helpers (IntakeError and the aea_ingest.py intake helpers
# among them) through `bind`, never by importing it. Its public names are re-exported here, so
# `aea_model.run_ingest_decision`, `core.DECISION_ORIGINS` (aea_handoffs.py), `core.CHANGE_REQUEST_STATUSES` (aea_gates.py)
# and the CLI work as before.
aea_receipts = load_receipts_module()
aea_receipts.bind(globals())
from aea_receipts import (  # noqa: E402  (re-exports)
    DECISION_ORIGINS, DECISION_TOP_KEYS, DECISION_SECTIONS, DECISION_KEYS, WAIVER_KEYS, WP_STATUS_KEYS, QUESTION_CLOSE_KEYS,
    CHANGE_REQUEST_KEYS, CHANGE_REQUEST_KINDS, CHANGE_REQUEST_KIND_ALIASES, CHANGE_REQUEST_STATUSES, CHANGE_REQUEST_UNDECIDED,
    CHANGE_REQUEST_TRANSITIONS, DECISION_KINDS, DECISION_STATUSES, WAIVER_STATUSES, WORK_PACKAGE_STATUSES,
    iso_date, status_word, record_label, adr_records, ADR_RECORD_LAYER, plan_decisions, run_ingest_decision,
    receipt_fingerprint, stale_receipt_check,
)


# ---------------------------------------------------------------- audit

AUDIT_SCRIPT = Path(__file__).resolve().parent / "aea_audit.py"  # v2.5 drift audit between the model and a codebase workspace


def load_audit_module():
    """aea_audit.py beside this script, loaded once under the name `aea_audit` (it never imports this module)."""
    if "aea_audit" in sys.modules and getattr(sys.modules["aea_audit"], "__file__", None) == str(AUDIT_SCRIPT):
        return sys.modules["aea_audit"]
    spec = importlib.util.spec_from_file_location("aea_audit", AUDIT_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The codebase drift audit lives in aea_audit.py beside this script; it reads this module's helpers through `bind`, never
# by importing it. Its public names are re-exported here, so `aea_model.audit` and the CLI work as before.
aea_audit = load_audit_module()
aea_audit.bind(globals())
from aea_audit import (  # noqa: E402  (re-exports)
    AUDIT_FORMATS, AUDIT_CATEGORIES, AUDIT_SKIP_DIRS, AUDIT_MAX_BYTES, SERVICE_MANIFESTS, COMPOSE_FILE, SERVICE_ROOTS,
    CONTRACT_DIRS, IAC_DIRS, IAC_SUFFIXES, DATA_SUFFIXES, SERVICE_TYPES, SERVICE_SUFFIXES, ELEMENT_PREFIX,
    AUDIT_ALIAS_KEYS, AR_REF, ELEMENT_REF, ZONE_DECL, CONTRACT_SNIFF, PCI_WORDS, UNENCRYPTED, RESTRICTED_ZONE_WORDS,
    audit_key, service_keys, element_keys, attribute_strings, read_small, manifest_service_name, compose_services,
    scan_artifact, scan_workspace, restricted_zone, audit_finding, audit, audit_markdown, audit_text, run_audit,
    SARIF_LEVELS, SARIF_CATEGORIES, SARIF_PATH_KEYS, load_sarif, sarif_results, sarif_findings,
)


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
    rules.add_argument("rule_id", nargs="?", metavar="RULE_ID", help="a preflight rule id such as PF-22 (case-insensitive): explain that rule instead of listing the pack")
    rules.add_argument("--explain", action="store_true", help="with RULE_ID: what the rule checks, its severities and how to clear it")
    rules.add_argument("--format", default="md", choices=("md", "json"), help="for --explain: md (the default) or json")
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
    ingest.add_argument("--strict-contradictions", action="store_true", help="v2.7: refuse the intake (exit 1, nothing written) when the source contradicts the model "
                        "on a high-signal fact (owner, lifecycle, trust_zone, criticality, data_classification, pii, sunset_date, time_quadrant; relationship basis, access, evidence)")
    ingest.add_argument("--changeset-out", metavar="path.md", help="Stage 2.3: also write a reviewable Markdown change-set (fingerprints, counts, contradictions, "
                        "warnings, provenance, YAML diff) to this file; works with --dry-run")
    archimate_import = sub.add_parser("import-archimate", help="merge an Open Group ArchiMate® Model Exchange File (3.0, 3.1 or 3.2) into model/*.yaml, checked against the rule pack")
    archimate_import.add_argument("source", metavar="path.xml", help="the exchange file, such as one `export --format archimate-xml` or Archi wrote")
    archimate_import.add_argument("--repository", required=True)
    archimate_import.add_argument("--rule-pack")
    archimate_import.add_argument("--dry-run", action="store_true", help="preview the additions and updates with a YAML diff and the post-merge check; write nothing")
    archimate_import.add_argument("--changeset-out", metavar="path.md", help="v3.1.3: also write a reviewable Markdown change-set (fingerprints, counts, "
                                  "warnings, YAML diff) to this file; works with --dry-run")
    decision = sub.add_parser("ingest-decision", help="import a return receipt (ADRs, building block selections, waivers, change requests, work package status, closed questions) from Winston, Sofia or the review board")
    decision.add_argument("--repository", required=True)
    decision.add_argument("--rule-pack")
    decision.add_argument("--source", required=True, help="JSON or YAML receipt: {from: sa | po | arb, by?, date?, work_package?, decisions, waivers, change_requests, work_packages, questions_closed}")
    decision.add_argument("--dry-run", action="store_true", help="preview the records and status changes with a YAML diff, the post-merge check and gate readiness; write nothing")
    decision.add_argument("--allow-stale", action="store_true", help="apply a receipt whose base_model_fingerprint names an older model version, "
                          "with a warning; only after checking its decisions still hold against the current model")
    decision.add_argument("--changeset-out", metavar="path.md", help="v3.1.3: also write a reviewable Markdown change-set (fingerprints, counts, "
                          "receipt changes, warnings, YAML diff) to this file; works with --dry-run")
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
    impact.add_argument("--target", help="one or more element ids, comma separated: the multi-hop typed-graph form (v2.3; the shared "
                                         "dependency direction rule, see above)")
    impact.add_argument("--max-depth", type=int, help="with --target: follow at most this many hops (default 3)")
    impact.add_argument("--direction", choices=list(IMPACT_DIRECTIONS),
                        help="with --target only: downstream gives what depends on the targets, upstream what they depend on, "
                             "both (default) either way at each hop; the same dependency direction as the single-element form")
    impact.add_argument("--as-of", help="with --target only: the date (YYYY-MM-DD) evidence staleness is judged on (default: today); "
                                        "the same date gives the same output")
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
    audit.add_argument("--sarif", action="append", default=None, metavar="FILE", help="a SARIF 2.1.0 file (Semgrep, CodeQL...) whose results are mapped to model elements and trust zones; repeatable")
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
    sync = sub.add_parser("sync", help="fetch the pinned git `includes:` baselines into <repository>/.aea-cache/includes/ so check, preflight and pr-check stay offline")
    sync.add_argument("--repository", required=True)
    sync.add_argument("--format", default="json", choices=["json", "md"], help="json (the default) or md")
    args = parser.parse_args(argv)
    if args.command == "handoff" and args.target not in ("ba", "pm") and not (args.work_package or args.all or args.list):
        handoff.error("one of the arguments --work-package --all --list is required (or --target ba or --target pm)")
    commands = {"init": run_init, "check": run_check, "render": run_render, "export": run_export, "rules": run_rules_command, "snapshot": run_snapshot, "diff": run_diff, "trace": run_trace, "schema": run_schema, "publish": run_publish, "handoff": run_handoff, "promote": run_promote, "gate-check": run_gate_check, "impact": run_impact, "audit": run_audit,
                "ingest": run_ingest, "import-archimate": run_import_archimate, "ingest-decision": run_ingest_decision, "migrate-rules": run_migrate_rules,
                "pr-check": run_pr_check, "query": run_query, "process": run_process, "tier": run_tier, "decision-pack": run_decision_pack,
                "preflight": run_preflight, "explore": run_explore, "sync": run_sync}
    try:
        return commands[args.command](args)
    except InputError as exc:
        print(json.dumps({"ok": False, "error": str(exc), **({"problems": exc.problems} if isinstance(exc, IntakeError) else {})}, indent=2 if isinstance(exc, IntakeError) else None), file=sys.stderr)
        return getattr(exc, "exit_code", 2)  # 2, but 1 for a refusal such as a stale ingest-decision receipt
    except Exception as exc:  # a model shape the checks above did not foresee; still a reason, not a traceback
        print(json.dumps({"ok": False, "error": f"unexpected {type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

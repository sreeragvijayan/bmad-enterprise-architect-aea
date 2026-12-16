# aea: Automated Enterprise Architecture for BMad

**aea** is an independent BMad module for structured enterprise architecture. It organizes architecture work into an Architecture Development Method (ADM)–style phased workflow backed by a single governed YAML model that exports to the ArchiMate® 3.2 Model Exchange File Format. Every phase writes into the same model, and a deterministic Python checker validates it against a transparent rule pack so architecture review boards and downstream phases can act on the model without having been in the room.

`aea` and its agent are universal and industry-agnostic. Nothing in the skills, rules, or checker assumes a specific sector: they work from whatever business context you bring, whether that is an executive memo, a strategy brief, or a transformation problem statement.

## Quickstarts & Walkthroughs

- [**Brownfield quickstart (5 minutes)**](docs/quickstart-brownfield.md): scaffold `architecture/`, ingest brownfield, PRD and service findings, then `check`, `audit`, `handoff --target sa|ba|pm`, close the loop with `ingest-decision --dry-run`, and render and publish.
- [**PilotEnterprise walkthrough**](docs/pilot-enterprise-walkthrough.md): a full omnichannel-retail model, covering multi-initiative governance, trust-zone, impact and audit checks, work-package handoffs and ARB gate readiness, all run on a scratch copy. PilotEnterprise is a separate reference repository, not shipped here.

## Release notes

- [v2.3.0: Impact Analysis & Data Sensitivity](docs/releases/v2.3.0.md)
- [v2.2.0: Discovery & Business Architecture](docs/releases/v2.2.0.md)
- Every version, from the first: [CHANGELOG.md](CHANGELOG.md)

## What's in it

| Member | What it does |
| --- | --- |
| **Vijay, Chief Enterprise Architect** (`aea-agent-chief-architect`) | Leads the phased workflow. He challenges a vague strategy before it is modeled, judges which phase comes next from the model rather than from impression, and gives an architecture review board readiness verdict. He hands solution design to BMad's System Architect one initiative at a time, with a context package from the model, in Party Mode when the scope boundary is contested. He also runs impact analysis on a proposed change (what it reaches, the trust zones it crosses and the personal data it touches), audits the model against the code beside it, and gives Mary and John the EA guardrails before they plan. |
| **Preliminary Phase: Architecture Principles** (`aea-preliminary`) | Coaches the enterprise's Architecture Principles through `bmad-facilitate`: each principle's statement, rationale and implications, precedence between them, and who grants dispensations. It records them as Principles in the Motivation layer (marking those that govern architecture work with `principle_scope: architecture`), each traced to a labeled item, and writes nothing else. Every initiative's vision inherits them. Optionally, it coaches an Architecture Review Board Charter (a document only) that applies them. |
| **Phase A: Architecture Vision** (`aea-phase-a-vision`) | Coaches the Architecture Vision and Statement of Architecture Work through `bmad-facilitate`. It turns stakeholders, drivers, goals, measurable objectives, principles, constraints, and in-scope capabilities into the model, each traced to a labeled vision item. |
| **Phase B: Business Architecture** (`aea-phase-b-biz-arch`) | Builds on Phase A's model with no reformatting. It covers the capability map, value streams and stages, capability ownership, motivation traceability, baseline-vs.-target gap analysis, and ArchiMate® Model Exchange XML export. |
| **Phase C: Information Systems Architecture** (`aea-phase-c-info-systems`) | Data and application architecture together, on Phase B's model. It coaches the Information Systems Architecture through `bmad-facilitate`, then models Data Entities, logical and physical applications, information system services, interfaces, data access, and application ownership in the Application layer, with an application gap analysis. API, schema, and database design go to BMad's System Architect. |
| **Phase D: Technology Architecture** (`aea-phase-d-tech-arch`) | The technology under Phase C's applications. It coaches the Technology Architecture through `bmad-facilitate`, then models technology services, system software, nodes, devices, technology functions, deployable artifacts, networks and paths in the Technology layer, and which technology services serve which applications, with a technology gap analysis. Sizing, configuration and product selection go to BMad's System Architect. |
| **Phases E and F: Migration Planning** (`aea-phase-ef-migration`) | Turns the gap analysis of Phases B to D into the architecture roadmap. It coaches the Migration Plan through `bmad-facilitate`, then models plateaus (baseline, transition and target architectures), gaps between them, work packages, deliverables and implementation events in the Implementation layer, with who carries out each work package and in what order. Schedules and budgets stay with the programme; each work package's design goes to BMad's System Architect. |
| **Phase G: Implementation Governance** (`aea-phase-g-governance`) | Coaches implementation governance through `bmad-facilitate` (template `aea-implementation-governance`) once a migration roadmap exists: architecture contracts for work packages, compliance assessments against transition/target architectures and principles, dispensations/waivers, and build-time change requests. |
| **Phase H: Architecture Change Management** (`aea-phase-h-change-mgmt`) | Coaches ongoing change management through `bmad-facilitate` (template `aea-change-management`): drift and value-realization monitoring, change-request triage, and recommendations on incremental evolution versus triggering a new ADM cycle. |

### Vijay's menu

| Code | Does |
| --- | --- |
| `PR` | Preliminary Phase architecture principles |
| `AV` | Phase A vision and statement of work |
| `BA` | Phase B business architecture |
| `DA` | Phase C information systems (data and application) architecture |
| `TA` | Phase D technology architecture |
| `MP` | Phases E and F migration plan and roadmap |
| `IG` | Phase G implementation governance: contracts, compliance, dispensations, build-time change requests |
| `CM` | Phase H architecture change management: drift, value realization, change triage, new ADM cycle |
| `GA` | Gap analysis with candidate roadmap components, for the latest phase reached |
| `RC` | Rule check for the latest phase reached |
| `RR` | Review board readiness: the rule check and the ARB gate checklists (`gate-check`) |
| `EX` | ArchiMate® Model Exchange XML export |
| `PK` | Publish the Word and PDF packs: Architecture Definition and Roadmap, Governance and Change Log, and the Executive Decision Brief (`--pack brief`) |
| `HO` | Hand one work package to Sofia, Winston and Amelia as a scoped context package, with the open change requests tied to it |
| `IA` | Impact analysis of a proposed change (`impact --target`): direct, indirect, potential and unknown impact, trust zone crossings, data lineage and PII exposure |
| `AU` | Drift audit of the model against the codebase beside it (`audit`): unmodeled services, contract and IaC drift, trust-zone violations, stale work packages |
| `GR` | EA Guardrails & Capability Context Pack for Mary and John (`handoff --target ba\|pm`), before a product brief or PRD |

Metamodel extensions are not built yet. Vijay states this explicitly and offers to record the request as an open question in the model.

## The rule pack

`skills/aea/bmod-aea/scripts/aea-rules.yaml` (rule pack 0.9.0) holds 167 independently authored modeling and governance rules (47 entity mappings `E`, 72 relationship rules `R` and 48 phase governance rules `G`):

* **103 modeling rules**, practitioner-verified for consistency with standard enterprise architecture conventions and ArchiMate® 3.2 exchange interoperability; the newest application-, technology- and implementation-layer rules were also verified by a local Archi import and validator run (`verified_via: [practitioner-review, archi-import]`);
* **64 house rules**, project-specific method policies adopted and signed off explicitly;
* **0 unverified rules**.

Every rule has a permanent ID (`E`, `R`, or `G`), a verification status, a one-sentence `rationale` written for this project, how it was verified (`verified_via`), and a record of who verified it and when. The pack is original work: it carries no specification text and no specification section references.

The pack covers three areas:

* **Entity mapping:** maps enterprise architecture concepts to ArchiMate®-compatible element types and layers (for example, an Organization Unit maps to a Business Actor, and a Data Entity maps to a Data Object).
* **Allowed relationships:** constrains valid links between elements (for example, a Capability realizing an Outcome or serving a Value Stream Stage, or an Application Component accessing a Data Object, or an Artifact realizing the application it deploys, or a Work Package realizing a Deliverable).
* **Per-phase rules:** enforces governance gates (for example, every objective is measured or names who owns setting the measure, every goal answers a driver, every capability and application has one owner, every Data Entity holds business information and is used by an application, every node hosts something and every application is served by a technology service, every work package delivers something and has an owner, every new or enhanced element is on the roadmap, every governance and change record is traced and every open question owned, and Phases B and C exclude detailed process flow).

To tailor the rules, copy the file and point `modules.aea.rule_pack` at your copy. `aea_model.py rules --status unverified` lists any rule you add that has not yet been reviewed and signed off.

A `rule_pack` still naming `togaf-archimate-rules.yaml`, the pack's name before v0.2, does not stop any command: `aea-rules.yaml` beside it, or else the bundled one, is used, and the result carries a `legacy-rule-pack` entry under `warnings` (`requested`, `used`, `reason`, `action`). Fix the config once with:

```bash
uv run _bmad/aea/scripts/aea_model.py migrate-rules --workspace . --dry-run   # then again without --dry-run
```

## `aea_model.py`

The model is stored as plain YAML—one file per architecture layer—under your architecture repository. One deterministic command-line entry point, `aea_model.py`, operates on it. It ships to `_bmad/aea/scripts/` with the modules it loads from beside itself, the rule pack (`aea-rules.yaml`) and the model schema (`model-schema.yaml`):

| Module | What it holds |
| --- | --- |
| `aea_model.py` | The CLI and the core: loading, schema and rule-pack checks, phase completeness, views, `diff`, `audit`, `ingest`, `promote`, `gate-check`. Every other module is called from here, and their public names are re-exported. |
| `aea_impact.py` | Impact analysis (v2.3): the single-element `impact <element-id>` walk and the multi-hop typed-graph `impact --target`, with trust zone crossings, data lineage and PII exposure. |
| `aea_xml.py` | ArchiMate® Model Exchange File Format: `export --format archimate-xml` and `import-archimate`. |
| `aea_diagrams.py` | The Mermaid and self-contained SVG diagrams `render` writes to `views/diagrams/`. |
| `aea_publish.py` | The Word and PDF packs (`publish`) and work-package and guardrails handoffs (`handoff`). |
| `aea_adr.py` | `ADR<n>` decision records (v2.1): status moves, principle conflicts, review triggers on material change. |
| `aea_evidence.py` | Evidence and provenance fields (v2.1): `evidence-stale`, `evidence-accountability`, `evidence-contradiction`. |
| `aea_ci.py` | The CI and agent context layer (v2.1): `pr-check` (JSON, SARIF 2.1.0, text) and `query --touches`. |
| `aea_process.py` | The lightweight L1–L5 business process architecture (v2.2): `process` and the `process-*` findings. |
| `aea_tier.py` | Adaptive engagement tiers (v2.2): `tier` and its discovery profiles. |

The commands:

| Command | Does |
| --- | --- |
| `init [--layers <a,b>] [--with-routing-rule [auto\|claude\|agents\|both]] [--workspace <dir>]` | Scaffolds an empty architecture repository: one check-clean `model/<layer>.yaml` per rule-pack layer (or only the comma-separated `--layers`), plus `views/` and `docs/`. Never overwrites a file. `--with-routing-rule` also appends the Architecture-First Routing Rule block (below) to the workspace's `CLAUDE.md` and `AGENTS.md`. |
| `check --phase preliminary\|a\|b\|c\|d\|ef\|g\|h` | Runs schema, relationship, and phase completeness checks, and lists the warnings earlier phases' checks still raise (such as an owner pending) apart from the phase's own, and warns when two or more active initiatives change the same capability, application, technology node or baseline element (`initiative-collision`) or when a Work Package that triggers, flows to or feeds a Deliverable to another lands on a later Plateau than it (`plateau-sequence`). It reads a `flow` relationship's typed `message_key`, `contract_id` and `latency_budget` attributes (aliases `message_type`/`message`/`topic`, `contract`, `latency_budget_ms`/`hop_latency_ms`/`hop_latency`) and its hop `latency_ms`, as milliseconds or text such as `250ms`, and warns on a non-positive latency (`flow-latency`), an `ar-` contract the model does not hold (`flow-contract`), and a chain of flows whose summed `latency_ms` exceeds the budget its parent element or first flow states (`flow-hop-budget`, naming the path; cycles are walked once per path). It warns on a `DSn` dispensation past its `expires` date (`dispensation-expired`) or live but unratified, pending ratification or naming no `granted_by` (`dispensation-unratified`). `--report` writes Markdown. |
| `trace --vision <doc>` | Lines up every labeled vision item and open decision with the model. |
| `render` | Writes the capability map, value streams, ownership, motivation trace, and gap analysis views, and for Phase C the application portfolio, services, application-to-business, application-to-data, and data trace views, and for Phase D the technology portfolio, technology-to-application, and deployment views, and for Phases E and F the roadmap, gaps and work-package views, plus a principles catalog once the model holds a Principle, and an attributes view of every element and relationship `attributes` value. It also draws the diagrams each phase's model supports (motivation line of sight and scope for the Preliminary Phase and Phase A, a capability heat map and value stream flow for Phase B, application integration flow for Phase C, deployment and trust zones for Phase D, an operating model transition once any element carries a `gap`, transition plateaus and a migration roadmap for Phases E and F, governance and drift for Phases G and H) as Mermaid (`.mmd`) and self-contained SVG files in `views/diagrams/`, with `views/diagrams.md` and `views/diagrams.html` to browse them. `--no-diagrams` skips them. Once any element carries a `gap`, it also writes `operating-model.md`, the baseline against the target operating model across nine dimensions, read from the model alone: capabilities and maturity uplift, value streams and business services, processes and functions, channels (business and application interfaces, plus elements carrying an optional `channel` or `channels` tag) and locations and trust zones, then the enablers: organization and people, technology, applications and platforms, data, and governance. A dimension the model holds nothing for is listed as not modelled yet. The view opens with the operating model transition diagram, a four-tier operational interaction model: channels and touchpoints, value streams and core processes, business capabilities, and enablers (platforms, core applications and shared data), joined by directed edges read from the model's serving, triggering, flow, realization, access and association relationships (a two-step path through an element no tier draws collapses into one edge, named "via" it), with NEW and ENHANCED elements highlighted and RETIRING ones dashed. A whole-repository picture keeps six cards a tier, rolling sub-capabilities and value stream stages up first and keeping elements with a roadmap delta or cross-tier links; an `--initiative` scope is drawn in full. The view adds an End-to-end interaction matrix (channel, process, capability and enabler per Tier 2 element, then every interaction) from the same graph; the executive pack and the Executive Decision Brief carry the diagram. Once the model holds a Driver, Goal, Requirement or Constraint it writes `traceability.md`, each one traced down the motivation line of sight to the architecture elements realizing it, the Gaps concerning those and the Work Packages and Plateaus that deliver them, with the requirements no work package or gap addresses listed apart. Once the model holds a Phase H change request it writes `change-requests.md`: open or active requests first, then implemented or rejected ones, each with its kind, status, drivers, work packages, applies-to elements and its linked open questions and recorded answers. Once `manifest.yaml` or an initiative carries a `business_case`, or a Work Package or Goal carries `cost_estimate`, `benefit_summary` or `readiness` (all optional), it writes `business-case.md`: strategic intent and outcomes, investment rolled up by Plateau and by initiative, benefits by goal, and readiness and risks. Once the model holds an application (or any element carries a trust zone), it writes `portfolio-time.md`: each application's TIME disposition (**T**olerate, **I**nvest, **M**igrate, **E**liminate), derived deterministically by seven documented rules from its `gap`, `baseline_maturity` and `target_maturity`, an optional `lifecycle` or `status`, and its relationships to other applications (a successor that `replaces` it, or a `new` or `enhanced` one realizing the same thing), with an optional `time_disposition` override; then the cross-trust-zone interface and data summary: every `flow`, `triggering`, `serving` or `access` relationship whose ends sit in different trust zones (stated `trust_zone` or `zone`, a linked Location, or carried from the node, artifact or technology service hosting an element), rated high, medium or low from the relationship's optional `encrypted` and `security_review` attributes, whether either end changes in the roadmap, and whether it touches sensitive data. None of these keys is required. |
| `export --format archimate-xml` | Writes ArchiMate® 3.2 Model Exchange File Format XML, which opens in Archi and other exchange-capable modeling tools. Element and relationship `attributes` become properties; `import-archimate` reads the file back. |
| `diff --since <snapshot> --phase [--format json\|text\|md] [--out <file>]` | Reports elements and relationships added, removed, renamed, retyped, or changed, plus open-question changes since a snapshot; with `--phase`, what that phase may not touch. An element or relationship may carry `change_ref: CR-3` (top level or under `attributes`), which `snapshot` keeps: `diff --phase h` then adds `change_attribution`, splitting what changed outside Phase H scope into CR-attributed items and unattributed drift, with counts per change request. `--out` writes the report and prints a short JSON summary. |
| `audit [--workspace <dir>] [--initiative <id>] [--format json\|text\|md] [--out <file>]` | Drift between the model and a codebase workspace (default: the repository's parent folder): `unmodeled-service` (service folders, package manifests, Dockerfiles and compose services matching no Application Component or Node by id, name or alias attribute), `contract-drift` and `iac-drift` (`ar-*` references, `aea_element` names and trust zones in OpenAPI/AsyncAPI contracts and Terraform, compose, Kubernetes or deploy files that the model does not hold), `trust-zone-violation` (cardholder data outside a restricted or CDE zone, contradicting zones, crossings no modeled relationship makes; an error when unencrypted or at a restricted boundary) and `stale-work-package` (a planned Work Package the code already implements, or a completed one whose eliminated elements remain). A model with schema errors is refused; exit 1 on error findings. |
| `publish --pack all\|executive\|governance\|brief [--out <dir>] [--name <text>] [--pdf auto\|never\|word\|libreoffice] [--rasterizer auto\|none\|cairosvg\|browser\|svglib]` | Writes consolidated Word packs to `publish/` (or `--out`; `--name` sets the model name on the cover, by default the repository's parent folder name): `Architecture-Definition-and-Roadmap.docx` (cover, executive summary and review-board readiness, open decisions by owner, the ARB gate readiness summary, the business case and value realization when one is recorded, the baseline and target operating model with its transition diagram once gaps are assessed, then each phase reached with its tables and embedded diagrams, assumptions and rule-check findings) and `Governance-and-Change-Log.docx` (Phase G and H compliance assessments, contracts, dispensations active and not, change requests, the governance and change gate's checklist, and a drift summary) and `Executive-Decision-Brief.docx` (`--pack brief`, or with `all`): a two-to-three page leadership brief with no cover page and no model ids or schema terms, holding the architecture vision and strategic outcomes (drivers, goals, outcomes, review-board readiness), the target operating model picture, the application TIME and trust-zone risk scorecard, the decisions needed grouped by owner, and the transition plateau and investment timeline. The executive pack also gains the application TIME table (under applications and integration) and the cross-trust-zone summary (under deployment and trust zones). Covers name the repository by a project-relative path (relative to the working folder, the nearest project root, or `~`) rather than the full local path. Diagrams are embedded as PNG pictures through cairosvg, a headless Edge or Chrome, or svglib, whichever works (`--rasterizer`); `--pdf auto` adds PDF copies through Microsoft Word on Windows or LibreOffice, and with neither writes the `.docx` alone with a notice. |
| `handoff --work-package <id>\|--all\|--list [--target sa\|pm] [--markdown-only] [--out <file.md\|dir>]` | Writes one Work Package's scoped context package to `handoff/<id>/`: `Handoff-<id>.md` for language models and review, `.docx` and `.pdf` for people (`--markdown-only` writes the `.md` alone), holding only the elements, relationships, requirements, constraints, non-functional attributes, principles, open questions, dispensations and diagrams tied to it, for Sofia (product owner), Winston (solution architect) and Amelia (developer). An **Open / active change requests** section lists the Phase H change requests (`CR<n>`) not yet `implemented` or `rejected` that the work package implements (`implemented by`) or that apply to (`applies to`) an element in its scope, and the scope manifest names them. `--target sa` adds a **Phase G must-pass conformance checklist** (`PG-01`...): the applicable principles, the constraints in scope, every trust-zone boundary a scoped element crosses, the non-functional and compliance attributes in scope, and each dispensation with its expiry. `--target pm` adds a **PM/PO planning focus** instead (scope boundaries, dependencies and plateau, open questions to settle, tied change requests with their open questions and answers). `--out` may name the `.md` file for a single work package. Every handoff ends with a **Return receipt (`ingest-decision`)** block: the receipt shape, prefilled with the work package, and the `ingest-decision --dry-run` step to validate it before applying. |
| `handoff --target ba\|pm [--out <file.md\|dir>]` | Writes the **EA Guardrails & Capability Context Pack**, `ea-guardrails.md`, for Mary (business analyst) or John (product manager): strategic drivers and outcomes, target capability boundaries and gaps (with owner, parent and maturity), value streams and their stages, enterprise principles, active constraints and dispensations, open decisions, the open Phase H change requests (any not `implemented` or `rejected`, with their drivers, work packages and the elements they apply to), and a guardrail manifest of ids. No work package needed. `--out _bmad-output/planning-artifacts/ea-guardrails.md` writes it where BMad's planning agents read it; the default is `handoff/ea-guardrails.md`. `--target pm` with `--work-package`, `--all` or `--list` writes the PM/PO work-package handoff instead. The pack ends with the same **Return receipt (`ingest-decision`)** block. |
| `ingest --source <file.json\|file.csv> [--dry-run]` | Imports discovery findings (from product briefs, PRDs or brownfield inventories) into `model/*.yaml`. JSON holds `elements`, `relationships` and `open_questions` (and an optional default `source`); CSV holds one record a row (`record`, element columns, `from`/`relationship`/`to`, `about`/`question`/`owner`, and `attr.<key>` for attributes). Each element goes to its type's layer; ids are normalized to kebab-case or derived from type and name (`cap-fraud-screening`); an element already in the model by id, or by type and name, is updated rather than duplicated; relationship ends resolve by id or unique name; repeated relationships and questions are skipped. The merged model must pass `check` or nothing is written. `--dry-run` prints the additions, updates, duplicates, a YAML diff and the post-merge check, and writes nothing; otherwise `model/` is first copied to `history/pre-ingest-<timestamp>/`. |
| `import-archimate <path.xml> [--repository <dir>] [--rule-pack <path>] [--dry-run]` | Merges an ArchiMate® 3.0, 3.1 or 3.2 Model Exchange File (from `export --format archimate-xml`, Archi or another exchange-capable tool) back into `model/*.yaml`, so an exported model edited in a modeling tool round-trips. Each element goes to the layer file of its TOGAF® entity (its `togaf_entity` property when the rule pack maps it to the ArchiMate® type, else the pack's first entity for that type) and is matched by id or by type and name; relationships are matched by source, type, target and name. `source`, `gap`, `gap_note`, `basis` and the business fields come back as fields and other properties as `attributes` (an `attributes.<x>` property as the attribute `<x>`, with no duplicate definition). Types the pack cannot map are skipped and listed; malformed XML exits 2. As `ingest`, the merged model must pass `check` or nothing is written, and `model/` is first copied to `history/pre-import-archimate-<timestamp>/`; `--dry-run` prints the plan, a YAML diff and the check, and writes nothing. |
| `ingest-decision --source <file.json\|file.yaml> [--dry-run]` | Imports a return receipt from Winston (`from: sa`), Sofia (`po`) or the architecture review board (`arb`): `decisions` (ADRs and solution building block selections, `kind: adr\|sbb`), `waivers` (dispensation requests and approvals; an approved one needs `expires`; linked `principles` and `applies_to` elements), `change_requests` (`{id?, title, kind?: incremental\|targeted_update\|new_cycle, status?: raised\|under_review\|approved\|rejected\|deferred\|implemented, rationale?, driver?, work_package?, applies_to?, close_questions?: none\|linked\|[{about, question, answer?}]}`; status moves forward only, and closing questions needs a decided request), `work_packages` status (`planned` → `in_progress` → `completed`, never back) and `questions_closed` (`about` alone closes the one open question about it). A closed question linked to a change request keeps its answer on the request as `attributes.answers`. Decisions and waivers are written as Phase G governance Constraints in `motivation.yaml` (source `Implementation Governance, Architecture decisions\|Building block selections\|Dispensations, <label>`), and change requests as Phase H Change Management Requirements (source `Change Management, Change requests, CR<n>`, numbered after those already recorded) linked to their drivers (`driven by`), work packages (`implemented by`) and `applies_to` elements (`applies to`), all with `association` links, so the governance pack, `gate-check` (where a `raised` or `under_review` request is undecided) and the SA checklist read them. A later receipt with the same id or title updates a record. Validation is strict (unknown keys, statuses, dates and ids are each reported; nothing is written). It prints the post-merge `check` and `gate-check` summary; `--dry-run` adds a YAML diff and writes nothing. |
| `migrate-rules [--workspace <dir>] [--repository <dir>] [--dry-run] [--extract-custom [<pack.yaml>] [--out <overlay.yaml>]]` | Rewrites every `rule_pack` reference to the pre-v0.2 `togaf-archimate-rules.yaml` in `<workspace>/_bmad/config.toml` and `<repository>/manifest.yaml` (default `<workspace>/architecture`) to `aea-rules.yaml`, line by line so comments and line endings are kept. The JSON result lists each file and line `updated` (with whether the new path exists), and the files `unchanged` and `missing`; a `rule-pack-target-missing` warning names a rewritten path with no pack at it. A second run changes nothing; `--dry-run` writes nothing. `--extract-custom` also extracts a legacy or tailored pack's house rules, custom rules and entity aliases (by default the legacy pack beside a rewritten reference) as an `aea-rules.yaml` overlay, in the JSON result or, with `--out`, as a YAML file. |
| `check`, `render`, `publish`, `handoff`, `gate-check`, `impact` with `--initiative <id>` | Scopes the command to one initiative: the shared enterprise elements (tagged with no `initiative` or `initiatives`) plus those tagged with `<id>`, an id from the optional `initiatives` registry in `manifest.yaml` (`id`, `name`, `status: active\|proposed\|completed`, `owner`). Views, packs and handoffs say which initiative they cover and go under `views/`, `publish/` or `handoff/` in `initiatives/<id>/`; collisions and sequencing are still judged against the whole repository. Without `--initiative`, every command covers the whole repository as before. |
| `manifest.yaml`: `schema_version`, `tailoring:`, `includes:` (v2.0) | All optional; a v1.x repository needs none of them. `schema_version: "2.0"` records the manifest schema (read as 1.0 when absent; a newer major version is refused, a newer minor version warns `schema-version`), and `check` and `gate-check` print it when stated. `tailoring:` picks a `lite`, `standard` or `enterprise` profile and overrides its BDAT domains, depth, plateaus, breadth and deliverables; `check`, `gate-check` and `handoff` then judge only the domains in play. `includes:` (`- path: ../enterprise-baseline/architecture`, optional `alias` and `readonly: true`) reads shared enterprise baseline repositories as upstream context: their elements and relationships join the model so local relationships may reference them by id, a local element redefining one is a schema error, their own includes are followed (cycles skipped with `include-cycle`, a missing folder an `include-missing` error), and nothing is ever written into them. With `readonly` (the default) warnings on upstream files are listed apart under `upstream_findings` and never fail this repository. `check` and `gate-check` print the resolved `includes` with what each contributes. |
| Evidence fields and `adrs:` in `model/*.yaml` (v2.1) | All optional. Any element or relationship may state how it is known: `evidence` (`verified`, `inferred`, `assumed`, `unknown`), `validation` (`pending`, `confirmed`, `rejected`, `expired`), `evidence_as_of`, `verified_by` and `verified_date`; `check` warns `evidence-stale` past `max_evidence_age_days` in `manifest.yaml` (default 365), plus `evidence-accountability` and `evidence-contradiction`, and the exchange round trip keeps all five. An `adrs:` list beside `elements` holds `ADR<n>` decision records (`title`, `status`, `governs`, `principles`, `conflicts_with`, `dispensation`, `superseded_by`, `review_date`, `options_considered` with the selected and rejected options and their trade-offs, and an append-only `history`). Status moves `proposed` → `under_review` → `accepted` → `review_required` → `reaffirmed`, ending at `superseded`, `deprecated` or `rejected`. `check` raises `adr-principle-conflict` for a departure from a Principle or Constraint with no active `DSn` dispensation, and `diff` and `check` raise `adr-review-required` when a governed element changes materially (cosmetic edits ignored) or `review_date` has passed. |
| `pr-check [--baseline <snapshot.json>] [--strict] [--format json\|sarif\|text] [--out <file>]` | The CI and pull request gate: every `check` rule and, with a baseline snapshot taken on the base branch, the material changes since then and the ADRs they put up for review. `--format sarif` writes SARIF 2.1.0 for code scanning annotations. Exit 1 on any error, or on any warning too with `--strict`. |
| `query --touches <id[,id...]> [--max-bytes <n>] [--format json\|md]` | A just-in-time context slice for a delivery agent about the elements a change touches: types, gaps, trust zones, one hop of neighbours, governing ADRs and their dispensations, the Principles and Constraints in play, and evidence alerts, trimmed to 2 KB by default (`truncated` says when). Unknown ids are listed in `missing_ids` and exit 1. |
| `process [--state all\|baseline\|target] [--format json\|md]` (v2.2) | The lightweight business process architecture: an optional `processes:` list in any `model/<layer>.yaml` holds an L1–L5 hierarchy (`id`, `name`, `level`, `parent`, `state: baseline\|target`, `owner`, and the `capabilities`, `applications` and `data_objects` each process relies on). Prints the nested tree, the baseline and target summary and the findings `check` also reports: `process-schema`, `process-hierarchy` and `process-broken-ref`. A decomposition, not a flow notation. |
| `tier [--explicit lite\|initiative\|enterprise] [--regulated] [--brownfield] [--multi-team] [--domains <n>] [--stakeholder-groups <n>] [--compliance <a,b>] [--horizon-months <n>] [--format json\|md]` (v2.2) | Routes an engagement to the `lite`, `initiative` or `enterprise` tier from intent signals and returns its discovery profile (layers, depth, ceremony), so the Chief Architect asks only what the tier needs. An explicit tier or an optional `tier:` in `manifest.yaml` wins over the signals; any other `tier:` value is a `tier-invalid` error. Advice on depth only: it never hides elements or relaxes a check. |
| `promote [--initiative <id>] [--plateau <id>] [--dry-run]` | Makes the delivered target the new baseline: elements in scope with `gap: new` or `enhanced` lose `gap`, `gap_note` and their initiative tags (a `target_maturity` becomes the `baseline_maturity`), and `gap: eliminated` elements are removed with every relationship and open question about them. `--initiative` promotes only that initiative's changes and marks it `completed` in `manifest.yaml`; `--plateau` only the changes landing on or before that Plateau. Without either, changes of initiatives still `proposed` are held back. The model and manifest are first copied to `history/pre-promote-<timestamp>/` (or `--snapshot-dir`) with `model-state.json` for `diff --since` and a JSON and Markdown promotion summary; a result that would fail `check` is refused and nothing is written. `--dry-run` reports the plan only (`--report` writes it as Markdown). Rewritten layer files are re-serialized, so YAML comments in them are not kept; the snapshot holds the originals. |
| `gate-check [--gate a\|bcd\|ef\|gh] [--initiative <id>] [--report <file>]` | Architecture review board readiness checklists for the TOGAF® ADM governance gates: Architecture Vision approval (`a`), Architecture Definition review (`bcd`), Implementation and Migration Plan approval (`ef`) and implementation governance and change review (`gh`). Each item is `pass`, `warn` or `fail`: scope and charter, business case, open decisions (an unowned one fails), architecture coverage, gap assessment, capability ownership, requirements realized and addressed, target changes scheduled, Gaps closed and Work Packages placed, Work Package readiness and cost, active dispensations and waivers, compliance, undecided change requests, drift, `plateau-sequence` and `initiative-collision` findings, and, at the latest gate reached, the rule check of its phase. A gate not reached yet is `not-started` unless named with `--gate`. Exit 1 when any gate fails. `publish` carries the same result as the ARB gate readiness summary. Each item's `elements` names every id once, in the order first met. |
| `impact <element-id> [--initiative <id>] [--depth <n>] [--format json\|text\|md] [--out <file>]` | What a change to one element touches. Walks the model's relationships upstream (what the element depends on: serving, realization, assignment, triggering, flow, influence and association sources; access, composition, aggregation and specialization targets) and downstream (what depends on it), to `--depth` steps or without limit, and summarizes the affected capabilities, value streams and services, processes and functions, channels, applications, data objects, technology nodes and trust zones, work packages and deliverables, and transition plateaus (including the Plateaus the affected Work Packages complete towards), each element with its distance and the shortest relationship path that reached it. Actors, roles, stakeholders and Plateaus are reported but not walked through, so a change does not spread to everything an organization unit owns. `--initiative` scopes the model first, and refuses an element outside that scope. JSON is the default; `text` and `md` read better; `--out` writes to a file. Needs nothing new in the YAML. An unknown id exits 2 with the nearest ids. |
| `impact --target <id[,id...]> [--direction downstream\|upstream\|both] [--max-depth <n>] [--initiative <id>] [--format json\|md] [--out <file>]` | The multi-hop typed-graph impact analysis (v2.3, `aea_impact.py`). Unlike `impact <element-id>`, it follows each relationship **as written**, whatever its type: `downstream` walks source → target, `upstream` target → source, `both` (the default) either way, to `--max-depth` hops (default 3). Each element reached is sorted into `direct` (one strong hop: serving, realization, composition, aggregation, assignment, flow, triggering, access or specialization), `indirect` (2 to `--max-depth` strong hops), `potential` (at least one weak hop such as `association` or `influence`, or named beside a target in the same process or ADR) or `unknown` (a dangling end, or a target id the model does not hold), with its hop count, its path and `unverified: true` where `evidence: unknown` sits on it. It also lists the trust zone crossings it traversed, the data lineage and PII exposure (Data Objects and Artifacts, including TOGAF® Data Entities the rule pack writes as ArchiMate® Data Objects, and anything marked `pii: true` or classified confidential or restricted), and the processes and ADRs that reference what it reached. Reads the optional `trust_zone` (or `zone`), `data_classification` and `pii` keys, at the top level of an element or under `attributes`. JSON is the default; `md` reads better. Exit 0 when at least one target is in the model (other ids are listed in `unknown_targets`); exit 2 when none is (or none is in the `--initiative` scope), with the nearest ids, and for mixed forms: `--depth` with `--target`, `--direction`/`--max-depth` without it, `--format text` with `--target` (text is single-element only), or an element id and `--target` together. `impact --help` sets the two direction rules side by side. |
| `snapshot --out <file.json>` | Saves the model's elements, relationships, open questions and material state as JSON, the baseline `diff --since` and `pr-check --baseline` read. |
| `rules [--status <status>] [--unverified] [--entities]` | Lists the rule pack's entries: `--status` filters by status (`--unverified` is `--status unverified`), and `--entities` lists only the TOGAF® entity names a model may use, and the unmapped ones. |
| `schema` | Prints the annotated shape of a model layer file (`model-schema.yaml`). |

It requires Python 3.11+, `pyyaml` and, for `publish` and `handoff`, `python-docx`; `uv run` resolves them. PDF copies and embedded diagram pictures use what the machine already has (Microsoft Word or LibreOffice; Edge, Chrome, cairosvg or svglib) and are skipped, with a notice, when it has none.

### Impact analysis with `--target`

`impact <element-id>` and `impact --target <id>` read relationship direction differently, so they can put the same neighbour on opposite sides:

- `impact <element-id>` follows **dependency rules**: a change to a provider reaches its dependents. For `app -access-> data`, the app depends on the data, so `data` is **upstream** of `app`.
- `impact --target <id>` follows the **arrow as written**: with `--direction downstream`, the same `data` is **downstream** of `app`, one `direct` hop away.

```powershell
uv run _bmad/aea/scripts/aea_model.py impact --repository architecture --target app-refill-portal --direction downstream --format md
uv run _bmad/aea/scripts/aea_model.py impact --repository architecture --target app-refill-portal,data-refill-order --max-depth 2 --out views/impact.json
uv run _bmad/aea/scripts/aea_model.py impact --repository architecture --target tsvc-edge-hosting --direction upstream --initiative online-refills
```

Sample output (trimmed), from the `impact_trust_lineage` benchmark fixture in `evals/fixtures/`: a fictional pharmacy with a refill portal in the `dmz`, dispensing in `internal` and patient profiles in `restricted`:

```markdown
# Impact analysis

- Targets: `app-refill-portal`
- Direction: downstream; max depth: 3
- Impacted: 10 (direct 4, indirect 3, potential 3, unknown 0)

## Direct (4)

| Hop | Element | Type | Path |
|---|---|---|---|
| 1 | Dispensing Core `app-dispensing-core` | Logical Application Component | app-refill-portal -flow-> app-dispensing-core |
| 1 | Refill Order `data-refill-order` | Data Entity | app-refill-portal -access-> data-refill-order |

## Indirect (3)

| Hop | Element | Type | Path |
|---|---|---|---|
| 2 | Patient Profile `data-patient-profile` | Data Entity | app-refill-portal -flow-> app-dispensing-core; app-dispensing-core -access-> data-patient-profile |

## Potential (3)

| Hop | Element | Type | Path |
|---|---|---|---|
| 1 | Refill Notifier `app-refill-notifier` | Logical Application Component | app-refill-portal -process-reference(PR2)-> app-refill-notifier |
| 1 | Edge Gateway `node-edge-gateway` | Physical Technology Component | app-refill-portal -adr-reference(ADR2)-> node-edge-gateway |
| 2 | Stock Analytics `app-stock-analytics` | Logical Application Component | app-refill-portal -flow-> app-dispensing-core; app-dispensing-core -association-> app-stock-analytics |

## Trust zone crossings

- `app-refill-portal` (dmz) -flow-> `app-dispensing-core` (internal), hop 1
- `app-dispensing-core` (internal) -access-> `data-patient-profile` (restricted), hop 2

## Data lineage and PII exposure

- `data-refill-order` Refill Order: classification internal, zone internal, hop 1
- `data-patient-profile` Patient Profile: PII, classification restricted, zone restricted, hop 2

## Affected ADRs

- `ADR1` Patient profiles stay in the restricted zone: `app-dispensing-core`, `data-patient-profile`
- `ADR2` Refill portal behind the edge gateway: `app-refill-portal`, `node-edge-gateway`
```

The JSON form (the default) carries the same result as `targets`, `unknown_targets`, `max_depth`, `direction`, `counts`, `impacted` (`direct`, `indirect`, `potential`, `unknown`, each record with `id`, `name`, `type`, `layer`, `classification`, `hop`, `path` and `unverified`), `trust_zone_crossings`, `data_lineage`, `affected_processes` and `affected_adrs`.

The sensitivity keys stay optional. When present, `check` validates them: a `trust_zone`, `zone` or `data_classification` that is not text, or a `pii` that is not `true` or `false`, is a `schema` error; a `data_classification` other than `public`, `internal`, `confidential` or `restricted`, a `pii` written as quoted text (`"yes"`), or two different trust zones on one element is a `sensitivity-attribute` warning.

### Architecture-first workspace convention

In a workspace where Mary, John, Winston and Sofia work alongside Vijay, run `aea_model.py init --repository architecture --with-routing-rule` once. It appends a block between `<!-- aea:architecture-first-routing:start -->` and `<!-- aea:architecture-first-routing:end -->` to `CLAUDE.md` and `AGENTS.md` (whichever exist; both when neither does) telling every BMad agent to invoke Vijay (`aea-agent-chief-architect`) first whenever `architecture/manifest.yaml` exists or a multi-system initiative begins, to start Mary and John from `ea-guardrails.md` and Winston from the `--target sa` handoff, and to return findings through `ingest` and decisions through `ingest-decision` rather than editing the YAML. Nothing else in those files is touched, and a file already holding the block is left as it is. The flow is bi-directional:

```text
Vijay --handoff --target ba|pm--> Mary / John --ingest--> model
Vijay --handoff --target sa-----> Winston / Sofia / ARB --ingest-decision--> model
```

## Install

You need BMad 7.1.0 or later (with `bmad-facilitate`) and `uv`.

```bash
npx skills add sreeragvijayan/bmad-enterprise-architect-aea/skills/aea --skill '*' -y
```

Then ask your agent to run `bmad setup aea`. It asks one question, where the architecture repository lives (default `{project-root}/architecture`), and installs the checker and rule pack into `_bmad/aea/scripts/`.

## Quick start

1. **Talk to Vijay:** "talk to Vijay" or "which ADM phase is next?"
2. **Preliminary (optional):** "define our architecture principles" from your existing policies or mandates. It coaches the Architecture Principles and records them in the model's motivation layer.
3. **Phase A:** "write an architecture vision from docs/memo.md". The skill coaches the vision, then the statement of work, and seeds the model's motivation and strategy layers.
4. **Phase B:** "run phase B". It builds the capability map, value streams and ownership on Phase A's model, checks it, and renders the views.
5. **Phase C:** "run phase C" with your application inventory or landscape notes. It coaches the Information Systems Architecture and models applications, services, data and ownership on Phase B's model.
6. **Phase D:** "run phase D" with your infrastructure or hosting notes. It coaches the Technology Architecture and models technology services, platforms, devices, networks and artifacts under Phase C's applications.
7. **Phases E and F:** "build the architecture roadmap". It coaches the Migration Plan from the gap analysis and models work packages, deliverables, plateaus and gaps.
8. **Review:** "is our architecture ready for the review board?"
9. **Export:** "export the model to ArchiMate XML", then open `architecture/exports/archimate-model.xml` in Archi.
10. **Publish:** "publish the review board pack" (`PK`), or "write the executive decision brief" for a two-to-three page leadership summary. Open `architecture/views/diagrams.html` any time for the diagrams; `architecture/publish/` holds the Word and PDF packs.
11. **Hand off:** "hand the KYC work package to Winston" (`HO`). `architecture/handoff/<id>/` holds the scoped Markdown, Word and PDF package for Sofia, Winston and Amelia; `--target sa` adds the Phase G must-pass conformance checklist, and `--target pm --work-package <id>` the PM/PO planning focus.
12. **Guardrails for planning:** "give Mary and John the EA guardrails" writes `_bmad-output/planning-artifacts/ea-guardrails.md` (`handoff --target ba|pm`).
13. **Take results back:** discovery findings through `ingest --source findings.json --dry-run`, then ADRs, waivers, change requests and work package status through `ingest-decision --source receipt.yaml --dry-run`; apply each after reviewing its preview.
14. **Impact of a change:** "what does changing the refill portal touch?" (`IA`) runs `impact --target app-refill-portal --format md`: the direct, indirect, potential and unknown impact, the trust zones the change crosses and the personal data it reaches. Record the optional `trust_zone`, `data_classification` and `pii` keys on elements for the last two.

## Examples

`examples/` holds two worked examples. Both use **illustrative sample data only**: Northbridge Financial is a fictional firm, and its financial-services setting is an example, not a scope.

- `examples/messy-memo/`: an unstructured CEO memo taken through Phase A, then Phase B, then a messy CIO email taken through Phase C, then infrastructure notes taken through Phase D, then the gap analysis taken through Phases E and F into a migration roadmap, with zero reformatting between them. Its `views/` include the operating model, traceability and application portfolio (TIME) views.
- `examples/northbridge-business-architecture/`: a Phase B business architecture built from a written vision, with an Architecture Review Board Charter and a business-only capability-gap roadmap (Phases E and F on the business layer alone). It also serves as the checker's regression baseline.

## Known limits (v2.3.0)

- Evidence staleness, ADR `review_date` and dispensation expiry are judged against today's date. `adr-review-required` from a material change needs a baseline: `diff --since` or `pr-check --baseline` with a snapshot taken before the change; `check` alone flags only an overdue `review_date`.
- `query --touches` walks one hop of neighbours only and leaves out prose and diagrams; for a wider view use `impact` or a work-package `handoff`.
- `impact --target` classifies by relationship type and hop count, not by what the relationship carries: a strong hop is `direct` or `indirect` whatever its payload, and a process or ADR co-mention is only ever `potential`. A top-level `pii` or `data_classification` is not yet written to the ArchiMate® exchange file (under `attributes` both are, as `pd-attr-*` properties, and `trust_zone` is written either way), and `data_classification` values beyond the four known ones are warned about, not mapped.
- `processes:` records a hierarchy, not process flows: sequence, gateways and swimlanes are out of scope, and processes are not yet written to the ArchiMate® exchange file or drawn by `render`.
- `tier` classifies from the signals it is given; it reads no documents, and the tier changes no check (use `tailoring:` to scope checks).
- `trace` matches open decisions to open questions by the label they mention and by count, not by question wording or owner.
- The Preliminary Phase and Phases A to H are built. The Preliminary Phase sets principles (and optionally an ARB Charter document); framework tailoring is a `tailoring:` preset in `manifest.yaml`, and metamodel extensions are deferred.
- `includes:` reads only local folders (absolute or relative paths), not Git URLs or remote registries: check out the enterprise baseline beside the initiative first. Upstream elements are read at their checked-out state, with no pinning to a version, and an upstream element is changed only in its own repository (`promote` holds it back).
- Phases G and H record their findings as Requirements, Constraints and open questions and only append to the model; their checks (G45-G48) are source tracing and question ownership. A change that alters an earlier phase's elements goes back to that phase, and a new ADM cycle starts again at Phase A.
- Phases E and F plan at quarter granularity at most: schedules, budgets and resource plans are out of scope, and a Plateau's `order` is not written to the exchange file.
- Technology Interface has an element mapping but no relationship rule yet; only the generic rules apply to it.
- Phase D stops at platforms and networks: sizing, addressing, configuration and deployment pipelines are out of scope.
- Phase C stops at named interfaces: API contracts, schemas and hosting are out of scope.
- The TIME disposition and trust-zone risk ratings read only what the model records. With no `trust_zone`, `zone` or Location the crossing summary is empty, and a crossing with no `encrypted` or `security_review` attribute is rated as unconfirmed, not as safe. A successor the model does not link (by a `replaces` label or a shared realization) is not inferred, so a retiring application without one is classified Eliminate.
- `promote`, `ingest`, `import-archimate` and `ingest-decision` re-serialize the layer files they rewrite, so YAML comments in them are not kept (the snapshot under `history/` holds the originals).
- `migrate-rules` reads only `_bmad/config.toml` and `manifest.yaml`, and only `rule_pack` keys on one line; a reference elsewhere (a user config, a customization file, a multi-line string) is left as it is, and the load-time fallback still covers it.
- `ingest` matches duplicates by id, or by type and exact name (case and surrounding spaces ignored); a renamed or misspelled element is added as new. CSV cells are read as text, except `true`/`false` and whole numbers.
- `ingest-decision` records ADRs, building block selections and waivers as Phase G governance Constraints with `association` links, not as dedicated element types; a closed open question is removed, and its answer is kept only when it is linked to a change request (as that request's `attributes.answers`), otherwise only reported in the result. Work package status lives in the Work Package's `attributes.status`. Change requests are Requirements sourced `Change Management, Change requests, CR<n>`; their status moves forward only (`rejected` and `implemented` are final), and triage into a targeted update or a new ADM cycle is recorded as `kind`, not carried out.
- The four-tier interaction model reads only relationships the model records: a channel that no relationship links to a process, service or enabler shows unconnected, and paths longer than two steps are not collapsed. A capped picture names how many elements each tier leaves out; operating-model.md lists them all.
- `audit` reads files by name and pattern, not by parsing code: services are found from folders, manifests, Dockerfiles and compose files, and references from `ar-*` ids, `aea_element` tags and `trust_zone`-style keys, so a service or zone named only inside code is not seen.
- `flow-hop-budget` sums only the `latency_ms` the model states (an unstated hop counts as 0) and walks at most a bounded number of paths; dispensation expiry is judged against today's date, and `change_ref` is taken as given, not checked against the change requests in the model.
- The Executive Decision Brief is sized for two to three pages by capping its lists (three decisions per owner, twelve in all, six names per cell); a very large model's full detail stays in the Architecture Definition and Roadmap pack.

## Development

```bash
uv run --with pytest --with pyyaml --with python-docx pytest tests/aea
# or, with a local virtual environment holding pyyaml and python-docx:
python -m unittest discover -s tests/aea/bmod-aea
```

The suite holds 1173 tests.

`evals/run_evals.py` is the end-to-end benchmark suite (v2.2): it drives the real CLI against five synthetic repositories, `greenfield`, `brownfield_modernization`, `regulated_organization`, `negative_evidence_unknown` and `impact_trust_lineage` (v2.3: `impact --target`, trust zone crossings, PII lineage and the sensitivity checks), and exits 0 when every scenario passes (`--format json|md`, `--scenario <name>`). See [evals/README.md](evals/README.md).

```bash
python evals/run_evals.py --format md
```

`evals/` also holds trigger queries for each skill and a routing matrix (`evals/suites/aea-routing/`) for BMad's `bmad-eval`. `docs/design/` keeps the build plans.

## License

Apache License 2.0. See [LICENSE](LICENSE).

## Trademarks & Non-Affiliation

TOGAF® and ArchiMate® are registered trademarks of The Open Group. `bmad-aea` is an independent open-source project: it is not affiliated with, endorsed by, sponsored by or certified by The Open Group, and neither the project nor its outputs carry any Open Group certification. The names are used only to say which methods the module works with, and only as adjectives (the TOGAF® Standard, ArchiMate® 3.2 element types, the ArchiMate® Model Exchange File Format).

No Open Group specification text, table or section reference is included in this repository, in its rule pack, or in the prompts and instructions it gives AI agents. The skills, rules and checker are original work; each rule states its own rationale and was signed off by practitioner review or as a house rule. Practitioners who need the specifications should obtain them from The Open Group.

## Intellectual Property & AI Usage Notice

**Clean-room content.** This repository uses a clean-room metamodel and rule pack. It does not distribute copyrighted Open Group publications: no specification text, tables, figures, section references or training material is included in its skills, rule pack, checker, templates or the prompts it gives AI agents. It uses the TOGAF® and ArchiMate® names strictly as adjectives (the TOGAF® Standard, ArchiMate® 3.2 element types), only to identify the methods and exchange format it works with.

**Practitioner guidance.** Do not upload, attach or paste copyrighted Open Group specifications, standards PDFs or licensed training materials into the AI agent's context window, whether as input documents, chat messages or files in the architecture repository. Give the agent your own organization's material (memos, briefs, inventories, decisions) instead, and keep any licensed Open Group publications for your own reading under the license you hold. This keeps your use of `aea` compliant with The Open Group's licensing and AI terms.

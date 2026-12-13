# aea: Automated Enterprise Architecture for BMad

**aea** is an independent BMad module for structured enterprise architecture. It organizes architecture work into an Architecture Development Method (ADM)–style phased workflow backed by a single governed YAML model that exports to the ArchiMate® 3.2 Model Exchange File Format. Every phase writes into the same model, and a deterministic Python checker validates it against a transparent rule pack so architecture review boards and downstream phases can act on the model without having been in the room.

`aea` and its agent are universal and industry-agnostic. Nothing in the skills, rules, or checker assumes a specific sector: they work from whatever business context you bring, whether that is an executive memo, a strategy brief, or a transformation problem statement.

## What's in it

| Member | What it does |
| --- | --- |
| **Vijay, Chief Enterprise Architect** (`aea-agent-chief-architect`) | Leads the phased workflow. He challenges a vague strategy before it is modeled, judges which phase comes next from the model rather than from impression, and gives an architecture review board readiness verdict. He hands solution design to BMad's System Architect one initiative at a time, with a context package from the model, in Party Mode when the scope boundary is contested. |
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
| `HO` | Hand one work package to Sofia, Winston and Amelia as a scoped context package |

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

## `aea_model.py`

The model is stored as plain YAML—one file per architecture layer—under your architecture repository. A single deterministic script, shipped to `_bmad/aea/scripts/`, operates on it:

| Command | Does |
| --- | --- |
| `init` | Scaffolds an empty architecture repository: one check-clean `model/<layer>.yaml` per rule-pack layer, plus `views/` and `docs/`. Never overwrites a file. |
| `check --phase preliminary\|a\|b\|c\|d\|ef\|g\|h` | Runs schema, relationship, and phase completeness checks, and lists the warnings earlier phases' checks still raise (such as an owner pending) apart from the phase's own, and warns when two or more active initiatives change the same capability, application, technology node or baseline element (`initiative-collision`) or when a Work Package that triggers, flows to or feeds a Deliverable to another lands on a later Plateau than it (`plateau-sequence`). `--report` writes Markdown. |
| `trace --vision <doc>` | Lines up every labeled vision item and open decision with the model. |
| `render` | Writes the capability map, value streams, ownership, motivation trace, and gap analysis views, and for Phase C the application portfolio, services, application-to-business, application-to-data, and data trace views, and for Phase D the technology portfolio, technology-to-application, and deployment views, and for Phases E and F the roadmap, gaps and work-package views, plus a principles catalog once the model holds a Principle, and an attributes view of every element and relationship `attributes` value. It also draws the diagrams each phase's model supports (motivation line of sight and scope for the Preliminary Phase and Phase A, a capability heat map and value stream flow for Phase B, application integration flow for Phase C, deployment and trust zones for Phase D, an operating model transition once any element carries a `gap`, transition plateaus and a migration roadmap for Phases E and F, governance and drift for Phases G and H) as Mermaid (`.mmd`) and self-contained SVG files in `views/diagrams/`, with `views/diagrams.md` and `views/diagrams.html` to browse them. `--no-diagrams` skips them. Once any element carries a `gap`, it also writes `operating-model.md`, the baseline against the target operating model across nine dimensions, read from the model alone: capabilities and maturity uplift, value streams and business services, processes and functions, channels (business and application interfaces, plus elements carrying an optional `channel` or `channels` tag) and locations and trust zones, then the enablers: organization and people, technology, applications and platforms, data, and governance. A dimension the model holds nothing for is listed as not modelled yet. The view opens with the operating model transition diagram, a four-tier operational interaction model: channels and touchpoints, value streams and core processes, business capabilities, and enablers (platforms, core applications and shared data), joined by directed edges read from the model's serving, triggering, flow, realization, access and association relationships (a two-step path through an element no tier draws collapses into one edge, named "via" it), with NEW and ENHANCED elements highlighted and RETIRING ones dashed. A whole-repository picture keeps six cards a tier, rolling sub-capabilities and value stream stages up first and keeping elements with a roadmap delta or cross-tier links; an `--initiative` scope is drawn in full. The view adds an End-to-end interaction matrix (channel, process, capability and enabler per Tier 2 element, then every interaction) from the same graph; the executive pack and the Executive Decision Brief carry the diagram. Once the model holds a Driver, Goal, Requirement or Constraint it writes `traceability.md`, each one traced down the motivation line of sight to the architecture elements realizing it, the Gaps concerning those and the Work Packages and Plateaus that deliver them, with the requirements no work package or gap addresses listed apart. Once `manifest.yaml` or an initiative carries a `business_case`, or a Work Package or Goal carries `cost_estimate`, `benefit_summary` or `readiness` (all optional), it writes `business-case.md`: strategic intent and outcomes, investment rolled up by Plateau and by initiative, benefits by goal, and readiness and risks. Once the model holds an application (or any element carries a trust zone), it writes `portfolio-time.md`: each application's TIME disposition (**T**olerate, **I**nvest, **M**igrate, **E**liminate), derived deterministically by seven documented rules from its `gap`, `baseline_maturity` and `target_maturity`, an optional `lifecycle` or `status`, and its relationships to other applications (a successor that `replaces` it, or a `new` or `enhanced` one realizing the same thing), with an optional `time_disposition` override; then the cross-trust-zone interface and data summary: every `flow`, `triggering`, `serving` or `access` relationship whose ends sit in different trust zones (stated `trust_zone` or `zone`, a linked Location, or carried from the node, artifact or technology service hosting an element), rated high, medium or low from the relationship's optional `encrypted` and `security_review` attributes, whether either end changes in the roadmap, and whether it touches sensitive data. None of these keys is required. |
| `export --format archimate-xml` | Writes ArchiMate® 3.2 Model Exchange File Format XML, which opens in Archi and other exchange-capable modeling tools. Element and relationship `attributes` become properties. |
| `diff --since <snapshot> --phase` | Reports elements and relationships added, removed, renamed, retyped, or changed, plus open-question changes since a snapshot; with `--phase`, what that phase may not touch. |
| `publish --pack all\|executive\|governance\|brief` | Writes consolidated Word packs to `publish/`: `Architecture-Definition-and-Roadmap.docx` (cover, executive summary and review-board readiness, open decisions by owner, the ARB gate readiness summary, the business case and value realization when one is recorded, the baseline and target operating model with its transition diagram once gaps are assessed, then each phase reached with its tables and embedded diagrams, assumptions and rule-check findings) and `Governance-and-Change-Log.docx` (Phase G and H compliance assessments, contracts, dispensations active and not, change requests, the governance and change gate's checklist, and a drift summary) and `Executive-Decision-Brief.docx` (`--pack brief`, or with `all`): a two-to-three page leadership brief with no cover page and no model ids or schema terms, holding the architecture vision and strategic outcomes (drivers, goals, outcomes, review-board readiness), the target operating model picture, the application TIME and trust-zone risk scorecard, the decisions needed grouped by owner, and the transition plateau and investment timeline. The executive pack also gains the application TIME table (under applications and integration) and the cross-trust-zone summary (under deployment and trust zones). Covers name the repository by a project-relative path (relative to the working folder, the nearest project root, or `~`) rather than the full local path. Diagrams are embedded as PNG pictures through cairosvg, a headless Edge or Chrome, or svglib, whichever works (`--rasterizer`); `--pdf auto` adds PDF copies through Microsoft Word on Windows or LibreOffice, and with neither writes the `.docx` alone with a notice. |
| `handoff --work-package <id>\|--all\|--list` | Writes one Work Package's scoped context package to `handoff/<id>/`: `Handoff-<id>.md` for language models and review, `.docx` and `.pdf` for people, holding only the elements, relationships, requirements, constraints, non-functional attributes, principles, open questions, dispensations and diagrams tied to it, for Sofia (product owner), Winston (solution architect) and Amelia (developer). |
| `check`, `render`, `publish`, `handoff`, `gate-check`, `impact` with `--initiative <id>` | Scopes the command to one initiative: the shared enterprise elements (tagged with no `initiative` or `initiatives`) plus those tagged with `<id>`, an id from the optional `initiatives` registry in `manifest.yaml` (`id`, `name`, `status: active\|proposed\|completed`, `owner`). Views, packs and handoffs say which initiative they cover and go under `views/`, `publish/` or `handoff/` in `initiatives/<id>/`; collisions and sequencing are still judged against the whole repository. Without `--initiative`, every command covers the whole repository as before. |
| `promote [--initiative <id>] [--plateau <id>] [--dry-run]` | Makes the delivered target the new baseline: elements in scope with `gap: new` or `enhanced` lose `gap`, `gap_note` and their initiative tags (a `target_maturity` becomes the `baseline_maturity`), and `gap: eliminated` elements are removed with every relationship and open question about them. `--initiative` promotes only that initiative's changes and marks it `completed` in `manifest.yaml`; `--plateau` only the changes landing on or before that Plateau. Without either, changes of initiatives still `proposed` are held back. The model and manifest are first copied to `history/pre-promote-<timestamp>/` (or `--snapshot-dir`) with `model-state.json` for `diff --since` and a JSON and Markdown promotion summary; a result that would fail `check` is refused and nothing is written. `--dry-run` reports the plan only (`--report` writes it as Markdown). Rewritten layer files are re-serialized, so YAML comments in them are not kept; the snapshot holds the originals. |
| `gate-check [--gate a\|bcd\|ef\|gh] [--initiative <id>] [--report <file>]` | Architecture review board readiness checklists for the TOGAF® ADM governance gates: Architecture Vision approval (`a`), Architecture Definition review (`bcd`), Implementation and Migration Plan approval (`ef`) and implementation governance and change review (`gh`). Each item is `pass`, `warn` or `fail`: scope and charter, business case, open decisions (an unowned one fails), architecture coverage, gap assessment, capability ownership, requirements realized and addressed, target changes scheduled, Gaps closed and Work Packages placed, Work Package readiness and cost, active dispensations and waivers, compliance, undecided change requests, drift, `plateau-sequence` and `initiative-collision` findings, and, at the latest gate reached, the rule check of its phase. A gate not reached yet is `not-started` unless named with `--gate`. Exit 1 when any gate fails. `publish` carries the same result as the ARB gate readiness summary. Each item's `elements` names every id once, in the order first met. |
| `impact <element-id> [--initiative <id>] [--depth <n>] [--format json\|text\|md] [--out <file>]` | What a change to one element touches. Walks the model's relationships upstream (what the element depends on: serving, realization, assignment, triggering, flow, influence and association sources; access, composition, aggregation and specialization targets) and downstream (what depends on it), to `--depth` steps or without limit, and summarizes the affected capabilities, value streams and services, processes and functions, channels, applications, data objects, technology nodes and trust zones, work packages and deliverables, and transition plateaus (including the Plateaus the affected Work Packages complete towards), each element with its distance and the shortest relationship path that reached it. Actors, roles, stakeholders and Plateaus are reported but not walked through, so a change does not spread to everything an organization unit owns. `--initiative` scopes the model first, and refuses an element outside that scope. JSON is the default; `text` and `md` read better; `--out` writes to a file. Needs nothing new in the YAML. An unknown id exits 2 with the nearest ids. |
| `snapshot`, `rules`, `schema` | Supporting utilities. |

It requires Python 3.11+, `pyyaml` and, for `publish` and `handoff`, `python-docx`; `uv run` resolves them. PDF copies and embedded diagram pictures use what the machine already has (Microsoft Word or LibreOffice; Edge, Chrome, cairosvg or svglib) and are skipped, with a notice, when it has none.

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
11. **Hand off:** "hand the KYC work package to Winston" (`HO`). `architecture/handoff/<id>/` holds the scoped Markdown, Word and PDF package for Sofia, Winston and Amelia.

## Examples

`examples/` holds two worked examples. Both use **illustrative sample data only**: Northbridge Financial is a fictional firm, and its financial-services setting is an example, not a scope.

- `examples/messy-memo/`: an unstructured CEO memo taken through Phase A, then Phase B, then a messy CIO email taken through Phase C, then infrastructure notes taken through Phase D, then the gap analysis taken through Phases E and F into a migration roadmap, with zero reformatting between them. Its `views/` include the operating model, traceability and application portfolio (TIME) views.
- `examples/northbridge-business-architecture/`: a Phase B business architecture built from a written vision, with an Architecture Review Board Charter and a business-only capability-gap roadmap (Phases E and F on the business layer alone). It also serves as the checker's regression baseline.

## Known limits (v1.4.2)

- `trace` matches open decisions to open questions by the label they mention and by count, not by question wording or owner.
- The Preliminary Phase and Phases A to H are built. The Preliminary Phase sets principles (and optionally an ARB Charter document): framework tailoring and metamodel extensions are deferred.
- Phases G and H record their findings as Requirements, Constraints and open questions and only append to the model; their checks (G45-G48) are source tracing and question ownership. A change that alters an earlier phase's elements goes back to that phase, and a new ADM cycle starts again at Phase A.
- Phases E and F plan at quarter granularity at most: schedules, budgets and resource plans are out of scope, and a Plateau's `order` is not written to the exchange file.
- Technology Interface has an element mapping but no relationship rule yet; only the generic rules apply to it.
- Phase D stops at platforms and networks: sizing, addressing, configuration and deployment pipelines are out of scope.
- Phase C stops at named interfaces: API contracts, schemas and hosting are out of scope.
- The TIME disposition and trust-zone risk ratings read only what the model records. With no `trust_zone`, `zone` or Location the crossing summary is empty, and a crossing with no `encrypted` or `security_review` attribute is rated as unconfirmed, not as safe. A successor the model does not link (by a `replaces` label or a shared realization) is not inferred, so a retiring application without one is classified Eliminate.
- `promote` re-serializes the layer files it rewrites, so YAML comments in them are not kept (the pre-promotion snapshot holds the originals).
- The four-tier interaction model reads only relationships the model records: a channel that no relationship links to a process, service or enabler shows unconnected, and paths longer than two steps are not collapsed. A capped picture names how many elements each tier leaves out; operating-model.md lists them all.
- The Executive Decision Brief is sized for two to three pages by capping its lists (three decisions per owner, twelve in all, six names per cell); a very large model's full detail stays in the Architecture Definition and Roadmap pack.

## Development

```bash
uv run --with pytest --with pyyaml --with python-docx pytest tests/aea
# or, with a local virtual environment holding pyyaml and python-docx:
python -m unittest discover -s tests/aea/bmod-aea
```

`evals/` holds trigger queries for each skill and a routing matrix (`evals/suites/aea-routing/`) for BMad's `bmad-eval`. `docs/design/` keeps the build plans.

## License

Apache License 2.0. See [LICENSE](LICENSE).

## Trademarks and independence

TOGAF® and ArchiMate® are registered trademarks of The Open Group. `aea` is an independent project: it is not affiliated with, sponsored by or endorsed by The Open Group. The names are used only to say which methods the module works with, and only as adjectives (the TOGAF® Standard, ArchiMate® 3.2 element types, the ArchiMate® Model Exchange File Format).

No Open Group specification text, table or section reference is included in this repository, in its rule pack, or in the prompts and instructions it gives AI agents. The skills, rules and checker are original work; each rule states its own rationale and was signed off by practitioner review or as a house rule. Practitioners who need the specifications should obtain them from The Open Group.

## Intellectual Property & AI Usage Notice

**Clean-room content.** This repository uses a clean-room metamodel and rule pack. It does not distribute copyrighted Open Group publications: no specification text, tables, figures, section references or training material is included in its skills, rule pack, checker, templates or the prompts it gives AI agents. It uses the TOGAF® and ArchiMate® names strictly as adjectives (the TOGAF® Standard, ArchiMate® 3.2 element types), only to identify the methods and exchange format it works with.

**Practitioner guidance.** Do not upload, attach or paste copyrighted Open Group specifications, standards PDFs or licensed training materials into the AI agent's context window, whether as input documents, chat messages or files in the architecture repository. Give the agent your own organization's material (memos, briefs, inventories, decisions) instead, and keep any licensed Open Group publications for your own reading under the license you hold. This keeps your use of `aea` compliant with The Open Group's licensing and AI terms.

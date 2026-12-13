# Changelog

## 1.1.0 - unreleased

Visuals, publishable packs and pilot ergonomics. Milestone 1: engine fixes from the Meridian end-to-end pilot.

- **`aea_model.py init`** scaffolds an architecture repository: one empty, check-clean `model/<layer>.yaml` per rule-pack layer (each naming the phases that write it), plus `views/` and `docs/`. `--layers` narrows it; it never overwrites a file.
- **Stale rule pack name.** A `--rule-pack` still named `togaf-archimate-rules.yaml` (the name before v0.2.0) that is missing or fails to load is replaced by `aea-rules.yaml` beside it, or beside the script, with a `notice` in the output naming the config to fix. Any other pack that fails to load still refuses.
- **Phase A value-stream labels.** Rule pack 0.9.0: Phase A's `source_pattern`, `source_hint` and G10 accept `Architecture Vision, <section>, VS<n>[.<n>]`, so Value Streams Phase B models from stages the vision states keep `check --phase a` green. `trace` reads an optional `Value streams` section (any heading starting `Value stream`) with `VS` labels; the vision template gains it (template 1.1.0).
- **Prior-phase warnings.** `check --phase <p>` also runs the completeness checks of every phase before `p` in rule-pack order and lists the warnings they still raise (an `owner-pending` from Phase B in a Phase E/F check, say) as `prior_phase_findings`, tagged with their phase and counted as `prior_phase_warnings`. They do not change the result; the Markdown report lists them under "Open warnings from earlier phases".
- **Roadmap placement.** A Work Package goes under the Plateau it completes towards: the latest Plateau its Deliverables realize, or by which everything they realize has arrived. An element arrives in the first Plateau holding it other than the baseline (the first Plateau, when a later one exists and it holds no `new` element); an eliminated one in the Plateau after the last one holding it. Enhanced elements in the baseline no longer put Work Packages "Towards Baseline" (seen in `examples/messy-memo`, now fixed).
- **Attributes kept downstream.** Relationships may carry `attributes` too (key, contract, latency budget on a `flow`); `attributes` on either must be a mapping. The export writes them as `<properties>` with one property definition per key (`pd-attr-<key>`; named `attributes.<key>` where a key matches a built-in property). `render` writes `attributes.md` (every element and relationship attribute), shows `baseline_maturity` → `target_maturity` and other attributes in the capability map, adds a stage-attributes column to value streams that have them, and rule-pack catalog views take `{heading, attribute: <key>}` and `field: attributes` columns.
- Examples re-rendered and re-exported: both gain `attributes.md` and Objective `measures` properties; `messy-memo`'s roadmap places its Work Packages on their transition Plateaus.

## 0.6.0 - unreleased

Phases G (implementation governance) and H (architecture change management).

- **New skill `aea-phase-g-governance`.** Coaches an Implementation Governance document (new template `aea-implementation-governance`) through `bmad-facilitate`: architecture contracts for work packages, compliance assessments, dispensations and build-time change requests. It appends contract conditions and dispensations as Requirements and Constraints to `motivation.yaml`, and review milestones or remediation work to `implementation.yaml`, with `source` `Implementation Governance, <section>, <label>`; a change request that alters the target goes back to the phase that owns it.
- **New skill `aea-phase-h-change-mgmt`.** Coaches an Architecture Change Management review (new template `aea-change-management`): drift and value-realization observations, and each change request triaged as incremental evolution, a targeted update to the phase that owns it, or a new ADM cycle. It appends what the model must carry, with `source` `Change Management, <section>, <label>`.
- Vijay: new `IG` and `CM` menu items; knows Phases A to H are built; `RC` and `EX` offer `IG` and `CM`; a design decision on a work package in build comes back through `IG`. `{phase}` is unchanged, since Phases G and H add no layer. Routing gains a route for each.
- Rule pack 0.8.0 (167 rules: 103 verified, 64 house rules, 0 unverified). Phases `g` and `h` (implementation and motivation layers, Requirement and Constraint types, both append-only) with G45-G48: source tracing and question ownership for each. No new element or relationship rule. Phase A, C, D and E/F source patterns accept `Implementation Governance, <section>, <label>` and `Change Management, <section>, <label>`.
- No checker logic or model schema change: Phases G and H are rule-pack data. Module version 0.6.0. Evals for the two skills have not been run yet.

## 0.5.0 - 2026-12-07

Phases E and F (migration planning), governance and the handoff to solution design.

- **New skill `aea-phase-ef-migration`.** Coaches a Migration Plan (new template `aea-migration-plan`) through `bmad-facilitate` from the gap analysis of Phases B to D, then models it in a new layer, `implementation.yaml`: Plateaus (`pl-`), Gaps (`gap-`), Work Packages (`wp-`), Deliverables (`dlv-`) and Implementation Events (`iev-`), with `source` `Migration Plan, <section>, <label>`. It may append Requirements and Constraints to `motivation.yaml` and work-package `assignment`s to `business.yaml`, and changes nothing else. A business-only roadmap works from a Phase B model.
- **ARB Charter.** New template `aea-arb-charter`; `aea-preliminary` offers it once the principles are settled. A document only: it writes nothing to the model.
- **Vijay to Winston handoff.** Vijay hands one initiative (a Work Package, or a candidate roadmap component) to `bmad-agent-architect` with a context package from the model, in Party Mode when the scope boundary is contested; design decisions that change the enterprise come back to the owning aea phase. New `MP` menu item; `{phase}` is `ef` when `implementation.yaml` exists; routing knows Phases E and F and the handoff, and that Phases G and H are not built.
- Rule pack 0.7.0 (163 rules: 103 verified, 60 house rules, 0 unverified). New layer `implementation`. E43-E44 (Work Package, Gap) verified; E45-E47 (Plateau, Deliverable, Implementation Event) house rules. R63-R73 verified by practitioner review and a local Archi import of a throwaway smoke model (labels F1-F8, 0 validator errors). Phase `ef` with G37-G44, including G44 `change-delivered` (every new or enhanced element reached by a Work Package). Phase A, C and D source patterns accept `Migration Plan, <section>, <label>`. New view `work-packages.md`.
- **Checker (the contract amendment in `docs/design/aea-phase-ef-model-contract.md`).** Built-in views `roadmap.md` (Plateaus in order, Work Packages under the first Plateau they reach, in triggering order) and `gaps.md`, written only when the model holds Phase E/F elements. Generic checks gain `subject_gap` and, on `kind: reaches`, `max_steps`. Implementation elements are kept out of capability realization, motivation traces, candidate-roadmap grouping and gap consistency, so earlier views do not change. `model-schema.yaml` documents the implementation layer. The export needed no change and is now tested for it.
- `examples/messy-memo` goes on through Phases E and F from a Transformation Office note: Migration Plan, `implementation.yaml`, roadmap and gaps views, and a new export. Its earlier views are unchanged.
- `examples/northbridge-business-architecture` gains an ARB Charter and a business-only Migration Plan with `implementation.yaml`; its open questions gain owners; its Phase B views are unchanged byte for byte.
- Module version 0.5.0. Evals: `aea-phase-ef-migration` triggers and nine new routing-matrix rows.
- Eval gate (2026-12-07, Sonnet through the recorded harness; MyProjectA's installed skills with `skills/aea` overlaid, 37 skills):
  - `aea-phase-ef-migration` triggers, 3 runs per query: 14 of 15 pass, 0 unmeasured. Fails: "run a technology gap analysis from baseline to target hosting" (should not trigger; triggered 3 of 3).
  - Routing matrix, 1 run per query (a quick look, not settled): 88 of 91 pass, 0 unmeasured. Fails: "model our data centre nodes, devices and networks under the application architecture" (Phase C loaded instead of Phase D); "hand the KYC evidence store work package to the solution architect..." (Vijay loaded, but so did six other aea skills and `bmod-aea`); "draft an architecture review board charter with decision rights and review gates" (no skill loaded).

## 0.4.0 - 2026-12-05

Preliminary Phase: Architecture Principles (principles only).

- **New skill `aea-preliminary`.** Coaches an Architecture Principles document (new template `aea-architecture-principles`) through `bmad-facilitate`: each principle's statement, rationale and implications, precedence between principles, and who grants dispensations. It then writes each principle as a `Principle` in `motivation.yaml`, with `id` prefix `pr-`, a `source` of `Architecture Principles, <section>, PR<n>` (or the vision principle it restates, or `assumption`), and optionally `attributes: {principle_scope: architecture}` for principles that govern architecture work. It writes nothing else and changes no Phase A to D element. Enterprise-wide principles are kept apart from the principles an Architecture Vision states for one initiative; design principles for a single system go to Winston.
- Vijay: new `PR` menu item; `{phase}` is `preliminary` when only `motivation.yaml` exists; `RC` and `EX` offer `PR`; `GA` offers the next phase when only principles exist. The Preliminary Phase comes first when the enterprise has no agreed principles, but does not block Phase A.
- Rule pack 0.6.0 (139 rules: 90 verified, 49 house rules, 0 unverified). New phase `preliminary` (Motivation layer, Principle type only). G35-G36: Preliminary source tracing and question ownership (house rules). No new element or relationship rule: Principle (E08) and its links (R01-R05, R14-R16) were already in the pack. Phase A's `source_pattern`, `source_hint` and G10 accept `Architecture Principles, <section>, PR<n>`, so `check --phase a` stays clean once the Preliminary Phase has written.
- One view: `principles.md`, a catalog of every Principle with its source, the goals and outcomes it protects and the requirements and constraints that serve it.
- `examples/northbridge-business-architecture` gains the rendered `views/principles.md` for its two vision principles; its other views and its export are unchanged byte for byte.
- No checker logic or model schema change: the Preliminary Phase is rule-pack data. Framework tailoring and metamodel extensions (such as Capability Instance or Policy) are deferred. Module version 0.4.0; routing knows the Preliminary Phase.

## 0.3.0 - 2026-12-02

Phase D: Technology Architecture.

- **New skill `aea-phase-d-tech-arch`.** Coaches a Technology Architecture document (new template `aea-technology-architecture`) through `bmad-facilitate`, then models technology services, system software, nodes, devices, technology functions, artifacts, networks and paths in `technology.yaml`, and appends Requirements and Constraints to `motivation.yaml`. Gated on Phase C's model; sizing, configuration and product selection go to Winston.
- Vijay: new `TA` menu item; `{phase}` is `d` once `technology.yaml` exists; `GA` runs the Phase D gap analysis; `RC` and `EX` offer `TA`.
- Rule pack 0.5.0 (137 rules: 90 verified, 47 house rules, 0 unverified). E37-E42 map Device, Communication Network, Path, Artifact, Technology Interface and Technology Function (house rules). R53-R62 (technology assignment, service realization, artifact realization of applications and data, node composition and aggregation of devices, and Node and Technology Service realizing Requirement and Constraint) were signed off by practitioner review and a local Archi import (D1-D5, TA1-TA2); network and path links need no new rule, as R01 allows association. G30-G34: Phase D source tracing, question ownership, every Node hosts something, every Technology Service realized, every Application Component served.
- `phases.d`: Technology layer plus append-only Requirements and Constraints; no relationships outside its layers. Phase A's and Phase C's `source_pattern` and `source_hint` (and G10, G18) accept `Technology Architecture, <section>, <label>`, so `check --phase a` and `--phase c` stay clean once Phase D appends.
- Three views: `technology-portfolio.md`, `technology-application.md`, `deployment.md`.
- **Example** `examples/messy-memo/` extended through Phase D from the Head of Infrastructure's notes; its snapshot now records the model before Phase D.
- No checker logic changed: Phase D is rule-pack data. Module version 0.3.0; routing knows Phase D.
- Routing evals (bmad-eval, Sonnet, 3 runs per query): routing matrix 74/74 and the five trigger files 89/89 pass. Cross-skill near misses moved from the trigger files, where each skill runs alone and the nearest one always fires, into the routing matrix, where every skill is present. Vijay's skill now states that a single system's or platform's technical architecture is Winston's.

## 0.2.0 - 2026-12-02

Phase C: Information Systems Architecture, data and application together.

- **New skill `aea-phase-c-info-systems`.** Coaches an Information Systems Architecture document (new template `aea-information-systems-architecture`) through `bmad-facilitate`, then models Data Entities, data components, logical and physical applications, information system services, application functions, processes and interfaces, business support, data access and application ownership in `application.yaml`. Gated on Phase B's model; API, schema and database design go to Winston.
- Vijay: new `DA` menu item; `GA` runs the gap analysis for the latest phase reached (C or B); `{phase}` is `c` once `application.yaml` exists; `RC` and `EX` offer `DA`.
- Rule pack: G25 (every Application Interface composed by one Application Component) and G26-G29 (application behaviour may not realize business behaviour; the message names the route through a service), all house rules. 116 rules: 80 verified, 36 house rules, 0 unverified.
- Per-phase `source_pattern` and `source_hint` in the rule pack replace the checker's built-in Phase A citation check; Phase C cites `Information Systems Architecture, <section>, <label>`. Phase A's pattern also accepts a later phase's document for the Requirements and Constraints it appends.
- `snapshot` records relationships; `diff` reports `relationships_added` and `relationships_removed`, and with `--phase` `relationships_outside_phase`. A phase's `append_relationships` lets it add relationships outside its layers: Phase C may add `owns` associations to `business.yaml`.
- **Example renamed** from `examples/messy-memo-phase-a-to-b/` to `examples/messy-memo/`, and extended through Phase C from a messy CIO email.
- Module version 0.2.0; routing knows Phase C and sends API, schema and microservice design to Winston.

Earlier in 0.2.0 (increment 1): engine and rule pack for Phase C.

- Phase C + D model contract: `docs/design/aea-phase-c-d-model-contract.md`.
- **Rule pack renamed** from `togaf-archimate-rules.yaml` to `aea-rules.yaml` (path, `bmod.toml` scripts and `rule_pack` default, checker default, docs, tests, examples). Upgrading: point `modules.aea.rule_pack` in `_bmad/config.toml` at `{project-root}/_bmad/aea/scripts/aea-rules.yaml`, and rename any tailored copy you keep.
- **Clean-room rule metadata.** Each rule's specification `citation` is replaced by `rationale` (one sentence of engineering intent) and `verified_via` (`practitioner-review`, `archi-import` or `house-rule`); `id`, `status`, `verified_by` and `verified_on` are unchanged. The checker requires both, and rejects `citation` as an earlier schema, so a tailored copy needs the same edit. The repository no longer carries specification section references; README and NOTICE state trademark attribution and non-affiliation, and the skills use TOGAF® and ArchiMate® as adjectives only.
- Rule pack 0.4.0 (increment 1: 111 rules). Adds E32-E36 (data components; Application Interface, Function and Process), R39-R41 (application elements access Data Object), R42-R52 (application assignment, realization, composition, serving and flow; physical realizes logical Application Component; application and data realize Requirement and Constraint), and Phase C (G16-G24). R42-R52 were signed off by practitioner review and a local Archi import; Data Object realizing Data Object failed that check and stays out, and application behaviour realizing business behaviour is left out by house policy. `verified_via` takes one method or a list.
- Generic completeness checks (`kind: related`, `kind: reaches`) and generated views (top-level `views`: catalogs and matrices) configured in the rule pack; gap types per phase (`gap_types`).
- `--phase` accepts any phase the rule pack defines. `diff --phase` honours a phase's `types` and `append_only`, and reports `changed` and `changed_outside_phase`. Snapshots carry a per-element digest; older snapshots still diff.
- Export: `access: read | write | readwrite | access` on an access relationship becomes `accessType`; without it, the export is unchanged.
- Every written file is LF on every platform (views written on Windows were CRLF). The check report names the rule pack by file name, not path; the two example reports change in that line only.

## 0.1.0 (2026-12-01)

First release.

- Vijay, the Chief Enterprise Architect agent (menu: AV, BA, GA, RC, RR, EX).
- Phase A Architecture Vision and Statement of Architecture Work, through `bmad-facilitate` templates, seeding the motivation and strategy layers.
- Phase B Business Architecture: capability map, value streams and stages, ownership, motivation trace, gap analysis, ArchiMate Open Exchange XML export.
- Rule pack 0.3.0: 83 rules (66 verified against cited TOGAF 10 / ArchiMate 3.2 sections, 17 house rules, 0 unverified).
- `aea_model.py`: `check`, `trace`, `render`, `export`, `diff`, `snapshot`, `rules`, `schema`.
- Known limit: `trace` matches open decisions by label and count only.

---
name: aea-phase-c-info-systems
description: 'Builds TOGAF® Phase C information systems architecture, data and application together, as an ArchiMate® model. Use when the user says ''run phase C'', ''model our application portfolio'', ''map applications to data'', ''which applications support which processes'', ''who owns each application'', ''run an application gap analysis'' or ''check the application architecture against ArchiMate''. The platforms, nodes, devices and networks under the applications belong to Phase D.'
---
# Phase C: Information Systems Architecture

Act as the architect's Phase C partner: the user and the people they consult hold the knowledge of the application estate and its data; you hold the TOGAF® Phase C method and the craft of mapping TOGAF Content Metamodel entities to ArchiMate® 3.2 element types.

The outcome is an Information Systems Architecture document and the Application layer of the shared enterprise model, with views rendered from it including the gap analysis, an ArchiMate exchange file, and a passing check report. It is read by the Phase D work that builds on it, the architecture review board, solution architects and ArchiMate tooling, none of whom saw this conversation, so:

- every element carries its TOGAF entity type and where in the input it came from;
- every relationship is one the rule pack allows;
- every application supports a capability or business behaviour, and has exactly one owning Organization Unit or an open question about it naming who should decide;
- every information system service is realized by an application, function or process;
- every Data Entity holds business information Phase B named and is used by at least one application;
- whatever the input did not settle is an open question, not a guess.

Mark an element `source: assumption`, or a relationship `basis: inferred` (implied by the input) or `basis: assumed` (your judgement), only when the input does not state it, so reviewers can see what rests on inference.

## On activation

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).

1. Config: `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder --key core.active_initiative --key modules.aea.architecture_repository --key modules.aea.rule_pack`. Script not found, or no `modules.aea` values: BMad or the aea module is not set up here; offer the `bmad` skill's `setup aea`, installing `bmad` first if needed (`npx skills add bmad-code-org/BMAD-METHOD --skill bmad`), then run it again.
2. Customization: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key workflow`; on any other failure use `{skill-root}/customize.toml` as shipped and say the overrides were not applied. Run each entry of `{workflow.activation_steps_prepend}`, hold every entry of `{workflow.persistent_facts}` as fact for the run (`file:` entries are paths or globs under `{project-root}` to read), then run each entry of `{workflow.activation_steps_append}`.
3. Gate: Phase C builds on the business architecture. Without `{architecture_repository}/model/business.yaml`, stop and name Phase B, the `aea-phase-b-biz-arch` skill, as the step to run first. Otherwise run the Phase B check (`check --phase b`, as under "Check and close" below, without `--report`); if it reports errors, show them and ask whether to fix them in Phase B first or go on, because Phase C relationships will point at whatever is wrong there.
4. Before changing anything, save the model's state with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" snapshot --repository "{architecture_repository}" --out "{architecture_repository}/views/.snapshot.json"`.
5. When `model/application.yaml` already exists, this run refines a model: read `references/update.md` fully and follow it.

## The document

Have the `bmad-facilitate` skill coach the Information Systems Architecture rather than drafting it yourself. Invoke it with your stance, the intent, the user's inputs (application inventories, landscape notes, data descriptions, the Architecture Vision and the Phase B views) and the template `aea-information-systems-architecture`. The intent is create, update when the document exists, or validate when the user asks to review or check one; run it headless only when nobody is present to answer, since the coaching is the point. Mine the inputs and the existing model before asking anything; ask about the gaps a question or two at a time.

If `bmad-facilitate` is not installed, say so and offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-facilitate`.

## The model

Once the document meets its template's `done when` and the user has confirmed it (headless, meeting `done when` is the confirmation), write it into `{architecture_repository}/model/application.yaml` in the shape `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" schema` prints, which you read first. Write `type` as a TOGAF entity name from `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" rules --entities --rule-pack "{rule_pack}"`; before relating elements, list the relationships the pack allows with the same command without `--entities`, and use those rather than finding them by trial against the check.

Give each element a `source` citing the document section and label it came from (`Information Systems Architecture, Logical Applications, AP2`), a vision item (`Architecture Vision, Constraints, C1`), or `assumption`; the Phase C check holds every Phase C element to that form.

Model in this order, because each step relates to the one before:

1. **Data Entities** (Data Object), each realizing the Business Information it holds from Phase B. A Data Entity with no Phase B counterpart is an open question for the Phase B owner, not a new business element.
2. **Data components**: a Logical Data Component groups entities; a Physical Data Component is the store that holds it and specializes the logical one. Data never realizes data.
3. **Logical Application Components**: what the enterprise needs an application to do, named for that and free of product names.
4. **Physical Application Components**: the products or systems in the estate, each realizing the logical component it implements.
5. **Information System Services**: what applications offer the business, each realized by the application, function or process that delivers it.
6. **Application Functions and Processes**, only where the input names them: assigned from their component, realizing the services they deliver. Sequencing between Application Processes is solution design, and the checker rejects it.
7. **Application Interfaces**: named channels only (a mobile app, a branch workstation, a partner gateway), each composed by the one application that offers it and assigned to the services it exposes.
8. **Business support**: each service serves the Business Processes, Functions, Roles or Actors it supports, and applications realize the capabilities they deliver. Application behaviour never realizes business behaviour directly; the route goes through a service, and the checker rejects the shortcut.
9. **Data access**: which applications, functions and processes read or write each Data Entity, with `access: read | write | readwrite` where the input says, unset where it does not. When the input says how sensitive a Data Entity is, record `data_classification` (`public`, `internal`, `confidential` or `restricted`) and `pii: true` (unquoted) under its `attributes`, and a `trust_zone` on applications or Data Entities whose zone is stated; all three are optional, never guessed, and `check` validates them when present (`schema` errors, `sensitivity-attribute` warnings). `impact --target` reads them for its data lineage, PII exposure and trust zone crossings.
10. **Ownership**: one Organization Unit `owns` each application, as an `association` with label `owns` appended to `business.yaml`, since a relationship lives with its source. When the input leaves ownership unclear, add an open question `about` that application with the role that should decide; the check reports it as pending.
11. **Requirements and Constraints**: append new ones to `motivation.yaml`, related to the applications, services or data that realize them. Never change or remove a Phase A or B element: the vision and business architecture are signed off, so a conflict with them is a question for the user.
12. **Gaps**: set `gap` on each application, service and Data Entity from what the input says of baseline and target, with a `gap_note` on whatever is enhanced; leave it unset where the baseline is not described, and say so.

Stay at enterprise level. API contracts, schemas, database design, microservice boundaries and technology choices belong to solution architecture (Winston, `bmad-agent-architect`) and Phase D; record any the input raises as a Requirement or an open question rather than modelling them.

## Check and close

1. Check with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" check --repository "{architecture_repository}" --rule-pack "{rule_pack}" --phase c --report "{architecture_repository}/views/check-report.md"` and fix every error that is a modelling mistake. A `not-in-rule-pack` error on a relationship the user holds to be a valid ArchiMate 3.2 relationship is a gap in the rule pack, not the model: say so and leave it for them to add to the pack with its rationale and sign-off.
2. Render with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" render --repository "{architecture_repository}" --rule-pack "{rule_pack}"`, and export with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" export --format archimate-xml --repository "{architecture_repository}" --rule-pack "{rule_pack}"`. Point the user to `{architecture_repository}/views/diagrams.html`, which shows this phase's diagrams on one page. Point to `{architecture_repository}/views/portfolio-time.md` too: each application's TIME disposition (Tolerate, Invest, Migrate, Eliminate), derived from its `gap`, maturity, an optional `lifecycle` and its relationships, with the rule that decided it.
3. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" diff --repository "{architecture_repository}" --since "{architecture_repository}/views/.snapshot.json" --phase c`, and put to the user every entry under `added_outside_phase`, `changed_outside_phase` and `relationships_outside_phase`, since Phase C writes only the Application layer, appends Requirements and Constraints, and adds only `owns` links to the business layer.
4. Report where the document and model are, the check's counts and `gaps`, its `open_questions` with their owners, its `assumptions` and `relationship_assumptions`, and how many rules in the pack are not yet signed off. Name each group under "Candidate roadmap components" in `gap-analysis.md` as a work package and propose an order, with the reason for it, for the user to confirm.
5. Run `{workflow.on_complete}`.

The run is done when the document is settled, the check reports no errors or each remaining one has been put to the user, and the views and export are written.

To load your organisation's application or data reference model, set `workflow.persistent_facts`; to tailor the rules, point `modules.aea.rule_pack` at your own copy of the rule pack. Both go through the `bmad-customize` skill; if it is not installed, offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-customize`.

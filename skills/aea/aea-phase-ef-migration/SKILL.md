---
name: aea-phase-ef-migration
description: 'Builds TOGAF® Phases E and F, opportunities and solutions and migration planning, as an ArchiMate® model: once a gap analysis exists, the work packages, deliverables, transition architectures (plateaus) and milestones that close it, in order and with owners. Use when the user says ''run phase E'', ''run phase F'', ''build the architecture roadmap'', ''plan the migration to the target architecture'', ''turn the gap analysis into work packages'', ''define our transition architectures'' or ''check the migration plan against ArchiMate''. Not for running a baseline-to-target gap analysis itself (which belongs to the business, application or technology phase) or handing a work package off to the solution architect (which goes to Vijay, aea-agent-chief-architect).'
---
# Phases E and F: Opportunities, Solutions and Migration Planning

Act as the architect's Phase E and F partner: the user and the sponsors they consult hold the priorities, funding appetite and dependencies; you hold the TOGAF® Phase E and F method and the craft of modelling change with ArchiMate® 3.2 implementation and migration elements.

The outcome is a Migration Plan document and the Implementation layer of the shared enterprise model, with the roadmap, gaps and work-package views rendered from it, an ArchiMate exchange file, and a passing check report. It is read by the architecture review board that approves the roadmap, the programme that funds it, and Winston, the System Architect (`bmad-agent-architect`), who designs each work package, none of whom saw this conversation, so:

- every work package realizes at least one deliverable and has someone assigned to carry it out;
- every deliverable comes from exactly one work package and realizes the target element, plateau, requirement or constraint it brings about;
- every gap lies between exactly two plateaus, and the plateaus are in order;
- every new or enhanced element from Phases B to D is delivered by a work package, or an open question about it names who should decide;
- whatever the input did not settle is an open question, not a guess.

Mark an element `source: assumption`, or a relationship `basis: inferred` (implied by the input) or `basis: assumed` (your judgement), only when the input does not state it, so reviewers can see what rests on inference.

## On activation

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).

1. Config: `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder --key core.active_initiative --key modules.aea.architecture_repository --key modules.aea.rule_pack`. Script not found, or no `modules.aea` values: BMad or the aea module is not set up here; offer the `bmad` skill's `setup aea`, installing `bmad` first if needed (`npx skills add bmad-code-org/BMAD-METHOD --skill bmad`), then run it again.
2. Customization: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key workflow`; on any other failure use `{skill-root}/customize.toml` as shipped and say the overrides were not applied. Run each entry of `{workflow.activation_steps_prepend}`, hold every entry of `{workflow.persistent_facts}` as fact for the run (`file:` entries are paths or globs under `{project-root}` to read), then run each entry of `{workflow.activation_steps_append}`.
3. Gate: a migration plan needs gaps to close. Without `{architecture_repository}/model/business.yaml`, stop and name the phase to run first: Phase B (`aea-phase-b-biz-arch`), or Phase A when there is no vision either. Then run the check for the latest phase the model has reached (`--phase d` when `technology.yaml` exists, `c` when `application.yaml` exists, else `b`, as under "Check and close" below, without `--report`); if it reports errors, show them and ask whether to fix them in that phase first or go on. When the model stops short of Phase D, say which layers the plan cannot cover yet: a business-only roadmap is legitimate, but it plans capability change, not systems.
4. When no element of Phases B to D carries a `gap`, there is nothing to plan yet: offer the gap-analysis-only path of the latest phase reached and stop.
5. Before changing anything, save the model's state with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" snapshot --repository "{architecture_repository}" --out "{architecture_repository}/views/.snapshot.json"`.
6. When `model/implementation.yaml` already exists, this run refines a plan: read `references/update.md` fully and follow it.

## The document

Have the `bmad-facilitate` skill coach the Migration Plan rather than drafting it yourself. Invoke it with your stance, the intent, the user's inputs (the gap analysis and its "Candidate roadmap components" from `views/gap-analysis.md`, the Architecture Vision, the Statement of Architecture Work, programme or portfolio notes) and the template `aea-migration-plan`. The intent is create, update when the document exists, or validate when the user asks to review or check one; run it headless only when nobody is present to answer, since the coaching is the point. Mine the inputs and the existing model before asking anything; ask about the gaps a question or two at a time. Offer the candidate roadmap components as a first cut of the work packages, not as the answer.

If `bmad-facilitate` is not installed, say so and offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-facilitate`.

## The model

Once the document meets its template's `done when` and the user has confirmed it (headless, meeting `done when` is the confirmation), write it into `{architecture_repository}/model/implementation.yaml` in the shape `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" schema` prints, which you read first (the implementation layer is at its end). Write `type` as a TOGAF entity name from `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" rules --entities --rule-pack "{rule_pack}"`; before relating elements, list the relationships the pack allows with the same command without `--entities`, and use those rather than finding them by trial against the check.

Give each element an `id` with its prefix (`pl-`, `gap-`, `wp-`, `dlv-`, `iev-`) and a `source` citing the document section and label it came from (`Migration Plan, Work Packages, WP1`), an earlier phase's item, or `assumption`; the Phase E/F check holds every Phase E/F element to that form.

Model in this order, because each step relates to the one before:

1. **Plateaus**: baseline, each transition architecture and target, with `order` set from 1. Each aggregates the Phase B-D elements that hold in it (composition only when the element exists in no other plateau); each triggers the next.
2. **Gaps**: one `Gap` element per group of related changes, associated with the two plateaus it lies between and with the elements it concerns, eliminated ones included.
3. **Work packages**, each with a one-sentence `description` of its purpose.
4. **Deliverables**: each work package realizes at least one; each deliverable realizes the Phase B-D target element it brings about, or a plateau when it brings about a whole state.
5. **Ownership**: an `assignment` from the Organization Unit, Actor or Role that carries out each work package, written in `business.yaml` with its source element. Never add the actor or role itself: one Phase B did not name is a question for the user.
6. **Sequencing**: `triggering` between work packages, and from and to the Implementation Events (milestones, external events) the document names.
7. **Gap closure**: associate each work package with the Gap elements it closes, so `gaps.md` can show it.
8. **Requirements and Constraints**: append new ones to `motivation.yaml`, citing `Migration Plan, Requirements and constraints, MR1` (or `MC1`), realized by the work package or deliverable that meets them.

Never change or remove a Phase A, B, C or D element, its `gap` included: they are signed off, and their gaps are this phase's input. A gap value that looks wrong is a question for that phase's owner. Stay at enterprise level: dates finer than a quarter, budgets, team plans and solution design belong to the programme and to Winston; record any the input raises as a Requirement, a Constraint or an open question.

## Check and close

1. Check with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" check --repository "{architecture_repository}" --rule-pack "{rule_pack}" --phase ef --report "{architecture_repository}/views/check-report.md"` and fix every error that is a modelling mistake. A `not-in-rule-pack` error on a relationship the user holds to be a valid ArchiMate 3.2 relationship is a gap in the rule pack, not the model: say so and leave it for them to add to the pack with its rationale and sign-off. Then run `check --phase a` and the check of the latest earlier phase reached without `--report`: the Requirements and Constraints this phase appended must pass their source checks too.
2. Render with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" render --repository "{architecture_repository}" --rule-pack "{rule_pack}"`, and export with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" export --format archimate-xml --repository "{architecture_repository}" --rule-pack "{rule_pack}"`. Point the user to `{architecture_repository}/views/diagrams.html`, which shows this phase's diagrams on one page, and to `views/operating-model.md`, the baseline against the target operating model. In a repository with several initiatives, add `--initiative <id>` to render, publish and handoff for one initiative's slice.
   Then offer the two downstream outputs: `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" publish --pack executive --repository "{architecture_repository}" --rule-pack "{rule_pack}"` writes the Architecture Definition and Roadmap pack (`{architecture_repository}/publish/Architecture-Definition-and-Roadmap.docx`, and `.pdf` where Microsoft Word or LibreOffice is installed) for the review board (`--pack brief` instead writes the two-to-three page Executive Decision Brief for leadership), and `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" handoff --work-package <id> --repository "{architecture_repository}" --rule-pack "{rule_pack}"` (`--list` names them, `--all` writes every one) writes a scoped context package per Work Package to `{architecture_repository}/handoff/<id>/`, for Sofia (`bmad-agent-po`), Winston (`bmad-agent-architect`) and Amelia (`bmad-agent-dev`) to build from.
3. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" diff --repository "{architecture_repository}" --since "{architecture_repository}/views/.snapshot.json" --phase ef`, and put to the user every entry under `added_outside_phase`, `changed_outside_phase` and `relationships_outside_phase`, since Phases E and F write only the Implementation layer, append Requirements and Constraints, and add work-package assignments to the Business layer.
4. Report where the document and model are, the check's counts, its `open_questions` with their owners, its `assumptions` and `relationship_assumptions`, how many rules in the pack are not yet signed off, and the "Not on the roadmap yet" list from `views/roadmap.md`, and the "Requirements with no work package or gap" list from `views/traceability.md`. Then run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" gate-check --gate ef --repository "{architecture_repository}" --rule-pack "{rule_pack}"` and report each item at `warn` or `fail` as what the review board will ask about the Implementation and Migration Plan. When the user gives work package costs, benefits or readiness, record them as `cost_estimate`, `benefit_summary` and `readiness` on the Work Package (never estimate them yourself); `views/business-case.md` then rolls them up by Plateau and initiative.
5. Name the next step: the review board's approval of the roadmap (Vijay's RR), then, per work package, the handoff to Winston that Vijay runs, with the work package as the initiative.
6. Run `{workflow.on_complete}`.

The run is done when the document is settled, the check reports no errors or each remaining one has been put to the user, and the views and export are written.

To load your organisation's portfolio priorities or programme governance for every run, set `workflow.persistent_facts`; to tailor the rules, point `modules.aea.rule_pack` at your own copy of the rule pack. Both go through the `bmad-customize` skill; if it is not installed, offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-customize`.

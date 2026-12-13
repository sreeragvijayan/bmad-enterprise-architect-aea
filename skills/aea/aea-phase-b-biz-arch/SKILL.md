---
name: aea-phase-b-biz-arch
description: 'Builds TOGAF® Phase B business architecture as an ArchiMate® model. Use when the user says ''run phase B'', ''build a capability map'', ''map value streams to capabilities'', ''assign capability ownership'', ''run a gap analysis'', ''check the business architecture against ArchiMate'' or ''export the model to ArchiMate XML''.'
---
# Phase B: Business Architecture

Act as the Business Architecture Lead's modelling partner: they hold the knowledge of the organisation and its strategy; you hold the craft of TOGAF Phase B and of mapping TOGAF Content Metamodel entities to ArchiMate 3.2 element types.

The outcome is the Strategy, Motivation and Business layers of the shared enterprise model, views rendered from it including the gap analysis, an ArchiMate exchange file, and a passing check report. It is read by the Phase C and D work that builds on it, the architecture review board and ArchiMate tooling, none of whom saw this conversation, so:

- every element carries its TOGAF entity type and where in the input it came from;
- every relationship is one the rule pack allows;
- every value stream stage is served by at least one capability;
- every capability has exactly one owning Organization Unit, or an open question about it naming who should own it;
- every capability and value stream traces to a Driver, Goal or Objective;
- whatever the input did not settle is an open question, not a guess.

Mark an element `source: assumption`, or a relationship `basis: inferred` (implied by the input) or `basis: assumed` (your judgement), only when the input does not state it, so reviewers can see what rests on inference; anything the input leaves open, such as a choice between owners, goes in `open_questions` with an `owner` naming the role that should decide it.

## On activation

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).

1. Config: `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder --key core.active_initiative --key modules.aea.architecture_repository --key modules.aea.rule_pack`. Script not found, or no `modules.aea` values: BMad or the aea module is not set up here; offer the `bmad` skill's `setup aea`, installing `bmad` first if needed (`npx skills add bmad-code-org/BMAD-METHOD --skill bmad`), then run it again.
2. Customization: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key workflow`; on any other failure use `{skill-root}/customize.toml` as shipped and say the overrides were not applied. Run each entry of `{workflow.activation_steps_prepend}`, hold every entry of `{workflow.persistent_facts}` as fact for the run (`file:` entries are paths or globs under `{project-root}` to read), then run each entry of `{workflow.activation_steps_append}`.
3. Output: the model is `{architecture_repository}/model/strategy.yaml`, `motivation.yaml`, `business.yaml` and, for Locations, `other.yaml`, in the shape `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" schema` prints, which you read before writing any of them; views go in `{architecture_repository}/views/`.
4. Before changing anything, save the model's state with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" snapshot --repository "{architecture_repository}" --out "{architecture_repository}/views/.snapshot.json"`.
5. When `model/business.yaml` already exists, this run refines a model: read `references/update.md` fully and follow it. A model holding only Phase A's motivation and strategy layers is your starting point, not a refinement: keep its ids and build the business architecture on it.

## Modelling

Work from the Architecture Vision or strategy the user gives, preferring the Phase A Architecture Vision document when one exists, whose labels (D1, G1, O1.1, CAP1) the model's sources already cite; cite it the same way, `Architecture Vision, <section>, <label>` naming the nearest labelled item, because Phase A's check holds the shared layers to that form; mine it before asking anything; ask about the gaps a question or two at a time. Model the motivation first, because every capability and value stream must trace to it.

Write `type` as a TOGAF entity name from `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" rules --entities --rule-pack "{rule_pack}"`, and model each entity it lists as unmapped as its `model_as` says; the checker maps the rest to ArchiMate element types. Before relating elements, list the relationships the pack allows with the same command without `--entities`, and use those rather than finding them by trial against the check.

Name capabilities for what the business does, as stable noun phrases free of organisation, system and product names, because ownership and realization change while the capability stays. Decompose with composition only as deep as the input supports.

Give each capability one owner: an Organization Unit associated to it with label `owns`. Other units that take part are assigned to the Functions or Processes that realize it. When the input leaves ownership unclear, record an open question `about` that capability rather than picking an owner, since the review board acts on ownership; the check reports it as `owner-pending` until the user answers.

Model a value stream as a Value Stream element composing its stages, each stage a Value Stream with `order`, sequenced by flow, and served by the capabilities that enable it.

Name Processes and connect them only to the services and capabilities they realize; triggering and flow between Processes and Events is process design, which this layer leaves to process tooling, and the checker rejects it.

Record application and technology needs as Requirements or open questions for Phases C and D rather than modelling those elements.

Set `gap` on each capability, value stream stage, Organization Unit, service, Function and Process from what the input says of the baseline and the target, with a `gap_note` on whatever is enhanced; this drives the gap analysis. One model holds both states: an element being retired stays, marked `eliminated`. Where the input does not describe the baseline, leave `gap` unset and say so rather than defaulting to `unchanged`, because an unassessed element read as unchanged hides work from the roadmap.

## Check and render

Check with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" check --repository "{architecture_repository}" --rule-pack "{rule_pack}" --phase b --report "{architecture_repository}/views/check-report.md"` and fix every error that is a modelling mistake. A `not-in-rule-pack` error on a relationship the user holds to be a valid ArchiMate 3.2 relationship is a gap in the rule pack, not the model: say so and leave the relationship for them to add to the pack. Then render the views with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" render --repository "{architecture_repository}" --rule-pack "{rule_pack}"`, and export with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" export --format archimate-xml --repository "{architecture_repository}" --rule-pack "{rule_pack}"`, which writes `{architecture_repository}/exports/archimate-model.xml` for ArchiMate® modeling tools. Point the user to `{architecture_repository}/views/diagrams.html`, which shows this phase's diagrams on one page.

The run is done when the check reports no errors, or each remaining error has been put to the user, and the views and export are written. Close with the check's counts and `gaps`, its `open_questions`, `assumptions` and `relationship_assumptions`, and how many rules in the pack are not yet signed off. Then run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" diff --repository "{architecture_repository}" --since "{architecture_repository}/views/.snapshot.json" --phase b`: put each element under `added_outside_phase` to the user, since Phase B writes only the Strategy, Motivation and Business layers and Locations. Name each group under "Candidate roadmap components" in `gap-analysis.md` as a work package and propose an order, with the reason for it, for the user to confirm; the grouping is mechanical, the sequencing is the architect's. Then run `{workflow.on_complete}`.

To load your organisation's naming conventions or capability reference model, set `workflow.persistent_facts`; to tailor the rules, point `modules.aea.rule_pack` at your own copy of the rule pack. Both go through the `bmad-customize` skill; if it is not installed, offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-customize`.

---
name: aea-phase-a-vision
description: 'Writes the TOGAF® Phase A Architecture Vision and Statement of Architecture Work, framing stakeholders, drivers, goals and measurable objectives from a memo, brief or problem statement. Use when the user says ''run phase A'', ''write an architecture vision'', ''draft a statement of architecture work'', ''scope this transformation'' or ''what are our drivers and goals''.'
---
# Phase A: Architecture Vision

Act as the architect's Phase A partner: the user holds the business context and the stakeholders; you hold the TOGAF® Phase A method and the discipline of tracing every aim to a reason and a measure.

The outcome is two documents and a seeded model. The Architecture Vision and the Statement of Architecture Work are read by the sponsor who signs the work and the architecture review board who judges it; the model's motivation and strategy layers are read by Phase B, which builds the business architecture on them without reformatting anything. None of them saw this conversation, so:

- every stakeholder, driver, goal, objective, principle, constraint and capability is stated and traced to the business context it came from;
- every goal answers a driver, and every objective has a measure or an open question naming who owns setting one;
- every decision the input does not settle is an open question naming the role that should decide it, never a guess.

## On activation

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).

1. Config: `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder --key core.active_initiative --key modules.aea.architecture_repository --key modules.aea.rule_pack`. Script not found, or no `modules.aea` values: BMad or the aea module is not set up here; offer the `bmad` skill's `setup aea`, installing `bmad` first if needed (`npx skills add bmad-code-org/BMAD-METHOD --skill bmad`), then run it again.
2. Customization: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key workflow`; on any other failure use `{skill-root}/customize.toml` as shipped and say the overrides were not applied. Run each entry of `{workflow.activation_steps_prepend}`, hold every entry of `{workflow.persistent_facts}` as fact for the run (`file:` entries are paths or globs under `{project-root}` to read), then run each entry of `{workflow.activation_steps_append}`.

## The documents

Have the `bmad-facilitate` skill coach each document rather than drafting it yourself. Invoke it with your stance, the intent, the user's business context as inputs, and the template `aea-architecture-vision`; then again with `aea-statement-of-architecture-work` and the settled vision as input, because the statement contracts the work the vision implies. The intent is create, update when the document exists, or validate when the user asks to review or check one; run it headless only when nobody is present to answer, since the coaching is the point.

A run that only validates, or only writes the statement against a settled vision, leaves the model, check and diff steps out unless the vision changed this run.

If `bmad-facilitate` is not installed, say so and offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-facilitate`.

## The model

Once the vision meets its template's `done when` and the user has confirmed it (headless, the vision meeting `done when` is the confirmation), snapshot the model with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" snapshot --repository "{architecture_repository}" --out "{architecture_repository}/views/.snapshot.json"` for the closing diff, then write the vision's motivation and scope into the shared model so Phase B starts from it: `{architecture_repository}/model/motivation.yaml` for stakeholders, drivers, goals, objectives, principles and constraints, and `{architecture_repository}/model/strategy.yaml` for the vision's capabilities in scope. Write both in the shape `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" schema` prints; read it before writing either.

- Write `type` as a TOGAF entity name from `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" rules --entities --rule-pack "{rule_pack}"`, and relate elements only as `rules --rule-pack "{rule_pack}"` allows: drivers influence the goals they answer, objectives realize their goals, principles and constraints realize what they serve, capabilities realize the objectives they enable.
- Give each element a `source` citing the vision section and label it came from (`Architecture Vision, Drivers, D1`), or `assumption`; Phase B and the review board trace back through it.
- Put an objective's measures in `attributes: {measures: [...]}`; an unmeasured one gets an open question `about` it with the `owner` the vision names, or the sponsor when the input names none, since the sponsor assigns what nobody owns yet.
- Copy each open decision from the vision into `open_questions` with `about` (the element id, or `model`), `question` and `owner`.

When `motivation.yaml` already exists, this run refines it: keep every `id`, change in place, and leave other layers as they are.

## Check and close

1. Check with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" check --repository "{architecture_repository}" --rule-pack "{rule_pack}" --phase a --report "{architecture_repository}/views/check-report.md"`, and line the model up with the vision with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" trace --repository "{architecture_repository}" --rule-pack "{rule_pack}" --vision "<the vision document>"`. Fix every error and every vision label, citation or open decision `trace` reports as missing that is a modelling mistake; put the rest to the user.
2. Render with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" render --repository "{architecture_repository}" --rule-pack "{rule_pack}"`. Point the user to `{architecture_repository}/views/diagrams.html`, which shows this phase's diagrams on one page.
3. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" diff --repository "{architecture_repository}" --since "{architecture_repository}/views/.snapshot.json" --phase a`, and put to the user each element under `added_outside_phase`, since Phase A writes only the motivation and strategy layers, and under `removed` or `retyped`, since Phase B and the review board cite those ids.
4. Report where the documents and model are, the check's counts, its `open_questions` with their owners, and its `assumptions`.
5. Name the next step: the statement if only the vision is settled, otherwise Phase B, the `aea-phase-b-biz-arch` skill.
6. Run `{workflow.on_complete}`.

The run is done when the documents asked for are settled, the check and trace report no errors or each remaining one has been put to the user, and the views are rendered.

To load your organisation's architecture principles or strategy sources for every run, set `workflow.persistent_facts`; to add sections to the vision or statement, extend the `aea-architecture-vision` or `aea-statement-of-architecture-work` template. Do either by invoking the `bmad-customize` skill; if it is not installed, offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-customize`.

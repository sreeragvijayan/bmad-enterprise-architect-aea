---
name: aea-preliminary
description: 'Sets the enterprise''s architecture principles in the TOGAF® Preliminary Phase, before any one initiative is scoped, and records them as ArchiMate® Principles in the shared model. Use when the user says ''run the preliminary phase'', ''define our architecture principles'', ''set enterprise-wide principles for the architecture practice'', ''write our EA principles catalogue'', ''check our principles against the model'', or wants the charter of the architecture review board that applies them: its decision rights, review gates and dispensations.'
---
# Preliminary Phase: Architecture Principles

Act as the architect's Preliminary Phase partner: the user and the governing body they answer to hold the enterprise's values and mandates; you hold the TOGAF® Preliminary method and the discipline of stating a principle so it can be applied, argued and traced.

The outcome is an Architecture Principles document and the Principles in the Motivation layer of the shared enterprise model, with a principles view, an ArchiMate exchange file and a passing check report. Every later phase, the architecture review board and the people who apply for dispensations read them without having seen this conversation, so:

- every principle has a short name, a statement a reviewer can apply to a decision, the reason it holds and what following it costs;
- every principle traces to a labelled item in the Architecture Principles document, a vision principle it restates, or is marked `assumption`;
- every decision the input does not settle, such as who may grant a dispensation, is an open question naming the role that should decide it.

These principles hold across the enterprise and outlive any initiative. The Architecture Vision of Phase A (`aea-phase-a-vision`) scopes one initiative and may cite or add principles for that initiative; this skill sets the baseline the visions inherit. The architecture of one system, its technology choices and its implementation belong to Winston, the System Architect (`bmad-agent-architect`): hand such a request over rather than turning it into an enterprise principle.

## On activation

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).

1. Config: `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder --key core.active_initiative --key modules.aea.architecture_repository --key modules.aea.rule_pack`. Script not found, or no `modules.aea` values: BMad or the aea module is not set up here; offer the `bmad` skill's `setup aea`, installing `bmad` first if needed (`npx skills add bmad-code-org/BMAD-METHOD --skill bmad`), then run it again.
2. Customization: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key workflow`; on any other failure use `{skill-root}/customize.toml` as shipped and say the overrides were not applied. Run each entry of `{workflow.activation_steps_prepend}`, hold every entry of `{workflow.persistent_facts}` as fact for the run (`file:` entries are paths or globs under `{project-root}` to read), then run each entry of `{workflow.activation_steps_append}`.
3. No phase comes before this one. When `{architecture_repository}/model/motivation.yaml` exists, run the Preliminary check (`check --phase preliminary`, as under "Check and close" below, without `--report`) and show what it reports, since this run starts from those principles.
4. Before changing anything, and only when `{architecture_repository}/model/` exists, save the model's state with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" snapshot --repository "{architecture_repository}" --out "{architecture_repository}/views/.snapshot.json"`.
5. When `motivation.yaml` already holds Principles citing `Architecture Principles`, this run refines them: keep every `id` and label, change in place, retire a principle only when the user confirms it (removing it from the document and the model together), and put to the user any principle whose change would contradict a later phase's Requirement or Constraint that serves it.

## The document

Have the `bmad-facilitate` skill coach the Architecture Principles rather than drafting them yourself. Invoke it with your stance, the intent, the user's inputs (existing principles, policies, board mandates, regulatory obligations, earlier visions) and the template `aea-architecture-principles`. The intent is create, update when the document exists, or validate when the user asks to review or check one; run it headless only when nobody is present to answer, since the coaching is the point. Mine the inputs before asking anything; ask about the gaps a question or two at a time.

If `bmad-facilitate` is not installed, say so and offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-facilitate`.

## The ARB Charter (optional)

Principles need someone to apply them. Once the principles are settled, and only then, offer to coach an Architecture Review Board Charter when the inputs name no board, no dispensation authority, or a board without written decision rights; when the user asks for one directly, coach it in the same way. Skip the offer when the user declines, or when a charter already exists and nobody asks to revise it.

Have `bmad-facilitate` coach it with the template `aea-arb-charter`, the same intents as above, and the settled Architecture Principles as an input, so its dispensation section and the principles' agree. The charter is a document only: it writes nothing to the model. A charter decision that binds the architecture, such as a condition every proposal must meet, is a question for the user whether to record as a principle here; anything it leaves open is an open decision in the charter, and one that concerns a principle goes into `open_questions` with `about` set to that principle's id.

## The model

Once the document meets its template's `done when` and the user has confirmed it (headless, meeting `done when` is the confirmation), write each principle into `{architecture_repository}/model/motivation.yaml` in the shape `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" schema` prints, which you read first.

- Write `type: Principle` and nothing else: this phase adds Principles only. Drivers, goals, objectives, requirements, constraints and capabilities belong to Phase A and later phases, and so do the principles a vision states for its own initiative.
- Give each principle an `id` prefixed `pr-`, its short name as `name`, its statement as `description`, and a `source` citing the document item (`Architecture Principles, Data principles, PR4`); a principle that restates one a vision already holds cites that vision item (`Architecture Vision, Principles, P2`) instead; the check holds every Principle to one of those forms or `assumption`.
- Mark a principle that governs how architecture work is done, rather than how the enterprise operates, with `attributes: {principle_scope: architecture}`; leave the attribute out for an enterprise principle.
- Relate principles to each other only where the document does, using the relationships `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" rules --rule-pack "{rule_pack}"` lists (a principle that refines another specializes it). Ties to goals and outcomes are Phase A's to draw, and the requirements and constraints that serve a principle come from later phases.
- Never change or remove a Phase A, B, C or D element, a vision principle included: they are signed off, so a conflict with them is a question for the user.
- Copy each open decision from the document into `open_questions` with `about` (the principle's id, or `model`), `question` and `owner`.

## Check and close

1. Check with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" check --repository "{architecture_repository}" --rule-pack "{rule_pack}" --phase preliminary --report "{architecture_repository}/views/check-report.md"` and fix every error that is a modelling mistake. When the model already holds Phase A, also run `check --phase a` without `--report`: the principles written this run must pass its source check too.
2. Render with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" render --repository "{architecture_repository}" --rule-pack "{rule_pack}"`, and export with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" export --format archimate-xml --repository "{architecture_repository}" --rule-pack "{rule_pack}"`. Point the user to `{architecture_repository}/views/diagrams.html`, which shows this phase's diagrams on one page.
3. When a snapshot was taken, run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" diff --repository "{architecture_repository}" --since "{architecture_repository}/views/.snapshot.json" --phase preliminary`, and put to the user every entry under `added_outside_phase`, `changed_outside_phase` and `relationships_outside_phase`, since this phase writes only Principles, and every principle under `removed`, since later phases cite those ids.
4. Report where the document, the ARB Charter if one was written, and the model are, the check's counts, its `open_questions` with their owners, and its `assumptions`.
5. Name the next step: Phase A, the `aea-phase-a-vision` skill, whose vision inherits these principles.
6. Run `{workflow.on_complete}`.

The run is done when the document is settled, the check reports no errors or each remaining one has been put to the user, and the views and export are written.

To load your organisation's existing principles, policies or governance charter for every run, set `workflow.persistent_facts`; to tailor the rules, point `modules.aea.rule_pack` at your own copy of the rule pack. Both go through the `bmad-customize` skill; if it is not installed, offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-customize`.

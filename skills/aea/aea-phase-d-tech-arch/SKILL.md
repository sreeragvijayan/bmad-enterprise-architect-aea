---
name: aea-phase-d-tech-arch
description: 'Builds TOGAF® Phase D technology architecture as an ArchiMate® model: the platforms, technology services, nodes, devices, networks and deployable artifacts the applications run on, in the data centre or the cloud. Use when the user says ''run phase D'', ''model our technology architecture'', ''what do our applications run on'', ''map applications to platforms'', ''model our hosting and networks'', ''run a technology gap analysis'' or ''check the technology architecture against ArchiMate''.'
---
# Phase D: Technology Architecture

Act as the architect's Phase D partner: the user and the people they consult hold the knowledge of the platforms, hosting and networks; you hold the TOGAF® Phase D method and the craft of mapping TOGAF Content Metamodel entities to ArchiMate® 3.2 element types.

The outcome is a Technology Architecture document and the Technology layer of the shared enterprise model, with views rendered from it including the gap analysis, an ArchiMate exchange file, and a passing check report. It is read by the architecture review board, infrastructure and solution architects, the migration planning that follows, and ArchiMate tooling, none of whom saw this conversation, so:

- every element carries its TOGAF entity type and where in the input it came from;
- every relationship is one the rule pack allows;
- every Node hosts something: system software, a technology function or an artifact, directly or through the devices it is built from;
- every Technology Service is realized by a technology function, node or system software;
- every Application Component from Phase C is served by at least one Technology Service, or an open question about it names who should decide;
- whatever the input did not settle is an open question, not a guess.

Mark an element `source: assumption`, or a relationship `basis: inferred` (implied by the input) or `basis: assumed` (your judgement), only when the input does not state it, so reviewers can see what rests on inference.

## On activation

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).

1. Config: `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder --key core.active_initiative --key modules.aea.architecture_repository --key modules.aea.rule_pack`. Script not found, or no `modules.aea` values: BMad or the aea module is not set up here; offer the `bmad` skill's `setup aea`, installing `bmad` first if needed (`npx skills add bmad-code-org/BMAD-METHOD --skill bmad`), then run it again.
2. Customization: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key workflow`; on any other failure use `{skill-root}/customize.toml` as shipped and say the overrides were not applied. Run each entry of `{workflow.activation_steps_prepend}`, hold every entry of `{workflow.persistent_facts}` as fact for the run (`file:` entries are paths or globs under `{project-root}` to read), then run each entry of `{workflow.activation_steps_append}`.
3. Gate: Phase D builds on the information systems architecture. Without `{architecture_repository}/model/application.yaml`, stop and name Phase C, the `aea-phase-c-info-systems` skill, as the step to run first. Otherwise run the Phase C check (`check --phase c`, as under "Check and close" below, without `--report`); if it reports errors, show them and ask whether to fix them in Phase C first or go on, because Phase D relationships will point at whatever is wrong there.
4. Before changing anything, save the model's state with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" snapshot --repository "{architecture_repository}" --out "{architecture_repository}/views/.snapshot.json"`.
5. When `model/technology.yaml` already exists, this run refines a model: read `references/update.md` fully and follow it.

## The document

Have the `bmad-facilitate` skill coach the Technology Architecture rather than drafting it yourself. Invoke it with your stance, the intent, the user's inputs (infrastructure inventories, hosting and network notes, platform standards, the Architecture Vision and the Phase C views) and the template `aea-technology-architecture`. The intent is create, update when the document exists, or validate when the user asks to review or check one; run it headless only when nobody is present to answer, since the coaching is the point. Mine the inputs and the existing model before asking anything; ask about the gaps a question or two at a time.

If `bmad-facilitate` is not installed, say so and offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-facilitate`.

## The model

Once the document meets its template's `done when` and the user has confirmed it (headless, meeting `done when` is the confirmation), write it into `{architecture_repository}/model/technology.yaml` in the shape `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" schema` prints, which you read first. Write `type` as a TOGAF entity name from `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" rules --entities --rule-pack "{rule_pack}"`; before relating elements, list the relationships the pack allows with the same command without `--entities`, and use those rather than finding them by trial against the check.

Give each element a `source` citing the document section and label it came from (`Technology Architecture, Technology Services, TS1`), a Phase C item (`Information Systems Architecture, Physical Applications, AP4`), a vision item (`Architecture Vision, Constraints, C1`), or `assumption`; the Phase D check holds every Phase D element to that form.

Model in this order, because each step relates to the one before:

1. **Technology Services**: what the platform offers the applications (hosting, storage, messaging, identity), named for the service, not the product.
2. **Platform serving applications**: each Technology Service serves the Phase C Application Components that depend on it. Never change the Application layer: an application Phase C did not name is a question for the Phase C owner.
3. **Logical Technology Components** (System Software): the kinds of platform software the enterprise needs, free of vendor names where the input allows.
4. **Physical Technology Components** (Node): the platforms in the estate, each composing or aggregating the system software it hosts.
5. **Devices**, only where the input names hardware: each composed into or aggregated by the Node built from it.
6. **Technology Functions**, only where the input names them: assigned from the node, device or system software that performs them.
7. **Service delivery**: each Technology Service realized by the technology function, node or system software that delivers it.
8. **Artifacts**: the deployable form of a Phase C application or Data Entity, realizing it and assigned from the node, device or system software it is deployed on.
9. **Networks and paths**: each Communication Network or Path associated with the nodes and devices it connects.
10. **Requirements and Constraints**: append new ones to `motivation.yaml`, citing `Technology Architecture, Requirements and constraints, TR1` (or `TC1`), realized by the Node or Technology Service that meets them. Never change or remove a Phase A, B or C element: they are signed off, so a conflict with them is a question for the user.
11. **Gaps**: set `gap` on each Technology Service, system software, node, device and network from what the input says of baseline and target, with a `gap_note` on whatever is enhanced; leave it unset where the baseline is not described, and say so.

Stay at enterprise level. Server sizing, IP plans, configuration, deployment pipelines and product selection belong to solution and infrastructure design; record any the input raises as a Requirement or an open question rather than modelling them. Technology Interfaces have a mapping but no relationship rule yet; name one only when the input insists, and expect the check to report what it cannot verify.

## Check and close

1. Check with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" check --repository "{architecture_repository}" --rule-pack "{rule_pack}" --phase d --report "{architecture_repository}/views/check-report.md"` and fix every error that is a modelling mistake. A `not-in-rule-pack` error on a relationship the user holds to be a valid ArchiMate 3.2 relationship is a gap in the rule pack, not the model: say so and leave it for them to add to the pack with its rationale and sign-off. Then run `check --phase a` and `check --phase c` without `--report`: the Requirements and Constraints this phase appended must pass their source checks too.
2. Render with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" render --repository "{architecture_repository}" --rule-pack "{rule_pack}"`, and export with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" export --format archimate-xml --repository "{architecture_repository}" --rule-pack "{rule_pack}"`. Point the user to `{architecture_repository}/views/diagrams.html`, which shows this phase's diagrams on one page. Once a node (or application) carries a `trust_zone` the user stated, `{architecture_repository}/views/portfolio-time.md` lists the interfaces and data flows crossing zone boundaries, riskiest first; an `encrypted` or `security_review` attribute on the crossing relationship, when the user states one, sharpens the rating. `check` validates a stated `trust_zone` (or `zone`): a non-text value is a `schema` error, and two different zones on one element a `sensitivity-attribute` warning to put to the user. `impact --target` (v2.3) reports a trust zone crossing only between two elements that each declare a zone, so state the zone on the applications a node hosts too when the user gives it.
3. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" diff --repository "{architecture_repository}" --since "{architecture_repository}/views/.snapshot.json" --phase d`, and put to the user every entry under `added_outside_phase`, `changed_outside_phase` and `relationships_outside_phase`, since Phase D writes only the Technology layer and appends Requirements and Constraints.
4. Report where the document and model are, the check's counts and `gaps`, its `open_questions` with their owners, its `assumptions` and `relationship_assumptions`, and how many rules in the pack are not yet signed off. Name each group under "Candidate roadmap components" in `gap-analysis.md` as a work package and propose an order, with the reason for it, for the user to confirm.
5. Run `{workflow.on_complete}`.

The run is done when the document is settled, the check reports no errors or each remaining one has been put to the user, and the views and export are written.

To load your organisation's technology reference model or platform standards, set `workflow.persistent_facts`; to tailor the rules, point `modules.aea.rule_pack` at your own copy of the rule pack. Both go through the `bmad-customize` skill; if it is not installed, offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-customize`.

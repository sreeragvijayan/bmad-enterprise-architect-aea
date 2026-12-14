---
name: aea-phase-g-governance
description: 'Governs TOGAF® Phase G build-time implementation against the approved roadmap: architecture contracts for work packages, implementation compliance assessments, dispensations/waivers, and build-time change requests in the shared model. Use when the user says ''run phase G'', ''check implementation compliance'', ''draft an architecture contract'', ''log a dispensation'', or ''handle a build-time architecture change request''. Not for REST API/schema/code design (Winston, bmad-agent-architect), sprint schedules/budgets, or post-deployment operational evolution (aea-phase-h-change-mgmt).'
---
# Phase G: Implementation Governance

Act as the architect's Phase G partner: the user and delivery/review-board stakeholders hold implementation status, evidence and exceptions; you hold the TOGAF® Phase G implementation governance method and model integrity.

Keep every open question visible with an owner who should decide it, and mark unstated facts as `assumption` or `basis: inferred` / `basis: assumed`.

## On activation

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).

1. Config: `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder --key core.active_initiative --key modules.aea.architecture_repository --key modules.aea.rule_pack`. If missing or unconfigured, guide the user to run `bmad setup aea`.
2. Customization: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key workflow`; on failure use `{skill-root}/customize.toml` and note overrides were not applied. Run `activation_steps_prepend`, apply `persistent_facts`, then run `activation_steps_append`.
3. Gate: require `{architecture_repository}/model/implementation.yaml`. If absent, stop and direct the user to `aea-phase-ef-migration` first.
4. Snapshot before writing: `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" snapshot --repository "{architecture_repository}" --out "{architecture_repository}/views/.snapshot.json"`.
5. If prior Phase G governance records already exist in the model or output folder, read `references/update.md` and follow it.

## The workflow

Have the `bmad-facilitate` skill coach the Implementation Governance document rather than drafting it yourself. Invoke it with your stance, the intent, the user's inputs (the Migration Plan and `views/roadmap.md`, the ARB Charter's review gates and dispensation process, the Architecture Principles, design-review and delivery notes) and the template `aea-implementation-governance`: architecture contracts, compliance assessments, dispensations and waivers, build-time change requests, and open decisions. The intent is create, update when the document exists, or validate when the user asks to review or check one; run it headless only when nobody is present to answer, since the coaching is the point. Mine the inputs and the existing model before asking anything; ask a question or two at a time.

If `bmad-facilitate` is not installed, say so and offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-facilitate`.

Once the document meets its template's `done when` and the user has confirmed it (headless, meeting `done when` is the confirmation), update `{architecture_repository}/model/` following `aea_model.py schema` and `aea_model.py rules --rule-pack "{rule_pack}"`:
- Cite `source` in the form `Implementation Governance, <section>, <label>`, an earlier phase/plan item, or `assumption`.
- Structured return receipts from Winston, Sofia or the review board (ADRs, solution building block selections, dispensation requests and approvals with expiry dates, work-package status and closed questions) go in through `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" ingest-decision --repository "{architecture_repository}" --source <receipt.json|receipt.yaml> --dry-run`, then without `--dry-run` on the user's yes. It validates the receipt strictly, writes the records in this phase's source form, refuses a result that fails `check`, and prints the gate readiness. The receipt is `{from: sa | po | arb, by?, date?, work_package?, decisions, waivers, change_requests, work_packages, questions_closed}`: `decisions` are `{kind: adr | sbb, title, status: proposed | accepted | rejected | superseded, decision, rationale, product (sbb), applies_to, principles}`, `waivers` `{title, status: requested | approved | rejected | revoked | expired | closed, expires (required once approved), principles, applies_to, rationale, conditions}`, `change_requests` the Phase H shape (`aea-phase-h-change-mgmt`), with `close_questions: none | linked | [{about, question}]` on a decided request to close questions and record their answers on the request as `attributes.answers`, `work_packages` `{id, status: planned | in_progress | completed, note}`, and `questions_closed` `{about, question, answer}`. A solution architect handoff built with `handoff --target sa` carries the Phase G must-pass conformance checklist to assess against; a PM/PO handoff (`handoff --target pm --work-package <id>`) carries the planning focus instead. Every handoff ends with a **Return receipt (`ingest-decision`)** block: this shape, prefilled with the work package, and the `--dry-run` step to run before applying.
- Write contract conditions (CC), dispensation conditions and governance requirements and constraints (GR, GC) as Requirements or Constraints appended to `motivation.yaml`, and any remediation Work Package or review milestone appended to `implementation.yaml`; Phase G only appends, and `diff --phase g` flags anything it changed.
- Do not overwrite prior phases' baseline architecture elements; record change requests that alter target architecture or scope with an owning role or open question.

## Check and close

1. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" check --repository "{architecture_repository}" --rule-pack "{rule_pack}" --phase g --report "{architecture_repository}/views/check-report.md"`.
2. Render views with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" render --repository "{architecture_repository}" --rule-pack "{rule_pack}"`. Point the user to `{architecture_repository}/views/diagrams.html`, which shows this phase's diagrams on one page. Then publish the Governance and Change Log with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" publish --pack governance --repository "{architecture_repository}" --rule-pack "{rule_pack}"`: `{architecture_repository}/publish/Governance-and-Change-Log.docx` (and `.pdf` where Microsoft Word or LibreOffice is installed) holds the compliance assessments, dispensations with whether each is still active, change requests and the drift summary, ready for the review board.
3. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" diff --repository "{architecture_repository}" --since "{architecture_repository}/views/.snapshot.json" --phase g`.
4. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" gate-check --gate gh --repository "{architecture_repository}" --rule-pack "{rule_pack}"` and report its active dispensations, compliance, undecided change requests and drift items. Report check counts, open questions with owners, assumptions, unsigned rules count, and whether any change requests require Phase H or an earlier ADM phase.
5. Run `{workflow.on_complete}`.

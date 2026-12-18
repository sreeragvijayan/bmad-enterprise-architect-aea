---
name: aea-phase-h-change-mgmt
description: 'Manages TOGAF® Phase H post-deployment architecture evolution: monitors operational drift and value realization, triages change requests, and determines when changes require a new ADM cycle in the shared model. Use when the user says ''run phase H'', ''architecture change management'', ''review architecture drift'', ''assess value realization'', or ''triage an architecture change request''. Not for active build-time work packages (aea-phase-g-governance), greenfield visioning (aea-phase-a-vision), or code/API design (Winston, bmad-agent-architect).'
---
# Phase H: Architecture Change Management

Act as the architect's Phase H partner: the user and operational/business stakeholders bring real-world drift, performance/value signals and change requests; you hold the TOGAF® Phase H change management method and model traceability.

Keep open questions explicit with an owner, and mark unstated facts as `assumption` or `basis: inferred` / `basis: assumed`.

## On activation

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).

1. Config: `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder --key core.active_initiative --key modules.aea.architecture_repository --key modules.aea.rule_pack`. If missing or unconfigured, guide the user to run `bmad setup aea`.
2. Customization: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key workflow`; on failure use `{skill-root}/customize.toml` and note overrides were not applied. Run `activation_steps_prepend`, apply `persistent_facts`, then run `activation_steps_append`.
3. Gate: require `{architecture_repository}/model/`. If missing, stop and guide the user to run earlier ADM phases first.
4. Snapshot before writing: `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" snapshot --repository "{architecture_repository}" --out "{architecture_repository}/views/.snapshot.json"`.
5. If prior Phase H change reviews already exist, read `references/update.md` and follow it.

## The workflow

Have the `bmad-facilitate` skill coach the Architecture Change Management review rather than drafting it yourself. Invoke it with your stance, the intent, the user's inputs (the model's views, the Architecture Vision's goals and outcomes, the Migration Plan, Phase G's governance records, operational, value and strategy notes) and the template `aea-change-management`: drift and value-realization observations, change-request triage (incremental evolution, a targeted update to the phase that owns it, or the trigger for a new ADM cycle), and open decisions. The intent is create, update when the document exists, or validate when the user asks to review or check one; run it headless only when nobody is present to answer, since the coaching is the point. Mine the inputs and the existing model before asking anything; ask a question or two at a time. When a change request names an element in the model, run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" impact <element-id> --repository "{architecture_repository}" --rule-pack "{rule_pack}" --format md` (add `--initiative <id>` when the change belongs to one initiative, `--depth <n>` to keep it close) and give the coach its summary: the capabilities, value streams and services, processes, channels, applications, data, technology and trust zones, work packages and plateaus the change reaches upstream and downstream. When a request applies to several elements, or touches security or personal data, also run `impact --target <id[,id...]> --format md` (v2.3) on its `applies_to` elements: it follows the same dependency direction as the single-element form to three hops (`--max-depth <n>`) and sorts what it reaches into direct, indirect, potential and unknown impact, with the trust zone crossings it traverses, the data lineage and PII exposure, and the processes and ADRs affected; an affected ADR may need `review_required`. Both forms read direction the same way (v2.6), but say which one a finding came from. Both read the model as it is; an unknown id exits 2 (for `--target`, only when no id is known), so check the id with the user rather than guessing one.

If `bmad-facilitate` is not installed, say so and offer `npx skills add bmad-code-org/BMAD-METHOD --skill bmad-facilitate`.

Once the document meets its template's `done when` and the user has confirmed it (headless, meeting `done when` is the confirmation), update `{architecture_repository}/model/` following `aea_model.py schema` and `aea_model.py rules --rule-pack "{rule_pack}"`:
- Cite `source` as `Change Management, <section>, <label>`, an earlier artifact/item, or `assumption`.
- Write change requirements and constraints (HR, HC) as Requirements or Constraints appended to `motivation.yaml`; Phase H only appends, and `diff --phase h` flags anything it changed. A change triaged as a targeted update goes to the phase that owns it (PR, AV, BA, DA, TA, MP or IG), and a new ADM cycle starts from `aea-phase-a-vision`; neither is written here.
- Record open questions with owners whenever a change trigger or boundary decision is unresolved.

## Change requests intake

Change requests that arrive from Winston, Sofia or the review board, or that the review triages, are written through `ingest-decision`, never by hand. Put them in a receipt (JSON or YAML) with `from: sa | po | arb` (and optional `by`, `date`, and a top-level `work_package` default) and a `change_requests` list, one entry per request:

```yaml
from: arb
date: 2026-12-12
change_requests:
  - title: Add sanctions screening to KYC
    kind: incremental          # incremental | targeted_update | new_cycle (simplification and re-architecting are accepted)
    status: approved           # raised (default) | under_review | approved | rejected | deferred | implemented
    rationale: New regulator guidance.
    driver: drv-regulation     # Driver id(s)
    work_package: wp-kyc       # Work Package id(s); the top-level work_package when absent
    applies_to: [app-kyc, cap-kyc]  # any element ids
    close_questions: linked    # none (default) | linked | [{about, question, answer?}]; decided requests only
```

`close_questions` settles open questions with the decision, and only on a decided request (`approved`, `rejected` or `implemented`): `linked` closes every open question linked to this change request (its `change_request` field, an `about` naming the CR's id or ref, or a `CR<n>` cited in the question text), and a list closes the questions it names by `about` and `question`, each with its own `answer` or, without one, the request's `rationale`. Each closed question is removed from the model's `open_questions` and its answer kept on the change request as `attributes.answers` (`question`, `answer`, `closed_on`, `closed_by`; a later answer to the same question replaces it). A status only moves forward: `raised` → `under_review` → `approved`, `rejected` or `deferred`, `deferred` → `under_review`, `approved` → `implemented`; `rejected` and `implemented` are final.

Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" ingest-decision --repository "{architecture_repository}" --rule-pack "{rule_pack}" --source <receipt> --dry-run`, walk the user through the records and the YAML diff, and run it again without `--dry-run` on their yes. Each request becomes a Requirement in `motivation.yaml` sourced `Change Management, Change requests, CR<n>`, numbered after the CRs already in the model, with association links from it to its drivers (`driven by`), work packages (`implemented by`) and `applies_to` elements (`applies to`); `kind`, `status`, `rationale` and who raised or decided it, and when, are its attributes. An `id` is optional (`req-cr-<title>` otherwise); a later receipt naming the same id or title updates the record's status and kind and adds any new links, so a request raised in one review is decided in the next. Validation is strict: an unknown key, kind or status, or an id that is not in the model or not of the type named, refuses the whole receipt and writes nothing; so does a merged model that would fail `check`. Run `impact` (`impact --target` with every `applies_to` id for a request that spans several) on the elements a request applies to before triaging it, and keep `raised` or `under_review` requests open in the change management document: `gate-check --gate gh` warns on them as undecided. Every handoff (`handoff --target ba | pm` guardrails, and `--target sa | pm` or default work-package handoffs) ends with a **Return receipt (`ingest-decision`)** block showing this receipt shape and the `--dry-run` step, so change requests come back in a form this step can ingest.

## Drift and attribution

ADRs in the model are re-reviewed, not silently kept: `diff --since <snapshot>` and `pr-check --baseline <snapshot.json>` raise `adr-review-required` when an element an accepted ADR governs changes materially, and `check` does once its `review_date` passes. Move each flagged ADR to `review_required`, then with the user to `reaffirmed`, `superseded` or `deprecated`. `evidence-stale` findings are facts to re-verify, not to re-date.

Monitor drift from both sides. Against the code, run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" audit --repository "{architecture_repository}" --rule-pack "{rule_pack}" --format md` (`--workspace <dir>` when the codebase is elsewhere): `unmodeled-service`, `contract-drift`, `iac-drift`, `trust-zone-violation` and `stale-work-package` findings are change-request candidates to triage, and a `trust-zone-violation` error is never deferred silently. In the model, tag each element or relationship changed under a change request with `change_ref: CR<n>` (top level or under `attributes`); `snapshot` keeps it, and `diff --phase h` adds `change_attribution`, splitting what changed outside this phase's scope into CR-attributed items (with a tally per change request) and unattributed drift. Use `--format md` (or `text`) and `--out` to keep the report. Unattributed drift needs a change request or a return to its owning phase. Value realization reads `check` too: `flow-hop-budget` warns when a chain of `flow` relationships exceeds the `latency_budget` its element or first flow states, and `dispensation-expired` and `dispensation-unratified` flag `DSn` dispensations to renew, ratify or revoke.

## Check and close

1. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" check --repository "{architecture_repository}" --rule-pack "{rule_pack}" --phase h --report "{architecture_repository}/views/check-report.md"`.
2. Render views with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" render --repository "{architecture_repository}" --rule-pack "{rule_pack}"`. Point the user to `{architecture_repository}/views/diagrams.html`, which shows this phase's diagrams on one page, and, once the model holds a change request, to `{architecture_repository}/views/change-requests.md`: every change request, open or active first, then implemented or rejected, each with its kind, status, drivers, work packages, applies-to elements and an **Open Questions & Answers** column (linked open questions with their owners, and the answers recorded in `attributes.answers`). Then publish the Governance and Change Log with `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" publish --pack governance --repository "{architecture_repository}" --rule-pack "{rule_pack}"`: `{architecture_repository}/publish/Governance-and-Change-Log.docx` (and `.pdf` where Microsoft Word or LibreOffice is installed) holds the compliance assessments, dispensations with whether each is still active, change requests and the drift summary, ready for the review board.
3. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" diff --repository "{architecture_repository}" --since "{architecture_repository}/views/.snapshot.json" --phase h --format md`, and report its `change_attribution` counts: CR-attributed items per change request, and the unattributed drift.
4. When the review confirms a Plateau or an initiative is delivered and operating, offer to make it the new baseline: run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" promote --repository "{architecture_repository}" --rule-pack "{rule_pack}" --dry-run` with `--plateau <id>` and/or `--initiative <id>`, put the plan (`baseline`, `retired`, `relationships_removed`, `held_back`) to the user, and only on their yes run it again without `--dry-run`. It archives the model to `{architecture_repository}/history/pre-promote-<timestamp>/` first, refuses to write a model that would fail `check`, and marks the initiative `completed` in `manifest.yaml`. Then render again and point the user to `{architecture_repository}/views/operating-model.md`.
5. Run `uv run "{project-root}/_bmad/aea/scripts/aea_model.py" gate-check --gate gh --repository "{architecture_repository}" --rule-pack "{rule_pack}"` and report its failing and warning items. Report check counts, open questions with owners, assumptions, unsigned rules count, and recommended next ADM phase or action.
6. Run `{workflow.on_complete}`.

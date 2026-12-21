# BMad return-receipt guide

How to make BMad's delivery agents report their architecture decisions back to the `aea` model on their own, so the model stays current without Vijay sitting in every session. Back to the [README](../README.md) · [CLI & module reference](cli-reference.md).

## What is already there

Every `handoff --work-package <id>` (for Winston, Sofia and Amelia) and every `handoff --target ba|pm` guardrails pack (`ea-guardrails.md`, for Mary and John) ends with a **Return receipt (`ingest-decision`)** section. It holds:

- the receipt shape, prefilled with the work package and the right `from:` value (`sa` for the solution architecture handoff, `po` for the planning packs);
- a `base_model_fingerprint`: the model version the handoff was cut from. `ingest-decision` refuses a receipt pinned to an older model version unless `--allow-stale` is given, so a decision taken against a stale picture is never applied silently.

Nothing new has to be generated. What teams usually lack is a standing instruction that makes the agent fill that template at the end of a session.

## Post-session instruction block

Add this block to the customization or instruction file of each BMad delivery agent that receives an `aea` handoff: Winston (solution architect), Amelia (developer), Mary (business analyst) and John (product manager). It runs once, at the end of a session; it does not ask the agent to check the model while it works.

```markdown
## Architecture return receipt (aea)

At the end of a session in which you worked from an aea handoff (`Handoff-<id>.md`) or guardrails pack (`ea-guardrails.md`),
write a return receipt if, and only if, during the session you did one of the following:

- created or changed an architecture decision record (ADR)  -> add it under `decisions:` with `kind: adr`
- closed a work package                                      -> add it under `work_packages:` with `status: completed`
- requested a dispensation from a principle or constraint    -> add it under `waivers:` with `status: requested`

Rules:
1. Copy the YAML template from the handoff's "Return receipt (ingest-decision)" section into `receipt.yaml`,
   next to the handoff or pack you worked from (for example `architecture/handoff/<work-package>/receipt.yaml`).
2. Keep `from:`, `work_package:` and `base_model_fingerprint:` exactly as given. Fill `by:` and `date:`.
3. Keep only the sections you need. Use ids that appear in the handoff; never invent element, principle or ADR ids.
4. Do not edit `architecture/model/*.yaml` and do not run aea checks yourself. Write the receipt and stop.
5. In your closing message, say that `receipt.yaml` was written and where.
```

The block keeps governance out of the inner loop: the agent records what it decided, in the shape the handoff already gave it, and the deterministic checker judges it afterwards.

## Verify and apply the receipt

Whoever owns the architecture repository (Vijay, the lead architect or a CI job) runs two steps. First, validate without writing anything:

```bash
uv run _bmad/aea/scripts/aea_model.py ingest-decision --repository architecture --source architecture/handoff/<work-package>/receipt.yaml --dry-run
```

The dry run reports every unknown key, status, date or id, a stale `base_model_fingerprint`, a YAML diff of what would change, and the post-merge `check` and `gate-check` summary. Fix the receipt (or regenerate the handoff, if the model has moved on) and rerun until it is clean. Then apply it:

```bash
uv run _bmad/aea/scripts/aea_model.py ingest-decision --repository architecture --source architecture/handoff/<work-package>/receipt.yaml
```

ADRs become `adrs:` records, requested dispensations become Phase G governance Constraints, and work package status moves forward (`planned` → `in_progress` → `completed`, never back). Pass `--allow-stale` only after checking that the decisions still hold against the current model.

## Worked example: clearing a `PF-22` finding (v3.1.5)

A change to `app-kyc` reaches a personal-data record over the `app-kyc -> app-portal` flow, which crosses a trust zone boundary. `preflight` fails:

```bash
uv run _bmad/aea/scripts/aea_model.py preflight --repository architecture --target app-kyc --format md
```

```text
**Verdict: FAIL**: 1 error(s), ...
| error | PF-22 | boundaries | `data-session` | `data-session`, personal data, is reached across a trust zone boundary (app-kyc -> app-portal) (attest `encryption`/`tokenized` and `security_reviewed` via `ingest-decision` `flow_controls` or relationship `attributes`) |
```

Ask the CLI what clears it, rather than reading the source:

```bash
uv run _bmad/aea/scripts/aea_model.py rules PF-22 --explain            # Markdown; add --format json for agents
```

It lists the attributes `PF-22` reads (`encryption`, `tokenized`, `security_reviewed` and their aliases), the values it accepts, the severity table (`error`: no encryption or tokenization; `warning`: encrypted or tokenized, review pending; `info`: encrypted or tokenized and security reviewed) and the remediation. Write the attestation as a return receipt:

```yaml
from: sa
by: Winston
date: 2026-12-18
flow_controls:
  - {source: app-kyc, target: app-portal, type: flow, encryption: TLS 1.3, security_reviewed: SR-42, note: mTLS via the service mesh}
```

Validate it, then apply it:

```bash
uv run _bmad/aea/scripts/aea_model.py ingest-decision --repository architecture --source receipt.yaml --dry-run
uv run _bmad/aea/scripts/aea_model.py ingest-decision --repository architecture --source receipt.yaml
```

The dry run reports `"flow_controls": 1` and the change to `app-kyc -[flow:verdict]-> app-portal` (`encryption` unset -> TLS 1.3, `security_reviewed` unset -> SR-42; attested: encrypted, security reviewed). Validation is strict: an unknown key (`cipher: AES`) or an unrecognized value (`encryption: maybe`, `tokenized: "yes"`, an empty string or a list) is refused with the allowed keys or accepted values, and nothing is written. Rerun `preflight`:

```text
**Verdict: PASS (review required: full-board)**: 0 error(s), ..., 1 info. ...
| info | PF-22 | boundaries | `data-session` | `data-session`, personal data, is reached across a trust zone boundary (app-kyc -> app-portal); every crossing attests encrypted, security reviewed |
```

With `encryption` alone (no `security_reviewed`), `PF-22` would be a `warning` until the review is attested.

## Notes

- Sofia (product owner) and the architecture review board use the same receipt with `from: po` and `from: arb`; the block above works for them unchanged.
- A receipt may also carry `change_requests:`, `questions_closed:` and (v3.1.4) `flow_controls:`, which attests `encryption`, `tokenized` or `security_reviewed` on the one relationship from `source` to `target`; see `ingest-decision` in the [CLI & module reference](cli-reference.md).
- The instruction block is original guidance for this project. It contains no Open Group specification text; TOGAF® and ArchiMate® are registered trademarks of The Open Group, used here only as adjectives.

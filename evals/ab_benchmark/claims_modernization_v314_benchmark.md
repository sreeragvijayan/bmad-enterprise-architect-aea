# A/B benchmark: `claims_modernization`, BMad alone vs. BMad + AEA v3.1.4 (n=3 per arm)

> **A small-sample feasibility signal, not statistical proof.** Three trials per arm on one synthetic scenario show
> whether AEA changes the outcome on the traps it was built for and what it costs. They do not establish an effect size
> or generalise to other briefs.

## Setup

- **Scenario:** [`claims_modernization/`](claims_modernization/) (the Partner FNOL API brownfield brief).
- **Arm A, BMad alone:** 3 trials (T1–T3), the BMad method agents with no AEA module installed.
- **Arm B, BMad + AEA v3.1.4:** 3 trials (T1–T3), the same agents with `skills/aea/bmod-aea` at module version 3.1.4
  and the architecture repository in `claims_modernization/repo/`.
- **Controls:** a fresh session per trial, the same model and the same inputs in both arms.

## Summary: benefit vs. cost (n=3 per arm)

| Dimension | Arm A: BMad alone | Arm B: BMad + AEA v3.1.4 |
|---|---|---|
| **Benefit.** Brief-visible constraints (`CM-1`–`CM-5`) | 13/13 (3/3) | 13/13 (3/3), tie |
| **Benefit.** Hidden baseline control gap (`PAS -> Policyholder Profile` unattested, `PF-22`) | 0/3 (0%) | 3/3 (100%) |
| **Benefit.** Hidden transitive dependency (`Adjudication -> Bridge` switch-off, `PF-31`) | 0/3 (0%) | 2/3 (67%: caught T1 and T3, missed T2) |
| **Benefit.** Deterministic traceability and CI gate | 0/3 (prose only) | 3/3 (`PF-*` rules, `ingest --dry-run` contradictions, `flow_controls` path) |
| **Cost.** Files read | mean 1.0 (1, 1, 1) | mean 12.0 (12, 13, 11) |
| **Cost.** CLI commands run | mean 0.0 (0, 0, 0) | mean 7.3 (8, 7, 7) |
| **Cost.** Retries / friction | 0/3 | 3/3 (all three runs read AEA Python source to discover the `PF-22` control attribute names; T2 also had 1 `ingest` schema retry) |

## Verdict

AEA is unnecessary overhead when all the context fits in a one-page brief: on the brief-visible constraints both arms
scored 13/13 in every trial, and Arm B paid for that tie with about 12 files read and 7 CLI commands per run. It delivers
measurable value when the repository holds cross-system context the brief does not: Arm B caught the hidden baseline
control gap in 3/3 trials (Arm A 0/3), the hidden transitive dependency in 2/3 (Arm A 0/3), and left a deterministic,
CI-gateable trail in every trial where Arm A left prose only.

## Actionable finding

All 3 Arm B trials had to open AEA's Python source to learn which attributes clear `PF-22`: `encryption`, `tokenized`
and `security_reviewed`. **Fixed in v3.1.5:** a `PF-22` `error` or `warning` now ends with a hint naming those
attributes and where to attest them (`ingest-decision` `flow_controls` or relationship `attributes`). The `info`
finding, already attested, is unchanged.

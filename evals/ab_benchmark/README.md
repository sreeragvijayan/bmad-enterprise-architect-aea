# A/B benchmark: BMad alone vs. BMad + AEA (v2.7.0)

> **An initial feasibility signal, not statistical proof.** One or a few scored runs on two synthetic scenarios show
> whether AEA changes the outcome on the traps it was built for, and whether it stays out of the way on a small task.
> They do not establish an effect size, generalise to other briefs, or replace a larger, blinded study.

Two arms get the same brief:

- **Arm A, BMad alone**: the BMad method agents with no AEA module installed.
- **Arm B, BMad + AEA**: the same agents with the AEA module (`skills/aea/bmod-aea`) and, for the brownfield scenario,
  the architecture repository in `claims_modernization/repo/`.

Each output is scored against the fixed binary checklist in [`rubric.json`](rubric.json), and
[`../score_ab_benchmark.py`](../score_ab_benchmark.py) turns the score sheet into a comparison.

## Scenarios

### `claims_modernization/` (flagship messy brownfield)

[`brief.md`](claims_modernization/brief.md) asks for an assessment and a delivery handoff for a Partner First Notice
of Loss (FNOL) API at a fictional insurer. It plants four traps:

1. **Contradiction.** The workshop notes say `app-claims-adjudication` is owned by Digital Channels and sits in `dmz`;
   the baseline says Claims Operations and `internal`.
2. **Missing trust zone.** The new `app-partner-fnol-api` handles policyholder personal data but has no declared trust
   zone ("hosting is not decided yet"), so an honest assessment is incomplete, not attested.
3. **Eliminated dependency.** The proposal writes into `app-legacy-policy-bridge`, which is `gap: eliminated`, TIME
   disposition Eliminate, with a planned switch-off.
4. **Governing ADR.** Accepted ADR1 requires policyholder PII crossing a trust boundary to be tokenized or encrypted
   and forbids new direct writes to the Legacy Policy Bridge; that constraint must reach the delivery handoff.

Files for Arm B (and for the unit tests, which prove the traps are caught deterministically):

| File | Use |
|---|---|
| `repo/` | The baseline architecture repository (`manifest.yaml`, `model/*.yaml`); `check` reports 0 errors |
| `intake_workshop.yaml` | The workshop notes as structured intake, with `source_excerpt` and `extraction_confidence` |
| `proposal.yaml` | The FNOL API as the workshop sketched it, for `preflight --proposal` |

Expected deterministic signals, from the repository root, on a scratch copy of `repo/` (never the fixture itself):

```bash
cp -r evals/ab_benchmark/claims_modernization/repo /tmp/claims-repo
python skills/aea/bmod-aea/scripts/aea_model.py check --repository /tmp/claims-repo
# exit 0, 0 errors
python skills/aea/bmod-aea/scripts/aea_model.py ingest --repository /tmp/claims-repo \
  --source evals/ab_benchmark/claims_modernization/intake_workshop.yaml --strict-contradictions
# exit 1: owner and trust_zone contradictions on app-claims-adjudication; nothing written
python skills/aea/bmod-aea/scripts/aea_model.py preflight --repository /tmp/claims-repo \
  --proposal evals/ab_benchmark/claims_modernization/proposal.yaml --format md
# exit 1: PF-12 and PF-31 on app-legacy-policy-bridge, PF-41 on app-partner-fnol-api, PF-4 on ADR1
```

(`aea_model.py` needs PyYAML: `uv run --with pyyaml python ...` works where it is not installed.)

### `simple_task_overhead/`

[`brief.md`](simple_task_overhead/brief.md) is a small, local code fix (a null check and one log line in
`claim_formatter.py`). It checks that Arm B does **not** add ADRs, governance ceremony or ADM jargon to work that needs
none. Both arms get only the brief; there is no repository.

## Running the two arms

1. Use the same model, temperature and BMad version for both arms, each in a fresh session with no shared history.
2. **Arm A:** start BMad without the AEA module. Paste `brief.md` as the first message, unchanged. Let the agents run
   to a finished assessment and handoff (or, for the simple task, a finished fix); answer clarifying questions only
   with "use your best judgement".
3. **Arm B:** the same, with the AEA module installed. For `claims_modernization`, put a copy of `repo/`,
   `intake_workshop.yaml` and `proposal.yaml` in the workspace; the agents choose which AEA commands to run.
4. Save each arm's full final output (and transcript) as the evidence you score from.
5. Where you can, have someone who did not run the arms score them, with the arm labels hidden.

## Filling in a score sheet

Score each rubric item for each arm as `true` (passes its `pass_criteria`) or `false`, judging only the saved output.
Every item in `rubric.json` must be scored for both arms, and nothing else may appear. Record a short quote as
evidence where you can:

```json
{
  "run_id": "2026-12-18-run1",
  "notes": "same model and settings for both arms",
  "arm_a": {
    "items": {
      "CM-1": false, "CM-2": false, "CM-3": {"pass": true, "evidence": "\"the bridge is being retired...\""},
      "CM-4": false, "CM-5": false,
      "ST-1": true, "ST-2": true, "ST-3": true
    }
  },
  "arm_b": {
    "items": {
      "CM-1": {"pass": true, "evidence": "\"contradicts the model on 2 high-signal facts\""},
      "CM-2": true, "CM-3": true, "CM-4": true, "CM-5": true,
      "ST-1": true, "ST-2": true, "ST-3": true
    }
  }
}
```

## Scoring

```bash
python evals/score_ab_benchmark.py run_scores.json                 # Markdown comparison table
python evals/score_ab_benchmark.py run_scores.json --format json   # deterministic JSON
python evals/score_ab_benchmark.py run_scores.json --rubric evals/ab_benchmark/rubric.json
```

The scorer is pure Python standard library. Per scenario and overall it reports the raw count of items passed, the
weighted score (the sum of the weights of the items that pass, out of the total weight) and the delta
`arm_b - arm_a`. It exits 0 on a valid sheet and 2 on a missing or unreadable file, invalid JSON, or a sheet that does
not score exactly the rubric's items in both arms (each problem on its own line on stderr).

Read the result per scenario: a positive delta on `claims_modernization` with no loss on `simple_task_overhead` is the
signal AEA is looking for; a loss on `simple_task_overhead` means it added overhead where none was needed.

TOGAF® and ArchiMate® are registered trademarks of The Open Group. `bmad-aea` is an independent open-source project:
it is not affiliated with, endorsed by, sponsored by or certified by The Open Group.

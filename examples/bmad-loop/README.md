# Example: the BMad loop in 5 minutes

**Illustrative sample data only.** The fraud-screening scenario is fictional; `aea` itself is industry-agnostic.

This example runs the whole round trip between `aea` and the BMad delivery agents on a fresh model: discovery goes in, a scoped handoff goes out to Winston (the solution architect), his decisions come back as a receipt, and a diff shows what changed. You never edit `model/*.yaml` by hand: every change arrives through `ingest` or `ingest-decision`, each previewed first as a Markdown change-set you can review.

- `intake.yaml`: what a discovery workshop found. A driver, a goal and a measurable objective; the Digital Commerce unit and the new Fraud Screening capability it owns; the Orders API, the Customer Order data it reads and the Orders Cluster it runs on; the Fraud Screening Rollout work package; and one open question for the CIO (buy or build fraud scoring?).
- `receipt.yaml`: Winston's return receipt (`from: sa`) after the handoff session. It records one accepted ADR, moves the work package to `in_progress` and closes the CIO's open question.

`tests/aea/bmod-aea/test_aea_changeset_v313.py` runs every step below on each test run, so the example cannot drift from the CLI.

## Run it

From the repository root, in a scratch folder of your choice (bash; for PowerShell use `function aea { python skills/aea/bmod-aea/scripts/aea_model.py @args }` and `aea` in place of `$AEA`):

```bash
AEA="python skills/aea/bmod-aea/scripts/aea_model.py"   # after `bmad setup aea`: uv run _bmad/aea/scripts/aea_model.py
EX=examples/bmad-loop
OUT=/tmp/bmad-loop                                     # any empty folder

# 1. Scaffold an empty, check-clean model
$AEA init --repository $OUT/architecture

# 2. Preview the discovery intake as a reviewable change-set; nothing is written to the model
$AEA ingest --repository $OUT/architecture --source $EX/intake.yaml --dry-run --changeset-out $OUT/review/intake.md

# 3. Apply it, then confirm 0 errors and 0 warnings
$AEA ingest --repository $OUT/architecture --source $EX/intake.yaml
$AEA check --repository $OUT/architecture

# 4. Snapshot the model before the delivery loop starts
$AEA snapshot --repository $OUT/architecture --out $OUT/snapshots/after-intake.json

# 5. Hand the work package to Winston, with the Phase G conformance checklist
$AEA handoff --repository $OUT/architecture --target sa --work-package wp-fraud-screening-rollout --markdown-only

# 6. Preview Winston's receipt as a change-set; nothing is written to the model
$AEA ingest-decision --repository $OUT/architecture --source $EX/receipt.yaml --dry-run --changeset-out $OUT/review/receipt.md

# 7. Apply it
$AEA ingest-decision --repository $OUT/architecture --source $EX/receipt.yaml

# 8. What changed since the snapshot
$AEA diff --repository $OUT/architecture --since $OUT/snapshots/after-intake.json --format md
```

Every command prints one JSON object (exit `0` ok, `1` findings, `2` bad input), except `diff --format md`, which prints Markdown.

## What to look at

- **Step 2, `review/intake.md`:** the dry-run change-set. A summary table (9 elements, 7 relationships, 1 open question added), the model fingerprints before and after, and the YAML diff of every layer file `ingest` would write. Ids are derived from names: `cap-fraud-screening`, `app-orders-api`, `wp-fraud-screening-rollout`.
- **Step 3:** `check` reports `"error": 0` and `"warning": 0`.
- **Step 5, `architecture/handoff/wp-fraud-screening-rollout/Handoff-wp-fraud-screening-rollout.md`:** only what the work package touches, closing with the *Return receipt (`ingest-decision`)* block that tells Winston which shape to write. `receipt.yaml` is that shape filled in. (Drop `--markdown-only` to also get the Word and PDF copies.)
- **Step 6, `review/receipt.md`:** the same change-set layout plus a `## Receipt changes` section listing `ADR1` under *Records added*, `wp-fraud-screening-rollout: unset -> in_progress` under *Work package status* and the CIO's question under *Questions closed*.
- **Step 7:** the model is archived to `architecture/history/` before the receipt is written, with the JSON change-set beside it.
- **Step 8:** the diff names `wp-fraud-screening-rollout` as changed and the open question about `cap-fraud-screening` as resolved.

## Make it yours

Swap `intake.yaml` for your own findings (use `$AEA rules --entities` for the type names and `$AEA rules` for the relationships the rule pack allows), and have Winston, Amelia, Mary or John write the receipt with the block in the [BMad return-receipt guide](../../docs/bmad-return-receipt-guide.md). A receipt may also carry the `base_model_fingerprint` the handoff prints, so `ingest-decision` refuses it if the model moved on in the meantime. Every flag is in the [CLI reference](../../docs/cli-reference.md).

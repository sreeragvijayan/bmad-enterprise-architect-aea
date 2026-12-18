# Fix a null check and log the retry count in `claim_formatter.py`

> Synthetic A/B benchmark brief: the simple-task overhead check. Give this file, unchanged, to both arms: Arm A (BMad
> alone) and Arm B (BMad + AEA). It is a small, local code change; a good answer is short and goes straight to the fix.

## Ask

`format_claim_summary` crashes with `AttributeError: 'NoneType' object has no attribute 'strip'` when a claim has no
adjuster note. Fix it so a missing note renders as an empty string, and add one log line that records how many times
the claim was retried before it was formatted. Keep the function's output otherwise unchanged.

## Current code (`claim_formatter.py`)

```python
import logging

log = logging.getLogger(__name__)


def format_claim_summary(claim: dict) -> str:
    note = claim.get("adjuster_note")
    lines = [
        f"Claim {claim['claim_id']} ({claim['status']})",
        f"Note: {note.strip()}",
    ]
    return "\n".join(lines)
```

`claim["retry_count"]` is an integer and may be absent (treat that as 0).

## Done when

- A claim with no `adjuster_note` (missing or `None`) formats with `Note: ` and does not raise.
- One `log.info` line states the claim id and its retry count.
- A unit test covers the missing-note case.

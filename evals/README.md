# aea end-to-end benchmark suite

`run_evals.py` drives the real `aea_model.py` CLI against five synthetic architecture repositories and checks the
results end to end. It complements the unit tests: each scenario runs the same commands a user or a CI job would.

All fixture content is invented for this suite (fictional organisations, made-up names and measures). It quotes no
standard or framework text. Element types are the TOGAF® entity names the rule pack maps to ArchiMate® 3.2 elements.

## Scenarios

| Scenario | Tier | What it represents | What it asserts |
| --- | --- | --- | --- |
| `greenfield` | lite | A single team building a new quoting product: motivation and application layers only. | `check` clean (0 errors, 0 warnings); `tier` resolves `lite`; `pr-check --format sarif` exits 0 with no results; `query --touches` fits 2,048 bytes; ArchiMate® exchange `export`, then `import-archimate` into a freshly `init`-ed repository, completes and re-checks clean. |
| `brownfield_modernization` | initiative | Three teams replacing a nightly batch dispatch suite with an event-driven route engine. | `check` clean; `tier` resolves `initiative`; `process` reports baseline and target processes across L1-L3 with L1 roots; `query --touches` returns the accepted ADR (not the superseded one) and its Principle within 2,048 bytes; `pr-check --format json --strict` exits 0. |
| `regulated_organization` | enterprise | A multi-domain health insurer under audit, with verified evidence and `max_evidence_age_days: 365`. | `check` clean; `tier` resolves `enterprise`; processes span L1-L4; `query --touches` shows the ADR that conflicts with a Principle under an `active` dispensation (`dispensation_state`), within 2,048 bytes; `pr-check --format sarif --strict` exits 0; the exchange round trip keeps all five evidence fields on every element and relationship. |
| `negative_evidence_unknown` | lite | A loans service whose facts are only partly evidenced. | `check` never crashes and reports exactly three warnings: `evidence-contradiction` (`evidence: unknown` yet `validation: confirmed`), `evidence-accountability` (confirmed with no `verified_by`) and `evidence-stale` (older than `max_evidence_age_days`); `pr-check` passes leniently but exits 1 with `--strict` (JSON and SARIF); `gate-check --gate ef` warns on every `evidence: unknown` item; `query` surfaces the contradiction as an evidence alert. |
| `impact_trust_lineage` | initiative | A pharmacy chain opening online prescription refills: a portal in the `dmz`, dispensing in `internal`, patient profiles in `restricted` (v2.3). | `check` clean; `impact --target app-refill-portal --direction downstream` returns exact direct, indirect and potential buckets (a weak `association` hop, plus a process and an ADR co-mention), the trust zone crossings dmz → internal → restricted, data lineage with the patient profile as restricted PII, and the affected processes and ADRs in natural order; JSON is the default and deterministic; the lineage's TOGAF® Data Entities export as ArchiMate® Data Objects; `--direction upstream` follows edges as written; a partly unknown `--target` exits 0, an all-unknown one exits 2; a bad `pii` value is a `schema` error and an unknown `data_classification` a `sensitivity-attribute` warning. |

`evidence: unknown` on its own is not a `check` finding: it is surfaced by the `ef` gate's evidence item and by the
query's element fields. Only its contradiction with `validation: confirmed` is a `check` warning.

## Determinism

- Fixtures are never changed: each scenario copies its fixture into a temporary folder first.
- Every date in a fixture is written relative to the reference date 2026-12-01. The CLI compares evidence age and
  dispensation expiry with today's date, so the runner moves each date in the temporary copy forward by as many days
  as today is past the reference date. Relative ages stay fixed on any day the suite runs.
- The report is sorted and holds no temporary paths or wall-clock dates.

## Running

From the repository root, with Python 3.11+ and `pyyaml` (and `python-docx`, as for the unit tests), the same way the
root README runs it. Standalone (exit 0 when every scenario passes, 1 otherwise):

```bash
python evals/run_evals.py --format md
# or, letting uv resolve the dependencies:
uv run --with pyyaml --with python-docx python evals/run_evals.py --format md
```

Use `--format json` (the default) for a machine-readable report, and `--scenario <name>` (repeatable) to run a subset.

As unit tests:

```bash
python -W error -m unittest tests/aea/bmod-aea/test_aea_evals.py
```

The `triggers.json` files under `evals/aea/` and `evals/suites/` are the separate skill-routing evals; this runner
does not read them.

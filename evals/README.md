# aea end-to-end benchmark suite

`run_evals.py` drives the real `aea_model.py` CLI against seven synthetic architecture repositories and checks the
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
| `impact_trust_lineage` | initiative | A pharmacy chain opening online prescription refills: a portal in the `dmz`, dispensing in `internal`, patient profiles in `restricted` (v2.3; dependency direction since v2.6). | `check` clean; `impact --target app-refill-portal --direction downstream` returns exact direct, indirect and potential buckets under the dependency contract (`direction_semantics: dependency`; the data objects the apps access are their providers, so the refill order is downstream only as a process co-mention), with a weak `association` hop and process and ADR co-mentions, the downstream dmz → internal crossing and lineage, an evidence summary on every row, and the affected processes and ADRs in natural order; `--direction both` gives the trust zone crossings dmz → internal → restricted and data lineage with the patient profile as restricted PII; JSON is the default and deterministic; the lineage's TOGAF® Data Entities export as ArchiMate® Data Objects; `--direction upstream` lists what the portal depends on, its hosting and the refill order it accesses; a partly unknown `--target` exits 0, an all-unknown one exits 2; a bad `pii` value is a `schema` error and an unknown `data_classification` a `sensitivity-attribute` warning. |
| `decision_preflight_explorer` | initiative | A transit authority moving fare sales to a mobile app: the app in the `dmz`, the fare engine in `internal` (marked Migrate, sunset within 90 days, `criticality: high`), rider accounts in `restricted`, an eliminated legacy gateway, and an ADR departing from a Principle under a dispensation that expires within 90 days (v2.4). | `check` has 0 errors and flags the overdue ADR review; `decision-pack` scores the ticketing app `critical` (full-board review) from the exact DEC signals, with the dispensation `expiring`, the overdue review, the TIME dispositions and the sunset, and the same tier in Markdown; JSON is deterministic and an unknown target exits 2. `preflight` passes a warnings-only proposal leniently (exit 0) and fails it with `--strict` (exit 1); a blocking proposal exits 1 with PF-12 (a new flow to an eliminated element), PF-22 (restricted personal data reached across a zone boundary) and PF-11 drift, as JSON and as SARIF 2.1.0, and never writes into the model. Since v2.6 both commands report a `complete` assessment for the annotated fixture, and a proposal adding an application with no trust zone gets one PF-41 warning (lenient exit 0, `--strict` exit 1). `explore --as-of` writes an offline page with a Content-Security-Policy and the embedded `aea-explorer/1` data, the same bytes on a second run; an impossible `--as-of` exits 2. |
| `baseline_dispensations` | lite | A credit union's member onboarding initiative reading the shared enterprise baseline (`upstream/`) as the read-only `enterprise-core` include. The baseline has eliminated its identity verification capability, which the initiative still relies on until a scheduled migration, accepted by the local dispensation `DISP-001` (v3.1). | `check` passes with 0 errors and 0 warnings and both `include-ref-eliminated` findings kept at `info`, dispensed by `DISP-001` and naming their baseline `origin`; the `dispensations` summary shows it `active`; `pr-check --format json --strict` exits 0; `pr-check --format sarif` reports the two findings at `error` level with accepted `suppressions`, and the run `properties` carry the baseline and the dispensation; `publish --pack governance` lists both; once the dispensation expires `check` and `pr-check` exit 1 with the findings enforced again and a `local-dispensation-expired` warning, and with `dispensations:` removed the result carries no dispensation keys. |

`evidence: unknown` on its own is not a `check` finding: it is surfaced by the `ef` gate's evidence item and by the
query's element fields. Only its contradiction with `validation: confirmed` is a `check` warning.

## Determinism

- Fixtures are never changed: each scenario copies its fixture into a temporary folder first.
- Every date in a fixture is written relative to the reference date 2026-12-01. The CLI compares evidence age,
  dispensation expiry, review dates and sunset dates with today's date, so the runner moves each date in the temporary
  copy forward by as many days as today is past the reference date, and passes today as `explore --as-of`. Relative
  ages stay fixed on any day the suite runs.
- Proposals for `preflight` are written into the temporary folder by the runner, never into a fixture.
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

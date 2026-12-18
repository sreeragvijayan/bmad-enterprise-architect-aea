# Brownfield quickstart (5 minutes)

You already have systems, a PRD and some service code. This quickstart puts an `architecture/` model beside them, ingests what you know, checks it, audits it against the code, hands it to the BMad agents and takes their decisions back. Steps 0 to 8 were run end to end on a scratch workspace against v2.3.0; step 5a adds the v2.4.0 pre-build commands, with the flags `aea_model.py <command> --help` lists.

## 0. Setup

Run from your project root (the folder that holds `services/` or your code). After `bmad setup aea` the checker lives in `_bmad/aea/scripts/`:

```bash
AEA="uv run _bmad/aea/scripts/aea_model.py"
# from a bmad-aea checkout instead:  AEA="python skills/aea/bmod-aea/scripts/aea_model.py"
```

PowerShell: `function aea { uv run _bmad/aea/scripts/aea_model.py @args }`, then use `aea` where the steps say `$AEA`.

Every command prints JSON (exit code `0` ok, `1` findings, `2` bad input). Commands that write the model take `--dry-run`; use it first.

## 1. Scaffold `architecture/`

```bash
$AEA init --repository architecture --with-routing-rule
```

Writes one empty, check-clean `model/<layer>.yaml` per layer plus `views/` and `docs/`, and never overwrites. `--with-routing-rule` appends the Architecture-First Routing Rule to `CLAUDE.md` / `AGENTS.md` so Mary, John and Winston start from Vijay's model. Leave it off if you only want the model.

## 2. Ingest brownfield, PRD and service findings

Put what the inventory, PRD and code review told you into one JSON (or CSV) file. Names may stand in for ids; ids are derived (`cap-fraud-screening`, `app-orders-api`).

`intake/findings.json`:

```json
{
  "source": "Brownfield inventory + PRD v0.3",
  "elements": [
    {"type": "Driver", "name": "Rising chargeback losses"},
    {"type": "Goal", "name": "Reduce chargeback losses"},
    {"type": "Objective", "name": "Chargebacks down 30 percent",
     "attributes": {"measures": ["Chargeback rate -30% by Q4 2027"]}},
    {"type": "Organization Unit", "name": "Digital Commerce"},
    {"type": "Business Capability", "name": "Order Management", "gap": "enhanced"},
    {"type": "Business Capability", "name": "Fraud Screening", "gap": "new"},
    {"type": "Logical Application Component", "name": "Orders API", "gap": "enhanced",
     "attributes": {"trust_zone": "dmz"}},
    {"type": "Data Entity", "name": "Customer Order",
     "attributes": {"trust_zone": "internal", "data_classification": "confidential", "pii": true}},
    {"type": "Work Package", "name": "Fraud Screening Rollout"}
  ],
  "relationships": [
    {"from": "Rising chargeback losses", "type": "influence", "to": "Reduce chargeback losses"},
    {"from": "Chargebacks down 30 percent", "type": "realization", "to": "Reduce chargeback losses"},
    {"from": "Order Management", "type": "realization", "to": "Chargebacks down 30 percent"},
    {"from": "Fraud Screening", "type": "realization", "to": "Chargebacks down 30 percent"},
    {"from": "Digital Commerce", "type": "association", "to": "Order Management", "label": "owns"},
    {"from": "Digital Commerce", "type": "association", "to": "Fraud Screening", "label": "owns"},
    {"from": "Orders API", "type": "access", "to": "Customer Order"}
  ],
  "open_questions": [
    {"about": "cap-fraud-screening", "question": "Buy or build fraud scoring?", "owner": "CIO"}
  ]
}
```

```bash
$AEA ingest --repository architecture --source intake/findings.json --dry-run   # preview: adds, updates, duplicates, post-merge check
$AEA ingest --repository architecture --source intake/findings.json             # apply
```

If the merged model would fail `check`, nothing is written and `findings` says why. Two common first-run errors:

* `'Outcome' is not a TOGAF® entity type`: use the TOGAF® entity name (`Objective`, not `Outcome`). `$AEA rules --entities` lists them.
* `Capability -[realization]-> Goal is not in the rule pack`: capabilities realize Objectives, and Objectives realize Goals.

## 3. `check`

```bash
$AEA check --repository architecture                                                # schema + relationships
$AEA check --repository architecture --phase b --report architecture/views/check-report.md
```

For a brownfield model, start at `--phase b` (business) or `c` (applications). `--phase a` also demands that every element's `source` cites the Architecture Vision (`Architecture Vision, <section>, <label>`), so run it once Phase A has written a vision. A capability with no route to a Driver, Goal or Objective fails `motivation-trace`; that is what step 2's goal chain prevents.

## 4. `audit` the model against the code

```bash
$AEA audit --repository architecture --format text            # scans the repository's parent folder
$AEA audit --repository architecture --format md --out architecture/views/audit.md
```

Sample output, with `services/orders-api/Dockerfile` and `services/payments-worker/package.json` in the workspace:

```text
Scanned: 2 services, 0 contracts, 0 IaC files, 2 service manifests
Findings: 1 (0 errors, 1 warnings)

Unmodeled services (1):
  [warning] service 'payments-worker' (folder, package.json) matches no modeled Application Component or Node
```

`orders-api` matched `app-orders-api` by name. Fix each finding by modeling the service (a new `ingest`) or giving an existing element an `alias` attribute. `audit` also reports `contract-drift`, `iac-drift`, `trust-zone-violation` and stale work packages.

## 5. `impact --target`: what a change reaches

Step 2 gave the Orders API a `trust_zone` and the Customer Order data entity a `trust_zone`, a `data_classification` and `pii: true`. All three keys are optional (top level or under `attributes`); `check` validates them when present and warns `sensitivity-attribute` on a classification other than `public`, `internal`, `confidential` or `restricted`, a quoted `pii` such as `"yes"`, or two different zones on one element.

```bash
$AEA impact --repository architecture --target app-orders-api --direction upstream --format md
```

```markdown
- Targets: `app-orders-api`
- Direction: upstream; max depth: 3
...

## Direct

| Hop | Element | Type | Path |
|---|---|---|---|
| 1 | Customer Order `data-customer-order` | Data Entity | app-orders-api -access-> data-customer-order |
...

## Trust zone crossings

- `app-orders-api` (dmz) -access-> `data-customer-order` (internal), hop 1

## Data lineage and PII exposure

- `data-customer-order` Customer Order: PII, classification confidential, zone internal, hop 1
```

`--target` follows the same dependency rule as `impact app-orders-api`, the single-element form (v2.6): a change to a provider reaches its dependents, so `upstream` lists what the target depends on and `downstream` what depends on it, and `both` (the default) lets each hop go either way. The Orders API accesses the Customer Order, so the order is *upstream* of the API in both forms. It walks to `--max-depth` hops (default 3), takes several ids, comma separated, and puts an evidence summary (`evidence_status`, `evidence_flags`) on each row; `--as-of` fixes the date staleness is judged on. JSON is the default output.

## 5a. Before you build: `decision-pack`, `preflight`, `explore` (v2.4.0)

What review does a change to the Orders API need? `decision-pack` turns its impact, the ADRs and dispensations governing what it reaches, and any TIME disposition or `sunset` date into a risk tier (`critical`, `high`, `moderate`, `low`) and a review route:

```bash
$AEA decision-pack --repository architecture --target app-orders-api --format md
```

Write the change you plan as a proposal and lint it before anyone builds it. The proposal is laid over a copy of the model; nothing is written:

```bash
cat > change.yaml <<'EOF'
id: CR-1
title: Expose order history to partners
targets: [app-orders-api]
changes:
  data-customer-order: {data_classification: restricted}
EOF
$AEA preflight --repository architecture --proposal change.yaml --format md
$AEA preflight --repository architecture --proposal change.yaml --strict --format sarif --out preflight.sarif
```

Findings are `PF-n` rules in four sections: principles, drift, boundaries and sunset. Here the Customer Order is personal data that the Orders API reaches across the `dmz` → `internal` boundary, which is `PF-22`, an error, so `preflight` exits `1`; the classification change is `PF-23`, a warning. `--strict` also fails on warnings, and `--format sarif` writes SARIF 2.1.0 for code scanning.

To browse the whole model offline, including its processes, the impact of any element and the governing ADRs:

```bash
$AEA explore --repository architecture
```

It writes `architecture/views/explorer.html`, one self-contained page that makes no network requests. Add `--as-of YYYY-MM-DD` to fix the date sunset and dispensation states are judged on. The same model and date give the same file.

## 6. Hand off: `--target sa`, `--target ba`, `--target pm`

```bash
$AEA handoff --repository architecture --list                                          # work packages and plateaus
$AEA handoff --repository architecture --work-package wp-fraud-screening-rollout --target sa
$AEA handoff --repository architecture --target ba                                     # -> architecture/handoff/ea-guardrails.md
$AEA handoff --repository architecture --target pm --out _bmad-output/planning-artifacts/ea-guardrails.md
```

| Target | For | Writes |
| --- | --- | --- |
| `sa` + `--work-package` | Winston (and Sofia, Amelia) | `handoff/<wp>/Handoff-<wp>.md` (+ `.docx`/`.pdf`, or `--markdown-only`), scoped to the work package, with the Phase G must-pass conformance checklist and a return-receipt template |
| `ba` | Mary | `ea-guardrails.md`: drivers, outcomes, capability boundaries and gaps, principles, constraints, open decisions and change requests |
| `pm` | John | the same guardrails pack; with `--work-package` it adds a PM/PO planning focus instead |

## 7. Close the loop with `ingest-decision --dry-run`

Winston answers with a receipt (the handoff's **Return receipt** section is the template). `intake/receipt-sa.yaml`:

```yaml
from: sa              # sa | po | arb
by: Winston
date: 2026-12-14
work_package: wp-fraud-screening-rollout
decisions:
  - title: Score fraud synchronously before capture
    decision: Orders API calls a fraud-scoring service inline with a 150 ms budget.
    rationale: Keeps chargeback exposure out of the async path.
  - kind: sbb
    title: Fraud scoring engine
    product: Vendor SaaS (shortlist of two)
    applies_to: [app-orders-api]
work_packages:
  - {id: wp-fraud-screening-rollout, status: in_progress}
questions_closed:
  - about: cap-fraud-screening
    question: Buy or build fraud scoring?
    answer: Buy; SaaS scoring behind the Orders API.
```

```bash
$AEA ingest-decision --repository architecture --source intake/receipt-sa.yaml --dry-run
```

The preview lists `records_added` (an ADR and a building-block selection), the work-package status change, the closed question, a YAML diff, the post-merge `check`, and `gate_readiness` per ARB gate. Rerun without `--dry-run` to apply; the model is archived to `history/pre-decision-<timestamp>/` first. Waivers (`waivers:`, an approved one needs `expires`) and change requests (`change_requests:`) use the same file.

## 8. Render and publish

```bash
$AEA render --repository architecture                                  # views/*.md, views/diagrams/*.svg, views/diagrams.html
$AEA export --repository architecture --format archimate-xml           # exports/archimate-model.xml, opens in Archi
$AEA gate-check --repository architecture --report architecture/views/gate-check.md
$AEA publish --repository architecture --pack all                      # publish/*.docx (+ .pdf with Word or LibreOffice)
$AEA publish --repository architecture --pack brief --pdf never        # the Executive Decision Brief only
```

`gate-check` exits `1` on this model, because the `ef` gate fails: the new and enhanced elements are not yet delivered by a Work Package, and `check --phase ef` still has errors (the work package delivers nothing and has no owner). That is the checklist doing its job, not a crash: the report names each failing item, and Phases E and F (`MP`) move it to pass. Exit `2` would mean bad input. Open `architecture/views/diagrams.html` in a browser. `publish/` holds the Architecture Definition and Roadmap, the Governance and Change Log, and the Executive Decision Brief.

## The loop from here

```text
code / PRD / inventory --ingest--> model --check / audit / gate-check--> Vijay
Vijay --handoff --target ba|pm--> Mary / John      (planning guardrails)
Vijay --handoff --target sa-----> Winston / Sofia / ARB --ingest-decision--> model
```

Next: [the PilotEnterprise walkthrough](pilot-enterprise-walkthrough.md) runs the same commands on a full multi-work-package model.

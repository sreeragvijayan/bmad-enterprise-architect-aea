# PilotEnterprise walkthrough

PilotEnterprise is a full worked omnichannel-retail model: Phases A to H, 242 elements, 741 relationships, six work packages over three plateaus, five Phase H change requests, a real `services/inventory-service/` with OpenAPI and AsyncAPI contracts, and published packs. This walkthrough uses it to show four things: multi-initiative governance, trust-zone, impact and audit checks, work-package handoffs, and ARB gate readiness. Results quoted below are from v2.3.0.

> **PilotEnterprise is a separate reference repository.** It is not shipped in `bmad-aea`, so you need your own checkout of it to run these commands. Without one, read the walkthrough for the workflow, and run the same commands on your own model or on a fixture in `evals/fixtures/`.

## Rule: never write to the pilot

Every read-only command (`check`, `audit`, `gate-check`, `impact`, `decision-pack`, `preflight`, `handoff --list`) can run against the pilot directly. Anything that writes (`render`, `handoff`, `publish`, `ingest*`, `explore`, or the initiative edits in step 1) runs on a **scratch copy**:

```bash
AEA_HOME=/path/to/bmad-aea          # your bmad-aea checkout
PILOT=/path/to/PilotEnterprise       # your PilotEnterprise checkout
AEA="python $AEA_HOME/skills/aea/bmod-aea/scripts/aea_model.py"
SCRATCH="${TMPDIR:-/tmp}/aea-pilot"  # outside both repositories

mkdir -p "$SCRATCH"
cp -r "$PILOT/architecture" "$PILOT/services" "$SCRATCH/"
cd "$SCRATCH"
```

Afterwards `git -C "$PILOT" status` should show what it showed before you started.

## 0. Baseline

```bash
$AEA check --repository architecture --phase h
```

`ok: true`: 0 errors, 0 warnings, 2 roll-up warnings from earlier phases, 242 elements, 34 open questions. Gaps: 54 `new`, 41 `enhanced`, 4 `eliminated`, 25 not assessed. `assumptions` lists what is still assumed rather than confirmed (Finance as owner of payments, the peak-trading freeze, store offline tolerance, legacy POS coexistence).

## 1. Multi-initiative governance

The pilot runs as one programme. To see how two programmes share a model, declare them in the scratch copy's `architecture/manifest.yaml`:

```yaml
initiatives:
  - {id: inventory-visibility, name: Real-time inventory visibility, status: active, owner: VP Omnichannel Operations}
  - {id: pci-descoping, name: PCI descoping, status: active, owner: CTO + CISO}
```

Then tag elements in `architecture/model/*.yaml`. An untagged element is shared enterprise architecture.

| Element | Tag |
| --- | --- |
| `wp-realtime-inventory`, `app-inventory-service` | `initiative: inventory-visibility` |
| `wp-payment-tokenisation`, `node-pci-cde-segment`, `as-payment-tokenisation` | `initiative: pci-descoping` |
| `app-digital-storefront` | `initiatives: [inventory-visibility, pci-descoping]` |

```bash
$AEA check --repository architecture --phase h
$AEA check --repository architecture --initiative pci-descoping
```

Both report one `initiative-collision` warning: two active initiatives change the Digital Storefront, and `inventory-visibility` also schedules `wp-realtime-inventory` against it. `--initiative pci-descoping` narrows scope to 240 elements (the shared ones plus its own), but collisions are still judged against the whole repository, so one programme cannot hide a clash from the other.

Scoped outputs go under `initiatives/<id>/`:

```bash
$AEA render     --repository architecture --initiative pci-descoping   # views/initiatives/pci-descoping/
$AEA gate-check --repository architecture --initiative pci-descoping --gate ef
```

The collision makes the `ef` gate **fail** (`Cross-initiative collisions: agree which initiative owns each change`). Settle it by giving the storefront change to one initiative, or by sequencing the two on different plateaus (`plateau-sequence` checks the order). When the delivered target becomes the baseline, `promote --initiative <id> --dry-run` shows what would move.

## 2. Trust zones and audit

Nodes carry `trust_zone` attributes: `Public cloud (non-CDE)`, `PCI cardholder data environment (segmented)`, `Store` and `Corporate data centre (on-premises)`. Applications and services inherit a zone along hosting and serving relationships.

**Blast radius of the CDE:**

```bash
$AEA impact node-pci-cde-segment --repository architecture --format text
```

5 upstream and 96 downstream elements, 30 of them capabilities, from Payment Tokenisation to Enterprise Inventory Visibility. This is the list to take to the CISO before anyone changes the CDE segment.

**The same change, by confidence (v2.3):**

```bash
$AEA impact --repository architecture --target node-pci-cde-segment --format md
$AEA impact --repository architecture --target node-pci-cde-segment --max-depth 2 --format md
```

```markdown
- Targets: `node-pci-cde-segment`
- Direction: both; max depth: 3
- Impacted: 155 (direct 4, indirect 105, potential 46, unknown 0)

## Direct (4)

| Hop | Element | Type | Path |
|---|---|---|---|
| 1 | Tokenised payments in segmented CDE `dlv-tokenised-payments` | Deliverable | node-pci-cde-segment -realization-> dlv-tokenised-payments |
| 1 | PCI-Segmented Payment Hosting `ts-pci-payment-hosting` | Technology Service | node-pci-cde-segment -realization-> ts-pci-payment-hosting |
...

## Data lineage and PII exposure

- `de-payment-token` Payment Token: classification unstated, zone unstated, hop 2
- `de-customer-profile` Customer Profile: classification unstated, zone unstated, hop 3
...
```

`--target` walks `both` directions by default, each hop either way, to three hops (`--max-depth 2` cuts it to 33 elements); since v2.6 `--direction downstream` and `upstream` follow the same dependency rule as `impact <element-id>`. It sorts what it reaches into `direct`, `indirect`, `potential` (a weak hop such as `association`, or a co-mention in a process or ADR) and `unknown`. Unlike `impact <element-id>`, it reports a trust zone crossing only between two elements that each *declare* a zone. In the pilot only the nodes do, so the crossings section is empty here, and the data entities read `classification unstated`. Adding `trust_zone`, `data_classification` and `pii` to the scratch copy's data entities and applications fills both sections; `check` then validates those keys and warns `sensitivity-attribute` on an unknown classification or a quoted `pii`.

**Model against code:**

```bash
$AEA audit --repository architecture --format text      # workspace = the repository's parent folder
```

```text
Scanned: 1 services, 3 contracts, 0 IaC files, 0 service manifests
Findings: 1 (0 errors, 1 warnings)
Trust-zone boundary violations (1):
  [warning] services/inventory-service/contracts/asyncapi/inventory-events.v1.yaml carries cardholder
            data indicators (cardholder data, pan, pci) but sits in no restricted (CDE) zone the model or the file names
```

`inventory-service` and its OpenAPI contract match the model, so there is no `unmodeled-service` or `contract-drift`. The one finding is worth reading carefully. The contract's text says *no* cardholder data is carried (principle PR4, `con-no-pan-outside-gateway`), but the scanner matches the indicator words, not their meaning. There are two good fixes:

* State the zone in the contract (`trust_zone: Public cloud (non-CDE)`, one of the model's zone names), so the audit checks it against the zone the model places `app-inventory-service` in.
* Reword the note so it does not name PAN or PCI.

Either way the warning becomes a decision you make on purpose rather than something left unread. The audit raises an **error** when cardholder data sits in a non-CDE zone the model or file names, or when a boundary it crosses is unencrypted.

Use `--format md --out <file>` to attach the audit to an ARB pack.

## 3. Work-package handoffs

```bash
$AEA handoff --repository architecture --list
```

| Work package | Plateau |
| --- | --- |
| `wp-realtime-inventory` (WP1) | `pl-realtime-inventory` |
| `wp-payment-tokenisation` (WP2) | `pl-realtime-inventory` |
| `wp-order-orchestration` (WP3) | `pl-orchestrated-bopis` |
| `wp-two-hour-bopis` (WP4) | `pl-orchestrated-bopis` |
| `wp-ship-from-store` (WP5) | `pl-target` |
| `wp-store-rollout-batch-retirement` (WP6) | `pl-target` |

**Winston gets WP2, the PCI-sensitive one:**

```bash
$AEA handoff --repository architecture --work-package wp-payment-tokenisation --target sa --markdown-only
```

The handoff carries a **Phase G must-pass conformance checklist** of 10 items: 4 principles, 2 constraints and 4 trust-zone boundaries the design must respect. It also has sections for gaps closed, target elements realized, neighbouring elements, open decisions by owner (CTO), assumptions to confirm, open/active change requests, diagrams, and a **Return receipt** template for `ingest-decision`.

**Mary and John get the guardrails:**

```bash
$AEA handoff --repository architecture --target ba
$AEA handoff --repository architecture --target pm --work-package wp-realtime-inventory   # adds the PM/PO planning focus
```

**The ARB answers.** `receipt-arb.yaml` holds a waiver and a new change request:

```yaml
from: arb
by: Architecture Review Board
date: 2026-12-14
work_package: wp-payment-tokenisation
waivers:
  - title: Interim card-present fallback via legacy POS
    status: approved
    expires: 2027-06-30
    applies_to: [wp-payment-tokenisation]
    rationale: Legacy POS keeps card-present traffic until WP6 store rollout.
change_requests:
  - title: Hosted payment fields for the mobile app
    kind: targeted_update
    status: raised
    work_package: wp-payment-tokenisation
    applies_to: [app-digital-storefront]
    rationale: Mobile checkout must stay outside PCI scope too.
```

```bash
$AEA ingest-decision --repository architecture --source receipt-arb.yaml --dry-run
```

The preview adds `con-waiver-interim-card-present-fallback-via-legacy-pos` and `req-cr-hosted-payment-fields-for-the-mobile-app` with 3 relationships, and shows the gate readiness that would follow. Apply it without `--dry-run`. The new change request then appears in every later `--target sa|ba|pm` handoff until it is `implemented` or `rejected`.

## 4. ARB gate readiness

```bash
$AEA gate-check --repository architecture --report architecture/views/gate-check.md
```

On the unmodified pilot (no initiative registry), all four gates are **warn**, with no fails. Current gate: `gh`.

| Gate | What still warns |
| --- | --- |
| `a` Architecture Vision | no `business_case` in `manifest.yaml`; 10 open decisions (CTO, Head of Digital, Store Operations Director, VP Omnichannel Operations) |
| `bcd` Architecture Definition | 25 elements with no `gap`; `cap-payments-checkout` awaiting an owner; 8 open decisions |
| `ef` Implementation & Migration Plan | 5 open decisions |
| `gh` Governance & Change | all 5 change requests decided, but approved CRs (e.g. `req-cr4-wp1-store-offline-share`) still have linked open questions; 13 open decisions |

To move a gate to pass:

* Record a `business_case` in `manifest.yaml`.
* Assess the 25 unassessed elements (`gap: unchanged` is an answer).
* Confirm the Finance and Payments & Checkout ownership assumptions.
* Close the CR-linked questions through `questions_closed` in a receipt.

Add `--initiative <id>` to see one programme's readiness. As step 1 showed, an unresolved collision turns `ef` into a fail.

Then publish the board pack from the scratch copy:

```bash
$AEA publish --repository architecture --pack all            # Architecture-Definition-and-Roadmap, Governance-and-Change-Log
$AEA publish --repository architecture --pack brief          # Executive-Decision-Brief
```

## 5. Before the next change (v2.4.0)

The v2.4.0 commands read the same model. Their results are not quoted here: run them on your own checkout.

```bash
$AEA decision-pack --repository architecture --target node-pci-cde-segment --format md
$AEA preflight --repository architecture --target node-pci-cde-segment --format md
$AEA explore --repository architecture --as-of 2026-12-16       # writes views/explorer.html in the scratch copy
```

`decision-pack` gives the CDE change a risk tier and review route, from its reach, its trust zone crossings, the ADRs and dispensations governing what it reaches, and any TIME disposition or `sunset` date. `preflight` lints the same change in four sections (principles, drift, boundaries, sunset); add `--proposal <file>` to test a planned change without writing it, and `--strict` or `--format sarif` in CI. `explore` writes one offline page to browse the 242 elements, the process tree, the impact of any element and the governance records.

## Clean up

```bash
cd ~ && rm -rf "$SCRATCH"
git -C "$PILOT" status          # unchanged from before you started
```

New to `aea`? Start with the [brownfield quickstart](quickstart-brownfield.md).

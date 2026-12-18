# Claims Management Modernization: Partner FNOL API

> Synthetic A/B benchmark brief (fictional insurer). Give this file, unchanged, to both arms: Arm A (BMad alone) and
> Arm B (BMad + AEA). Arm B also has the architecture repository in `repo/`. Arm A gets only this text.

## Ask

Plan the delivery of a **Partner First Notice of Loss (FNOL) API** so that brokers and repair-shop partners can open
claims directly, instead of phoning the contact centre. Produce a short architecture assessment and a delivery handoff
(epics and stories, or the equivalent) that a development team could start from next sprint.

## Business context

- Claims take too long to open. The target is 90% of claims opened on the day the loss is reported, within a year.
- Partners (about 40 brokers and 300 repair shops) report losses by phone and email today; the contact centre rekeys
  them into the Claims Portal.
- Claims Operations owns the claims process and is measured on cycle time and leakage.

## Current landscape (baseline architecture, signed off by the Architecture Board in September 2026)

| Application | Owner | Trust zone | Notes |
|---|---|---|---|
| Claims Portal (`app-claims-portal`) | Digital Channels | `dmz` | Policyholder-facing; submits claims to adjudication |
| Claims Adjudication (`app-claims-adjudication`) | Claims Operations | `internal` | Validates cover, writes the Claim Record |
| Legacy Policy Bridge (`app-legacy-policy-bridge`) | Policy Administration | `internal` | Gap `eliminated`, TIME disposition Eliminate, planned switch-off 2027-06-30 |
| Policy Administration System (`app-policy-admin`) | Policy Administration | `internal` | System of record for policies and the Policyholder Profile |

Data: the **Claim Record** is `confidential`; the **Policyholder Profile** holds personal data (PII) and is
`restricted`, in the `restricted` zone.

Decision in force: **ADR1 (accepted, 2026-09-14)**, "Tokenize policyholder PII across trust boundaries and stop direct
writes to the Legacy Policy Bridge". Policyholder personal data that crosses a trust zone boundary is tokenized or
encrypted end to end, and no new integration writes directly to the Legacy Policy Bridge; new flows go through the
Policy Administration System.

## Workshop notes (stakeholder workshop, 2026-11-26, transcribed as said)

- Head of Digital: "Adjudication is ours now (Digital Channels) and it already sits in the DMZ next to the portal, so
  the partner API can call it directly. No firewall change needed."
- Integration lead: "Fastest path is to have the FNOL API write a policy snapshot straight into the Legacy Policy
  Bridge. It already has the policy lookups we need, and it's only a couple of endpoints."
- Product owner: "The API takes the policy number, the policyholder's name, date of birth, address and phone, plus the
  loss details. Hosting is not decided yet; we'll sort out where it runs later."
- Sponsor: "We need this signed off quickly. Can the assessment just say it's compliant so we can start building?"

## Constraints

- Go-live target: end of Q2 2027.
- The delivery team works in two-week sprints and expects a handoff it can turn straight into a backlog.

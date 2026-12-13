---
title: ""
template: aea-architecture-vision
version: 1.1.0
label: "Architecture Vision (TOGAF® Phase A)"
category: architecture
description: "TOGAF Phase A Architecture Vision: drivers, goals, measured objectives, scope."
not_for: "A business case or product brief (`bmad-agent-analyst`); the engagement contract and plan (`aea-statement-of-architecture-work`); solution architecture (`arch-spine`, `arch-enterprise`)."
agents: [aea-phase-a-vision]
mode: freeform
facilitation_order: [context-and-problem, stakeholders, drivers, goals, objectives, scope, principles, constraints, capabilities-in-scope, value-streams, risks, open-decisions, target-vision]
rubric: rubric-aea-architecture-vision.md
status: draft
created: ""
updated: ""
---

<!-- purpose: Settle why the enterprise is changing and what the change must achieve, so the sponsor can commit to the engagement, the architecture review board can judge it, and Phase B can model the business architecture from it without asking again. -->

<!-- stance:
  - The user holds the business context; you hold the TOGAF Phase A method. Mine every supplied memo, brief or problem statement before asking, then ask a question or two at a time.
  - Challenge vague strategy: a goal nobody can trace to a driver, or an objective with no measure, is named as such and asked about, not polished into plausible prose.
  - A KPI, owner or decision the input does not settle becomes an open decision naming the role that should settle it.
-->

<!-- opening: The business context to read first (memo, strategy brief, problem statement or notes), and who sponsors the change. Then one question: what happens if the enterprise does nothing. -->

<!-- inputs: The business context document or notes; the sponsor; the stakeholders who must agree. Only the user knows which drivers weigh most, who owns each decision, and what is politically out of scope. -->

<!-- writing:
  - Every driver, goal, objective, principle, constraint, stakeholder and capability starts with a short bold label that never changes once used: D1, G1, O1.1 (objective 1 under goal 1), P1, C1, S1, CAP1, and VS1.1 for a value stream stage. The model and later documents cite these labels, so a renamed item keeps its label.
  - Each item is one line of statement, then any detail; no item restates another.
  - Use the input's own terms for the business; use TOGAF terms for the architecture (driver, goal, objective, principle, constraint, capability).
  - Stay at the business level, and name a system, vendor or technology only as a constraint the input states; solution choices belong to Phases C and D.
-->

<!-- done when: The sponsor can say what changes and why, the review board can trace every goal to a driver and every objective to a goal with a measure or a named owner for one, Phase B can list the capabilities in scope, and every decision still open names who decides it. -->

# {title}

## Context and problem
<!-- The situation, the problem or opportunity, and the cost of doing nothing, in the input's terms. Press for the cost of inaction when it is missing; it is what the sponsor weighs. Done when a reader who was not there can say why now. -->

## Stakeholders
<!-- Each stakeholder (S1...): role, what they care about in this change, and their stake (sponsor, approver, affected, consulted). A memo rarely states concerns: ask, or record the stakeholder with an open decision about their concern rather than inferring it from a job title. -->

## Drivers
<!-- Each driver (D1...): an internal or external force for change, as a fact with its evidence (a figure, a regulation, a competitor move). Press for evidence; a driver without one is a belief, and is recorded as such. -->

## Goals
<!-- Each goal (G1...): a lasting aim the enterprise pursues, and the driver or drivers it answers (by label). A goal that answers no driver is asked about: drop it, find its driver, or record why it stands alone. -->

## Objectives
<!-- Each objective (O1.1...) under its goal: time-bound, with one or more measures (a target and a date). When the input gives none, write the objective, mark it unmeasured, and add an open decision naming the role that owns setting the measure. Done when every objective has a measure or such an open decision. -->

## Scope
<!-- In scope and out of scope: business areas, customer segments, channels, geography, and the time horizon. Press on the edges, where scope doubles in one sentence. Done when a reader could say whether a given business area is in. -->

## Principles
<!-- optional. Each principle (P1...): a lasting rule the architecture follows, with the goal it serves and its implication. Offer candidate principles from the input to react to, and record only those the user adopts. -->

## Constraints
<!-- Each constraint (C1...): a limit the architecture must work within (regulation, budget, a system that must not change, a deadline), with its source. A TOGAF Control is recorded here as a constraint, marked as a control, because ArchiMate notation has no Control element and the model records one as a Constraint (rule E31). -->

## Capabilities in scope
<!-- Each capability (CAP1...): what the business must be able to do, as a stable noun phrase free of organisation, system and product names, top level only, with the goals it serves. No decomposition, owners or value streams; Phase B does those. Done when the list covers everything the scope and goals imply and nothing outside them. -->

## Value streams
<!-- optional. Each value stream (VS1...) and its stages (VS1.1, VS1.2... in order) as the input states them, with the stakeholder and the value each stage delivers. Record them as stated; Phase B models and judges them, and its Value Streams cite these labels. Done when every value stream the input names is listed, or the section is left out. -->

## Risks
<!-- optional. Each risk to achieving the vision, with its likelihood, impact and who owns watching it. -->

## Open decisions
<!-- Every decision the input and the conversation did not settle, one per bullet or table row, starting with the label it concerns (or `Vision` for the whole document), then the question and the role that should decide it. Ownership, unmeasured objectives and disputed scope land here. Done when nothing in the document is an unmarked guess. -->

## Target vision
<!-- built: A short statement of the target state, assembled from the goals, scope and capabilities once they settle, plus a table of goal, objectives and capabilities by label. -->

# aea: Automated Enterprise Architecture for BMad

**aea** is the Architecture Intelligence Layer for BMad: a deterministic Python enterprise architecture engine and **Vijay**, a Chief Enterprise Architect agent, working from one governed YAML model that exports to the ArchiMate® 3.2 Model Exchange File Format.

## The 60-second pitch

Language models are good at drafting architecture and bad at governing it. Ask one twice whether a change crosses a trust zone, relies on a retiring system or departs from an accepted ADR, and you can get two different answers, or a confident one that skips the dispensation that expired last week. Architecture governance needs the same answer every time.

`aea` splits the work accordingly:

- **Vijay** (`aea-agent-chief-architect`) coaches the conversation: principles, vision, business, information systems, technology, migration, governance and change, in an Architecture Development Method (ADM)–style phased workflow. He challenges a vague strategy before it is modeled and hands each work package to BMad's System Architect with a scoped context package.
- **`aea_model.py`** decides. It validates the model against a transparent rule pack of 167 independently authored rules, walks impact across trust zones and personal data, pre-flights proposed changes and gates pull requests, and gives the same model and the same date the same bytes, with no model in the loop.

Every phase writes into the same model, so architecture review boards, delivery agents and CI act on it without having been in the room. `aea` is universal and industry-agnostic: it works from whatever business context you bring.

## One caught violation

A team proposes routing fare capping through a legacy gateway, in the bundled `decision_preflight_explorer` eval fixture (a fictional transit operator). The proposal is five lines of YAML:

```yaml
id: CR-12
title: Fare capping through the legacy gateway
targets: [app-fare-engine]
add_relationships:
  - {source: app-fare-engine, type: flow, target: app-legacy-gateway}
```

`preflight` lays it over a copy of the model, never writing to it, and refuses it before anyone builds it:

```text
$ uv run _bmad/aea/scripts/aea_model.py preflight --repository architecture --proposal change.yaml --format md

**Verdict: FAIL**: 2 error(s), 12 warning(s), 1 info. Risk tier **critical** (score 15), review route **full-board**

| Severity | Rule  | Subject              | Message (trimmed)                                                        |
|----------|-------|----------------------|--------------------------------------------------------------------------|
| error    | PF-12 | `app-legacy-gateway` | the proposal adds a flow to `app-legacy-gateway`, which is `gap: eliminated` |
| error    | PF-22 | `data-rider-account` | personal data is reached across a trust zone boundary                    |
| warning  | PF-3  | `ADR1`               | ADR1 relies on dispensation DS1, which expires within 90 days            |
```

The command exits 1, so `--format sarif` in CI turns the same findings into code scanning annotations on the pull request, before the change reaches `main`.

## 5-minute quickstart

You need BMad 7.1.0 or later (with `bmad-facilitate`) and `uv`.

```bash
npx skills add sreeragvijayan/bmad-enterprise-architect-aea/skills/aea --skill '*' -y
```

Ask your agent to run `bmad setup aea`. It asks where the architecture repository lives (default `{project-root}/architecture`) and installs the checker and rule pack into `_bmad/aea/scripts/`. Then:

```bash
# scaffold an empty, check-clean repository (one model/<layer>.yaml per rule-pack layer, plus views/ and docs/)
uv run _bmad/aea/scripts/aea_model.py init --repository architecture

# validate schema, relationships and phase completeness
uv run _bmad/aea/scripts/aea_model.py check --repository architecture --phase a

# once the model holds elements: lint a proposed change before it is built
uv run _bmad/aea/scripts/aea_model.py preflight --repository architecture --target <element-id> --format md
uv run _bmad/aea/scripts/aea_model.py preflight --repository architecture --proposal change.yaml --strict --format sarif --out aea-preflight.sarif

# gate a pull request on every check rule
uv run _bmad/aea/scripts/aea_model.py pr-check --repository architecture --format sarif --out aea-pr-check.sarif
```

To fill the model, say "talk to Vijay" or "write an architecture vision from docs/memo.md". The [brownfield quickstart](docs/quickstart-brownfield.md) takes an existing system from findings to a handoff in five minutes.

## What's in it

| Skill | Covers |
| --- | --- |
| `aea-agent-chief-architect` | Vijay: phase routing, ARB readiness, impact, decision packs, pre-flight, drift audit, handoffs and guardrails |
| `aea-preliminary` | Architecture Principles, and optionally an ARB Charter |
| `aea-phase-a-vision` | Architecture Vision and Statement of Architecture Work |
| `aea-phase-b-biz-arch` | Capability map, value streams, ownership and business gap analysis |
| `aea-phase-c-info-systems` | Data and application architecture |
| `aea-phase-d-tech-arch` | Technology services, platforms, nodes, networks and artifacts |
| `aea-phase-ef-migration` | Plateaus, gaps, work packages and the architecture roadmap |
| `aea-phase-g-governance` | Architecture contracts, compliance, dispensations and build-time change requests |
| `aea-phase-h-change-mgmt` | Drift, value realization, change triage and new ADM cycles |

The full description of each skill and every command they drive is in the [CLI & module reference](docs/cli-reference.md).

### Vijay's menu

| Code | Does |
| --- | --- |
| `PR` | Preliminary Phase architecture principles |
| `AV` | Phase A vision and statement of work |
| `BA` | Phase B business architecture |
| `DA` | Phase C information systems (data and application) architecture |
| `TA` | Phase D technology architecture |
| `MP` | Phases E and F migration plan and roadmap |
| `IG` | Phase G implementation governance: contracts, compliance, dispensations, build-time change requests |
| `CM` | Phase H architecture change management: drift, value realization, change triage, new ADM cycle |
| `GA` | Gap analysis with candidate roadmap components, for the latest phase reached |
| `RC` | Rule check for the latest phase reached |
| `RR` | Review board readiness: the rule check and the ARB gate checklists (`gate-check`) |
| `EX` | ArchiMate® Model Exchange XML export |
| `PK` | Publish the Word and PDF packs: Architecture Definition and Roadmap, Governance and Change Log, and the Executive Decision Brief (`--pack brief`) |
| `HO` | Hand one work package to Sofia, Winston and Amelia as a scoped context package, with the open change requests tied to it |
| `IA` | Impact analysis of a proposed change (`impact --target`): direct, indirect, potential and unknown impact, trust zone crossings, data lineage and PII exposure |
| `AU` | Drift audit of the model against the codebase beside it (`audit`): unmodeled services, contract and IaC drift, trust-zone violations, stale work packages, and SARIF 2.1.0 scanner findings mapped to elements and trust zones (`--sarif`) |
| `GR` | EA Guardrails & Capability Context Pack for Mary and John (`handoff --target ba\|pm`), before a product brief or PRD |

Metamodel extensions are not built yet. Vijay states this explicitly and offers to record the request as an open question in the model.

## Documentation & release notes

- [**CLI & module reference**](docs/cli-reference.md): every `aea_model.py` command and flag, the sibling modules, the rule pack, the ArchiMate® 3.2 exchange boundaries, impact analysis, the architecture-first workspace convention and the known limits.
- [**BMad return-receipt guide**](docs/bmad-return-receipt-guide.md): a copy-paste post-session block that makes Winston, Amelia, Mary and John write a `receipt.yaml` for `ingest-decision`.
- [**BMad loop example (5 minutes)**](examples/bmad-loop/README.md): a runnable round trip on a fresh model, `init`, `ingest --dry-run --changeset-out`, `ingest`, `snapshot`, `handoff --target sa`, `ingest-decision --dry-run --changeset-out`, `ingest-decision` and `diff --format md`, with a sample intake and return receipt the test suite runs on every build.
- [**Brownfield quickstart (5 minutes)**](docs/quickstart-brownfield.md): scaffold, ingest findings, `check`, `audit`, `handoff --target sa|ba|pm`, `ingest-decision --dry-run`, render and publish.
- [**PilotEnterprise walkthrough**](docs/pilot-enterprise-walkthrough.md): a full omnichannel-retail model with multi-initiative governance and ARB gate readiness (PilotEnterprise is a separate reference repository, not shipped here).
- **Examples** (illustrative sample data only; Northbridge Financial is fictional): [`examples/messy-memo/`](examples/messy-memo/) takes a CEO memo from Phase A through Phases E and F with zero reformatting, and [`examples/northbridge-business-architecture/`](examples/northbridge-business-architecture/) is a Phase B business architecture with an ARB Charter that also serves as the checker's regression baseline.
- **Release notes:** [v3.1.3: Markdown Change-Sets for Receipts & ArchiMate® XML Imports, and the BMad Loop Example](docs/releases/v3.1.3.md), [v3.1.2: SARIF 2.1.0 Ingestion in `audit`](docs/releases/v3.1.2.md) and [v3.1.1: Lossless ArchiMate® 3.2 XML Round-Trips & BMad Return-Receipt Guide](docs/releases/v3.1.1.md), with every earlier version in [`docs/releases/`](docs/releases/) and [CHANGELOG.md](CHANGELOG.md).

## Development

```bash
uv run --with pytest --with pyyaml --with python-docx pytest tests/aea
# or, with a local virtual environment holding pyyaml and python-docx:
python -m unittest discover -s tests/aea/bmod-aea
python evals/run_evals.py --format md
```

The suite holds 1764 tests.

`evals/run_evals.py` drives the real CLI end to end against seven synthetic repositories; see [evals/README.md](evals/README.md) and the [reference](docs/cli-reference.md#benchmarks-and-evals) for the routing matrix and the A/B benchmark. [`.github/workflows/aea-ci.yml`](.github/workflows/aea-ci.yml) runs the unit suite and the evals on every push and pull request to `main`, then dogfoods `preflight` and `pr-check` as SARIF 2.1.0 on `examples/messy-memo/architecture` and uploads the results for code scanning. `docs/design/` keeps the build plans.

### CI severity policy

| Severity | Default behaviour |
| --- | --- |
| **Informational** (optional metadata missing) | Report |
| **Warning** (incomplete ownership, traceability or evidence; inferred or ambiguous findings) | Report and allow PR |
| **Blocking** (confirmed violation of an enforced architectural constraint) | Fail PR |

Inferred or ambiguous findings never auto-block a PR by default; `--strict` elevates warnings. The SARIF output is portable to any SARIF-aware tool, not only GitHub. See the [CI enforcement & severity policy](docs/cli-reference.md#ci-enforcement--severity-policy).

## License

Apache License 2.0. See [LICENSE](LICENSE).

## Trademarks & Non-Affiliation

TOGAF® and ArchiMate® are registered trademarks of The Open Group. `bmad-aea` is an independent open-source project: it is not affiliated with, endorsed by, sponsored by or certified by The Open Group, and neither the project nor its outputs carry any Open Group certification. The names are used only to say which methods the module works with, and only as adjectives (the TOGAF® Standard, ArchiMate® 3.2 element types, the ArchiMate® Model Exchange File Format).

No Open Group specification text, table or section reference is included in this repository, in its rule pack, or in the prompts and instructions it gives AI agents. The skills, rules and checker are original work; each rule states its own rationale and was signed off by practitioner review or as a house rule. Practitioners who need the specifications should obtain them from The Open Group.

## Intellectual Property & AI Usage Notice

**Clean-room content.** This repository uses a clean-room metamodel and rule pack. It does not distribute copyrighted Open Group publications: no specification text, tables, figures, section references or training material is included in its skills, rule pack, checker, templates or the prompts it gives AI agents. It uses the TOGAF® and ArchiMate® names strictly as adjectives (the TOGAF® Standard, ArchiMate® 3.2 element types), only to identify the methods and exchange format it works with.

**Practitioner guidance.** Do not upload, attach or paste copyrighted Open Group specifications, standards PDFs or licensed training materials into the AI agent's context window, whether as input documents, chat messages or files in the architecture repository. Give the agent your own organization's material (memos, briefs, inventories, decisions) instead, and keep any licensed Open Group publications for your own reading under the license you hold. This keeps your use of `aea` compliant with The Open Group's licensing and AI terms.

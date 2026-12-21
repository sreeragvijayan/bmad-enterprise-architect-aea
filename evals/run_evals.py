# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""run_evals: the end-to-end benchmark suite for the aea architecture model CLI (aea_model.py).

Seven synthetic repositories under evals/fixtures/ are each copied into a temporary folder (the fixtures are never
changed) and driven through the real CLI, one subprocess per command:

  greenfield                 lite tier: a single-team product; check, tier, SARIF pr-check, query --touches and an
                             ArchiMate® 3.2 exchange round trip into a freshly `init`-ed repository
  brownfield_modernization   initiative tier: L1-L3 baseline and target processes, an accepted and a superseded ADR
  regulated_organization     enterprise tier: verified evidence, L1-L4 processes, an ADR in conflict with a Principle
                             under an active dispensation, and a lossless evidence round trip through the exchange file
  negative_evidence_unknown  `evidence: unknown`, missing accountability and stale evidence: flagged deterministically,
                             never a crash and never a silent pass
  impact_trust_lineage       initiative tier (v2.3; dependency direction since v2.6): `impact --target` downstream,
                             upstream and both across dmz, internal and restricted trust zones,
                             PII data lineage over TOGAF® Data Entities the pack writes as ArchiMate® Data Objects,
                             process and ADR co-mentions, its exit codes, and `check` validation of the sensitivity keys
  decision_preflight_explorer
                             initiative tier (v2.4): `decision-pack` (risk tier, review route, TIME and sunset signals,
                             dispensation state) in JSON and Markdown; `preflight` on a warnings-only proposal (lenient
                             exit 0, `--strict` exit 1) and on a blocking one (PF-12, PF-22 and drift, exit 1, SARIF
                             2.1.0); and `explore --as-of`, whose offline HTML page carries a Content-Security-Policy and
                             the embedded `aea-explorer/1` data, byte for byte the same on a second run
  baseline_dispensations     lite tier (v3.1): a repository reading a read-only baseline include whose eliminated
                             capability it still references under a time-bound local dispensation; `check` and
                             `pr-check` pass with the finding dispensed (SARIF 2.1.0 accepted suppressions, baseline
                             provenance), `publish` lists the baseline and the dispensation, and once the dispensation
                             expires, or is removed, the finding is enforced again

Every date in a fixture is written relative to REFERENCE_DATE. The CLI judges evidence age and dispensation expiry
against the wall clock, so the temporary copy has each YYYY-MM-DD date moved forward by as many days as today is past
REFERENCE_DATE: the scenarios keep the same relative ages on any day they run.

Usage: python evals/run_evals.py [--format json|md] [--scenario NAME ...]
Exit 0 when every assertion of every scenario passes, 1 otherwise. Output is deterministic: sorted, with no
temporary paths and no wall-clock dates. Standard library plus PyYAML (the CLI's own dependency).
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

import yaml

EVALS_DIR = Path(__file__).resolve().parent
ROOT = EVALS_DIR.parent
FIXTURES = EVALS_DIR / "fixtures"
CLI = ROOT / "skills" / "aea" / "bmod-aea" / "scripts" / "aea_model.py"
BMOD_TOML = ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
REFERENCE_DATE = dt.date(2026, 12, 1)
MAX_BYTES = 2048
TIMEOUT_SECONDS = 180
ISO_DATE = re.compile(r"(?<![\d-])(\d{4})-(\d{2})-(\d{2})(?![\d-])")
EVIDENCE_FIELDS = ("evidence", "validation", "evidence_as_of", "verified_by", "verified_date")
SCENARIOS = ("greenfield", "brownfield_modernization", "regulated_organization", "negative_evidence_unknown", "impact_trust_lineage",
             "decision_preflight_explorer", "baseline_dispensations")
EXPECTED_TIER = {"greenfield": "lite", "brownfield_modernization": "initiative",
                 "regulated_organization": "enterprise", "negative_evidence_unknown": "lite", "impact_trust_lineage": "initiative",
                 "decision_preflight_explorer": "initiative", "baseline_dispensations": "lite"}
NEGATIVE_FINDINGS = [  # (severity, rule, subject): what `check` must report on the negative fixture, nothing more
    ("warning", "evidence-accountability", "req-offline-loans"),
    ("warning", "evidence-contradiction", "goal-self-checkout"),
    ("warning", "evidence-stale", "app-loans-kiosk"),
]
NEGATIVE_UNKNOWN = ["app-loans-kiosk -[access]-> data-loan", "drv-long-queues", "goal-self-checkout"]
IMPACT_TARGET = "app-refill-portal"
# v2.6: `--direction` follows the dependency contract. The portal and the dispensing core *access* their data objects, so
# those are their providers (upstream); downstream the refill order is reached only as a PR2 co-mention.
IMPACT_EXPECTED = {  # downstream from IMPACT_TARGET, --max-depth 3: {bucket: [(id, hop)]}, each in report order
    "direct": [("app-dispensing-core", 1), ("asvc-refill-api", 1), ("req-encrypt-patient-data", 1)],
    "indirect": [("cap-prescription-fulfilment", 2), ("obj-online-share", 3)],
    "potential": [("app-refill-notifier", 1), ("data-refill-order", 1), ("node-edge-gateway", 1), ("app-stock-analytics", 2)],
    "unknown": [],
}
IMPACT_CROSSINGS = [("app-refill-portal", "app-dispensing-core", "dmz", "internal", "flow", 1)]  # downstream
IMPACT_LINEAGE = [("data-refill-order", False, "internal", 1)]  # downstream: the co-mentioned refill order only
# --direction both (each hop either way): the whole dmz -> internal -> restricted chain, and each boundary crossed back
IMPACT_BOTH_CROSSINGS = [("app-refill-portal", "app-dispensing-core", "dmz", "internal", "flow", 1),
                         ("app-refill-portal", "data-refill-order", "dmz", "internal", "access", 1),
                         ("app-dispensing-core", "app-refill-portal", "internal", "dmz", "flow", 2),
                         ("app-dispensing-core", "data-patient-profile", "internal", "restricted", "access", 2),
                         ("data-refill-order", "app-refill-portal", "internal", "dmz", "access", 2),
                         ("data-patient-profile", "app-dispensing-core", "restricted", "internal", "access", 3)]
IMPACT_BOTH_LINEAGE = [("data-refill-order", False, "internal", 1), ("data-patient-profile", True, "restricted", 2)]
DECISION_TARGET = "app-ticket-app"
DECISION_SIGNALS = ["DEC-3", "DEC-4", "DEC-5", "DEC-6", "DEC-7", "DEC-9", "DEC-10", "DEC-11"]  # 1+3+3+2+2+1+1+2 = 15: critical
DECISION_CROSSINGS = [  # --direction both (the default): each boundary is also crossed on the way back, one hop later
    ("app-ticket-app", "app-fare-engine", "dmz", "internal", "flow", 1),
    ("app-fare-engine", "app-ticket-app", "internal", "dmz", "flow", 2),
    ("app-fare-engine", "data-rider-account", "internal", "restricted", "access", 2),
    ("data-rider-account", "app-fare-engine", "restricted", "internal", "access", 3),
]
DISPENSATION = "con-ds1-batch-fares"
PROPOSAL_WARN = {  # warnings only: the overdue review of ADR2 (PF-4) and a classification change (PF-23)
    "id": "CR-13", "title": "Open the timetable to partners",
    "changes": {"data-timetable": {"data_classification": "public"}},
}
PROPOSAL_UNZONED = {  # v2.6: a new partner API with no trust zone, beside zoned applications: PF-41 (and ADR2's PF-4), warnings only
    "id": "CR-14", "title": "Partner timetable API",
    "new_elements": [{"id": "app-partner-api", "type": "Logical Application Component", "name": "Partner Timetable API", "gap": "new"}],
    "add_relationships": [{"source": "app-partner-api", "type": "serving", "target": "app-trip-planner"}],
}
PROPOSAL_BLOCK = {  # errors: a new flow to the eliminated gateway (PF-12) and rider data reached across zones (PF-22)
    "id": "CR-12", "title": "Fare capping through the legacy gateway", "targets": [DECISION_TARGET],
    "changes": {"app-fare-engine": {"lifecycle": "retiring"}},
    "add_relationships": [{"source": DECISION_TARGET, "type": "flow", "target": "app-legacy-gateway"}],
    "cites_adrs": ["ADR1"],
}
EXPLORER_DATA = re.compile(r'<script type="application/json" id="aea-data">(.*?)</script>', re.DOTALL)


# ---------------------------------------------------------------- workspace


def shift_dates(folder: Path, today: dt.date) -> int:
    """Moves every real YYYY-MM-DD date in the YAML files under `folder` by (today - REFERENCE_DATE) days, in place;
    returns how many were moved. Only the temporary copy is ever passed here."""
    delta = today - REFERENCE_DATE
    moved = 0

    def move(match):
        nonlocal moved
        try:
            when = dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return match.group(0)
        moved += 1
        return (when + delta).isoformat()

    for path in sorted(folder.rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        path.write_text(ISO_DATE.sub(move, text), encoding="utf-8", newline="\n")
    return moved


class Run:
    """One CLI invocation: exit code, stdout, stderr and the stdout parsed as JSON (None when it is not JSON)."""

    def __init__(self, argv, code: int, stdout: str, stderr: str):
        self.argv, self.code, self.stdout, self.stderr = argv, code, stdout, stderr
        try:
            self.data = json.loads(stdout) if stdout.strip() else None
        except json.JSONDecodeError:
            self.data = None

    @property
    def crashed(self) -> bool:
        return "Traceback (most recent call last)" in self.stderr or "Traceback (most recent call last)" in self.stdout


class Scenario:
    """A scenario's temporary workspace and its assertion log."""

    def __init__(self, name: str, workdir: Path, today: dt.date):
        self.name = name
        self.work = workdir
        self.repo = workdir / "repo"
        shutil.copytree(FIXTURES / name, self.repo)
        shift_dates(self.repo, today)
        self.today = today
        self.assertions: list[dict] = []

    def cli(self, *argv) -> Run:
        argv = [str(a) for a in argv]
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        env.pop("PYTHONWARNINGS", None)
        done = subprocess.run([sys.executable, str(CLI), *argv], cwd=self.work, capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=TIMEOUT_SECONDS, check=False)
        return Run(argv, done.returncode, done.stdout, done.stderr)

    def expect(self, name: str, ok: bool, detail="") -> bool:
        self.assertions.append({"name": name, "ok": bool(ok), "detail": "" if ok else str(detail)[:300]})
        return bool(ok)

    def expect_clean(self, name: str, run: Run, code: int = 0) -> bool:
        """The command exited `code`, printed JSON and raised no traceback."""
        problem = ("traceback" if run.crashed else f"exit {run.code}, expected {code}" if run.code != code
                   else "stdout is not JSON" if run.data is None else "")
        return self.expect(name, not problem, problem + (f": {run.stderr.strip()[-200:]}" if problem and run.stderr.strip() else ""))

    # ------------------------------------------------------------ shared steps

    def check_passes(self):
        run = self.cli("check", "--repository", self.repo)
        if self.expect_clean("check exits 0 with JSON", run):
            counts = run.data.get("counts", {})
            self.expect("check ok with 0 errors and 0 warnings", run.data.get("ok") is True and counts.get("error") == 0
                        and counts.get("warning") == 0, f"counts {counts}; findings {run.data.get('findings')}")

    def tier_is(self, expected: str):
        run = self.cli("tier", "--repository", self.repo)
        if self.expect_clean("tier exits 0 with JSON", run):
            self.expect(f"tier resolves {expected}", run.data.get("tier") == expected and run.data.get("source") == "explicit",
                        f"tier {run.data.get('tier')!r} from {run.data.get('source')!r}")

    def pr_check(self, fmt: str, strict: bool, code: int = 0) -> Run:
        argv = ["pr-check", "--repository", self.repo, "--format", fmt] + (["--strict"] if strict else [])
        run = self.cli(*argv)
        self.expect_clean(f"pr-check --format {fmt}{' --strict' if strict else ''} exits {code}", run, code)
        return run

    def sarif_results(self, run: Run) -> list:
        if run.data is None:
            return []
        return [r for rr in run.data.get("runs", []) for r in rr.get("results", [])]

    def query(self, element: str) -> dict | None:
        run = self.cli("query", "--repository", self.repo, "--touches", element, "--max-bytes", MAX_BYTES)
        if not self.expect_clean(f"query --touches {element} exits 0", run):
            return None
        size = len(run.stdout.strip().encode("utf-8"))
        self.expect(f"query slice fits {MAX_BYTES} bytes", size <= MAX_BYTES and run.data.get("bytes", MAX_BYTES + 1) <= MAX_BYTES,
                    f"stdout {size} bytes, reported {run.data.get('bytes')}")
        self.expect("query found the element untruncated", run.data.get("ok") is True and run.data.get("truncated") is False
                    and [e.get("id") for e in run.data.get("elements", [])] == [element], f"{run.data}")
        return run.data

    def round_trip(self) -> Path | None:
        """export as ArchiMate® exchange XML, `init` a fresh repository and import it there; the fresh repository."""
        xml, fresh = self.work / "exchange.xml", self.work / "fresh"
        exported = self.cli("export", "--repository", self.repo, "--format", "archimate-xml", "--out", xml)
        if not self.expect_clean("export --format archimate-xml exits 0", exported) or not xml.is_file():
            return None
        if not self.expect_clean("init of a fresh repository exits 0", self.cli("init", "--repository", fresh)):
            return None
        imported = self.cli("import-archimate", xml, "--repository", fresh)
        if not self.expect_clean("import-archimate exits 0", imported):
            return None
        summary = imported.data.get("summary", {})
        self.expect("import adds every exported element and relationship",
                    imported.data.get("ok") is True and summary.get("elements_added") == exported.data.get("elements")
                    and summary.get("relationships_added") == exported.data.get("relationships")
                    and summary.get("elements_skipped") == 0 and summary.get("relationships_skipped") == 0,
                    f"exported {exported.data.get('elements')}/{exported.data.get('relationships')}; summary {summary}")
        rechecked = self.cli("check", "--repository", fresh)
        if self.expect_clean("check of the imported repository exits 0", rechecked):
            self.expect("imported repository has 0 errors", rechecked.data.get("counts", {}).get("error") == 0, rechecked.data.get("findings"))
        return fresh

    def result(self) -> dict:
        passed = sum(1 for a in self.assertions if a["ok"])
        return {"name": self.name, "tier": EXPECTED_TIER[self.name], "ok": passed == len(self.assertions) > 0,
                "passed": passed, "failed": len(self.assertions) - passed, "assertions": self.assertions}


# ---------------------------------------------------------------- evidence round trip


def evidence_map(repo: Path) -> dict:
    """{element id or relationship label: (the five evidence fields as text)} for every evidenced item of a repository."""
    found = {}
    for path in sorted((repo / "model").glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        items = [(e.get("id"), e) for e in data.get("elements") or [] if isinstance(e, dict)]
        items += [(f"{r.get('source')} -[{r.get('type')}]-> {r.get('target')}", r) for r in data.get("relationships") or [] if isinstance(r, dict)]
        for key, item in items:
            values = tuple(None if item.get(f) is None else str(item[f]) for f in EVIDENCE_FIELDS)
            if any(v is not None for v in values):
                found[key] = values
    return dict(sorted(found.items()))


# ---------------------------------------------------------------- scenarios


def greenfield(s: Scenario):
    s.check_passes()
    s.tier_is("lite")
    run = s.pr_check("sarif", strict=False)
    s.expect("SARIF is version 2.1.0 with 0 results", run.data is not None and run.data.get("version") == "2.1.0"
             and s.sarif_results(run) == [], s.sarif_results(run))
    s.query("app-quote-portal")
    s.round_trip()


def brownfield_modernization(s: Scenario):
    s.check_passes()
    s.tier_is("initiative")
    run = s.cli("process", "--repository", s.repo, "--format", "json")
    if s.expect_clean("process --format json exits 0", run):
        states = run.data.get("summary", {}).get("by_state", {})
        s.expect("process ok with baseline and target processes", run.data.get("ok") is True and states.get("baseline", 0) > 0
                 and states.get("target", 0) > 0, f"ok {run.data.get('ok')}, by_state {states}")
        roots = run.data.get("tree") or []
        s.expect("process tree roots are L1 with no parent", bool(roots) and all(r.get("level") == "L1" and r.get("parent") is None for r in roots),
                 [(r.get("id"), r.get("level"), r.get("parent")) for r in roots])
        levels = sorted({lvl for state in run.data.get("summary", {}).get("by_level", {}).values() for lvl, n in state.items() if n})
        s.expect("processes span L1-L3", levels == ["L1", "L2", "L3"], levels)
    data = s.query("app-route-engine")
    if data is not None:
        adrs = {a.get("id"): a.get("status") for a in data.get("adrs", [])}
        s.expect("query returns the governing accepted ADR, not the superseded one", adrs == {"ADR2": "accepted"}, adrs)
        s.expect("query returns the cited Principle", [p.get("id") for p in data.get("constraints_and_principles", [])] == ["pr-api-first"],
                 data.get("constraints_and_principles"))
    run = s.pr_check("json", strict=True)
    s.expect("strict pr-check reports 0 findings", run.data is not None and run.data.get("ok") is True and run.data.get("findings") == [],
             run.data and run.data.get("findings"))


def regulated_organization(s: Scenario):
    s.check_passes()
    s.tier_is("enterprise")
    run = s.cli("process", "--repository", s.repo, "--format", "json")
    if s.expect_clean("process --format json exits 0", run):
        levels = sorted({lvl for state in run.data.get("summary", {}).get("by_level", {}).values() for lvl, n in state.items() if n})
        s.expect("process ok spanning L1-L4", run.data.get("ok") is True and levels == ["L1", "L2", "L3", "L4"], levels)
    data = s.query("app-adjudication-engine")
    if data is not None:
        states = {a.get("id"): a.get("dispensation_state") for a in data.get("adrs", []) if "dispensation" in a}
        s.expect("query carries dispensation_state active for the dispensed ADR", states == {"ADR2": "active"}, states)
        s.expect("query carries the conflicting Principle", any(a.get("conflicts_with") == ["pr-member-data-minimised"] for a in data.get("adrs", [])),
                 data.get("adrs"))
        s.expect("query raises no evidence alert", data.get("evidence_alerts") == [], data.get("evidence_alerts"))
    run = s.pr_check("sarif", strict=True)
    s.expect("strict SARIF has 0 results", run.data is not None and s.sarif_results(run) == [], s.sarif_results(run))
    before = evidence_map(s.repo)
    s.expect("fixture states evidence on elements and relationships", len(before) >= 5 and any("-[" in k for k in before), sorted(before))
    fresh = s.round_trip()
    if fresh is not None:
        after = evidence_map(fresh)
        lost = sorted(k for k in before if after.get(k) != before[k])
        s.expect("exchange round trip keeps every evidence field", not lost and before == after, f"changed or lost: {lost}")


def negative_evidence_unknown(s: Scenario):
    run = s.cli("check", "--repository", s.repo)
    s.expect("check does not crash", not run.crashed and run.data is not None, run.stderr.strip()[-200:])
    if run.data is not None:
        got = sorted((f["severity"], f["rule"], f.get("element") or f.get("relationship") or "") for f in run.data.get("findings", []))
        s.expect("check flags exactly the expected evidence findings", got == NEGATIVE_FINDINGS, got)
        s.expect("check exits 0 with ok true (warnings, no errors)", run.code == 0 and run.data.get("ok") is True
                 and run.data.get("counts", {}).get("warning") == 3, f"exit {run.code}, counts {run.data.get('counts')}")
    lenient = s.pr_check("json", strict=False, code=0)
    s.expect("lenient pr-check passes but still lists the 3 warnings", lenient.data is not None and lenient.data.get("ok") is True
             and lenient.data.get("counts", {}).get("warning") == 3, lenient.data and lenient.data.get("counts"))
    strict = s.pr_check("json", strict=True, code=1)
    s.expect("strict pr-check fails with ok false", strict.data is not None and strict.data.get("ok") is False, strict.data and strict.data.get("ok"))
    sarif = s.pr_check("sarif", strict=True, code=1)
    rule_ids = sorted(r.get("ruleId") for r in s.sarif_results(sarif))
    s.expect("strict SARIF lists the 3 evidence rules", rule_ids == sorted(r for _, r, _ in NEGATIVE_FINDINGS), rule_ids)
    gate = s.cli("gate-check", "--repository", s.repo, "--gate", "ef")
    if s.expect("gate-check --gate ef returns JSON without a crash", not gate.crashed and gate.data is not None, gate.stderr.strip()[-200:]):
        items = [i for g in gate.data.get("gates", []) for i in g.get("items", []) if i.get("check") == "evidence-provenance"]
        item = items[0] if items else {}
        unknown = sorted(e for e in item.get("elements", []) if f"`{e}` (evidence unknown)" in item.get("detail", ""))
        s.expect("gate ef warns on every `evidence: unknown` item", item.get("status") == "warn" and unknown == NEGATIVE_UNKNOWN,
                 f"status {item.get('status')}, unknown {unknown}")
    data = s.query("goal-self-checkout")
    if data is not None:
        alerts = sorted((a.get("rule"), a.get("element")) for a in data.get("evidence_alerts", []))
        s.expect("query surfaces the contradiction alert", alerts == [("evidence-contradiction", "goal-self-checkout")], alerts)


def impact_trust_lineage(s: Scenario):
    s.check_passes()
    s.tier_is("initiative")
    argv = ("impact", "--repository", s.repo, "--target", IMPACT_TARGET, "--direction", "downstream", "--max-depth", 3)
    run = s.cli(*argv)
    if s.expect_clean("impact --target downstream exits 0 with JSON", run):
        data = run.data
        got = {b: [(r.get("id"), r.get("hop")) for r in data.get("impacted", {}).get(b, [])] for b in IMPACT_EXPECTED}
        for bucket, expected in IMPACT_EXPECTED.items():
            s.expect(f"impact {bucket} bucket is exact", got.get(bucket) == expected, got.get(bucket))
        via = sorted((r["id"], r["path"][-1].get("relationship_type"), r["path"][-1].get("via"))
                     for r in data.get("impacted", {}).get("potential", []) if r.get("path"))
        s.expect("potential impact names its weak edge or its process and ADR co-mention",
                 via == [("app-refill-notifier", "process-reference", "PR2"), ("app-stock-analytics", "association", None),
                         ("data-refill-order", "process-reference", "PR2"), ("node-edge-gateway", "adr-reference", "ADR2")], via)
        s.expect("impact --target states the dependency direction contract", data.get("direction_semantics") == "dependency",
                 data.get("direction_semantics"))
        crossings = [(c.get("from_id"), c.get("to_id"), c.get("from_zone"), c.get("to_zone"), c.get("relationship_type"), c.get("hop"))
                     for c in data.get("trust_zone_crossings", [])]
        s.expect("downstream trust zone crossing dmz -> internal", crossings == IMPACT_CROSSINGS, crossings)
        lineage = [(d.get("id"), d.get("pii"), d.get("data_classification"), d.get("hop")) for d in data.get("data_lineage", [])]
        s.expect("downstream data lineage lists the co-mentioned refill order", lineage == IMPACT_LINEAGE, lineage)
        s.expect("affected processes in natural order", [p.get("id") for p in data.get("affected_processes", [])] == ["PR1", "PR2", "PR3", "PR10"],
                 data.get("affected_processes"))
        s.expect("affected ADRs name the governed elements", {a.get("id"): a.get("matched") for a in data.get("affected_adrs", [])}
                 == {"ADR1": ["app-dispensing-core"], "ADR2": ["app-refill-portal", "node-edge-gateway"]},
                 data.get("affected_adrs"))
        rows = [r for bucket in data.get("impacted", {}).values() for r in bucket]
        s.expect("every impact row carries an evidence summary", bool(rows) and all("evidence_status" in r and "evidence_flags" in r for r in rows),
                 [r.get("id") for r in rows if "evidence_status" not in r])
        again = s.cli(*argv, "--format", "json")
        s.expect("impact --target JSON is deterministic and json is the default", again.stdout == run.stdout, "stdout differs")
        xml = s.work / "impact-exchange.xml"
        exported = s.cli("export", "--repository", s.repo, "--format", "archimate-xml", "--out", xml)
        if s.expect_clean("export --format archimate-xml exits 0", exported) and xml.is_file():
            text = xml.read_text(encoding="utf-8")
            mapped = [d[0] for d in IMPACT_BOTH_LINEAGE if f'identifier="id-{d[0]}" xsi:type="DataObject"' in text]
            s.expect("lineage Data Entities map to ArchiMate® Data Objects through the rule pack",
                     mapped == [d[0] for d in IMPACT_BOTH_LINEAGE], mapped)
    both = s.cli("impact", "--repository", s.repo, "--target", IMPACT_TARGET, "--direction", "both", "--max-depth", 3)
    if s.expect_clean("impact --target both exits 0", both):
        crossings = [(c.get("from_id"), c.get("to_id"), c.get("from_zone"), c.get("to_zone"), c.get("relationship_type"), c.get("hop"))
                     for c in both.data.get("trust_zone_crossings", [])]
        s.expect("both: trust zone crossings dmz -> internal -> restricted", crossings == IMPACT_BOTH_CROSSINGS, crossings)
        lineage = [(d.get("id"), d.get("pii"), d.get("data_classification"), d.get("hop")) for d in both.data.get("data_lineage", [])]
        s.expect("both: data lineage lists both Data Entities, the patient profile as restricted PII", lineage == IMPACT_BOTH_LINEAGE, lineage)
    md = s.cli("impact", "--repository", s.repo, "--target", IMPACT_TARGET, "--direction", "downstream", "--format", "md")
    s.expect("impact --format md has every section", md.code == 0 and all(h in md.stdout for h in (
        "## Direct (3)", "## Trust zone crossings", "## Data lineage and PII exposure", "## Affected processes", "## Affected ADRs")),
        f"exit {md.code}: {md.stderr.strip()[-200:]}")
    up = s.cli("impact", "--repository", s.repo, "--target", IMPACT_TARGET, "--direction", "upstream", "--max-depth", 2)
    if s.expect_clean("impact --target upstream exits 0", up):
        direct = [r.get("id") for r in up.data.get("impacted", {}).get("direct", [])]
        s.expect("upstream follows dependency: the portal relies on its hosting and on the refill order it accesses",
                 direct == ["data-refill-order", "tsvc-edge-hosting"], direct)
    partial = s.cli("impact", "--repository", s.repo, "--target", f"{IMPACT_TARGET},no-such-element")
    s.expect("a partly unknown --target exits 0 and lists the unknown id",
             partial.code == 0 and partial.data is not None and partial.data.get("unknown_targets") == ["no-such-element"],
             f"exit {partial.code}")
    missing = s.cli("impact", "--repository", s.repo, "--target", "app-refill-portl,no-such-element")
    s.expect("an all-unknown --target exits 2 with a suggestion",
             missing.code == 2 and "did you mean app-refill-portal" in missing.stderr and not missing.crashed, f"exit {missing.code}: {missing.stderr[-200:]}")
    path = s.repo / "model" / "application.yaml"
    original = path.read_text(encoding="utf-8")
    path.write_text(original.replace("    pii: true\n", "    pii: maybe\n").replace("data_classification: internal", "data_classification: secret"),
                    encoding="utf-8", newline="\n")
    bad = s.cli("check", "--repository", s.repo)
    if s.expect("check of a bad pii value returns JSON without a crash", not bad.crashed and bad.data is not None, bad.stderr.strip()[-200:]):
        got = sorted((f["severity"], f["rule"], f.get("element")) for f in bad.data.get("findings", []) if f.get("element"))
        pii = [f for f in bad.data.get("findings", []) if f.get("element") == "data-patient-profile"]
        s.expect("check flags the bad pii as an error and the unknown classification as a warning",
                 bad.code == 1 and got == [("error", "schema", "data-patient-profile"), ("warning", "sensitivity-attribute", "data-refill-order")]
                 and "`pii` must be true or false" in (pii[0]["message"] if pii else ""), got)
    path.write_text(original, encoding="utf-8", newline="\n")


def fixture_ids(repo: Path) -> list[str]:
    """Every element id the repository's layer files state, as written."""
    ids = []
    for path in sorted((repo / "model").glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        ids += [e["id"] for e in data.get("elements") or [] if isinstance(e, dict) and isinstance(e.get("id"), str)]
    return ids


def by_id(rows) -> dict:
    return {r.get("id"): r for r in rows or [] if isinstance(r, dict)}


def decision_pack_steps(s: Scenario):
    """`decision-pack` on the ticketing app: tier, route, signals, impact, governance, portfolio, checklist; md; exit 2."""
    argv = ("decision-pack", "--repository", s.repo, "--target", DECISION_TARGET)
    run = s.cli(*argv, "--format", "json")
    if s.expect_clean("decision-pack --format json exits 0", run):
        data, risk = run.data, run.data.get("risk", {})
        s.expect("decision-pack is critical with a full-board review route (score 15)",
                 (risk.get("tier"), risk.get("route"), risk.get("score"), data.get("review_pack", {}).get("route")) == ("critical", "full-board", 15, "full-board"),
                 {k: risk.get(k) for k in ("tier", "route", "score", "floor_applied")})
        s.expect("decision-pack raises exactly the expected DEC signals", [x.get("rule") for x in risk.get("signals", [])] == DECISION_SIGNALS,
                 [(x.get("rule"), x.get("points")) for x in risk.get("signals", [])])
        impact = data.get("impact", {})
        s.expect("decision-pack impact: direct, indirect and the eliminated gateway as potential",
                 impact.get("direct") == ["app-fare-engine", "cap-fare-collection"]
                 and impact.get("indirect") == ["data-rider-account", "obj-mobile-share", "goal-mobile-tickets"]
                 and "app-legacy-gateway" in (impact.get("potential") or []), {k: impact.get(k) for k in ("direct", "indirect", "potential")})
        crossings = [(c.get("from_id"), c.get("to_id"), c.get("from_zone"), c.get("to_zone"), c.get("relationship_type"), c.get("hop"))
                     for c in impact.get("trust_zone_crossings", [])]
        s.expect("decision-pack trust zone crossings dmz -> internal -> restricted, both ways", crossings == DECISION_CROSSINGS, crossings)
        adrs = by_id(data.get("governance", {}).get("adrs"))
        dispensation = (adrs.get("ADR1") or {}).get("dispensation") or {}
        s.expect("decision-pack: ADR1's dispensation DS1 is expiring within the horizon, covering its departure",
                 (dispensation.get("label"), dispensation.get("state"), dispensation.get("cited")) == ("DS1", "expiring", [DISPENSATION])
                 and adrs.get("ADR1", {}).get("departs_without_cover") is False, adrs.get("ADR1"))
        s.expect("decision-pack: ADR2 is due for review (review_date passed)", adrs.get("ADR2", {}).get("review_required") is True
                 and adrs.get("ADR1", {}).get("review_required") is False, {a: (r.get("review_required")) for a, r in adrs.items()})
        portfolio = data.get("portfolio", {})
        time_rows = {r.get("id"): (r.get("disposition"), r.get("rule")) for r in portfolio.get("time", [])}
        s.expect("decision-pack TIME: stated Migrate, derived Eliminate and Invest",
                 time_rows.get("app-fare-engine") == ("Migrate", "TIME-1") and time_rows.get("app-legacy-gateway") == ("Eliminate", "TIME-3")
                 and time_rows.get("app-ticket-app") == ("Invest", "TIME-5"), time_rows)
        sunset = [(r.get("id"), r.get("state")) for r in portfolio.get("sunset", [])]
        s.expect("decision-pack sunset: the fare engine reaches its sunset within the horizon", sunset == [("app-fare-engine", "within-horizon")], sunset)
        checklist = {c.get("rule"): c.get("status") for c in data.get("review_pack", {}).get("checklist", [])}
        s.expect("decision-pack checklist: DEC-1, DEC-2 and DEC-8 pass, DEC-3 and DEC-4 warn",
                 [checklist.get(r) for r in ("DEC-1", "DEC-2", "DEC-8", "DEC-3", "DEC-4")] == ["pass", "pass", "pass", "warn", "warn"], checklist)
        assessment = data.get("assessment") or {}
        s.expect("decision-pack assessment is complete and the full-board route is not provisional",
                 (assessment.get("status"), assessment.get("provisional"), data.get("review_pack", {}).get("provisional")) == ("complete", False, False),
                 {k: assessment.get(k) for k in ("status", "provisional", "reasons")})
        again = s.cli(*argv)
        s.expect("decision-pack JSON is deterministic and json is the default", again.stdout == run.stdout, "stdout differs")
    md = s.cli(*argv, "--format", "md")
    s.expect("decision-pack --format md carries the tier, signals, dispensation, TIME, checklist and trademark notice",
             md.code == 0 and not md.crashed and md.stdout.startswith(f"# Decision review pack: {DECISION_TARGET}\n") and all(h in md.stdout for h in (
                 "**Risk tier: critical** (score 15); review route: **full-board**", "## Why this tier", "| DEC-3 | 1 |",
                 "## Governing ADRs and dispensations", "DS1: expiring", "## Portfolio: TIME and sunset", "Migrate (TIME-1",
                 "within-horizon", "## Review checklist", "TOGAF® and ArchiMate® are registered trademarks")),
             f"exit {md.code}: {md.stderr.strip()[-200:]}")
    missing = s.cli("decision-pack", "--repository", s.repo, "--target", "no-such-app")
    s.expect("decision-pack with no target in the model exits 2", missing.code == 2 and not missing.crashed, f"exit {missing.code}")


def preflight_steps(s: Scenario):
    """`preflight` on a warnings-only proposal (lenient 0, strict 1, md) and a blocking one (PF-12, PF-22, drift; SARIF)."""
    warn_path, block_path = s.work / "proposal-warn.json", s.work / "proposal-block.yaml"
    warn_path.write_text(json.dumps(PROPOSAL_WARN, indent=2) + "\n", encoding="utf-8", newline="\n")
    block_path.write_text(yaml.safe_dump(PROPOSAL_BLOCK, sort_keys=False), encoding="utf-8", newline="\n")
    before = {p.name: p.read_bytes() for p in sorted((s.repo / "model").glob("*.yaml"))}

    lenient = s.cli("preflight", "--repository", s.repo, "--proposal", warn_path, "--format", "json")
    if s.expect_clean("preflight of a warnings-only proposal exits 0 (lenient)", lenient, 0):
        data = lenient.data
        s.expect("lenient preflight passes on exactly PF-4 and PF-23, both warnings",
                 data.get("verdict") == "pass" and data.get("strict") is False and data.get("targets") == ["data-timetable"]
                 and [(f.get("rule"), f.get("severity")) for f in data.get("findings", [])] == [("PF-4", "warning"), ("PF-23", "warning")],
                 [(f.get("rule"), f.get("severity")) for f in data.get("findings", [])])
        s.expect("lenient preflight sections: principles and boundaries warn, drift and sunset pass",
                 data.get("sections") == {"principles": "warn", "drift": "pass", "boundaries": "warn", "sunset": "pass"}, data.get("sections"))
        s.expect("lenient preflight scores the change moderate, as decision-pack would",
                 (data.get("risk", {}).get("tier"), data.get("risk", {}).get("route")) == ("moderate", "design-authority"), data.get("risk"))
        s.expect("lenient preflight assessment is complete (every reached application zoned, every data entity classified)",
                 (data.get("assessment") or {}).get("status") == "complete", (data.get("assessment") or {}).get("reasons"))
    strict = s.cli("preflight", "--repository", s.repo, "--proposal", warn_path, "--format", "json", "--strict")
    if s.expect_clean("preflight --strict of the same proposal exits 1", strict, 1):
        s.expect("strict preflight fails on warnings alone", strict.data.get("verdict") == "fail" and strict.data.get("strict") is True
                 and strict.data.get("counts", {}).get("error") == 0, strict.data.get("counts"))
    md = s.cli("preflight", "--repository", s.repo, "--proposal", warn_path, "--format", "md")
    s.expect("preflight --format md names the proposal, the verdict and the trademark notice",
             md.code == 0 and md.stdout.startswith("# Pre-flight: CR-13 Open the timetable to partners\n")
             and "**Verdict: PASS (review required: design-authority)**" in md.stdout and "## Principles and constraints in play" in md.stdout
             and "TOGAF® and ArchiMate® are registered trademarks" in md.stdout, f"exit {md.code}: {md.stderr.strip()[-200:]}")

    block = s.cli("preflight", "--repository", s.repo, "--proposal", block_path, "--format", "json")
    if s.expect_clean("preflight of a blocking proposal exits 1 even when lenient", block, 1):
        data = block.data
        found = {(f.get("rule"), f.get("severity"), f.get("element")) for f in data.get("findings", [])}
        s.expect("blocking preflight: PF-12 on the eliminated gateway, PF-22 on rider data across a zone boundary",
                 data.get("verdict") == "fail" and ("PF-12", "error", "app-legacy-gateway") in found
                 and ("PF-22", "error", "data-rider-account") in found, sorted(found, key=str))
        s.expect("blocking preflight drift: PF-11 for a material change with no gap declared",
                 ("PF-11", "warning", "app-fare-engine") in found and data.get("drift", {}).get("proposed", {}).get("app-fare-engine") == ["lifecycle"],
                 data.get("drift"))
        rules = {f.get("rule") for f in data.get("findings", [])}
        s.expect("blocking preflight also flags the expiring dispensation, crossings, sunset and TIME dependencies",
                 {"PF-3", "PF-4", "PF-20", "PF-21", "PF-31", "PF-32", "PF-33"} <= rules, sorted(rules))
        s.expect("blocking preflight sections: drift and boundaries fail, principles and sunset warn",
                 data.get("sections") == {"principles": "warn", "drift": "fail", "boundaries": "fail", "sunset": "warn"}, data.get("sections"))
        sensitive = [(d.get("id"), d.get("crosses_zone")) for d in data.get("boundaries", {}).get("sensitive_data", [])]
        s.expect("blocking preflight: critical risk, rider account crosses a zone, the Principle in play",
                 data.get("risk", {}).get("tier") == "critical" and sensitive == [("data-rider-account", True)]
                 and [p.get("id") for p in data.get("principles_in_play", [])] == ["pr-real-time-fares"],
                 {"risk": data.get("risk"), "sensitive": sensitive, "principles": data.get("principles_in_play")})
    sarif = s.cli("preflight", "--repository", s.repo, "--proposal", block_path, "--format", "sarif")
    if s.expect_clean("preflight --format sarif of the blocking proposal exits 1", sarif, 1):
        results = s.sarif_results(sarif)
        errors = sorted({r.get("ruleId") for r in results if r.get("level") == "error"})
        driver = (sarif.data.get("runs") or [{}])[0].get("tool", {}).get("driver", {})
        version = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]["version"]
        s.expect("preflight SARIF is 2.1.0 from bmad-aea at the module version, PF-12 and PF-22 as errors",
                 sarif.data.get("version") == "2.1.0" and "sarif-2.1.0" in str(sarif.data.get("$schema"))
                 and (driver.get("name"), driver.get("version")) == ("bmad-aea", version) and errors == ["PF-12", "PF-22"],
                 {"version": sarif.data.get("version"), "driver": (driver.get("name"), driver.get("version")), "errors": errors})
    unzoned_path = s.work / "proposal-unzoned.json"
    unzoned_path.write_text(json.dumps(PROPOSAL_UNZONED, indent=2) + "\n", encoding="utf-8", newline="\n")
    unzoned = s.cli("preflight", "--repository", s.repo, "--proposal", unzoned_path, "--format", "json")
    if s.expect_clean("preflight of a new unzoned application exits 0 (lenient)", unzoned, 0):
        found = [(f.get("rule"), f.get("severity"), f.get("element"), f.get("reasons")) for f in unzoned.data.get("findings", [])
                 if f.get("rule") in ("PF-40", "PF-41")]
        s.expect("unzoned preflight: PF-41 warns on the new partner API alone, no error, assessment incomplete",
                 found == [("PF-41", "warning", "app-partner-api", ["missing-trust-zone"])] and unzoned.data.get("counts", {}).get("error") == 0
                 and (unzoned.data.get("assessment") or {}).get("status") == "assessment_incomplete", found)
    unzoned_strict = s.cli("preflight", "--repository", s.repo, "--proposal", unzoned_path, "--format", "json", "--strict")
    s.expect("preflight --strict of the unzoned application exits 1 on PF-41",
             unzoned_strict.code == 1 and not unzoned_strict.crashed and (unzoned_strict.data or {}).get("verdict") == "fail",
             f"exit {unzoned_strict.code}")
    after = {p.name: p.read_bytes() for p in sorted((s.repo / "model").glob("*.yaml"))}
    s.expect("preflight never writes a proposal into the model", after == before, sorted(k for k in before if after.get(k) != before[k]))


def explorer_steps(s: Scenario):
    """`explore --as-of`: the offline page, its CSP, the embedded `aea-explorer/1` data, a byte-identical rerun, exit 2."""
    as_of = s.today.isoformat()
    first = s.cli("explore", "--repository", s.repo, "--as-of", as_of)
    page = s.repo / "views" / "explorer.html"
    if not (s.expect_clean("explore --as-of exits 0 with a JSON summary", first) and s.expect("explore writes views/explorer.html", page.is_file())):
        return
    html = page.read_text(encoding="utf-8")
    s.expect("explorer page is self-contained: a CSP meta tag and no external resource",
             html.startswith("<!DOCTYPE html>") and '<meta http-equiv="Content-Security-Policy" content="default-src \'none\';' in html
             and "connect-src" not in html and "<link " not in html and " src=\"http" not in html, html[:300])
    found = EXPLORER_DATA.search(html)
    try:
        data = json.loads(found.group(1)) if found else None
    except json.JSONDecodeError:
        data = None
    version = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]["version"]
    if s.expect("explorer embeds aea-explorer/1 JSON at the module version and the --as-of date",
                isinstance(data, dict) and data.get("schema") == "aea-explorer/1" and data.get("module_version") == version
                and data.get("as_of") == as_of and first.data.get("as_of") == as_of,
                {k: (data or {}).get(k) for k in ("schema", "module_version")}):
        counts = data.get("counts", {})
        s.expect("explorer counts every element, both ADRs and the dispensation",
                 counts.get("elements") == len(fixture_ids(s.repo)) and counts.get("adrs") == 2 and counts.get("dispensations") == 1, counts)
        rows = by_id(data.get("elements"))
        fare, rider = rows.get("app-fare-engine") or {}, rows.get("data-rider-account") or {}
        s.expect("explorer agrees with decision-pack on TIME, sunset and sensitive data",
                 (fare.get("time") or {}).get("disposition") == "Migrate" and (fare.get("sunset") or {}).get("state") == "within-horizon"
                 and rider.get("sensitive") is True and rider.get("trust_zone") == "restricted", {"fare": fare, "rider": rider})
        s.expect("explorer governance: DS1 expiring, cited by ADR1",
                 [(d.get("id"), d.get("state"), d.get("cited_by")) for d in data.get("dispensations", [])] == [(DISPENSATION, "expiring", ["ADR1"])],
                 data.get("dispensations"))
    again = s.cli("explore", "--repository", s.repo, "--as-of", as_of, "--out", s.work / "explorer-again.html")
    second = s.work / "explorer-again.html"
    s.expect("explore with the same --as-of writes a byte-identical file", again.code == 0 and second.is_file()
             and second.read_bytes() == page.read_bytes(), f"exit {again.code}")
    s.expect("explorer HTML uses LF line endings", b"\r" not in page.read_bytes())
    bad = s.cli("explore", "--repository", s.repo, "--as-of", "2026-13-45")
    s.expect("explore with an impossible --as-of exits 2", bad.code == 2 and not bad.crashed, f"exit {bad.code}")


def decision_preflight_explorer(s: Scenario):
    run = s.cli("check", "--repository", s.repo)
    if s.expect_clean("check exits 0 with JSON", run):
        rules = sorted({(f.get("severity"), f.get("rule")) for f in run.data.get("findings", [])})
        s.expect("check has 0 errors and flags the overdue ADR review", run.data.get("counts", {}).get("error") == 0
                 and ("warning", "adr-review-required") in rules, rules)
    s.tier_is("initiative")
    decision_pack_steps(s)
    preflight_steps(s)
    explorer_steps(s)


def write_manifest(s: Scenario, change) -> None:
    """Applies `change` to the temporary copy's manifest.yaml (never the fixture)."""
    path = s.repo / "manifest.yaml"
    manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(manifest)
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8", newline="\n")


def baseline_dispensations(s: Scenario):
    dispensed_rule, target, dispensation = "include-ref-eliminated", "cap-kyc", "DISP-001"
    run = s.cli("check", "--repository", s.repo)
    if s.expect_clean("check exits 0 with JSON", run):
        counts = run.data.get("counts", {})
        s.expect("check ok with 0 errors, 0 warnings and 2 dispensed findings", run.data.get("ok") is True and counts.get("error") == 0
                 and counts.get("warning") == 0 and counts.get("dispensed") == 2, counts)
        hits = [f for f in run.data.get("findings", []) if f.get("rule") == dispensed_rule]
        s.expect("the eliminated-baseline references are kept at info, dispensed by DISP-001",
                 len(hits) == 2 and all(f.get("severity") == "info" and f.get("dispensed_from") == "error" and f.get("element") == target
                                        and (f.get("dispensation") or {}).get("id") == dispensation for f in hits), hits)
        s.expect("each dispensed finding names its baseline origin",
                 bool(hits) and all((f.get("origin") or {}).get("include") == "enterprise-core" and (f.get("origin") or {}).get("ref") == "v1.4.0"
                                    for f in hits), [f.get("origin") for f in hits])
        rows = [(d.get("id"), d.get("state"), d.get("dispensed"), d.get("owner")) for d in run.data.get("dispensations") or []]
        s.expect("check summarizes the dispensation as active", rows == [(dispensation, "active", 2, "CTO")], rows)
    s.tier_is("lite")
    s.pr_check("json", strict=True)
    run = s.pr_check("sarif", strict=False)
    results = [r for r in s.sarif_results(run) if r.get("ruleId") == dispensed_rule]
    s.expect("SARIF 2.1.0 reports the dispensed findings at error level as accepted suppressions",
             run.data is not None and run.data.get("version") == "2.1.0" and len(results) == 2
             and all(r.get("level") == "error" and [x.get("status") for x in r.get("suppressions", [])] == ["accepted"]
                     and dispensation in r["suppressions"][0].get("justification", "") for r in results), results)
    props = ((run.data or {}).get("runs") or [{}])[0].get("properties") or {}
    s.expect("SARIF run properties carry the baseline and the dispensation",
             [b.get("id") for b in props.get("baselines", [])] == ["enterprise-core"]
             and [(d.get("id"), d.get("state")) for d in props.get("dispensations", [])] == [(dispensation, "active")], props)
    if importlib.util.find_spec("docx") is None:
        for name in ("publish --pack governance exits 0", "publish lists the baseline and the dispensation"):  # same count either way
            s.expect(name + " (python-docx not installed: not run)", True)
    else:
        out = s.work / "publish"
        published = s.cli("publish", "--repository", s.repo, "--pack", "governance", "--out", out, "--pdf", "never", "--rasterizer", "none")
        if s.expect_clean("publish --pack governance exits 0", published):
            data = published.data
            s.expect("publish lists the baseline and the dispensation",
                     [b.get("id") for b in data.get("baselines", [])] == ["enterprise-core"]
                     and [(d.get("id"), d.get("dispensed")) for d in data.get("dispensations", [])] == [(dispensation, 2)]
                     and (data.get("check") or {}).get("dispensed") == 2, {k: data.get(k) for k in ("baselines", "dispensations", "check")})
    expired = (s.today - dt.timedelta(days=1)).isoformat()
    write_manifest(s, lambda m: m["dispensations"][0].update(expires=expired))
    run = s.cli("check", "--repository", s.repo)
    if s.expect_clean("check with the dispensation expired exits 1", run, 1):
        hits = [f for f in run.data.get("findings", []) if f.get("rule") == dispensed_rule]
        s.expect("the expired dispensation enforces both findings again as errors",
                 len(hits) == 2 and all(f.get("severity") == "error" and "dispensation" not in f for f in hits), hits)
        notes = [(f.get("severity"), f.get("dispensation_id")) for f in run.data.get("findings", []) if f.get("rule") == "local-dispensation-expired"]
        s.expect("check warns local-dispensation-expired", notes == [("warning", dispensation)], notes)
    run = s.pr_check("sarif", strict=False, code=1)
    s.expect("SARIF has no suppressions once the dispensation expired",
             bool(s.sarif_results(run)) and all("suppressions" not in r for r in s.sarif_results(run)), s.sarif_results(run))
    write_manifest(s, lambda m: m.pop("dispensations"))
    run = s.cli("check", "--repository", s.repo)
    if s.expect_clean("check without dispensations exits 1", run, 1):
        s.expect("without dispensations the result carries no dispensation keys",
                 "dispensations" not in run.data and "dispensed" not in run.data.get("counts", {})
                 and not any({"dispensation", "dispensed_from", "dispensation_id"} & set(f) for f in run.data.get("findings", [])),
                 run.data.get("counts"))


RUNNERS = {"greenfield": greenfield, "brownfield_modernization": brownfield_modernization,
           "regulated_organization": regulated_organization, "negative_evidence_unknown": negative_evidence_unknown,
           "impact_trust_lineage": impact_trust_lineage, "decision_preflight_explorer": decision_preflight_explorer,
           "baseline_dispensations": baseline_dispensations}


# ---------------------------------------------------------------- run and report


def run_evals(scenarios=None, today: dt.date | None = None) -> dict:
    """Runs the named scenarios (default all, always in SCENARIOS order) and returns the deterministic report."""
    names = [n for n in SCENARIOS if scenarios is None or n in set(scenarios)]
    unknown = sorted(set(scenarios or []) - set(SCENARIOS))
    if unknown:
        raise ValueError(f"unknown scenario(s): {', '.join(unknown)}; choose from {', '.join(SCENARIOS)}")
    today = today or dt.date.today()
    results = []
    for name in names:
        with tempfile.TemporaryDirectory(prefix=f"aea-eval-{name}-") as tmp:
            scenario = Scenario(name, Path(tmp), today)
            try:
                RUNNERS[name](scenario)
            except Exception as exc:  # a runner bug or a CLI timeout is a failed scenario, not a crashed report
                scenario.expect("scenario completes", False, f"{type(exc).__name__}: {exc}")
            results.append(scenario.result())
    counts = {"scenarios": len(results), "passed": sum(r["ok"] for r in results), "failed": sum(not r["ok"] for r in results),
              "assertions": sum(len(r["assertions"]) for r in results), "assertions_failed": sum(r["failed"] for r in results)}
    return {"ok": bool(results) and counts["failed"] == 0, "reference_date": REFERENCE_DATE.isoformat(), "max_bytes": MAX_BYTES,
            "counts": counts, "scenarios": results}


def format_markdown(report: dict) -> str:
    c = report["counts"]
    lines = ["# aea end-to-end benchmark", "",
             f"**{'PASS' if report['ok'] else 'FAIL'}**: {c['passed']} of {c['scenarios']} scenarios passed, "
             f"{c['assertions'] - c['assertions_failed']} of {c['assertions']} assertions.", "",
             "| Scenario | Tier | Result | Assertions |", "| --- | --- | --- | --- |"]
    for r in report["scenarios"]:
        lines.append(f"| {r['name']} | {r['tier']} | {'PASS' if r['ok'] else 'FAIL'} | {r['passed']}/{r['passed'] + r['failed']} |")
    for r in report["scenarios"]:
        lines += ["", f"## {r['name']}", ""]
        for a in r["assertions"]:
            lines.append(f"- [{'x' if a['ok'] else ' '}] {a['name']}" + (f" - {a['detail']}" if a["detail"] else ""))
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run the aea end-to-end benchmark scenarios against the CLI.")
    parser.add_argument("--format", default="json", choices=["json", "md"], help="json (the default) or md")
    parser.add_argument("--scenario", action="append", choices=list(SCENARIOS), help="run only this scenario (repeatable; default all)")
    args = parser.parse_args(argv)
    report = run_evals(args.scenario)
    text = format_markdown(report) if args.format == "md" else json.dumps(report, indent=2, sort_keys=True) + "\n"
    sys.stdout.write(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

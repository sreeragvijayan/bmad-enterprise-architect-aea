# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""run_evals: the end-to-end benchmark suite for the aea architecture model CLI (aea_model.py).

Five synthetic repositories under evals/fixtures/ are each copied into a temporary folder (the fixtures are never
changed) and driven through the real CLI, one subprocess per command:

  greenfield                 lite tier: a single-team product; check, tier, SARIF pr-check, query --touches and an
                             ArchiMate® 3.2 exchange round trip into a freshly `init`-ed repository
  brownfield_modernization   initiative tier: L1-L3 baseline and target processes, an accepted and a superseded ADR
  regulated_organization     enterprise tier: verified evidence, L1-L4 processes, an ADR in conflict with a Principle
                             under an active dispensation, and a lossless evidence round trip through the exchange file
  negative_evidence_unknown  `evidence: unknown`, missing accountability and stale evidence: flagged deterministically,
                             never a crash and never a silent pass
  impact_trust_lineage       initiative tier (v2.3): `impact --target` across dmz, internal and restricted trust zones,
                             PII data lineage over TOGAF® Data Entities the pack writes as ArchiMate® Data Objects,
                             process and ADR co-mentions, its exit codes, and `check` validation of the sensitivity keys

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
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

EVALS_DIR = Path(__file__).resolve().parent
ROOT = EVALS_DIR.parent
FIXTURES = EVALS_DIR / "fixtures"
CLI = ROOT / "skills" / "aea" / "bmod-aea" / "scripts" / "aea_model.py"
REFERENCE_DATE = dt.date(2026, 12, 1)
MAX_BYTES = 2048
TIMEOUT_SECONDS = 180
ISO_DATE = re.compile(r"(?<![\d-])(\d{4})-(\d{2})-(\d{2})(?![\d-])")
EVIDENCE_FIELDS = ("evidence", "validation", "evidence_as_of", "verified_by", "verified_date")
SCENARIOS = ("greenfield", "brownfield_modernization", "regulated_organization", "negative_evidence_unknown", "impact_trust_lineage")
EXPECTED_TIER = {"greenfield": "lite", "brownfield_modernization": "initiative",
                 "regulated_organization": "enterprise", "negative_evidence_unknown": "lite", "impact_trust_lineage": "initiative"}
NEGATIVE_FINDINGS = [  # (severity, rule, subject): what `check` must report on the negative fixture, nothing more
    ("warning", "evidence-accountability", "req-offline-loans"),
    ("warning", "evidence-contradiction", "goal-self-checkout"),
    ("warning", "evidence-stale", "app-loans-kiosk"),
]
NEGATIVE_UNKNOWN = ["app-loans-kiosk -[access]-> data-loan", "drv-long-queues", "goal-self-checkout"]
IMPACT_TARGET = "app-refill-portal"
IMPACT_EXPECTED = {  # downstream from IMPACT_TARGET, --max-depth 3: {bucket: [(id, hop)]}, each in report order
    "direct": [("app-dispensing-core", 1), ("asvc-refill-api", 1), ("data-refill-order", 1), ("req-encrypt-patient-data", 1)],
    "indirect": [("cap-prescription-fulfilment", 2), ("data-patient-profile", 2), ("obj-online-share", 3)],
    "potential": [("app-refill-notifier", 1), ("node-edge-gateway", 1), ("app-stock-analytics", 2)],
    "unknown": [],
}
IMPACT_CROSSINGS = [("app-refill-portal", "app-dispensing-core", "dmz", "internal", "flow", 1),
                    ("app-refill-portal", "data-refill-order", "dmz", "internal", "access", 1),
                    ("app-dispensing-core", "data-patient-profile", "internal", "restricted", "access", 2)]
IMPACT_LINEAGE = [("data-refill-order", False, "internal", 1), ("data-patient-profile", True, "restricted", 2)]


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
                         ("node-edge-gateway", "adr-reference", "ADR2")], via)
        crossings = [(c.get("from_id"), c.get("to_id"), c.get("from_zone"), c.get("to_zone"), c.get("relationship_type"), c.get("hop"))
                     for c in data.get("trust_zone_crossings", [])]
        s.expect("trust zone crossings dmz -> internal -> restricted", crossings == IMPACT_CROSSINGS, crossings)
        lineage = [(d.get("id"), d.get("pii"), d.get("data_classification"), d.get("hop")) for d in data.get("data_lineage", [])]
        s.expect("data lineage lists both Data Entities, the patient profile as restricted PII", lineage == IMPACT_LINEAGE, lineage)
        s.expect("affected processes in natural order", [p.get("id") for p in data.get("affected_processes", [])] == ["PR1", "PR2", "PR3", "PR10"],
                 data.get("affected_processes"))
        s.expect("affected ADRs name the governed elements", {a.get("id"): a.get("matched") for a in data.get("affected_adrs", [])}
                 == {"ADR1": ["app-dispensing-core", "data-patient-profile"], "ADR2": ["app-refill-portal", "node-edge-gateway"]},
                 data.get("affected_adrs"))
        again = s.cli(*argv, "--format", "json")
        s.expect("impact --target JSON is deterministic and json is the default", again.stdout == run.stdout, "stdout differs")
        xml = s.work / "impact-exchange.xml"
        exported = s.cli("export", "--repository", s.repo, "--format", "archimate-xml", "--out", xml)
        if s.expect_clean("export --format archimate-xml exits 0", exported) and xml.is_file():
            text = xml.read_text(encoding="utf-8")
            mapped = [d[0] for d in IMPACT_LINEAGE if f'identifier="id-{d[0]}" xsi:type="DataObject"' in text]
            s.expect("lineage Data Entities map to ArchiMate® Data Objects through the rule pack",
                     mapped == [d[0] for d in IMPACT_LINEAGE], mapped)
    md = s.cli("impact", "--repository", s.repo, "--target", IMPACT_TARGET, "--direction", "downstream", "--format", "md")
    s.expect("impact --format md has every section", md.code == 0 and all(h in md.stdout for h in (
        "## Direct (4)", "## Trust zone crossings", "## Data lineage and PII exposure", "## Affected processes", "## Affected ADRs")),
        f"exit {md.code}: {md.stderr.strip()[-200:]}")
    up = s.cli("impact", "--repository", s.repo, "--target", IMPACT_TARGET, "--direction", "upstream", "--max-depth", 2)
    if s.expect_clean("impact --target upstream exits 0", up):
        direct = [r.get("id") for r in up.data.get("impacted", {}).get("direct", [])]
        s.expect("upstream walks edges as written: hosting serves the portal", direct == ["tsvc-edge-hosting"], direct)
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


RUNNERS = {"greenfield": greenfield, "brownfield_modernization": brownfield_modernization,
           "regulated_organization": regulated_organization, "negative_evidence_unknown": negative_evidence_unknown,
           "impact_trust_lineage": impact_trust_lineage}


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

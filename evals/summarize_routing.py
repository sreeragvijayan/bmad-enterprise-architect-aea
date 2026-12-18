#!/usr/bin/env python3
"""Quota-safe summary of a bmad-eval routing result (v2.7.0 slice 2).

Reads a `matrix-result.json` (trigger matrix) or `triggers-result.json` (one skill's triggers) written by bmad-eval and
splits every row into three buckets that never overlap:

- passed: measured without error and routed as expected;
- routing_misses: measured without error, but routed to an unexpected skill, or did not trigger when it should have;
- quota_or_infra_errors: the run itself failed (API quota, HTTP 429, overloaded, rate limit, timeout, missing CLI,
  empty run). These are never counted as routing misses, so a run that hits a quota wall does not read as a routing
  regression.

error_free_pass_rate = passed / (passed + routing_misses), or None when no row was measured without error.

Usage: python evals/summarize_routing.py <result.json> [--format json|md]
Exit codes: 0 on a readable result, 2 on a missing, unreadable or unrecognised file. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROW_KEYS = ("results", "rows", "queries")
ERROR_PATTERN = re.compile(
    r"\b429\b|\b529\b|quota|rate[ _-]?limit|overload|too many requests|usage limit|credit balance|timeout|timed out|"
    r"harness-missing|command not found|connection (?:error|reset|refused)|service unavailable|\b50[234]\b|^error:",
    re.IGNORECASE,
)
PASS_STATUSES = {"pass", "passed", "ok", "success", "succeeded"}
FAIL_STATUSES = {"fail", "failed", "miss", "missed", "mismatch"}
ERROR_STATUSES = {"error", "errored", "infra_error", "quota", "timeout", "skipped", "unmeasured", "cancelled"}


class ResultError(ValueError):
    """The file is not a bmad-eval routing result this script understands."""


def load_rows(path: Path) -> tuple[list, dict]:
    """(rows, top-level metadata) from a result file; raises ResultError when unreadable or unrecognised."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ResultError(f"no such file: {path}") from exc
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResultError(f"cannot read {path}: {exc}") from exc
    if isinstance(data, list):
        return data, {}
    if isinstance(data, dict):
        for key in ROW_KEYS:
            if isinstance(data.get(key), list):
                return data[key], {k: v for k, v in data.items() if not isinstance(v, (list, dict))}
    raise ResultError(f"no result rows in {path}: expected a list or an object with one of {', '.join(ROW_KEYS)}")


def _error_texts(row: dict) -> list[str]:
    texts = []
    for key in ("error", "errors", "stderr"):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            texts.append(value.strip())
        elif isinstance(value, list):
            texts.extend(str(v).strip() or "error" for v in value if v is not None)
    return texts


def _verdict(row: dict):
    """True / False when the row states whether it passed, None when it does not say."""
    for key in ("pass", "passed", "ok"):
        if key in row and row[key] is not None:
            return bool(row[key])
    status = str(row.get("status", "")).strip().lower()
    if status in PASS_STATUSES:
        return True
    if status in FAIL_STATUSES:
        return False
    expect, actual = row.get("expect", "__absent__"), row.get("actual", row.get("routed_to", "__absent__"))
    if expect != "__absent__" and actual != "__absent__":
        return actual == expect or actual in (row.get("also_ok") or [])
    return None


def classify(row) -> tuple[str, str]:
    """(bucket, reason) for one row; bucket is passed, routing_misses or quota_or_infra_errors."""
    if not isinstance(row, dict):
        return "quota_or_infra_errors", "malformed row"
    errors = _error_texts(row)
    status = str(row.get("status", "")).strip().lower()
    runs = row.get("runs")
    if row.get("is_error") is True:
        return "quota_or_infra_errors", errors[0] if errors else "is_error"
    if status in ERROR_STATUSES or (status and ERROR_PATTERN.search(status)):
        return "quota_or_infra_errors", errors[0] if errors else f"status: {status}"
    if isinstance(runs, int) and runs <= 0:
        return "quota_or_infra_errors", errors[0] if errors else "no completed runs"
    if isinstance(row.get("error"), str) and row["error"].strip():
        return "quota_or_infra_errors", row["error"].strip()
    verdict = _verdict(row)
    if verdict is None:
        return "quota_or_infra_errors", errors[0] if errors else "unmeasured"
    if verdict:
        return "passed", ""
    if errors:
        # a miss on a run that also errored (quota, 429, timeout, CLI) cannot be trusted as a routing verdict
        return "quota_or_infra_errors", errors[0]
    return "routing_misses", _miss_reason(row)


def _miss_reason(row: dict) -> str:
    if "should_trigger" in row:
        rate = row.get("trigger_rate")
        want = "should trigger" if row["should_trigger"] else "should not trigger"
        return f"{want}; trigger_rate={rate}"
    expect = row.get("expect")
    got = row.get("stolen_by") or sorted((row.get("loaded") or {}).keys()) or row.get("actual") or row.get("routed_to")
    if isinstance(got, list):
        got = ", ".join(str(g) for g in got) if got else "none"
    return f"expected {expect if expect is not None else 'no skill'}; got {got if got not in (None, '') else 'none'}"


def summarize(rows: list, meta: dict | None = None, source: str = "") -> dict:
    """The deterministic summary dict for a list of result rows."""
    buckets = {"passed": [], "routing_misses": [], "quota_or_infra_errors": []}
    for index, row in enumerate(rows):
        bucket, reason = classify(row)
        query = row.get("query", f"<row {index}>") if isinstance(row, dict) else f"<row {index}>"
        item = {"query": str(query)}
        if isinstance(row, dict):
            for key in ("expect", "also_ok", "should_trigger", "trigger_rate", "runs"):
                if key in row:
                    item[key] = row[key]
        if reason:
            item["reason"] = reason
        buckets[bucket].append(item)
    for items in buckets.values():
        items.sort(key=lambda i: (i["query"], json.dumps(i, sort_keys=True)))
    passed, misses = len(buckets["passed"]), len(buckets["routing_misses"])
    meta = meta or {}
    return {
        "source": source,
        "run_id": meta.get("run_id"),
        "kind": f"triggers:{meta['skill_name']}" if meta.get("skill_name") else _guess_kind(rows),
        "total_rows": len(rows),
        "passed": passed,
        "routing_misses": misses,
        "quota_or_infra_errors": len(buckets["quota_or_infra_errors"]),
        "error_free_pass_rate": round(passed / (passed + misses), 4) if passed + misses else None,
        "rows": buckets,
    }


def _guess_kind(rows: list) -> str:
    dicts = [r for r in rows if isinstance(r, dict)]
    if any("should_trigger" in r for r in dicts):
        return "triggers"
    if any("expect" in r for r in dicts):
        return "matrix"
    return "unknown"


def render_md(summary: dict) -> str:
    rate = summary["error_free_pass_rate"]
    lines = [
        "# Routing eval summary",
        "",
        f"- Source: {summary['source'] or '-'}",
        f"- Run: {summary['run_id'] or '-'}",
        f"- Kind: {summary['kind']}",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| total_rows | {summary['total_rows']} |",
        f"| passed | {summary['passed']} |",
        f"| routing_misses | {summary['routing_misses']} |",
        f"| quota_or_infra_errors | {summary['quota_or_infra_errors']} |",
        f"| error_free_pass_rate | {'n/a' if rate is None else f'{rate:.2%}'} |",
        "",
    ]
    if summary["total_rows"] and summary["quota_or_infra_errors"] == summary["total_rows"]:
        lines += ["> Every row failed on quota or infrastructure: this run says nothing about routing. Re-run when quota allows.", ""]
    for bucket, title in (("routing_misses", "Routing misses"), ("quota_or_infra_errors", "Quota or infrastructure errors")):
        items = summary["rows"][bucket]
        lines.append(f"## {title} ({len(items)})")
        lines.append("")
        lines += [f"- {i['query']}" + (f" — {i['reason']}" if i.get("reason") else "") for i in items] or ["- none"]
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quota-safe summary of a bmad-eval routing result.")
    parser.add_argument("result", help="path to matrix-result.json or triggers-result.json")
    parser.add_argument("--format", choices=("json", "md"), default="md")
    args = parser.parse_args(argv)
    path = Path(args.result)
    try:
        rows, meta = load_rows(path)
    except ResultError as exc:
        print(f"summarize_routing: {exc}", file=sys.stderr)
        return 2
    summary = summarize(rows, meta, source=path.name)
    out = json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) if args.format == "json" else render_md(summary)
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:  # an in-memory stream (tests)
        sys.stdout.write(out + "\n")
    else:
        sys.stdout.flush()
        buffer.write((out + "\n").encode("utf-8"))
        buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())

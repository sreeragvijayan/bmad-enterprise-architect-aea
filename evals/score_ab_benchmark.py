"""score_ab_benchmark: score one run of the v2.7.0 A/B benchmark (BMad alone against BMad + AEA).

Reads a filled score sheet and the fixed rubric (evals/ab_benchmark/rubric.json), checks that every rubric item is
scored for both arms, and reports per scenario and overall the raw count of items passed, the weighted score, and the
delta arm_b - arm_a. Pure Python standard library; nothing is written.

  python evals/score_ab_benchmark.py <run_scores.json> [--rubric evals/ab_benchmark/rubric.json] [--format md|json]

Score sheet:

  {"run_id": "2026-12-18-a", "notes": "optional",
   "arm_a": {"items": {"CM-1": false, "CM-2": {"pass": true, "evidence": "quote from the output"}, ...}},
   "arm_b": {"items": {...}}}

Each item is true / false, or {"pass": true | false, "evidence": optional text}. Every rubric item id must appear in
both arms, and nothing else may. An initial feasibility signal, not statistical proof.

Exit 0 on a valid sheet; 2 on a missing or unreadable file, invalid JSON, or a sheet or rubric that does not match the
schema (the problems go to stderr, one per line)."""

import argparse
import json
import sys
from pathlib import Path

DEFAULT_RUBRIC = Path(__file__).resolve().parent / "ab_benchmark" / "rubric.json"
ARMS = ("arm_a", "arm_b")
DEFAULT_ARM_LABELS = {"arm_a": "BMad alone", "arm_b": "BMad + AEA"}
DISCLAIMER = "Initial feasibility signal from a single scored run, not statistical proof."


class SchemaError(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = list(problems)


def load_json(path: Path, what: str):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SchemaError([f"{what} {path}: cannot read ({exc.strerror or exc})"]) from None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise SchemaError([f"{what} {path}: invalid JSON ({exc.msg}, line {exc.lineno})"]) from None


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_rubric(rubric) -> list[dict]:
    """The rubric's scenarios as [{id, title, items: [{id, title, weight}]}]; SchemaError listing every problem."""
    problems = []
    if not isinstance(rubric, dict):
        raise SchemaError(["rubric: must be a JSON object"])
    scenarios = rubric.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise SchemaError(["rubric: `scenarios` must be a non-empty list"])
    seen_scenarios, seen_items, out = set(), set(), []
    for i, sc in enumerate(scenarios):
        at = f"rubric: scenarios[{i}]"
        if not isinstance(sc, dict) or not _text(sc.get("id")):
            problems.append(f"{at}: must be an object with a text `id`")
            continue
        if sc["id"] in seen_scenarios:
            problems.append(f"{at}: scenario id {sc['id']!r} is listed twice")
        seen_scenarios.add(sc["id"])
        items = sc.get("items")
        if not isinstance(items, list) or not items:
            problems.append(f"{at} ({sc['id']}): `items` must be a non-empty list")
            continue
        kept = []
        for j, item in enumerate(items):
            where = f"{at} ({sc['id']}) items[{j}]"
            if not isinstance(item, dict) or not _text(item.get("id")):
                problems.append(f"{where}: must be an object with a text `id`")
                continue
            if item["id"] in seen_items:
                problems.append(f"{where}: item id {item['id']!r} is listed twice")
            seen_items.add(item["id"])
            weight = item.get("weight")
            if isinstance(weight, bool) or not isinstance(weight, int) or weight < 1:
                problems.append(f"{where} ({item['id']}): `weight` must be a whole number of 1 or more")
            for key in ("title", "pass_criteria"):
                if not _text(item.get(key)):
                    problems.append(f"{where} ({item['id']}): `{key}` must be non-empty text")
            kept.append({"id": item["id"], "title": item.get("title"), "weight": weight})
        out.append({"id": sc["id"], "title": sc.get("title"), "items": kept})
    if problems:
        raise SchemaError(problems)
    return out


def _verdict(value):
    """True / False for a scored item, or None when it is not a valid score."""
    if isinstance(value, bool):
        return value
    if isinstance(value, dict) and isinstance(value.get("pass"), bool):
        return value["pass"]
    return None


def validate_sheet(sheet, scenarios: list[dict]) -> dict:
    """{arm: {item id: bool}} for a score sheet that scores exactly the rubric's items in both arms; SchemaError."""
    if not isinstance(sheet, dict):
        raise SchemaError(["score sheet: must be a JSON object"])
    expected = [item["id"] for sc in scenarios for item in sc["items"]]
    problems, verdicts = [], {}
    for arm in ARMS:
        block = sheet.get(arm)
        items = block.get("items") if isinstance(block, dict) else None
        if not isinstance(items, dict):
            problems.append(f"score sheet: `{arm}.items` must be an object mapping rubric item ids to a pass verdict")
            continue
        verdicts[arm] = {}
        for item_id in expected:
            if item_id not in items:
                problems.append(f"score sheet: {arm} does not score rubric item {item_id}")
                continue
            verdict = _verdict(items[item_id])
            if verdict is None:
                problems.append(f"score sheet: {arm}.{item_id} must be true, false or {{\"pass\": true|false}}")
            else:
                verdicts[arm][item_id] = verdict
        for item_id in sorted(set(items) - set(expected)):
            problems.append(f"score sheet: {arm} scores {item_id!r}, which is not a rubric item")
    if problems:
        raise SchemaError(problems)
    return verdicts


def _pct(score: int, maximum: int) -> float:
    return round(100.0 * score / maximum, 1) if maximum else 0.0


def _tally(items: list[dict], verdicts: dict) -> dict:
    passed = [i for i in items if verdicts[i["id"]]]
    maximum = sum(i["weight"] for i in items)
    weighted = sum(i["weight"] for i in passed)
    return {"raw": len(passed), "raw_max": len(items), "weighted": weighted, "weighted_max": maximum,
            "weighted_pct": _pct(weighted, maximum)}


def _delta(a: dict, b: dict) -> dict:
    return {"raw": b["raw"] - a["raw"], "weighted": b["weighted"] - a["weighted"],
            "weighted_pct": round(b["weighted_pct"] - a["weighted_pct"], 1)}


def score(rubric, sheet) -> dict:
    """The deterministic result for a valid rubric and score sheet (SchemaError otherwise)."""
    scenarios = validate_rubric(rubric)
    verdicts = validate_sheet(sheet, scenarios)
    labels = dict(DEFAULT_ARM_LABELS)
    if isinstance(rubric.get("arms"), dict):
        labels.update({arm: rubric["arms"][arm] for arm in ARMS if _text(rubric["arms"].get(arm))})
    rows = []
    for sc in scenarios:
        tallies = {arm: _tally(sc["items"], verdicts[arm]) for arm in ARMS}
        rows.append({"id": sc["id"], "title": sc["title"], **tallies, "delta": _delta(tallies["arm_a"], tallies["arm_b"]),
                     "items": [{"id": i["id"], "title": i["title"], "weight": i["weight"],
                                "arm_a": verdicts["arm_a"][i["id"]], "arm_b": verdicts["arm_b"][i["id"]]} for i in sc["items"]]})
    every = [i for sc in scenarios for i in sc["items"]]
    overall = {arm: _tally(every, verdicts[arm]) for arm in ARMS}
    overall["delta"] = _delta(overall["arm_a"], overall["arm_b"])
    return {"ok": True, "benchmark": rubric.get("benchmark"), "rubric_version": rubric.get("rubric_version"),
            "run_id": sheet.get("run_id") if _text(sheet.get("run_id")) else None, "arms": labels,
            "scenarios": rows, "overall": overall, "disclaimer": DISCLAIMER}


def _signed(value) -> str:
    return f"+{value}" if value > 0 else str(value)


def _cell(t: dict) -> str:
    return f"{t['weighted']}/{t['weighted_max']} ({t['weighted_pct']}%), {t['raw']}/{t['raw_max']} items"


def format_markdown(result: dict) -> str:
    a, b = result["arms"]["arm_a"], result["arms"]["arm_b"]
    title = f"# A/B benchmark: {a} (arm_a) vs {b} (arm_b)"
    lines = [title, ""]
    meta = [f"rubric {result['rubric_version']}" if result["rubric_version"] else None,
            f"run {result['run_id']}" if result["run_id"] else None]
    if any(meta):
        lines += ["; ".join(m for m in meta if m), ""]
    lines += [f"| Scenario | {a} | {b} | Delta (b - a) |", "|---|---|---|---|"]
    for row in result["scenarios"]:
        d = row["delta"]
        lines.append(f"| {row['id']} | {_cell(row['arm_a'])} | {_cell(row['arm_b'])} | "
                     f"{_signed(d['weighted'])} pts ({_signed(d['weighted_pct'])} pp), {_signed(d['raw'])} items |")
    o = result["overall"]
    lines.append(f"| **overall** | {_cell(o['arm_a'])} | {_cell(o['arm_b'])} | "
                 f"{_signed(o['delta']['weighted'])} pts ({_signed(o['delta']['weighted_pct'])} pp), {_signed(o['delta']['raw'])} items |")
    for row in result["scenarios"]:
        lines += ["", f"## {row['id']}", "", f"| Item | Weight | {a} | {b} |", "|---|---|---|---|"]
        for item in row["items"]:
            lines.append(f"| {item['id']} {item['title']} | {item['weight']} | {'pass' if item['arm_a'] else 'fail'} | "
                         f"{'pass' if item['arm_b'] else 'fail'} |")
    lines += ["", f"_{result['disclaimer']}_", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="score_ab_benchmark", description=__doc__.splitlines()[0])
    parser.add_argument("scores", help="the filled score sheet JSON")
    parser.add_argument("--rubric", default=str(DEFAULT_RUBRIC), help="rubric JSON (default: evals/ab_benchmark/rubric.json)")
    parser.add_argument("--format", default="md", choices=("md", "json"), help="md (the default) or json")
    args = parser.parse_args(argv)
    try:
        rubric = load_json(Path(args.rubric), "rubric")
        sheet = load_json(Path(args.scores), "score sheet")
        result = score(rubric, sheet)
    except SchemaError as exc:
        for problem in exc.problems:
            sys.stderr.write(f"error: {problem}\n")
        return 2
    if args.format == "json":
        sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write(format_markdown(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

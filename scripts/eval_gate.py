"""Pass or fail a pipeline run on the results of `orchestrate evaluations evaluate`.

The ADK writes scores but does not fail on low ones, so this script is the gate.
It reads the newest summary_metrics.csv under the results folder, checks every
test case against the thresholds in eval-gate.yaml, writes a Markdown report
(for the PR comment and the job summary), and exits 1 if anything fails.

Usage: python scripts/eval_gate.py <results_dir> [--report report.md] [--config eval-gate.yaml]
"""
import argparse
import csv
import json
import math
import os
import sys
from pathlib import Path

import yaml

SUMMARY_ROW = "summary (average)"
NAME_COL = "dataset_name"   # column holding the test case name in ADK 2.20 output


def num(value):
    """CSV cell -> float, or None for blanks/NaN/booleans written as text."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in ("", "nan", "none", "n/a", "na"):
        return None
    if text in ("true", "false"):
        return 1.0 if text == "true" else 0.0
    try:
        f = float(text)
    except ValueError:
        return None
    return None if math.isnan(f) else f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results_dir")
    ap.add_argument("--report", default="eval-report.md")
    ap.add_argument("--config", default="eval-gate.yaml")
    ap.add_argument("--tests", default="tests,tests/smoke",
                    help="comma-separated test folders, used to show what each failing test expected")
    ap.add_argument("--expect", type=int, default=0,
                    help="number of test case files run; fewer results than this fails the gate")
    args = ap.parse_args()

    with open(args.config) as f:
        thresholds = yaml.safe_load(f)["thresholds"]   # {csv_column: {label, min}}

    def fail(reason):
        write(args.report, f"## ❌ Evaluation gate failed\n\n{reason}\n")
        print(reason)
        return 1

    csvs = sorted(Path(args.results_dir).rglob("summary_metrics.csv"), key=lambda p: p.stat().st_mtime)
    if not csvs:
        return fail("No `summary_metrics.csv` found: the evaluation did not run.")

    with open(csvs[-1], newline="") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        rows = [r for r in reader if (r.get(NAME_COL) or "").strip().lower() != SUMMARY_ROW]

    # Fail closed: if the ADK's output format changes, stop instead of passing silently.
    missing = [c for c in [NAME_COL, *thresholds] if c not in columns]
    if missing:
        return fail(f"The results file is missing column(s) {missing}: the ADK output format has changed. "
                    f"Columns found: {columns}")
    if not rows:
        return fail("The results file has no test cases.")
    tests_seen = {r[NAME_COL] for r in rows}
    if args.expect and len(tests_seen) < args.expect:
        return fail(f"Only {len(tests_seen)} of {args.expect} test cases produced results.")

    multi_run = len(rows) > len(tests_seen)
    failures = []
    labels = [t["label"] for t in thresholds.values()]
    lines = ["| Test | " + " | ".join(labels) + " | Result |", "|---" * (len(labels) + 2) + "|"]
    for r in rows:
        name = r[NAME_COL] + (f" (run {r.get('run_idx')})" if multi_run else "")
        cells, ok = [], True
        if num(r.get("is_error")):
            ok = False
            failures.append(f"`{name}`: the evaluation errored")
        for col, t in thresholds.items():
            v = num(r.get(col))
            if v is None:   # a missing score is a failure, not a pass
                cells.append("**n/a** ⚠️")
                ok = False
                failures.append(f"`{name}`: no {t['label']} score")
                continue
            passed = v >= t["min"]
            cells.append(f"{v:.2f}" if passed else f"**{v:.2f}** ⚠️")
            if not passed:
                ok = False
                failures.append(f"`{name}`: {t['label']} {v:.2f} < {t['min']}")
        lines.append(f"| `{name}` | " + " | ".join(cells) + f" | {'✅' if ok else '❌'} |")

    passed_all = not failures
    head = "## ✅ Evaluation gate passed" if passed_all else "## ❌ Evaluation gate failed"
    env = os.environ.get("WXO_ENV_NAME", "")
    sha = os.environ.get("GITHUB_SHA", "")[:7]
    sub = f"\n\nEnvironment **{env}**, build `{sha}`, {len(tests_seen)} test case(s).\n\n" if env else "\n\n"
    rules = "Thresholds: " + ", ".join(f"{t['label']} ≥ {t['min']}" for t in thresholds.values()) + "\n\n"
    body = head + sub + rules + "\n".join(lines) + "\n"
    if failures:
        body += "\n**Why it failed**\n\n" + "\n".join(f"- {x}" for x in failures) + "\n"
        failed = sorted({r[NAME_COL] for r in rows if any(f"`{r[NAME_COL]}" in x for x in failures)})
        details = [explain(csvs[-1].parent, n, args.tests) for n in failed]
        body += "".join(d for d in details if d)
    write(args.report, body)
    print(body)
    return 0 if passed_all else 1


def explain(run_dir, name, test_dirs):
    """What the test expected vs. what the agent actually said, for one failing test."""
    spec = None
    for d in test_dirs.split(","):
        f = Path(d.strip()) / f"{name}.json"
        if f.exists():
            spec = json.loads(f.read_text())
            break
    goal = next((g for g in (spec or {}).get("goal_details", []) if g.get("type") == "text"), {})
    answer = ""
    msgs = run_dir / "messages" / f"{name}.messages.json"
    if msgs.exists():
        texts = [m.get("content", "") for m in json.loads(msgs.read_text())
                 if m.get("role") == "assistant" and m.get("type") == "text"]
        answer = texts[-1] if texts else ""
    if not goal and not answer:
        return ""
    missing = [k for k in goal.get("keywords", []) if str(k) not in answer]
    quote = lambda t: "\n".join("> " + line for line in (t or "(no answer)").strip().splitlines())
    out = f"\n<details open><summary><b>{name}</b>: expected vs. what the agent said</summary>\n\n"
    if spec:
        out += f"**Scenario:** {spec.get('starting_sentence', '')}\n\n"
    if goal.get("response"):
        out += "**Expected answer**\n" + quote(goal["response"]) + "\n\n"
    out += "**Agent's answer**\n" + quote(answer) + "\n\n"
    if missing:
        out += "**Missing from the answer:** " + ", ".join(f"`{k}`" for k in missing) + "\n"
    return out + "\n</details>\n"


def write(path, text):
    Path(path).write_text(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(text + "\n")


if __name__ == "__main__":
    sys.exit(main())

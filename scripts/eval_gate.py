"""Pass or fail a pipeline run on the results of `orchestrate evaluations evaluate`.

The ADK writes scores but does not fail on low ones, so this script is the gate.
It reads the newest summary_metrics.csv under the results folder, checks every
test case against the thresholds in eval-gate.yaml, writes a Markdown report
(for the PR comment and the job summary), and exits 1 if anything fails.

Usage: python scripts/eval_gate.py <results_dir> [--report report.md] [--config eval-gate.yaml]
"""
import argparse
import csv
import math
import os
import sys
from pathlib import Path

import yaml

SUMMARY_ROW = "summary (average)"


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
    args = ap.parse_args()

    with open(args.config) as f:
        thresholds = yaml.safe_load(f)["thresholds"]

    csvs = sorted(Path(args.results_dir).rglob("summary_metrics.csv"), key=lambda p: p.stat().st_mtime)
    if not csvs:
        write(args.report, "## ❌ Evaluation gate\n\nNo `summary_metrics.csv` found: the evaluation did not run.\n")
        print("No summary_metrics.csv found under", args.results_dir)
        return 1

    with open(csvs[-1], newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("Dataset") or "").strip().lower() != SUMMARY_ROW]

    if not rows:
        write(args.report, "## ❌ Evaluation gate\n\nThe results file has no test cases.\n")
        return 1

    metrics = list(thresholds)
    failures = []
    lines = ["| Test | " + " | ".join(metrics) + " | Result |", "|---" * (len(metrics) + 2) + "|"]
    for r in rows:
        name = r.get("Dataset", "?")
        cells, ok = [], True
        if num(r.get("is_error")):
            ok = False
            failures.append(f"`{name}`: the evaluation errored")
        for m in metrics:
            v = num(r.get(m))
            if v is None:
                cells.append("–")
                continue
            passed = v >= thresholds[m]
            cells.append(f"{v:.2f}" if passed else f"**{v:.2f}** ⚠️")
            if not passed:
                ok = False
                failures.append(f"`{name}`: {m} {v:.2f} < {thresholds[m]}")
        lines.append(f"| `{name}` | " + " | ".join(cells) + f" | {'✅' if ok else '❌'} |")

    passed_all = not failures
    head = "## ✅ Evaluation gate passed" if passed_all else "## ❌ Evaluation gate failed"
    env = os.environ.get("WXO_ENV_NAME", "")
    sha = os.environ.get("GITHUB_SHA", "")[:7]
    sub = f"\n\nEnvironment **{env}**, build `{sha}`, {len(rows)} test case(s).\n\n" if env else "\n\n"
    rules = "Thresholds: " + ", ".join(f"{m} ≥ {t}" for m, t in thresholds.items()) + "\n\n"
    body = head + sub + rules + "\n".join(lines) + "\n"
    if failures:
        body += "\n**Why it failed**\n\n" + "\n".join(f"- {x}" for x in failures) + "\n"
    write(args.report, body)
    print(body)
    return 0 if passed_all else 1


def write(path, text):
    Path(path).write_text(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(text + "\n")


if __name__ == "__main__":
    sys.exit(main())

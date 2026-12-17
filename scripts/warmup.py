"""Warm up freshly deployed tools before the evaluations run.

Right after a tool is imported, wxO can answer its first call with "We are configuring
your tool in the background". The agent retries, but the evaluator counts that retry as an
extra tool call, so a correct change can fail on precision. This script sends each test's
opening message to the agent and repeats it until no tool is still configuring.

Usage: python scripts/warmup.py [--tests tests,tests/smoke] [--tries 8] [--wait 15]
"""
import argparse
import json
import subprocess
import time
from pathlib import Path

NOT_READY = "configuring your tool"


def ask(agent, message):
    """One message to the agent through the ADK chat CLI; returns its output (incl. tool responses)."""
    out = subprocess.run(
        ["orchestrate", "chat", "ask", "-n", agent, message, "-r"],
        input="exit\n", capture_output=True, text=True, timeout=180,
    )
    return out.stdout + out.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests", default="tests,tests/smoke")
    ap.add_argument("--tries", type=int, default=8)
    ap.add_argument("--wait", type=int, default=15)
    args = ap.parse_args()

    prompts = []
    for d in args.tests.split(","):
        for f in sorted(Path(d.strip()).glob("*.json")):
            case = json.loads(f.read_text())
            if case.get("agent") and case.get("starting_sentence"):
                prompts.append((f.stem, case["agent"], case["starting_sentence"]))

    for name, agent, message in prompts:
        for attempt in range(1, args.tries + 1):
            try:
                output = ask(agent, message)
            except subprocess.TimeoutExpired:
                output = NOT_READY
            if NOT_READY not in output.lower():
                print(f"warm: {name} (attempt {attempt})")
                break
            print(f"tools still configuring for {name}; waiting {args.wait}s (attempt {attempt}/{args.tries})")
            time.sleep(args.wait)
        else:
            print(f"warning: {name} still reports a configuring tool after {args.tries} tries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Copy an agent YAML, appending the build's commit SHA to its description.

Usage: python scripts/stamp_agent.py <in.yaml> <out.yaml> <short_sha> [release_tag]
Prints the agent's name. The original file in the repo is never changed.
"""
import re
import sys

import yaml

src, dst, sha = sys.argv[1:4]
release = sys.argv[4] if len(sys.argv) > 4 else ""
with open(src) as f:
    spec = yaml.safe_load(f)

desc = re.sub(r"\s*\[(\S+ · )?build [0-9a-f]+\]$", "", (spec.get("description") or "").rstrip())
label = f"{release} · build {sha}" if release else f"build {sha}"
spec["description"] = f"{desc} [{label}]".strip()

with open(dst, "w") as f:
    yaml.safe_dump(spec, f, sort_keys=False)

print(spec["name"])

"""Copy an agent YAML, appending the build's commit SHA to its description.

Usage: python scripts/stamp_agent.py <in.yaml> <out.yaml> <short_sha>
Prints the agent's name. The original file in the repo is never changed.
"""
import re
import sys

import yaml

src, dst, sha = sys.argv[1:4]
with open(src) as f:
    spec = yaml.safe_load(f)

desc = re.sub(r"\s*\[build [0-9a-f]+\]$", "", (spec.get("description") or "").rstrip())
spec["description"] = f"{desc} [build {sha}]".strip()

with open(dst, "w") as f:
    yaml.safe_dump(spec, f, sort_keys=False)

print(spec["name"])

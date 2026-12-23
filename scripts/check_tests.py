"""Check wxO evaluation test files before the pipeline runs them. No API calls.

Usage: python3 scripts/check_tests.py [test files or folders]   (default: tests/ and tests/smoke/)

Checks every test against the real agent and tool code:
  - the file parses and passes the evaluator's own format validation (when the ADK is installed);
  - it has the required fields; dataset_name matches the file name and is unique
  - the agent exists in agents/, and every tool it calls is one of that agent's tools
  - tool arguments exist on the tool, required ones are present, and types match
  - the goals graph and goal_details agree, and there is at least one tool call
  - each text goal has a response and keywords; every keyword appears in what the tools
    actually return for these arguments (run locally, offline) or in what the user says
  - smoke tests (tests/smoke/) only call read-only tools
  - existing tests were not modified (AGENTS.md rule 3)
Exit 0 = all good, 1 = errors. Warnings don't fail.
"""
import ast, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_PY = ROOT / ".venv" / "bin" / "python"
WRITE_WORDS = re.compile(r"request|create|update|delete|book|submit|cancel|approve", re.I)
REQUIRED = ["agent", "dataset_name", "story", "starting_sentence", "goals", "goal_details"]

# Re-run with the repo's virtualenv when it has the ADK, so tools can be executed locally.
try:
    import ibm_watsonx_orchestrate  # noqa: F401
    HAVE_ADK = True
except ImportError:
    HAVE_ADK = False
    if VENV_PY.exists() and Path(sys.executable).resolve() != VENV_PY.resolve() and not os.environ.get("CHECK_TESTS_NO_REEXEC"):
        os.environ["CHECK_TESTS_NO_REEXEC"] = "1"
        os.execv(str(VENV_PY), [str(VENV_PY), *sys.argv])


def load_agents():
    agents = {}
    for f in sorted((ROOT / "agents").glob("*.y*ml")):
        text = f.read_text()
        name = re.search(r"^name:\s*(\S+)", text, re.M)
        block = re.search(r"^tools:\s*\n((?:\s+-\s*.+\n?)+)", text, re.M)
        tools = re.findall(r"-\s*(\S+)", block.group(1)) if block else []
        if name:
            agents[name.group(1)] = tools
    return agents


def load_tools():
    """tool name -> {"params": {name: (type, required)}, "file": path} from @tool functions."""
    tools = {}
    for f in sorted((ROOT / "tools").glob("*.py")):
        tree = ast.parse(f.read_text())
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and any(
                (isinstance(d, ast.Name) and d.id == "tool") or (isinstance(d, ast.Call) and getattr(d.func, "id", "") == "tool")
                for d in node.decorator_list
            ):
                args = node.args.args
                n_default = len(node.args.defaults)
                params = {}
                for i, a in enumerate(args):
                    t = a.annotation.id if isinstance(a.annotation, ast.Name) else None
                    params[a.arg] = (t, i < len(args) - n_default)
                tools[node.name] = {"params": params, "file": f}
    return tools


def run_tool(name, info, args):
    if not HAVE_ADK:
        return None
    sys.path.insert(0, str(info["file"].parent))
    try:
        mod = __import__(info["file"].stem)
        obj = getattr(mod, name)
        fn = getattr(obj, "fn", None) or getattr(obj, "__wrapped__", None) or obj
        return fn(**args)
    except Exception as e:  # a crashing tool is worth knowing about
        return {"__error__": f"{type(e).__name__}: {e}"}


TYPES = {"str": str, "bool": bool, "int": int, "float": (int, float)}


def modified_existing():
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "tests"],
                             capture_output=True, text=True, check=True).stdout
    except Exception:
        return []
    return [l[3:] for l in out.splitlines() if l[:2].strip() in ("M", "D", "R", "MM", "AM") and l[3:].endswith(".json")]


def new_files():
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=all", "--", "tests"],
                             capture_output=True, text=True, check=True).stdout
    except Exception:
        return set()
    return {str((ROOT / l[3:]).resolve()) for l in out.splitlines() if l[:2] in ("??", "A ")}


NEW = None


def check_file(path, agents, tools, names_seen):
    errs, warns = [], []
    try:
        t = json.loads(path.read_text())
    except Exception as e:
        return [f"not valid JSON: {e}"], []
    for k in REQUIRED:
        if k not in t:
            errs.append(f"missing field '{k}'")
    if errs:
        return errs, warns
    if HAVE_ADK:  # the evaluator's own data model: catches format errors exactly as it would
        try:
            from agentops.type import TestCase
            TestCase.model_validate(t)
        except ImportError:
            pass
        except Exception as e:
            seen = set()
            for err in getattr(e, "errors", lambda: [])():
                loc = [str(x) for x in err.get("loc", ())]
                if any("AssertLLMEntry" in x for x in loc):  # other branch of a union: noise
                    continue
                where = ".".join(x for x in loc if not x.startswith("function-after"))
                msg = f"evaluator format: {where}: {err.get('msg')}"
                if msg not in seen:
                    seen.add(msg)
                    errs.append(msg)
    if t["agent"] != t["agent"].strip() or t["agent"] not in agents:
        errs.append(f"agent '{t['agent']}' is not an agent in agents/ ({', '.join(agents) or 'none found'})")
    if t["dataset_name"] != path.stem:
        errs.append(f"dataset_name '{t['dataset_name']}' should match the file name '{path.stem}'")
    if t["dataset_name"] in names_seen:
        errs.append(f"dataset_name '{t['dataset_name']}' is also used by {names_seen[t['dataset_name']]}")
    names_seen[t["dataset_name"]] = path.name
    if not t["starting_sentence"].strip():
        errs.append("starting_sentence is empty")

    asserts = [d for d in t["goal_details"] if d.get("type") == "assert_llm"]
    for d in asserts:
        if not str(d.get("check", "")).strip():
            errs.append("assert_llm entry has no 'check' sentence")
    goal_entries = [d for d in t["goal_details"] if d.get("type") != "assert_llm"]
    details = {d.get("name"): d for d in goal_entries}
    if len(details) != len(goal_entries):
        errs.append("goal_details names are not unique")
    graph_names = set(t["goals"]) | {v for vs in t["goals"].values() for v in vs}
    for g in graph_names - set(details):
        errs.append(f"goals mentions '{g}' but goal_details has no entry with that name")
    for name, d in details.items():
        if name not in graph_names:
            errs.append(f"goal_details '{name}' is not in the goals graph")

    calls = [d for d in t["goal_details"] if d.get("type") == "tool_call"]
    if not calls:
        errs.append("no tool_call goal: recall can't be scored, and every test should check at least one call")
    agent_tools = agents.get(t["agent"], [])
    outputs = []
    for d in calls:
        tn, args = d.get("tool_name"), d.get("args", {})
        if tn not in tools:
            errs.append(f"tool '{tn}' is not defined in tools/")
            continue
        if agent_tools and tn not in agent_tools:
            errs.append(f"tool '{tn}' is not in {t['agent']}'s tools list")
        if args == {"IGNORE": None}:
            continue
        loose = set((d.get("arg_matching") or {}).keys())
        params = tools[tn]["params"]
        for a, v in args.items():
            if a not in params:
                errs.append(f"{tn}: argument '{a}' doesn't exist (has: {', '.join(params)})")
            elif params[a][0] in TYPES and not isinstance(v, TYPES[params[a][0]]):
                errs.append(f"{tn}: '{a}' should be {params[a][0]}, got {type(v).__name__} {v!r}")
        for p, (_, req) in params.items():
            if req and p not in args and p not in loose:
                errs.append(f"{tn}: required argument '{p}' is missing")
        if path.parent.name == "smoke" and WRITE_WORDS.search(tn):
            errs.append(f"smoke tests must be read-only, but this calls '{tn}'")
        call_ok = all(a in params for a in args) and all(p in args or p in loose for p, (_, r) in params.items() if r)
        out = run_tool(tn, tools[tn], {k: v for k, v in args.items() if k in params}) if call_ok else None
        if out is not None:
            if isinstance(out, dict) and "__error__" in out:
                errs.append(f"{tn} crashed with these arguments: {out['__error__']}")
            outputs.append(json.dumps(out))

    blob = " ".join(outputs)
    for d in t["goal_details"]:
        if d.get("type") == "text":
            if not str(d.get("response", "")).strip():
                errs.append(f"text goal '{d.get('name')}' has no response")
            kws = d.get("keywords") or []
            for k in kws if str(path.resolve()) in NEW else []:
                if len(str(k).split()) > 4:
                    warns.append(f"keyword '{k}' is a phrase: the agent will reword it. Split it into short facts (e.g. an ID and 'not found')")
                if len(str(k).strip()) < 2:
                    warns.append(f"keyword '{k}' is too generic to prove anything: use a distinctive fact (e.g. '7 paid sick days' or '3 consecutive days')")
            if not kws:
                warns.append(f"text goal '{d.get('name')}' has no keywords: facts the reply must contain")
            if outputs:
                said = (t["story"] + " " + t["starting_sentence"]).lower()
                for k in kws:
                    k = str(k).lower()
                    if k not in blob.lower() and k not in said:
                        errs.append(f"keyword '{k}' is not in any tool result or in what the user says: where does it come from?")
    if not HAVE_ADK:
        warns.append("ADK not installed here, so tools weren't run and keywords weren't checked against real results")
    return errs, warns


def main():
    targets = [Path(a) for a in sys.argv[1:]] or [ROOT / "tests", ROOT / "tests" / "smoke"]
    files = []
    for t in targets:
        files += sorted(t.glob("*.json")) if t.is_dir() else [t]
    global NEW
    NEW = new_files()
    agents, tools = load_agents(), load_tools()
    names_seen, n_err = {}, 0
    for m in modified_existing():
        print(f"❌ {m}: an existing test was changed or deleted. Only add new tests (AGENTS.md rule 3).")
        n_err += 1
    for f in files:
        errs, warns = check_file(f, agents, tools, names_seen)
        rel = f.resolve().relative_to(ROOT) if f.resolve().is_relative_to(ROOT) else f
        print(("❌ " if errs else "✅ ") + str(rel))
        for e in errs:
            print("   error:", e)
        for w in warns:
            print("   warning:", w)
        n_err += len(errs)
    print(f"\n{len(files)} test(s) checked, {n_err} error(s).")
    sys.exit(1 if n_err else 0)


if __name__ == "__main__":
    main()

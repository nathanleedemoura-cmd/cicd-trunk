# Working in this repo (rules for AI assistants and people)

This repo holds a watsonx Orchestrate HR agent that ships dev → test → prod through
GitHub Actions. The pipeline deploys every change and runs the evaluation tests; a change
reaches prod only if every test passes.

## Where things live
- `agents/cicd_hr_agent.yaml` — the agent: its instructions and the list of tools it may use.
- `tools/hr_tools.py` — the Python tools (mock HR data lives in this file).
- `tests/` and `tests/smoke/` — evaluation test cases (wxO ADK `orchestrate evaluations` format).

## Rules
1. **Name everything `cicd_…`** (agents and tools). The dev instance is shared with other projects.
2. **The tests in `tests/` protect what already works.** A change must keep every one of them
   passing. New tests are added by the team once a feature has shipped; don't add tests unless asked.
3. **Never edit or delete an existing test to make a change pass.** If a test fails, fix the
   code. If you believe a test is wrong, stop and say why.
4. **Keep the agent general.** Don't copy specific values from tests (IDs, numbers, answers)
   into the agent's instructions or tool logic; mock data in `tools/hr_tools.py` is fine.
5. **Don't deploy or run the evaluations yourself.** Push the change; the pipeline deploys it
   and runs every test against dev, then test, then prod.

## Writing new tests
Use the **🧪 wxO Eval Writer** Bob mode (`.bob/custom_modes.yaml`). It asks about the agent's users,
proposes a test plan for approval, writes new files in `tests/` only, and checks them with
`python3 scripts/check_tests.py` (no API calls: it runs each tool call through the real tool code).

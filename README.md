# wxO CI/CD demo

A watsonx Orchestrate agent that moves **dev → test → prod** through GitHub Actions,
with automated `orchestrate evaluations` tests deciding whether a change may ship.

## The idea in one line
**The repo is the recipe; each wxO instance is a kitchen.** Nobody edits test or prod by hand:
every change is a commit, and the pipeline deploys that commit into each environment in turn.

## How a change moves
One branch (`main`), three environments, two gates:

| Repo event | Environment | What runs | Tests |
|---|---|---|---|
| Push a branch (and open a pull request) | **dev** | `1 · Dev` | full suite — **gate: the PR can't merge if it fails** |
| Merge the pull request into `main` | **test** (pre-prod) | `2 · Test` | full suite again; merged changes collect here |
| Publish a release (e.g. `v1.1`) + approval | **prod** | `3 · Prod` | only commits that passed `2 · Test`; then smoke tests |

Releases let you batch: merge as many pull requests as you like, check them together in test,
then ship them to prod as one version, when you choose.

Every deployed agent's description ends in `[build <sha>]` (in prod, `[v1.1 · build <sha>]`),
so you can open any instance and see which commit it runs.

## Layout
```
agents/            agent definitions (YAML)
tools/             Python tools (+ tools/requirements.txt)
tests/             evaluation test cases (JSON); tests/smoke/ is the quick subset
eval-gate.yaml     the minimum scores every test case must reach
scripts/
  wxo_login.sh     point the CLI at one instance (WXO_URL / WXO_API_KEY)
  deploy.sh        tools -> agents (SHA-stamped) -> deploy draft to live
  eval_gate.py     read summary_metrics.csv, write the PR report, fail below threshold
  warmup.py        wake newly imported tools before the evaluation
.github/workflows/
  _deploy-and-evaluate.yml   the shared steps
  dev.yml / test.yml / prod.yml
```

## Secrets
Each GitHub Environment (`dev`, `test`, `production`) holds its own
`WXO_URL` and `WXO_API_KEY`, so a job can only reach its own instance.
`production` has a required reviewer, so nothing reaches prod without approval.

## Run it locally
```bash
uv venv -p 3.12 .venv && uv pip install -r requirements-ci.txt
source .venv/bin/activate
WXO_URL=... WXO_API_KEY=... bash scripts/wxo_login.sh dev
bash scripts/deploy.sh
orchestrate evaluations evaluate -p tests -o eval-results
python scripts/eval_gate.py eval-results
```

## Rollback
Actions → `3 · Prod` → Run workflow, and give an earlier release tag (e.g. `v1.0.1`).

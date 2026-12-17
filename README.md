# wxO CI/CD demo

A watsonx Orchestrate agent that moves **dev → test → prod** through GitHub Actions,
with automated `orchestrate evaluations` tests deciding whether a change may ship.

## The idea in one line
**The repo is the recipe; each wxO instance is a kitchen.** Nobody edits test or prod by hand:
every change is a commit, and the pipeline deploys that commit into each environment in turn.

## How a change moves
| Repo event | Environment | What runs | Tests |
|---|---|---|---|
| Push to a feature branch | **dev** | `1 · Dev` | `tests/smoke/` |
| Pull request into `main` | **test** | `2 · Test` | `tests/` + `tests/smoke/` — **gate: PR can't merge if it fails** |
| Merge to `main` + approval | **prod** | `3 · Prod` | `tests/smoke/` |

Every deployed agent's description ends in `[build <sha>]`, so you can open any
instance and see which commit it runs.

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
Re-run `3 · Prod` on the last good commit (Actions → 3 · Prod → Run workflow), or revert the PR.

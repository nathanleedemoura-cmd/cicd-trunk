#!/usr/bin/env bash
# Point the orchestrate CLI at one wxO instance and log in.
# Needs WXO_URL and WXO_API_KEY (from the GitHub Environment's secrets) and
# takes the environment name (dev | test | prod) as its only argument.
set -euo pipefail
ENV_NAME="${1:?usage: wxo_login.sh <dev|test|prod>}"
: "${WXO_URL:?WXO_URL is not set for this environment}"
: "${WXO_API_KEY:?WXO_API_KEY is not set for this environment}"

orchestrate env add -n "$ENV_NAME" -u "$WXO_URL" >/dev/null 2>&1 || true
orchestrate env activate "$ENV_NAME" --api-key "$WXO_API_KEY"
echo "Active wxO environment: $ENV_NAME"

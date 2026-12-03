#!/usr/bin/env bash
# After `crosscheck generate`: re-check the shipped tasks with no API keys, run the organisers' exact
# nop/oracle commands on each, and keep the cost ledger with the run so `crosscheck report` works anywhere.
# The validate console output is kept verbatim in evidence/validate-output.txt (the deck shows it as is).
#
# Usage (on a Docker host, from the repository root): scripts/finish_run.sh [run_id]
set -euo pipefail
RUN_ID=${1:-clean}
mkdir -p evidence
echo "$ crosscheck validate tasks/ --repeats 3" > evidence/validate-output.txt
uv run crosscheck validate tasks/ --repeats 3 --out validation | tee -a evidence/validate-output.txt
HARBOR="$PWD/.venv/bin/harbor" bash scripts/organiser_commands.sh tasks evidence/organiser-commands
if [ -f .work/llm-ledger.jsonl ]; then
  cp .work/llm-ledger.jsonl "runs/$RUN_ID/llm-ledger.jsonl"
fi
uv run crosscheck report --run-id "$RUN_ID" --readme README.md

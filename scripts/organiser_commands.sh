#!/usr/bin/env bash
# Run the organisers' two validation commands, verbatim, on every shipped task and keep the evidence.
#
#   harbor run -p <task_dir> -a nop    -k 1 -o <out_dir> --no-delete -y   -> expect reward 0.0
#   harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y   -> expect reward 1.0
#
# Usage: scripts/organiser_commands.sh [tasks_dir] [evidence_dir]
set -euo pipefail
TASKS=${1:-tasks}
EVIDENCE=${2:-evidence/organiser-commands}
HARBOR=${HARBOR:-harbor}
mkdir -p "$EVIDENCE"
summary="$EVIDENCE/summary.tsv"
printf 'task\tagent\treward\texpected\tok\n' > "$summary"
status=0
for task in "$TASKS"/*/; do
  task=${task%/}
  name=$(basename "$task")
  [ -f "$task/task.toml" ] || continue
  for agent in nop oracle; do
    out="$EVIDENCE/$name/$agent"
    rm -rf "$out"; mkdir -p "$out"
    cmd=("$HARBOR" run -p "$task" -a "$agent" -k 1 -o "$out" --no-delete -y)
    echo "\$ ${cmd[*]}" | tee "$out/command.log"
    "${cmd[@]}" >> "$out/command.log" 2>&1 || true
    reward=$(find "$out" -name reward.txt -path '*verifier*' -print -quit | xargs -r cat | tr -d '[:space:]')
    expected=$([ "$agent" = nop ] && echo 0.0 || echo 1.0)
    ok=$(python3 -c "import sys; r=sys.argv[1]; print('yes' if r and float(r)==float(sys.argv[2]) else 'no')" \
         "${reward:-}" "$expected")
    [ "$ok" = yes ] || status=1
    printf '%s\t%s\t%s\t%s\t%s\n' "$name" "$agent" "${reward:-null}" "$expected" "$ok" | tee -a "$summary"
  done
done
exit $status

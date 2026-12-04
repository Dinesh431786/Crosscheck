#!/bin/bash
# CrossCheck verifier for zod-object-nullable-fields (vitest).
# The agent's /app is never run directly. A pristine checkout baked into this image (/opt/pristine/app: the
# repository's configs, setup files, tests and node_modules) receives only the agent's non-test source files
# under the graded paths (deletions included), plus the hidden feature tests; vitest runs there. So nothing
# else the agent changed (configs, setup files, existing tests, dependencies) is ever loaded.
# Score: any regression failure -> 0.0, otherwise passing feature tests / all feature tests.
set -uo pipefail
mkdir -p /logs/verifier

rsync -a --delete --exclude '*.test.ts' --exclude '*.test-d.ts' --exclude 'tests/' --exclude '__tests__/' "/app/packages/zod/src/" "/opt/pristine/app/packages/zod/src/"
if compgen -G "/tests/tf-*.test.ts" > /dev/null; then
  cp /tests/tf-*.test.ts "/opt/pristine/app/packages/zod/src/v4/classic/tests/"
fi
cd /opt/pristine/app
pnpm --dir packages/zod exec zshy --project tsconfig.build.json >> /logs/verifier/setup.log 2>&1
pnpm --dir packages/zod exec tsx ../../scripts/write-stub-package-jsons.ts >> /logs/verifier/setup.log 2>&1

export TF_REPORT=/logs/verifier/outcomes.jsonl CI=1

pnpm vitest run --reporter=default --reporter=/tests/tf-vitest-reporter.mjs > /logs/verifier/pytest.log 2>&1
echo "test run exit code: $?"

python3 -I -S /tests/compute_reward.py \
  /logs/verifier/outcomes.jsonl /tests/fail_to_pass.json /tests/pass_to_pass.json /logs/verifier


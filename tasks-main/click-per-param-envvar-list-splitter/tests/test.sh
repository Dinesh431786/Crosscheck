#!/bin/bash
# CrossCheck verifier for click-per-param-envvar-list-splitter.
# 1. restore the repository's pristine regression tests (tamper-proof)
# 2. add the hidden feature tests
# 3. run the full suite and score: any regression failure -> 0.0,
#    otherwise reward = passing feature tests / all feature tests.
set -uo pipefail
mkdir -p /logs/verifier
cd /app

rm -rf "/app/tests"
cp -a /opt/pristine/tests "/app/tests"
chmod -R u+w "/app/tests"
if compgen -G "/tests/test_tf_*.py" > /dev/null; then
  cp /tests/test_tf_*.py "/app/tests/"
fi

export PYTHONPATH=/tests TF_REPORT=/logs/verifier/outcomes.jsonl COLUMNS=80 TERM=dumb PYTHONHASHSEED=0

PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -P -m pytest -p tf_reportlog -p no:cacheprovider -q -c "/opt/pristine/pyproject.toml" --rootdir=/app --confcutdir="/app/tests" "/app/tests" > /logs/verifier/pytest.log 2>&1
echo "test run exit code: $?"

python -I -S /tests/compute_reward.py \
  /logs/verifier/outcomes.jsonl /tests/fail_to_pass.json /tests/pass_to_pass.json /logs/verifier


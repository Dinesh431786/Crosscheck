#!/bin/bash
# Reference solution: apply the patch. Fails loudly if it no longer applies.
set -euo pipefail
cd /app
git apply --check /solution/solution.patch
git apply /solution/solution.patch
echo "reference patch applied"

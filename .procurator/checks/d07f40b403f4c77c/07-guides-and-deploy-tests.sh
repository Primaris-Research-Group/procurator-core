#!/usr/bin/env bash
# The guide and deploy tests pass with the new manual topic.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../tests" || exit 1
out=$(PROCURATOR_NO_KEYS=1 timeout 300 python3 -m unittest test_build_guides test_deploy_0561 test_deploy_a06 2>&1) && {
  echo "OK: test_build_guides, test_deploy_0561 and test_deploy_a06 pass"; exit 0; }
echo "FAIL: $(printf '%s' "$out" | grep -E '^(FAIL|ERROR|[A-Za-z]*Error)' | head -5 | tr '\n' ' ')"; exit 1

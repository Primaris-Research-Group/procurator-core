#!/usr/bin/env bash
# The four plugin test files pass.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web-plugin" || exit 1
for f in slack manual register packaging; do [ -f "$f.test.mjs" ] || { echo "FAIL: $f.test.mjs is missing"; exit 1; }; done
out=$(timeout 120 node --test slack.test.mjs manual.test.mjs register.test.mjs packaging.test.mjs 2>&1) && {
  echo "OK: slack, manual, register and packaging tests pass"; exit 0; }
echo "FAIL: $(printf '%s' "$out" | grep -E '^ *not ok|✖' | head -5 | tr '\n' ' ')"; exit 1

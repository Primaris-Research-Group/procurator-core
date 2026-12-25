#!/usr/bin/env bash
# A token Slack refuses, one with chat:write and one that is not xoxp- save nothing.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
[ -w /dev/shm ] && export TMPDIR=/dev/shm      # the tests' databases in memory: the same tests, sooner
for w in "refused('invalid_auth')" "chat:write" "'xoxb-'"; do
  grep -qF -- "$w" test_connector_slack_page.py || { echo "FAIL: the test no longer tries $w"; exit 1; }
done
if PROCURATOR_NO_KEYS=1 timeout 120 python3 -m unittest test_connector_slack_page.Connecting.test_what_slack_or_the_owner_gets_wrong_saves_nothing >/dev/null 2>&1; then
  echo "OK: a refused token, one with chat:write and one that is not xoxp- save nothing"; exit 0
fi
echo "FAIL: a token that should be refused was saved, or its test fails"; exit 1

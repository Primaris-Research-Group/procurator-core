#!/usr/bin/env bash
# No token in the page, an answer, an error or a log; HTML in a team name is escaped.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
[ -w /dev/shm ] && export TMPDIR=/dev/shm      # the tests' databases in memory: the same tests, sooner
T=test_connector_slack_page.NothingLeaks
if PROCURATOR_NO_KEYS=1 timeout 120 python3 -m unittest "$T.test_no_token_in_the_page_an_answer_an_error_or_a_log" \
  "$T.test_html_in_a_team_name_is_escaped" >/dev/null 2>&1; then
  echo "OK: no token in the page, an answer, an error or a log, and HTML in a team name is escaped"; exit 0
fi
echo "FAIL: a token leaked or a team name was not escaped (python3 -m unittest $T)"; exit 1

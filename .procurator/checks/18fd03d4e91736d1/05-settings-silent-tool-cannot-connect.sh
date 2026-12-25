#!/usr/bin/env bash
# Loading Settings sends Slack nothing, and slack_read cannot connect or disconnect.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
[ -w /dev/shm ] && export TMPDIR=/dev/shm      # the tests' databases in memory: the same tests, sooner
T=test_connector_slack_page.WhoMayDoIt
if PROCURATOR_NO_KEYS=1 timeout 120 python3 -m unittest "$T.test_loading_settings_sends_slack_nothing" \
  "$T.test_slack_read_cannot_connect_or_disconnect" >/dev/null 2>&1; then
  echo "OK: loading Settings sends Slack nothing, and slack_read cannot connect or disconnect"; exit 0
fi
echo "FAIL: Settings asked Slack something, or slack_read reached connect or disconnect (python3 -m unittest $T)"; exit 1

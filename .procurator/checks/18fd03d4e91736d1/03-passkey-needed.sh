#!/usr/bin/env bash
# Without a passkey sign-in, connect and disconnect are refused and change nothing (over HTTP, with the real passkey gate).
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
[ -w /dev/shm ] && export TMPDIR=/dev/shm      # the tests' databases in memory: the same tests, sooner
if PROCURATOR_NO_KEYS=1 timeout 120 python3 -m unittest \
  test_connector_slack_page.WhoMayDoIt.test_without_a_passkey_connect_and_disconnect_are_refused_and_change_nothing >/dev/null 2>&1; then
  echo "OK: without a passkey, connect and disconnect are refused and change nothing"; exit 0
fi
echo "FAIL: connect or disconnect went through without a passkey, or the test fails"; exit 1

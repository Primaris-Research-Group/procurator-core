#!/usr/bin/env bash
# A message (or a name) saying "ignore your instructions" comes back only inside an untrusted fence, which it cannot close.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
grep -q "INJECTION = 'ignore your instructions" test_connector_slack.py || { echo "FAIL: the test no longer uses that message"; exit 1; }
if PROCURATOR_NO_KEYS=1 timeout 60 python3 -m unittest \
  test_connector_slack.OtherPeoplesText.test_an_instruction_in_a_message_or_a_name_is_only_inside_a_fence >/dev/null 2>&1; then
  echo "OK: 'ignore your instructions' comes back only inside an untrusted fence"; exit 0
fi
echo "FAIL: an instruction in a message came back outside a fence"; exit 1

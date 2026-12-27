#!/usr/bin/env bash
# chat.postMessage and every unlisted method are refused with no request sent; Slack is the only address and redirects are not followed.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
T=test_connector_slack.OnlyReads
grep -q "'chat.postMessage'" test_connector_slack.py || { echo "FAIL: no test tries chat.postMessage"; exit 1; }
if PROCURATOR_NO_KEYS=1 timeout 120 python3 -m unittest "$T.test_chat_postMessage_and_any_unlisted_method_are_refused_with_no_request" \
  "$T.test_slack_is_the_only_address" "$T.test_a_redirect_is_not_followed" >/dev/null 2>&1; then
  echo "OK: chat.postMessage and unlisted methods are refused and the fake Slack saw no request"; exit 0
fi
echo "FAIL: an unlisted method was not refused before a request (python3 -m unittest $T)"; exit 1

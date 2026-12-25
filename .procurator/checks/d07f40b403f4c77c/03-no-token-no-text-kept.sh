#!/usr/bin/env bash
# No token in results, errors or logs, and no message text written to disk (through the real broker, its databases scanned).
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
T=test_connector_slack.NothingLeaks
if PROCURATOR_NO_KEYS=1 timeout 120 python3 -m unittest "$T.test_no_token_in_results_errors_or_logs_and_no_message_text_on_disk" \
  "$T.test_reading_opens_no_file_for_writing" >/dev/null 2>&1; then
  echo "OK: no token in results, errors or logs, and no message text on disk"; exit 0
fi
echo "FAIL: a token or message text leaked (python3 -m unittest $T)"; exit 1

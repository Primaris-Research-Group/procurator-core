#!/usr/bin/env bash
# The link's manifest is valid JSON with the 13 scopes of manual/slack.md and none that writes.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
if PROCURATOR_NO_KEYS=1 timeout 60 python3 -m unittest \
  test_connector_slack_page.Manifest.test_the_link_and_the_text_to_copy_hold_the_scopes_of_the_guide_and_none_that_writes >/dev/null 2>&1; then
  echo "OK: the link's manifest is valid JSON with the guide's 13 scopes, none that writes"; exit 0
fi
echo "FAIL: the link's manifest is not JSON with exactly the guide's 13 read scopes"; exit 1

#!/usr/bin/env bash
# Paging, a thread, search, 429, a revoked token, missing_scope and feature_not_enabled each have a passing test (a missing one is an error).
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
M=test_connector_slack
bad=()
for t in Reading.test_a_long_channel_comes_a_hundred_at_a_time_and_nothing_is_lost Reading.test_never_more_than_six_requests_when_slack_gives_little_at_a_time \
  Reading.test_a_thread_is_whole_once_across_pages Reading.test_search_gives_the_link_and_goes_on_with_a_cursor \
  WhenSlackSaysNo.test_429_says_when_and_does_not_ask_again_before_then WhenSlackSaysNo.test_a_short_wait_is_waited_and_never_more_than_five_seconds_in_all \
  WhenSlackSaysNo.test_a_revoked_token WhenSlackSaysNo.test_missing_scope_is_named WhenSlackSaysNo.test_search_that_is_off_leaves_reading; do
  PROCURATOR_NO_KEYS=1 timeout 60 python3 -m unittest "$M.$t" >/dev/null 2>&1 || bad+=("$t")
done
[ ${#bad[@]} -eq 0 ] && { echo "OK: paging, thread, search, 429, revoked token, missing_scope and feature_not_enabled are tested and pass"; exit 0; }
echo "FAIL: ${bad[*]}"; exit 1

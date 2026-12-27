#!/usr/bin/env bash
# No English left on the card or in its answers for a Spanish owner.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
[ -w /dev/shm ] && export TMPDIR=/dev/shm      # the tests' databases in memory: the same tests, sooner
T=test_connector_slack_page.Spanish
if PROCURATOR_NO_KEYS=1 timeout 120 python3 -m unittest "$T.test_no_english_left_on_the_card_or_in_its_answers" \
  "$T.test_a_spanish_owner_gets_the_page_and_the_answers_in_spanish" >/dev/null 2>&1; then
  echo "OK: the card and its answers have no English left for a Spanish owner"; exit 0
fi
echo "FAIL: English is left on the card or in an answer (python3 -m unittest $T)"; exit 1

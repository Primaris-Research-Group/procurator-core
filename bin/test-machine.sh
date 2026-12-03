#!/usr/bin/env bash
# PROCURATOR machine-level test battery. Runs on the Mac or the PC; needs no droplet, account or key.
#   bash bin/test-machine.sh              every phase that can run here
#   bash bin/test-machine.sh --list       what exists and what is still planned
#   bash bin/test-machine.sh --phase 1    one phase
set -euo pipefail
cd "$(dirname "$0")/.."
# The Mac keeps playwright-core with the browser worker; phases that drive a page need it.
if [[ -z "${PROCURATOR_PLAYWRIGHT_PATH:-}" && -d "$HOME/Procurator/browser/node/node_modules/playwright-core" ]]; then
  export PROCURATOR_PLAYWRIGHT_PATH="$HOME/Procurator/browser/node/node_modules/playwright-core"
fi
# 0.39.0: the browser-driver suites (P2-12) drive a real Chrome. Use the one this machine already has, so they run here
# instead of being skipped (they had never run on the Mac; one of them had never run anywhere).
if [[ -z "${PROCURATOR_TEST_CHROME:-}" ]]; then
  for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" /usr/bin/google-chrome /usr/bin/google-chrome-stable /usr/bin/chromium; do
    if [[ -x "$c" ]]; then export PROCURATOR_TEST_CHROME="$c"; break; fi
  done
fi
# 0.55.0: the worker's copy of playwright-core lives under node/node_modules on the Mac; pdf.js sits beside it (PDF reading).
if [[ -z "${PROCURATOR_PLAYWRIGHT_PATH:-}" && -d "$HOME/Procurator/browser/node_modules/playwright-core" ]]; then
  export PROCURATOR_PLAYWRIGHT_PATH="$HOME/Procurator/browser/node_modules/playwright-core"
fi
exec python3 bin/machine-tests.py "$@"

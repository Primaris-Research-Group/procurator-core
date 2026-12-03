#!/bin/bash
# PROCURATOR: record how Outlook's page is BUILT, with everything it says masked, so a fast Outlook reader can be written.
# Run on the Mac while the assistant's own browser has Outlook open. It only looks at the page: nothing is pressed, typed or
# changed, and no text of any mail is written (letters become x, digits 9; field values and mail ids become lengths).
#   bash bin/outlook-capture.sh
# Result: reports/outlook-capture-<time>/ in this folder. Open any file there to see exactly what was recorded.
# macOS ships bash 3.2: keep this script free of bash 4 features.
set -u
cd "$(dirname "$0")/.." || exit 1
[ "$(uname -s)" = Darwin ] || { echo "Run this on the Mac."; exit 1; }
NODE=$(command -v node || true); [ -n "$NODE" ] || NODE=/opt/homebrew/bin/node
[ -x "$NODE" ] || { echo "Node.js was not found."; exit 1; }
PW="$HOME/Procurator/browser/node/node_modules/playwright-core"
[ -f "$PW/package.json" ] || { echo "The browser node is not installed on this Mac (run its installer first)."; exit 1; }
OUT="reports/outlook-capture-$(date +%Y%m%d-%H%M%S)"
PROCURATOR_PLAYWRIGHT_PATH="$PW" "$NODE" integrations/browser-worker/live-test/outlook-skeleton.cjs "$OUT" || exit 1
echo
echo "Saved to $OUT"
echo "Check it if you like:  head -40 $OUT/3-results-with-a-message-open.tree.txt"
echo "Then tell Claude it is done; Claude reads it from this folder."

#!/bin/bash
# PROCURATOR for Mac (0.57.4): sets up this Mac's browser for your PROCURATOR server, as you (no administrator password).
# The installer package opens this once; open it again any time from /Library/Application Support/PROCURATOR.
R="/Library/Application Support/PROCURATOR"
export PROCURATOR_NODE="$R/runtime/current/node/bin/node"
export PROCURATOR_PY3="$R/runtime/current/python/bin/python3"
export PROCURATOR_NODE_MODULES="$R/node_modules"
# A new Mac has no server yet: the join line names it. A Mac that already joined keeps its connection.
export PROCURATOR_HOST="root@not-joined.invalid" PROCURATOR_KEEP_RELAY=1
C="$HOME/Procurator/browser/config.json"
if [ -f "$C" ] && grep -q '"relay"' "$C" && ! grep -q 'not-joined.invalid' "$C"; then export PROCURATOR_SKIP_JOIN=1; fi
clear
echo "PROCURATOR for Mac $(cat "$R/VERSION" 2>/dev/null): setting up this Mac's browser"
echo
bash "$R/worker/install-procurator-browser-mac.sh"
rc=$?
echo
if [ $rc -eq 0 ]; then echo "Finished. You can close this window."; else echo "Setup stopped (above). Fix that, then open \"Set Up PROCURATOR\" again in $R."; fi
read -r -p "Press Enter to close. " _ || true

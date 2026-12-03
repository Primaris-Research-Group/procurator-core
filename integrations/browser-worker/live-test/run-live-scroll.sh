#!/bin/bash
# PROCURATOR live scroll test (web 0.36.0), on the Mac. Read-only: opens real sites in a SEPARATE Chrome profile and reads
# them with the new driver (scroll all / down / top, text_offset). Nothing is typed, clicked or submitted; no sign-ins.
#   bash integrations/browser-worker/live-test/run-live-scroll.sh            all sites (about 10 minutes)
#   bash integrations/browser-worker/live-test/run-live-scroll.sh amazon okta   only sites whose name contains these words
# Report: ~/procurator-test-reports/live-scroll-<time>/ (results.json + screenshots). Chrome runs behind
# your work, started the way the Mac worker starts it. Keep the Mac on a network that reaches these sites.
# macOS ships bash 3.2: keep this script free of bash 4 features.
set -u
[ "$(uname -s)" = Darwin ] || { echo "Run this on the Mac."; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
NODE=$(command -v node || true); [ -n "$NODE" ] || { echo "Node.js is needed."; exit 1; }
BASE="$HOME/Procurator/browser/livetest"; PROFILE="$BASE/profile"; PORT=9335
PW="$HOME/Procurator/browser/node/node_modules/playwright-core"
if [ ! -f "$PW/package.json" ]; then mkdir -p "$BASE/node" && (cd "$BASE/node" && npm init -y >/dev/null && npm install --silent --no-audit --no-fund playwright-core@1 >/dev/null); PW="$BASE/node/node_modules/playwright-core"; fi
OUT="$HOME/procurator-test-reports/live-scroll-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$OUT"
pids() { pgrep -f -- "--user-data-dir=$PROFILE" || true; }
cdp_up() { curl -s --max-time 1 "http://127.0.0.1:$PORT/json/version" >/dev/null; }
quit_chrome() {
  PROCURATOR_PLAYWRIGHT_PATH="$PW" "$NODE" -e "require(process.env.PROCURATOR_PLAYWRIGHT_PATH).chromium.connectOverCDP('http://127.0.0.1:$PORT').then(async b=>{const s=await b.newBrowserCDPSession();await s.send('Browser.close').catch(()=>{});}).catch(()=>{})" >/dev/null 2>&1
  for i in $(seq 1 20); do [ -z "$(pids)" ] && return; sleep 0.5; done; kill $(pids) 2>/dev/null || true
}
[ -n "$(pids)" ] && quit_chrome
rm -rf "$PROFILE"; mkdir -p "$PROFILE"
FRONT=$(osascript -e 'tell application "System Events" to get unix id of first application process whose frontmost is true' 2>/dev/null)
# The same flags the Mac worker 1.2.1 uses (a covered window keeps drawing).
open -g -n -a "Google Chrome" --args --user-data-dir="$PROFILE" --remote-debugging-port=$PORT --remote-debugging-address=127.0.0.1 \
  --no-first-run --no-default-browser-check --window-size=1280,800 --disable-features=Translate \
  --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling about:blank
for i in $(seq 1 60); do cdp_up && break; sleep 0.25; done
cdp_up || { echo "Chrome did not open its debugging port."; exit 1; }
sleep 1; [ -n "$FRONT" ] && osascript -e "tell application \"System Events\" to set frontmost of (first process whose unix id is $FRONT) to true" >/dev/null 2>&1
echo "PROCURATOR live scroll test · driver $(grep -o '"version": "[^"]*"' "$HERE/../../web-plugin/package.json") · $(date '+%Y-%m-%d %H:%M')"
echo "Chrome runs behind your work in a separate profile; nothing is typed or clicked."
echo
PROCURATOR_PLAYWRIGHT_PATH="$PW" "$NODE" "$HERE/live-scroll.cjs" "http://127.0.0.1:$PORT" "$OUT" "$@"
quit_chrome; rm -rf "$PROFILE"
echo
echo "Report: $OUT  (results.json + screenshots; Claude can read it from there)"

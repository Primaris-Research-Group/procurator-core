#!/bin/bash
# PROCURATOR Mac browser node — Phase 0 spike (build plan 2026-11-15, section 3). Run on the Mac, in Terminal, as yourself.
#   bash run-spike.sh                         local test site only (fake login, nothing real)
#   bash run-spike.sh --real https://www.hotels.com/login   also measure Chrome's fill on a real login page (no submit)
#   bash run-spike.sh --real URL --submit     also press Sign in on that real page (signs in to your own account)
#   bash run-spike.sh --keep                  keep the spike Chrome profile afterwards (default: deleted)
# It opens a separate Chrome (its own profile, not your everyday Chrome), asks you to import one file into it once,
# then answers Q1–Q7 and says which sign-in route to build (B: Chrome's password manager, A: Mac keychain vault).
# Field values are never printed or saved; the result file holds lengths and yes/no answers only.
# macOS ships bash 3.2: keep this script free of bash 4 features.
set -u
[ "$(uname -s)" = Darwin ] || { echo "Run this on the Mac."; exit 1; }
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
[ -x "$CHROME" ] || { echo "Google Chrome is not in /Applications."; exit 1; }
NODE=$(command -v node || true)
[ -n "$NODE" ] && [ "$("$NODE" -p 'process.versions.node.split(".")[0]')" -ge 18 ] || { echo "Node.js 18 or later is needed (brew install node)."; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="$HOME/Procurator/browser/spike"
PROFILE="$BASE/profile"; PORT=9333; SITE_PORT=8765; SITE="http://localhost:$SITE_PORT"
REALS=""; SUBMIT=""; KEEP=""
while [ $# -gt 0 ]; do
  case "$1" in
    --real) REALS="$REALS $2"; shift 2;;
    --submit) SUBMIT=--submit; shift;;
    --keep) KEEP=1; shift;;
    *) echo "Unknown option $1"; exit 2;;
  esac
done
mkdir -p "$BASE"; chmod 700 "$BASE"
RESULT="$BASE/result.json"; LOG="$BASE/checks.jsonl"; : > "$LOG"
ask() { local a; read -r -p "$1 [y/n] " a; case "$a" in y|Y|yes) echo yes;; *) echo no;; esac; }
frontmost() { osascript -e 'tell application "System Events" to get name of first application process whose frontmost is true' 2>/dev/null; }
spike_pids() { pgrep -f -- "--user-data-dir=$PROFILE" || true; }
cdp_up() { curl -s --max-time 1 "http://127.0.0.1:$PORT/json/version" >/dev/null; }
cdp_quit() {   # ask Chrome itself to quit (it saves cookies first), through the debugging port
  "$NODE" -e "require(process.env.SPIKE_PLAYWRIGHT).chromium.connectOverCDP('http://127.0.0.1:$PORT').then(async b=>{const s=await b.newBrowserCDPSession();await s.send('Browser.close').catch(()=>{});}).catch(()=>{})" >/dev/null 2>&1
}
stop_chrome() {
  local p; p=$(spike_pids); [ -n "$p" ] || return 0
  STOPPED=killed
  if cdp_up; then
    cdp_quit
    for i in $(seq 1 30); do [ -z "$(spike_pids)" ] && { STOPPED=cdp_quit; return 0; }; sleep 0.5; done
  fi
  STOPPED=sigterm
  # Main process first (it has no --type= switch), so it writes cookies and passwords before exiting.
  for pid in $p; do ps -o command= -p "$pid" | grep -q -- '--type=' || kill -TERM "$pid" 2>/dev/null; done
  for i in 1 2 3 4 5 6 7 8 9 10; do [ -z "$(spike_pids)" ] && return 0; sleep 1; done
  STOPPED=killed
  kill -KILL $(spike_pids) 2>/dev/null || true
}
FLAGS="--user-data-dir=$PROFILE --remote-debugging-port=$PORT --remote-debugging-address=127.0.0.1 --no-first-run --no-default-browser-check --window-size=1280,800 --disable-features=Translate"
main_pid() { for pid in $(spike_pids); do ps -o command= -p "$pid" | grep -q -- '--type=' || { echo "$pid"; return; }; done; }
front_spike() {   # bring THIS Chrome (by process id) to the front, never your everyday Chrome
  local p; p=$(main_pid); [ -n "$p" ] || return 0
  osascript -e "tell application \"System Events\" to set frontmost of (first process whose unix id is $p) to true" >/dev/null 2>&1 || true
}
restore_front() {   # put back the app that was in front (what the worker will do); FOCUS_RESTORED=yes|no
  [ -n "$1" ] || { FOCUS_RESTORED=no; return 0; }
  [ "$(frontmost)" = "$1" ] && { FOCUS_RESTORED=yes; return 0; }
  osascript -e "tell application \"$1\" to activate" >/dev/null 2>&1; sleep 0.7
  [ "$(frontmost)" = "$1" ] && FOCUS_RESTORED=yes || FOCUS_RESTORED=no
}
start_chrome() {   # $1 = URL. Q4: try a background start first; fall back to starting the binary.
  local before after
  before=$(frontmost)
  open -g -n -a "Google Chrome" --args $FLAGS "$1" 2>/dev/null
  for i in $(seq 1 40); do cdp_up && break; sleep 0.25; done
  if cdp_up && [ -n "$(spike_pids)" ]; then
    sleep 1; after=$(frontmost); LAUNCH=open_g; [ "$before" = "$after" ] && FOCUS_KEPT=yes || FOCUS_KEPT=no
    restore_front "$before"
    return 0
  fi
  stop_chrome
  "$CHROME" $FLAGS "$1" >/dev/null 2>&1 &
  disown $! 2>/dev/null || true
  for i in $(seq 1 60); do cdp_up && break; sleep 0.25; done
  LAUNCH=binary; FOCUS_KEPT=no; sleep 1; restore_front "$before"
  cdp_up
}

echo "1/6 Driver library and local test site"
if [ ! -f "$BASE/node/node_modules/playwright-core/package.json" ]; then
  mkdir -p "$BASE/node" && (cd "$BASE/node" && npm init -y >/dev/null && npm install --silent --no-audit --no-fund playwright-core@1 >/dev/null) || { echo "npm install failed"; exit 1; }
fi
export SPIKE_PLAYWRIGHT="$BASE/node/node_modules/playwright-core"
umask 077
python3 -c 'import secrets;print("Sp1ke-"+secrets.token_urlsafe(12))' > "$BASE/password"
SPIKE_PASSWORD_FILE="$BASE/password" python3 "$HERE/spike_server.py" $SITE_PORT >/dev/null 2>&1 &
SERVER=$!
disown $SERVER 2>/dev/null || true     # no "Terminated" line when it is stopped at the end
trap 'kill $SERVER 2>/dev/null; rm -f "$BASE/spike-logins.csv"' EXIT
for i in $(seq 1 20); do curl -s --max-time 1 "$SITE/health" >/dev/null && break; sleep 0.25; done
CSV="$BASE/spike-logins.csv"
# Chrome's import format: one header line, then name,url,username,password,note. The url needs its scheme and port.
printf 'name,url,username,password,note\nspike,%s/login,spike-user,%s,\n' "$SITE" "$(cat "$BASE/password")" > "$CSV"
python3 - "$CSV" <<'CHECK' || { echo "The import file is not in Chrome's format (bug in this script)."; exit 1; }
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1])))
assert len(rows) == 1 and rows[0]['url'].startswith('http://localhost:') and rows[0]['username'] == 'spike-user' and rows[0]['password'].startswith('Sp1ke-'), rows
CHECK

echo "2/6 Starting the spike Chrome (separate profile; your everyday Chrome is not touched)"
[ -n "$(spike_pids)" ] && stop_chrome
start_chrome "chrome://password-manager/settings" || { echo "Chrome did not open its local debugging port."; exit 1; }
echo "    started with: $LAUNCH; your front app stayed in front: $FOCUS_KEPT; put back in front afterwards: $FOCUS_RESTORED"
Q4_RESTORED=$FOCUS_RESTORED
front_spike
echo
echo "3/6 In the spike Chrome window: Settings page › Import passwords › Select file, and choose:"
echo "      $CSV"
[ -n "$REALS" ] && echo "    Also import a CSV with the real site(s) you passed (export from your everyday Chrome, keep only those rows, delete it after)."
echo "    Do NOT sign that Chrome in to your Google account."
read -r -p "    Press Enter when the import says it is done. " _
osascript -e 'tell application "Terminal" to activate' >/dev/null 2>&1 || true
echo "    The checks below run with the spike Chrome behind Terminal, as the worker's will."
Q1=$(ask "Q1. Did Chrome say the password(s) were imported?")
Q5=$(ask "Q5. Did macOS show any Keychain prompt (for example 'Chrome Safe Storage')?")

echo "4/6 Fill checks (lengths only)"
"$NODE" "$HERE/spike.cjs" "http://127.0.0.1:$PORT" fill "$SITE/login2" --two-step --type-user spike-user --submit | sed 's/"check":"/"check":"two_step_/' | tee -a "$LOG"
"$NODE" "$HERE/spike.cjs" "http://127.0.0.1:$PORT" signed-in "$SITE/logout" >/dev/null 2>&1
# The one-page sign-in runs last, so the restart check below finds its session.
"$NODE" "$HERE/spike.cjs" "http://127.0.0.1:$PORT" fill "$SITE/login" --submit | tee -a "$LOG"
for u in $REALS; do "$NODE" "$HERE/spike.cjs" "http://127.0.0.1:$PORT" fill "$u" $SUBMIT | sed 's/"check":"/"check":"real_/' | tee -a "$LOG"; done

echo "5/6 Restart check (does the profile keep the sign-in?)"
stop_chrome; STOP_METHOD=$STOPPED; echo "    Chrome stopped by: $STOP_METHOD"; sleep 1
start_chrome "about:blank" >/dev/null || true
"$NODE" "$HERE/spike.cjs" "http://127.0.0.1:$PORT" signed-in "$SITE/account" | sed 's/"check":"/"check":"after_restart_/' | tee -a "$LOG"
stop_chrome

echo "6/6 Result"
python3 - "$LOG" "$RESULT" "$Q1" "$Q5" "$LAUNCH" "$FOCUS_KEPT" "$Q4_RESTORED" "$STOP_METHOD" <<'PY'
import json, sys, platform, subprocess
log, result, q1, q5, launch, focus, restored, stop = sys.argv[1:]
rows = [json.loads(l) for l in open(log) if l.strip().startswith('{')]
pick = lambda c: next((r for r in rows if r.get('check') == c), {})
fill, sub = pick('fill'), pick('submit')
two, two_sub = [r for r in rows if r.get('check') == 'two_step_fill'], pick('two_step_submit')
real = [r for r in rows if r.get('check') == 'real_fill']
again = pick('after_restart_signed_in')
q2 = bool(fill.get('filled_by')) and all(r.get('filled_by') for r in real)
q3 = bool(sub.get('signed_in'))
# Two-page sign-in as the worker will do it: the worker types the username on page 1 (not a secret), Chrome fills the password on page 2.
two_pw = [r for r in two if r.get('field') == 'password']
q7 = bool(two_pw) and all(r.get('filled_by') for r in two_pw) and bool(two_sub.get('signed_in'))
ans = {'Q1_import_without_google_signin': q1 == 'yes', 'Q2_fill_under_driver': q2, 'Q2_fill_method': fill.get('filled_by'),
       'Q2_real_sites': [{'url': r.get('url'), 'filled_by': r.get('filled_by')} for r in real],
       'Q3_sign_in_after_fill': q3, 'Q4_launch': launch, 'Q4_front_app_kept': focus == 'yes', 'Q4_front_app_put_back': restored == 'yes',
       'Q4_checks_ran_behind_terminal': q2 and q3, 'Q5_keychain_prompt': q5 == 'yes',
       'Q6_signed_in_after_restart': bool(again.get('signed_in')), 'Q6_chrome_stopped_by': stop, 'Q7_two_step_fill': q7}
route = 'B' if ans['Q1_import_without_google_signin'] and q2 and q3 else 'A'
try:
    chrome = subprocess.run(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '--version'], capture_output=True, text=True, timeout=20).stdout.strip()
except Exception:
    chrome = '?'
out = {'answers': ans, 'route': route, 'chrome': chrome, 'macos': platform.mac_ver()[0], 'checks': rows}
json.dump(out, open(result, 'w'), indent=2)
for k, v in ans.items():
    print('  %-34s %s' % (k, v))
print('\n  Sign-in route to build: %s (%s)' % (route, "Chrome's password manager" if route == 'B' else 'Mac keychain vault'))
print('  Saved: ' + result + '  (send this file to the build team; it holds no passwords)')
PY
rm -f "$BASE/password" "$CSV"
if [ -z "$KEEP" ]; then rm -rf "$PROFILE"; echo "  Spike Chrome profile deleted."; else echo "  Spike profile kept: $PROFILE"; fi

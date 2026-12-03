#!/usr/bin/env bash
# 0.39.0 follow-up (Nov 19). The deploy test said the background-work tools (deep_work_*) and the lab tools
# (health_labs_*) are in no allow-list in openclaw.json, although the deploy adds deep_work_* to tools.alsoAllow.
# This shows what the server's settings file holds now and why, and repairs it:
#   1. reads the file and the gateway's own messages about it (nothing changed yet);
#   2. if tools are missing: stops the gateway, adds them, and takes out the setting that is the likely cause
#      (agents.entries.main.timeoutSeconds, added in 0.38.5; it never took effect: the Nov 19 chat turn ran the full
#      30 minutes of agents.defaults.timeoutSeconds, not 7);
#   3. starts the gateway and checks that the tools are STILL in the file after it has started.
# No code, credential or permission is changed; only the two lists above. A copy of the file is kept beside it.
# Usage: bash bin/fix-tool-allowlist.sh 2>&1 | tee fix-allowlist.txt
set -uo pipefail
[[ -n "${HOST:-}" ]] || . "$(dirname "${BASH_SOURCE[0]}")/host.sh"   # 0.47.7: PROCURATOR_HOST (config/local.env)
cd "$(dirname "$0")/.."
if [[ "${PROCURATOR_SKIP_CALL_CHECK:-${PROCURATOR_SKIP_CALL_CHECK:-}}" != 1 ]]; then
  if ! ssh -o ConnectTimeout=15 "$HOST" "docker exec -i procurator-openclaw-gateway-1 node --input-type=module" < bin/call-guard.mjs; then
    echo "STOPPED: a phone call is in progress or could not be checked. Nothing was changed. Run this again after the call."
    exit 1
  fi
fi
ssh -o ConnectTimeout=15 "$HOST" 'bash -s' <<'REMOTE'
cd /opt/procurator
G=procurator-openclaw-gateway-1
cat > /root/allowlist-check.py <<'PY'
import json, os, shutil, sys, time, glob
P = '/opt/procurator/state/openclaw.json'
WANT = ['deep_work_start', 'deep_work_status', 'deep_work_get', 'deep_work_note', 'deep_work_finish',
        'health_labs_capture', 'health_labs_list', 'health_labs_trend', 'health_labs_review']
mode = sys.argv[1]
c = json.load(open(P))
allow = c.setdefault('tools', {}).setdefault('alsoAllow', [])
missing = [t for t in WANT if t not in allow]
main = ((c.get('agents') or {}).get('entries') or {}).get('main') or {}
if mode == 'show':
    print('  tools.alsoAllow: %d names; missing: %s' % (len(allow), ', '.join(missing) or 'none'))
    print('  agents.entries.main.timeoutSeconds: %s' % (main.get('timeoutSeconds', 'not in the file')))
    print('  agents.defaults.timeoutSeconds: %s' % ((c.get('agents') or {}).get('defaults') or {}).get('timeoutSeconds'))
    print('  tools.profile: %s' % (c.get('tools') or {}).get('profile'))
    files = sorted(glob.glob(P + '*'), key=os.path.getmtime)[-8:]
    print('  settings files, oldest to newest:')
    for f in files:
        print('    %s  %s  %d bytes' % (time.strftime('%m-%d %H:%M:%S', time.gmtime(os.path.getmtime(f))), os.path.basename(f), os.path.getsize(f)))
    sys.exit(3 if missing else 0)
if mode == 'fix':
    shutil.copy2(P, P + '.before-allowlist-fix-' + time.strftime('%Y%m%dT%H%M%S'))
    allow.extend(missing)
    entries = (c.get('agents') or {}).get('entries') or {}
    if 'timeoutSeconds' in (entries.get('main') or {}):
        del entries['main']['timeoutSeconds']
        if not entries['main']: del entries['main']
        if not entries: del c['agents']['entries']
        print('  removed agents.entries.main.timeoutSeconds')
    st = os.stat(P); tmp = P + '.tmp'
    json.dump(c, open(tmp, 'w'), indent=2); os.chown(tmp, st.st_uid, st.st_gid); os.chmod(tmp, st.st_mode & 0o777); os.replace(tmp, P)
    print('  added: %s' % (', '.join(missing) or 'nothing'))
PY
echo "=== 1. The settings file now (UTC times) ==="
python3 /root/allowlist-check.py show; need=$?
echo; echo "=== 2. What the gateway said about its settings since it started ==="
docker logs --since 3h $G 2>&1 | grep -iE "config.*(invalid|reject|restor|recover|last.known|unknown|unrecogni|clobber|revert|backup)|openclaw\.json|schema|alsoAllow|unknown tool|not registered" | grep -v "procurator-web\] interactive" | tail -15
[ "$need" = 0 ] && { echo; echo "Nothing is missing; nothing was changed or restarted."; rm -f /root/allowlist-check.py; exit 0; }
echo; echo "=== 3. Repair, with the gateway stopped ==="
./bin/assistant stop
python3 /root/allowlist-check.py fix
./bin/assistant start
echo "  waiting for the gateway (about 3 minutes)"
for i in $(seq 1 30); do sleep 10; docker ps --format '{{.Status}}' --filter name=openclaw-gateway | grep -q '(healthy)' && break; done
docker ps --format '  {{.Names}}  {{.Status}}' --filter name=openclaw-gateway
sleep 25
echo; echo "=== 4. The settings file after the gateway started ==="
python3 /root/allowlist-check.py show; after=$?
echo; echo "=== 5. Gateway messages about its settings since the restart ==="
docker logs --since 6m $G 2>&1 | grep -iE "config.*(invalid|reject|restor|recover|last.known|unknown|unrecogni|clobber|revert)|schema|alsoAllow|unknown tool|starting provider" | tail -12
echo
if [ "$after" = 0 ]; then echo "RESULT: FIXED. All nine tools are allow-listed and stayed that way after the restart."
else echo "RESULT: NOT FIXED. The gateway changed the file back when it started. Send this whole output to Claude."; fi
rm -f /root/allowlist-check.py
REMOTE

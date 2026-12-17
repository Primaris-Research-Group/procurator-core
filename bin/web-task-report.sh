#!/usr/bin/env bash
# What happened inside a browser task, step by step, from the server's own records (0.39.1).
# For each task: when it was approved, every step (what was pressed or typed, whether it ran, and why not), every pause,
# hand-off and wake, and how long each took. Reads only; changes nothing.
#   bash bin/web-task-report.sh                 the last 3 tasks
#   bash bin/web-task-report.sh ID [ID ...]     these tasks
# Long labels (a mail row's sender and subject) are shown only as their length. The whole report is saved in reports/ too:
# tell Claude it is there when a task went badly.
[[ -n "${HOST:-}" ]] || . "$(dirname "${BASH_SOURCE[0]}")/host.sh"   # 0.47.7: PROCURATOR_HOST (config/local.env)
# The report is also saved in reports/ inside this folder, whole, so nothing is lost when a long one is pasted from the terminal.
cd "$(dirname "$0")/.." || exit 1
mkdir -p reports; OUT="reports/task-report-$(date +%Y%m%d-%H%M%S).txt"
ssh -o ConnectTimeout=20 "$HOST" "python3 - $*" <<'PY' 2>&1 | tee "$OUT"
import json, sqlite3, sys, time, subprocess
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo('America/New_York')
except Exception:
    TZ = None
import datetime as dt
def at(ts):
    if not ts: return '--:--:--'
    d = dt.datetime.fromtimestamp(ts, TZ) if TZ else dt.datetime.utcfromtimestamp(ts)
    return d.strftime('%H:%M:%S')
db = sqlite3.connect('file:/var/lib/procurator-web/browser.sqlite3?mode=ro', uri=True); db.row_factory = sqlite3.Row
ids = [a for a in sys.argv[1:] if a.isalnum()]
if not ids:
    ids = [r['id'] for r in db.execute('SELECT id FROM web_tasks ORDER BY COALESCE(activated,reviewed,0) DESC LIMIT 3')][::-1]
def short(v, n=40):
    v = ' '.join(str(v or '').split()); return v if len(v) <= n else v[:n - 1] + '…'
def steps_of(plan):
    out = []
    for st in (plan.get('steps') or []):
        c = st.get('control') or {}
        if st.get('kind') == 'navigate': out.append('navigate ' + short(st.get('url', '').split('?')[0], 60))
        else:
            label = ' '.join(str(c.get('label') or '').split())
            # A mail row's label is the sender and subject: show what kind of control it is, not what the mail says.
            shown = label if len(label) <= 24 or (c.get('role') or '') in ('combobox', 'searchbox', 'button', 'tab', 'menuitem') else '(%d characters)' % len(label)
            out.append('%s %s"%s"%s' % (st.get('kind'), (c.get('role') or c.get('tag') or '') + ' ', short(shown, 60), (' = "%s"' % short(st.get('value'), 30)) if st.get('kind') in ('fill', 'select') else ''))
    return '; '.join(out)
spans = []
for tid in ids:
    t = db.execute('SELECT * FROM web_tasks WHERE id=?', (tid,)).fetchone()
    if not t: print('\n=== %s: no such task ===' % tid); continue
    spec = json.loads(t['spec'] or '{}')
    print('\n=== task %s · %s · %s ===' % (tid, short(spec.get('title'), 60), spec.get('mode')))
    print('status %s · steps used %s of %s · misses now %s · no-change streak %s · approved %s · worker %s' % (
        t['status'], t['steps_used'], spec.get('max_steps'), t['failures'], t['no_progress'], at(t['activated']), 'yes' if t['worker_key'] else 'no'))
    plans = {r['id']: r for r in db.execute('SELECT p.* FROM plans p JOIN web_task_actions a ON a.plan_id=p.id WHERE a.task_id=?', (tid,))}
    last = None; counts = {}; first = None; model_s = browser_s = 0.0; op_s = {}
    for e in db.execute('SELECT ts,kind,detail FROM task_events WHERE task_id=? ORDER BY ts', (tid,)):
        try: d = json.loads(e['detail']) if e['detail'] else {}
        except ValueError: d = {}
        gap = (' +%3ds' % (e['ts'] - last)) if last else '      '
        prev = last; last = e['ts']; first = first or e['ts']; line = ''
        if e['kind'] == 'step':
            p = plans.get(d.get('plan')); res = {}; plan = {}
            if p:
                try: plan = json.loads(p['plan'] or '{}'); res = json.loads(p['result'] or '{}') or {}
                except ValueError: pass
            status = d.get('status'); counts[status] = counts.get(status, 0) + 1
            why = ' · '.join(str(x) for x in [res.get('kind') if status != 'completed' else None, d.get('reason') or res.get('reason'), res.get('error_stage') if status != 'completed' else None,
                                              res.get('error_type') if status != 'completed' else None, short(res.get('error_detail'), 110) if res.get('error_detail') else None,
                                              ('moved to ' + short(res.get('moved_to', '').split('?')[0], 60)) if res.get('moved_to') else None] if x)
            line = '%-15s %s%s%s' % (status, steps_of(plan), '' if d.get('changed') is None else (' · page changed' if d.get('changed') else ' · NOTHING changed'), (' · WHY: ' + why) if why else '')
            if d.get('lane'): line += ' · ' + str(d['lane'])
            # Where the time went: the browser part (server + home machine) and the rest (the model thinking, the gateway).
            if isinstance(d.get('browser_s'), (int, float)):
                rest = max(0.0, (e['ts'] - prev) - d['browser_s']) if prev else None
                browser_s += d['browser_s']; model_s += rest or 0
                # 0.57.9: what the browser seconds were made of (each driver operation of this step, relay included); the remainder
                # is the server's own work (policy, journal, records).
                ops = d.get('ops') if isinstance(d.get('ops'), dict) else None
                made = ''
                if ops:
                    parts = ['%s %.1fs' % ({'snapshot': 'page read', 'act': 'the step'}.get(k, k), v) for k, v in ops.items() if k != 'calls' and isinstance(v, (int, float))]
                    used = sum(v for k, v in ops.items() if k != 'calls' and isinstance(v, (int, float)))
                    made = ' (%s; server %.1fs)' % (', '.join(parts), max(0.0, d['browser_s'] - used))
                    for k, v in ops.items():
                        if k != 'calls' and isinstance(v, (int, float)): op_s[k] = op_s.get(k, 0.0) + v
                line += ' · browser %ds%s%s' % (d['browser_s'], made, '' if rest is None else ', model and gateway %ds' % rest)
            if d.get('reads') == 1: line += ' · one page read'
        else:
            line = '%s %s' % (e['kind'], short(json.dumps(d), 150) if d else '')
        print('  %s%s  %s' % (at(e['ts']), gap, line))
    print('  steps by result: ' + (', '.join('%s %d' % kv for kv in sorted(counts.items())) or 'none'))
    if browser_s: print('  time in steps: browser %d s, model and gateway %d s' % (browser_s, model_s))
    if op_s: print('  browser time by operation: ' + ', '.join('%s %d s' % ({'snapshot': 'page reads', 'act': 'the steps themselves'}.get(k, k), v) for k, v in sorted(op_s.items(), key=lambda kv: -kv[1])))
    if first: spans.append((min(first, t['activated'] or first), last))
    rs = db.execute('SELECT event_id,status,updated FROM web_task_resumes WHERE task_id=? ORDER BY updated', (tid,)).fetchall()
    if rs: print('  runs: ' + ' | '.join('%s %s %s' % (at(r['updated']), short(r['event_id'], 28), r['status']) for r in rs))
import re
def iso(ts): return dt.datetime.utcfromtimestamp(ts).strftime('%Y-%m-%dT%H:%M:%SZ')
WANT = re.compile(r'webtask-|deepwork-|timed out|timeout|abort|run (failed|error)|outcome=error|overloaded|rate.?limit|ECONNRESET|out of memory|SIGTERM|SIGKILL|gateway (start|ready|listening)', re.I)
SKIP = re.compile(r'startup phase|schema-preflight|database open|memory pressure')
def gateway(title, args):
    print('\n=== gateway: %s ===' % title)
    try:
        log = subprocess.run(['docker', 'logs'] + args + ['procurator-openclaw-gateway-1'], capture_output=True, text=True, timeout=60)
        lines = (log.stdout + log.stderr).split('\n')
        mem = [float(m.group(1)) for l in lines for m in [re.search(r'memory pressure: .*?rss=([\d.]+) GiB', l)] if m]
        lim = next((m.group(1) for l in lines for m in [re.search(r'memory pressure: .*?limit=([\d.]+ \w+)', l)] if m), '?')
        print('  memory pressure warnings: %d · gateway memory %.2f to %.2f GiB of a %s limit' % (len(mem), min(mem), max(mem), lim) if mem else '  no memory pressure warnings')
        start = sorted(int(m.group(1)) for l in lines for m in [re.search(r'trace:embedded-run.*?totalMs=(\d+)', l)] if m)
        if start: print('  turn start-up: %d turns, typical %.1f s, slowest %.1f s (should be under 1 s)' % (len(start), start[len(start) // 2] / 1000, start[-1] / 1000))
        keep = [l for l in lines if WANT.search(l) and not SKIP.search(l)]
        for l in keep[-40:]: print('  ' + l[:230])
        if not keep: print('  no time limits, aborts or errors logged')
    except Exception as e:
        print('  could not read the gateway log: %s' % e)
if spans:
    a, b = min(x[0] for x in spans) - 120, max(x[1] for x in spans) + 300
    gateway('while these tasks ran (%s to %s)' % (at(a), at(b)), ['--since', iso(a), '--until', iso(b)])
gateway('the last hour', ['--since', '1h'])
print('\n=== server now ===')
print('  ' + subprocess.run("uptime; free -m | sed -n 2,3p; docker stats --no-stream --format '{{.Name}} {{.MemUsage}} cpu {{.CPUPerc}} pids {{.PIDs}}' | head -4", shell=True, capture_output=True, text=True, timeout=30).stdout.strip().replace('\n', '\n  '))
try: print('  ' + subprocess.run(['docker', 'inspect', 'procurator-openclaw-gateway-1', '--format', 'gateway started {{.State.StartedAt}} · restarts {{.RestartCount}} · memory limit {{.HostConfig.Memory}} bytes'], capture_output=True, text=True, timeout=20).stdout.strip())
except Exception: pass
PY
echo; echo "Saved to $OUT"

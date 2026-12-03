"""Run this folder's test modules in parallel (web 0.47.4, Nov 21 2026).

The deploy ran the web broker's suite twice, one test after another: on the Mac, then on the droplet (1,027 tests, about
8 minutes on its 2 vCPUs). Most of that time is spent waiting (sleeps, sockets, subprocesses), so each module now runs in its
own process, several at once. The output is unittest's own: every failing test keeps its "FAIL: name (module.Class.name)"
line (the deploy reruns those alone), then one summary ("Ran N tests in S s" and OK or FAILED). Exit code 0 only when every
module passed.

    python3 testrun.py [--jobs N] [--timeout SECONDS] [module ...]

0.47.6: modules in ALONE run after the parallel batch, one at a time. test_setup drives a real browser flow against a local
server with short waits; with five other modules loading the droplet's 2 vCPUs it timed out now and then (the deploy's
rerun-alone retry passed it every time), so it now always gets the machine to itself.

0.47.6: the tests never see the box's own settings. Since 0.47.5 the droplet's /etc/procurator/instance.env holds the owner's id
and the real public address, and owner_config reads it when the environment has nothing; the tests expect their fixture
address (assistant.example.com) and failed there. Every module now runs with PROCURATOR_INSTANCE_ENV pointing at an empty file
and without the box's settings in its environment (ISOLATE).
"""
import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAN = re.compile(r'^Ran (\d+) tests? in ', re.M)
SKIPPED = re.compile(r'skipped=(\d+)')
ALONE = ('test_setup',)
ISOLATE = ('PROCURATOR_OWNER_ID', 'PROCURATOR_PUBLIC_BASE', 'PROCURATOR_PUBLIC_BASE', 'PROCURATOR_MAIL_GMAIL', 'PROCURATOR_MAIL_ICLOUD',
           'PROCURATOR_VOICE_LINE', 'PROCURATOR_OWNER_FILE')


def test_env():
    env = {k: v for k, v in os.environ.items() if k not in ISOLATE}
    env['PROCURATOR_INSTANCE_ENV'] = os.devnull
    return env


def run(module, deadline):
    left = max(10, int(deadline - time.time()))
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, '-m', 'unittest', '-q', module], cwd=str(HERE), capture_output=True, text=True, timeout=left,
                           env=test_env())
        out, code = (p.stderr or '') + (p.stdout or ''), p.returncode
    except subprocess.TimeoutExpired as e:
        out, code = ((e.stderr or b'').decode(errors='replace') if isinstance(e.stderr, bytes) else (e.stderr or '')) + '\nTIMEOUT: %s did not finish in time\n' % module, 124
    m = RAN.search(out)
    s = SKIPPED.search(out[-300:])
    return {'module': module, 'code': code, 'out': out, 'tests': int(m.group(1)) if m else 0,
            'skipped': int(s.group(1)) if s else 0, 'seconds': time.time() - t0}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=0, help='processes at once (default: 2 per CPU, at most 6)')
    ap.add_argument('--timeout', type=int, default=900)
    ap.add_argument('modules', nargs='*')
    a = ap.parse_args(argv)
    mods = a.modules or sorted(p.stem for p in HERE.glob('test_*.py'))
    jobs = a.jobs or max(2, min(6, 2 * (os.cpu_count() or 1)))
    t0 = time.time()
    deadline = t0 + a.timeout
    # Slowest modules first, from the last run's timings when there are any, so the tail is short.
    import tempfile
    timing = Path(tempfile.gettempdir()) / 'procurator-testrun-times'
    try:
        known = dict(line.split()[:2] for line in timing.read_text().splitlines() if line.strip())
        mods.sort(key=lambda m: -float(known.get(m, 0)))
    except Exception:
        pass
    alone = [m for m in mods if m in ALONE]
    together = [m for m in mods if m not in ALONE]
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        results = list(ex.map(lambda m: run(m, deadline), together))
    results += [run(m, deadline) for m in alone]
    try:
        timing.write_text(''.join('%s %.1f\n' % (r['module'], r['seconds']) for r in results))
    except Exception:
        pass
    bad = [r for r in results if r['code'] != 0]
    for r in bad:
        sys.stderr.write(r['out'].rstrip() + '\n')
    total = sum(r['tests'] for r in results)
    skipped = sum(r['skipped'] for r in results)
    sys.stderr.write('-' * 70 + '\nRan %d tests in %.3fs (%d modules, %d at once)\n\n' % (total, time.time() - t0, len(results), jobs))
    if bad:
        sys.stderr.write('FAILED (%d module(s): %s)\n' % (len(bad), ', '.join(r['module'] for r in bad)))
        return 124 if any(r['code'] == 124 for r in bad) and time.time() >= deadline else 1
    sys.stderr.write('OK' + (' (skipped=%d)' % skipped if skipped else '') + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())

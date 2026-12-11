#!/usr/bin/env python3
"""PROCURATOR machine-level test battery (0.38.6; claude/PROCURATOR_MACHINE_TEST_BATTERY_BUILD_PLAN_2026-11-18.md).

Runs on the Mac or the PC. Proves the system is CORRECT, without a droplet, an account, a credential or any
third party. What only a person can prove - that a card is usable, that an answer is good - belongs in the
human workflows, not here.

  bash bin/test-machine.sh                 every phase that can run here
  bash bin/test-machine.sh --phase 1       one phase
  bash bin/test-machine.sh --case P1-03    one case
  bash bin/test-machine.sh --list          what exists and what it needs
  bash bin/test-machine.sh --json out.json the full result as JSON

The five rules the plan fixes, enforced here rather than remembered:
 1. never a production socket: PROCURATOR_RUN and PROCURATOR_STATE are pointed at a temp directory for every phase,
    so a phase cannot reach /run/procurator-web even by mistake;
 2. no real data in the repo: fixtures are synthetic (phase 4 checks this);
 3. no credentials: PROCURATOR_NO_KEYS=1 is set for every phase;
 4. no external effect: no phase here may open a socket to a third party;
 5. SKIP is not PASS: skips are counted separately and --strict makes an unexpected one fail.
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'tests'))

from testlib import Battery, Fail, Warn, Skip, expect        # noqa: E402

VERSION = '0.57.3'

# phase number -> (module, title, what it needs). A phase is a module in tests/ exposing register(battery, ctx).
PHASES = {
    1: ('phase1_contract', 'Static and contract checks', 'nothing'),
    2: ('phase2_units', 'Every unit suite in the repository', 'node; playwright-core for the driver tests'),
    4: ('phase4_lab', 'The browsing lab: the driver on the lab pages, against the baseline', 'node, playwright-core and Chrome'),
    6: ('phase6_engine', 'The work engine: tasks, the browser lock, packets in one pool', 'node and python3'),
    7: ('phase7_live', 'Live read-only browsing on public sites (no model, no account)', 'node, playwright-core, Chrome and the internet'),
}
# 0.55.0: the browser battery (bin/browser-battery.sh) is phases 1, 2, 4 and 7.
PRESETS = {'browser': [1, 2, 4, 7]}
PLANNED = {
    0: 'Harness and the feature ledger (this file; ledger still to come)',
    3: 'Refusal battery (ephemeral broker)',
    5: 'Broker integration against mocks',
    8: 'Resilience and cross-machine (needs both machines)',
    9: 'Wire the battery into deploy',
}


def isolate():
    """Rules 1 and 3: every phase runs with its own state and run directories and no keys."""
    tmp = tempfile.mkdtemp(prefix='procurator-battery-')
    os.environ['PROCURATOR_STATE'] = str(Path(tmp) / 'state')
    os.environ['PROCURATOR_RUN'] = str(Path(tmp) / 'run')
    os.environ['PROCURATOR_NO_KEYS'] = '1'
    for d in ('state', 'run'):
        (Path(tmp) / d).mkdir(parents=True, exist_ok=True)
    return tmp


def main(argv=None):
    ap = argparse.ArgumentParser(prog='test-machine')
    ap.add_argument('--phase', type=int, action='append', help='run one phase (repeatable); default: all that can run here')
    ap.add_argument('--case', action='append', help='run one case id, e.g. P1-03 (repeatable)')
    ap.add_argument('--json', metavar='FILE', help='write the full result as JSON')
    ap.add_argument('--list', action='store_true', help='list the phases and exit')
    ap.add_argument('--flake', action='store_true', help='run each suite twice and fail any whose result differs')
    ap.add_argument('--strict', action='store_true', help='an unexpected SKIP fails the run')
    ap.add_argument('--preset', choices=sorted(PRESETS), help='a named set of phases: browser = 1, 2, 4 and 7')
    args = ap.parse_args(argv)

    if args.list:
        print('PROCURATOR machine battery %s\n' % VERSION)
        for n in sorted(set(PHASES) | set(PLANNED)):
            if n in PHASES:
                mod, title, needs = PHASES[n]
                print('  P%-2d ready    %-46s needs: %s' % (n, title, needs))
            else:
                print('  P%-2d planned  %s' % (n, PLANNED[n]))
        print('\nThe build plan is claude/PROCURATOR_MACHINE_TEST_BATTERY_BUILD_PLAN_2026-11-18.md.')
        return 0

    from_cases = {int(c[1:].split('-')[0]) for c in (args.case or []) if c[:1].upper() == 'P' and c[1:].split('-')[0].isdigit()}
    wanted = sorted(set(args.phase or []) | set(PRESETS.get(args.preset, [])) | from_cases) or sorted(n for n in PHASES if n not in (4, 7))
    unknown = [n for n in wanted if n not in PHASES]
    if unknown:
        print('Not built yet: ' + ', '.join('P%d (%s)' % (n, PLANNED.get(n, '?')) for n in unknown))
        print('Built and runnable: ' + ', '.join('P%d' % n for n in sorted(PHASES)) + '.  bash bin/test-machine.sh --list')
        wanted = [n for n in wanted if n in PHASES]
        if not wanted:
            return 2

    tmp = isolate()
    b = Battery(version=VERSION, mode='machine')
    print('PROCURATOR machine battery · %s · phases %s · %s'
          % (VERSION, ','.join('P%d' % n for n in wanted), __import__('time').strftime('%Y-%m-%d %H:%M %Z')))
    print('(isolated: PROCURATOR_STATE and PROCURATOR_RUN under %s; PROCURATOR_NO_KEYS=1)\n' % tmp, flush=True)

    ctx = {'root': ROOT, 'tmp': Path(tmp), 'only': set(args.case or []), 'Fail': Fail, 'Warn': Warn,
           'Skip': Skip, 'expect': expect, 'flake': args.flake}
    for n in wanted:
        mod_name, title, _ = PHASES[n]
        print('P%d. %s' % (n, title), flush=True)
        __import__(mod_name).register(b, ctx)
        print('')

    if args.case and not b.results:
        print('No case matched %s (case ids look like P4-12).' % ', '.join(args.case))
        return 2
    code = b.summarize({'phases': wanted})
    if args.strict and b.counts()['SKIP']:
        print('STRICT: %d skipped; a skip is not a pass.' % b.counts()['SKIP'])
        code = code or 1
    if args.json:
        Path(args.json).write_text(json.dumps({'version': VERSION, 'phases': wanted,
                                               'counts': b.counts(), 'results': b.results}, indent=1) + '\n')
        print('JSON: ' + args.json)
    return code


if __name__ == '__main__':
    sys.exit(main())

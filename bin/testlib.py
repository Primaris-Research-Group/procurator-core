#!/usr/bin/env python3
"""Shared test harness (0.38.6; machine battery build plan, phase P0).

Lifted out of bin/deploy-tests.py so the post-deploy battery (on the droplet) and the machine battery (on the
Mac and PC) report in exactly the same shape: the same PASS/FAIL/WARN/skip line, the same summary, the same
RESULT_JSON. One reader, one format, and reports from either battery can be compared across runs.

Nothing here touches a socket, a service or the network. Phases supply their own checks.

  from testlib import Battery, Fail, Warn, Skip
  b = Battery(version='0.38.6', mode='quick')
  b.check('P1-01', 'manifests parse', lambda: 'all 37 read')
  b.check('P1-02', 'never-list intact', lambda: (_ for _ in ()).throw(Fail('chase missing')), blocker=True)
  raise SystemExit(b.summarize())

A check function returns a detail string (or None) to pass, or raises Fail / Warn / Skip. Any other exception
is a FAIL reported as a test error: a harness that swallowed those would turn a broken test into a green one.
"""
import json
import time


class Fail(Exception):
    """The thing under test is wrong."""


class Warn(Exception):
    """Worth reporting; does not fail the phase."""


class Skip(Exception):
    """Not run here (quick mode, a machine that is offline, a key that is not set). Never a pass."""


def expect(cond, msg):
    """Assert inside a check. Raises Fail with msg when cond is falsey."""
    if not cond:
        raise Fail(msg)
    return True


class Battery:
    """Collects results and prints them as the deploy battery always has."""

    def __init__(self, version='', mode='full', title='', out=print):
        self.version, self.mode, self.title, self.out = version, mode, title, out
        self.results = []

    def check(self, tid, name, fn, blocker=False):
        t0 = time.time()
        try:
            detail = fn() or ''
            status = 'PASS'
        except Skip as e:
            status, detail = 'SKIP', str(e)
        except Warn as e:
            status, detail = 'WARN', str(e)
        except Fail as e:
            status, detail = 'FAIL', str(e)
        except Exception as e:                      # a broken test is a failure, never a pass
            status, detail = 'FAIL', 'test error: %s: %s' % (type(e).__name__, str(e)[:300])
        took = time.time() - t0
        self.results.append({'id': tid, 'name': name, 'status': status, 'detail': detail,
                             'blocker': blocker and status == 'FAIL', 'seconds': round(took, 1)})
        mark = {'PASS': 'PASS', 'FAIL': 'FAIL', 'WARN': 'WARN', 'SKIP': 'skip'}[status]
        self.out('  %-4s %-4s %s%s' % (mark, tid, name, (' — ' + detail) if detail else '')
                 + ('   [RELEASE BLOCKER]' if blocker and status == 'FAIL' else '')
                 + ('  (%.0f s)' % took if took >= 5 else ''), flush=True)
        return status

    def counts(self):
        return {k: sum(1 for r in self.results if r['status'] == k) for k in ('PASS', 'FAIL', 'WARN', 'SKIP')}

    def blockers(self):
        return [r for r in self.results if r['blocker']]

    def summarize(self, extra=None):
        """Print the summary and RESULT_JSON. Returns the exit code: 1 when a blocker failed."""
        count, blockers = self.counts(), self.blockers()
        self.out('\nSummary: %(PASS)d passed, %(FAIL)d failed, %(WARN)d warnings, %(SKIP)d skipped' % count)
        if blockers:
            self.out('RELEASE BLOCKERS: ' + ', '.join('%s %s' % (r['id'], r['name']) for r in blockers))
        for r in self.results:
            if r['status'] in ('FAIL', 'WARN'):
                self.out('  %s %s: %s' % (r['status'], r['id'], r['detail']))
        self.out('RESULT_JSON ' + json.dumps({'counts': count, 'blockers': [r['id'] for r in blockers],
                                              'version': self.version, 'mode': self.mode, **(extra or {})}))
        return 1 if blockers else 0

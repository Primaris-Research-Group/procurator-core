"""The nine existing test files that touch what changed pass. Every test runs once, dealt out over four processes, with the temporary
databases in memory (/dev/shm) where there is one; the counts are added up, so a test that did not run is a failure."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[3] / 'integrations' / 'web'
FILES = ('test_dashboard', 'test_dashboard_0560', 'test_dashboard_0561', 'test_dashboard_google_0591', 'test_page_i18n', 'test_look', 'test_setup',
         'test_connectors', 'test_broker')
SHARDS = 4


def tests(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from tests(t)
        else:
            yield t


def shard(n):
    sys.path.insert(0, str(WEB))
    every = list(tests(unittest.defaultTestLoader.loadTestsFromNames(FILES)))
    r = unittest.TextTestRunner(verbosity=0).run(unittest.TestSuite(every[n::SHARDS]))
    print('COUNT %d %d' % (r.testsRun, len(every)), flush=True)
    sys.stdout.flush()
    os._exit(0 if r.wasSuccessful() else 1)          # the tests leave server threads behind


def main():
    shm = '/dev/shm' if os.access('/dev/shm', os.W_OK) else None
    with tempfile.TemporaryDirectory(dir=shm) as d:
        env = {**os.environ, 'PROCURATOR_NO_KEYS': '1', 'TMPDIR': d}
        logs = [open(Path(d) / ('shard-%d.log' % n), 'w+') for n in range(SHARDS)]
        runs = [subprocess.Popen([sys.executable, '-W', 'ignore', __file__, str(n)], cwd=WEB, env=env, stdout=log, stderr=log) for n, log in enumerate(logs)]
        bad = [n for n, p in enumerate(runs) if p.wait() != 0]
        lines = []
        for log in logs:
            log.seek(0)
            lines += log.read().splitlines()
            log.close()
    counts = [tuple(map(int, x.split()[1:])) for x in lines if x.startswith('COUNT ')]
    ran, total = sum(c[0] for c in counts), max([c[1] for c in counts] or [0])
    if bad or len(counts) != SHARDS or ran != total or total < 100:
        why = [x for x in lines if x.startswith(('FAIL:', 'ERROR:')) or 'Error: ' in x[:60]][:6]
        print('FAIL: %d of %d tests ran, %d of %d processes failed: %s' % (ran, total, len(bad), SHARDS, ' | '.join(why)))
        return 1
    print('OK: the nine dashboard, page, setup, connector and broker test files pass (%d tests)' % ran)
    return 0


if __name__ == '__main__':
    if len(sys.argv) > 1:
        shard(int(sys.argv[1]))
    sys.exit(main())

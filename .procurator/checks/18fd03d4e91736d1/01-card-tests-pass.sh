#!/usr/bin/env bash
# The whole of test_connector_slack_page.py passes with every connection outside this machine refused and nothing skipped;
# connect, test, replace and disconnect are one of its tests.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
[ -w /dev/shm ] && export TMPDIR=/dev/shm      # the tests' databases in memory: the same tests, sooner
out=$(PROCURATOR_NO_KEYS=1 timeout 300 python3 -W ignore - 2>&1 <<'PY'
import socket, sys, unittest
sys.path.insert(0, '.')
real = socket.socket.connect
def connect(self, address):
    if self.family != socket.AF_UNIX and address[0] not in ('127.0.0.1', '::1', 'localhost'):
        raise AssertionError('a connection left this machine: %r' % (address,))
    return real(self, address)
socket.socket.connect = connect
import test_connector_slack_page as t
assert callable(t.Connecting.test_connect_test_replace_disconnect)
r = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromModule(t))
sys.exit(0 if r.wasSuccessful() and r.testsRun >= 14 and not r.skipped else 1)
PY
) && { echo "OK: test_connector_slack_page.py passes with only local connections (connect, test, replace, disconnect)"; exit 0; }
echo "FAIL: test_connector_slack_page.py: $(printf '%s' "$out" | grep -E '^(FAIL|ERROR|[A-Za-z]*Error|Ran)' | head -5 | tr '\n' ' ')"; exit 1

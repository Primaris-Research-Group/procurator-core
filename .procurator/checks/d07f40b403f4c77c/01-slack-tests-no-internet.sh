#!/usr/bin/env bash
# The whole of test_connector_slack.py passes, with every connection outside this machine refused and nothing skipped.
cd "$(dirname "${BASH_SOURCE[0]}")/../../../integrations/web" || exit 1
out=$(PROCURATOR_NO_KEYS=1 timeout 300 python3 - 2>&1 <<'PY'
import socket, sys, unittest
sys.path.insert(0, '.')
real = socket.socket.connect
def connect(self, address):
    if self.family != socket.AF_UNIX and address[0] not in ('127.0.0.1', '::1', 'localhost'):
        raise AssertionError('a connection left this machine: %r' % (address,))
    return real(self, address)
socket.socket.connect = connect
r = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromName('test_connector_slack'))
sys.exit(0 if r.wasSuccessful() and r.testsRun >= 20 and not r.skipped else 1)
PY
) && { echo "OK: test_connector_slack.py passes with only local connections allowed"; exit 0; }
echo "FAIL: test_connector_slack.py: $(printf '%s' "$out" | grep -E '^(FAIL|ERROR|[A-Za-z]*Error|Ran)' | head -5 | tr '\n' ' ')"; exit 1

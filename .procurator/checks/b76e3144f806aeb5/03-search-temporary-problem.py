"""assistant_search_context_disabled says try later, and the search-off test still passes."""
import io
import os
import sys
import unittest
from pathlib import Path

os.environ['PROCURATOR_NO_KEYS'] = '1'
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'integrations' / 'web'))

try:
    import test_connector_slack as t
    names = ['WhenSlackSaysNo.test_search_with_a_temporary_problem_says_try_later_and_leaves_reading',
             'WhenSlackSaysNo.test_search_that_is_off_leaves_reading']
    r = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromNames(names, t))
    assert r.wasSuccessful() and r.testsRun == 2 and not r.skipped, 'a search error test does not pass'
except Exception as e:
    print('FAIL: %s' % ' '.join(str(e).split()))
    sys.exit(1)
print('OK: assistant_search_context_disabled says try later, and search being off is unchanged')

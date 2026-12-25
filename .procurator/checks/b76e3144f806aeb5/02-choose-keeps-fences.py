"""Both cases give status "choose" with fenced names, and no history is read (the tests that show it)."""
import io
import os
import sys
import unittest
from pathlib import Path

os.environ['PROCURATOR_NO_KEYS'] = '1'
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'integrations' / 'web'))

try:
    import test_connector_slack as t
    names = ['OtherPeoplesText.test_a_name_that_is_not_one_conversation_gives_the_names_to_choose_from_and_reads_nothing',
             'OtherPeoplesText.test_an_instruction_in_a_message_or_a_name_is_only_inside_a_fence']
    r = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromNames(names, t))
    assert r.wasSuccessful() and r.testsRun == 2 and not r.skipped, 'a test of status choose does not pass'
except Exception as e:
    print('FAIL: %s' % ' '.join(str(e).split()))
    sys.exit(1)
print('OK: both cases give status choose with every name fenced and read no history')

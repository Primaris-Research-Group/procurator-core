"""The fake Slack refuses limit >= 1000, and the channels, people and read tests pass against it."""
import io
import os
import sys
import unittest
from pathlib import Path

os.environ['PROCURATOR_NO_KEYS'] = '1'
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'integrations' / 'web'))

try:
    import slack_reader
    import test_connector_slack as t
    assert slack_reader.NAMES_PAGE == 999, 'NAMES_PAGE is %s' % slack_reader.NAMES_PAGE
    fake = t.FakeSlack()
    try:
        for method in ('users.list', 'conversations.list'):
            assert fake.answer(method, {'limit': '1000'}) == {'ok': False, 'error': 'invalid_limit'}, method + ' takes 1000'
            assert fake.answer(method, {'limit': '999'})['ok'] is True, method + ' refuses 999'
    finally:
        fake.close()
    names = ['Reading.test_channels_people_and_direct_messages_by_name',
             'Reading.test_a_channel_is_read_with_names_times_and_the_token_only_in_its_header',
             'Reading.test_a_large_workspace_is_read_on_from_call_to_call']
    r = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromNames(names, t))
    assert r.wasSuccessful() and r.testsRun == 3 and not r.skipped, 'the channels, people or read tests fail'
except Exception as e:
    print('FAIL: %s' % ' '.join(str(e).split()))
    sys.exit(1)
print('OK: the fake Slack refuses limit >= 1000 and the channels, people and read tests pass')

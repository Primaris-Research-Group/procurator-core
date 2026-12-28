"""0.59.8: the build relay hands a builder the reference files of a build it claimed, and nothing else.
Only files the approved plan names, only the exact bytes (size and sha256), only while the build runs, a piece at a time."""
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RELAY = os.path.join(HERE, 'build-relay.py')
ID = 'a' * 16


class RelayRefs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, 'procurator-build')
        os.makedirs(self.state)
        self.env = dict(os.environ, PROCURATOR_BUILD_DIR=self.state)
        self.relay('hello', {'repos': ['example-user/demo'], 'agents': {'claude': True}, 'references': True, 'version': '1.8.6'})

    def tearDown(self):
        self.tmp.cleanup()

    def relay(self, cmd, data=None, name='box'):
        p = subprocess.run([sys.executable, RELAY, '--builder', name] + cmd.split(), input=json.dumps(data or {}), capture_output=True, text=True, env=self.env)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def queue(self, files, build_id=ID, write=True, **plan):
        refs = [{'id': 'lib_%012x' % i, 'name': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()} for i, (name, data) in enumerate(files)]
        p = {'repo': 'example-user/demo', 'base': 'main', 'agent': 'claude', 'builder': 'any', 'title': 'Use the files', 'goal': 'Use the reference files.',
             'acceptance': [], 'paths': [], 'max_minutes': 5, **({'references': refs} if refs else {}), **plan}
        json.dump({'id': build_id, 'approved_at': int(time.time() * 1000), 'plan': p, 'hash': 'x' * 16, 'version': 1}, open(os.path.join(self.state, 'queue', build_id + '.json'), 'w'))
        if write:
            d = os.path.join(self.state, 'refs', build_id)
            os.makedirs(d, exist_ok=True)
            for i, (_, data) in enumerate(files):
                open(os.path.join(d, str(i)), 'wb').write(data)
        return build_id

    def fetch(self, n, name='box', build_id=ID):
        out, offset = b'', 0
        while offset is not None:
            r = self.relay('ref %s %d %d' % (build_id, n, offset), name=name)
            if not r.get('ok'):
                return r
            out += base64.b64decode(r['data'])
            offset = r['next']
        return out

    def test_a_claimed_build_gets_its_files_whole_in_pieces(self):
        big = os.urandom(7 * 1024 * 1024 + 123)
        self.queue([('site.zip', big), ('notes.md', b'# Notes\n')])
        self.assertEqual(self.relay('pull')['job']['plan']['references'][0]['name'], 'site.zip')
        first = self.relay('ref %s 0' % ID)
        self.assertEqual((first['name'], first['bytes'], first['offset'], first['next']), ('site.zip', len(big), 0, 3 * 1024 * 1024))
        self.assertEqual(self.fetch(0), big)
        self.assertEqual(self.fetch(1), b'# Notes\n')

    def test_only_the_builder_that_claimed_it_and_only_after_claiming(self):
        self.queue([('a.py', b'x = 1\n')])
        self.assertEqual(self.relay('ref %s 0' % ID)['error'], 'not your build')
        self.relay('hello', {'repos': ['example-user/demo'], 'agents': {'claude': True}, 'references': True}, name='other')
        self.relay('pull')
        self.assertEqual(self.relay('ref %s 0' % ID, name='other')['error'], 'not your build')
        self.assertEqual(self.fetch(0), b'x = 1\n')

    def test_a_file_that_is_not_the_approved_one_is_never_sent(self):
        self.queue([('a.py', b'x = 1\n'), ('b.py', b'y = 2\n'), ('c.py', b'z = 3\n')])
        self.relay('pull')
        d = os.path.join(self.state, 'refs', ID)
        open(os.path.join(d, '0'), 'wb').write(b'x = 9\n')                  # same size, other bytes
        open(os.path.join(d, '1'), 'wb').write(b'y = 2\n# more\n')          # other size
        os.remove(os.path.join(d, '2'))
        os.symlink(os.path.join(self.state, 'queue', ID + '.json'), os.path.join(d, '2'))   # a link is not followed
        for n in (0, 1):
            self.assertEqual(self.relay('ref %s %d' % (ID, n))['error'], 'the reference file on the server is not the one that was approved')
        self.assertIn('not on the server', self.relay('ref %s 2' % ID)['error'])
        self.assertEqual(self.relay('ref %s 3' % ID)['error'], 'that build has no such reference file')

    def test_nothing_outside_the_plan_can_be_named(self):
        self.queue([('a.py', b'x = 1\n')])
        self.relay('pull')
        for bad in ('ref %s ../queue' % ID, 'ref %s -1' % ID, 'ref %s 0 -5' % ID, 'ref %s 0 x' % ID, 'ref ../../etc 0', 'ref %s' % ID, 'ref %s 0 0 0' % ID):
            r = self.relay(bad)
            self.assertFalse(r.get('ok'), bad)
            self.assertNotIn('data', r)
        self.assertEqual(self.relay('ref %s 0 7' % ID)['error'], 'offset is past the end of the file')
        self.assertEqual(self.relay('ref %s 0 6' % ID)['data'], '')

    def test_a_plan_with_a_malformed_list_serves_nothing(self):
        for i, refs in enumerate(([{'name': '../x', 'bytes': 6, 'sha256': 'a' * 64}], [{'name': 'a.py', 'bytes': 0, 'sha256': 'a' * 64}], [{'name': 'a.py', 'bytes': 6, 'sha256': 'short'}],
                                  [{'name': 'a.py', 'bytes': 30 * 1024 * 1024, 'sha256': 'a' * 64}], [{'name': 'f%d' % k, 'bytes': 1, 'sha256': 'a' * 64} for k in range(11)], 'a.py')):
            bid = '%016x' % (i + 1)
            self.queue([], build_id=bid, references=refs)
            os.makedirs(os.path.join(self.state, 'refs', bid), exist_ok=True)
            open(os.path.join(self.state, 'refs', bid, '0'), 'wb').write(b'x = 1\n')
            self.assertEqual(self.relay('pull')['job']['id'], bid)
            self.assertEqual(self.relay('ref %s 0' % bid)['error'], 'that build has no such reference file', refs)
            self.relay('report ' + bid, {'status': 'failed', 'message': 'test'})

    def test_no_files_after_the_build_ended_or_was_cancelled(self):
        self.queue([('a.py', b'x = 1\n')])
        self.relay('pull')
        self.assertEqual(self.fetch(0), b'x = 1\n')
        open(os.path.join(self.state, 'cancel', ID), 'w').close()
        self.assertEqual(self.relay('ref %s 0' % ID)['error'], 'that build was cancelled')
        os.remove(os.path.join(self.state, 'cancel', ID))
        self.relay('report ' + ID, {'status': 'failed', 'message': 'stopped'})
        self.assertEqual(self.relay('ref %s 0' % ID)['error'], 'that build has ended')

    def test_a_build_with_reference_files_waits_for_a_builder_that_fetches_them(self):
        self.relay('hello', {'repos': ['example-user/demo'], 'agents': {'claude': True}, 'version': '1.8.5'}, name='old')
        self.queue([('a.py', b'x = 1\n')])
        self.assertIsNone(self.relay('pull', name='old')['job'])
        self.queue([], build_id='b' * 16)
        self.assertEqual(self.relay('pull', name='old')['job']['id'], 'b' * 16, 'a build without reference files still goes to any builder')
        self.assertEqual(self.relay('pull')['job']['id'], ID)
        self.assertTrue(json.load(open(os.path.join(self.state, 'builders', 'box.json')))['references'])
        self.assertFalse(json.load(open(os.path.join(self.state, 'builders', 'old.json')))['references'])

    def test_a_builder_says_what_it_can_do_and_a_plan_that_needs_it_waits_for_it(self):
        self.relay('hello', {'repos': ['example-user/demo'], 'agents': {'claude': True}, 'version': '1.8.5'}, name='old')
        self.relay('hello', {'repos': ['example-user/demo'], 'agents': {'claude': True}, 'features': {'references': ''}}, name='plain')
        self.relay('hello', {'repos': ['example-user/demo'], 'agents': {'claude': True},
                             'features': {'browser': 'Chrome 151\n\x07 · Playwright 1.64.1', 'Bad Name': 'x', '../up': 'y', 'odd': 5, 'long': 'z' * 200}}, name='box')
        kept = lambda n: json.load(open(os.path.join(self.state, 'builders', n + '.json')))['features']
        self.assertIsNone(kept('old'), 'an older builder did not say')
        self.assertEqual(kept('plain'), {'references': ''})
        self.assertEqual(kept('box'), {'browser': 'Chrome 151   · Playwright 1.64.1', 'odd': '', 'long': 'z' * 80})
        self.queue([], needs=['browser'])
        self.assertIsNone(self.relay('pull', name='old')['job'])
        self.assertIsNone(self.relay('pull', name='plain')['job'])
        self.assertEqual(self.relay('pull')['job']['id'], ID)
        self.relay('report ' + ID, {'status': 'failed', 'message': 'test'})
        for k, needs in enumerate(('browser', ['browser', 'moon'], [['browser']])):
            bid = '%016x' % (k + 1)
            self.queue([], build_id=bid, needs=needs)
            self.assertIsNone(self.relay('pull')['job'], needs)
            os.remove(os.path.join(self.state, 'queue', bid + '.json'))

    def test_a_browser_key_cannot_use_ref(self):
        self.queue([('a.py', b'x = 1\n')])
        self.relay('pull')
        p = subprocess.run([sys.executable, RELAY, '--browser', 'box', 'ref', ID, '0'], input='{}', capture_output=True, text=True, env=dict(self.env, PROCURATOR_LANES_DIR=os.path.join(self.tmp.name, 'lanes')))
        self.assertFalse(json.loads(p.stdout.strip().splitlines()[-1]).get('ok'))


if __name__ == '__main__':
    unittest.main()

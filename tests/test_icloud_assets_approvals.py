"""iCloud assets, the owner's decision (o8): one review, one approval, at most one effect, and what is said when nobody saw its end.

Core's own code runs here, down to the computers' stand-ins of the earlier parts (made-up notes, reminders and files). Unit tests: no Mac, no
Windows, no iCloud, no Telegram."""
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_icloud_assets_imports as shelf  # noqa: E402
import test_icloud_assets_notes as notes  # noqa: E402
import test_icloud_assets_reminders as rem  # noqa: E402

import copy_buttons  # noqa: E402
import i18n  # noqa: E402
import library  # noqa: E402
from icloud_assets import Approvals, apply_once, approvals as G, once  # noqa: E402

LINE = re.compile(r'^/icloudapprove (\S+) (\S+)$', re.M)
CANARY = 'PRIVATE-CANARY'


def intent(**more):
    return {'request': 'req-%s' % os.urandom(6).hex(), 'owner': 'o', 'machine': 'm', 'account': 'a', 'op': 'notes.append', 'folder': 'f', 'id': 'n1', 'rev': '1', 'expires': 2000, **more}


yes = lambda *a: True


class Once(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.db, self.ran = Path(td.name) / 'ops.sqlite', []

    def do(self, a):
        self.ran.append(a)
        return 'local_verified'

    def test_the_decision_is_asked_about_the_very_bytes_that_run(self):
        a, asked = intent(text='ñ 🛒'), []
        self.assertEqual(apply_once(self.db, a, 1000, lambda r, h: asked.append((r, h)) or True, self.do), 'sync_pending')
        self.assertEqual((asked, self.ran), ([(a['request'], once.digest(a))], [a]))

    def test_only_true_is_a_yes_and_a_digest_is_not(self):
        def broken(*a): raise RuntimeError
        for answer in (lambda *a: 1, lambda *a: 'yes', lambda r, h: h, lambda *a: None, broken):
            self.assertEqual(apply_once(self.db, intent(), 1000, answer, self.do), 'denied')
        self.assertEqual(self.ran, [])

    def test_what_is_not_an_intent_is_denied(self):
        for a in (None, [], 'x', intent(request='short'), intent(request='a/../../b'), intent(request=7), intent(expires='2000'), intent(expires=True), intent(expires=2000.5),
                  intent(x=float('nan')), intent(x=b'x'), intent(x='\ud800'), {'request': 'req-000000'}):
            self.assertEqual(apply_once(self.db, a, 1000, yes, self.do), 'denied', a)
        for now in (None, True, float('nan'), float('inf'), '1'):
            self.assertEqual(apply_once(self.db, intent(), now, yes, self.do), 'denied', now)
        self.assertEqual(apply_once(self.db, intent(), 2000, yes, self.do), 'denied', 'at its expiry it is over')
        self.assertEqual(self.ran, [])

    def test_an_end_is_kept_and_only_three_words_are_ends(self):
        for said, state in (('local_verified', 'sync_pending'), ('kept', 'kept'), ('not_applied', 'not_applied'), ('verified', 'unknown'), (True, 'unknown'), (None, 'unknown'), ([], 'unknown')):
            a = intent(id=str(said))
            self.assertEqual(apply_once(self.db, a, 1000, yes, lambda _: said), state)
            self.assertEqual(apply_once(self.db, a, 5000, yes, self.do), state, 'a replay, also after the expiry, tells the end again')
        self.assertEqual(self.ran, [])

    def test_a_new_id_or_new_words_do_not_get_around_an_unknown_end(self):
        def lost(a): raise TimeoutError(CANARY)
        first, new = intent(), dict(op='notes.create', id='')
        self.assertEqual(apply_once(self.db, first, 1000, yes, lost), 'unknown')
        self.assertEqual(apply_once(self.db, intent(rev='2', text='other', op='notes.other'), 1001, yes, self.do), 'held')
        self.assertEqual(apply_once(self.db, intent(id='n2'), 1001, yes, self.do), 'sync_pending', 'another note is another matter')
        self.assertEqual(apply_once(self.db, intent(**new), 1002, yes, lost), 'unknown')
        self.assertEqual(apply_once(self.db, intent(**new, title='other'), 1003, yes, self.do), 'held')
        self.assertEqual(apply_once(self.db, intent(**new, folder='g'), 1003, yes, self.do), 'sync_pending')
        self.assertTrue(once.settle(self.db, first['request'], 'not_applied'))
        self.assertFalse(once.settle(self.db, first['request'], 'sync_pending'), 'a known end stays')
        self.assertEqual(apply_once(self.db, first, 1004, yes, self.do), 'not_applied', 'settled is not permission to run it')
        self.assertEqual(apply_once(self.db, intent(rev='2'), 1005, yes, self.do), 'sync_pending')
        self.assertEqual(len(self.ran), 3)

    def test_two_requests_at_once_on_one_item_are_one_effect(self):
        go, in_it = threading.Event(), threading.Event()

        def slow(a):
            in_it.set(); go.wait(5)
            return self.do(a)
        a = intent()
        with ThreadPoolExecutor(2) as pool:
            f = pool.submit(apply_once, self.db, a, 1000, yes, slow)
            in_it.wait(5)
            self.assertEqual(apply_once(self.db, a, 1000, yes, self.do), 'busy')
            self.assertEqual(apply_once(self.db, intent(), 1000, yes, self.do), 'held')
            self.assertFalse(once.settle(self.db, a['request'], 'not_applied'), 'not while it runs')
            go.set()
            self.assertEqual(f.result(), 'sync_pending')
        self.assertEqual(self.ran, [a])

    def test_several_processes_run_it_once(self):
        code = ('import sys,json,time\nfrom icloud_assets import apply_once\nopen(sys.argv[3],"a").close()\n'
                'def do(a):\n    open(sys.argv[3],"a").write("x"); time.sleep(.2); return "kept"\n'
                'print(apply_once(sys.argv[1],json.loads(sys.argv[2]),1000,lambda *a:True,do))')
        out, a = self.db.with_name('effects'), json.dumps(intent())
        ps = [subprocess.Popen([sys.executable, '-B', '-c', code, str(self.db), a, str(out)], cwd=notes.WEB, stdout=subprocess.PIPE, text=True) for _ in range(4)]
        said = [p.communicate(timeout=30)[0].strip() for p in ps]
        self.assertEqual(out.read_text(), 'x')
        self.assertIn('kept', said)
        self.assertLessEqual(set(said), {'kept', 'unknown'})

    def test_no_effect_without_a_journal_and_no_claim_when_it_breaks_later(self):
        self.assertEqual(apply_once(self.db.parent / 'no' / 'where', intent(), 1000, yes, self.do), 'failed')
        self.db.write_bytes(b'not a database' * 100)
        self.assertEqual(apply_once(self.db, intent(), 1000, yes, self.do), 'failed')
        self.assertEqual(self.ran, [])
        self.db.unlink()
        a = intent()

        def breaks(_):
            with sqlite3.connect(self.db) as c:
                c.execute('ALTER TABLE operations RENAME COLUMN state TO other')
            return 'local_verified'
        self.assertEqual(apply_once(self.db, a, 1000, yes, breaks), 'unknown')
        with sqlite3.connect(self.db) as c:
            c.execute('ALTER TABLE operations RENAME COLUMN other TO state')
        self.assertEqual(apply_once(self.db, a, 1000, yes, self.do), 'unknown')

    def test_the_journal_is_private_and_is_never_a_link(self):
        self.db.touch(0o644)
        old = os.umask(0); self.addCleanup(os.umask, old)
        apply_once(self.db, intent(), 1000, yes, self.do)
        self.assertEqual(stat.S_IMODE(os.stat(self.db).st_mode), 0o600)
        link = self.db.with_name('link'); link.symlink_to(self.db)
        self.assertEqual(apply_once(link, intent(), 1000, yes, self.do), 'failed')


class Desk:
    """What the owner sees and sends."""

    def desk(self, **kw):
        self.t, self.cards, self.me, self.tongue = getattr(self, 't', time.time()), [], 'owner', 'en'
        self.gate = Approvals(self.dir, kw.get('lib'), kw.get('staging'), kw.get('windows'), kw.get('notes'), kw.get('reminders'), say=self.cards.append,
                              owner=lambda: self.me, now=lambda: self.t, lang=lambda: self.tongue)
        self.kw = kw

    def restart(self):
        """The same files, a new process: what was in memory is gone."""
        self.desk(**self.kw)

    def line(self):
        return LINE.search(self.cards[-1]).groups()

    def approve(self):
        return self.gate.approve(*self.line())

    def later(self):
        self.t += G.SETTLE_S + 1

    def on_disk(self):
        return b''.join(f.read_bytes() for f in (self.dir / 'icloud-assets').glob('approvals*'))


class Notes(Desk, notes.Way):
    def setUp(self):
        super().setUp()
        self.pin()
        self.desk(notes=self.source)
        self.note = self.find('stay')

    def ask(self, text='\n' + CANARY, **more):
        return self.gate.propose_write('mac', {'op': 'notes.append', 'id': self.note['id'], 'rev': self.note['rev'], 'folder': self.note['folder'], 'text': text, **more})

    def create(self, title='Plan', text='Line'):
        return self.gate.propose_write('mac', {'op': 'notes.create', 'folder': self.note['folder'], 'title': title, 'text': text})

    def test_one_review_one_line_one_write(self):
        r = self.ask()
        self.assertEqual((r['status'], r['done'], len(self.cards), self.writes()), ('waiting', False, 1, []))
        rid, code = self.line()
        self.assertEqual(r['id'], rid)
        self.assertNotIn(code, json.dumps(r), 'whoever asks never gets the line')
        for part in ('Home', 'Trip', '│ ' + CANARY, 'mac'):
            self.assertIn(part, self.cards[0])
        self.assertEqual([k for k, _ in copy_buttons.command_lines(self.cards[0])], ['approve', 'cancel'])
        done = self.approve()
        self.assertEqual((done['status'], done['local_verified'], done['icloud'], done['item']), ('sync_pending', True, 'sync_pending', self.note['id']))
        self.assertIn('not known', done['say']['en'])
        again = self.approve()
        self.assertEqual((again['status'], again['replayed'], self.writes()), ('sync_pending', True, ['SET N1']))
        self.assertEqual(self.gate.cancel(rid)['status'], 'sync_pending', 'too late to cancel, and it says so')

    def test_the_decision_binds_everything(self):
        self.ask()
        a = self.gate.live[self.line()[0]][0]
        b = self.source.pinned('mac')['bind']
        self.assertEqual({k: a[k] for k in ('owner', 'machine', 'user', 'account', 'epoch', 'model', 'op', 'folder', 'id', 'rev', 'payload')},
                         {'owner': 'owner', 'machine': 'mac', 'user': b['user'], 'account': b['account'], 'epoch': 5, 'model': notes.MODEL, 'op': 'notes.append', 'folder': self.note['folder'],
                          'id': self.note['id'], 'rev': self.note['rev'], 'payload': {'text': '\n' + CANARY}})
        self.assertEqual(a['expires'] - a['at'], G.TTL)
        a['payload']['text'] = '\nother'
        self.assertEqual((self.approve()['status'], self.writes()), ('denied', []), 'the content is hashed again when the line comes')

    def test_a_wrong_line_does_nothing_and_spends_nothing(self):
        self.ask()
        rid, code = self.line()
        for line in ((rid, code[:-1] + ('0' if code[-1] != '0' else '1')), (rid, code[:8]), (rid, ''), (rid, None), ('x' * 24, code), (None, code), ({}, code), ('../' + rid, code)):
            self.assertEqual(self.gate.approve(*line)['status'], 'denied', line)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.approve()['status'], 'sync_pending')

    def test_the_same_line_many_times_at_once(self):
        self.ask()
        with ThreadPoolExecutor(6) as pool:
            out = [r['status'] for r in pool.map(lambda _: self.approve(), range(6))]
        self.assertEqual((self.writes(), out.count('sync_pending') >= 1, set(out) <= {'sync_pending', 'busy'}), (['SET N1'], True, True), out)

    def test_declined_and_expired_reviews_stay_over(self):
        self.ask()
        self.assertEqual(self.gate.cancel(self.line()[0])['status'], 'declined')
        self.assertEqual((self.approve()['status'], self.gate.check(self.line()[0])['status']), ('declined', 'declined'))
        self.ask()
        self.t += G.TTL
        self.assertEqual((self.approve()['status'], self.approve()['status']), ('expired', 'expired'))
        self.assertEqual(self.writes(), [])

    def test_a_review_that_runs_out_while_the_mac_is_asked_is_not_carried_out(self):
        self.ask()
        real = self.source._allowed

        def slow(*a):
            self.t += G.TTL
            return real(*a)
        with mock.patch.object(self.source, '_allowed', slow):
            r = self.approve()
        self.assertEqual((r['status'], r['why'], self.writes()), ('not_applied', 'denied', []))

    def test_a_new_version_needs_a_new_decision(self):
        self.ask()
        self.change(0, html=notes.html('Trip', 'edited'))
        r = self.approve()
        self.assertEqual((r['status'], r['why'], r['local_verified'], self.writes()), ('not_applied', 'stale', False, []))
        self.assertEqual(self.approve()['status'], 'not_applied', 'the line is spent')
        self.assertEqual((self.ask()['status'], len(self.cards)), ('stale', 1), 'nothing to ask the owner about')

    def test_consent_that_changed_after_the_review(self):
        def unpinned(): self.source.unpin('mac')
        def other_owner(): self.me = 'someone'
        def other_model(): self.model = 'vendor/other-model'
        def off(): self.companion.save({**self.pairing, 'enabled': False})
        def again():                                         # enrolled again: the same Mac under a new grant
            self.companion.save({**self.pairing, 'epoch': 6}); self.pin()
        for change in (unpinned, other_owner, other_model, off, again):
            self.me, self.model = 'owner', notes.MODEL
            self.companion.save(self.pairing); self.pin()
            self.assertEqual(self.ask('\n' + change.__name__)['status'], 'waiting')
            change()
            r = self.approve()
            self.assertEqual((r['status'], self.writes()), ('not_applied', []), change.__name__)

    def test_revoked_between_the_decision_and_the_write(self):
        self.ask()
        real = self.gate._stands

        def then_revoked(a):
            ok = real(a)
            self.source.unpin('mac')
            return ok
        with mock.patch.object(self.gate, '_stands', then_revoked):
            r = self.approve()
        self.assertEqual((r['status'], r['why'], self.writes()), ('not_applied', 'mismatch', []))

    def test_one_open_review_for_one_note(self):
        first = self.ask()
        again = self.ask()
        self.assertEqual((again['id'], again['already_sent'], len(self.cards)), (first['id'], True, 1))
        old = self.line()
        self.assertNotIn('replaced', first)
        new = self.ask('\nother')
        self.assertEqual((new['status'], new['replaced'], len(self.cards)), ('waiting', first['id'], 2), 'whoever asked is told')
        self.assertIn('replaces the earlier review ' + first['id'], self.cards[1], 'and so is the owner')
        self.assertEqual(self.gate.approve(*old)['status'], 'superseded')
        self.assertEqual((self.approve()['status'], self.writes()), ('sync_pending', ['SET N1']))

    def test_a_lost_answer_is_unknown_holds_the_note_and_is_read_again(self):
        self.ask()
        self.drop = 'notes.append'
        rid, r = self.line()[0], self.approve()
        self.assertEqual((r['status'], r['local_verified'], self.writes()), ('unknown', False, ['SET N1']))
        self.assertNotIn('icloud', r)
        self.assertEqual(self.approve()['status'], 'unknown')
        self.note = self.find('stay')
        held = self.ask('\nin other words')
        self.assertEqual((held['status'], held['id'], len(self.cards)), ('held', rid, 1))
        self.assertGreater(self.gate.check(rid)['wait'], 0)
        self.assertGreater(self.gate.check(rid, 'not_done')['wait'], 0, 'it may still be on its way')
        self.later()
        self.assertEqual(self.gate.check(rid)['status'], 'sync_pending')
        self.assertEqual((self.ask('\nin other words')['status'], self.writes()), ('waiting', ['SET N1']))

    def test_a_process_that_died_in_the_middle(self):
        for landed, end in ((False, 'not_applied'), (True, 'sync_pending')):
            self.note = self.find('stay')
            self.ask('\nround %s' % landed)
            rid, real = self.line()[0], self.source._write

            def die(*a):
                if landed:
                    real(*a)
                raise SystemExit
            with mock.patch.object(self.source, '_write', die):
                self.assertRaises(SystemExit, self.approve)
            self.restart()
            self.assertEqual(self.gate.check(rid)['status'], 'unknown')
            self.note = self.find('stay')
            self.assertEqual(self.ask('\nagain')['status'], 'held')
            self.later()
            self.assertEqual(self.gate.check(rid)['status'], end)
        self.assertEqual(self.writes(), ['SET N1'])

    def test_a_note_changed_by_someone_else_settles_nothing(self):
        self.ask()
        with mock.patch.object(self.source, '_write', side_effect=OSError):
            self.assertEqual(self.approve()['status'], 'unknown')
        self.change(0, html=notes.html('Trip', 'edited by hand'))
        self.later()
        rid = self.line()[0]
        self.assertEqual(self.gate.check(rid)['status'], 'unknown')
        self.assertEqual(self.gate.check(rid, 'yes')['status'], 'denied')
        r = self.gate.check(rid, 'not_done')
        self.assertEqual((r['status'], r['local_verified']), ('owner_not_done', False))
        self.assertEqual(self.gate.check(rid, 'done')['status'], 'owner_not_done', 'said once')

    def test_only_the_owner_can_tell_what_became_of_a_new_note(self):
        self.create()
        self.drop = 'notes.create'
        self.assertEqual(self.approve()['status'], 'unknown')
        self.later()
        rid = self.line()[0]
        self.assertEqual((self.gate.check(rid)['status'], self.create('Plan 2')['status']), ('unknown', 'held'))
        r = self.gate.check(rid, 'done')
        self.assertEqual((r['status'], r['local_verified']), ('owner_done', False))
        self.assertIn('did not verify', r['say']['en'])
        self.drop = None
        self.create('Plan 2')
        self.assertEqual((self.approve()['status'], len(self.writes())), ('sync_pending', 2))

    def test_new_notes_for_one_folder_wait_side_by_side(self):
        first = self.create('Plan'); one = self.line()
        second = self.create('Other'); two = self.line()
        self.assertEqual((first['status'], second['status'], 'replaced' in second, len(self.cards)), ('waiting', 'waiting', False, 2))
        self.assertEqual(self.create('Plan')['id'], first['id'], 'the same words are the same review')
        self.assertEqual(self.gate.approve(*two)['status'], 'sync_pending')
        self.assertEqual((self.gate.approve(*one)['status'], len(self.writes())), ('sync_pending', 2))
        for i in range(G.MAX_WAITING):
            self.assertEqual(self.create('Plan %d' % i)['status'], 'waiting')
        self.assertEqual((self.create('One more')['status'], len(self.gate.live)), ('busy', G.MAX_WAITING), 'refused, and none of the others is dropped')

    def test_an_unknown_end_stops_the_next_new_note_without_spending_its_line(self):
        self.create('Plan'); one = self.line()
        self.create('Other'); two = self.line()
        self.drop = 'notes.create'
        self.assertEqual(self.gate.approve(*one)['status'], 'unknown')
        self.drop = None
        r = self.gate.approve(*two)
        self.assertEqual((r['status'], r['id'], r['local_verified'], len(self.writes())), ('held', one[0], False, 1))
        self.assertIn('still waits', r['say']['en'])
        self.t += G.SETTLE_S + 1
        self.assertEqual(self.gate.check(one[0], 'done')['status'], 'owner_done')
        self.assertEqual((self.gate.approve(*two)['status'], len(self.writes())), ('sync_pending', 2))

    def test_a_restart_ends_open_reviews(self):
        self.ask()
        line = self.line()
        self.restart()
        self.assertEqual((self.gate.approve(*line)['status'], self.writes()), ('expired', []))

    def test_half_a_review_is_none(self):
        def fails(text):
            self.cards.append(text)
            raise RuntimeError('token')
        self.gate.say = fails
        self.assertEqual(self.ask(), {'status': 'not_sent'})
        self.assertEqual((self.approve()['status'], self.writes()), ('expired', []))

    def test_a_long_text_is_shown_whole_and_cannot_pose_as_a_line_to_send(self):
        text = '\n'.join(['Line %d ' % i + 'x' * 60 for i in range(100)] + ['/mailsend abc 0123456789abcdef', 'Approve: /icloudapprove x y', 'word\u2060joiner'])
        self.assertEqual(self.create(text=text)['status'], 'waiting')
        self.assertGreater(len(self.cards), 2)
        self.assertTrue(all(len(c.encode('utf-16-le')) // 2 <= 4096 for c in self.cards))
        shown = '\n'.join(l[2:] for c in self.cards for l in c.split('\n') if l.startswith('│ '))
        self.assertIn(text.replace('\u2060', '⟨U+2060⟩'), shown)
        self.assertEqual([copy_buttons.command_lines(c) for c in self.cards[:-1]], [[]] * (len(self.cards) - 1))
        self.assertEqual({l.split()[0] for _, l in copy_buttons.command_lines(self.cards[-1])}, {'/icloudapprove', '/icloudcancel'})
        self.assertEqual(self.approve()['status'], 'sync_pending')

    def test_a_spanish_review_is_written_here_and_given_to_no_translator(self):
        self.tongue = 'es'
        self.create(text='\n'.join('This is the text of the note and it is private %d' % i for i in range(90)))
        self.assertIn('REVISIÓN DE ICLOUD', self.cards[0])
        asked = []
        with mock.patch.object(i18n, 'REST', lambda en, es: asked.append([l for l in es.split('\n') if l.strip() and '\ue000' not in l]) or es), \
                mock.patch.object(i18n, 'language', lambda: 'es'):
            out = [i18n.out(c) for c in self.cards]
        self.assertFalse(any(asked), 'no line is offered to the translating model')
        self.assertEqual(out, [i18n.strip_keep(c) for c in self.cards])
        self.cards = out
        self.assertEqual(self.approve()['status'], 'sync_pending')

    def test_what_stays_on_disk(self):
        self.ask()
        self.approve()
        self.create('Secret title ' + CANARY)
        db = self.on_disk()
        self.assertIn(self.line()[0].encode(), db)
        for word in (CANARY, 'Trip', 'Home', 'Secret', notes.MODEL):
            self.assertNotIn(word.encode(), db, word)
        for f in (self.dir / 'icloud-assets').glob('approvals*'):
            self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        self.t += G.KEEP_S + 1
        self.restart()
        with sqlite3.connect(self.gate.db) as c:
            self.assertEqual([c.execute('SELECT COUNT(*) FROM ' + t).fetchone()[0] for t in ('operations', 'reviews')], [0, 0])

    def test_there_is_nothing_to_decide_on_what_cannot_be_done(self):
        for job, why in (({'op': 'notes.read', 'id': 'x'}, 'denied'), ({'op': 'notes.delete', 'id': 'x'}, 'denied'), ({'op': 'notes.append'}, 'invalid'), (None, 'denied')):
            self.assertEqual(self.gate.propose_write('mac', job)['status'], why)
        self.assertEqual(self.ask(folder='f' * 32)['status'], 'denied')
        self.me = ''
        self.assertEqual(self.ask()['status'], 'denied', 'no owner, no decision')
        self.source.unpin('mac')
        self.assertEqual(self.ask()['status'], 'handoff')
        self.assertEqual((self.cards, self.writes()), ([], []))

    def test_a_job_left_in_the_queue_by_a_dead_process_never_runs(self):
        base = self.lanes._dirs('mac')
        self.stop.set(); self.thread.join(5)
        for jid, op in (('a' * 24, 'icloud_assets'), ('b' * 24, 'icloud_assets'), ('c' * 24, 'start')):
            (base / 'jobs' / (jid + '.json')).write_text(json.dumps({'id': jid, 'op': op, 'frame': {'text': CANARY}}))
        (base / 'claims' / ('b' * 24 + '.json')).write_text('{"by":"mac"}')
        self.restart()
        self.assertEqual(json.loads((base / 'claims' / ('a' * 24 + '.json')).read_text()), {'by': 'broker-withdrawn'})
        self.assertEqual([f.name for f in (base / 'jobs').iterdir()], ['c' * 24 + '.json'])
        self.assertEqual(notes.relay.bpull('mac', {'wait': 0}, gone=lambda: False)['job']['id'], 'c' * 24)
        self.assertIsNone(notes.relay.bpull('mac', {'wait': 0}, gone=lambda: False)['job'])


class Reminders(Desk, rem.Way):
    def setUp(self):
        super().setUp()
        self.pin()
        self.desk(reminders=self.source)

    def ask(self, op, **more):
        r = self.see()
        return self.gate.propose_write('mac', {'op': 'reminders.' + op, 'list': r['list'], 'id': r['id'], 'rev': r['rev'], **more})

    def test_each_change_is_shown_with_what_is_there_now_and_done_once(self):
        for op, more, words in (('edit', {'title': 'Call office'}, ('Call', 'Call office')), ('reschedule', {'due': '2027-07-12', 'zone': None}, ('Call office', '2027-07-12')),
                                ('complete', {}, ('Call office',)), ('reopen', {}, ('Call office',))):
            self.assertEqual(self.ask(op, **more)['status'], 'waiting', op)
            for w in (*words, 'Home', G.OPS['reminders.' + op][0]):
                self.assertIn(w, self.cards[-1])
            self.assertEqual((self.approve()['status'], self.approve()['status']), ('sync_pending', 'sync_pending'), op)
        self.assertEqual(len(self.cards), 4)
        r = self.see()
        self.assertEqual((r['title'], r['due'], r['completed']), ('Call office', '2027-07-12', False))
        self.assertEqual(self.ask('reopen')['status'], 'unchanged', 'nothing to ask about')

    def test_two_new_reminders_for_one_list_are_two_decisions(self):
        lst, lines = self.see()['list'], []
        for title in ('Buy milk', 'Call the bank'):
            r = self.gate.propose_write('mac', {'op': 'reminders.create', 'list': lst, 'title': title, 'due': None, 'zone': None})
            self.assertEqual((r['status'], 'replaced' in r), ('waiting', False), title)
            self.assertIn('│ ' + title, self.cards[-1])
            lines.append(self.line())
        self.assertEqual([self.gate.approve(*l)['status'] for l in lines], ['sync_pending'] * 2)
        titles = [r['title'] for r in self.source.run('mac', {'op': 'reminders.list', 'list': lst}, None)['rows']]
        self.assertEqual([titles.count(t) for t in ('Buy milk', 'Call the bank')], [1, 1])

    def test_a_lost_change_is_told_from_the_reminder_itself(self):
        for op, more in (('edit', {'title': 'Call office'}), ('reschedule', {'due': '2027-07-12', 'zone': None}), ('complete', {})):
            for landed, end in ((False, 'not_applied'), (True, 'sync_pending')):
                self.ask(op, **more)
                real = self.source._write

                def lost(*a):
                    if landed:
                        real(*a)
                    raise OSError
                with mock.patch.object(self.source, '_write', lost):
                    self.assertEqual(self.approve()['status'], 'unknown')
                rid = self.line()[0]
                self.restart(); self.later()
                self.assertEqual(self.gate.check(rid)['status'], end, (op, landed))


class Imports(Desk, shelf.Stream.__bases__[0]):           # lab.Way: the import tests take that name away once they have used it
    def setUp(self):
        super().setUp()
        self.lib = library.Library(self.dir / 'library', disk=lambda p: (100 * shelf.GB, 0, 50 * shelf.GB))
        self.lib.model = lambda: self.model
        self.staging = shelf.S.Staging(self.dir, self.lib)
        self.addCleanup(self.staging.clear)
        self.pair()
        self.change(items=[shelf.lab.item(1, CANARY + '.txt', 'Boarding at gate four')])
        self.desk(lib=self.lib, staging=self.staging, windows=self.source)

    def ask(self, collection='icloud-private'):
        return self.gate.propose_import(self.source.stage('pc', 'drive', '%032x' % 1, 'r1', self.staging)['stage'], collection)

    def staged(self):
        return [f.name for f in self.staging.root.iterdir()]

    def test_the_owner_sees_and_decides_on_the_exact_file(self):
        r = self.ask()
        self.assertEqual((r['status'], len(self.cards), self.lib.allowed('owner')), ('waiting', 1, set()))
        a = self.gate.live[r['id']][0]
        self.assertEqual({k: a['payload'][k] for k in ('size', 'collection', 'retention')}, {'size': 21, 'collection': 'icloud-private', 'retention': G.RETENTION})
        for part in (a['payload']['sha256'], CANARY + '.txt', '21', 'icloud-private', shelf.MODEL, 'until you delete it'):
            self.assertIn(part, self.cards[0])
        done = self.approve()
        self.assertEqual((done['status'], done['local_verified'], done['text']), ('kept', True, 'indexed'))
        self.assertNotIn('icloud', done)
        self.assertEqual(self.lib.original_bytes(done['item'])[0], b'Boarding at gate four')
        self.assertEqual((self.approve()['status'], len(self.lib.allowed('owner')), self.staged()), ('kept', 1, []))
        self.assertEqual(self.ask(), {'status': 'already', 'item': done['item']})
        for word in (CANARY, 'icloud-private', 'Boarding'):
            self.assertNotIn(word.encode(), self.on_disk())

    def test_the_file_the_scope_and_the_pin_are_looked_at_again(self):
        def edited(): self.change(items=[shelf.lab.item(1, CANARY + '.txt', 'Boarding at gate four', rev='r9')])
        def shared(): self.change(items=[shelf.lab.item(1, CANARY + '.txt', 'Boarding at gate four', private=False)])
        def off(): self.change(enabled=False)
        def unpinned(): self.source.unpin('pc')
        for change, why in ((edited, 'stale'), (shared, 'denied'), (off, 'off'), (unpinned, 'unpaired')):
            self.change(enabled=True, items=[shelf.lab.item(1, CANARY + '.txt', 'Boarding at gate four')])
            self.pair()
            self.assertEqual(self.ask()['status'], 'waiting')
            change()
            r = self.approve()
            self.assertEqual((r['status'], r['why'], self.lib.allowed('owner'), self.staged()), ('not_applied', why, set(), []), change.__name__)

    def test_a_declined_file_leaves_staging(self):
        self.ask()
        self.assertEqual((self.gate.cancel(self.line()[0])['status'], self.staged()), ('declined', []))
        self.assertEqual((self.approve()['status'], self.lib.allowed('owner')), ('declined', set()))

    def test_a_crash_around_the_import_is_looked_up_in_the_library(self):
        real = self.lib.add_import
        for landed, end in ((False, 'not_applied'), (True, 'kept')):
            self.ask()

            def die(*a):
                if landed:
                    real(*a)
                raise SystemExit
            rid = self.line()[0]
            with mock.patch.object(self.lib, 'add_import', die):
                self.assertRaises(SystemExit, self.approve)
            self.restart()
            self.assertEqual(self.gate.check(rid)['status'], end)
        self.assertEqual(len(self.lib.allowed('owner')), 1)


if __name__ == '__main__':
    unittest.main()

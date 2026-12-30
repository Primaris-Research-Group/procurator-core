"""0.56.6 (Dec 9, T-95: a text of 11,327 characters for a web form whose box takes 15,000 could not be typed; the owner pasted
it by hand).

What stopped it, each pinned here:
1. A fill value was capped at 500 characters (the tool schema and broker.text), and a line break counted as a control character,
   so a text of several paragraphs was refused even in pieces. The refusal said only "Unsupported text or length".
2. A review card prints a value through visible(), which stops at 600 characters, and must fit one Telegram message: a long
   value could not be shown, so it could not be approved.
3. A box that holds more than 500 characters made the page "too large for a complete browser review": once a long text was in a
   form, its Submit button was refused.

Now: one fill step takes FILL_MAX characters (50,000 unless the owner sets PROCURATOR_FILL_MAX_CHARS), with line breaks and tabs in
a multi-line box; the card gives the length, the first and last words and the fingerprint, and the full text goes to the owner as
a file before the card (no file, no card, nothing typed); the plan's hash covers every character; the box's own maxlength is
checked before anything is typed; and a long box is reviewable when the driver (0.46.2) gives its length and fingerprint."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import broker as B
from broker import Broker, REVIEW_LIMIT, FILL_MAX, excerpt, field_text, long_value, review_units, text_sha
from lanes import DRIVER_PROTO
from test_broker import Provider

ORIGIN = 'https://housing.example.org'
PAGE = ORIGIN + '/repairs/new'
FORM = {'form_action': ORIGIN + '/repairs/send', 'form': 0}


def ctl(ref, tag, typ, label, **kw):
    return {'ref': ref, 'tag': tag, 'type': typ, 'name': '', 'id': '', 'label': label, 'href': '', 'form_action': '', 'disabled': False,
            'checked': False, 'value': '', 'options': [], **kw}


def letter(n=11327):
    """A text of several paragraphs, n characters long, that ends on a sentence a reader would look for."""
    end = '\n\nPlease tell me when the repair is booked.'
    para = 'WHAT NEEDS REPAIR\nThe heating in the flat has not worked since the first cold week. '
    body = ''
    while len(body) < n:
        body += para + 'Paragraph %d describes one room, with the dates the heating failed and who was told.\n\n' % (body.count('\n\n') + 1)
    return body[:n - len(end)].rstrip() .ljust(n - len(end), '.') + end


def page(box_value='', **box):
    return {'url': PAGE, 'title': 'Repair request', 'text': 'Repair request\nDescribe the problem', 'frame_count': 0, 'page_errors': [], 'form_errors': [],
            'controls': [ctl('e0', 'input', 'text', 'Building name', value='Example Court', **FORM),
                         ctl('e1', 'textarea', '', 'Describe the problem', maxlength=15000, **{**FORM, **box, 'value': box_value[:500],
                                                                                              **({'value_truncated': True} if len(box_value) > 500 else {})}),
                         ctl('e2', 'button', 'submit', 'Submit', **FORM)]}


class FileProvider(Provider):
    """The owner's chat as the tests see it: messages, and files (0.56.6)."""
    def __init__(self):
        super().__init__(); self.files = []; self.file_fails = False; self.order = []

    def telegram(self, m): self.order.append('message'); super().telegram(m)

    def telegram_file(self, data, filename, caption):
        if self.file_fails: raise RuntimeError('Telegram refused the file (413)')
        self.order.append('file'); self.files.append({'data': bytes(data), 'name': filename, 'caption': caption})


class Base(unittest.TestCase):
    provider = FileProvider

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = self.provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); dns.start(); self.addCleanup(dns.stop)
        self.s = self.b.call('open', {'request_id': 'practice-long-1', 'url': 'practice'})
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (ORIGIN, PAGE, self.s['id']))
        self.p.snap = page(); self.n = 0; self.text = letter()

    def tearDown(self): self.tmp.cleanup()

    def prepare(self, steps):
        self.n += 1
        return self.b.call('prepare', {'id': self.s['id'], 'request_id': 'long-step-%04d' % self.n, 'steps': steps})

    def stored(self, plan_id): return json.loads(self.b.plan(plan_id)['plan'])

    def card(self, plan_id):
        n = len(self.p.messages); out = self.b.call('review', {'id': plan_id})
        return out, next((m for m in self.p.messages[n:] if 'BROWSER ACTION REVIEW' in m), None)


class TheLimit(Base):
    def test_the_text_that_could_not_be_typed_is_one_fill_step(self):
        self.assertEqual(len(self.text), 11327); self.assertIn('\n\n', self.text)
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}])
        self.assertEqual(self.stored(p['id'])['steps'][0]['value'], self.text)                  # every character, line breaks included

    def test_the_default_limit_is_fifty_thousand_and_the_refusal_names_both_numbers(self):
        self.assertEqual(FILL_MAX, 50000)
        self.p.snap = page(); del self.p.snap['controls'][1]['maxlength']
        self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': 'x' * 50000}])
        with self.assertRaisesRegex(ValueError, r'text_too_long: this text is 50,001 characters and one fill step takes at most 50,000') as e:
            self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': 'x' * 50001}])
        self.assertIn('Do not split it across steps: a fill replaces what the box holds', str(e.exception))
        self.assertEqual(self.p.acts, 0)

    def test_the_owner_can_set_another_limit_within_bounds(self):
        for env, want in ((None, 50000), ('120000', 120000), ('10', 500), ('9999999', 200000), ('many', 50000)):
            with patch.dict('os.environ', {} if env is None else {'PROCURATOR_FILL_MAX_CHARS': env}, clear=False):
                if env is None: __import__('os').environ.pop('PROCURATOR_FILL_MAX_CHARS', None)
                self.assertEqual(B._fill_max(), want, env)

    def test_the_box_s_own_limit_is_checked_before_anything_is_typed(self):
        with self.assertRaisesRegex(ValueError, r'text_too_long: "Describe the problem" takes at most 15,000 characters on this page and the text is 15,001') as e:
            self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': 'x' * 15001}])
        self.assertIn('shortening the text is their decision', str(e.exception)); self.assertEqual(self.p.acts, 0)
        self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': 'x' * 15000}])

    def test_line_breaks_only_in_a_box_that_takes_several_lines(self):
        with self.assertRaisesRegex(ValueError, r'text_not_supported: "Building name" is a one-line box'):
            self.prepare([{'kind': 'fill', 'ref': 'e0', 'value': 'Example Court\nSecond line'}])
        self.p.snap['controls'].append(ctl('e3', 'div', '', 'Message', editable=True, role='textbox'))
        self.prepare([{'kind': 'fill', 'ref': 'e3', 'value': 'First line\nSecond line\twith a tab'}])       # an editable region takes them too

    def test_windows_line_ends_are_stored_as_the_page_will_hold_them(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': 'One\r\nTwo\rThree'}])
        self.assertEqual(self.stored(p['id'])['steps'][0]['value'], 'One\nTwo\nThree')

    def test_hidden_and_control_characters_are_still_refused(self):
        for bad, why in (('a‮b', 'direction-changing'), ('a⁦b', 'direction-changing'), ('a\x00b', 'control characters'), ('a\x1bb', 'control characters'), ('a\x08b', 'control characters')):
            with self.assertRaisesRegex(ValueError, 'text_not_supported: .*' + why): self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': bad}])
        with self.assertRaisesRegex(ValueError, 'needs its text'): self.prepare([{'kind': 'fill', 'ref': 'e1'}])

    def test_a_dropdown_choice_keeps_the_short_rule(self):
        self.p.snap['controls'].append(ctl('e4', 'div', '', 'Category', role='combobox'))
        with self.assertRaisesRegex(ValueError, 'Unsupported text or length'): self.prepare([{'kind': 'select', 'ref': 'e4', 'value': 'x' * 501}])

    def test_passwords_and_codes_are_as_before(self):
        self.p.snap['controls'].append(ctl('e5', 'input', 'password', 'Password'))
        with self.assertRaisesRegex(ValueError, 'yourself using browser takeover'): self.prepare([{'kind': 'fill', 'ref': 'e5', 'value': 'x' * 2000}])

    def test_field_text_alone(self):
        self.assertEqual(field_text('short'), 'short')
        self.assertEqual(field_text('a\nb', {'tag': 'textarea'}), 'a\nb')
        with self.assertRaises(ValueError): field_text('a\nb', {'tag': 'input', 'type': 'text', 'label': 'Name'})
        with self.assertRaises(ValueError): field_text(None, {'tag': 'textarea'})
        self.assertEqual(field_text('é' * 600, {'tag': 'textarea', 'maxlength': 600}), 'é' * 600)
        with self.assertRaises(ValueError): field_text('😀' * 501, {'tag': 'textarea', 'maxlength': 1000})     # a page counts an emoji as two
        # a short entry is not measured against the box (a masked box may count what is typed differently): as before 0.56.6
        self.assertEqual(field_text('(555) 555-0100', {'tag': 'input', 'type': 'tel', 'maxlength': 10}), '(555) 555-0100')


class TheCard(Base):
    def test_the_card_gives_length_start_end_and_fingerprint_and_fits_one_message(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}])
        text = Broker.preview(self.stored(p['id']))
        self.assertLessEqual(review_units(text), REVIEW_LIMIT)
        self.assertIn('Type 11,327 characters (', text); self.assertIn(' lines) into "Describe the problem"', text)
        self.assertIn('Starts: "WHAT NEEDS REPAIR ⏎ The heating in the flat has not worked', text)
        self.assertIn('Please tell me when the repair is booked."', text)
        self.assertIn('The box takes up to 15,000 characters.', text)
        self.assertIn('This replaces what the box holds now.', text)
        self.assertIn('Full text: the file sent with this card (fingerprint %s). Approving covers exactly that text.' % hashlib.sha256(self.text.encode()).hexdigest()[:12], text)
        self.assertNotIn('⟨U+000A⟩', text)

    def test_the_full_text_reaches_the_owner_as_a_file_before_the_card(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}])
        out, card = self.card(p['id'])
        self.assertEqual(len(self.p.files), 1); f = self.p.files[0]
        self.assertEqual(f['data'].decode('utf-8'), self.text)                                # exactly what would be typed
        self.assertEqual(f['name'], 'review-%s-step1.txt' % p['id'])
        self.assertIn('11,327 characters for "Describe the problem"', f['caption']); self.assertIn(text_sha(self.text)[:12], f['caption'])
        self.assertIsNotNone(card); self.assertIn(text_sha(self.text)[:12], card)
        self.assertEqual(self.p.order[-2:] if self.p.order[-1] == 'message' else self.p.order[-3:-1], ['file', 'message'])
        self.assertEqual(out['full_text_files_sent'], 1); self.assertTrue(out['review_delivered_to_owner']); self.assertFalse(out['executed'])
        self.assertEqual(self.p.acts, 0)

    def test_no_file_no_card_nothing_typed(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}])
        self.p.file_fails = True
        with self.assertRaisesRegex(ValueError, 'could not be delivered to the owner for review .*413.* no card was sent and nothing was typed'):
            self.b.call('review', {'id': p['id']})
        self.assertFalse(any('BROWSER ACTION REVIEW' in m for m in self.p.messages)); self.assertEqual(self.b.plan(p['id'])['status'], 'prepared')
        self.p.file_fails = False                                                     # the same review, sent once more, goes through
        self.assertIsNotNone(self.card(p['id'])[1])

    def test_a_chat_that_cannot_take_files_gets_no_card(self):
        self.b.provider = Provider(); self.b.provider.snap = self.p.snap
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}])
        with self.assertRaisesRegex(ValueError, 'cannot take its full text as a file here, so no card was sent'): self.b.call('review', {'id': p['id']})
        self.assertEqual(self.b.provider.messages, [])

    def test_a_short_entry_has_the_card_it_always_had_and_no_file(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': 'A short note.'}])
        out, card = self.card(p['id'])
        self.assertIn('Type "A short note." into "Describe the problem"', card); self.assertEqual(self.p.files, []); self.assertNotIn('full_text_files_sent', out)

    def test_a_short_text_with_a_line_break_goes_as_a_file_too(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': 'First line\nSecond line'}])
        out, card = self.card(p['id'])
        self.assertIn('Type 22 characters (2 lines) into "Describe the problem"', card); self.assertIn('Starts: "First line ⏎ Second line"', card)
        self.assertNotIn('Ends:', card); self.assertEqual(self.p.files[0]['data'], b'First line\nSecond line')

    def test_the_approval_covers_every_character(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}])
        other = self.text[:9000] + 'X' + self.text[9001:]                                   # one character, far from both excerpts
        q = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': other}])
        self.assertNotEqual(self.b.plan(p['id'])['hash'], self.b.plan(q['id'])['hash'])
        self.assertEqual(excerpt(self.text), excerpt(other))                                # the card's excerpts are the same...
        self.assertNotEqual(Broker.preview(self.stored(p['id'])), Broker.preview(self.stored(q['id'])))   # ...the fingerprint is not

    def test_approved_it_is_typed_whole(self):
        asked = []
        run = self.p.run
        def spy(s, operation, **kw):
            if operation == 'act': asked.append(kw)
            return run(s, operation, **kw)
        self.p.run = spy
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}]); self.card(p['id'])
        out = self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)
        self.assertEqual(out['status'], 'completed'); self.assertEqual(self.p.acts, 1)
        self.assertEqual(asked[0]['steps'][0]['value'], self.text)

    def test_entries_and_the_button_that_sends_them_on_one_card(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}, {'kind': 'click', 'ref': 'e2'}])
        out, card = self.card(p['id'])
        self.assertIn('1. Type 11,327 characters', card); self.assertIn('2. Click "Submit"', card); self.assertEqual(len(self.p.files), 1)
        self.assertLessEqual(review_units(card), 4096)

    def test_the_model_is_not_sent_its_own_text_back(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}])
        st = p['plan']['steps'][0]
        self.assertTrue(st['value_is_excerpt']); self.assertEqual(st['value_chars'], 11327); self.assertEqual(st['value_sha256'], text_sha(self.text)[:12])
        self.assertLess(len(json.dumps(p)), 6000)
        short = self.prepare([{'kind': 'fill', 'ref': 'e0', 'value': 'Example Court'}])
        self.assertEqual(short['plan']['steps'][0]['value'], 'Example Court'); self.assertNotIn('value_is_excerpt', short['plan']['steps'][0])

    def test_helpers(self):
        self.assertFalse(long_value('x' * 500)); self.assertTrue(long_value('x' * 501)); self.assertTrue(long_value('a\nb')); self.assertFalse(long_value(None))
        self.assertEqual(excerpt('short text'), ('short text', ''))
        a, b = excerpt('A' * 300 + '\n\n' + 'B' * 300)
        self.assertEqual((len(a), b), (260, 'B' * 160))


class ALongTextAlreadyInTheForm(Base):
    """The Submit button of a form that holds a long text."""
    def filled(self, driver_new=True, text=None):
        text = self.text if text is None else text
        box = {'value_len': len(text), 'value_sha256': text_sha(text)} if driver_new else {}
        self.p.snap = page(text, **box)

    def test_with_the_new_driver_the_button_can_be_reviewed(self):
        self.filled()
        p = self.prepare([{'kind': 'click', 'ref': 'e2'}])
        text = Broker.preview(self.stored(p['id']))
        self.assertIn('Click "Submit"', text)
        self.assertIn('• Describe the problem: 11,327 characters, starts "WHAT NEEDS REPAIR ⏎ The heating in', text)
        self.assertIn('not typed by the assistant (it was in the box, or you typed it); only its start is shown here', text)
        self.assertLessEqual(review_units(text), REVIEW_LIMIT)

    def test_the_card_says_when_it_is_the_text_the_owner_approved(self):
        p = self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}]); self.card(p['id'])
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)['status'], 'completed')
        self.filled()                                                                 # the page now holds it
        q = self.prepare([{'kind': 'click', 'ref': 'e2'}])
        self.assertIn('• Describe the problem: 11,327 characters, starts "WHAT NEEDS REPAIR', Broker.preview(self.stored(q['id'])))
        self.assertIn('the text you approved in review %s, unchanged' % p['id'], Broker.preview(self.stored(q['id'])))
        self.filled(text=self.text[:9000] + 'X' + self.text[9001:])                   # edited since, one character
        r = self.prepare([{'kind': 'click', 'ref': 'e2'}])
        self.assertIn('not typed by the assistant', Broker.preview(self.stored(r['id'])))

    def test_a_change_in_the_text_makes_an_approved_button_stale(self):
        self.filled()
        p = self.prepare([{'kind': 'click', 'ref': 'e2'}]); self.card(p['id'])
        self.filled(text=self.text[:9000] + 'X' + self.text[9001:])                   # same length, same first 500 characters
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)['status'], 'stale')

    def test_with_an_older_driver_the_card_says_the_text_was_not_read_to_the_end(self):
        self.filled(driver_new=False)
        p = self.prepare([{'kind': 'click', 'ref': 'e2'}])                             # until 0.59.23: "too large for a complete browser review"
        self.assertIn('⚠ Not read to the end, because the text is long: "Describe the problem"', Broker.preview(self.stored(p['id'])))
        self.prepare([{'kind': 'fill', 'ref': 'e1', 'value': self.text}])              # typing a long text does not need the new driver

    def test_the_server_asks_the_driver_for_the_new_fields(self):
        self.assertGreaterEqual(DRIVER_PROTO, 38)   # 0.59.0 (S3) asks with 39, which includes these fields


if __name__ == '__main__':
    unittest.main()

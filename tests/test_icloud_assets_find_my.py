"""iCloud assets, Find My (o7): the owner's cards, where they go, and what may be said afterwards.

Find My itself is made up (tests/icloud_lab/find_my.py, fabricated devices). These are unit tests: no Apple page was opened, and they do not
show what Apple's page looks like today."""
import ast
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'integrations' / 'web'
for p in (str(WEB), str(ROOT / 'tests')):
    if p not in sys.path:
        sys.path.insert(0, p)

import copy_buttons  # noqa: E402
import i18n  # noqa: E402
import lang_rest  # noqa: E402
from icloud_assets import find_my  # noqa: E402
from icloud_assets.find_my import ACTIONS, LANGS, REPORTS, SAY, URL, card, deliver, outcome  # noqa: E402
from icloud_lab.find_my import DEVICES, FakeFindMy, Owner  # noqa: E402

NOT_OURS = ('erase', 'track_person', 'poll', 'lock', 'remove_device', 'share', 'lost_mode', 'Locate', 'locate ', 'https://wrong.invalid', '', None, 1, True, [],
            ['locate'], {'locate': 1}, b'locate')


class CardTests(unittest.TestCase):
    def test_the_address_is_apples_and_fixed(self):
        self.assertEqual(URL, 'https://www.icloud.com/find')
        for action in ACTIONS:
            for lang in LANGS:
                text, rows = card(action, lang)
                self.assertEqual(rows, [[{'text': rows[0][0]['text'], 'url': URL}]])
                self.assertEqual([w for w in text.split() if '://' in w], [URL])
                self.assertIn(find_my(action, lang)['instructions'], text)

    def test_anything_else_is_denied_and_sends_nothing(self):
        send = mock.Mock()
        for bad in NOT_OURS:
            with self.subTest(bad=bad):
                self.assertEqual(find_my(bad, 'en'), {'status': 'denied'})
                self.assertIsNone(card(bad, 'en'))
                self.assertEqual(deliver(send, bad, 'en'), {'status': 'denied'})
                self.assertEqual(outcome(bad, 'offline'), {'status': 'denied'})
        for lang in ('fr', 'EN', '', None, ['en'], {}):
            with self.subTest(lang=lang):
                self.assertEqual(find_my('locate', lang), {'status': 'denied'})
                self.assertEqual(deliver(send, 'locate', lang), {'status': 'denied'})
        send.assert_not_called()

    def test_the_steps_say_what_the_owner_needs(self):
        words = {'en': ('Sign in to Apple yourself', 'one of your own', 'not the one PROCURATOR uses'), 'es': ('Inicie usted la sesión', 'elija uno suyo', 'no la que usa PROCURATOR')}
        more = {('locate', 'en'): ('last known', 'Offline', 'no place'), ('locate', 'es'): ('último lugar conocido', 'Sin conexión', 'ningún lugar'),
                ('play_sound', 'en'): ('Press Play Sound yourself, once', 'offline', 'later'),
                ('play_sound', 'es'): ('Pulse usted Reproducir sonido, una sola vez', 'sin conexión', 'más tarde')}
        for (action, lang), want in more.items():
            said = find_my(action, lang)['instructions']
            for w in words[lang] + want:
                self.assertIn(w, said)
        for lang, sound in (('en', 'Play Sound'), ('es', 'Reproducir sonido')):
            self.assertNotIn(sound, find_my('locate', lang)['instructions'])

    def test_the_card_asks_for_nothing_private(self):
        self.assertIn('Do not send codes, places, screenshots or your list of devices', card('locate', 'en')[0])
        self.assertIn('No envíe códigos, lugares, capturas de pantalla ni su lista de dispositivos', card('locate', 'es')[0])

    def test_no_card_offers_what_is_out_of_bounds(self):
        for action in ACTIONS:
            for lang in LANGS:
                text = card(action, lang)[0].lower()
                for word in ('erase', 'borrar', 'lost', 'perdido', 'lock', 'bloque', 'remove', 'eliminar', 'person', 'family', 'familia', 'share', 'comparti'):
                    self.assertNotIn(word, text)

    def test_the_card_reaches_the_owner_as_written(self):
        """Through the owner channel's own language layer: a card is already in its language, and is not an approval."""
        with mock.patch.object(i18n, 'REST', None):
            for lang in LANGS:
                with mock.patch.object(i18n, 'language', return_value=lang):
                    for action in ACTIONS:
                        text, rows = card(action, lang)
                        self.assertEqual(i18n.out(text), text)
                        self.assertEqual(i18n.buttons(rows), rows)
                        self.assertIsNone(copy_buttons.command_buttons(text))
                        self.assertLess(len(text), 4096)
                        if lang == 'es':                     # nothing left over for the small translation model
                            self.assertEqual([x for x in text.split('\n') if lang_rest.reads_english(x)], [])


class OutcomeTests(unittest.TestCase):
    def test_delivery_goes_through_the_one_sender_once_and_tells_the_caller_no_link(self):
        sent = []
        r = deliver(lambda text, rows: sent.append((text, rows)), 'play_sound', 'es')
        self.assertEqual(sent, [card('play_sound', 'es')])
        self.assertEqual((r['status'], r['action'], r['verified']), ('pending', 'play_sound', False))
        self.assertNotIn('icloud.com', json.dumps(r))

    def test_a_failed_send_is_unconfirmed_and_not_repeated(self):
        send = mock.Mock(side_effect=RuntimeError('bot-token-in-a-reason'))
        r = deliver(send, 'locate', 'en')
        self.assertEqual((r['status'], r['verified'], send.call_count), ('unconfirmed', False, 1))
        self.assertNotIn('bot-token', json.dumps(r))

    def test_no_outcome_is_ever_verified(self):
        for action in ACTIONS:
            for said in REPORTS:
                r = outcome(action, said)
                self.assertEqual(set(r), {'status', 'action', 'verified', 'say'})
                self.assertEqual((r['status'], r['verified']), (said, False))
        for said in ('verified', 'done', 'found', 'played', 'unconfirmed', 'It is at 1 Example Street', '', None, True, ['offline'], {'offline': 1}):
            with self.subTest(said=said):
                self.assertEqual(outcome('locate', said), {'status': 'denied'})

    def test_every_answer_speaks_both_languages(self):
        self.assertEqual(set(SAY), set(REPORTS) | {'unconfirmed'})
        for by_action in SAY.values():
            self.assertEqual(set(by_action), set(ACTIONS))
            for en, es in by_action.values():
                self.assertTrue(en.strip() and es.strip() and en != es)

    def test_owner_reported_says_who_said_it(self):
        for action in ACTIONS:
            say = outcome(action, 'owner_reported')['say']
            self.assertIn('The owner said', say['en'])
            self.assertIn('PROCURATOR has not checked', say['en'])
            self.assertIn('El propietario dijo', say['es'])
            self.assertIn('no ', say['es'].split('PROCURATOR', 1)[1])


class MadeUpFindMyTests(unittest.TestCase):
    def go(self, action, device, **kw):
        page = FakeFindMy()
        owner = Owner(page, device, **kw)
        first = deliver(owner.receive, action, 'en')
        self.assertEqual((first['status'], page.chosen, page.sounded, page.queued), ('pending', None, [], []))     # the card alone does nothing
        return page, outcome(action, owner.act(action)), owner

    def test_the_view_and_the_three_kinds_of_place(self):
        page = FakeFindMy()
        self.assertEqual([s for _, _, s in page.view()], ['online', 'offline', 'offline'])
        self.assertEqual([page.select(k)['status'] for k in DEVICES], ['current', 'last_known', 'no_location'])

    def test_locate(self):
        for device, status in (('made-up-phone', 'owner_reported'), ('made-up-tablet', 'offline'), ('made-up-watch', 'offline')):
            page, r, _ = self.go('locate', device)
            self.assertEqual((r['status'], r['verified'], page.sounded, page.queued), (status, False, [], []))

    def test_play_sound_online_and_offline(self):
        page, r, _ = self.go('play_sound', 'made-up-phone')
        self.assertEqual((r['status'], r['verified'], page.sounded), ('owner_reported', False, ['made-up-phone']))
        page, r, _ = self.go('play_sound', 'made-up-tablet')
        self.assertEqual((r['status'], page.sounded, page.queued), ('offline', [], ['made-up-tablet']))
        page.connect('made-up-tablet')
        self.assertEqual((page.sounded, page.queued), (['made-up-tablet'], []))
        with self.assertRaises(ValueError):
            FakeFindMy().play_sound()

    def test_cancelled(self):
        page, r, _ = self.go('play_sound', 'made-up-phone', gives_up=True)
        self.assertEqual((r['status'], page.chosen, page.sounded), ('cancelled', None, []))

    def test_nothing_about_a_device_comes_back(self):
        for action in ACTIONS:
            for device in DEVICES:
                _, r, owner = self.go(action, device)
                back = json.dumps([r, owner.cards])
                for d in DEVICES.values():
                    self.assertNotIn(d['name'], back)
                    self.assertNotIn(d['place'] or d['name'], back)


class NoReachTests(unittest.TestCase):
    def test_the_module_can_reach_nothing(self):
        tree = ast.parse((WEB / 'icloud_assets' / 'find_my.py').read_text(encoding='utf8'))
        self.assertEqual([n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))], [])
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        self.assertFalse(names & {'open', '__import__', 'eval', 'exec'})

    def test_procurators_own_browser_refuses_the_address(self):
        with mock.patch.dict(os.environ, {'PROCURATOR_NO_KEYS': '1'}):
            import broker
        for address in (URL, URL + '/', 'https://icloud.com/find', 'https://beta.icloud.com/find'):
            with self.subTest(address=address), self.assertRaises(ValueError):
                broker.url(address, resolve=False)


if __name__ == '__main__':
    unittest.main()

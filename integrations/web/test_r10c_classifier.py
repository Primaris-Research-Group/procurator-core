"""0.56.1 r10c (Dec 5, owner box, Verizon session): F1 and F2.

F1: "Disconnect", "Deactivate", "Suspend line", "Downgrade" and "Turn off" were classed neutral, so an approved task could press them
with no card. They now get the same commit card as Cancel/Remove, and read-only tasks refuse them.
F2: any Send/Submit/Confirm on a page showing a dollar amount was a purchase, so a message on Verizon's billing page ($557.58 balance,
over the $500 cap) was refused before the owner saw a card. It is now an ordinary final click with the ordinary review card.
"""
import json
import tempfile
import unittest
from pathlib import Path
from broker import Broker
from task_policy import classify_target, is_purchase_click, research_decision, DESTRUCTIVE
from test_broker import Provider, control

VZ = 'https://www.verizon.com'
VZ_PAGE = VZ + '/digital/nsa/secure/ui/ngd/store/manage/sfo80072VMP'
BILL = '\n'.join(['My bill', 'Balance due $557.58', 'Due Dec 16, 2026', 'Next bill estimate $378.11', 'Message us',
                  'Ask about a fee waiver'])


def button(ref, label, kind='button'):
    return control(ref, kind, label) | {'tag': 'button', 'name': '', 'id': '', 'form_action': ''}


class ClassifierTests(unittest.TestCase):
    def test_service_ending_buttons_need_a_card(self):
        for label in ['Disconnect', 'Disconnect line', 'Disconnect device', 'Schedule disconnect', 'Deactivate', 'Suspend line',
                      'Downgrade', 'Discontinue service', 'Turn off Mobile Protect', 'Port out']:
            for typ in ('button', 'submit'):
                with self.subTest(label=label, typ=typ):
                    cls = classify_target({'label': label, 'type': typ, 'tag': 'button'}, {'url': VZ_PAGE, 'total': None, 'filled': 0})['class']
                    self.assertIn(cls, ('commit', 'final', 'protected'))
        # Unchanged: ordinary removal, unsubscribe, plan change.
        for label in ['Remove line', 'Unsubscribe', 'Change plan', 'Cancel order']:
            self.assertEqual(classify_target({'label': label, 'type': 'button', 'tag': 'button'}, {'url': VZ_PAGE})['class'], 'commit')

    def test_status_words_and_navigation_are_not_caught(self):
        for label in ['Disconnected lines', 'Suspended', 'Deactivated devices', 'Next', 'View plan', 'Close']:
            self.assertIsNone(DESTRUCTIVE.search(label), label)

    def test_read_only_tasks_refuse_a_disconnect(self):
        spec = {'mode': 'research', 'facts': [], 'fields': [], 'options': []}
        plan = {'url': VZ_PAGE, 'steps': [{'kind': 'click', 'control': button('e4', 'Disconnect line')}]}
        self.assertEqual(research_decision(spec, plan), (False, 'read_only'))


class PurchaseWordTests(unittest.TestCase):
    def test_a_message_on_a_billing_page_is_not_a_purchase(self):
        for label in ['Send', 'Send message', 'Submit', 'Submit request', 'Confirm', 'Apply']:
            with self.subTest(label=label):
                self.assertFalse(is_purchase_click({'label': label, 'type': 'submit'}, VZ_PAGE, True))
                self.assertFalse(is_purchase_click({'label': label, 'type': 'submit'}, VZ + '/support/chat/', True))

    def test_real_purchases_and_payments_still_are(self):
        cases = [('Pay $557.58', VZ + '/digital/nsa/secure/ui/acct/bill'), ('Pay now', VZ_PAGE), ('Submit payment', VZ_PAGE),
                 ('Confirm and pay', VZ_PAGE), ('Place order', VZ_PAGE), ('Buy now', VZ_PAGE), ('Subscribe', VZ_PAGE),
                 ('Complete booking', 'https://www.hotels.com/Checkout?tripid=1'), ('Submit', 'https://shop.example.com/checkout/review'),
                 ('Confirm', 'https://shop.example.com/cart'), ('Book now', 'https://www.hotels.com/Hotel-Search')]
        for label, url in cases:
            with self.subTest(label=label):
                self.assertTrue(is_purchase_click({'label': label, 'type': 'submit'}, url, True))

    def test_nothing_is_a_purchase_without_a_price_or_with_a_removal_word(self):
        self.assertFalse(is_purchase_click({'label': 'Pay now', 'type': 'submit'}, VZ_PAGE, False))
        self.assertFalse(is_purchase_click({'label': 'Cancel order', 'type': 'submit'}, 'https://shop.example.com/checkout', True))
        self.assertFalse(is_purchase_click({'label': 'Disconnect and pay final bill', 'type': 'submit'}, VZ_PAGE, True))


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 'b.sqlite3', self.p)
        self.s = self.b.call('open', {'request_id': 'vz-open-1', 'url': 'practice'})
        with self.b.db() as db:
            db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (VZ, VZ_PAGE, self.s['id']))
            db.execute("INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) VALUES('verizon','https://www.verizon.com/',?,'ctx-1','owner_connected',0,NULL,0)", (VZ,))
            db.execute('INSERT INTO site_sessions VALUES(?,?)', (self.s['id'], 'verizon'))
        self.p.snap.update({'url': VZ_PAGE, 'title': 'Verizon', 'text': BILL,
                            'controls': [button('e2', 'Send', 'submit'), button('e3', 'Pay $557.58', 'submit'), button('e4', 'Disconnect line')]})

    def prepare(self, rid, ref):
        return self.b.call('prepare', {'id': self.s['id'], 'request_id': rid, 'steps': [{'kind': 'click', 'ref': ref}]})

    def test_send_on_the_bill_page_gets_an_ordinary_card_not_a_refusal(self):
        a = self.prepare('vz-send-1', 'e2')          # before r10c: ValueError, "$557.58, over the owner's $500.00 per-purchase cap"
        plan = json.loads(self.b.plan(a['id'])['plan'])
        self.assertNotIn('purchase', plan)
        self.b.call('review', {'id': a['id']}); msg = self.p.messages[-1]
        self.assertIn('BROWSER ACTION REVIEW — ' + a['id'], msg)
        self.assertNotIn('PURCHASE', msg)

    def test_paying_the_balance_is_still_a_purchase_card(self):
        a = self.prepare('vz-pay-1', 'e3'); self.b.call('review', {'id': a['id']})       # 0.59.14: any amount, and always his card
        self.assertIn('PURCHASE APPROVAL', self.p.messages[-1]); self.assertEqual(self.p.acts, 0)

    def test_disconnect_is_prepared_as_a_commit(self):
        a = self.prepare('vz-disc-1', 'e4'); plan = json.loads(self.b.plan(a['id'])['plan'])
        self.assertIn('commit', json.dumps(plan))


if __name__ == '__main__':
    unittest.main()

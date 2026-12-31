"""The picture route, end to end (0.60.0, Dec 31 2026): the owner's phone page, the server, the computer and a website, in real browsers.

Uses the harness of test_vault_browser.py (phone with a virtual passkey, real dashboard, real broker, relay, browser worker, vault_machine.py
and vault_driver.cjs, a second Chrome as the Mac's). The websites are browser-worker/point_pages.cjs. Only the model that looks at the
pictures is a stand-in: it points where a person would, or, in one test, at the wrong place, and the owner puts it right with two taps.

Run:  cd integrations/web && python3 browser_tests/test_point_browser.py        (KEEP_SHOTS=/some/folder keeps pictures of the phone page)"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_vault_browser as TB  # noqa: E402



@unittest.skipUnless(TB.READY, 'needs Playwright, Chrome, Node with playwright-core and cryptography')
class PointBattery(unittest.TestCase):
    pair = classmethod(TB.VaultBattery.pair.__func__)
    machine_page, add_login = TB.VaultBattery.machine_page, TB.VaultBattery.add_login

    @classmethod
    def setUpClass(cls):
        code = "const P=require(process.argv[1]);(async()=>{const b=await P.serve(0,()=>'');const o='http://localhost:'+b.address().port;const a=await P.serve(0,()=>o);console.log(JSON.stringify({base:'http://127.0.0.1:'+a.address().port,other:o,at:P.AT,user:P.USER,pw:P.PW}))})()"
        cls.pages = subprocess.Popen([TB.NODE, '-e', code, str(TB.WORKER_DIR / 'point_pages.cjs')], stdout=subprocess.PIPE, text=True)
        cls.info = json.loads(cls.pages.stdout.readline())
        os.environ['PROCURATOR_VAULT_TEST_ORIGINS'] += ',' + cls.info['base'] + ',' + cls.info['other']
        TB.VaultBattery.setUpClass.__func__(cls)
        TB.GOOD = cls.info['base']                                # where add_login points
        cls.asked, cls.steps, cls.said = [], [], []
        cls.vault.agent = __import__('signin_vault').SigninAgent(lambda: 'key', cls.model)
        cls.vault.point.sleep = lambda s: None
        cls.provider.telegram = lambda text, *a, **k: cls.said.append(text)

    @classmethod
    def tearDownClass(cls):
        TB.VaultBattery.tearDownClass.__func__(cls)
        cls.pages.kill(); cls.pages.wait(5); cls.pages.stdout.close()

    @classmethod
    def model(cls, key, model, content, **kw):
        text = content[1]['text']; cls.asked.append(text)
        w, h = [int(x) for x in re.search(r'(\d+) pixels wide and (\d+) high', text).groups()]
        step = cls.steps.pop(0) if cls.steps else {'action': 'stuck'}
        if isinstance(step, dict):
            return json.dumps(step), {'input_tokens': 1600, 'output_tokens': 90}
        vw = cls.window[0]; vh = vw * h / w                       # a fresh tab may be a little taller than the one measured
        act = 'code' if any(r == 'code' for r, *_ in step) else 'marks'
        return json.dumps({'action': act, 'marks': [{'role': r, 'x': (cls.info['at'][k][0] + (o[0] if o else 0)) * w / vw, 'y': cls.info['at'][k][1] * h / vh, 'name': n} for r, k, n, *o in step]}), {'input_tokens': 1600, 'output_tokens': 90}

    BOTH = [('user_id', 'user', 'Email / User ID'), ('password', 'pw', 'Password'), ('press', 'go', 'Log In')]

    def begin(self, name, *steps):
        """A saved login for one of the pages, asked for by the assistant; the phone opens the link it was sent."""
        cls = type(self)
        cls.window = self.machine_page().evaluate('[innerWidth,innerHeight]')
        cls.steps[:] = steps; self.said.clear()
        self.add_login('shop' + name, '/' + name, password=self.info['pw'], user=self.info['user'], more=self.info['other'] if name == 'frame' else '')
        rid = self.vault.call('signin_vault_request', {'site': 'shop' + name, 'session_id': 'sess-1', 'reason': 'read the bill'})['request']
        self.page.goto(TB.BASE + '/vault/approve/' + rid)
        self.page.wait_for_selector('#pt-form, #vault-msg, #pt-code, section .msg.bad', timeout=60000)
        self.rid = rid
        return rid

    def shot(self, name):
        if os.environ.get('KEEP_SHOTS'):
            self.page.screenshot(path=os.path.join(os.environ['KEEP_SHOTS'], name + '.png'), full_page=True)

    def after(self, selector):
        self.page.wait_for_selector(selector, timeout=60000)

    def title(self):
        for _ in range(15):                                       # the window onto that Chrome hears of a new title a moment later
            t = self.machine_page().title()
            if t != 'Sign in':
                break
        return t

    def signed_in(self):
        self.words('Signed in on your')

    def words(self, text):
        self.page.locator('#vault-approve', has_text=text).wait_for(timeout=60000)

    def test_1_one_approval_signs_in(self):
        self.begin('plain', self.BOTH, {'action': 'signed_in'})
        p = self.page
        self.assertEqual(p.locator('.pt-m').count(), 3)
        self.assertEqual(p.inner_text('#pt-ok'), 'Approve with passkey')
        self.assertIn(self.info['base'].split('//')[1], p.inner_text('#pt-addr'))
        self.assertLessEqual(p.evaluate('document.documentElement.scrollWidth'), 390, 'nothing hangs over the edge of the phone')
        # each mark stands on the box it names, on the picture as he sees it
        self.assertTrue(p.evaluate('''() => { const q = document.querySelector('#pt-img').getBoundingClientRect(), v = document.querySelector('#pt-view').getBoundingClientRect();
            return [...document.querySelectorAll('.pt-m')].every(b => { const r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return x > v.left && x < v.right && y > v.top && y < v.bottom && x > q.left && x < q.right; }); }'''), 'all three are in view without scrolling')
        self.shot('1-approve')
        p.click('#pt-ok'); self.signed_in(); self.shot('1-done')
        self.assertEqual(self.title(), 'SIGNED IN ' + self.info['user'])

    def test_2_he_moves_a_wrong_mark_with_two_taps(self):
        wrong = [self.BOTH[0], ('password', 'pw', 'Password', 420), self.BOTH[2]]
        self.begin('canvas', wrong, wrong, {'action': 'signed_in'})
        p = self.page
        p.click('.pt-list li:nth-child(2) button:has-text("Move")')
        self.assertIn('tap the place', p.inner_text('#pt-hint')); self.shot('2-moving')
        v = self.vault.point.view(self.rid); vw = self.window[0]; vh = vw * v['h'] / v['w']
        at = self.info['at']['pw']
        p.evaluate('([x,y])=>{const v=document.querySelector("#pt-view"),i=document.querySelector("#pt-in");v.scrollLeft=x*i.offsetWidth-v.clientWidth/2;v.scrollTop=y*i.offsetHeight-v.clientHeight/2;}', [at[0] / vw, at[1] / vh])
        box = p.locator('#pt-img').bounding_box()
        p.mouse.click(box['x'] + at[0] / vw * box['width'], box['y'] + at[1] / vh * box['height'])
        p.wait_for_selector('#pt-ok:not([disabled])')
        m = self.vault.point.view(self.rid)['marks'][1]
        self.assertLess(abs(m['x'] - at[0] * self.vault.point.view(self.rid)['w'] / vw), 4)
        self.assertIn('draws its boxes itself', p.inner_text('#pt-list')); self.shot('2-moved')
        p.click('#pt-ok'); self.signed_in()
        self.assertEqual(self.title(), 'SIGNED IN ' + self.info['user'])

    def test_3_the_password_screen_comes_by_itself_and_takes_one_tap(self):
        self.begin('twostep', [self.BOTH[0], ('press', 'go', 'Continue')], [self.BOTH[1], self.BOTH[2]], {'action': 'signed_in'})
        self.page.click('#pt-ok')
        self.after('#pt-ok:has-text("Continue")'); self.shot('3-second')
        self.assertEqual(self.page.locator('.pt-m').count(), 2)
        self.page.click('#pt-ok'); self.signed_in()
        self.assertEqual(self.title(), 'SIGNED IN ' + self.info['user'])
        self.assertEqual(len([x for x in self.said if '/vault/approve/' in x]), 1, 'one link')

    def test_4_a_code_from_the_site(self):
        self.begin('code', self.BOTH, [('code', 'user', 'Code'), ('press', 'go', 'Verify')], {'action': 'signed_in'})
        self.page.click('#pt-ok'); self.after('#pt-code-in'); self.shot('4-code')
        self.page.fill('#pt-code-in', '246810'); self.page.click('#pt-code button[type=submit]'); self.signed_in()
        self.assertEqual(self.title(), 'SIGNED IN WITH CODE')

    def test_5_another_box_the_form_needs(self):
        self.begin('guarded', self.BOTH + [('extra', 'org', 'Choose your school')], {'action': 'signed_in'})
        self.page.fill('#pt-x-extra', 'South College'); self.shot('5-extra'); self.page.click('#pt-ok'); self.signed_in()
        self.assertEqual(self.title(), 'SIGNED IN ' + self.info['user'])

    def test_6_decline_and_a_box_that_shows_the_password(self):
        self.begin('cleartext', self.BOTH)
        self.assertTrue(self.page.locator('#pt-ok').is_disabled()); self.assertIn('shows what is typed', self.page.inner_text('#pt-list')); self.shot('6-shows')
        self.page.check('.pt-list input[type=checkbox]'); self.page.wait_for_selector('#pt-ok:not([disabled])')
        self.page.click('#pt-stop'); self.words('stopped this request')
        self.assertEqual(self.title(), 'Sign in')

    def test_9_the_password_was_nowhere_and_no_script_failed(self):
        text = '\n'.join(self.rec.to_machine + self.asked + self.said) + ''.join(p.read_text('latin1') for p in (Path(TB.TMP) / 'droplet').rglob('*') if p.is_file() and p.stat().st_size < 20_000_000)
        self.assertGreater(len(self.asked), 8)
        self.assertNotIn(self.info['pw'], text); self.assertEqual(self.page_errors, [])
        log = Path(TB.TMP) / 'machine' / 'logs'
        self.assertNotIn(self.info['pw'], ''.join(p.read_text('latin1') for p in log.rglob('*') if p.is_file()) if log.exists() else '')


if __name__ == '__main__':
    unittest.main()

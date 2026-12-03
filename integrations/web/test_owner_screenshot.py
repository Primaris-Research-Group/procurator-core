"""0.53.2 (Nov 30, live on the PC): the owner always gets a picture of his browser, or the reason he did not.

Before: three "could not be taken or delivered" with no reason, on FirstUp after an Okta sign-in."""
import tempfile
import unittest
from pathlib import Path
from broker import Broker
from test_broker import Provider

JPEG=b'\xff\xd8\xff\xe0'+b'x'*2000

class ShotProvider(Provider):
    def __init__(self):
        super().__init__();self.answers=[];self.runs=[];self.sent=[];self.refuse_photo=False
    def run(self,s,operation,**kw):
        if operation!='screenshot':return super().run(s,operation,**kw)
        self.runs.append(dict(s));return self.answers.pop(0)
    def telegram_photo(self,image,caption,as_document=False):
        if self.refuse_photo and not as_document:raise RuntimeError('Telegram refused the picture (400: PHOTO_INVALID_DIMENSIONS)')
        self.sent.append((caption,as_document,len(image)))

import base64
OK={'ok':True,'image_b64':base64.b64encode(JPEG).decode(),'url':'https://hospitalco.firstup.io/','tab':'working','method':'direct'}

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=ShotProvider();self.b=Broker(Path(self.tmp.name)/'t.sqlite3',self.p)
        s=self.b.call('open',{'request_id':'shot-open-1','url':'practice'});self.sid=s['id']
        with self.b.db() as db:db.execute("UPDATE sessions SET practice=0,provider_id=?,url=?,origin=?,tab=? WHERE id=?",
            ('00000000-0000-4000-8000-000000000001','https://login.hospitalco.example/app/UserHome','https://login.hospitalco.example','TAB12345678',self.sid))
    def tearDown(self):self.tmp.cleanup()
    def shot(self,privileged=False,**a):return self.b.call('owner_screenshot',{'which':'cloud',**a},privileged)
    def test_a_picture_is_sent(self):
        self.p.answers=[OK];r=self.shot()
        self.assertEqual(r['sent'],1);self.assertEqual(len(self.p.sent),1);self.assertIn('Cloud',self.p.sent[0][0])
    def test_the_tab_in_front_is_sent_too_and_both_are_named(self):
        self.p.answers=[{**OK,'also':[{'image_b64':OK['image_b64'],'url':'https://login.hospitalco.example/','tab':'front'}]}]
        self.shot()
        self.assertEqual(len(self.p.sent),2)
        self.assertIn('working in',self.p.sent[0][0]);self.assertIn('in front on the screen',self.p.sent[1][0])
    def test_a_closed_tab_is_tried_again_on_the_main_tab(self):
        self.p.answers=[{'ok':False,'kind':'tab_gone'},OK]
        self.assertEqual(self.shot()['sent'],1)
        self.assertEqual([r.get('tab') for r in self.p.runs],['TAB12345678',''])
    def test_a_photo_telegram_refuses_goes_as_a_file(self):
        self.p.answers=[OK];self.p.refuse_photo=True
        self.assertEqual(self.shot()['sent'],1);self.assertTrue(self.p.sent[0][1])
    def test_every_failure_says_why(self):
        cases=[({'ok':False,'kind':'screenshot_failed','failed':[{'tab':'working','url':'https://hospitalco.firstup.io/x','errors':['standard: Timeout 12000ms exceeded','direct: Chrome did not draw the page in time']}]},
                ['would not draw','firstup.io','Timeout 12000ms']),
               ({'ok':False,'kind':'home_offline'},['did not pick up','cloud browser']),
               ({'ok':False,'kind':'unconfirmed'},['no answer came back']),
               ({'ok':False,'kind':'vault_locked'},['vault sign-in is in progress']),
               ({'ok':False,'kind':'browser_closed'},['no longer open']),
               ({'ok':False,'kind':'odd_new_kind','error':'boom'},['odd_new_kind','boom'])]
        for answer,words in cases:
            with self.subTest(kind=answer['kind']):
                self.p.answers=[answer]
                with self.assertRaises(ValueError) as e:self.shot(privileged=True)
                for w in words:self.assertIn(w,str(e.exception))
                self.assertIn('Cloud',str(e.exception));self.assertNotIn('could not be taken or delivered',str(e.exception))
    def test_a_delivery_failure_says_why(self):
        class Down(ShotProvider):
            def telegram_photo(self,image,caption,as_document=False):raise RuntimeError('Telegram refused the picture (502: Bad Gateway)')
        self.b.provider=Down();self.b.provider.answers=[OK]
        with self.assertRaises(ValueError) as e:self.shot(privileged=True)
        self.assertIn('Telegram did not take it',str(e.exception));self.assertIn('502',str(e.exception))
    def test_failures_do_not_use_up_the_assistants_allowance(self):
        for _ in range(7):
            self.p.answers=[{'ok':False,'kind':'unconfirmed'}]
            with self.assertRaises(ValueError) as e:self.shot()
            self.assertNotIn('Six screenshots',str(e.exception))

if __name__=='__main__':unittest.main()

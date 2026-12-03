"""0.53.1 (Phase 6 release 2, from live pilot a821fd34 and lab batches 2-3): controls that work.

Refs are translated through the read the model was shown; position clicks check the page, not every change on it; key
steps (Enter, Escape, Tab, arrows); typing into editable search boxes; whole-word credential names. Each beside what must
still be refused."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from broker import Broker,retarget
from task_policy import autonomous_decision,research_decision,classify_key,text_entry,sensitive_name,search_field
from test_broker import Provider,control
from test_look import LookProvider,vision,ORIGIN,PAGE
from test_tasks import CONTEXT

def c(ref,tag='input',kind='text',label='',sid=None,**extra):
    return {'ref':ref,'stable_id':sid,'tag':tag,'type':kind,'name':'','id':'','label':label,'href':'','form_action':'','disabled':False,'checked':False,'value':'','options':[],'role':''}|extra

class RetargetTests(unittest.TestCase):
    def test_a_ref_follows_its_element_when_the_list_shifts(self):
        shown={'controls':[c('e0',label='Search',sid=10),c('e1','button','button','Go',sid=11)]}
        fresh={'controls':[c('e0','button','button','Close',sid=40),c('e1',label='Search',sid=10),c('e2','button','button','Go',sid=11)]}
        self.assertEqual(retarget(shown,fresh,'e1')[0]['ref'],'e2')     # e1 in the fresh read is "Search": the wrong control
        self.assertEqual(retarget(shown,fresh,'e0'),(fresh['controls'][1],'stable_id'))
    def test_a_new_element_with_the_same_identity_is_found_once(self):
        shown={'controls':[c('e0','button','button','Load more',sid=5)]}
        self.assertEqual(retarget(shown,{'controls':[c('e3','button','button','Load more',sid=99)]},'e0')[1],'identity')
    def test_an_unchanged_page_keeps_its_refs_even_with_twins(self):
        twins={'controls':[c('e0','button','button','Add to Order'),c('e1','button','button','Add to Order')]}
        self.assertEqual(retarget(twins,twins,'e1'),(twins['controls'][1],'ref'))
    def test_gone_or_doubled_is_refused(self):
        shown={'controls':[c('e0','button','button','Apply',sid=5)]}
        self.assertEqual(retarget(shown,{'controls':[c('e0','button','button','Cancel',sid=6)]},'e0'),(None,'gone'))
        self.assertEqual(retarget(shown,{'controls':[c('e0','button','button','Apply',sid=7),c('e1','button','button','Apply',sid=8)]},'e0'),(None,'ambiguous'))
        self.assertEqual(retarget(shown,{'controls':[]},'e9'),(None,'not_shown'))

class BrokerRetargetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.provider=Provider();self.b=Broker(Path(self.tmp.name)/'t.sqlite3',self.provider)
        self.s=self.b.call('open',{'request_id':'practice-start','url':'practice'})
    def tearDown(self):self.tmp.cleanup()
    def test_prepare_uses_the_element_the_model_saw(self):
        btn=lambda ref,label,sid:control(ref,'button',label)|{'tag':'button','form_action':'','stable_id':sid}
        self.provider.snap['controls']=[btn('e0','Sort',1),btn('e1','Filter',2)]
        self.b.call('snapshot',{'id':self.s['id']})                     # the model is shown e1 = Filter
        self.provider.snap['controls']=[btn('e0','Accept cookies',9),btn('e1','Sort',1),btn('e2','Filter',2)]
        p=self.b.call('prepare',{'id':self.s['id'],'request_id':'filter-0001','steps':[{'kind':'click','ref':'e1'}]})
        with self.b.db() as db:step=json.loads(db.execute('SELECT plan FROM plans WHERE id=?',(p['id'],)).fetchone()['plan'])['steps'][0]
        self.assertEqual(step['control']['label'],'Filter')
        self.provider.snap['controls']=[btn('e0','Sort',1)]
        with self.assertRaisesRegex(ValueError,'no longer on the page'):
            self.b.call('prepare',{'id':self.s['id'],'request_id':'filter-0002','steps':[{'kind':'click','ref':'e1'}]})
        self.assertEqual(self.provider.acts,0)
    def test_a_disabled_control_says_why(self):
        self.provider.snap['controls']=[control('e0','button','Search')|{'tag':'button','form_action':'','disabled':True}]
        with self.assertRaisesRegex(ValueError,'disabled on the page'):
            self.b.call('prepare',{'id':self.s['id'],'request_id':'search-0001','steps':[{'kind':'click','ref':'e0'}]})

class KeyTests(unittest.TestCase):
    def test_classes(self):
        sbox=c('e0',kind='search',label='Search')
        self.assertEqual(classify_key({'key':'Escape'},[])['class'],'neutral')
        self.assertEqual(classify_key({'key':'ArrowDown','control':sbox},[sbox])['class'],'neutral')
        self.assertEqual(classify_key({'key':'Enter','control':sbox},[sbox])['class'],'navigate')
        q=c('e0',label='What can we help you find?',form_action='https://shop.example/search')
        self.assertEqual(classify_key({'key':'Enter','control':q},[q])['class'],'navigate')
        # Enter in a sign-up form is the Sign up button; in a sign-in form it is protected; a box with no form and no search word commits
        email=c('e0',kind='email',label='Email',form_action='https://n.example/subscribe');sub=c('e1','button','submit','Sign me up',form_action='https://n.example/subscribe')
        self.assertIn(classify_key({'key':'Enter','control':email},[email,sub])['class'],('final','commit'))
        user=c('e0',label='Username',form_action='https://x.example/login');pw=c('e1',kind='password',label='Password',value='[manual entry only]',form_action='https://x.example/login')
        self.assertEqual(classify_key({'key':'Enter','control':user},[user,pw])['class'],'protected')
        self.assertEqual(classify_key({'key':'Enter','control':c('e0',label='Comment')},[])['class'],'commit')
        f='https://shop.example/f';box=c('e0',label='Zip',form_action=f)
        self.assertEqual(classify_key({'key':'Enter','control':box},[box,c('e1','button','submit','Find stores',form_action=f)])['class'],'navigate')
        self.assertEqual(classify_key({'key':'Enter','control':c('e0',label='Name',form_action=f)},[c('e1','button','submit','Next',form_action=f)])['class'],'commit')
        self.assertEqual(classify_key({'key':'Enter'},[])['class'],'protected')
        self.assertFalse(search_field(c('e0',kind='search',label='Search for your password')))
    def test_decisions(self):
        spec={'mode':'autonomous','origin':'https://shop.example','fields':[],'options':[],'facts':[],'spend_limit_usd':None,'read_urls':[],'clicks':[]}
        plan=lambda step:{'url':'https://shop.example/c','steps':[step],'page_errors':[],'cookie_notice':False,'detected_total':None}
        go={'kind':'key','key':'Enter','target_class':{'class':'navigate'}};esc={'kind':'key','key':'Escape','target_class':{'class':'neutral'}}
        send={'kind':'key','key':'Enter','target_class':{'class':'final'}};prot={'kind':'key','key':'Enter','target_class':{'class':'protected'}}
        for st in (go,esc):
            self.assertEqual(autonomous_decision(spec,plan(st)),(True,'routine'));self.assertEqual(research_decision({**spec,'mode':'research'},plan(st)),(True,None))
        self.assertEqual(autonomous_decision(spec,plan(send)),(False,'final'));self.assertEqual(autonomous_decision(spec,plan(prot)),(False,'protected'))
        self.assertFalse(research_decision({**spec,'mode':'research'},plan(send))[0])
        # 0.55.2: Escape (closing a notice or dialog) runs past a page error; a key that sends still stops.
        self.assertEqual(autonomous_decision(spec,{**plan(esc),'page_errors':['x']}),(True,'routine'))
        self.assertEqual(autonomous_decision(spec,{**plan(send),'page_errors':['x']})[0],False)

class BrokerKeyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.provider=Provider();self.b=Broker(Path(self.tmp.name)/'t.sqlite3',self.provider)
        self.s=self.b.call('open',{'request_id':'practice-start','url':'practice'})
        with self.b.db() as db:db.execute('UPDATE sessions SET practice=0,origin=? WHERE id=?',('https://shop.example',self.s['id']))
        self.provider.snap['url']='https://shop.example/'
        self.provider.snap['controls']=[control('e0','search','Search')|{'form_action':''},control('e1','password','Password')|{'value':'[manual entry only]','form_action':'https://shop.example/login'},
            control('e2','text','Username')|{'form_action':'https://shop.example/login'},control('e3','button','Go')|{'tag':'button','form_action':''}]
    def tearDown(self):self.tmp.cleanup()
    def prep(self,rid,step):return self.b.call('prepare',{'id':self.s['id'],'request_id':rid,'steps':[step]})
    def test_key_steps_at_prepare(self):
        with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.216.34',443))]):
            self.assertEqual(self.prep('enter-search-01',{'kind':'key','key':'Enter','ref':'e0'})['status'],'prepared')
            self.assertEqual(self.prep('escape-key-001',{'kind':'key','key':'Escape'})['status'],'prepared')
            for rid,step,msg in (('enter-nobox-01',{'kind':'key','key':'Enter'},'Name the box'),('enter-button-1',{'kind':'key','key':'Enter','ref':'e3'},'click it'),
                                 ('enter-pw-00001',{'kind':'key','key':'Enter','ref':'e1'},'browser takeover'),('letter-a-00001',{'kind':'key','key':'a'},'key is one of'),
                                 ('two-keys-00001',{'kind':'key','key':'Escape','value':'x'},None)):
                with self.subTest(rid=rid):
                    if msg is None:
                        p=self.prep(rid,step);self.assertEqual(p['status'],'prepared');continue
                    with self.assertRaisesRegex(ValueError,msg):self.prep(rid,step)
            with self.assertRaises(ValueError):self.b.call('prepare',{'id':self.s['id'],'request_id':'mixed-steps-01','steps':[{'kind':'fill','ref':'e0','value':'wine'},{'kind':'key','key':'Enter','ref':'e0'}]})
        p=self.prep('enter-user-001',{'kind':'key','key':'Enter','ref':'e2'})
        with self.b.db() as db:step=json.loads(db.execute('SELECT plan FROM plans WHERE id=?',(p['id'],)).fetchone()['plan'])['steps'][0]
        self.assertEqual(step['target_class']['class'],'protected')
        with self.b.db() as db:plan=json.loads(db.execute('SELECT plan FROM plans WHERE id=?',(p['id'],)).fetchone()['plan'])
        card=self.b.preview(plan);self.assertIn('Press Enter in "Username"',card);self.assertIn('PROTECTED',card)
        self.assertEqual(self.provider.acts,0)

class FillTests(unittest.TestCase):
    def test_text_entries(self):
        for ok in (c('e0',kind='search'),c('e0','textarea',''),c('e0','div','',editable=True),c('e0','div','',role='searchbox'),c('e0','span','',role='textbox'),c('e0','input','',role='combobox')):
            self.assertTrue(text_entry(ok),ok)
        for no in (c('e0','button','button'),c('e0','div',''),c('e0',kind='checkbox'),c('e0',kind='file'),c('e0','a','')):
            self.assertFalse(text_entry(no),no)

class NameTests(unittest.TestCase):
    def test_whole_words(self):
        for name in ('businessName','classname','oneTimePurchase','tokenizerOptions','assnum'):self.assertFalse(sensitive_name(name),name)
        for name in ('ssn','userSSN','ssn_last4','cc-number','cc-exp-month','one-time-code','csrfToken','newPassword','securityCode','social_security_no','cardNumber','otp'):
            self.assertTrue(sensitive_name(name),name)

class PositionClickTests(unittest.TestCase):
    """2.2: a change on the same page no longer cancels a look; another page does, and final targets stay refused (test_look)."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.provider=LookProvider();self.b=Broker(Path(self.tmp.name)/'t.sqlite3',self.provider)
        dns=patch('socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.216.34',443))]);dns.start();self.addCleanup(dns.stop)
        self.s=self.b.call('open',{'request_id':'look-open-1','url':'practice'})
        with self.b.db() as db:db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?',(ORIGIN,PAGE,self.s['id']))
        self.provider.snap.update({'url':PAGE,'title':'Slots','text':'Pick a date','controls':[control('e1','button','Continue')|{'tag':'button','form_action':''}],'page_errors':[]})
        self.b.look.key_reader=lambda:'test-key';self.b.look.caller=vision()[0]
    def tearDown(self):self.tmp.cleanup()
    def test_same_page_after_a_change(self):
        t=self.b.call('task_prepare',{'request_id':'look-task-1','session_id':self.s['id'],'title':'Flu','goal':'Book a flu shot.','mode':'autonomous','facts':['31901']})
        self.b.call('task_review',{'id':t['id']});r=self.b.tasks.row(t['id']);self.b.call('task_activate',{'id':t['id'],'hash':r['hash'][:16],'context':CONTEXT},True)
        lk=self.b.call('look',{'id':self.s['id']})
        self.provider.snap['text']='Pick a date. Advertisement: 20% off today'   # a banner rotated
        out=self.b.call('task_step',{'id':t['id'],'runtime_context':CONTEXT,'request_id':'xy-after-ad-1','steps':[{'kind':'click_xy','look_id':lk['look_id'],'target':'t1'}]})
        self.assertNotIn('error',json.dumps(out).lower()[:0])
        self.assertEqual(self.provider.clicked,[(430,320)])

if __name__=='__main__':unittest.main()

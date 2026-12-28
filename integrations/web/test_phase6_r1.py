"""0.53.0 (Phase 6 release 1, from live pilot a821fd34): three checks narrowed, and what must still be refused.

Each group has the steps that now run and, beside them, the steps that stay the owner's."""
import tempfile
import unittest
from pathlib import Path
from broker import Broker,url,https_address
from task_policy import autonomous_decision,research_decision,sends_protected,filter_tick,topic_link,typed_with_tick
from test_broker import Provider,control

SITE='https://shop.example'
LOGIN=SITE+'/account/login'

def c(ref='e9',tag='input',kind='text',label='',**extra):
    return {'ref':ref,'tag':tag,'type':kind,'name':'','id':'','label':label,'href':'','form_action':'','disabled':False,'checked':False,'value':'','options':[],'role':''}|extra

def password(**extra):return c('e0',kind='password',label='Password',value='[manual entry only]',**extra)
def link(label,href=SITE+'/page',**extra):return c(tag='a',kind='',label=label,href=href,**extra)
def button(label,kind='button',**extra):return c(tag='button',kind=kind,label=label,**extra)
def tick(label,**extra):return c(kind='checkbox',label=label,**extra)

def spec(**extra):
    return {'mode':'autonomous','origin':SITE,'fields':[],'options':[],'facts':[],'spend_limit_usd':None,'read_urls':[],'clicks':[]}|extra
def plan(step,url=SITE+'/collections/red-wine',**extra):
    return {'url':url,'steps':[step],'page_errors':[],'cookie_notice':False,'detected_total':None}|extra

class ProtectedFormTests(unittest.TestCase):
    """1.1: only a click that could send a protected field is refused."""
    def test_a_sign_in_box_in_the_header_no_longer_stops_the_rest_of_the_page(self):
        page=[password(form_action=LOGIN),c('e1',label='Email',form_action=LOGIN),button('Sign in',kind='submit',form_action=LOGIN)]
        for free in (link('Shipping rates'),button('Filter (1)'),button('Sort By'),button('Shoe Type',form_action=SITE+'/search'),
                     tick('Boys',form_action=SITE+'/search'),c(kind='submit',label='Search',form_action=SITE+'/search'),button('Business Membership')):
            self.assertFalse(sends_protected(free,page),free['label'])
    def test_everything_in_the_form_of_a_protected_field_stays_the_owners(self):
        pw=password(form_action=LOGIN)
        for held in (button('Sign in',kind='submit',form_action=LOGIN),button('Continue',form_action=LOGIN),button('Next',kind='submit',form_action=LOGIN),
                     tick('Remember me',form_action=LOGIN),c(kind='submit',label='Submit',form_action=LOGIN)):
            self.assertTrue(sends_protected(held,[pw,held]),held['label'])
    def test_a_card_field_marked_by_the_driver_counts_like_a_password(self):
        card=c('e0',label='Card number',value='[manual entry only]',form_action=SITE+'/pay')
        self.assertTrue(sends_protected(button('Place order',kind='submit',form_action=SITE+'/pay'),[card]))
        self.assertFalse(sends_protected(link('Return policy'),[card]))
    def test_a_close_button_works_even_inside_the_sign_in_dialog(self):
        pw=password(form_action=LOGIN)
        for label in ('Close','×','No thanks','Not now','Dismiss'):
            self.assertFalse(sends_protected(button(label,form_action=LOGIN),[pw]),label)
        # ...but a close-looking LINK to another page is not a close button, and a sign-in button is never one
        self.assertTrue(sends_protected(button('Sign in',form_action=LOGIN),[pw]))
    def test_protected_field_outside_any_form_holds_every_plain_button(self):
        pw=password()   # a script-built sign-in box: no <form>
        for held in (button('Continue'),button('Next'),button('Submit'),button('Verify'),button('Sign in'),button('Pay now'),c(kind='submit',label='Go'),
                     button('Save changes'),button('Change password'),button('Update'),button('Apply'),button('Search and sign in'),button('Results')):
            self.assertTrue(sends_protected(held,[pw]),held['label'])
        for free in (link('Help'),tick('In stock'),button('Search'),button('Sort by'),button('Filter (1)'),button('See 5,176 Results'),button('Search CVS'),button('Menu',haspopup='menu'),button('Reviews',role='tab'),
                     c(tag='select',kind='select-one',label='Country'),button('Close'),button('Sizes',combobox=True)):
            self.assertFalse(sends_protected(free,[pw]),free['label'])
    def test_a_named_group_other_than_the_sign_in_dialog_is_free(self):
        pw=password(group='Sign in')
        self.assertFalse(sends_protected(button('Show 12 results',group='Filters'),[pw]))
        self.assertTrue(sends_protected(button('Continue',group='Sign in'),[pw]))
        self.assertTrue(sends_protected(button('Continue'),[pw]),'no group name: not known to be elsewhere')
    def test_a_page_without_protected_fields_is_untouched(self):
        self.assertFalse(sends_protected(button('Continue'),[c(label='Name'),button('Continue')]))

class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.provider=Provider();self.b=Broker(Path(self.tmp.name)/'t.sqlite3',self.provider)
        self.s=self.b.call('open',{'request_id':'practice-start','url':'practice'})
    def tearDown(self):self.tmp.cleanup()
    def prepare(self,rid,steps):return self.b.call('prepare',{'id':self.s['id'],'request_id':rid,'steps':steps})
    def test_prepare_refuses_only_the_protected_form(self):
        self.provider.snap['controls']=[control('e0','password','Password')|{'value':'[manual entry only]','form_action':'about:blank#login'},
            control('e1','submit','Sign in')|{'tag':'button','form_action':'about:blank#login'},
            control('e2','button','Sort By')|{'tag':'button','form_action':''},
            control('e3','button','Continue')|{'tag':'button','form_action':'about:blank#login'}]
        self.assertEqual(self.prepare('sort-0001',[{'kind':'click','ref':'e2'}])['status'],'prepared')
        for ref,rid in (('e1','signin-0001'),('e3','continue-0001')):
            with self.assertRaises(ValueError) as e:self.prepare(rid,[{'kind':'click','ref':ref}])
        # 0.59.7: the refusal names the field and says no card can allow the press (it used to say only "payment forms ... browser takeover")
        for part in ('protected_field: "Continue" was not pressed','password box ("Password"','in the same form as this button','no card can allow it','/webtakeover '+self.s['id']):
            self.assertIn(part,str(e.exception))
        with self.assertRaises(ValueError):self.prepare('typepw-0001',[{'kind':'fill','ref':'e0','value':'hunter2'}])
        self.assertEqual(self.provider.acts,0)
    def test_a_tick_carries_what_it_would_travel_with(self):
        self.provider.snap['controls']=[control('e0','text','Promo code')|{'value':'SAVE10','form_action':'about:blank#f'},
            control('e1','checkbox','Red')|{'form_action':'about:blank#f'},control('e2','checkbox','White')|{'form_action':''}]
        with self.b.db() as db:
            for rid,ref in (('tick-0001','e1'),('tick-0002','e2')):
                p=self.prepare(rid,[{'kind':'click','ref':ref}])
                import json
                step=json.loads(db.execute('SELECT plan FROM plans WHERE id=?',(p['id'],)).fetchone()['plan'])['steps'][0]
                self.assertEqual(step['tick_context'],{'filled':1,'protected':False} if ref=='e1' else {'filled':0,'protected':False})

class FilterTickTests(unittest.TestCase):
    """1.2: a filter box is ticked without a card; a tick that agrees, pays, signs up or saves is still the owner's."""
    def decide(self,step,sp=None,**extra):return autonomous_decision(sp or spec(),plan(step,**extra))
    def test_filter_boxes_run(self):
        for label in ('United States (54)','Boys','Dell','4 stars & up','In stock','Tenured/Tenure Track','Vegetarian Tablets & Capsules 9 items, Form'):
            step={'kind':'click','control':tick(label),'tick_context':{'filled':0,'protected':False}}
            self.assertEqual(self.decide(step),(True,'routine'),label)
    def test_ticks_that_stay_with_the_owner(self):
        for label in ('I agree to the Terms of Use','Accept marketing','Email me offers','Subscribe to our newsletter','Sign me up','Remember me','Save my card',
                      'Add gift wrap','Add protection plan','Round up for charity','I certify the above is true','Make this my default address','Auto-renew',
                      'Text me updates','Same as billing','Yes'):
            step={'kind':'click','control':tick(label),'tick_context':{'filled':0,'protected':False}}
            self.assertFalse(self.decide(step)[0],label)
    def test_where_a_tick_is_never_a_filter(self):
        t=tick('Red');ctx={'filled':0,'protected':False}
        self.assertFalse(filter_tick(t,{'url':SITE+'/checkout/shipping'},{},ctx))
        self.assertFalse(filter_tick(t,{'url':SITE+'/cart'},{},ctx))
        self.assertTrue(filter_tick(t,{'url':SITE+'/c','detected_total':12.5},{},ctx))   # 0.59.14: a price on the page is no reason
        self.assertFalse(filter_tick(t,{'url':SITE+'/register'},{},ctx))
        self.assertFalse(filter_tick(t,{'url':SITE+'/c'},{'signup':True},ctx))
        self.assertFalse(filter_tick(t,{'url':SITE+'/c'},{},{'filled':1,'protected':False}),'travels with typed entries')
        self.assertFalse(filter_tick(t,{'url':SITE+'/c'},{},{'filled':0,'protected':True}),'shares a form with a protected field')
        self.assertFalse(filter_tick(tick('Red',form_action=SITE+'/f'),{'url':SITE+'/c'},{}),'in a form nobody read')
        self.assertTrue(filter_tick(t,{'url':SITE+'/c'},{}),'outside any form')
        self.assertFalse(filter_tick(tick('Paperless statements'),{'url':SITE+'/account/settings'},{'site_login':'shop'},ctx))
        self.assertFalse(filter_tick(tick('Red',described='This cannot be undone'),{'url':SITE+'/c'},{},ctx))
        self.assertFalse(filter_tick(c(kind='radio',label='Red'),{'url':SITE+'/c'},{},ctx),'only checkboxes')
    def test_search_words_in_the_filter_form_do_not_count_as_entries(self):
        f=SITE+'/search';t=tick('Red',form_action=f)
        self.assertEqual(typed_with_tick(t,[t,c(kind='search',label='Search',value='wine',form_action=f),c(label='Keywords',value='red',form_action=f)]),0)
        self.assertEqual(typed_with_tick(t,[t,c(label='Promo code',value='X',form_action=f),c(label='Other form',value='y',form_action=SITE+'/o')]),1)

class TopicLinkTests(unittest.TestCase):
    """1.3: a link that names a topic is navigation; pressing something that agrees, subscribes or removes is not."""
    def test_topic_links_are_followed(self):
        for label in ('Newsletter','Privacy Policy','Terms of Use','Marketing preferences explained'):
            step={'kind':'click','control':link(label),'target_class':{'class':'navigate','reasons':['link']}}
            self.assertEqual(autonomous_decision(spec(),plan(step)),(True,'routine'),label)
            self.assertEqual(research_decision(spec(mode='research'),plan(step)),(True,None),label)
    def test_what_is_still_a_consent_or_a_final_step(self):
        self.assertFalse(topic_link(link('Accept terms')));self.assertFalse(topic_link(link('I agree')));self.assertFalse(topic_link(link('Opt in to SMS')))
        self.assertFalse(topic_link(button('Newsletter')),'a button is not a link')
        self.assertFalse(topic_link(link('Newsletter',href='javascript:subscribe()')))
        self.assertFalse(topic_link(link('Newsletter',form_action=SITE+'/subscribe')))
        for step,why in (({'kind':'click','control':link('Accept terms')},'consent'),({'kind':'click','control':button('Newsletter')},'consent'),
                         ({'kind':'click','control':button('Subscribe',kind='submit',form_action=SITE+'/n')},'final'),
                         ({'kind':'click','control':link('Unsubscribe')},'destructive'),({'kind':'click','control':link('Remove')},'destructive'),
                         ({'kind':'click','control':link('Sign in')},'login')):
            self.assertEqual(autonomous_decision(spec(),plan(step)),(False,why),step['control']['label'])
        self.assertFalse(research_decision(spec(mode='research'),plan({'kind':'click','control':button('Accept all')}))[0])

class AddressTests(unittest.TestCase):
    """1.4: http:// of a public host is opened as https://; nothing else about addresses is relaxed."""
    def test_plain_http_is_upgraded(self):
        self.assertEqual(url(https_address('http://howstuffworks.com'),resolve=False),('https://howstuffworks.com','https://howstuffworks.com'))
        self.assertEqual(url(https_address('http://Example.com:80/a?b=1#c'),resolve=False),('https://example.com/a?b=1#c','https://example.com'))
    def test_what_is_still_refused(self):
        for bad in ('http://example.com:8080','http://user:pw@example.com','http://localhost/x','http://printer.local','ftp://example.com','http://mail.google.com',
                    'file:///etc/passwd','javascript:alert(1)','http://'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):url(https_address(bad),resolve=False)
    def test_a_private_address_is_refused_after_the_upgrade(self):
        with self.assertRaises(ValueError):url(https_address('http://10.0.0.1/'))
    def test_the_address_of_a_live_page_is_never_rewritten(self):
        with self.assertRaises(ValueError):url('http://example.com',resolve=False)
        for same in ('https://example.com/x','practice',None,'http://example.com:8080/','not an address'):
            self.assertEqual(https_address(same),same)

if __name__=='__main__':unittest.main()

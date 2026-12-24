import mail_test_env  # noqa: F401  (0.47.6: fixture owner settings, before the broker loads)
import importlib.util
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('broker',Path(__file__).with_name('broker.py'))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Fake:
    def __init__(self):
        self.sent=[]
        self.reviews=[]
        self.fail=False
        self.found=None
        self.icloud_ready=False
        self.copies=[]
        self.copy_fail=False
        self.icloud_sends=[]
        self.relay_features={'attachments','display_name','threading','outcomes','recipients50'}   # Dec 23: relay 3
    def gmail_ready(self): return True
    def icloud_send_ready(self): return self.icloud_ready
    def icloud_relay_features(self): return self.relay_features if self.icloud_ready else None
    def icloud_copy(self,raw,mid,kind,append):
        self.copies.append((kind,append))
        if self.copy_fail:raise TimeoutError()
        if getattr(self,'edited',False) and not append:raise RuntimeError('The mailbox copy changed. Do not overwrite or create another copy.')
        return {'folder':kind,'uid':'123','uidvalidity':'55','content_verified':True}
    def icloud_retire(self,receipt):
        self.retired=getattr(self,'retired',[])+[receipt['uid']]
        return {'changed':[receipt['uid']],'destination':'Deleted Messages','action':'trash','original_removed':True}
    def send_icloud(self,identifier,raw):
        self.icloud_sends.append(raw)
        if self.fail:raise TimeoutError()
        return {'status':'sent','receipt':{'id':identifier}}
    def icloud_send_status(self,identifier):
        return {'status':'sent','receipt':{'id':identifier}} if self.found else {'status':'send_uncertain'}
    def telegram(self,text): self.reviews.append(text)
    def send(self,raw):
        self.sent.append(raw)
        if self.fail: raise TimeoutError()
        return 'gmail-receipt'
    def reconcile(self,mid): return self.found

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.provider=Fake()
        self.b=m.Broker(Path(self.temp.name)/'test.db',self.provider)
        self.args={'request_id':'test-action-001','account':'gmail','to':['owner@example.com'],'cc':['copy@example.com'], 'bcc':['blind@example.com'],'subject':'Test subject','body':'Exact body\nline two'}
    def create(self):return self.b.call('create',self.args)
    def review(self):
        draft=self.create()
        self.b.call('review',{'id':draft['id']})
        return {'id':draft['id'],'hash':draft['hash']}
    def test_exact_immutable_draft_idempotency(self):
        a=self.create()
        self.assertEqual(a,self.create())
        self.args['body']='changed'
        with self.assertRaisesRegex(ValueError,'different content'):self.create()
    def test_no_model_approval_even_after_review(self):
        data=self.review()
        with self.assertRaisesRegex(ValueError,'authenticated Telegram'):self.b.call('send',data)
        self.assertEqual(self.provider.sent,[])
    def test_native_send_requires_review_and_matching_hash(self):
        draft=self.create()
        with self.assertRaisesRegex(ValueError,'fresh exact'):self.b.call('send',{'id':draft['id'],'hash':draft['hash']},True)
        data=self.review()
        with self.assertRaisesRegex(ValueError,'does not match'):self.b.call('send',{**data,'hash':'0'*16},True)
    def test_exact_mime_once_and_all_recipients_previewed(self):
        data=self.review()
        for field in ('to','cc','bcc'):
            self.assertIn(self.args[field][0],self.provider.reviews[0])
        self.assertIn(self.args['body'],self.provider.reviews[0])
        first=self.b.call('send',data,True)
        self.assertEqual(first['status'],'sent')
        again=self.b.call('send',data,True)
        self.assertEqual(len(self.provider.sent),1)
        self.assertTrue(again['already']); self.assertNotIn('already',first)   # 0.24.3 (B17): the replay is labelled
        msg=m.BytesParser(policy=m.email.policy.default).parsebytes(self.provider.sent[0])
        self.assertEqual(str(msg['subject']),self.args['subject'])
        self.assertEqual(msg.get_content().replace('\r\n','\n').rstrip('\n'),self.args['body'])
        self.assertEqual(str(msg['bcc']),'blind@example.com')
    def test_ambiguous_send_never_retried_and_can_reconcile(self):
        data=self.review()
        self.provider.fail=True
        self.assertEqual(self.b.call('send',data,True)['status'],'send_uncertain')
        self.b.call('send',data,True)
        self.assertEqual(len(self.provider.sent),1)
        self.provider.found='reconciled-id'
        self.assertEqual(self.b.call('get',{'id':data['id']})['status'],'sent')
    def test_expired_and_cancelled_reviews_cannot_send(self):
        data=self.review()
        with patch.object(m.time,'time',return_value=time.time()+1900):
            with self.assertRaisesRegex(ValueError,'fresh exact'):self.b.call('send',data,True)
        self.b.call('cancel',{'id':data['id']})
        with self.assertRaisesRegex(ValueError,'fresh exact'):self.b.call('send',data,True)
    def test_crash_sending_becomes_uncertain(self):
        data=self.review()
        with self.b.db() as db:db.execute("UPDATE drafts SET status='sending' WHERE id=?",(data['id'],))
        restarted=m.Broker(self.b.path,self.provider)
        self.assertEqual(restarted.call('send',data,True)['status'],'send_uncertain')
        self.assertFalse(self.provider.sent)
    def test_icloud_send_blocked(self):
        self.args['account']='icloud'
        draft=self.create()
        with self.assertRaisesRegex(ValueError,'iCloud sending'):self.b.call('review',{'id':draft['id']})
        with self.assertRaises(ValueError):self.b.call('send',{'id':draft['id'],'hash':draft['hash']},True)
    def test_native_icloud_copy_is_immutable_and_replayed_without_append(self):
        self.args['account']='icloud'
        d=self.create()
        a=self.b.call('save_icloud_draft',{'id':d['id']})
        b=self.b.call('save_icloud_draft',{'id':d['id']})
        self.assertEqual(a['status'],'saved')
        self.assertTrue(b['replayed'])
        self.assertEqual(self.provider.copies,[('Drafts',True)])
        self.assertFalse(self.provider.sent)
    def test_native_icloud_copy_uncertainty_never_reappends(self):
        self.args['account']='icloud'
        d=self.create();self.provider.copy_fail=True
        self.assertEqual(self.b.call('save_icloud_draft',{'id':d['id']})['status'],'copy_uncertain')
        self.assertEqual(self.b.call('save_icloud_draft',{'id':d['id']})['status'],'copy_uncertain')
        self.assertEqual(self.provider.copies,[('Drafts',True),('Drafts',False)])
    # 0.56.3 (Dec 7): what the owner is shown after a save, and the earlier version a new draft replaces.
    def test_saved_draft_shows_addresses_subject_and_other_drafts_to_the_same_people(self):
        self.args['account']='icloud'
        first=self.create()
        a=self.b.call('save_icloud_draft',{'id':first['id']})
        self.assertEqual(a['show_owner']['to'],self.args['to']);self.assertEqual(a['show_owner']['subject'],self.args['subject'])
        self.assertIn('say where you found it',a['show_note']);self.assertNotIn('other_drafts_in_mailbox',a)
        self.args.update(request_id='request-second-draft-0002',body='A second version of the same message, shorter.')
        second=self.create()
        b=self.b.call('save_icloud_draft',{'id':second['id']})
        self.assertEqual([x['id'] for x in b['other_drafts_in_mailbox']],[first['id']])
        self.assertIn('replaces=ID',b['other_drafts_note'])
    def test_a_replaced_draft_is_cancelled_and_its_unchanged_copy_moves_to_trash(self):
        self.args['account']='icloud'
        first=self.create();self.b.call('save_icloud_draft',{'id':first['id']})
        self.args.update(request_id='request-second-draft-0002',body='A second version of the same message, shorter.')
        second=self.create()
        out=self.b.call('save_icloud_draft',{'id':second['id'],'replaces':first['id']})
        self.assertEqual(out['status'],'saved')
        self.assertEqual(out['replaced']['mailbox_copy'],'moved to Deleted Messages');self.assertEqual(self.provider.retired,['123'])
        self.assertEqual(self.b.call('get',{'id':first['id']})['status'],'cancelled')
        self.assertNotIn('other_drafts_in_mailbox',self.b.call('save_icloud_draft',{'id':second['id']}))
        with self.assertRaisesRegex(ValueError,'active, unsent'):self.b.call('save_icloud_draft',{'id':second['id'],'replaces':first['id']})
    def test_a_copy_the_owner_edited_is_left_in_drafts(self):
        self.args['account']='icloud'
        first=self.create();self.b.call('save_icloud_draft',{'id':first['id']})
        self.args.update(request_id='request-second-draft-0002',body='A second version of the same message, shorter.')
        second=self.create();self.provider.edited=True
        out=self.b.call('save_icloud_draft',{'id':second['id'],'replaces':first['id']})
        self.assertIn('left in Drafts (The mailbox copy changed',out['replaced']['mailbox_copy'])
        self.assertFalse(getattr(self.provider,'retired',[]))
        self.assertIn('name both by subject',out['replaced']['tell_owner'])
    def test_replaces_must_be_an_earlier_version_to_the_same_people(self):
        self.args['account']='icloud'
        first=self.create();self.b.call('save_icloud_draft',{'id':first['id']})
        self.args.update(request_id='request-other-person-0003',to=['someone.else@example.org'])
        other=self.create()
        with self.assertRaisesRegex(ValueError,'different people'):self.b.call('save_icloud_draft',{'id':other['id'],'replaces':first['id']})
        with self.assertRaisesRegex(ValueError,'cannot replace itself'):self.b.call('save_icloud_draft',{'id':other['id'],'replaces':other['id']})
        self.assertEqual(self.provider.copies,[('Drafts',True)],'nothing was saved or moved')
        self.assertEqual(self.b.call('get',{'id':first['id']})['status'],'draft')
    def test_gmail_draft_cannot_be_saved_to_icloud(self):
        d=self.create()
        with self.assertRaises(ValueError):self.b.call('save_icloud_draft',{'id':d['id']})
        self.assertFalse(self.provider.copies)
    def test_icloud_send_requires_native_approval_and_verified_relay(self):
        self.args['account']='icloud';self.provider.icloud_ready=True
        data=self.review()
        with self.assertRaises(ValueError):self.b.call('send',data)
        self.assertEqual(self.b.call('send',data,True)['status'],'sent')
        self.b.call('send',data,True)
        self.assertEqual(len(self.provider.icloud_sends),1)
        self.assertEqual(self.provider.copies,[('Sent',True)])
    def test_icloud_ambiguous_send_reconciles_relay_record_without_retry(self):
        self.args['account']='icloud';self.provider.icloud_ready=True
        data=self.review();self.provider.fail=True
        self.assertEqual(self.b.call('send',data,True)['status'],'send_uncertain')
        self.b.call('send',data,True);self.assertEqual(len(self.provider.icloud_sends),1)
        self.provider.found=True
        self.assertEqual(self.b.call('get',{'id':data['id']})['status'],'sent')
        self.assertEqual(len(self.provider.icloud_sends),1)
    def test_icloud_sent_copy_failure_does_not_erase_smtp_receipt(self):
        self.args['account']='icloud';self.provider.icloud_ready=True
        data=self.review();self.provider.copy_fail=True
        result=self.b.call('send',data,True)
        self.assertEqual(result['status'],'sent')
        self.assertEqual(result['sent_copy']['status'],'copy_uncertain')
        self.assertTrue(result['receipt'])

    def test_telegram_review_limit_counts_surrogate_pairs(self):
        with self.assertRaisesRegex(ValueError,'too long'):
            m.normalize({**self.args,'body':'😀'*7000})   # mail 0.9.8: 4 review messages; 7,000 characters but 14,000 Telegram units

    def test_reject_header_injection_unknown_fields_and_deceptive_text(self):
        for key,value in [('to',['a@example.com\nBcc: bad@example.com']),('subject','Hello\nBcc: bad'),('body','test\u202e')]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):m.normalize({**self.args,key:value})
        with self.assertRaises(ValueError):m.normalize({**self.args,'approved':True})

if __name__=='__main__':unittest.main()

class ManageFake(Fake):
    def __init__(self):
        super().__init__();self.modify=True;self.gm=[];self.ic=[]
    def gmail_modify_ready(self):return self.modify
    def gmail_manage(self,ids,op):self.gm.append((tuple(ids),op));return ids
    def gmail_headers(self,i):return {'id':i,'from':'News <n@example.com>','subject':'Weekly','date':'Mon'}
    def icloud_manage(self,f,v,u,op):self.ic.append((f,v,tuple(u),op));return {'changed':u,'missing':[],'folder_name':'INBOX','action':op}
    def icloud_headers(self,f,v,u):return {'folder_name':'Junk','messages':[{'uid':x,'from':'Spam <s@x.com>','subject':'Win','date':'Tue'} for x in u if x!='9'],'missing':['9'] if '9' in u else []}

class ManageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=ManageFake();self.b=m.Broker(Path(self.temp.name)/'t.db',self.p)
        self.ic={'account':'icloud','folder_id':'f_0123456789abcdef','uidvalidity':'77','uids':['12','10','9']}
    def test_flags_and_junk_moves_apply_immediately_and_validate_selection(self):
        r=self.b.call('manage',{**self.ic,'action':'mark_read'});self.assertEqual(r['action'],'mark_read');self.assertEqual(self.p.ic[-1][2],('9','10','12'))
        r=self.b.call('manage',{'account':'gmail','action':'junk','message_ids':['18f3a2b4c5d6e7f8']});self.assertEqual(self.p.gm[-1],(('18f3a2b4c5d6e7f8',),'junk'))
        for bad in [{**self.ic,'action':'trash'},{**self.ic,'action':'delete'},{**self.ic,'action':'mark_read','uids':['0']},{**self.ic,'action':'mark_read','folder_id':'INBOX; DELETE'},
                    {'account':'gmail','action':'mark_read','message_ids':['../x']},{'account':'gmail','action':'mark_read','message_ids':[str(i)*12 for i in range(51)]}]:
            with self.assertRaises(ValueError):self.b.call('manage',bad)
        self.p.modify=False
        with self.assertRaisesRegex(ValueError,'modify permission'):self.b.call('manage',{'account':'gmail','action':'mark_read','message_ids':['18f3a2b4c5d6e7f8']})
    def test_trash_requires_owner_review_exact_hash_and_is_not_replayed(self):
        r=self.b.call('trash_request',self.ic);self.assertEqual(r['count'],2);self.assertFalse(r['changed'])
        review=self.p.reviews[-1];self.assertIn('MOVE TO TRASH REVIEW',review);self.assertIn('Spam <s@x.com> — Win',review);self.assertIn('Nothing is permanently deleted',review)
        line=[l for l in review.splitlines() if l.startswith('/mailtrash ')][0];_,ident,code=line.split()
        self.assertEqual(self.p.ic,[])
        with self.assertRaisesRegex(ValueError,'authenticated Telegram'):self.b.call('trash',{'id':ident,'hash':code})
        with self.assertRaisesRegex(ValueError,'does not match'):self.b.call('trash',{'id':ident,'hash':'0'*16},privileged=True)
        done=self.b.call('trash',{'id':ident,'hash':code},privileged=True);self.assertEqual(done['status'],'done')
        self.assertEqual(self.p.ic,[('f_0123456789abcdef','77',('10','12'),'trash')])
        again=self.b.call('trash',{'id':ident,'hash':code},privileged=True);self.assertTrue(again['replayed']);self.assertEqual(len(self.p.ic),1)
    def test_trash_review_expires(self):
        self.b.call('trash_request',{'account':'gmail','message_ids':['18f3a2b4c5d6e7f8']})
        _,ident,code=[l for l in self.p.reviews[-1].splitlines() if l.startswith('/mailtrash ')][0].split()
        with patch.object(m.time,'time',return_value=time.time()+3600):
            with self.assertRaisesRegex(ValueError,'expired'):self.b.call('trash',{'id':ident,'hash':code},privileged=True)
        self.assertEqual(self.p.gm,[])


class EmailLinkTests(unittest.TestCase):
    """0.38.0: the assistant sees each link's words and website; only the owner socket (the browser service) gets the address."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.provider=Fake()
        self.provider.icloud_links=lambda uid,v,f:{'uid':uid,'folder_id':f,'uidvalidity':v,'from':'Acmelab <noreply@email.acmelab.example>','subject':'Results','date':'Fri',
            'message-id':'<1@x>','from_address':'noreply@email.acmelab.example','authentication_results':['dmarc.icloud.com; dmarc=pass header.from=email.acmelab.example'],
            'links':[{'url':'https://click.email.acmelab.example/abc?token=SECRET','text':'Create My Account'},{'url':'https://www.myacmelab.example/','text':''}]}
        self.b=m.Broker(Path(self.temp.name)/'test.db',self.provider)
    def tearDown(self):self.temp.cleanup()
    def test_the_assistant_never_sees_the_address(self):
        out=self.b.call('icloud_links',{'uid':'42','uidvalidity':'55','folder_id':'inbox'})
        self.assertEqual([(x['n'],x['site']) for x in out['links']],[(1,'click.email.acmelab.example'),(2,'myacmelab.example')])
        self.assertNotIn('SECRET',str(out));self.assertIn('from_email',out['note'])
        with self.assertRaisesRegex(ValueError,'Only the browser service'):self.b.call('icloud_link',{'uid':'42','uidvalidity':'55','link':1})
    def test_the_owner_socket_gets_one_link_with_sender_and_authentication(self):
        out=self.b.call('icloud_link',{'uid':'42','uidvalidity':'55','link':1},privileged=True)
        self.assertEqual(out['link'],{'n':1,'url':'https://click.email.acmelab.example/abc?token=SECRET','text':'Create My Account'})
        self.assertEqual(out['from_address'],'noreply@email.acmelab.example');self.assertTrue(out['authentication_results'])
        with self.assertRaisesRegex(ValueError,'has 2 link'):self.b.call('icloud_link',{'uid':'42','uidvalidity':'55','link':3},privileged=True)


class RelayContract(unittest.TestCase):
    """0.9.3 (Nov 22): after the 0.47.7 rename every iCloud send was refused by the relay (Message-ID prefix) before it recorded
    anything, and the owner only ever saw "unconfirmed". The relay's own rules are applied here to what the broker sends, and a
    send the relay never recorded settles as not_sent."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.provider = Fake(); self.provider.icloud_ready = True
        self.b = m.Broker(Path(self.temp.name) / 'test.db', self.provider)
        self.args = {'request_id': 'relay-contract-01', 'account': 'icloud', 'to': ['amber@example.org'], 'cc': [], 'bcc': [],
                     'subject': 'Accommodation letter', 'body': 'Hi Amber,\nThank you.'}
    def review(self):
        d = self.b.call('create', self.args); self.b.call('review', {'id': d['id']}); return {'id': d['id'], 'hash': d['hash']}
    @unittest.skipUnless((Path(__file__).resolve().parents[1] / 'icloud-relay' / 'relay.py').is_file(), 'relay source not beside this copy')
    def test_message_id_is_what_the_relay_accepts(self):
        import importlib.util, base64, hashlib
        spec = importlib.util.spec_from_file_location('relay', Path(__file__).resolve().parents[1] / 'icloud-relay' / 'relay.py')
        relay = importlib.util.module_from_spec(spec); spec.loader.exec_module(relay)
        data = self.review()
        raw = self.b.row(data['id'])['raw']
        account = relay.ACCOUNT
        raw = raw.replace(m.ACCOUNTS['icloud'].encode(), account.encode())   # the relay's own sender, as configured on the VM
        raw = raw.replace(('@' + m.ACCOUNTS['icloud'].split('@')[1] + '>').encode(), ('@' + account.split('@')[1] + '>').encode())   # the relay's account domain (Dec 3)
        envelope, _ = relay.validate({'action': 'send', 'id': data['id'], 'raw': base64.b64encode(raw).decode(), 'sha256': hashlib.sha256(raw).hexdigest()})
        self.assertIn('amber@example.org', envelope)                    # (plus the owner's Bcc copy)
    def test_never_recorded_send_settles_as_not_sent_and_says_so(self):
        data = self.review(); self.provider.fail = True
        self.assertEqual(self.b.call('send', data, True)['status'], 'send_uncertain')
        with self.b.db() as db:
            self.assertIn('TimeoutError', db.execute('SELECT error FROM send_failures WHERE id=?', (data['id'],)).fetchone()['error'])
        self.provider.icloud_send_status = lambda i: {'status': 'not_recorded', 'receipt': None}
        self.assertEqual(self.b.call('get', {'id': data['id']})['status'], 'send_uncertain')        # too soon: not settled
        with self.b.db() as db:
            db.execute('UPDATE send_failures SET at=at-300 WHERE id=?', (data['id'],))
        got = self.b.call('get', {'id': data['id']})
        self.assertEqual(got['status'], 'not_sent'); self.assertIn('Confirmed NOT sent', got['note'])
        with self.assertRaises(ValueError):
            self.b.call('send', data, True)                                                          # this draft never sends
        self.assertEqual(len(self.provider.icloud_sends), 1)
    def test_a_recorded_send_is_never_settled_as_not_sent(self):
        data = self.review(); self.provider.fail = True
        self.b.call('send', data, True)
        with self.b.db() as db:
            db.execute('UPDATE send_failures SET at=at-300 WHERE id=?', (data['id'],))
        self.provider.icloud_send_status = lambda i: {'status': 'send_uncertain', 'receipt': None}
        self.assertEqual(self.b.call('get', {'id': data['id']})['status'], 'send_uncertain')


class WholeMessageReads(unittest.TestCase):
    """0.58.5 hotfix 4: offset reaches the reader for iCloud and for the other mailboxes; nothing else is accepted."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.provider = Fake(); self.seen = []
        self.provider.icloud = lambda **k: self.seen.append(('icloud', k)) or {'ok': True}
        reader = type('R', (), {'browse': lambda _s, **k: self.seen.append(('imap', k)) or {'ok': True}})()
        self.provider.imap_reader = lambda box: reader
        self.b = m.Broker(Path(self.temp.name) / 'test.db', self.provider)

    def tearDown(self):
        self.temp.cleanup()

    def test_offset_is_passed_through(self):
        self.b.call('icloud_read', {'uid': '5', 'uidvalidity': '55', 'folder_id': 'inbox', 'offset': 20000})
        self.assertEqual(self.seen[-1], ('icloud', {'uid': '5', 'uidvalidity': '55', 'folder_id': 'inbox', 'offset': 20000}))
        self.b.call('icloud_read', {'uid': '5', 'uidvalidity': '55'})
        self.assertEqual(self.seen[-1][1]['offset'], 0)
        self.b.call('imap_read', {'mailbox': 'gmail-x', 'uid': '5', 'uidvalidity': '55', 'offset': 40000})
        self.assertEqual(self.seen[-1][1]['offset'], 40000)

    def test_unknown_fields_are_still_refused(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            self.b.call('icloud_read', {'uid': '5', 'uidvalidity': '55', 'everything': True})
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            self.b.call('imap_attachments', {'mailbox': 'gmail-x', 'uid': '5', 'uidvalidity': '55', 'offset': 1})

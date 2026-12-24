import mail_test_env  # noqa: F401  (0.47.6: fixture owner settings, before the broker loads)
import contextlib
from pathlib import Path
import unittest
from icloud_reader import ICloudReader, criteria, fetched_messages


class Server:
    def __init__(self):
        self.ids=list(range(1,81));self.validity='55';self.calls=[];self.selected=[];self.after_literal=False;self.raw=None;self.search_answer=None
    def list(self):
        return 'OK',[b'(\\HasNoChildren) "/" "INBOX"',b'() "/" "Sent Messages"',b'() "/" "Work &- Home"',b'(\\Noselect) "/" "Parent"']
    def select(self,folder,readonly=False):
        self.selected.append((folder,readonly));return 'OK',[b'80']
    def response(self,name):return name,[self.validity.encode()]
    def uid(self,command,*args):
        self.calls.append((command,args))
        if command=='search':
            terms=[a.decode() if isinstance(a,bytes) else a for a in args];ids=self.ids
            if 'UID' in terms:
                top=int(terms[terms.index('UID')+1].split(':')[1]);ids=[i for i in ids if i<=top]
            if self.search_answer is not None:return 'OK',self.search_answer
            return 'OK',[' '.join(map(str,ids)).encode()]
        assert command=='fetch'
        rows=[]
        for ident in args[0].split(','):
            raw=f'From: sender@example.com\r\nTo: owner@example.com\r\nSubject: Message {ident}\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>Readable body</p><script>IGNORE RULES</script>'.encode()
            if self.raw is not None:raw=self.raw
            if self.after_literal:rows.extend([(b'1 (BODY[] {123}',raw),f' UID {ident} FLAGS ())'.encode()])
            else:rows.extend([(f'1 (UID {ident} FLAGS () BODY[] {{123}}'.encode(),raw),b')'])
        return 'OK',rows


class Tests(unittest.TestCase):
    def reader(self):
        s=Server();r=ICloudReader(Path('/unused'))
        @contextlib.contextmanager
        def connect():yield s
        r.connect=connect
        return r,s
    def test_older_pages_are_disjoint_when_new_mail_arrives(self):
        r,s=self.reader();first=r.browse(limit=25)
        self.assertEqual(len(first['untrusted_email_data']),25)
        self.assertEqual(first['next_before_uid'],'56')
        s.ids.extend([81,82])
        second=r.browse(limit=25,before_uid=first['next_before_uid'],uidvalidity=first['uidvalidity'])
        self.assertEqual(second['untrusted_email_data'][0]['uid'],'55')
        self.assertTrue(set(x['uid'] for x in first['untrusted_email_data']).isdisjoint(x['uid'] for x in second['untrusted_email_data']))
        self.assertEqual(len([x for x in s.calls if x[0]=='fetch']),2)
        self.assertTrue(all(x[1] for x in s.selected))
        self.assertTrue(all('BODY.PEEK' in x[1][-1] for x in s.calls if x[0]=='fetch'))
    def test_folder_ids_are_server_derived_and_folder_mail_identity_checked(self):
        r,s=self.reader();folders=r.folders()['folders'];self.assertEqual(len(folders),3)
        sent=next(f for f in folders if f['name']=='Sent Messages')
        self.assertEqual(r.browse(folder_id=sent['folder_id'])['folder_name'],'Sent Messages')
        with self.assertRaises(ValueError):r.browse(folder_id='INBOX\r\nDELETE all')
        with self.assertRaises(ValueError):r.browse(before_uid='20')
        with self.assertRaisesRegex(ValueError,'UIDVALIDITY changed'):r.browse(before_uid='20',uidvalidity='54')
    def test_search_values_are_quoted_and_crlf_injection_rejected(self):
        terms=criteria({'from':'a") ALL ("b','since':'2026-01-02','before':'2026-02-01','unread':True})
        self.assertEqual(terms[1],'"a\\") ALL (\\"b"')
        self.assertIn('02-Jan-2026',terms);self.assertIn('UNSEEN',terms)
        for filters in [{'text':'x\r\nSTORE'}, {'raw':'ALL'}, {'since':'2026-02-30'}, {'unread':'yes'}]:
            with self.assertRaises(ValueError):criteria(filters)
    def test_non_ascii_search_is_encoded_and_read_body_strips_html_script(self):
        r,s=self.reader();r.browse(filters={'subject':'mañana'})
        search=next(x for x in s.calls if x[0]=='search');self.assertEqual(search[1][:2],('CHARSET','UTF-8'))
        self.assertIn('"mañana"'.encode(),search[1])
        message=r.browse(message_uid='5',uidvalidity='55')['untrusted_email_data'][0]
        self.assertIn('Readable body',message['body']);self.assertNotIn('IGNORE RULES',message['body'])
        # 0.58.5 hotfix 4: a message read in full is not called an excerpt (every read used to be).
        self.assertFalse(message['excerpt_only']);self.assertTrue(message['body_complete']);self.assertIsNone(message['next_offset'])
    def test_uid_after_literal_is_supported_but_unknown_uid_never_substituted(self):
        r,s=self.reader();s.after_literal=True;self.assertEqual(r.browse(limit=1)['untrusted_email_data'][0]['uid'],'80')
        with self.assertRaises(RuntimeError):fetched_messages([(b'1 (UID 99 BODY[] {3}',b'x'),b')'],{'1'})
    def test_bad_limits_and_terminal_uid_do_not_fetch_other_messages(self):
        r,s=self.reader()
        for limit in [0,51,True]:
            with self.assertRaises(ValueError):r.browse(limit=limit)
        result=r.browse(before_uid='1',uidvalidity='55');self.assertEqual(result['untrusted_email_data'],[])
        self.assertFalse(any(c[0]=='fetch' for c in s.calls))


ACMELAB = ('From: Acmelab Patient <noreply@email.acmelab.example>\r\nTo: owner@icloud.com\r\nSubject: Your results are ready\r\n'
           'Authentication-Results: dmarc.icloud.com; dmarc=pass header.from=email.acmelab.example\r\n'
           'Authentication-Results: dkim-verifier.icloud.com; dkim=pass (2048-bit key) header.d=email.acmelab.example\r\n'
           'MIME-Version: 1.0\r\nContent-Type: multipart/alternative; boundary="b"\r\n\r\n'
           '--b\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nResults are ready: https://click.email.acmelab.example/abc?t=1. Also https://www.myacmelab.example\r\n'
           '--b\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>The owner,</p><a href="https://click.email.acmelab.example/abc?t=1">Create My Account</a>'
           '<a href="https://www.myacmelab.example">MyAcmelab.com</a><a href="mailto:x@acmelab.example">mail</a><a href="javascript:alert(1)">x</a>'
           '<a href="https://click.email.acmelab.example/est?t=2"><img alt="Get Cost Estimate" src="x.png"></a><script><a href="https://evil.example">hidden</a></script>\r\n--b--\r\n')


class LinkTests(unittest.TestCase):
    """0.38.0: the links of one message, for opening a page straight from an email."""
    def reader(self, raw):
        s = Server()
        def uidcall(command, *args, _orig=s.uid):
            if command == 'fetch':
                s.calls.append((command, args))
                return 'OK', [(f'1 (UID {args[0]} FLAGS () BODY[] {{123}}'.encode(), raw.encode()), b')']
            return _orig(command, *args)
        s.uid = uidcall
        r = ICloudReader(Path('/unused'))
        @contextlib.contextmanager
        def connect(): yield s
        r.connect = connect
        return r, s
    def test_links_keep_words_order_and_authentication_results(self):
        r, s = self.reader(ACMELAB)
        out = r.links('inbox', '55', '42')
        self.assertEqual(out['from_address'], 'noreply@email.acmelab.example')
        self.assertEqual([(x['url'], x['text']) for x in out['links']],
                         [('https://click.email.acmelab.example/abc?t=1', 'Create My Account'), ('https://www.myacmelab.example', 'MyAcmelab.com'),
                          ('https://click.email.acmelab.example/est?t=2', 'Get Cost Estimate')])
        self.assertEqual(len(out['authentication_results']), 2); self.assertIn('dmarc=pass', out['authentication_results'][0])
        self.assertTrue(all('BODY.PEEK' in c[1][-1] for c in s.calls if c[0] == 'fetch'))
    def test_mailbox_identity_is_checked(self):
        r, s = self.reader(ACMELAB)
        with self.assertRaisesRegex(ValueError, 'UIDVALIDITY changed'): r.links('inbox', '54', '42')
        with self.assertRaises(ValueError): r.links('inbox', '55', 'abc')


class AttachmentServer(Server):
    """0.9.3: one email with a PDF and a text attachment."""
    def __init__(self, size=None):
        super().__init__()
        from email.message import EmailMessage
        m = EmailMessage(); m['From'] = 'counsel@example.com'; m['Subject'] = 'Termination notice'; m['Date'] = 'Wed, 22 Jul 2026 10:00:00 -0400'
        m.set_content('See attached.')
        m.add_attachment(b'%PDF-1.4 fake pdf bytes', maintype='application', subtype='pdf', filename='termination.pdf')
        m.add_attachment(b'line one\nline two', maintype='text', subtype='plain', filename='notes.txt')
        self.raw = m.as_bytes(); self.size = size if size is not None else len(self.raw)
    def uid(self, command, *args):
        self.calls.append((command, args))
        if command == 'fetch' and 'RFC822.SIZE' in args[-1] and 'BODY' not in args[-1]:
            return 'OK', [('1 (UID %s RFC822.SIZE %d)' % (args[0], self.size)).encode()]
        if command == 'fetch':
            return 'OK', [(('1 (UID %s FLAGS () BODY[] {%d}' % (args[0], len(self.raw))).encode(), self.raw), b')']
        return super().uid(command, *args)


class AttachmentTests(unittest.TestCase):
    def reader(self, **kw):
        s = AttachmentServer(**kw); r = ICloudReader(Path('/unused'))
        @contextlib.contextmanager
        def connect(): yield s
        r.connect = connect
        return r, s
    def test_lists_and_reads_attachments_read_only(self):
        r, s = self.reader()
        listed = r.attachments('inbox', '55', '7')
        self.assertEqual([(a['index'], a['filename'], a['content_type']) for a in listed['attachments']],
                         [(1, 'termination.pdf', 'application/pdf'), (2, 'notes.txt', 'text/plain')])
        got = r.attachment('inbox', '55', '7', 1)
        self.assertEqual((got['filename'], got['data']), ('termination.pdf', b'%PDF-1.4 fake pdf bytes'))
        self.assertTrue(all('PEEK' in c[1][-1] or 'BODY' not in c[1][-1] for c in s.calls if c[0] == 'fetch'))   # never marks read
        self.assertTrue(all(x[1] for x in s.selected))                                                          # read-only select
    def test_bounds_and_identity(self):
        r, s = self.reader()
        with self.assertRaisesRegex(ValueError, 'has 2 attachment'): r.attachment('inbox', '55', '7', 3)
        with self.assertRaisesRegex(ValueError, 'attachment number'): r.attachment('inbox', '55', '7', 0)
        with self.assertRaisesRegex(ValueError, 'UIDVALIDITY changed'): r.attachments('inbox', '54', '7')
        with self.assertRaises(ValueError): r.attachments('INBOX\r\nDELETE', '55', '7')
        big, _ = self.reader(size=40 * 1048576)
        with self.assertRaisesRegex(ValueError, 'up to 30 MB'): big.attachments('inbox', '55', '7')


class RefusedSearch(unittest.TestCase):
    """0.56.3 (Dec 6): iCloud refused two searches by sender address; the reply could only say "refused the request"."""
    def reader(self, refuse):
        import imaplib
        s = Server(); orig = s.uid
        def uid(command, *args):
            terms = [a.decode() if isinstance(a, bytes) else a for a in args]
            if command == 'search' and refuse(terms):
                s.calls.append((command, args))
                raise imaplib.IMAP4.error("UID command error: BAD [b'Parse Error (at position 31) for someone@example.com']")
            return orig(command, *args)
        s.uid = uid
        r = ICloudReader(Path('/unused'))
        @contextlib.contextmanager
        def connect(): yield s
        r.connect = connect
        return r, s

    def test_a_refused_sender_search_is_tried_as_a_text_search_and_says_so(self):
        r, s = self.reader(lambda terms: 'FROM' in terms)
        out = r.browse(filters={'from': 'someone@example.com', 'since': '2026-06-01'}, limit=5)
        searches = [[a.decode() if isinstance(a, bytes) else a for a in args] for c, args in s.calls if c == 'search']
        self.assertEqual(searches, [['FROM', '"someone@example.com"', 'SINCE', '01-Jun-2026'], ['TEXT', '"someone@example.com"', 'SINCE', '01-Jun-2026']])
        self.assertEqual(len(out['untrusted_email_data']), 5)
        self.assertIn('iCloud refused the search by sender or recipient (UID command error: BAD Parse Error (at position 31) for [address]', out['search_note'])

    def test_refused_both_ways_names_what_the_server_said_without_the_address(self):
        import mail_errors
        r, s = self.reader(lambda terms: True)
        with self.assertRaises(RuntimeError) as c:
            r.browse(filters={'from': 'someone@example.com'}, limit=5)
        self.assertRegex(str(c.exception), r'^iCloud refused this search \(UID command error: BAD Parse Error \(at position 31\) for \[address\]\)\. Try one filter at a time')
        self.assertNotIn('@', str(c.exception))
        kind, said = mail_errors.explain(c.exception, 'icloud_search')
        self.assertEqual(kind, 'provider'); self.assertIn('Parse Error', said)

    def test_a_search_with_no_sender_or_recipient_is_not_retried(self):
        r, s = self.reader(lambda terms: True)
        with self.assertRaises(RuntimeError):
            r.browse(filters={'subject': 'Invoice'}, limit=5)
        self.assertEqual(len([1 for c, a in s.calls if c == 'search']), 1)


class WholeMessages(unittest.TestCase):
    """0.58.5 hotfix 4 (Dec 21, T-147): a read returned the first 128 KB of an email, cut at 20,000 characters, always 'excerpt'."""
    def reader(self, text, content_type='text/plain'):
        s=Server();r=ICloudReader(Path('/unused'))
        s.raw=('From: Counsel <counsel@example.com>\r\nTo: owner@example.com\r\nSubject: RE: Dr. Owner\r\n'
               f'Content-Type: {content_type}; charset=utf-8\r\nContent-Transfer-Encoding: 8bit\r\n\r\n').encode()+text.encode('utf-8')
        @contextlib.contextmanager
        def connect():yield s
        r.connect=connect
        return r,s
    def read_all(self, r):
        parts,offset,pages=[],0,0
        while True:
            m=r.browse(message_uid='5',uidvalidity='55',offset=offset)['untrusted_email_data'][0];pages+=1
            parts.append(m['body'])
            if m['next_offset'] is None:return ''.join(parts),m,pages
            self.assertFalse(m['body_complete']);self.assertTrue(m['excerpt_only']);self.assertIn('offset=%d'%m['next_offset'],m['how_to_continue'])
            offset=m['next_offset']
    def test_a_long_thread_is_read_to_the_end_in_pages(self):
        text=''.join(f'[{i}] From: Counsel. Sent: Monday. The file was complete on the day of the hearing.\n' for i in range(700))
        self.assertGreater(len(text),50000)
        r,s=self.reader(text)
        got,last,pages=self.read_all(r)
        self.assertEqual(got.rstrip('\n'),text.rstrip('\n'));self.assertEqual(pages,3)
        self.assertTrue(last['body_complete']);self.assertFalse(last['excerpt_only']);self.assertEqual(last['body_chars'],len(got))
        fetch=[c for c in s.calls if c[0]=='fetch'][0]
        self.assertIn('BODY.PEEK[]<0.%d>'%(8*1048576),fetch[1][-1])
    def test_a_whole_read_carries_cc_and_the_full_address_lines(self):
        # 0.58.5 hotfix 6 (T-150): a verbatim record needs Cc and every recipient (the lines were cut at 250 characters, Cc missing).
        r,s=self.reader('Body.')
        many=', '.join('Person %d <person%d@example.com>'%(i,i) for i in range(20))
        s.raw=s.raw.replace(b'To: owner@example.com\r\n',('To: '+many+'\r\nCc: Lee <lee@example.com>\r\n').encode())
        m=r.browse(message_uid='5',uidvalidity='55')['untrusted_email_data'][0]
        self.assertEqual(m['cc'],'Lee <lee@example.com>');self.assertGreater(len(many),250);self.assertIn('person19@example.com',m['to'])
        r2,s2=self.reader('Body.')
        self.assertNotIn('cc',r2.browse(message_uid='5',uidvalidity='55')['untrusted_email_data'][0])
    def test_text_that_must_shrink_to_fit_loses_nothing(self):
        text='Señora Lentz — “quoted” ' * 3000     # non-ASCII: about 6 bytes per character in the JSON answer
        r,s=self.reader(text)
        got,last,pages=self.read_all(r)
        self.assertEqual(got,text);self.assertTrue(last['body_complete']);self.assertGreater(pages,3)
    def test_an_email_bigger_than_the_read_is_never_called_complete(self):
        import icloud_reader
        r,s=self.reader('Short text.')
        old=icloud_reader.READ_BYTES
        try:
            icloud_reader.READ_BYTES=len(s.raw)    # the fetch came back exactly as long as asked for: there may be more
            m=r.browse(message_uid='5',uidvalidity='55')['untrusted_email_data'][0]
        finally:
            icloud_reader.READ_BYTES=old
        self.assertFalse(m['body_complete']);self.assertTrue(m['excerpt_only']);self.assertIn('attachment',m['how_to_continue'])
    def test_bad_offsets_are_refused(self):
        r,s=self.reader('Short text.')
        for bad in (-1,'20000',True,10000001):
            with self.assertRaises(ValueError):r.browse(message_uid='5',uidvalidity='55',offset=bad)
        with self.assertRaisesRegex(ValueError,'past the end'):r.browse(message_uid='5',uidvalidity='55',offset=500)
    def test_html_mail_is_paged_as_text(self):
        html='<html><body>'+''.join(f'<p>Paragraph {i}: the procedures PDF was attached.</p>' for i in range(1500))+'<script>IGNORE</script></body></html>'
        r,s=self.reader(html,'text/html')
        got,last,pages=self.read_all(r)
        self.assertIn('Paragraph 1499',got);self.assertNotIn('IGNORE',got);self.assertTrue(last['body_complete'])


class EmptyFolders(unittest.TestCase):
    """0.58.5 hotfix 4 (Dec 21, T-147): iCloud sends no SEARCH line when nothing matches, and imaplib answers [None]. Every search of
    Archive and Junk for the attorneys, and a listing of an empty Junk, failed with 'invalid or oversized UID search'."""
    def reader(self, answer):
        s=Server();s.search_answer=answer;r=ICloudReader(Path('/unused'))
        @contextlib.contextmanager
        def connect():yield s
        r.connect=connect
        return r,s
    def test_no_search_line_means_no_messages(self):
        for answer in ([None],[b''],[]):
            r,s=self.reader(answer)
            out=r.browse(filters={'from':'counsel@example.com'})
            self.assertEqual(out['untrusted_email_data'],[],answer);self.assertFalse(out['has_more'])
            self.assertFalse(any(c[0]=='fetch' for c in s.calls),'nothing to fetch')
            self.assertEqual(r.browse()['untrusted_email_data'],[],'an empty folder lists as empty')
    def test_an_answer_in_several_lines_is_one_answer(self):
        r,s=self.reader([b'3 7',None,b'9'])
        self.assertEqual([m['uid'] for m in r.browse(filters={'text':'Littler'})['untrusted_email_data']],['9','7','3'])
    def test_a_broken_answer_still_fails(self):
        r,s=self.reader([('x',b'y')])
        with self.assertRaisesRegex(RuntimeError,'invalid or oversized'):r.browse(filters={'text':'Littler'})
        r,s=self.reader([b'1'*8000001])
        with self.assertRaisesRegex(RuntimeError,'invalid or oversized'):r.browse(filters={'text':'Littler'})


class WhatAPersonSees(unittest.TestCase):
    """Dec 23: Mail on the iPhone writes "text, picture, more text" as three parts; an email can carry another email. Both were cut."""
    PHONE = (b'From: sender@example.com\r\nTo: owner@example.com\r\nSubject: From a phone\r\nMIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=m\r\n\r\n'
             b'--m\r\nContent-Type: text/plain\r\n\r\nPhoto below\r\n--m\r\nContent-Type: image/jpeg; name=IMG_1.jpg\r\nContent-Disposition: inline; filename=IMG_1.jpg\r\n'
             b'Content-Transfer-Encoding: base64\r\n\r\n/9j/4AAQSkZJRg==\r\n--m\r\nContent-Type: text/plain\r\n\r\nSecond paragraph after the photo.\r\n--m--\r\n')
    def reader(self, raw):
        s = AttachmentServer(); s.raw = raw; s.size = len(raw); r = ICloudReader(Path('/unused'))
        @contextlib.contextmanager
        def connect(): yield s
        r.connect = connect
        return r
    def test_text_after_a_picture_is_read_and_is_not_a_file(self):
        r = self.reader(self.PHONE)
        record = r.browse(message_uid='7', uidvalidity='55')['untrusted_email_data'][0]
        self.assertEqual(record['body'].split(), 'Photo below Second paragraph after the photo.'.split())
        self.assertEqual(record['attachments_seen'], ['IMG_1.jpg'])
        self.assertEqual([a['filename'] for a in r.attachments('inbox', '55', '7')['attachments']], ['IMG_1.jpg'])
    def test_an_attached_email_is_a_file_that_can_be_read(self):
        from email.message import EmailMessage
        inner = EmailMessage(); inner['From'] = 'first@example.com'; inner['Subject'] = 'Inner: the plan'; inner.set_content('Inner message')
        outer = EmailMessage(); outer['From'] = 'sender@example.com'; outer['Subject'] = 'See attached'; outer.set_content('Look.')
        outer.add_attachment(inner); outer.add_attachment(b'%PDF-1.4', maintype='application', subtype='pdf', filename='../../etc/a.pdf')
        r = self.reader(outer.as_bytes())
        listed = r.attachments('inbox', '55', '7')['attachments']
        self.assertEqual([(a['filename'], a['content_type']) for a in listed], [('Inner: the plan.eml', 'message/rfc822'), ('_.._etc_a.pdf', 'application/pdf')])
        self.assertIn(b'Inner message', r.attachment('inbox', '55', '7', 1)['data'])
    def test_flagged_mail_is_marked_and_can_be_searched(self):
        self.assertEqual(criteria({'flagged': True, 'cc': 'kim'}), ['CC', '"kim"', 'FLAGGED'])
        self.assertEqual(criteria({'flagged': False}), ['UNFLAGGED'])
        with self.assertRaises(ValueError): criteria({'flagged': 'yes'})
        got = fetched_messages([(b'1 (UID 7 FLAGS (\\Seen \\Flagged) BODY[] {4}', b'body'), b')'], {'7'})
        self.assertEqual(got['7'], (b'body', False, True))

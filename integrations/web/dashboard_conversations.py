"""Conversations on the dashboard (v0.4.0 plan, MA-05): talk to PROCURATOR-X and to each approved Master Run from the browser.

The same ordered conversations as /x and /xrun in Telegram (conversations.py). This page only reads and appends:

  * The list (/conversations): the owner's X conversation first, then the runs, newest first; a search over titles, runs,
    projects and the words of the turns; a "new" marker for answers since the owner last looked.
  * One conversation (/conversations/<id>, /conversations/x, /conversations/run/<job>): its turns, the add-on's own header
    (for a run: repository, last report, whether the builder is working, an open question; dashboard.conversation hook), the
    owner's message box, "What changed?" (deterministic: no model call) and Archive.
  * A message is stored at once as the owner's turn in the conversation the page names and answered by the gateway in that
    conversation's own session (conversations.post, conv_posts_wait). The page asks for its own conversation's turns by ID:
    an answer can never appear in another conversation, whichever tab the owner looks at meanwhile.
  * The browser gives each message a request ID and keeps it with the draft until the server has it, so a second click, a
    reload or a dropped connection sends it once.
  * A run's page never creates its conversation: only an approved run has one (PROCURATOR-X makes it). The X conversation is
    made the first time it is opened, when an installed add-on brings it.

Owner-only like every dashboard page: a signed-in session, and for every change the session's CSRF token (dashboard.py). Turn
text is data and is escaped (or set as text) wherever it is shown. Nothing here calls a model, a builder or the network.
"""
import json
import re
import time

import addons as ADD
import dashboard_assets as A

esc = A.esc
ROOT = '/assistant/dashboard'
THREAD = re.compile(r'^[0-9a-f]{16}$')
JOB = re.compile(r'^[A-Za-z0-9._:-]{1,80}$')
SHOWN = 200          # turns a conversation page shows at first (the newest); the rest by "Earlier"
OFF = 'Conversations are off on this server. To turn them on: sudo procurator features on conversations (and shared_recall, so they share context).'

CSS = '''
.convlist{list-style:none;margin:0;padding:0}.convlist li{padding:10px 0;border-top:1px solid var(--line,#e5e5e5);display:flex;gap:10px;flex-wrap:wrap;align-items:baseline}
.convlist li:first-child{border-top:0}.convlist a.t{font-weight:600}.convlist .new{background:#1d4ed8;color:#fff;border-radius:9px;padding:0 7px;font-size:12px}
.turns{list-style:none;margin:12px 0;padding:0;max-height:60vh;overflow-y:auto}.turns li{margin:8px 0;padding:8px 10px;border-radius:8px;background:var(--soft,#f4f4f5)}
.turns li.owner{background:#e8efff;margin-left:12%}.turns li.agent{margin-right:12%}.turns li.system{font-style:italic}
.turns .who{font-weight:600;margin-right:8px}.turns time{font-size:12px;opacity:.75}.turns .body{white-space:pre-wrap;word-wrap:break-word;margin-top:4px}
.turns .state{font-size:12px;margin-top:4px}.convbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
#conv-form textarea{width:100%;box-sizing:border-box;min-height:70px}.convhead{margin:8px 0}.convhead dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px;margin:0}
.convhead dt{opacity:.75}.convhead dd{margin:0}#conv-changes ul{margin:6px 0 0 18px;padding:0}
'''

JS = r'''
(()=>{
const box=document.getElementById('conv');if(!box)return;
const tid=box.dataset.thread,agent=box.dataset.agent||'';
const log=document.getElementById('conv-log'),state=document.getElementById('conv-state'),form=document.getElementById('conv-form'),text=document.getElementById('conv-text');
let last=Number(box.dataset.after||0),timer=null,busy=false;
const KEY='procurator-conv-draft:'+tid;
const posts={};
const LABEL={queued:'Waiting for the answer…',answered:'Answered',failed:'No answer',not_run:'Not run'};
function stamp(ts){try{return new Date(ts*1000).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});}catch{return '';}}
function who(t){return t.speaker==='owner'?'You':t.speaker==='agent'?agent:'PROCURATOR';}
function stateOf(seq){const p=Object.values(posts).find(x=>x.seq===seq);return p?p:null;}
function addTurn(t){
 if(log.querySelector('li[data-seq="'+t.seq+'"]'))return;
 const li=document.createElement('li');li.className='turn '+t.speaker;li.dataset.seq=t.seq;
 const w=document.createElement('span');w.className='who';w.textContent=who(t);
 const tm=document.createElement('time');tm.textContent=stamp(t.ts);
 const b=document.createElement('div');b.className='body';b.textContent=t.body;
 li.append(w,tm,b);
 if(t.speaker==='owner'){const s=document.createElement('div');s.className='state';s.setAttribute('aria-live','polite');li.append(s);}
 log.append(li);
}
function showStates(){
 let waiting=0;
 for(const p of Object.values(posts)){
  const li=log.querySelector('li[data-seq="'+p.seq+'"] .state');if(!li)continue;
  li.textContent=p.state==='answered'?'':(LABEL[p.state]||p.state)+(p.note&&p.state!=='queued'?' — '+p.note:'');
  if(p.state==='queued')waiting++;
 }
 state.textContent=waiting?agent+' is answering…':'';
 return waiting;
}
async function pull(){
 if(busy)return;busy=true;
 try{
  const r=await api('/conversations/'+tid+'?after='+last);
  for(const t of r.turns||[]){addTurn(t);last=Math.max(last,t.seq);}
  for(const p of r.posts||[])posts[p.request_id]=p;
  const waiting=showStates();
  if((r.turns||[]).length){log.scrollTop=log.scrollHeight;api('/conversations/'+tid+'/seen','POST',{seq:last}).catch(()=>{});}
  schedule(waiting?3000:15000);
 }catch(e){state.textContent=String(e.message||e);schedule(20000);}
 finally{busy=false;}
}
function schedule(ms){clearTimeout(timer);if(document.hidden)return;timer=setTimeout(pull,ms);}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)pull();});
function rid(){const a=new Uint8Array(16);crypto.getRandomValues(a);return [...a].map(x=>x.toString(16).padStart(2,'0')).join('');}
function draft(){try{return JSON.parse(sessionStorage.getItem(KEY)||'null');}catch{return null;}}
function keep(d){try{d?sessionStorage.setItem(KEY,JSON.stringify(d)):sessionStorage.removeItem(KEY);}catch{}}
const d0=draft();if(d0&&d0.text&&text&&!text.value)text.value=d0.text;
if(form)form.addEventListener('submit',async e=>{
 e.preventDefault();
 const body=text.value.trim();if(!body)return;
 let d=draft();if(!d||d.text!==body)d={rid:rid(),text:body};keep(d);
 const btn=form.querySelector('button');btn.disabled=true;
 try{
  const r=await api('/conversations/'+tid+'/post','POST',{text:body,request_id:d.rid});
  keep(null);text.value='';posts[r.request_id]=r;state.textContent=agent+' is answering…';
  await pull();
 }catch(err){say(document.getElementById('msg'),String(err.message||err),'bad');}
 finally{btn.disabled=false;text.focus();}
});
const ch=document.getElementById('conv-changes-btn');
if(ch)ch.addEventListener('click',async()=>{
 const out=document.getElementById('conv-changes');
 try{const r=await api('/conversations/'+tid+'/changes?since_seq='+(box.dataset.seenSeq||0)+'&since_ts='+(box.dataset.seenTs||0));out.innerHTML=r.changes_html;out.hidden=false;out.focus();}
 catch(err){say(document.getElementById('msg'),String(err.message||err),'bad');}
});
log.scrollTop=log.scrollHeight;
if(last)api('/conversations/'+tid+'/seen','POST',{seq:last}).catch(()=>{});
pull();
})();
'''


def _ago(ts, now):
    if not ts:
        return ''
    s = max(0, int(now - ts))
    if s < 60:
        return 'just now'
    if s < 3600:
        return '%d min ago' % (s // 60)
    if s < 86400:
        return '%d h ago' % (s // 3600)
    return '%d days ago' % (s // 86400)


def _spans(parts):
    """Short facts side by side, each its own element (so each is one phrase for the page's language)."""
    return ' · '.join('<span>%s</span>' % esc(p) for p in parts)


class ConversationViews:
    # ---- helpers -----------------------------------------------------------------------------------------------------
    def _conv(self):
        c = getattr(self.broker, 'conversations', None)
        if c is None:
            raise ValueError('This PROCURATOR has no conversations.')
        return c

    def conv_roles(self):
        """The roles the dashboard offers: what an installed add-on brings (x, run)."""
        return ADD.conversation_roles_offered()

    @staticmethod
    def conv_agent(t):
        if t['role'] == 'x':
            return 'PROCURATOR-X'
        return 'Run ' + (t.get('title') or t.get('job_key') or '')[:80]

    def conv_seen(self, tid):
        v = self.sessions.get('conv_seen:' + tid) or {}
        return {'seq': int(v.get('seq') or 0), 'ts': float(v.get('ts') or 0)} if isinstance(v, dict) else {'seq': 0, 'ts': 0.0}

    def _thread_for(self, rest):
        """/conversations/<id>, /conversations/x or /conversations/run/<job>: the thread, or a ValueError saying why not."""
        c = self._conv()
        owner = c.box_owner
        if rest == '/conversations/x':
            if 'x' not in self.conv_roles():
                raise ValueError('No add-on on this server brings a PROCURATOR-X conversation.')
            return c.ensure_thread(owner, 'x', title='PROCURATOR-X')
        m = re.fullmatch(r'/conversations/run/([A-Za-z0-9._:-]{1,80})', rest)
        if m:
            t = c.find_thread(owner, 'run', m.group(1))
            if not t:
                raise ValueError('This run has no conversation. A Master Run gets one when you approve it.')
            return t
        m = re.fullmatch(r'/conversations/([0-9a-f]{16})', rest)
        if m:
            with c.db() as db:
                row = c._owned(db, owner, m.group(1))
            return c._thread(row)
        return None

    # ---- pages -------------------------------------------------------------------------------------------------------
    def page_conversations(self, rest, query, sid):
        if not (rest == '/conversations' or rest.startswith('/conversations/')):
            return None
        c = getattr(self.broker, 'conversations', None)
        if c is None or not c.on():
            return '<section class="card"><h2>Conversations</h2><p class="msg">%s</p></section>' % esc(OFF), 'conversations'
        if rest == '/conversations':
            return self.page_conversation_list((query.get('q') or [''])[0] if isinstance(query.get('q'), list) else query.get('q', '')), 'conversations'
        t = self._thread_for(rest)
        if t is None:
            raise ValueError('Not found.')
        return self.page_conversation(t, sid), 'conversations'

    def page_conversation_list(self, q=''):
        c = self._conv()
        now = self.now()
        rows = c.dash_threads(c.box_owner, q)
        items = []
        if 'x' in self.conv_roles() and not q and not any(r['role'] == 'x' for r in rows):
            items.append('<li><a class="t" href="%s/conversations/x">PROCURATOR-X</a><span class="sub">its own conversation, across your projects (not started yet)</span></li>' % ROOT)
        for r in rows:
            seen = self.conv_seen(r['id'])
            new = r['last_seq'] > seen['seq'] and r['last_speaker'] in ('agent', 'system')
            bits = [x for x in (
                'project ' + r['project'] if r['project'] else '',
                'run ' + r['job_key'] if r['role'] == 'run' else 'all your projects',
                'archived' if r['lifecycle'] == 'archived' else '',
                ('last message ' + _ago(r['last_ts'], now)) if r['last_ts'] else 'no messages yet',
                ('%d waiting for an answer' % r['waiting']) if r['waiting'] else '') if x]
            items.append('<li><a class="t" href="%s/conversations/%s">%s</a>%s<span class="sub">%s</span></li>' % (
                ROOT, esc(r['id']), esc(self.conv_agent(r)), ' <span class="new">new</span>' if new else '', _spans(bits)))
        body = ''.join(items) or '<li class="empty">%s</li>' % ('Nothing matches.' if q else 'No conversations yet.')
        return ('<section class="card"><h2>Conversations</h2>'
                '<p class="sub">PROCURATOR-X and each approved Master Run keep their own conversation, here and in Telegram (/x, /xrun). '
                'They share your decisions with each other and with your chat. Your own conversation with PROCURATOR stays in Telegram.</p>'
                '<form class="inline" method="get" action="%s/conversations" role="search"><label for="conv-q">Search conversations</label> '
                '<input type="search" id="conv-q" name="q" value="%s" maxlength="200"> <button>Search</button></form>'
                '<ul class="convlist" aria-label="Your conversations">%s</ul></section>') % (ROOT, esc(q or ''), body)

    def conv_header(self, t, sid=None):
        for name in ADD.dashboard_hooks('conversation'):
            try:
                html = getattr(self, name)(dict(t), sid)
            except Exception:
                html = None
            if html:
                return html
        return ''

    def page_conversation(self, t, sid=None):
        c = self._conv()
        view = c.dash_view(c.box_owner, t['id'], after=0)
        turns = view['turns']
        if view['more']:            # a long conversation: its newest SHOWN turns
            with c.db() as db:
                n = db.execute('SELECT COALESCE(MAX(seq),0) FROM turns WHERE thread_id=?', (t['id'],)).fetchone()[0]
            view = c.dash_view(c.box_owner, t['id'], after=max(0, n - SHOWN))
            turns = view['turns']
        agent = self.conv_agent(t)
        seen = self.conv_seen(t['id'])
        last = turns[-1]['seq'] if turns else 0
        who = lambda s: 'You' if s == 'owner' else agent if s == 'agent' else 'PROCURATOR'
        states = {p['seq']: p for p in view['posts']}
        lis = []
        for u in turns:
            p = states.get(u['seq'])
            st = ''
            if u['speaker'] == 'owner':
                label = {'queued': 'Waiting for the answer…', 'failed': 'No answer', 'not_run': 'Not run'}.get((p or {}).get('state'), '')
                note = (p or {}).get('note') if (p or {}).get('state') in ('failed', 'not_run') else ''
                st = '<div class="state" aria-live="polite">%s%s</div>' % (esc(label), (' — ' + esc(note)) if note else '')
            lis.append('<li class="turn %s" data-seq="%d"><span class="who">%s</span><time>%s</time><div class="body">%s</div>%s</li>' % (
                esc(u['speaker']), u['seq'], esc(who(u['speaker'])), esc(time.strftime('%b %-d, %-I:%M %p', time.localtime(u['ts']))), esc(u['body']), st))
        meta = [x for x in ('project ' + t['project'] if t.get('project') else '', ('run ' + t['job_key']) if t['role'] == 'run' else 'all your projects',
                            'archived: questions only' if t['lifecycle'] == 'archived' else '') if x]
        archive = '' if t['lifecycle'] == 'archived' else (
            '<button class="small" data-post="/conversations/%s/archive" data-body="{}" data-confirm="Archive this conversation? It stays readable and you can still ask it questions.">Archive</button>' % esc(t['id']))
        return ('<section class="card conv" id="conv" data-thread="%s" data-role="%s" data-agent="%s" data-after="%d" data-seen-seq="%d" data-seen-ts="%s">'
                '<h2 id="conv-h">Conversation with %s</h2><p class="sub">%s</p><div class="convhead">%s</div>'
                '<div class="convbar"><button type="button" class="small" id="conv-changes-btn" aria-controls="conv-changes">What changed?</button>%s'
                '<a class="small" href="%s/conversations">All conversations</a></div>'
                '<div id="conv-changes" class="convhead" tabindex="-1" hidden></div>'
                '<ol id="conv-log" class="turns" role="log" aria-live="polite" aria-label="Messages with %s">%s</ol>'
                '<p id="conv-state" class="sub" role="status"></p>'
                '<form id="conv-form"><label for="conv-text">Message to %s</label><textarea id="conv-text" maxlength="4000" rows="3"></textarea>'
                '<div class="actions"><button class="primary">Send</button></div></form>'
                '<p class="sub">Talking here does not change the run: approvals, notes and answers to its questions stay on the Builds page and in Telegram.</p></section>') % (
                    esc(t['id']), esc(t['role']), esc(agent), last, seen['seq'], esc('%.3f' % seen['ts']), esc(agent), _spans(meta),
                    self.conv_header(t, sid), archive, ROOT, esc(agent), ''.join(lis), esc(agent))

    # ---- what changed (deterministic: the store, the shared facts and the add-on's header; no model call) -----------------
    def conv_changes(self, t, since_seq=0, since_ts=0.0):
        c = self._conv()
        try:
            since_seq, since_ts = max(0, int(since_seq or 0)), max(0.0, float(since_ts or 0))
        except (TypeError, ValueError):
            since_seq, since_ts = 0, 0.0
        view = c.dash_view(c.box_owner, t['id'], after=since_seq)
        answers = [u for u in view['turns'] if u['speaker'] != 'owner']
        facts = []
        sh = getattr(self.broker, 'shared', None)
        if sh is not None:
            try:
                facts = sh.since(sh.thread_scope(c.box_owner, t['id']), since_ts)
            except Exception:
                facts = []
        when = ('since you last opened it (%s)' % time.strftime('%b %-d, %-I:%M %p', time.localtime(since_ts))) if since_ts else 'so far'
        out = ['<h3>What changed %s</h3>' % esc(when)]
        out.append('<p>%s</p>' % esc(('%d new answers in this conversation.' % len(answers)) if len(answers) != 1 else '1 new answer in this conversation.'))
        if facts:
            out.append('<p>Recorded in your conversations:</p><ul>%s</ul>' % ''.join(
                '<li>%s · %s · %s: %s</li>' % (esc(f['id']), esc(f['kind']), esc(f['when']), esc(f['text'])) for f in facts[:12]))
        else:
            out.append('<p>No new decisions, preferences or results were recorded for this conversation.</p>')
        head = self.conv_header(t)
        if head:
            out.append('<p>Now:</p>' + head)
        return {'changes_html': ''.join(out), 'answers': len(answers), 'facts': len(facts)}

    # ---- API ---------------------------------------------------------------------------------------------------------
    def conversations_api(self, method, parts, body, sid):
        if not parts or parts[0] != 'conversations':
            return None
        c = self._conv()
        if not c.on():
            raise ValueError(OFF)
        owner = c.box_owner
        if method == 'GET' and len(parts) == 1:
            return {'conversations': c.dash_threads(owner, body.get('q'))}
        if len(parts) < 2 or not THREAD.match(parts[1]):
            raise ValueError('Not found.')
        tid = parts[1]
        with c.db() as db:
            t = c._thread(c._owned(db, owner, tid))
        if method == 'GET' and len(parts) == 2:
            return c.dash_view(owner, tid, after=body.get('after') or 0)
        if method == 'GET' and parts[2:] == ['changes']:
            return self.conv_changes(t, body.get('since_seq'), body.get('since_ts'))
        if method != 'POST':
            raise ValueError('Not found.')
        if parts[2:] == ['post']:
            return c.post(owner, tid, body.get('text'), body.get('request_id'))
        if parts[2:] == ['seen']:
            try:
                seq = max(0, int(body.get('seq') or 0))
            except (TypeError, ValueError):
                seq = 0
            prev = self.conv_seen(tid)
            if seq > prev['seq']:
                self.sessions.set('conv_seen:' + tid, {'seq': seq, 'ts': self.now()})
            return {'seen': max(seq, prev['seq'])}
        if parts[2:] == ['archive']:
            c.archive(owner, tid)
            return {'message': 'Archived. It stays readable here, and you can still ask it questions.', 'reload': True}
        raise ValueError('Not found.')

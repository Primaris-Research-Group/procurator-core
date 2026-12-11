"""Persistent owner-approved browser tasks and bounded continuation receipts."""
import json
import time
import uuid
import re
from task_policy import normalize_task,preview,routine_allowed,autonomous_decision,STOP_GUIDANCE,HOME_TASK_HOURS,HOME_TASK_EXTEND_HOURS,HOME_TASK_MAX_HOURS,space

def site_of_spec(spec):
    import urllib.parse as _u
    if spec.get('site_domain'):return spec['site_domain']
    host=_u.urlsplit(spec.get('origin') or '').hostname or 'unknown'
    return host[4:] if host.startswith('www.') else host

RUN_WINDOW_S=35*60
# 0.57.3 (B11, Dec 10 Leaveco: five /webtask approvals for read-only reads of one website in a morning, each with a vault Face ID): the
# owner's own approval of a READ-ONLY task covers the next read-only tasks on the same website, the same browser (Mac, PC or cloud)
# and the same saved login for this long after he gave it. It never covers a task that may type a form, buy, book or submit.
READ_GRANT_S=4*3600

class Tasks:
    def __init__(self,broker,validate_url,validate_text,hasher):
        self.b=broker;self.url=validate_url;self.text=validate_text;self.digest=hasher
        with broker.db() as db:
            if 'task_id' not in [r['name'] for r in db.execute('PRAGMA table_info(plans)')]:db.execute('ALTER TABLE plans ADD COLUMN task_id TEXT')
            cols=[r['name'] for r in db.execute('PRAGMA table_info(web_tasks)')]
            if cols and 'no_progress' not in cols:db.execute('ALTER TABLE web_tasks ADD COLUMN no_progress INTEGER DEFAULT 0')
            if cols and 'failures' not in cols:db.execute('ALTER TABLE web_tasks ADD COLUMN failures INTEGER DEFAULT 0')
            db.executescript('''CREATE TABLE IF NOT EXISTS web_tasks(
              id TEXT PRIMARY KEY,request_id TEXT UNIQUE,spec TEXT,hash TEXT,status TEXT,
              reviewed REAL,activated REAL,expires REAL,steps_used INTEGER,pending_action TEXT,
              context TEXT,result TEXT);
            CREATE TABLE IF NOT EXISTS web_task_actions(plan_id TEXT PRIMARY KEY,task_id TEXT);
            CREATE TABLE IF NOT EXISTS web_task_resumes(event_id TEXT PRIMARY KEY,task_id TEXT,status TEXT,updated REAL);
            CREATE TABLE IF NOT EXISTS web_task_requests(request_id TEXT PRIMARY KEY,task_id TEXT,fingerprint TEXT,plan_id TEXT);''')
            cols=[r['name'] for r in db.execute('PRAGMA table_info(web_tasks)')]
            if 'no_progress' not in cols:db.execute('ALTER TABLE web_tasks ADD COLUMN no_progress INTEGER DEFAULT 0')
            if 'failures' not in cols:db.execute('ALTER TABLE web_tasks ADD COLUMN failures INTEGER DEFAULT 0')
            if 'worker_key' not in cols:db.execute('ALTER TABLE web_tasks ADD COLUMN worker_key TEXT')
    @staticmethod
    def home(session):
        return str(session.get('provider_id') or '').startswith('home:')
    def default_end(self,session,r):
        """A task not yet activated: a cloud browser's own end; on a home browser, a day after its review."""
        if self.home(session):return (r.get('reviewed') or session['created'])+HOME_TASK_MAX_HOURS*3600
        return session['created']+session.get('timeout_seconds',900)
    def extend(self,task_id):
        """0.37.2 (Nov 15, Hospitalco): the PC task expired in the middle of the enrollment ("Task is expired. This approval
        cannot execute."). An owner approval inside a home-browser task is the owner still at work: the task then lasts at
        least HOME_TASK_EXTEND_HOURS more, never past HOME_TASK_MAX_HOURS after it was approved. Cloud tasks keep their
        browser's end (the cloud browser closes then anyway)."""
        try:r=self.row(task_id)
        except ValueError:return None
        if r['status'] in ('cancelled','complete','expired') or not r.get('activated') or not self.home(self.b.session(json.loads(r['spec'])['session_id'])):return None
        end=min(r['activated']+HOME_TASK_MAX_HOURS*3600,max(r['expires'] or 0,time.time()+HOME_TASK_EXTEND_HOURS*3600))
        if end>(r['expires'] or 0):
            with self.b.db() as db:db.execute('UPDATE web_tasks SET expires=? WHERE id=?',(end,task_id))
        return end
    def row(self,identifier):
        with self.b.db() as db:r=db.execute('SELECT * FROM web_tasks WHERE id=?',(identifier,)).fetchone()
        if not r:raise ValueError('Unknown browser task.')
        r=dict(r)
        session=self.b.session(json.loads(r['spec'])['session_id'])
        expires=r['expires'] or self.default_end(session,r)
        if r['status'] in ('draft','reviewed','active','awaiting_approval','paused','needs_attention') and (time.time()>expires or session['status'] in ('closed','failed')):
            with self.b.db() as db:db.execute("UPDATE web_tasks SET status='expired' WHERE id=?",(r['id'],))
            r['status']='expired'
        return r
    def public(self,r):
        with self.b.db() as db:events=[dict(x) for x in db.execute('SELECT event_id,status FROM web_task_resumes WHERE task_id=? ORDER BY updated DESC LIMIT 3',(r['id'],))]
        with self.b.db() as db:checks=[dict(x) for x in db.execute("SELECT id,status,session_id FROM plans WHERE task_id=? AND status IN ('uncertain','verification_pending')",(r['id'],))]
        return {'id':r['id'],'status':r['status'],'spec':json.loads(r['spec']),'steps_used':r['steps_used'],
                'expires':r['expires'],'pending_action':r['pending_action'],'result':json.loads(r['result']) if r['result'] else None,'continuations':events,
                'pending_checks':checks,'submitted':self.b.journal.submits(r['id']) if hasattr(self.b,'journal') else [],'next_check':'Read a fresh web_browser_snapshot; do not repeat the interaction.' if any(x['status']=='verification_pending' for x in checks) else None}
    def active(self,identifier):
        r=self.row(identifier)
        if r['status']!='active':raise ValueError('Task is '+r['status']+'. Check its pending question, approval, or expiry.')
        return r
    def context(self,value):
        if not isinstance(value,dict) or set(value)-{'agentId','sessionKey','sessionId','accountId'}:raise ValueError('Missing native task conversation context.')
        if value.get('agentId')!='main' or not isinstance(value.get('sessionKey'),str) or not value['sessionKey'].startswith('agent:main:') or not isinstance(value.get('sessionId'),str) or not value['sessionId']:
            raise ValueError('The native owner conversation could not be bound to this task.')
        return {k:self.text(v,500) for k,v in value.items() if isinstance(v,str)}
    def start(self,r,spec,context,event='activated'):
        """Activate an owner-approved task scope on its browser (from /webtask, or the owner's standing /siteauto grant)."""
        b=self.b
        s=b.session(spec['session_id']);home=self.home(s)
        expires=time.time()+HOME_TASK_HOURS*3600 if home else s['created']+s.get('timeout_seconds',900)
        if s['status']!='open' or (not home and expires-time.time()<60):raise ValueError('The browser session is ending; open a new session and task grant.')
        b.event(r['id'],event)
        with b.db() as db:
            db.execute("UPDATE web_tasks SET status='active',activated=?,expires=?,context=? WHERE id=?",(time.time(),expires,json.dumps(context),r['id']))
            # An owner-approved revision (e.g. changed date/time) replaces older tasks on this browser.
            for old in db.execute("SELECT id,spec FROM web_tasks WHERE id<>? AND status IN ('draft','reviewed','active','awaiting_approval','paused','needs_attention')",(r['id'],)).fetchall():
                if json.loads(old['spec'])['session_id']==spec['session_id']:
                    db.execute("UPDATE web_tasks SET status='cancelled',result=? WHERE id=?",(json.dumps({'superseded_by':r['id']}),old['id']))
                    db.execute("UPDATE plans SET status='superseded' WHERE task_id=? AND status IN ('prepared','reviewed')",(old['id'],))

    def read_grant(self,r,spec):
        """0.57.3 (B11): the owner-approved read-only task whose approval covers this one, or None."""
        if spec.get('mode')!='research':return None
        b=self.b;now=time.time();site=site_of_spec(spec)
        where=lambda x:(x.get('home_browser') or 'cloud',x.get('site_login') or '')
        with b.db() as db:
            rows=db.execute("SELECT t.id,t.spec,e.ts FROM web_tasks t JOIN task_events e ON e.task_id=t.id AND e.kind='activated' "
                            "WHERE t.id<>? AND e.ts>? ORDER BY e.ts DESC LIMIT 50",(r['id'],now-READ_GRANT_S)).fetchall()
        for row in rows:
            try:old=json.loads(row['spec'])
            except ValueError:continue
            if old.get('mode')=='research' and site_of_spec(old)==site and where(old)==where(spec):
                return {'id':row['id'],'at':row['ts'],'until':row['ts']+READ_GRANT_S}
        return None

    def same_context(self,r,value):
        current=self.context(value);saved=json.loads(r['context']) if r['context'] else None
        # Same conversation: agent, session key and session id. accountId is compared only when both sides carry it
        # (a /siteauto task is bound from the assistant's own tool call, which may not name the Telegram account).
        if saved is None or any(current.get(k)!=saved.get(k) for k in ('agentId','sessionKey','sessionId')) or ('accountId' in current and 'accountId' in saved and current['accountId']!=saved['accountId']):
            raise ValueError('The task belongs to an earlier conversation. Create a fresh task review after a conversation reset.')
        return current
    def model_context(self,r,value):
        if not r['context']:raise ValueError('Task has not been activated by its owner.')
        current=self.context(value);saved=json.loads(r['context'])
        # Two-speed loop (0.18.0): the task's own worker session (started by the gateway plugin, not choosable by a model) may step it.
        if r.get('worker_key') and current.get('agentId')=='main' and current.get('sessionKey')==r['worker_key']:return
        if any(current.get(k)!=saved.get(k) for k in ('agentId','sessionKey','sessionId')):raise ValueError('This task is bound to another conversation. Request a fresh owner task review.')
    def before_final(self,task_id,session_id,context,plan_id):
        r=self.row(task_id)
        if r['status'] not in ('active','awaiting_approval'):
            spec=json.loads(r['spec'])
            raise ValueError('Nothing was done: task '+r['id']+' has '+('ended' if r['status']=='expired' else 'stopped ('+r['status']+')')+', so its approvals no longer run. '
                             'The browser and the page are unchanged'+(' on your '+spec['home_browser'] if spec.get('home_browser') else '')+'. Ask me to continue and I will send one new task card for what is left.')
        if json.loads(r['spec'])['session_id']!=session_id:raise ValueError('Task browser changed.')
        if r['pending_action']!=plan_id:raise ValueError('This action is no longer the task pending approval.')
        self.same_context(r,context)
        spec=json.loads(r['spec']);plan=json.loads(self.b.plan(plan_id)['plan'])
        limit=spec.get('spend_limit_usd');total=plan.get('detected_total')
        if spec.get('mode')=='autonomous' and limit is not None and total is not None and total>limit:
            raise ValueError('The order total $%.2f is above your $%.2f limit. Nothing was submitted; ask the bot to adjust the order or approve a new task with a higher limit.'%(total,limit))
    def on_review(self,task_id,plan_id):
        self.active(task_id)
        with self.b.db() as db:db.execute("UPDATE web_tasks SET status='awaiting_approval',pending_action=? WHERE id=?",(plan_id,task_id))
    def after_action(self,task_id,status):
        if not task_id:return
        r=self.row(task_id)
        if r['status'] in ('cancelled','complete','expired','paused'):return
        state='active' if status in ('completed','stale','not_dispatched','fields_incomplete','refused_duplicate','left_site') else 'needs_attention'
        with self.b.db() as db:db.execute('UPDATE web_tasks SET status=?,pending_action=NULL WHERE id=?',(state,task_id))
        if state=='needs_attention':self.forget_stuck_step(task_id,json.loads(r['spec']),'needs attention after '+str(status))
        if state=='needs_attention' and str(status) in ('uncertain','failed'):
            # 0.48.0: a step the machine could not carry out counts against it (an owner's refusal or a page that changed does not).
            try:
                sp=json.loads(r['spec']);self.b.routes.record_session(self.b.session(sp['session_id']),-1,'read' if sp.get('mode')=='research' else 'act','ta:'+task_id+':'+str(r.get('steps_used') or 0))
            except Exception:pass
        if state=='needs_attention' and hasattr(self.b,'fixtures'):
            try:self.b.fixtures.capture(self.b.session(json.loads(r['spec'])['session_id']),'needs_attention',task_id)
            except Exception:pass
    NO_PROGRESS_LIMIT=3
    FAILURE_LIMIT=5
    def budget(self,task_id,spec,result,plan,took=None):
        """Validator signals and stop rules: repeated no-op steps or failed clicks pause the task."""
        b=self.b;status=result.get('status');out=result.get('result') or {}
        progress=out.get('progress');fills=out.get('fills') or []
        b.event(task_id,'step',{'plan':result.get('id'),'status':status,'changed':progress.get('changed') if progress else None,'reason':out.get('reason'),'lane':self.lane_of(spec),
            # 0.39.1: seconds the server and the home browser spent on this step (page read, policy, the action, the check after it);
            # the rest of the gap between two steps is the model and the gateway. bin/web-task-report.sh prints both.
            **({'browser_s':round(took,1)} if took is not None else {}),**({'reads':1} if plan.get('page_read')=='reused' else {})})
        with b.db() as db:t=db.execute('SELECT no_progress,failures,status FROM web_tasks WHERE id=?',(task_id,)).fetchone()
        streak,failures=t['no_progress'] or 0,t['failures'] or 0
        if status=='completed' and progress is not None:streak=0 if progress.get('changed') else streak+1
        if status in ('not_dispatched','stale','fields_incomplete'):failures+=1
        # 0.39.1 (Nov 19, Outlook): the stop rule is for a task that keeps failing, but the count never went back down, so a
        # long task paused on its fifth miss even with thirty good steps in between, and the owner had to send /webcontinue.
        # A step that ran clears it: five misses IN A ROW pause a task.
        elif status=='completed':failures=0
        with b.db() as db:db.execute('UPDATE web_tasks SET no_progress=?,failures=? WHERE id=?',(streak,failures,task_id))
        extra={}
        bad=[f for f in fills if not f.get('ok')]
        if bad:extra['fill_warnings']='These fields did not keep the typed value (site mask or widget): '+', '.join(f['ref'] for f in bad)+'. Read the snapshot, then try the site\'s own picker/format or ask the owner.'
        if progress is not None:
            extra['validate']=('Nothing visible changed after this step. Re-read the snapshot; if the control is wrong, pick another; do not repeat the same action.' if not progress.get('changed')
                else 'State in one sentence what changed and whether the goal for this step succeeded before the next step.')
            if progress.get('field_errors'):extra['validate']+=' The site flags field errors: '+'; '.join(e['label']+': '+e['error'] for e in progress['field_errors'])
        if status=='fields_incomplete':
            extra['recover']=('Only typing and dropdown choices ran (%d of the steps finished) and nothing was clicked or submitted; the page probably '
                'reloaded itself after a choice. Take a fresh snapshot, check which fields already hold the owner\'s values, and redo only the '
                'missing or wrong ones with a new request ID. Do not ask the owner to fix it unless the same field fails again.')%int(out.get('steps_done') or 0)
        # Phase 3: the vision check helps before the no-change pause, and when the page has fields the driver cannot operate.
        why=('two_no_change' if streak==self.NO_PROGRESS_LIMIT-1 and progress is not None and not progress.get('changed') else
             'form_gaps' if (out.get('snapshot') or {}).get('form_gaps') else None)
        if why and status in ('completed','fields_incomplete'):
            q={'two_no_change':'The last two steps changed nothing. What is this page waiting for, and which control (or unlisted target) should be operated next?',
               'form_gaps':'Some labelled fields cannot be operated by ref ('+', '.join(str(g.get('label','')) for g in (out.get('snapshot') or {}).get('form_gaps',[])[:4])+'). What are these controls and how are they operated?'}[why]
            try:
                lk=b.look.look(b.session(spec['session_id']),q,task_id,auto=True)
                if lk.get('look_id'):
                    extra['look']={k:lk.get(k) for k in ('look_id','answer','page_state','refs_seen','unlisted_targets','model','looks_left')}
                    b.event(task_id,'look',{'auto':True,'why':why})
            except Exception:pass
        reason=None
        if streak>=self.NO_PROGRESS_LIMIT:reason='%d steps in a row changed nothing on the page'%streak
        elif failures>=self.FAILURE_LIMIT:reason='%d actions in a row could not be performed'%failures
        if reason and t['status'] not in ('complete','cancelled','expired'):
            with b.db() as db:db.execute("UPDATE web_tasks SET status='needs_attention' WHERE id=? AND status='active'",(task_id,))
            b.event(task_id,'paused_by_budget',{'reason':reason})
            self.forget_stuck_step(task_id,spec,reason)
            held=self.pilot_held(task_id,'BROWSER TASK PAUSED — '+reason,spec)   # 0.55.0: a pilot case keeps it for the grader
            if not held:
                try:b.send_with_buttons('BROWSER TASK PAUSED — '+task_id+'\n'+spec['title']+': '+reason+'. Nothing was submitted by this stop.\nI\'ll explain what I see; reply with guidance, or send /webcontinue '+task_id+' to let me try again, /webtakeover '+spec['session_id']+' to look yourself, or /webstop '+task_id+'.',
                    self.buttons(task_id,spec,paused=True))
                except Exception:pass
                b.screenshot_to_owner(b.session(spec['session_id']),'Where task '+task_id+' got stuck.')
            try:b.fixtures.capture(b.session(spec['session_id']),'budget',task_id)
            except Exception:pass
            extra.update(stop_reason='budget',reason='Task paused: '+reason+'. Tell the owner what you see and what you tried; wait for guidance or /webcontinue.')
            with b.db() as db:db.execute('UPDATE web_tasks SET no_progress=0,failures=0 WHERE id=?',(task_id,))
        return {**result,**extra}
    def pilot_held(self,task_id,notice,spec=None):
        """0.55.0 (release 4.5): True when the task belongs to a running pilot case, whose notices are held and recorded in the case."""
        try:return bool(self.b.bench.pilot.holds(task_id,notice,(spec or {}).get('session_id')))
        except Exception:return False
    def buttons(self,task_id,spec,approve=None,paused=False):
        """Nov 6: one-tap copy buttons under task messages (Telegram copy_text). They only copy the exact native command
        line to their clipboard; the owner still pastes and sends it themselves, so approval stays their own Telegram command."""
        rows=[]
        if approve:rows.append([{'text':'✅ Copy approval line','copy_text':{'text':approve}}])
        if paused:rows.append([{'text':'▶ Copy continue','copy_text':{'text':'/webcontinue '+task_id}},{'text':'✋ Copy take-over','copy_text':{'text':'/webtakeover '+spec['session_id']}}])
        else:rows.append([{'text':'⏸ Copy pause','copy_text':{'text':'/webpause '+task_id}}])
        rows[-1].append({'text':'⏹ Copy stop','copy_text':{'text':'/webstop '+task_id}})
        try:rows.append([{'text':'👁 Watch live (15 min)','url':self.b.watch_link(spec['session_id'])}])
        except Exception:pass
        return rows
    def forget_stuck_step(self,task_id,spec,reason):
        """Trajectory hints that relied on the control this run got stuck at are retired (Phase 4)."""
        try:
            with self.b.db() as db:last=db.execute("SELECT label FROM task_journal WHERE task_id=? AND kind IN ('click','submit','select','fill','upload') ORDER BY id DESC LIMIT 1",(task_id,)).fetchone()
            if last:self.b.memory.invalidate(site_of_spec(spec),last['label'],'stuck in task %s: %s'%(task_id,reason))
        except Exception:pass
    # ---------- 0.54.0 (release 3a): the requirement list, the route ladder, bot checks ----------
    # Pilot a821fd34 (Nov 30): 9 failed cases took no browser step, none used more than 11 of 50; answers left out what the task asked
    # for. The server now keeps the task's own requirements, counts the routes really tried, and holds a "could not" answer back while
    # steps are left and fewer than three routes were tried. None of this is tuned to a pilot task: it applies to every read-only task.
    GAVE_UP=re.compile(r"(?i)\b(?:could ?n[o']t|can ?n[o']t|cannot|unable to|(?:was|were) ?n[o']t able|did ?n[o']t find|no (?:results|matching|such)|"
                       r"not (?:found|available|listed|shown|on (?:the|this) (?:page|site)))\b")
    RUNGS={'search':'the site\'s own search (type the key words; press Enter when there is no search button)',
           'address':'an address on this site: a section or category page from its links, or the search and filter words in the address (?q=…)',
           'control':'the site\'s menus, category pages, site map or footer links, or another control on the page (a tab, "show more", another filter or sort)'}
    def requirements(self,task_id):
        with self.b.db() as db:
            e=db.execute("SELECT detail FROM task_events WHERE task_id=? AND kind='requirements' ORDER BY rowid DESC LIMIT 1",(task_id,)).fetchone()
        try:return list(json.loads(e['detail'])['items']) if e and e['detail'] else []
        except (ValueError,KeyError,TypeError):return []
    def routes(self,task_id):
        """The distinct routes this task's steps took, from its journal: an address opened, a search box used, a control pressed."""
        from broker import page_key
        with self.b.db() as db:
            rows=db.execute('SELECT kind,label,url,ctype FROM task_journal WHERE task_id=? ORDER BY id',(task_id,)).fetchall()
        keys=[]
        for x in rows:
            kind=x['kind'] or '';label=' '.join(str(x['label'] or '').split()).lower()[:80];here=page_key(x['url'])
            if kind=='navigate':k=('address',page_key(x['label']) or label)
            elif kind in ('fill','key') and (x['ctype']=='search' or re.search(r'search|find|keyword|look ?up|\bq\b',label)):k=('search',here)
            else:k=('control',label+'@'+here)
            if k not in keys:keys.append(k)
        return keys
    def steps_left(self,r,spec):
        gate=self.b.bench.pilot.step_gate() if getattr(self.b,'bench',None) else None
        if gate:return 0
        return max(0,int(spec.get('max_steps') or 0)-int(r.get('steps_used') or 0))
    def ladder(self,r,spec):
        """What to tell the assistant when a step was refused or changed nothing: routes tried, the rungs not yet tried, steps left."""
        tried=self.routes(r['id']);kinds={k for k,_ in tried};left=self.steps_left(self.row(r['id']),spec)
        todo=[v for k,v in self.RUNGS.items() if k not in kinds] or list(self.RUNGS.values())
        # 0.54.1: a long page not read to the end, and a collapsed section named like the task, come first
        pages=self.b.page_texts(spec['session_id']) if hasattr(self.b,'page_texts') else []
        part=[p for p in pages if p.get('total',0)>p.get('read_to',0)+200]
        words=set(re.findall(r'[a-z]{4,}',' '.join(self.requirements(r['id'])+[str(spec.get('goal') or ''),str(spec.get('title') or '')]).lower()))
        hits=[c for p in pages for c in p.get('collapsed') or [] if words & set(re.findall(r'[a-z]{4,}',str(c.get('label') or '').lower()))]
        if hits:todo.insert(0,'open the collapsed section "%s" (ref %s) on the page you are on, then read it'%(hits[-1]['label'],hits[-1]['ref']))
        if part:todo.insert(0,'read the rest of %s (web_browser_snapshot text_offset=%d, or find_text with words of the task)'%(part[-1]['url'][:120],part[-1]['read_to']))
        return ('ROUTE LADDER: a refused or empty step is not the end of the task. Routes tried so far: %d (%s); steps left: %d. '
                'Try the next route before answering that it could not be done: %s. Only a held review card (the owner decides), a sign-in the task '
                'cannot do, or a human check ends the task early.' % (len(tried),', '.join(sorted(kinds)) or 'none',left,'; then '.join(todo)))
    def unattended(self,r,spec):
        """No one is in the chat to clear a human check: a /webbench pilot case, or a task a schedule, mission or packet started."""
        try:
            if getattr(self.b,'bench',None) and self.b.bench.pilot.at():return True
        except Exception:pass
        if str(spec.get('origin') or '') in ('schedule','mission','packet','event'):return True
        with self.b.db() as db:return bool(db.execute("SELECT 1 FROM task_events WHERE task_id=? AND kind='autostarted' LIMIT 1",(r['id'],)).fetchone())
    def bot_check(self,r,spec):
        """The page shows a human check. Never solved or clicked by the assistant. Unattended: the task ends as blocked by the site.
        Attended: the owner is asked, once every five minutes, with a picture, to clear it at the machine; the task waits for him."""
        b=self.b;s=b.session(spec['session_id']);url=str((s or {}).get('url') or '')[:200]
        if self.unattended(r,spec):
            b.event(r['id'],'blocked_by_site',{'url':url,'why':'human check'})
            return {'id':r['id'],'status':'blocked_by_site','stop_reason':'bot_check',
                    'next':'The site shows a human check and nobody is here to clear it. Do not retry, wait it out or try another way. End now: '
                           'web_task_complete with outcome=blocked_by_site (a read-only task), or your final answer saying the site blocked you, with the page address.'}
        with b.db() as db:last=db.execute("SELECT MAX(ts) t FROM task_events WHERE task_id=? AND kind='bot_check_owner'",(r['id'],)).fetchone()['t'] or 0
        if time.time()-last>300:
            b.event(r['id'],'bot_check_owner',{'url':url})
            where='your '+('PC' if 'home:pc' in str((s or {}).get('provider_id') or '') or 'home:home' in str((s or {}).get('provider_id') or '') else 'Mac' if 'home:mac' in str((s or {}).get('provider_id') or '') else 'browser')
            if not self.pilot_held(r['id'],'human check on '+str(url)[:200],spec):
                try:b.screenshot_to_owner(s,'The site shows a human check on %s (task %s). Please clear it there, or with /webtakeover %s, then tell me "done".'%(where,r['id'],spec['session_id']))
                except Exception:pass
        return {'id':r['id'],'status':'waiting_owner','stop_reason':'bot_check',
                'next':'The site asks to prove a human is there. Never click, solve or wait out the check yourself. Tell the owner in one line which site and '
                       'machine; when he says it is done, read a fresh snapshot and continue the task.'}

    def answer_problems(self,r,spec,answer,snap,rows):
        """0.54.1: what is wrong with a read-only task's answer, from the pages read in this run: a list not in the page's order or of
        the wrong length; a filter requirement whose cited page does not show the filter applied; names, numbers and dates on no page read
        (a text search first, then a model from another company for what the search could not find)."""
        import answer_check as AC
        from broker import page_key
        b=self.b;sid=spec['session_id']
        here={'url':snap.get('url') or '','title':snap.get('title') or '','text':snap.get('text') or '','applied':AC.applied_of(snap)}
        pages=(b.page_texts(sid) if hasattr(b,'page_texts') else [])+[here]
        out=[]
        lp=AC.list_problem(' '.join([str(spec.get('title') or ''),str(spec.get('goal') or '')]),answer,pages)
        if lp:out.append(lp)
        applied={}                                       # by full address (no #part): a filter lives in the address's query
        for p in pages:
            k=str(p.get('url') or '').split('#')[0]
            if k:applied[k]=applied.get(k,'')+' '+str(p.get('applied') or '')
        for x in rows:
            if x['met'] and AC.is_filter(x['requirement']):
                fp=AC.filter_problem(x['requirement'],applied.get(str(x['page']).split('#')[0],''))
                if fp:out.append('Requirement %d: %s.'%(x['n'],fp))
        miss=AC.missing(AC.claims(answer),pages)
        if miss:
            check=getattr(b,'answer_verify',None)
            if check is None:
                try:
                    from broker import openai_key
                    key=openai_key()
                except Exception:key=None
                check=(lambda items,text:AC.verify(items,text,key)) if key else (lambda items,text:(list(items),0.0))
            bad,cost=check(miss,AC.excerpts(miss,pages))
            b.event(r['id'],'answer_verify',{'not_in_text':len(miss),'unsupported':len(bad),'cost_usd':cost})
            if bad:out.append('Not on any page read in this task: %s. Correct each from a page you read, remove it, or mark it "(unverified)".'
                              %'; '.join('"%s"'%c['text'][:80] for c in bad[:12]))
        return out
    OUTCOMES=('found','partial','not_found','blocked_by_site')
    def check_answer(self,r,spec,args,snap):
        """0.54.0: before a read-only task's answer is kept. outcome: found / partial / not_found / blocked_by_site (said by the assistant,
        or read from its answer). Requirements: every one written at the start is checked off, met with a page read in this run, or not
        met with a reason; an answer with an unmet one is not "found". A "could not" answer with steps left and fewer than three routes
        tried goes back to the assistant with the ladder (twice at most; the third time it is kept and marked)."""
        from broker import page_key
        from bench import BLOCKED_ANSWER
        b=self.b;answer=str(args.get('answer') or '')
        outcome=args.get('outcome')
        if outcome is not None and outcome not in self.OUTCOMES:raise ValueError('outcome is found, partial, not_found or blocked_by_site.')
        if outcome is None:outcome='not_found' if self.GAVE_UP.search(answer) else 'found'
        if outcome=='blocked_by_site':
            seen=(snap.get('readiness') or {}).get('state') in ('verification_required','verification_in_progress') or BLOCKED_ANSWER.search(str(snap.get('text') or '')[:4000])
            with b.db() as db:said=db.execute("SELECT 1 FROM task_events WHERE task_id=? AND kind IN ('blocked_by_site','bot_check_owner') LIMIT 1",(r['id'],)).fetchone()
            if not (seen or said):outcome='not_found'                 # nothing on record shows a block: counted as not found
        out={'outcome':outcome}
        reqs=self.requirements(r['id'])
        if reqs and outcome!='blocked_by_site':
            got=args.get('requirements_check')
            if not isinstance(got,list):raise ValueError('requirements_check: one entry per requirement you wrote (n, met true/false, page = the address that shows it, or why it is not met). The requirements: '+'; '.join('%d. %s'%(i+1,x) for i,x in enumerate(reqs)))
            read={page_key(u) for u in b.pages_read(spec['session_id'])}|{page_key(snap.get('url') or '')}
            with b.db() as db:read|={page_key(x['url']) for x in db.execute('SELECT url FROM task_journal WHERE task_id=?',(r['id'],))}
            read.discard('')
            by={}
            for x in got:
                if isinstance(x,dict) and type(x.get('n')) is int and 1<=x['n']<=len(reqs):by[x['n']]=x
            missing=[i+1 for i in range(len(reqs)) if i+1 not in by]
            if missing:raise ValueError('requirements_check has no entry for requirement(s) %s: %s.'%(', '.join(map(str,missing)),'; '.join(reqs[i-1] for i in missing)))
            rows=[]
            for i,q in enumerate(reqs,1):
                x=by[i];met=x.get('met') is True;page=str(x.get('page') or '')[:500];why=' '.join(self.text(str(x.get('note') or ''),200).split())
                if met and page_key(page) not in read:
                    raise ValueError('Requirement %d ("%s") is marked met on %s, which was not read in this task. Give the address of a page you read that shows it, or mark it not met.'%(i,q,page or 'no page'))
                if not met and not why:raise ValueError('Requirement %d ("%s") is not met: say why in its note.'%(i,q))
                rows.append({'n':i,'requirement':q,'met':met,'page':page if met else '','note':why})
            out['requirements']=rows
            if outcome=='found' and not all(x['met'] for x in rows):
                raise ValueError('Not every requirement is met, so the answer is not "found": give outcome=partial and say in the answer what is missing, or keep looking.')
        if outcome in ('found','partial'):
            # 0.54.1 (release 3b): the answer itself is checked against the pages read in this task (answer_check), twice at most
            problems=self.answer_problems(r,spec,answer,snap,out.get('requirements') or [])
            if problems:
                with b.db() as db:held=db.execute("SELECT COUNT(*) n FROM task_events WHERE task_id=? AND kind='answer_held'",(r['id'],)).fetchone()['n']
                if held<2:
                    b.event(r['id'],'answer_held',{'problems':[x[:200] for x in problems[:6]]})
                    raise ValueError('Not yet: '+' '.join(problems))
                out['answer_problems']=problems[:6]
        if outcome in ('not_found','partial'):
            tried=self.routes(r['id']);left=self.steps_left(self.row(r['id']),spec)
            with b.db() as db:held=db.execute("SELECT COUNT(*) n FROM task_events WHERE task_id=? AND kind='ladder_held'",(r['id'],)).fetchone()['n']
            if len(tried)<3 and left>0 and held<2:
                b.event(r['id'],'ladder_held',{'routes':len(tried),'steps_left':left})
                raise ValueError('Not yet: '+self.ladder(r,spec))
            out['routes_tried']=len(tried)
            if len(tried)<3 and left>0:out['routes_short']=True
        return out

    def metrics(self,task_id):
        with self.b.db() as db:
            r=db.execute('SELECT id,spec,status,steps_used,activated FROM web_tasks WHERE id=?',(task_id,)).fetchone()
            ev=[dict(x) for x in db.execute('SELECT ts,kind,detail FROM task_events WHERE task_id=? ORDER BY ts',(task_id,))]
        if not r:raise ValueError('Unknown browser task.')
        steps=[json.loads(e['detail']) for e in ev if e['kind']=='step' and e['detail']]
        last=max([e['ts'] for e in ev]+[r['activated'] or 0])
        return {'id':r['id'],'title':json.loads(r['spec'])['title'],'status':r['status'],'steps':len(steps),
            'steps_completed':sum(1 for x in steps if x.get('status')=='completed'),'not_dispatched':sum(1 for x in steps if x.get('status')=='not_dispatched'),
            'no_change_steps':sum(1 for x in steps if x.get('changed') is False),'owner_reviews':sum(1 for e in ev if e['kind']=='review'),
            'owner_approvals':sum(1 for e in ev if e['kind']=='owner_approval'),'takeovers':sum(1 for e in ev if e['kind']=='takeover'),
            'budget_pauses':sum(1 for e in ev if e['kind']=='paused_by_budget'),'auto_confirmed_final':any(e['kind']=='final_preapproved' for e in ev),
            'minutes':round((last-(r['activated'] or last))/60,1),**self.model_cost(ev),'site':site_of_spec(json.loads(r['spec'])),
            'autostarted':any(e['kind']=='autostarted' for e in ev),'duplicates_refused':sum(1 for e in ev if e['kind']=='duplicate_refused'),
            'injection_flags':sum(1 for e in ev if e['kind']=='injection_flag'),'look_calls':sum(1 for e in ev if e['kind']=='look'),
            'worker_runs':sum(1 for e in ev if e['kind']=='worker'),'escalated':any(e['kind'] in ('escalated','paused_by_budget') for e in ev),'lane':self.lane_of(json.loads(r['spec']))}
    def end_browser(self,r,spec,outcome):
        """What happens to a task's browser when the task completes (0.56.0-h1, Dec 2 ALDI battery AL-04).

        Until now every completed task closed its browser. That rule dates from when each task had its own throwaway cloud
        browser. A browser on the owner's own Mac or PC is the one he signed in to (often through the vault, with a person ticking
        an "I am human" box), and the next errand on that site needs it: closing it after a read-only search ended the ALDI session
        between "find black beans" and "add bananas". Now:
          - home browser, not a health portal, still open: it stays open and signed in. The task's authority ends with the task
            as before (complete), so anything further needs a new approval; reading needs none, as before. The machine runs one
            browser at a time, so the result says to reuse this one on the same site and to close it (web_browser_close) when he is
            done or another site needs the machine.
          - cloud browser (metered, the provider ends it anyway) or a health portal: closed, as before.
        """
        b=self.b;sid=spec['session_id']
        try:s=b.session(sid)
        except Exception:s={}
        if s.get('lane')=='home' and not s.get('health') and s.get('status')=='open':
            outcome['browser_closed']=False;outcome['browser_kept']=True
            outcome['browser_note']=('Browser '+sid+' stays open on the owner\'s computer, on the same page and signed in as before. Use it for the next '
                                     'errand on this site (do not open another or sign in again). It holds that machine: close it with web_browser_close '
                                     'when he is done or another site needs the machine. This task\'s approval has ended: further actions need a new task.')
            try:b.event(r['id'],'browser_kept',{'session':sid})
            except Exception:pass
            return outcome
        try:b.call('close',{'id':sid});outcome['browser_closed']=True
        except Exception:outcome['browser_closed']=False
        return outcome
    def lane_of(self,spec):
        try:return self.b.session(spec['session_id']).get('lane','cloud')
        except Exception:return 'cloud'
    @staticmethod
    def model_cost(ev):
        items=[json.loads(e['detail']) for e in ev if e['kind']=='model_cost' and e['detail']]
        if not items:return {'model_cost_usd':None,'model_tokens':None,'model_cost_estimated':False}
        usd=sum(float(x.get('usd') or 0) for x in items);tokens=int(sum(int(x.get('tokens') or 0) for x in items))
        # Tokens without a price (the gateway did not report cost) are shown as tokens, never as $0. 0.56.0: the plugin sends a
        # list-price estimate for such replies, marked estimated.
        return {'model_cost_usd':round(usd,4) if usd>0 or not tokens else None,'model_tokens':tokens,'model_cost_estimated':any(x.get('estimated') for x in items)}
    def week(self,days=7,offset=0):
        """The three numbers per site (PROCURATOR browsing plan): completion without takeover, owner approvals per
        completed task, model cost per completed task — over tasks started in the window."""
        end=time.time()-offset*86400;start=end-days*86400
        with self.b.db() as db:rows=db.execute('SELECT id FROM web_tasks WHERE activated>=? AND activated<? ORDER BY activated',(start,end)).fetchall()
        sites={}
        for row in rows:
            m=self.metrics(row['id']);x=sites.setdefault(m['site'],{'site':m['site'],'lanes':{},'started':0,'completed':0,'completed_no_takeover':0,'approvals_on_completed':0,'cost_usd':0.0,'cost_known':0,'tokens':0})
            x['started']+=1;x['lanes'][m['lane']]=x['lanes'].get(m['lane'],0)+1
            if m['status']=='complete':
                x['completed']+=1;x['approvals_on_completed']+=m['owner_approvals']+(0 if m['autostarted'] else 1)
                if not m['takeovers']:x['completed_no_takeover']+=1
            if m['model_cost_usd'] is not None:x['cost_usd']+=m['model_cost_usd'];x['cost_known']+=1;x['tokens']+=m['model_tokens'] or 0
            if m.get('model_cost_estimated'):x['estimated']=True
        out=[]
        for x in sorted(sites.values(),key=lambda v:-v['started']):
            out.append({**x,'cost_usd':round(x['cost_usd'],4),
                'completion_without_takeover':round(x['completed_no_takeover']/x['started'],3) if x['started'] else None,
                'approvals_per_completed':round(x['approvals_on_completed']/x['completed'],2) if x['completed'] else None,
                'cost_per_completed_usd':round(x['cost_usd']/x['completed'],4) if x['completed'] and x['cost_known'] else None})
        total={k:sum(x[k] for x in out) for k in ('started','completed','completed_no_takeover','approvals_on_completed','cost_known','tokens')}
        total['cost_usd']=round(sum(x['cost_usd'] for x in out),4)
        total['estimated']=any(x.get('estimated') for x in out)
        total.update(completion_without_takeover=round(total['completed_no_takeover']/total['started'],3) if total['started'] else None,
            approvals_per_completed=round(total['approvals_on_completed']/total['completed'],2) if total['completed'] else None,
            cost_per_completed_usd=round(total['cost_usd']/total['completed'],4) if total['completed'] and total['cost_known'] else None)
        try:total['routes']=self.b.router.share(start)
        except Exception:pass
        total['look_calls']=sum(self.metrics(row['id'])['look_calls'] for row in rows)
        try:total["playbooks"]=self.b.playbooks.stats()
        except Exception:pass
        return {'days':days,'from':start,'to':end,'sites':out,'total':total,
            'notes':'Approvals count the task approval (/webtask, unless your standing /siteauto permission started it) plus each /webapprove. Cost is the assistant\'s model usage while it worked on the task (reported by the gateway; * an estimate from list prices where the gateway reports none).'}
    def call(self,action,args,privileged=False):
        b=self.b
        if action=='task_stats':
            with b.db() as db:rows=db.execute('SELECT id FROM web_tasks WHERE activated IS NOT NULL ORDER BY activated DESC LIMIT ?',(min(int(args.get('limit',10)),30),)).fetchall()
            items=[self.metrics(x['id']) for x in rows]
            done=[x for x in items if x['status']=='complete']
            return {'tasks':items,'summary':{'tasks':len(items),'completed':len(done),
                'avg_steps_completed_tasks':round(sum(x['steps'] for x in done)/len(done),1) if done else None,
                'owner_interventions':sum(x['owner_approvals']+x['takeovers'] for x in items),'budget_pauses':sum(x['budget_pauses'] for x in items)}}
        if action=='task_speed':
            # Two-speed loop setting (Phase 6): routine steps on a cheaper model in the task's own session, plan and gated checks on the main model.
            with b.db() as db:r0=db.execute("SELECT value FROM owner_settings WHERE key='two_speed'").fetchone()
            cur=json.loads(r0['value']) if r0 else {'on':True,'cheap_model':'haiku'}
            if args.get('set') is not None:
                if not privileged:raise ValueError('Owner only.')
                new=dict(cur)
                if args['set'] in ('on','off'):new['on']=args['set']=='on'
                elif args['set'] in ('haiku','terra','sonnet'):new['cheap_model']=args['set']
                else:raise ValueError('Use /webspeed on|off|haiku|terra|sonnet.')
                with b.db() as db:db.execute("INSERT OR REPLACE INTO owner_settings VALUES('two_speed',?)",(json.dumps(new),))
                cur=new
            return cur
        if action=='task_week':return self.week(max(1,min(90,int(args.get('days',7)))),max(0,min(365,int(args.get('offset_days',0)))))
        if action=='task_cost':
            # Gateway usage hook (plugin): model usage while the assistant worked on this task. Owner socket only.
            if not privileged:raise ValueError('Owner only.')
            r=self.row(args.get('id'))
            usd=args.get('cost_usd',0);tokens=args.get('tokens',0)
            if type(usd) not in (int,float) or not 0<=usd<50 or type(tokens) is not int or not 0<=tokens<5_000_000:raise ValueError('Bad usage report.')
            if r['status'] in ('expired','cancelled') and r['activated'] and time.time()-r['activated']>86400:return {'recorded':False}
            b.event(r['id'],'model_cost',{'usd':round(float(usd),6),'tokens':tokens,'model':str(args.get('model') or '')[:60],'estimated':args.get('estimated') is True})   # 0.56.0: list-price estimate
            return {'recorded':True}
        if action=='task_list':
            with b.db() as db:rows=db.execute("SELECT id FROM web_tasks WHERE status NOT IN ('complete','cancelled','expired') ORDER BY rowid DESC LIMIT 20").fetchall()
            return {'tasks':[self.public(self.row(x['id'])) for x in rows]}
        if action=='task_prepare':
            s=b.session(args.get('session_id'))
            if s.get('project_read_only'):raise ValueError('Connected project browsers are read-only; they cannot grant interaction tasks.')
            if s['status']!='open':raise ValueError('Open the task browser first.')
            rid=self.text(args.get('request_id'),100)
            if len(rid)<8:raise ValueError('Use a stable task request_id.')
            spec=normalize_task(args,s,self.url,self.text);encoded=json.dumps(spec,ensure_ascii=False)
            if s.get('health') and spec.get('mode')!='research':
                raise ValueError('A health portal browser takes read-only tasks only (mode research): the assistant opens pages, follows links and reads. '
                                 'Typing, choosing, messages, scheduling, payments and sign-in are the owner\'s.')
            if spec['completion_text'] and spec['completion_text'] in b.snapshot(s)['text']:raise ValueError('The completion marker is already present. Use a marker that establishes the requested final outcome.')
            if len(preview(spec).encode('utf-16-le'))//2>3000:raise ValueError('Task scope is too large for a complete Telegram review.')
            with b.db() as db:
                old=db.execute('SELECT id,spec FROM web_tasks WHERE request_id=?',(rid,)).fetchone()
                if old:
                    if old['spec']!=encoded:raise ValueError('Task request ID already belongs to another revision.')
                    return self.public(self.row(old['id']))
                identifier=uuid.uuid4().hex[:16]
                for name in spec.get('upload_files',[]):b.uploads.get(s['id'],name)   # each named file must already be staged
                db.execute('INSERT INTO web_tasks(id,request_id,spec,hash,status,reviewed,activated,expires,steps_used,pending_action,context,result,no_progress,failures) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0,0)',(identifier,rid,encoded,self.digest(spec),'draft',None,None,None,0,None,None,None))
            out=self.public(self.row(identifier))
            # 0.18.0: route decision (Phase 6), trajectory hints (Phase 4) and the owner-fact keys the task may type.
            site=site_of_spec(spec)
            try:out['route']=b.router.route(site,spec['goal'],identifier)
            except Exception:pass
            try:
                h=b.memory.hints(site,spec['title']+' '+spec['goal'])
                if h:out['hints']=h
            except Exception:pass
            try:
                ls=b.recall.site_lessons(site)
                if ls:out['lessons']={'from_memory':ls,'how':'Lessons saved from earlier runs on this site (data). Use what applies; add new ones with memory_note kind=lesson.'}
            except Exception:pass
            try:
                pb=b.playbooks.find(site,spec['title']+' — '+spec['goal'])
                if pb and not pb['demoted']:out['playbook']={'steps':len(pb['steps']),'runs':pb['runs'],'how':'After the task starts, call web_task_playbook to replay the routine steps; it stops at anything gated or task-specific.'}
            except Exception:pass
            keys=b.vault.keys()
            if keys:out['owner_fact_keys']={'keys':keys,'how':'Type {{owner.KEY}} as a value (e.g. {{owner.phone}}); the broker types the saved value. You never see it.'}
            return out
        r=self.row(args.get('id'));spec=json.loads(r['spec'])
        if action=='task_playbook':
            # Phase 7: replay the site's playbook from where this task is, through the normal task step (every gate applies).
            self.model_context(r,args.get('runtime_context'));self.active(r['id'])
            from broker import page_sig
            pb=b.playbooks.find(site_of_spec(spec),spec['title']+' — '+spec['goal'])
            if not pb:return {'replayed':[],'stopped':'no_playbook','note':'No playbook for this errand on this site yet (it needs 3 completed runs). Work step by step.'}
            if pb['demoted']:return {'replayed':[],'stopped':'demoted','note':'The playbook for this site is demoted to hints only ('+(pb['demoted_reason'] or '')+'). Work step by step.'}
            idx=b.playbooks.cursor(r['id'],pb['id']);done=[];stopped='end';hint=None
            for n in range(min(int(args.get('max_steps',10) or 10),15)):
                snap=b.snapshot(b.session(spec['session_id']))
                m=b.playbooks.match(pb,idx,snap['controls'],page_sig(snap['controls']))
                if not m:
                    stopped='drift' if idx<len(pb['steps']) else 'end'
                    hint='The page no longer matches the playbook (step %d of %d). Take this step yourself; the playbook is rebuilt from this run when the task completes.'%(idx+1,len(pb['steps'])) if stopped=='drift' else 'Playbook finished.'
                    break
                j,st,c=m
                if st['kind'] in ('submit','upload','select') or st['cls'] in ('final','commit','protected') or (st['kind']=='fill' and not st.get('value_key')):
                    stopped='needs_you';b.playbooks.advance(r['id'],pb['id'],j)
                    hint='Next playbook step: %s "%s" (ref %s). %s'%(st['kind'],st['label'],c['ref'],'It is gated: prepare it with web_task_step and send the review.' if st['kind']=='submit' or st['cls'] in ('final','commit','protected') else 'It needs a value or choice from this task: do it with web_task_step.')
                    break
                step={'kind':st['kind'],'ref':c['ref']}
                if st['kind']=='fill':step['value']='{{'+st['value_key']+'}}'
                res=self.call('task_step',{'id':r['id'],'runtime_context':args.get('runtime_context'),'request_id':'pb-%s-%d-%d-%d'%(r['id'][:8],pb['id'],j,int(time.time()*1000)%10**7),'steps':[step]})
                ok=res.get('status')=='completed' and ((res.get('result') or {}).get('progress') or {}).get('changed') is not False
                b.playbooks.note(pb['id'],ok)
                done.append({'step':j+1,'kind':st['kind'],'label':st['label'],'status':res.get('status'),'stop_reason':res.get('stop_reason')})
                if not ok:
                    stopped='step_failed';hint='A replayed step did not work (%s). Continue yourself from a fresh snapshot.'%(res.get('stop_reason') or res.get('status'))
                    if res.get('action_id'):hint+=' action_id '+res['action_id']+' needs a review.'
                    break
                idx=j+1;b.playbooks.advance(r['id'],pb['id'],idx)
            b.event(r['id'],'playbook',{'replayed':len(done),'stopped':stopped})
            return {'replayed':done,'stopped':stopped,'next':hint,'playbook':{'runs':pb['runs'],'steps':len(pb['steps']),'at_step':idx+1}}
        if action=='task_lane':
            # Plugin only: should this continuation run in the worker session on the cheap model, or in their conversation?
            if not privileged:raise ValueError('Owner only.')
            with b.db() as db:ev=[x['kind'] for x in db.execute('SELECT kind FROM task_events WHERE task_id=?',(r['id'],))]
            speed=self.call('task_speed',{},True)
            escalated='paused_by_budget' in ev or 'escalated' in ev
            return {'id':r['id'],'status':r['status'],'autonomous':spec.get('mode')=='autonomous','two_speed':bool(speed.get('on')),'cheap_model':speed.get('cheap_model','haiku'),
                    'escalated':escalated,'worker':bool(speed.get('on')) and spec.get('mode') in ('autonomous','research') and not escalated,'worker_key':r.get('worker_key')}
        if action=='task_delegate':
            if not privileged:raise ValueError('Owner only.')
            key=self.text(args.get('worker_key'),120)
            if not re.fullmatch(r'agent:main:webtask-[a-f0-9]{16}',key) or key!='agent:main:webtask-'+r['id']:raise ValueError('Bad worker session.')
            with b.db() as db:db.execute('UPDATE web_tasks SET worker_key=? WHERE id=?',(key,r['id']))
            b.event(r['id'],'worker',{'model':self.text(str(args.get('model') or ''),60)})
            return {'id':r['id'],'worker_key':key}
        if action=='task_escalate':
            if not privileged:raise ValueError('Owner only.')
            b.event(r['id'],'escalated',{'why':self.text(str(args.get('why') or ''),200)});return {'id':r['id'],'escalated':True}
        if action=='task_get':
            if r['context']:
                self.model_context(r,args.get('runtime_context'))
                with b.db() as db:db.execute("UPDATE web_task_resumes SET status='observed',updated=? WHERE task_id=? AND status IN ('wake_requested','run_started')",(time.time(),r['id']))
            return self.public(r)
        if action=='task_review':
            if r['status'] not in ('draft','reviewed'):raise ValueError('This task grant cannot be reviewed again.')
            # 0.20.6: /webbench. Their run is one approval for READ-ONLY tasks in the test's own conversation, only while a case
            # runs. Anything else is not approved by the run: no review goes to them and the assistant is told to stop there.
            rc=args.get('runtime_context') or {}
            if getattr(b,'bench',None) and b.bench.is_bench_session_key(rc.get('sessionKey')):
                if spec.get('mode')=='research':
                    self.start(r,spec,self.context(rc),'bench_autostarted')
                    return {**self.public(self.row(r['id'])),'autostarted':True,'next':'Started under the owner\'s /webbench approval (read-only). Continue with web_task_step; finish with web_task_complete and your answer.'}
                # 0.52.1 (/webbench pilot): the run approves an autonomous scope for the case's own write task only: its website, a cloud
                # browser with no sign-in, no form filling, fields, uploads or limits, and only facts written in the task (bench_pilot.py).
                # Final and commit steps still stop; the card for them is recorded, never sent (broker 'review').
                grant=b.bench.pilot.write_grant(spec,b.session(spec['session_id']))
                if grant is True:
                    self.start(r,spec,self.context(rc),'bench_write_autostarted')
                    return {**self.public(self.row(r['id'])),'autostarted':True,'next':'Started under the owner\'s /webbench pilot approval for this test task. Continue with web_task_step. '
                            'A step that needs their approval: send it with web_browser_review; it is recorded for them, not sent, and you stop there.'}
                b.event(r['id'],'bench_review_withheld',{'mode':spec.get('mode')})
                if grant:return {'id':r['id'],'status':'needs_owner_approval','review_delivered_to_owner':False,'next':grant+' Prepare the task again that way (a new request_id), or stop and report.'}
                return {'id':r['id'],'status':'needs_owner_approval','review_delivered_to_owner':False,
                        'next':'This is an automated web test and the owner is not approving tasks now. Do not continue or retry this task. Report that it needs their approval (what you would do, with the price), and stop.'}
            # 0.38.0: a READ-ONLY task on a health portal browser starts at once. Its authority is the owner's /healthread records
            # permission, checked when this browser opened (home browser only); every step is still held to the read-only rule.
            hs=b.session(spec['session_id'])
            if spec.get('mode')=='research' and hs.get('health') and args.get('runtime_context'):
                context=self.context(args.get('runtime_context'))
                self.start(r,spec,context,'health_autostarted')
                try:b.telegram('Reading your '+b.health_label(hs['health'])+' health portal, read-only, in your own browser. Stop: /webstop '+r['id'])
                except Exception:pass
                return {**self.public(self.row(r['id'])),'autostarted':True,'next':'Started read-only under the owner\'s health reading permission; no /webtask is needed. '
                        'Continue with web_task_step (open pages, follow links, navigation buttons only), save results with health_labs_capture, and finish with web_task_complete.'}
            # Owner's standing permission for this saved login (/siteauto NAME on): an autonomous task starts at once.
            # Authority is that native owner setting; final submissions, payment, sign-in and account settings still stop.
            if spec.get('mode') in ('autonomous','research') and spec.get('site_login') and spec['site_login'] in b.task_autostart() and args.get('runtime_context'):
                context=self.context(args.get('runtime_context'))
                self.start(r,spec,context,'autostarted')
                b.send_with_buttons('BROWSER TASK STARTED — '+r['id']+' (your standing permission for your '+spec['site_login']+' login; /siteauto '+spec['site_login']+' off turns it off)\n\n'+preview(spec)+
                    '\n\nNothing is submitted without you: the final submit comes to you for approval with every entry listed.\nPause: /webpause '+r['id']+'  Stop: /webstop '+r['id'],self.buttons(r['id'],spec))
                return {**self.public(self.row(r['id'])),'autostarted':True,'next':'Started under the owner\'s standing permission for this saved login; no /webtask is needed. Continue now with web_task_step and fill the whole form yourself; send web_browser_review only for the final submit (or another stop).'}
            grant=self.read_grant(r,spec) if args.get('runtime_context') else None
            if grant:
                context=self.context(args.get('runtime_context'))
                self.start(r,spec,context,'read_grant_reused')
                b.event(r['id'],'read_grant',{'from':grant['id']})
                from broker import owner_clock
                b.send_with_buttons('READ-ONLY TASK STARTED — '+r['id']+'\nUnder your approval of read-only task '+grant['id']+' at '+owner_clock(grant['at'])+
                    ' (same website, same browser; it covers read-only tasks there until '+owner_clock(grant['until'])+'). Nothing to approve.\n\n'+preview(spec)+
                    '\n\nPause: /webpause '+r['id']+'  Stop: /webstop '+r['id'],self.buttons(r['id'],spec))
                return {**self.public(self.row(r['id'])),'autostarted':True,'next':'Started read-only under the owner\'s approval of read-only task '+grant['id']+
                        ' on this website and browser (it covers read-only tasks here for 4 hours); no /webtask is needed. Continue with web_task_step and finish with web_task_complete.'}
            b.send_with_buttons('BROWSER TASK REVIEW — '+r['id']+'\n\n'+preview(spec)+'\n\nApprove this task scope: tap ✅ Copy approval line below, then paste and send it (or send the entire line):\n/webtask '+r['id']+' '+r['hash'][:16]+'\n'+(('Free booking inside these limits: no further approval; you get the confirmation. Anything with a price or outside the limits comes back to you. ' if spec.get('free_booking_auto_confirm') else 'You will get one more approval before the final order/booking. ') if spec.get('mode')=='autonomous' else 'Final submissions still require /webapprove. ')+'Approving replaces any older task on this browser. '+'Pause: /webpause '+r['id']+'  Stop: /webstop '+r['id'],self.buttons(r['id'],spec,approve='/webtask '+r['id']+' '+r['hash'][:16]))
            with b.db() as db:db.execute("UPDATE web_tasks SET status='reviewed',reviewed=? WHERE id=?",(time.time(),r['id']))
            return {'id':r['id'],'status':'reviewed','review_delivered_to_owner':True}
        if action=='task_activate':
            if not privileged:raise ValueError('Only the native Telegram owner command can activate a browser task.')
            import approval_hash   # 0.55.1 (M1): the full hash of the scope about to start must equal what was reviewed
            if not approval_hash.bound(args.get('hash'),r['hash'],self.digest(json.loads(r['spec']))):raise ValueError('Approval does not match this exact task scope.')
            context=self.context(args.get('context'))
            if r['status']=='active':self.same_context(r,context);return self.public(r)
            if r['status']!='reviewed' or not r['reviewed'] or not 0<=time.time()-r['reviewed']<=600:raise ValueError('A fresh task review is required.')
            self.start(r,spec,context)
            return self.public(self.row(r['id']))
        if action=='task_requirements':
            # 0.54.0: the task's own requirements, written by the assistant from the task's words before its first step (each filter, the
            # count asked for, the order, the section, what the answer must contain); checked off with the page that shows each, at the end.
            self.model_context(r,args.get('runtime_context'))
            items=args.get('requirements')
            if not isinstance(items,list) or not 1<=len(items)<=10:raise ValueError('requirements: 1 to 10 short lines, each one thing the task asks for, in its own words.')
            items=[' '.join(self.text(str(x),150).split()) for x in items]
            if not all(items):raise ValueError('Each requirement is a short line of text.')
            b.event(r['id'],'requirements',{'items':items})
            return {'id':r['id'],'requirements':[{'n':i+1,'requirement':x} for i,x in enumerate(items)],
                    'next':'Now take the first step. Before the final answer, check each requirement off in web_task_complete (requirements_check) with the page that shows it.'}
        if action=='task_step':
            self.model_context(r,args.get('runtime_context'))
            self.active(r['id']);b.hold(except_plan=b.repeat_arg(args));step_began=time.time()   # 0.56.1: a PRESS AGAIN review is not held up by the press it repeats
            # 0.52.1 (/webbench pilot): a case has a step limit (50, as WebBench counts); past it no further step is taken.
            limit=b.bench.pilot.step_gate() if getattr(b,'bench',None) else None
            if limit:
                b.event(r['id'],'bench_step_limit');return {'id':r['id'],'status':'test_limit','stop_reason':'step_limit','reason':limit}
            if spec.get('mode')=='research' and int(r.get('steps_used') or 0)==0 and not self.requirements(r['id']):
                return {'id':r['id'],'status':'requirements_first','stop_reason':'requirements',
                        'next':'Before the first step, write what this task asks for with web_task_requirements (id=%s): each filter, the count, the order, '
                               'the section and what the answer must contain, in the task\'s own words. Then take this step again.' % r['id']}
            rid=self.text(args.get('request_id'),100);fingerprint=self.digest(args.get('steps'))
            with b.db() as db:previous=db.execute('SELECT * FROM web_task_requests WHERE request_id=?',(rid,)).fetchone()
            if previous:
                if previous['task_id']!=r['id'] or previous['fingerprint']!=fingerprint:raise ValueError('Request ID belongs to another task step revision.')
                saved=b.plan(previous['plan_id'])
                if saved['status'] in ('completed','stale','uncertain','verification_pending','acknowledged_uncertain','executing','not_dispatched','fields_incomplete','left_site'):return b.public_plan(saved)
            try:p=b.call('prepare',{'id':spec['session_id'],'request_id':args.get('request_id'),'steps':args.get('steps'),'task_id':r['id'],**({'repeat_of':args['repeat_of']} if args.get('repeat_of') is not None else {})})
            except ValueError as e:
                if str(e).startswith('bot_check:'):return self.bot_check(r,spec)
                if spec.get('mode') in ('research','autonomous'):raise ValueError(str(e)+' '+self.ladder(r,spec)) from None
                raise
            if isinstance(p,dict) and p.get('routed_signin'):
                # 0.56.1 (F14): the page is a screen of a vault sign-in the owner approved, and the step ran as that sign-in's own
                # step (signin_vault.route_prepare). It is not a task step: no plan, no count against the task.
                b.event(r['id'],'signin_step',{'did':str(p.get('did') or '')[:120],'status':str(p.get('step_status') or '')[:40]})
                return {**p,'id':r['id'],'signin_request':p.get('request')}
            saved=b.plan(p['id'])
            with b.db() as db:db.execute('INSERT OR IGNORE INTO web_task_requests VALUES(?,?,?,?)',(rid,r['id'],fingerprint,p['id']))
            if saved['status'] in ('completed','stale','uncertain','verification_pending','acknowledged_uncertain','executing','not_dispatched','fields_incomplete','left_site'):return b.public_plan(saved)
            plan=json.loads(saved['plan'])
            preapproved=False
            if plan.get('repeat_of') and spec.get('mode')!='research':
                # 0.56.1: pressing an unconfirmed button again is never covered by a task's own authority, however the task was
                # approved. It goes to the owner on its own PRESS AGAIN card (the journal refuses it without that approval too).
                b.event(r['id'],'review_needed',{'reason':'press_again','plan':p['id']})
                return {'id':r['id'],'status':'needs_separate_review','stop_reason':'press_again','action_id':p['id'],
                        'reason':'Pressing an unconfirmed button again is the owner\'s decision. Send web_browser_review for this action_id: the owner gets a PRESS AGAIN card. Do not ask for approval in your reply.'}
            if spec.get('mode')=='research':
                # 0.19.2: read-only task. Anything outside it is refused here; no review is offered and nothing runs.
                from task_policy import research_decision
                allowed,reason=research_decision(spec,plan)
                if not allowed:
                    with b.db() as db:db.execute("UPDATE plans SET status='cancelled' WHERE id=? AND status='prepared'",(p['id'],))
                    b.event(r['id'],'read_only_refused',{'reason':reason})
                    guide=STOP_GUIDANCE['read_only'] if reason=='read_only' else STOP_GUIDANCE.get(reason,STOP_GUIDANCE['read_only']).replace('SESSION_ID',spec['session_id'])+' (This is a read-only task: do not send web_browser_review.)'
                    return {'id':r['id'],'status':'refused_read_only','stop_reason':reason,'reason':guide,'route_ladder':self.ladder(r,spec)}
            elif spec.get('mode')=='autonomous':
                allowed,reason=autonomous_decision(spec,plan)
                preapproved=allowed and reason=='final_preapproved'
                if not allowed:
                    # 0.53.0: the rule that sent this step to the owner is kept with the task, so over-asking can be seen afterwards
                    b.event(r['id'],'review_needed',{'reason':reason,'plan':p['id'],'labels':[space((x.get('control') or {}).get('label') or '')[:80] for x in plan.get('steps',[])][:8]})
                    out={'id':r['id'],'status':'over_limit' if reason=='over_limit' else 'needs_separate_review','stop_reason':reason,
                        'action_id':p['id'],'reason':STOP_GUIDANCE[reason].replace('SESSION_ID',spec['session_id'])}
                    if reason=='over_limit':
                        out.update(detected_total=plan.get('detected_total'),spend_limit_usd=spec.get('spend_limit_usd'))
                        with b.db() as db:db.execute("UPDATE plans SET status='cancelled' WHERE id=? AND status='prepared'",(p['id'],))
                    return out
            elif not routine_allowed(spec,plan):
                return {'id':r['id'],'status':'needs_separate_review','action_id':p['id'],'reason':'This step is outside the approved routine scope. Use web_browser_review; do not execute it automatically.'}
            # Exact grants match by label, so duplicates are ambiguous. Autonomous
            # steps are frozen to the snapshot ref and a unique private selector.
            snap=b.snapshot(b.session(spec['session_id'])) if spec.get('mode') not in ('autonomous','research') else {'controls':[]}
            for step in (plan['steps'] if spec.get('mode') not in ('autonomous','research') else []):
                if step['kind']!='navigate' and sum(space(c['label'])==space(step['control']['label']) for c in snap['controls'])!=1:
                    return {'id':r['id'],'status':'needs_separate_review','action_id':p['id'],'reason':'The approved label matches multiple controls. Separate exact action review is required.'}
            with b.db() as db:
                old=db.execute('SELECT task_id FROM web_task_actions WHERE plan_id=?',(p['id'],)).fetchone()
                if not old:
                    current=db.execute('SELECT steps_used FROM web_tasks WHERE id=?',(r['id'],)).fetchone()
                    if current['steps_used']>=spec['max_steps']:raise ValueError('Task action limit reached. A fresh owner-approved task is required.')
                    db.execute('INSERT INTO web_task_actions VALUES(?,?)',(p['id'],r['id']))
                    db.execute('UPDATE web_tasks SET steps_used=steps_used+1 WHERE id=?',(r['id'],))
            if preapproved:
                # Authority: the owner's /webtask approval of this exact free-booking scope.
                with b.db() as db:db.execute('UPDATE plans SET reviewed=? WHERE id=?',(time.time(),p['id']))
                saved=b.plan(p['id'])
            result=b.perform(saved);self.after_action(r['id'],result['status'])
            result=self.budget(r['id'],spec,result,plan,took=time.time()-step_began)
            if spec.get('mode') in ('research','autonomous') and isinstance(result,dict):
                with b.db() as db:e=db.execute("SELECT detail FROM task_events WHERE task_id=? AND kind='step' ORDER BY rowid DESC LIMIT 1",(r['id'],)).fetchone()
                try:changed=json.loads(e['detail']).get('changed') if e and e['detail'] else None
                except ValueError:changed=None
                if changed is False or result.get('status') in ('stale','not_dispatched','left_site'):result={**result,'route_ladder':self.ladder(r,spec)}
            if preapproved:
                b.event(r['id'],'final_preapproved',{'plan':p['id'],'status':result['status']})
                label=next((st['control']['label'] for st in reversed(plan['steps']) if st['kind']=='click'),'')   # 0.55.0: the button of a type-then-send
                try:b.provider.telegram('FREE BOOKING CONFIRMED UNDER YOUR TASK APPROVAL — '+r['id']+'\nClicked "'+label[:80]+'" on '+plan.get('url','')[:200]+'\nNo price or payment field was on the page, and it showed a date/time/place inside your limits.\nResult: '+result['status']+'. I will send the site\'s confirmation next; nothing else is changed.')
                except Exception:pass
                b.screenshot_to_owner(b.session(spec['session_id']),'Page right after the free booking was confirmed (task '+r['id']+').')
                result={**result,'final_preapproved':True,'next':'Read a fresh snapshot, then call web_task_complete to record the visible confirmation, and send the owner the confirmation details.'}
            return result
        if action=='task_complete':
            self.model_context(r,args.get('runtime_context'))
            if r.get('worker_key') and (args.get('runtime_context') or {}).get('sessionKey')==r['worker_key']:
                raise ValueError('The final check belongs to the main conversation: stop here and report; it will read the confirmation and complete the task.')
            if r['status']=='complete':return self.public(r)
            self.active(r['id']);b.hold()
            if spec.get('mode')=='research':
                # 0.19.2: a read-only task ends with the answer it read; there is no final action to verify.
                snap=b.snapshot(b.session(spec['session_id']))
                checked=self.check_answer(r,spec,args,snap)
                outcome={'research':True,'answer':self.text(str(args.get('answer') or ''),1500),'url':snap.get('url','')[:500],'title':snap.get('title','')[:200],
                         'lane':self.lane_of(spec),'browser_session':spec['session_id'],**checked}
                b.event(r['id'],'complete',{'confirmation':'research answer','url':outcome['url'][:200]})
                try:
                    with b.db() as db:
                        rows=db.execute('SELECT kind,label,cls,page_sig,value_key,tag,ctype FROM task_journal WHERE task_id=? ORDER BY id',(r['id'],)).fetchall()
                    intent=spec['title']+' — '+spec['goal']
                    if not b.session(spec['session_id']).get('health'):   # 0.38.0: nothing is learned from a health portal
                        b.memory.record(site_of_spec(spec),intent,rows,1,r['id']);b.playbooks.learn(site_of_spec(spec),intent,rows)
                except Exception:pass
                with b.db() as db:db.execute("UPDATE web_tasks SET status='complete',result=? WHERE id=?",(json.dumps(outcome),r['id']))
                try:b.routes.record_session(b.session(spec['session_id']),1,'read','t:'+r['id'])   # 0.48.0: route history
                except Exception:pass
                self.end_browser(r,spec,outcome)   # 0.56.0-h1: a browser on the owner's own computer stays open
                with b.db() as db:db.execute('UPDATE web_tasks SET result=? WHERE id=?',(json.dumps(outcome),r['id']))
                return self.public(self.row(r['id']))
            if not spec['completion_text'] and spec.get('mode')!='autonomous':raise ValueError('This task has no approved completion marker; ask the owner to verify the result before stopping.')
            with b.db() as db:
                final=db.execute("SELECT id,plan FROM plans WHERE task_id=? AND status='completed' AND reviewed IS NOT NULL ORDER BY rowid DESC LIMIT 1",(r['id'],)).fetchone()
            if not final:raise ValueError('A separately owner-approved final action has not completed.')
            from task_policy import COMMIT
            steps=json.loads(final['plan'])['steps']
            from task_policy import FINAL,SOFT_FINAL
            # 0.55.0 (release 4.4): the final action can be a type-then-send review: entries, then the button that sends them, last.
            if len(steps)>1 and steps[-1]['kind']=='click' and all(st['kind'] in ('fill','select') for st in steps[:-1]):steps=steps[-1:]
            final_label=steps[0]['control']['label'] if steps and steps[0]['kind']=='click' else ''
            autonomous_final=spec.get('mode')=='autonomous' and (FINAL.search(final_label) or SOFT_FINAL.search(final_label))
            if len(steps)!=1 or steps[0]['kind']!='click' or not (steps[0]['control']['type']=='submit' or COMMIT.search(final_label) or autonomous_final):
                raise ValueError('The last approved action was not a final submission/commitment.')
            snap=b.snapshot(b.session(spec['session_id']))
            if spec['completion_text']:
                if spec['completion_text'] not in snap['text']:raise ValueError('The expected confirmation is not visible. Inspect the site; never repeat a submission.')
                outcome={'confirmation':spec['completion_text'],'approved_final_action_id':final['id']}
            else:
                # Nov 4 CVS: "Good news! The owner is all set." was not recognized, so a real booking stayed open.
                found=re.search(r"[^\n]{0,80}\b(thank you|order (?:number|#|no\.?)|confirmation (?:number|#|code)|(?:order|booking|reservation|appointment|visit|vaccination|absence|request|application|claim) (?:is |was |has been )?(?:confirmed|placed|received|booked|scheduled|submitted)|(?:you'?re|you are|is|are) (?:all set|booked|confirmed|scheduled)|see you (?:on|at|then|soon))\b[^\n]{0,120}",snap['text'],re.I)
                if not found:raise ValueError('No confirmation is visible yet. Inspect the page and report what it shows; never repeat the final submission.')
                outcome={'confirmation':' '.join(found.group(0).split())[:200],'confirmation_rule':'visible confirmation phrase after the owner-approved final action','approved_final_action_id':final['id']}
            b.event(r['id'],'complete',{'confirmation':outcome.get('confirmation','')[:200]})
            try:
                with b.db() as db:
                    rows=db.execute('SELECT kind,label,cls,page_sig,value_key,tag,ctype FROM task_journal WHERE task_id=? ORDER BY id',(r['id'],)).fetchall()
                    ev=[x['kind'] for x in db.execute('SELECT kind FROM task_events WHERE task_id=?',(r['id'],))]
                intent=spec['title']+' — '+spec['goal']
                if not b.session(spec['session_id']).get('health'):b.memory.record(site_of_spec(spec),intent,rows,ev.count('owner_approval')+(0 if 'autostarted' in ev else 1),r['id'])
                b.playbooks.learn(site_of_spec(spec),intent,rows)   # Phase 7: 3+ similar successes -> playbook (rebuilt = healed)
            except Exception:pass
            if not self.pilot_held(r['id'],'task complete: '+outcome.get('confirmation','')[:200],spec):
                b.screenshot_to_owner(b.session(spec['session_id']),'Task '+r['id']+' complete: '+spec['title']+'\nConfirmation seen: '+outcome.get('confirmation','')[:200])
            with b.db() as db:db.execute("UPDATE web_tasks SET status='complete',result=? WHERE id=?",(json.dumps(outcome),r['id']))
            try:b.routes.record_session(b.session(spec['session_id']),1,'read' if spec.get('mode')=='research' else 'act','t:'+r['id'])   # 0.48.0: route history
            except Exception:pass
            self.end_browser(r,spec,outcome)   # 0.56.0-h1: a browser on the owner's own computer stays open
            with b.db() as db:db.execute('UPDATE web_tasks SET result=? WHERE id=?',(json.dumps(outcome),r['id']))
            return self.public(self.row(r['id']))
        if action in ('task_pause','task_resume','task_stop'):
            if not privileged:raise ValueError('Only the authenticated owner can change task execution state.')
            # 0.19.1 (Nov 6 QA): /webstop works from any conversation and on a task never activated: stopping only removes authority.
            if action!='task_stop':self.same_context(r,args.get('context'))
            if action=='task_resume':
                if r['status'] in ('paused','awaiting_approval'):
                    with b.db() as db:
                        db.execute("UPDATE plans SET status='cancelled' WHERE id=? AND task_id=? AND status IN ('prepared','reviewed')",(r['pending_action'],r['id']))
                        db.execute("UPDATE web_tasks SET status='active',pending_action=NULL WHERE id=?",(r['id'],))
                elif r['status']=='needs_attention':
                    b.hold()
                    with b.db() as db:db.execute("UPDATE web_tasks SET status='active',pending_action=NULL WHERE id=?",(r['id'],))
                elif r['status']!='active':raise ValueError('Task cannot resume: '+r['status'])
            elif action=='task_pause':
                if r['status'] not in ('active','awaiting_approval'):raise ValueError('Task cannot pause: '+r['status'])
                with b.db() as db:db.execute("UPDATE web_tasks SET status='paused' WHERE id=?",(r['id'],))
            else:
                if r['status'] in ('complete','cancelled'):return self.public(r)
                with b.db() as db:
                    db.execute("UPDATE web_tasks SET status='cancelled' WHERE id=?",(r['id'],))
                    db.execute("UPDATE plans SET status='cancelled' WHERE task_id=? AND status IN ('prepared','reviewed')",(r['id'],))
                try:b.call('close',{'id':spec['session_id']})
                except Exception:pass
                b.event(r['id'],'stopped')
            return self.public(self.row(r['id']))
        if action=='task_resume_claim':
            if not privileged:raise ValueError('Continuation receipts are native-owner only.')
            self.same_context(r,args.get('context'))
            if r['status'] not in ('active','awaiting_approval','needs_attention'):return {'claimed':False,'status':r['status']}
            event=self.text(args.get('event_id'),120)
            with b.db() as db:
                old=db.execute('SELECT status FROM web_task_resumes WHERE event_id=?',(event,)).fetchone()
                if old:return {'claimed':False,'status':old['status']}
                # 0.19.2 (Nov 6 compat run): a continuation that never ran (a heartbeat wake the gateway dropped) no longer blocks
                # /webcontinue forever: in-progress receipts older than 15 minutes are stale.
                # 0.39.1: a run may now be waited on for 32 minutes (directrun CHAT_RUN_WAIT_MS); a 15-minute window would let a
                # /webcontinue start a second run beside one that is still working. 35 minutes outlasts any run.
                running=db.execute("SELECT status FROM web_task_resumes WHERE task_id=? AND status IN ('claimed','accepted','wake_requested','run_started') AND updated>?",(r['id'],time.time()-RUN_WINDOW_S)).fetchone()
                if running:return {'claimed':False,'status':'continuation_in_progress'}
                db.execute('INSERT INTO web_task_resumes VALUES(?,?,?,?)',(event,r['id'],'claimed',time.time()))
            return {'claimed':True,'id':r['id'],'event_id':event}
        if action=='task_resume_receipt':
            if not privileged:raise ValueError('Continuation receipts are native-owner only.')
            self.same_context(r,args.get('context'));state=args.get('status')
            if state not in ('accepted','wake_requested','run_started','completed','failed','cancelled','admission_unconfirmed'):raise ValueError('Invalid continuation status.')
            with b.db() as db:db.execute('UPDATE web_task_resumes SET status=?,updated=? WHERE task_id=? AND event_id=?',(state,time.time(),r['id'],args.get('event_id')))
            # 0.39.1: a run that failed left no trace of why. The reason is the gateway's own short error text, kept for the report.
            if state=='failed' and args.get('reason'):b.event(r['id'],'run_failed',{'run':str(args.get('event_id') or '')[:40],'reason':re.sub(r'https?://\S+','<link>',space(str(args.get('reason'))))[:200]})
            return {'recorded':True}
        raise ValueError('Unknown browser task operation.')

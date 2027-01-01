"""Fill/submit journal and verify-before-retry (web 0.17.0, PROCURATOR browsing plan Phase 1, §4.1).

Every browser act is journaled as nav | fill | select | click | submit. A submit is a click the broker classed
final or commit when it prepared the step. A submit is never pressed twice for the same target on the same page
unless a read-only check of the live page PROVES the earlier press failed (an error that was not on the page before
that press) AND the owner approved it again after the earlier press (a fresh /webapprove of a new review).
0.19.1 (Nov 6 QA, T3-04): "the button is still there and no confirmation is shown" is NOT proof of failure (single-page
forms keep their button after a successful submit); it is unknown, and unknown blocks. The owner can look and press it
themselves with /webtakeover.
"""
import hashlib
import json
import re
import time
import urllib.parse

from task_policy import classify_target, space

CONFIRMED = re.compile(r"\b(thank you(?! for (?:visiting|shopping|choosing|your interest))|order (?:number|#|no\.?)|confirmation (?:number|#|code)|reference (?:number|#|no\.?)|(?:order|booking|reservation|appointment|visit|vaccination|absence|request|application|claim|report|leave) (?:is |was |has been )?(?:confirmed|placed|received|booked|scheduled|submitted|filed)|(?:you'?re|you are|is|are) (?:all set|booked|confirmed|scheduled)|successfully (?:submitted|sent|filed|booked|scheduled|placed))\b", re.I)
# New lines after a press (not on the page before it) that read as success or as failure.
SUCCESS_WORDS = re.compile(r'\b(confirmed|submitted|success(?:ful(?:ly)?)?|received|completed?|scheduled|booked|placed|saved|sent|thank you)\b', re.I)
FAILED = re.compile(r"(\berror\b|\bfailed\b|could not be (?:submitted|processed|completed|saved|sent)|\bunable to\b|\btry again\b|please (?:correct|fix|re-?enter|check)|\bis required\b|\bare required\b|\binvalid\b|\bnot (?:been )?(?:submitted|saved|processed|sent)\b|went wrong)", re.I)

def line_hashes(text, limit=600):
    """Fingerprints of the page's lines (no text kept), so a later check can tell which lines are new since a press."""
    out = []
    for ln in (text or '').splitlines():
        ln = ' '.join(ln.split())
        if ln:
            h = hashlib.sha1(ln.lower().encode()).hexdigest()[:12]
            if h not in out:
                out.append(h)
        if len(out) >= limit:
            break
    return out

ALREADY = re.compile(r'\b(already (?:been )?(?:submitted|reported|received|filed|entered|scheduled|booked|requested|placed|exists?|on file)|duplicate (?:request|entry|submission|absence|claim|order)|previously (?:submitted|reported|filed))\b', re.I)

def page_key(url):
    p = urllib.parse.urlsplit(url or '')
    return p.scheme + '://' + (p.hostname or '') + p.path

def tick_box(step):
    """0.60.1 (Jan 1, an insurer's e-signature page): a click on a tick box. Whether it took is read off the box itself (driver 0.53.1), so it
    is never an unconfirmed submission: it keeps its card where it agrees to something, and it may be pressed again."""
    c = step.get('control') or {}
    return step.get('kind') == 'click' and not step.get('submits') and ((c.get('tag') == 'input' and c.get('type') == 'checkbox') or c.get('role') == 'checkbox')

def step_kind(step, plan):
    if tick_box(step):
        return 'click'
    if step.get('again') and step['kind'] in ('click', 'key'):
        return 'click'           # 0.59.20: an item out of a cart, a change in iCloud (its own card each time): never kept to one press
    if step['kind'] == 'navigate':
        return 'nav'
    if step['kind'] in ('fill', 'select', 'upload'):
        return step['kind']
    if step['kind'] in ('hover', 'drag', 'slide') or step.get('press') == 'right' or (step.get('again') and step['kind'] == 'drag'):
        return 'click'           # 0.60.0: looking, moving, setting a slider: each may be done again; what commits had its card
    if step['kind'] == 'click_xy':
        return 'click'           # position clicks are never final/commit (refused at prepare)
    if step['kind'] == 'account_box':
        return 'click'           # 0.59.14: a sign-in may be needed again on the same page; its card, when it needs one, is asked each time
    if step['kind'] == 'key':    # 0.55.1 (R2-B): Enter is classed at prepare as the form's own submit button would be (classify_key)
        return 'submit' if (step.get('target_class') or {}).get('class') in ('final', 'commit') else 'click'
    cls = (step.get('target_class') or classify_target(step['control'], {'url': plan.get('url'), 'total': plan.get('detected_total')}))['class']
    return 'submit' if cls in ('final', 'commit') else 'click'

def key_no(i, plan):
    """0.55.0 (release 4.4): the button of a type-then-send review is keyed like a button reviewed alone (step 0), so a press made
    either way is recognised by the other: a second press is never offered because it was planned differently."""
    steps = plan.get('steps') or []
    if i > 0 and i == len(steps) - 1 and steps[i].get('kind') in ('click', 'key') and all(s.get('kind') in ('fill', 'select') for s in steps[:i]):
        return 0
    return i

def idempotency_key(scope, step_no, step, plan):
    """sha256(task, step number in the plan, target, page). The target is its label/type/form, not the snapshot ref,
    so a reload that renumbers refs still lands on the same key."""
    # 0.55.1 (R2-B): Enter in a field sends its form the way the form's first submit button does, so it is keyed as that button:
    # a press made one way is recognised when it is offered the other way.
    c = (step.get('submits') if step.get('kind') == 'key' else None) or step.get('control') or {}
    target = '|'.join([space(c.get('label', '')), c.get('type') or '', c.get('tag') or '', page_key(c.get('form_action') or '')]) if c else (
        'xy|' + space((step.get('probe') or {}).get('label', '')) if step.get('kind') == 'click_xy' else step.get('url', ''))
    return hashlib.sha256('\n'.join([scope, str(step_no), target, page_key(plan.get('url'))]).encode()).hexdigest()

class Journal:
    def __init__(self, broker):
        self.b = broker
        with broker.db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS task_journal(id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT,session_id TEXT,
              plan_id TEXT,step_no INTEGER,kind TEXT,cls TEXT,label TEXT,url TEXT,idempotency_key TEXT,ts REAL,submitted_at REAL,
              verify_result TEXT,approved REAL)''')
            db.execute('CREATE INDEX IF NOT EXISTS task_journal_key ON task_journal(idempotency_key)')
            cols = [r['name'] for r in db.execute('PRAGMA table_info(task_journal)')]
            for col in ('screenshot_hash', 'page_sig', 'value_key', 'tag', 'ctype', 'target_key', 'repeat_of'):   # repeat_of (0.56.1): the journal id of the unconfirmed press this one repeats
                if col not in cols:
                    db.execute('ALTER TABLE task_journal ADD COLUMN %s TEXT' % col)

    def prior_submit(self, key, target_key=None, session_id=None):
        """The last press of this button: in this task (key), or (0.55.1, R2-B) in this browser by any task (target_key)."""
        with self.b.db() as db:
            r = db.execute("SELECT * FROM task_journal WHERE idempotency_key=? AND kind='submit' AND submitted_at IS NOT NULL ORDER BY id DESC LIMIT 1", (key,)).fetchone()
            if not r and target_key and session_id:
                r = db.execute("SELECT * FROM task_journal WHERE target_key=? AND session_id=? AND kind='submit' AND submitted_at IS NOT NULL ORDER BY id DESC LIMIT 1",
                               (target_key, session_id)).fetchone()
        return dict(r) if r else None

    def verify_submitted(self, s, prior, completion_text=''):
        """Read the live page (no reload: reloading a posted page can send it again) and decide
        submitted | not_submitted | unknown. not_submitted means PROVEN failed (a new error since the press); only that
        lets a freshly approved re-press through. Everything unclear is unknown and blocks."""
        try:
            snap = self.b.snapshot(s)
        except Exception:
            return 'unknown', 'the page could not be read'
        return self.judge(snap, prior, completion_text)

    def judge(self, snap, prior, completion_text=''):
        """0.56.1: the verdict of verify_submitted from a page read the caller already has (the reads 5, 15 and 45 seconds
        after an unconfirmed press use one read for the verdict and for what the button and the form look like)."""
        text = snap.get('text') or ''
        if completion_text and completion_text in text:
            return 'submitted', 'the task\'s confirmation text is on the page'
        m = ALREADY.search(text) or CONFIRMED.search(text)
        if m:
            line = next((ln for ln in text.splitlines() if m.group(0) in ln), m.group(0))
            return 'submitted', 'the page says: "' + ' '.join(line.split())[:160] + '"'
        before_plan = {}
        try:
            before_plan = json.loads(self.b.plan(prior['plan_id'])['plan'])
        except Exception:
            pass
        before = set(before_plan.get('text_lines') or [])
        lines = [' '.join(ln.split()) for ln in text.splitlines() if ln.strip()]
        new = [ln for ln in lines if hashlib.sha1(ln.lower().encode()).hexdigest()[:12] not in before] if before else []
        ok_line = next((ln for ln in (new if before else lines) if SUCCESS_WORDS.search(ln)), None)
        if ok_line:
            return 'submitted', 'the page now says: "' + ok_line[:160] + '"'
        if page_key(snap.get('url')) != page_key(prior['url']):
            return 'unknown', 'the page moved on since the earlier press (' + page_key(snap.get('url'))[:120] + ')'
        # 0.21.0 (health foundation; Nov 6 review finding): only an error BOUND TO THE SUBMITTED FORM proves the press failed —
        # an alert inside that form or one of its fields marked invalid, new since the press. A page-wide error (a banner, a
        # sidebar widget, a cookie notice) says nothing about the submission and never unlocks a second press.
        pressed = next((st for st in before_plan.get('steps') or [] if st.get('kind') == 'click'), {}) or {}
        form = str((pressed.get('control') or {}).get('form_action') or '')
        if 'form_errors' not in snap:
            return 'unknown', 'this browser driver does not report form-bound errors, so the earlier press cannot be proven failed'
        old_form = {(e.get('form'), e.get('text')) for e in before_plan.get('form_errors') or [] if isinstance(e, dict)}
        fresh = [e for e in snap.get('form_errors') or [] if isinstance(e, dict) and (e.get('form'), e.get('text')) not in old_form]
        if form:
            fresh = [e for e in fresh if str(e.get('form') or '') == form or form.endswith(str(e.get('form') or '#')) or str(e.get('form') or '#').endswith(form)]
        if fresh:
            return 'not_submitted', 'the submitted form shows an error since the earlier press: "' + ' '.join(str(fresh[0].get('text')).split())[:160] + '"'
        if any(e for e in snap.get('page_errors') or [] if isinstance(e, str) and e not in set(before_plan.get('page_errors') or [])):
            return 'unknown', 'a new message appeared on the page but it is not attached to the submitted form, so the press may still have gone through'
        return 'unknown', 'no confirmation and no error on the page since the earlier press, so it may have gone through'

    @staticmethod
    def entries_sig(values, steps=()):
        """0.58.3: what a form will hold when its button is pressed, as a comparable value: each named field's value and tick,
        with what the step itself types or chooses put in place."""
        held = {}
        for v in values or []:
            name = space(v.get('label') or '')
            if name and not re.fullmatch(r'e\d+', name):
                held[name] = (space(str(v.get('value') or '')), bool(v.get('checked')))
        for st in steps or []:
            name = space((st.get('control') or {}).get('label') or '')
            if st.get('kind') in ('fill', 'select') and name:
                held[name] = (space(str(st.get('value') or '')), held.get(name, ('', False))[1])
        return sorted(held.items())

    def new_save(self, values, steps, prior):
        """0.58.3 (B1, B7): under a task's save grant, Save pressed again on the same page with DIFFERENT entries is a different
        save (the owner's own profile edited twice, or a field corrected after the site rejected it), not a second press of the
        same one. The same entries again are still a second press. At most three presses of one button in a task."""
        try:
            before = json.loads(self.b.plan(prior['plan_id'])['plan'])
        except Exception:
            return False
        if self.entries_sig(values, steps) == self.entries_sig(before.get('visible_form_values'), before.get('steps')):
            return False
        with self.b.db() as db:
            n = db.execute("SELECT COUNT(*) FROM task_journal WHERE idempotency_key=? AND kind='submit' AND submitted_at IS NOT NULL", (prior['idempotency_key'],)).fetchone()[0]
        return n < 3

    def check(self, p, approved, grant=None):
        """Before an act runs. Returns None to proceed, or a refusal {reason, verify, detail}."""
        plan = json.loads(p['plan'])
        scope = p.get('task_id') or p['session_id']
        for i, step in enumerate(plan['steps']):
            if step_kind(step, plan) != 'submit':
                continue
            key = idempotency_key(scope, key_no(i, plan), step, plan)
            prior = self.prior_submit(key, idempotency_key('', key_no(i, plan), step, plan), p['session_id'])
            if not prior:
                continue
            if grant == 'save' and self.new_save(plan.get('visible_form_values'), plan.get('steps'), prior):
                continue
            completion = ''
            if p.get('task_id'):
                try:
                    completion = json.loads(self.b.tasks.row(p['task_id'])['spec']).get('completion_text') or ''
                except Exception:
                    pass
            verdict, detail = self.verify_submitted(self.b.session(p['session_id']), prior, completion)
            with self.b.db() as db:
                db.execute('UPDATE task_journal SET verify_result=? WHERE id=?', (verdict + ': ' + detail, prior['id']))
            if verdict != 'not_submitted':
                # 0.56.1 (Dec 2, practice quiz): an unconfirmed press used to block that button for good. The owner can now
                # approve ONE more press on a PRESS AGAIN card: the plan was prepared as a repeat of exactly this press
                # (repeat_of, part of the hashed plan), the owner's /webapprove came after it, and this press is not itself a
                # repeat. A page that says it went through still blocks. A task's own authority never repeats a press.
                rep = plan.get('repeat_of') or {}
                if (verdict == 'unknown' and rep.get('journal_id') == prior['id'] and not prior.get('repeat_of')
                        and approved and p.get('reviewed') and p['reviewed'] > prior['submitted_at']):
                    continue
                return {'reason': 'already_submitted' if verdict == 'submitted' else 'unclear', 'verify': verdict, 'detail': detail, 'label': prior['label'],
                        'at': prior['submitted_at'], 'plan': prior['plan_id'], 'repeated': bool(prior.get('repeat_of'))}
            fresh = approved and p.get('reviewed') and p['reviewed'] > prior['submitted_at']
            if not fresh:
                return {'reason': 'fresh_approval_needed', 'verify': verdict, 'detail': detail, 'label': prior['label'], 'at': prior['submitted_at']}
        return None

    def offer(self, scope, step, url, s, completion=''):
        """0.56.1: what before_offer finds, as data: None when the button may be offered, else {prior, verdict, detail}
        (verdict is submitted or unknown)."""
        if tick_box(step):
            return None
        key = idempotency_key(scope, 0, step, {'url': url})
        prior = self.prior_submit(key, idempotency_key('', 0, step, {'url': url}), (s or {}).get('id'))
        if not prior:
            return None
        try:
            snap = self.b.snapshot(s)       # one read serves the verdict and what the button and the form look like now
        except Exception:
            return {'prior': prior, 'verdict': 'unknown', 'detail': 'the page could not be read', 'snap': None}
        verdict, detail = self.judge(snap, prior, completion)
        if verdict == 'not_submitted':
            return None
        return {'prior': prior, 'verdict': verdict, 'detail': detail, 'snap': snap}

    def before_offer(self, scope, step, url, s, completion=''):
        """At prepare: a final/commit button already pressed on this page is not offered for approval again unless the
        page proves the earlier press failed. Returns None or the refusal text."""
        found = self.offer(scope, step, url, s, completion)
        if not found:
            return None
        prior, verdict, detail = found['prior'], found['verdict'], found['detail']
        when = time.strftime('%H:%M', time.localtime(prior['submitted_at']))
        return ('"%s" was already pressed on this page at %s and %s. It is not offered for approval again. Read the page, '
                'report the result (web_task_complete if this was the final step) and tell the owner; if the owner believes it did not go '
                'through the owner can check and press it themselves with /webtakeover %s.') % (prior['label'][:80], when,
                detail if verdict == 'unknown' else 'it went through (' + detail + ')', s['id'])

    def record(self, p, approved):
        plan = json.loads(p['plan'])
        scope = p.get('task_id') or p['session_id']
        now = time.time()
        rows = []
        with self.b.db() as db:
            for i, step in enumerate(plan['steps']):
                kind = step_kind(step, plan)
                c = step.get('control') or {}
                cls = (step.get('target_class') or {}).get('class') if c else None
                label = space(c.get('label', '')) if c else (space(step.get('description', '')) if step.get('kind') == 'click_xy' else step.get('url', ''))
                if step.get('kind') == 'upload':
                    label = label + ' ← ' + step['file']['name']
                if step.get('kind') == 'click_xy':
                    cls = (step.get('target_class') or {}).get('class')
                vk = re.fullmatch(r'\{\{\s*(owner\.[a-z0-9_.]+)\s*\}\}', str(step.get('value') or '').strip()) if kind == 'fill' else None
                cur = db.execute('INSERT INTO task_journal(task_id,session_id,plan_id,step_no,kind,cls,label,url,idempotency_key,ts,submitted_at,verify_result,approved,screenshot_hash,page_sig,value_key,tag,ctype,target_key,repeat_of) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (p.get('task_id'), p['session_id'], p['id'], i, kind, cls, label, plan.get('url', ''),
                     idempotency_key(scope, key_no(i, plan), step, plan), now, None, None, p.get('reviewed') if approved else None, step.get('screenshot_sha'),
                     json.dumps(plan.get('page_sig') or []), vk.group(1) if vk else None, c.get('tag') if c else None, c.get('type') if c else None,
                     idempotency_key('', key_no(i, plan), step, plan),
                     (plan.get('repeat_of') or {}).get('journal_id') if kind == 'submit' else None))
                rows.append((cur.lastrowid, kind))
        return rows

    def settle(self, rows, status, held=False):
        """A press counts as made unless the driver proved nothing was dispatched."""
        if status in ('not_dispatched', 'stale', 'refused_duplicate'):
            return
        if status == 'fields_incomplete' and held:
            return   # 0.55.0: a type-then-send whose entries did not all take: the driver proved it did not press the button
        with self.b.db() as db:
            for rid, kind in rows:
                if kind == 'submit':
                    db.execute('UPDATE task_journal SET submitted_at=? WHERE id=?', (time.time(), rid))

    def submits(self, task_id):
        with self.b.db() as db:
            rows = db.execute("SELECT label,url,submitted_at,verify_result FROM task_journal WHERE task_id=? AND kind='submit' AND submitted_at IS NOT NULL ORDER BY id", (task_id,)).fetchall()
        return [{'button': r['label'], 'page': page_key(r['url']), 'pressed_at': r['submitted_at'], 'last_check': r['verify_result']} for r in rows]

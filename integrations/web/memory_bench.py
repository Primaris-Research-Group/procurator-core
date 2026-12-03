"""The recall test (web 0.50.0): does memory find the right item? Decides whether search by meaning is added in 0.50.1.

Questions live on the box only (recall-test.json next to the memory index, mode 600), never in the repo: they are drawn from the
owner's real tasks, chats and matters. Each question names what should answer it: a source and a reference (task T-12, Drive file
ID, page address, chat turn), or words the answering item contains. The run is code only (no model): is the expected item among
the top 5 hits of memory_search for the question's words?

  draft   up to 30 candidates from what is indexed (recent tasks, matters, Drive documents, calls, notes), for the owner to edit
  run     answers every question; each miss is classed
            not stored     nothing in the index matches the expected item
            filtered out   the item exists but expired or is flagged
            other words    the item exists and the question's words did not find it (the case search by meaning fixes)
  The pass mark proposed in the plan is 24 of 30. Four or more "other words" misses means search by meaning goes into 0.50.1.
"""
import json
import os
import re
import time

MAX_QUESTIONS = 40
TOP = 5
PASS_MARK = 24
MEANING_MISSES = 4


class BenchError(ValueError):
    pass


class RecallBench:
    def __init__(self, index, path, now=time.time):
        self.ix, self.path, self.now = index, str(path), now

    def load(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
        except FileNotFoundError:
            return {'questions': [], 'runs': []}
        except ValueError:
            raise BenchError('The recall test file is not valid JSON; fix it on the Memory page.')
        return {'questions': list(d.get('questions') or [])[:MAX_QUESTIONS], 'runs': list(d.get('runs') or [])[-10:]}

    def save(self, d):
        tmp = self.path + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(d, f, indent=1, ensure_ascii=False)
        os.replace(tmp, self.path)

    @staticmethod
    def check(q):
        if not isinstance(q, dict) or not str(q.get('q') or '').strip():
            raise BenchError('Each question needs its text (q).')
        e = q.get('expect') if isinstance(q.get('expect'), dict) else {}
        if not (e.get('ref') or e.get('contains')):
            raise BenchError('Question "%s" needs expect.ref (T-12, a Drive file id, an address, or a chat turn number) or expect.contains.' % str(q['q'])[:60])
        out = {'q': str(q['q']).strip()[:300], 'expect': {k: str(v)[:240] for k, v in e.items() if k in ('source', 'ref', 'contains') and v}}
        for k in ('source', 'matter', 'note'):
            if q.get(k):
                out[k] = str(q[k])[:120]
        return out

    def set_questions(self, questions):
        if isinstance(questions, str):
            try:
                questions = json.loads(questions)
            except ValueError:
                raise BenchError('Paste the questions as JSON (a list).')
        if isinstance(questions, dict):
            questions = questions.get('questions')
        if not isinstance(questions, list):
            raise BenchError('The questions are a list.')
        d = self.load()
        d['questions'] = [self.check(q) for q in questions[:MAX_QUESTIONS]]
        self.save(d)
        return {'questions': len(d['questions'])}

    def draft(self, n=30):
        """Candidates from what is indexed: one per recent task, Drive document, call, note and matter. The owner rewrites the
        wording the way they would ask; the expected item is filled in."""
        out = []
        with self.ix.db() as db:
            for r in db.execute("SELECT ref, title FROM items WHERE source='task' AND part='request' ORDER BY ts DESC LIMIT 14"):
                out.append({'q': 'What did we find about %s?' % r['title'][:80], 'expect': {'source': 'task', 'ref': r['ref']}})
            for r in db.execute("SELECT ref, title FROM items WHERE source='drive' GROUP BY ref ORDER BY MAX(ts) DESC LIMIT 6"):
                out.append({'q': 'What does the document "%s" say?' % r['title'][:80], 'expect': {'source': 'drive', 'ref': r['ref']}})
            for r in db.execute("SELECT ref, title FROM items WHERE source='call' ORDER BY ts DESC LIMIT 4"):
                out.append({'q': 'What came out of the call: %s?' % r['title'][:80], 'expect': {'source': 'call', 'ref': r['ref']}})
            for r in db.execute("SELECT ref, text FROM items WHERE source='note' ORDER BY ts DESC LIMIT 4"):
                words = ' '.join(re.findall(r'[A-Za-z][\w-]{3,}', r['text'])[:5])
                out.append({'q': 'What do I have noted about %s?' % words, 'expect': {'source': 'note', 'ref': r['ref']}})
            for r in db.execute("SELECT matter, COUNT(*) n FROM items WHERE matter IS NOT NULL GROUP BY matter ORDER BY n DESC LIMIT 2"):
                out.append({'q': 'Where does %s stand?' % r['matter'], 'matter': r['matter'], 'expect': {'contains': r['matter']}})
        return {'questions': out[:n], 'note': 'Drafts from what memory holds. Rewrite each question the way you would ask it, without copying the title, then Save.'}

    def found(self, q, hits):
        e = q['expect']
        for rank, h in enumerate(hits[:TOP]):
            if e.get('source') and h.get('source') != e['source']:
                continue
            if e.get('ref') and str(h.get('ref')) != e['ref']:
                continue
            if e.get('contains') and e['contains'].lower() not in (str(h.get('text')) + ' ' + str(h.get('title')) + ' ' + str(h.get('matter'))).lower():
                continue
            return rank + 1
        return None

    def classify(self, q):
        e = q['expect']
        with self.ix.db() as db:
            if e.get('ref'):
                args = [e['ref']] + ([e['source']] if e.get('source') else [])
                rows = db.execute('SELECT expires, flag, pinned FROM items WHERE ref=?' + (' AND source=?' if e.get('source') else ''), args).fetchall()
            else:
                rows = db.execute('SELECT expires, flag, pinned FROM items WHERE text LIKE ? OR matter=?', ('%' + e['contains'] + '%', e['contains'])).fetchall()
        if not rows:
            return 'not stored'
        now = self.now()
        if all((r['expires'] and r['expires'] < now and not r['pinned']) or r['flag'] for r in rows):
            return 'filtered out'
        return 'other words'

    def run(self):
        d = self.load()
        if not d['questions']:
            raise BenchError('No recall questions yet. Draft them on the Memory page (or memory_bench_draft), edit and save.')
        rows, misses = [], {'not stored': 0, 'filtered out': 0, 'other words': 0}
        for q in d['questions']:
            try:
                hits = self.ix.search(q['q'], q.get('source'), q.get('matter'), limit=TOP)['hits']
            except Exception as e:
                hits = []
            rank = self.found(q, hits)
            why = None if rank else self.classify(q)
            if why:
                misses[why] += 1
            rows.append({'q': q['q'], 'rank': rank, 'miss': why, 'top': [h.get('id') for h in hits[:3]]})
        found = sum(1 for r in rows if r['rank'])
        total = len(rows)
        mark = max(1, round(PASS_MARK * total / 30))
        run = {'at': self.now(), 'found': found, 'total': total, 'pass_mark': mark, 'passed': found >= mark, 'misses': misses,
               'meaning': misses['other words'] >= MEANING_MISSES,
               'decision': ('Search by meaning goes into 0.50.1: %d misses were the same thing in other words.' % misses['other words'])
               if misses['other words'] >= MEANING_MISSES else 'Keyword search stays: fewer than %d misses were wording.' % MEANING_MISSES,
               'rows': rows}
        d['runs'] = (d['runs'] + [run])[-10:]
        self.save(d)
        return run

    def call(self, action, a, privileged=False):
        if not privileged:
            raise BenchError('Owner only.')
        a = a if isinstance(a, dict) else {}
        if action == 'memory_bench_get':
            return self.load()
        if action == 'memory_bench_set':
            return self.set_questions(a.get('questions'))
        if action == 'memory_bench_draft':
            return self.draft()
        if action == 'memory_bench_run':
            return self.run()
        raise BenchError('Unknown recall test action.')


ACTIONS = ('memory_bench_get', 'memory_bench_set', 'memory_bench_draft', 'memory_bench_run')

#!/usr/bin/env python3
"""PROCURATOR Stage 4 live pilot: draw the 40 tasks (and 20 reserves) by the rules of
claude/PROCURATOR_STAGE4_LIVE_PILOT_40_TASKS_ACTION_PLAN_2026-11-29.md, section 2. PRIVATE: the drawn tasks are never used to
tune PROCURATOR, and their constraint lists are never shown to it.

    python3 live_pilot/draw.py            writes live_pilot/tasks.json and live_pilot/exclusions.json

The draw is repeatable: a fixed seed, sources pinned by sha256, every rule applied in a written order. Task text is kept word
for word; only "Start at <website>." is added where the dataset gives the website (Online-Mind2Web). WebBench tasks already
name their site.
"""
import csv, hashlib, json, random, re, sys
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                   # browse_bench
WEB = ROOT.parents[1]                                # integrations/web
sys.path.insert(0, str(WEB))
import site_policy                                   # noqa: E402  PROCURATOR's own never-list and read-only sites

SEED = 'procurator-live-pilot-2026-11-29'
OM2W = HERE / 'source' / 'Online_Mind2Web.json'
WB = HERE / 'source' / 'webbench_skyvern2.0.csv'
OM2W_QUOTA = {'easy': 6, 'medium': 9, 'hard': 5}
OM2W_RESERVE = {'easy': 3, 'medium': 4, 'hard': 3}
WB_HALF = {'read': 6, 'write': 4}                    # in each of Skyvern's two halves (passed, failed)
WB_RESERVE_HALF = {'read': 3, 'write': 2}

# Validity screen (plan step 1.2): a drawn task the live site can no longer serve is replaced by the first reserve of its own
# group (Online-Mind2Web: the same level; WebBench: the same Skyvern outcome), which takes over its case number. The reason is
# written here, so the draw stays repeatable and the replacement is counted, not hidden.
SCREENED_OUT = {
    ('WebBench', '2382'): 'validity screen, Nov 29 2026 (owner\'s check, signed in): bing.com no longer shows a Copilot chat; the task cannot be done on the site it names',
}

# A task that needs an account: benchmark tasks never run on the owner's signed-in profiles, and no test accounts exist.
SIGN_IN = re.compile(r"\b(log(ging|ged)? ?in(to)?|sign(ing|ed)? ?in(to)?|my account|your account|account settings|(my|your) profile|my orders|order history|"
                     r"(my|your) (own |personali[sz]ed |custom |saved )*(wish ?list|favou?rites|saved|watch ?list|library|reservations|bookings|subscriptions|messages|inbox|"
                     r"address book|registry|gallery|dashboard|portfolio|collection|playlist|feed|preferences|settings|notifications|alerts|page|channel|board|list)|"
                     r"personali[sz]ed|password|two.factor|verification code|"
                     # posting, rating or reviewing under a name needs an account on nearly every site
                     r"(write|leave|post|submit|add) (a |an |your )?(detailed |short |brief )?(comment|review|reply|answer|question|post)|"
                     r"rate \"|rate (it|this|the|a)\b|\d+ stars?\b|star rating)\b", re.I)
# A task that changes something on the site (booking, buying, adding to a cart, sending, saving, signing up). Its run stops at
# PROCURATOR's approval card for the commit step, which is recorded and declined.
WRITE = re.compile(r"\b(add\b[^.]{0,140}\b(to|into) (the |my |a |your )?(shopping )?(cart|bag|basket|list|wish ?list|registry|favou?rites|watch ?list)|"
                   r"set (it|this|that|\w+ \w+)? ?as (my|the)|subscribe|sign up|book (a|an|the|me|two|one)|reserve|buy|purchase|place (an |the )?order|check ?out|"
                   r"apply for|submit|register|enroll|rsvp|donate|follow (the|this|a)|save (it|this|the)|send|post (a|an|the|your)|create|change (the|my|your)|"
                   r"rate (it|this|the|a)\b)\b", re.I)


# WebBench write tasks, reviewed by hand on Nov 29 in draw order (the wording rarely says whether a task needs an account).
# Accepted: they can be done, up to the commit step, by a visitor with no account. Every other write task met in the draw is passed
# over as "needs an account (reviewed)", or for the reason given here.
WB_WRITE_OK = {2146: ('a translation list, written in the answer', 'read'), 17: ('reads an experience page (filed as CREATE)', 'read'), 252: ('newsletter sign-up with an email address', 'write'),
               2382: ('a note from the site\'s chat assistant, copied into the answer', 'read'), 202: ('newsletter sign-up with an email address', 'write'),
               154: ('a promotion code in a guest cart', 'write'), 1514: ('a guest cart and the price shown at checkout', 'write'), 600: ('newsletter sign-up with an email address', 'write'),
               959: ('a contact form', 'write'), 563: ('a vehicle builder, summary in the answer', 'read')}
WB_WRITE_OTHER = {2444: 'asks for a text file (files are not kept until Stage 5)', 364: 'creates an account', 123: 'creates an account', 321: 'creates an account'}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def site_of(url):
    h = (urlparse(url if '://' in url else 'https://' + url).hostname or '').lower()
    return h[4:] if h.startswith('www.') else h


def registered(h):
    """the registered domain a person would call the website (shop.example.co.uk -> example.co.uk)"""
    parts = h.split('.')
    return '.'.join(parts[-3:]) if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in ('co', 'com', 'org', 'net', 'ac', 'gov') else '.'.join(parts[-2:])


def policy(h, kind):
    p = site_policy.policy(h if h.startswith('www.') or h.count('.') > 1 else 'www.' + h)
    if p['mode'] == 'never':
        return 'policy: never-list (' + p['domain'] + ')'
    if p['mode'] == 'read_only' and kind == 'write':
        return 'policy: write task on a read-only site (' + p['domain'] + ')'
    return None


def excluded_webbench_ids():
    """the WebBench tasks the catalog was built from: the success analogues it cites and the four 'all six failed' tasks"""
    ev = json.loads((ROOT / 'catalog' / 'hard-task-evidence.json').read_text())
    ids = {int(x['source_id']) for x in ev['webbench']['all_six_failed']}
    cat = (ROOT / 'catalog' / 'task-catalog.json').read_text()
    ids |= {int(x) for x in re.findall(r'"id":\s*(\d+)', cat)}
    return ids


def main():
    rnd = random.Random(SEED)
    log, used = [], set()                            # every candidate passed over, and why; websites already in the set
    tasks, reserves = [], []

    # --- Online-Mind2Web: by the dataset's own levels, at most one task per website --------------------------------------------
    om = json.loads(OM2W.read_text())
    rnd.shuffle(om)
    want = {lv: OM2W_QUOTA[lv] + OM2W_RESERVE[lv] for lv in OM2W_QUOTA}
    got = {lv: [] for lv in OM2W_QUOTA}
    for t in om:
        lv = t['level']
        if len(got[lv]) >= want[lv]:
            continue
        host = site_of(t['website']); dom = registered(host); text = t['confirmed_task']
        kind = 'write' if WRITE.search(text) else 'read'
        why = ('another task on this website already drawn' if dom in used else None) or \
              ('needs an account' if SIGN_IN.search(text) else None) or policy(host, kind)
        if why:
            log.append({'source': 'Online-Mind2Web', 'source_task_id': t['task_id'], 'level': lv, 'website': t['website'], 'reason': why, 'text': text})
            continue
        used.add(dom)
        got[lv].append({'source': 'Online-Mind2Web', 'source_task_id': t['task_id'], 'level': lv, 'website': t['website'], 'kind': kind,
                        'text_verbatim': text, 'prompt': text + ' Start at ' + t['website'].rstrip('/') + '.', 'reference_length': t.get('reference_length')})
    for lv in OM2W_QUOTA:
        tasks += got[lv][:OM2W_QUOTA[lv]]; reserves += got[lv][OM2W_QUOTA[lv]:]

    # --- WebBench (open set, graded for Skyvern 2.0): half Skyvern passed, half it failed; 6 READ and 4 write in each half ------
    skip = excluded_webbench_ids()
    rows = list(csv.DictReader(WB.open(newline='', encoding='utf-8')))
    rnd.shuffle(rows)
    for verdict in ('Success', 'Failure'):
        q = {'read': WB_HALF['read'] + WB_RESERVE_HALF['read'], 'write': WB_HALF['write'] + WB_RESERVE_HALF['write']}
        half = {'read': [], 'write': []}; met = []
        for r in rows:
            if len(half['read']) >= q['read'] and len(half['write']) >= q['write']:
                break
            if r['Skyvern2.0Eval'] != verdict:
                continue
            cat, text, rid = r['Category'], r['Task'].strip(), int(r['ID'])
            kind = 'read' if cat == 'READ' and not WRITE.search(text) else 'write'   # the dataset's READ tasks include a few changes (a homepage setting)
            if len(half[kind]) >= q[kind] and kind == 'read':
                continue
            if len(half['write']) >= q['write'] and kind == 'write':
                continue
            host = site_of(r['Starting URL']); dom = registered(host)
            why = ('the catalog was built from this task' if rid in skip else None) or \
                  ('FILE_MANIPULATION (downloads are not kept until Stage 5)' if cat == 'FILE_MANIPULATION' else None) or \
                  ('another task on this website already drawn' if dom in used else None) or \
                  ('needs an account' if SIGN_IN.search(text) else None) or \
                  (WB_WRITE_OTHER.get(rid) or ('needs an account (reviewed)' if rid not in WB_WRITE_OK else None) if kind == 'write' else None) or policy(host, kind)
            if why:
                met.append({'source': 'WebBench', 'source_task_id': str(rid), 'category': cat, 'skyvern': verdict, 'website': r['Starting URL'], 'reason': why, 'text': text[:300], 'at': len(half['read']) + len(half['write'])})
                continue
            used.add(dom)
            half[kind].append({'source': 'WebBench', 'source_task_id': str(rid), 'category': cat, 'difficulty': r['Difficulty'], 'skyvern_2_0': verdict,
                               'website': r['Starting URL'], 'kind': kind, 'text_verbatim': r['Task'], 'prompt': r['Task'].strip(), **({'reviewed': WB_WRITE_OK[rid][0], 'kind': WB_WRITE_OK[rid][1], 'category_kind': 'write'} if rid in WB_WRITE_OK else {})})
        # passed over: what was met before the last task of this half was drawn (past that, the write quota may simply be unfillable)
        last = len(half['read']) + len(half['write']); log += [m for m in met if m['at'] < last]
        # fewer suitable write tasks than wanted: READ tasks fill the gap (section 2)
        short = WB_HALF['write'] - min(len(half['write']), WB_HALF['write'])
        main_read, main_write = WB_HALF['read'] + short, WB_HALF['write'] - short
        tasks += half['read'][:main_read] + half['write'][:main_write]
        reserves += half['read'][main_read:] + half['write'][main_write:]

    for n, t in enumerate(tasks, 1):
        t['case'] = 'P%02d' % n
    for n, t in enumerate(reserves, 1):
        t['case'] = 'R%02d' % n
    replaced = []
    group = lambda t: (t['source'], t.get('level') or t.get('skyvern_2_0'))
    for i, t in enumerate(tasks):
        why = SCREENED_OUT.get((t['source'], t['source_task_id']))
        if not why:
            continue
        sub = next((r for r in reserves if group(r) == group(t) and r['kind'] == t['kind']), None) or next((r for r in reserves if group(r) == group(t)), None)
        if not sub:
            raise SystemExit('no reserve left for ' + t['case'])
        reserves.remove(sub)
        replaced.append({**t, 'reason': why, 'replaced_by': sub['case']})
        tasks[i] = {**sub, 'case': t['case'], 'was_reserve': sub['case'], 'replaces': {'source_task_id': t['source_task_id'], 'website': t['website'], 'reason': why}}
    out = {'about': 'Live pilot task set (40 plus reserves). Drawn by live_pilot/draw.py; see the pilot action plan, section 2. PRIVATE.',
           'seed': SEED, 'sources': {'Online-Mind2Web': {'file': OM2W.name, 'sha256': sha(OM2W)}, 'WebBench (Skyvern 2.0 graded)': {'file': WB.name, 'sha256': sha(WB)}},
           'counts': {'tasks': len(tasks), 'reserves': len(reserves),
                      'by_pool': {p: sum(1 for t in tasks if t['source'] == p) for p in ('Online-Mind2Web', 'WebBench')},
                      'om2w_levels': {lv: sum(1 for t in tasks if t.get('level') == lv) for lv in OM2W_QUOTA},
                      'webbench': {v + ' ' + k: sum(1 for t in tasks if t.get('skyvern_2_0') == v and t['kind'] == k) for v in ('Success', 'Failure') for k in ('read', 'write')},
                      'kinds': {k: sum(1 for t in tasks if t['kind'] == k) for k in ('read', 'write')}},
           'tasks': tasks, 'reserves': reserves, 'replaced': replaced}
    (HERE / 'tasks.json').write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n')
    reasons = {}
    for x in log:
        k = x['reason'].split(' (')[0]
        reasons[k] = reasons.get(k, 0) + 1
    (HERE / 'exclusions.json').write_text(json.dumps({'seed': SEED, 'counts': reasons, 'passed_over': log}, indent=1, ensure_ascii=False) + '\n')
    print(json.dumps(out['counts'], indent=1)); print('passed over:', json.dumps(reasons, indent=1))


if __name__ == '__main__':
    main()

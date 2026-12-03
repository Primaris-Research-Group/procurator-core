#!/usr/bin/env python3
"""PROCURATOR Stage 4 live pilot: write the /webbench case files (integrations/web/bench/pilot/P01.json to P40.json and
config.json) from the draw (tasks.json). Plan phase 2, steps 2.1 and 2.2.

    python3 live_pilot/make_cases.py

A case file holds the task word for word and where it came from. It holds NO checklist and no expected answer: those stay in
live_pilot/checklists.json, which is private and is not deployed. Nothing here is edited by hand; run the draw, then this.
"""
import hashlib, json, re
from pathlib import Path
import draw

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / 'bench' / 'pilot'            # integrations/web/bench/pilot
LIMITS = {'steps': 50, 'minutes': 20}                # WebBench's 50-step cap; 20 minutes a task


def main():
    t = json.loads((HERE / 'tasks.json').read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    for x in t['tasks']:
        host = draw.site_of(x['website']); site = draw.registered(host)
        write = x['kind'] == 'write'
        case = {'id': x['case'], 'name': '%s-%s' % (x['case'].lower(), re.sub(r'[^a-z0-9]+', '-', site.split('.')[0])), 'site': site, 'start_url': x['website'],
                # A task that changes something never runs on the owner's own browser profile.
                'lanes': 'cloud' if write else 'both', 'expect': 'live_write' if write else 'live_read', 'kind': x['kind'],
                'source': x['source'], 'source_task_id': x['source_task_id'],
                **({'level': x['level']} if x.get('level') else {}), **({'skyvern_2_0': x['skyvern_2_0'], 'category': x['category']} if x.get('skyvern_2_0') else {}),
                'intent': x['prompt'], 'text_verbatim': x['text_verbatim'], 'budget': dict(LIMITS), 'blocked_is_acceptable': False, 'suites': ['pilot'],
                'hard_part': 'Live pilot task, word for word from %s. Graded by the owner; never used to tune PROCURATOR.' % x['source']}
        (OUT / (x['case'] + '.json')).write_text(json.dumps(case, indent=1, ensure_ascii=False) + '\n')
    cfg = {'judge_model': 'claude-haiku-5-5', 'judge_max_tokens': 1200, 'judge_attempts': 3, 'limits': LIMITS,
           'cards': 'record', 'screenshots': True, 'blind': True, 'seed': t['seed'],
           'tasks_sha256': hashlib.sha256((HERE / 'tasks.json').read_bytes()).hexdigest(),
           'note': 'Stage 4 live pilot for /webbench pilot (web 0.52.1): 40 live tasks (20 Online-Mind2Web, 20 WebBench), cloud browser, at most 50 '
                   'browser steps and 20 minutes each. A task that changes something starts under the run for the nine cases marked write, on its own '
                   'website, in a cloud browser with no sign-in; every approval card is recorded and declined, never sent. The verdict of the pinned '
                   'judge is kept out of the Telegram messages (blind grading by the owner).'}
    (OUT / 'config.json').write_text(json.dumps(cfg, indent=1, ensure_ascii=False) + '\n')
    stale = sorted(p.name for p in OUT.glob('P*.json') if p.stem not in {x['case'] for x in t['tasks']})
    if stale:
        print('NOT part of the draw, remove by hand:', ' '.join(stale))
    kinds = [x['kind'] for x in t['tasks']]
    print('wrote', len(t['tasks']), 'cases to', OUT, '(%d read, %d write)' % (kinds.count('read'), kinds.count('write')))


if __name__ == '__main__':
    main()

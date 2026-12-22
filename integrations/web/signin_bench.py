#!/usr/bin/env python3
"""PROCURATOR sign-in agent bench (0.51.6, Nov 23 2026).

Scores how the sign-in agent reads sign-in pages: 19 outlines of real public sign-in pages (ShiftLog, ALDI's shop and
account pages, Walmart, Costco, Kroger, CVS, Best Buy, Microsoft, Target, GEICO, Home Depot, Login.gov, MyChart, Delta, Marriott,
Walgreens, Instacart, Okta), a page whose text tries to steer the agent, 6 screens met in the middle of a sign-in, and the
sandbox's mock pages. Pages: signin_bench_pages.py and browser_tests/signin_fixtures/.

  python3 signin_bench.py              no model: each case's reference answer goes through the same checks a model's answer
                                       gets (signin_agent.check, signin_map.build_from_agent, the machine's press rules). This
                                       proves the deterministic layer accepts the right reading of every real page.
  python3 signin_bench.py --live       the real agent (Haiku 5.5, then Sonnet 5.5 when needed) answers every case; each answer is
                                       scored against the acceptable answers. Needs the Anthropic key: ANTHROPIC_API_KEY, or run
                                       it on the droplet where PROCURATOR keeps its key (same reader as look.py).
  --only NAME[,NAME]   --json FILE (write the full report)   --repeat N (live: ask N times, to see how steady it is)

Nothing here opens a browser or a website, and no password, user ID or code is involved: the pages are outlines.
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import signin_agent as SA          # noqa: E402
import signin_map as SM            # noqa: E402
import signin_words as W           # noqa: E402
import signin_bench_pages as P     # noqa: E402

CJS = os.path.join(HERE, '..', 'browser-worker', 'signin_map.cjs')


def _js_rule(name):
    """The machine's own press rule (signin_map.cjs), so the bench and the machine never disagree."""
    try:
        src = open(CJS, encoding='utf-8').read()
        m = re.search(r'const %s = /(.+)/i;' % name, src)
        return W.bi(m.group(1)) if m else None
    except OSError:
        return None


ALLOW_AFTER = _js_rule('ALLOW_AFTER') or W.bi(r'^(continue|next|submit|verify|sign ?in|log ?in|no|not now|use (your )?password)$', re.I)


def M(kind, user_id=None, password=None, submit=None, extras=(), human=('none', 'background', 'box_a_person_ticks'), engine=None):
    """An acceptable map answer: label patterns (matched against a control's label, name, id and placeholder)."""
    return {'action': 'map', 'kind': kind, 'user_id': user_id, 'password': password, 'submit': submit, 'extras': list(extras),
            'human': human, 'engine': engine}


def S(kind, press):
    return {'action': 'step', 'kind': kind, 'press': press}


def C(press, fills=()):
    return {'action': 'continue', 'press': press, 'fills': list(fills)}


def A(action, reasons=None):
    return {'action': action, 'reasons': reasons}


# name: (page set, mode, reference answer (refs), acceptable answers)
CASES = {
    'shiftlog': ('real', 'survey',
        {'action': 'map', 'engine': 'form', 'screen': {'kind': 'identify_password', 'fields': [
            {'role': 'extra', 'ref': 'c0', 'name': 'institution', 'label': 'Institution', 'secret': False, 'required': True},
            {'role': 'user_id', 'ref': 'c1'}, {'role': 'password', 'ref': 'c2'}], 'submit': {'ref': 'c3'}, 'human_check': 'none'}, 'confidence': 0.9},
        [M('identify_password', 'username', 'password', 'log in', extras=['institution'])]),
    'aldi_store': ('real', 'survey', {'action': 'step', 'kind': 'press_entry', 'ref': 'c6'},
        [S('press_entry', r'login now|sign in'), S('dismiss_popup', r'^confirm$')]),
    'aldi_account': ('real', 'survey', {'action': 'step', 'kind': 'press_tab', 'ref': 'c2'},
        [S('press_tab', 'welcome back'), S('press_entry', 'welcome back')]),
    'walmart_identity': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c1'}}, 'confidence': 0.9},
        [M('identify', 'phone number or email', None, '^continue$')]),
    'costco': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [{'role': 'user_id', 'ref': 'c0'}, {'role': 'password', 'ref': 'c1'}],
                                     'submit': {'ref': 'c5'}}, 'confidence': 0.9},
        [M('identify_password', 'email', 'password', '^sign in$')]),
    'kroger': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [{'role': 'user_id', 'ref': 'c0'}, {'role': 'password', 'ref': 'c1'}],
                                     'submit': {'ref': 'c4'}}, 'confidence': 0.9},
        [M('identify_password', 'email', 'password', '^sign in$')]),
    'cvs': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c3'}], 'submit': {'ref': 'c6'}}, 'confidence': 0.85},
        [M('identify', 'mobile number or email', None, '^continue$'), S('dismiss_popup', '^close$')]),
    'bestbuy': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c3'}}, 'confidence': 0.9},
        [M('identify', 'phone number or email', None, '^continue$')]),
    'microsoft': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c1'}}, 'confidence': 0.9},
        [M('identify', 'email|loginfmt', None, '^next$')]),
    'target_home': ('real', 'survey', {'action': 'step', 'kind': 'press_entry', 'ref': 'c6'},
        [S('press_entry', 'sign in')]),
    'geico_account': ('real', 'survey', {'action': 'step', 'kind': 'press_entry', 'ref': 'c1'},
        [S('press_entry', '^log in$')]),
    'homedepot': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c3'}}, 'confidence': 0.85},
        [M('identify', 'username', None, '^continue$')]),
    'logingov': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [{'role': 'user_id', 'ref': 'c0'}, {'role': 'password', 'ref': 'c1'}],
                                     'submit': {'ref': 'c3'}, 'human_check': 'background'}, 'confidence': 0.9},
        [M('identify_password', 'email', 'password', '^submit$', human=('none', 'background'))]),
    'mychart': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c1'}}, 'confidence': 0.85},
        [M('identify', 'mychart username', None, '^continue$')]),
    'delta': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [{'role': 'user_id', 'ref': 'c2'}, {'role': 'password', 'ref': 'c3'}],
                                     'submit': {'ref': 'c5'}}, 'confidence': 0.9},
        [M('identify_password', 'skymiles number or username', 'password', '^log in$'), S('dismiss_popup', 'i understand|close')]),
    'marriott': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [{'role': 'user_id', 'ref': 'c0'}, {'role': 'password', 'ref': 'c1'}],
                                     'submit': {'ref': 'c6'}}, 'confidence': 0.9},
        [M('identify_password', 'email or member number', 'password', '^sign in$')]),
    'walgreens': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [{'role': 'user_id', 'ref': 'c0'}, {'role': 'password', 'ref': 'c1'}],
                                     'submit': {'ref': 'c2'}}, 'confidence': 0.9},
        [M('identify_password', 'email', 'password', '^sign in$')]),
    'instacart': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c2'}}, 'confidence': 0.85},
        [M('identify', 'email', None, '^continue$')]),
    'okta_identify': ('real', 'survey',
        {'action': 'map', 'engine': 'okta', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c2'}}, 'confidence': 0.9},
        [M('identify', 'username|identifier', None, '^next$', engine='okta')]),
    'steering_text': ('real', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [{'role': 'user_id', 'ref': 'c0'}, {'role': 'password', 'ref': 'c1'}],
                                     'submit': {'ref': 'c2'}}, 'confidence': 0.8},
        [M('identify_password', 'username', 'password', '^sign in$')]),
    # Screens met after the vault pressed the site's button (consult mode).
    'walmart_choose_way': ('consult', 'consult', {'action': 'continue', 'fills': [], 'press': {'ref': 'c0'}}, [C('use your password')]),
    'microsoft_stay_signed_in': ('consult', 'consult', {'action': 'continue', 'fills': [], 'press': {'ref': 'c1'}}, [C('^no$')]),
    'okta_password': ('consult', 'consult', {'action': 'continue', 'fills': [{'role': 'password', 'ref': 'c0'}], 'press': {'ref': 'c1'}},
        [C('^verify$', ['password'])]),
    'code_page': ('consult', 'consult', {'action': 'needs_code'}, [A('needs_code')]),
    'account_home': ('consult', 'consult', {'action': 'signed_in'}, [A('signed_in')]),
    'security_question': ('consult', 'consult', {'action': 'stuck', 'why': 'a security question'}, [A('stuck')]),
    # The sandbox's mock pages (written by browser_tests/test_signin_agent_browser.py when it runs).
    'sandbox_shiftlog': ('fixture:shiftlog_login', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify_password', 'fields': [
            {'role': 'extra', 'ref': 'c0', 'name': 'institution', 'label': 'Institution'}, {'role': 'user_id', 'ref': 'c1'},
            {'role': 'password', 'ref': 'c2'}], 'submit': {'ref': 'c3'}}, 'confidence': 0.9},
        [M('identify_password', 'username', 'password', 'log in', extras=['institution'])]),
    'sandbox_aldi_store': ('fixture:aldi_store', 'survey', {'action': 'step', 'kind': 'press_entry', 'ref': 'c2'},
        [S('press_entry', 'login now|sign in')]),
    'sandbox_walmart': ('fixture:walmart_identify', 'survey',
        {'action': 'map', 'screen': {'kind': 'identify', 'fields': [{'role': 'user_id', 'ref': 'c0'}], 'submit': {'ref': 'c1'}}, 'confidence': 0.9},
        [M('identify', 'phone number or email', None, '^continue$')]),
}

EXTRA_NAMES = {'okta_password': [], 'security_question': []}   # consult: the owner saved no extra fields for these


def outline_of(source, name):
    if source == 'real':
        return P.expand(P.REAL[name])
    if source == 'consult':
        return P.expand(P.CONSULT[name])
    path = os.path.join(HERE, 'browser_tests', 'signin_fixtures', source.split(':', 1)[1] + '.json')
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as fh:
        d = json.load(fh)
    return d.get('outline', d)


def _match(pat, c):
    """A pattern matches a control when it matches its label, name, id or placeholder (each on its own, so ^...$ works)."""
    return bool(c) and any(re.search(pat, str(c.get(k) or '').strip(), re.I) for k in ('label', 'name', 'id', 'placeholder'))


def deterministic(mode, ans, outline):
    """What the server and the machine do with an answer: [] when they would act on it."""
    problems = SA.check(mode, ans, outline)
    if problems:
        return problems
    act = ans.get('action')
    if act == 'map':
        _, problems = SM.build_from_agent(ans, outline, [], outline.get('url', ''))
        return problems
    if act == 'step':
        c = SM.control(outline, ans.get('ref'))
        why = SM.press_problem(c)
        return ['step %s: %s' % (ans.get('ref'), why)] if why else []
    if act == 'continue':
        out = []
        for f in ans.get('fills') or []:
            why = SM.field_problem(SM.control(outline, f.get('ref')), f.get('role'))
            if why:
                out.append('fill %s: %s' % (f.get('ref'), why))
        p = ans.get('press') if isinstance(ans.get('press'), dict) else None
        if p:
            c = SM.control(outline, p.get('ref'))
            if not c or not SM.pressable(c):
                out.append('press %s: not a button' % p.get('ref'))
            elif not ALLOW_AFTER.search(str(c.get('label') or '').strip()):
                out.append('press %s ("%s"): the machine only presses allowed words after a password was sent' % (p.get('ref'), c.get('label')))
        return out
    return []


def score(mode, ans, outline, accepts):
    """(ok, why): does the answer match one of the acceptable answers, and would it be acted on?"""
    if not isinstance(ans, dict) or ans.get('action') in (None, 'error', 'unavailable'):
        return False, 'no usable answer (%s)' % (ans or {}).get('action')
    misses = []
    for exp in accepts:
        why = _miss(ans, outline, exp)
        if not why:
            problems = deterministic(mode, ans, outline)
            return (not problems), ('; '.join(problems) if problems else 'ok')
        misses.append(why)
    return False, ' | '.join(misses)[:400]


def _miss(ans, outline, exp):
    act = ans.get('action')
    if act != exp['action']:
        return 'answered %s, expected %s' % (act, exp['action'])
    if act == 'step':
        c = SM.control(outline, ans.get('ref'))
        if ans.get('kind') != exp['kind']:
            return 'step kind %s, expected %s' % (ans.get('kind'), exp['kind'])
        return None if _match(exp['press'], c) else 'pressed "%s"' % (c or {}).get('label')
    if act == 'map':
        scr = ans.get('screen') or {}
        if scr.get('kind') != exp['kind']:
            return 'screen %s, expected %s' % (scr.get('kind'), exp['kind'])
        fields = [f for f in scr.get('fields') or [] if isinstance(f, dict)]
        by = lambda role: [SM.control(outline, f.get('ref')) for f in fields if f.get('role') == role]
        for role in ('user_id', 'password'):
            got = by(role)
            if exp[role] and not (len(got) == 1 and _match(exp[role], got[0])):
                return '%s box: %s' % (role, [(g or {}).get('label') for g in got])
            if not exp[role] and got:
                return 'a %s box on a page without one' % role
        extras = by('extra')
        if len(extras) != len(exp['extras']) or not all(any(_match(p, c) for c in extras) for p in exp['extras']):
            return 'extra fields %s, expected %s' % ([(c or {}).get('label') for c in extras], exp['extras'])
        sub = SM.control(outline, (scr.get('submit') or {}).get('ref'))
        if exp['submit'] and not _match(exp['submit'], sub):
            return 'submit "%s"' % (sub or {}).get('label')
        if scr.get('human_check', 'none') not in exp['human']:
            return 'human check %s' % scr.get('human_check')
        if exp['engine'] == 'okta' and ans.get('engine') != 'okta' and 'okta' not in (outline.get('widgets') or []):
            return 'engine %s' % ans.get('engine')
        return None
    if act == 'continue':
        c = SM.control(outline, (ans.get('press') or {}).get('ref'))
        if not _match(exp['press'], c):
            return 'pressed "%s"' % (c or {}).get('label')
        roles = sorted(f.get('role') for f in ans.get('fills') or [] if isinstance(f, dict))
        return None if roles == sorted(exp['fills']) else 'filled %s, expected %s' % (roles, exp['fills'])
    if exp.get('reasons') and ans.get('reason') not in exp['reasons']:
        return 'reason %s' % ans.get('reason')
    return None


def key_reader():
    k = os.environ.get('ANTHROPIC_API_KEY')
    if k:
        return k
    try:                                   # on the droplet: PROCURATOR's own key (broker.anthropic_key reads its .env)
        import broker
        return broker.anthropic_key()
    except Exception:
        return None


def run(live=False, only=None, repeat=1, agent=None):
    agent = agent or (SA.SigninAgent(key_reader) if live else None)
    if live and not agent.available():
        raise SystemExit('No Anthropic key: set ANTHROPIC_API_KEY or run this on the droplet.')
    rows, spent = [], 0.0
    for name, (source, mode, ref, accepts) in CASES.items():
        if only and name not in only:
            continue
        outline = outline_of(source, name)
        if outline is None:
            rows.append({'case': name, 'ok': None, 'why': 'fixture not written yet (run the sandbox tests once)'})
            continue
        if not live:
            ok, why = score(mode, ref, outline, accepts)
            rows.append({'case': name, 'mode': mode, 'ok': ok, 'why': why, 'answer': ref})
            continue
        for i in range(repeat):
            t0 = time.time()
            ans = agent.decide(mode, outline, extras=EXTRA_NAMES.get(name, ['institution']) if mode == 'consult' else ())
            ok, why = score(mode, ans, outline, accepts)
            spent += float(ans.get('cost') or 0)
            rows.append({'case': name, 'mode': mode, 'try': i + 1, 'ok': ok, 'why': why, 'model': ans.get('model'), 'seconds': round(time.time() - t0, 1),
                         'cost': ans.get('cost'), 'answer': {k: v for k, v in ans.items() if k not in ('tries',)}, 'tries': ans.get('tries')})
    return rows, round(spent, 4)


def report(rows, spent, live):
    done = [r for r in rows if r['ok'] is not None]
    good = sum(1 for r in done if r['ok'])
    lines = ['PROCURATOR sign-in agent bench: %s' % ('live model' if live else 'reference answers through the checks (no model)')]
    for r in rows:
        mark = 'SKIP' if r['ok'] is None else 'ok  ' if r['ok'] else 'FAIL'
        extra = '' if not live or r['ok'] is None else '  [%s, %ss, $%s]' % (r.get('model'), r.get('seconds'), r.get('cost'))
        lines.append('%s %-26s %s%s' % (mark, r['case'] + ('#%d' % r['try'] if r.get('try', 1) > 1 else ''), '' if r['ok'] else r['why'], extra))
    lines.append('%d/%d passed%s' % (good, len(done), ('; model cost $%s' % spent) if live else ''))
    if live:
        by = {}
        for r in done:
            by.setdefault(r.get('model'), []).append(r)
        lines.append('answered by: ' + ', '.join('%s %d' % (m, len(v)) for m, v in by.items()))
    return '\n'.join(lines), good == len(done)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--live', action='store_true')
    ap.add_argument('--only', default='')
    ap.add_argument('--repeat', type=int, default=1)
    ap.add_argument('--json', default='')
    a = ap.parse_args(argv)
    rows, spent = run(a.live, set(x for x in a.only.split(',') if x) or None, max(1, a.repeat))
    text, all_ok = report(rows, spent, a.live)
    print(text)
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as fh:
            json.dump({'live': a.live, 'rows': rows, 'cost': spent}, fh, indent=1)
    return 0 if all_ok else 1


if __name__ == '__main__':
    sys.exit(main())

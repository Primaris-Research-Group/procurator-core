#!/usr/bin/env python3
"""Writes report.md for a browser battery run (bin/browser-battery.sh) and, with --baseline, what changed since an earlier run.
Reads only the run's own files: result.json, lab-batch*.json and live-smoke.json. No personal data, no machine name."""
import argparse
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))


def versions():
    v = {}
    try:
        v['web'] = json.loads((ROOT / 'integrations/web-plugin/package.json').read_text())['version']
        src = (ROOT / 'integrations/web-plugin/runner.cjs').read_text()
        v['driver'] = src.split("DRIVER_VERSION='", 1)[1].split("'", 1)[0]
        w = (ROOT / 'integrations/browser-worker/browser_worker.py').read_text()
        v['worker'] = w.split("VERSION = '", 1)[1].split("'", 1)[0]
    except Exception:
        pass
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('--baseline', help='result.json of an earlier run to compare with')
    a = ap.parse_args()
    out = Path(a.out)
    res = json.loads((out / 'result.json').read_text()) if (out / 'result.json').is_file() else {'results': [], 'counts': {}}
    rows = res.get('results') or []
    c = res.get('counts') or {}
    v = versions()
    L = ['# Browser battery: %s' % out.name, '',
         '- Code: web %s · driver %s · worker %s · %s %s · Python %s' % (v.get('web', '?'), v.get('driver', '?'), v.get('worker', '?'),
                                                                    platform.system(), platform.machine(), platform.python_version()),
         '- Result: **%d passed, %d failed, %d warnings, %d skipped** (a skip is not a pass)' % (c.get('PASS', 0), c.get('FAIL', 0), c.get('WARN', 0), c.get('SKIP', 0)), '']
    for title, st in (('Failures', 'FAIL'), ('Warnings', 'WARN'), ('Skipped', 'SKIP')):
        bad = [r for r in rows if r['status'] == st]
        if bad:
            L += ['## %s' % title, ''] + ['- **%s** %s — %s' % (r['id'], r['name'], r['detail']) for r in bad] + ['']
    # the lab, batch by batch
    try:
        import phase4_lab as P
        base = P.baseline()
        lab = []
        for n, _ in P.BATCHES:
            f = out / ('lab-batch%s.json' % n)
            if f.is_file():
                t, ob = P.totals(P.summary(json.loads(f.read_text()))), P.totals(base.get(n, {}))
                lab.append('| %s | %d | %d | %d / %d | %d / %d | %d | %d |' % (n, t['paths'], t['steps'], t['listed'], ob['listed'], t['did'], ob['did'], t['ends_ok'], t['writes_ok']))
        if lab:
            L += ['## Lab pages in driver mode (now / baseline)', '', '| Batch | Paths | Action steps | Listed | Did | Ended right | Record right |', '|---|---|---|---|---|---|---|'] + lab + ['']
    except Exception as e:
        L += ['(lab table not written: %s)' % e, '']
    f = out / 'live-smoke.json'
    if f.is_file():
        data = json.loads(f.read_text()); live = data.get('results') or []
        L += ['## Live sites, read only' + (' (OFFLINE SELF-TEST: canned pages, not a result)' if data.get('offline') else ''), '', '| Site | Result | Detail |', '|---|---|---|'] + \
             ['| %s %s | %s | %s |' % (r['id'], r['name'], r['status'], str(r.get('detail', '')).replace('|', '/')[:180]) for r in live] + ['']
    if a.baseline and Path(a.baseline).is_file():
        old = {r['id']: r for r in json.loads(Path(a.baseline).read_text()).get('results') or []}
        now = {r['id']: r for r in rows}
        new_fail = [k for k, r in now.items() if r['status'] == 'FAIL' and old.get(k, {}).get('status') != 'FAIL']
        fixed = [k for k, r in now.items() if r['status'] == 'PASS' and old.get(k, {}).get('status') in ('FAIL', 'WARN')]
        still = [k for k, r in now.items() if r['status'] == 'FAIL' and old.get(k, {}).get('status') == 'FAIL']
        gone = [k for k in old if k not in now]
        L += ['## Compared with %s' % Path(a.baseline).parent.name, '',
              '- New failures: %s' % (', '.join(new_fail) or 'none'), '- Fixed since then: %s' % (', '.join(fixed) or 'none'),
              '- Still failing: %s' % (', '.join(still) or 'none'), '- Not run this time: %s' % (', '.join(gone) or 'none'), '']
    (out / 'report.md').write_text('\n'.join(L) + '\n')
    print('\n'.join(L[:4]))


if __name__ == '__main__':
    main()

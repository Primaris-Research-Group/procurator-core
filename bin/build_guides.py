#!/usr/bin/env python3
"""Build PROCURATOR's guides as branded HTML books, and as PDFs where Google Chrome is installed.

    python3 bin/build_guides.py                 all books to dist/guides/ (HTML; PDF too when Chrome is found)
    python3 bin/build_guides.py --html-only     HTML only (CI checks: links, images, page headers)
    python3 bin/build_guides.py --check         build in a temporary folder and report problems; exit 1 on any

One source per page (docs plan, Dec 3): the user guide is rendered from the manual topics the assistant answers from
(integrations/web-plugin/manual/), never copied; the engineering and setup guides are the Markdown files under docs/.
Every page carries its product, release and proof level, read from its header. The look is the landing page's: the logo,
Montserrat and Geist Mono (docs/assets/fonts, SIL Open Font License), the Direction A palette. Standard library only.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANUAL = ROOT / 'integrations' / 'web-plugin' / 'manual'
STATUS_WORDS = ('proven', 'partly proven', 'tested', 'not proven', 'limit', 'reference', 'not in this release')

# The user guide: manual topics in reading order. 'assistant' is written for the assistant and is never published.
USER_TOPICS = ['start', 'setup', 'approvals', 'routines', 'dashboard', 'machines', 'browser', 'tasks', 'signin', 'vault-picture', 'sites', 'email', 'slack', 'calls',
               'work', 'research', 'heavy', 'handover', 'packets', 'conversations', 'conversation-work', 'memory', 'models', 'settings', 'health', 'devices', 'troubleshooting', 'testing',
               'status', 'admin', 'updating', 'releases', 'links', 'about']

BOOKS = {
    'user-guide': {'title': 'User guide', 'sub': 'Using your assistant: approvals, browsing, sign-ins, email, calls, tasks and the dashboard.',
                   'cover': 'docs/images/procurator-in-chat.png', 'pages': [('manual', t) for t in USER_TOPICS]},
    'setup-guide': {'title': 'Setup guide', 'sub': 'Install a server, add your computers, and set up a household with one server per person.',
                    'cover': 'docs/images/guides/household-network.png',
                    'pages': [('doc', p) for p in ('docs/setup/README.md', 'docs/setup/requirements.md', 'docs/install.md', 'docs/setup/spanish.md',
                                                   'docs/setup/accounts-and-passkeys.md', 'docs/setup/check-your-install.md', 'docs/setup/downloads.md', 'docs/setup/add-a-mac.md',
                                                   'docs/setup/add-a-windows-pc.md', 'docs/setup/several-computers.md',
                                                   'docs/setup/household-network.md', 'docs/setup/add-a-family-member.md',
                                                   'docs/setup/shared-windows-pc.md', 'docs/setup/member-guide.md',
                                                   'docs/setup/voicemail.md', 'docs/setup/upgrade-and-backup.md')]},
    'engineering-guide': {'title': 'Engineering guide', 'sub': 'How PROCURATOR is built, kept safe, tested and released, and how to build with it. Version 2.',
                          'cover': 'docs/images/guides/architecture.png',
                          'pages': [('doc', p) for p in ('docs/engineering/README.md', 'docs/engineering/01-architecture.md',
                                                         'docs/engineering/02-security-model.md', 'docs/engineering/03-machines.md',
                                                         'docs/engineering/04-add-ons-and-layers.md', 'docs/engineering/05-testing.md',
                                                         'docs/engineering/06-releasing.md', 'docs/engineering/07-code-map.md',
                                                         'docs/engineering/08-approvals-and-risk-classes.md',
                                                         'docs/engineering/09-browsing-and-the-vault.md',
                                                         'docs/engineering/10-agents-and-background-work.md',
                                                         'docs/engineering/11-data-and-retention.md',
                                                         'docs/engineering/12-known-security-gaps.md',
                                                         'docs/engineering/13-remote-mcp-connector.md',
                                                         'docs/engineering/14-dashboard-api.md',
                                                         'docs/engineering/15-custom-agents.md',
                                                         'docs/engineering/16-tools-and-connectors.md',
                                                         'docs/engineering/17-site-policy-and-platform-kits.md',
                                                         'docs/engineering/18-task-packets.md',
                                                         'docs/engineering/19-writing-a-manual-topic.md',
                                                         'docs/engineering/20-benchmarks-and-grading.md',
                                                         'docs/engineering/21-languages.md',
                                                         'docs/engineering/22-two-agents-shared-context.md')]},
}


def release():
    try:
        return json.loads((ROOT / 'RELEASE.json').read_text())['version']
    except (OSError, ValueError, KeyError):
        return json.loads((ROOT / 'integrations' / 'web-plugin' / 'package.json').read_text())['version']


def front(text):
    """(header dict, body) for a page that starts with a --- block of `key: value` lines."""
    m = re.match(r'---\n(.*?)\n---\n', text, re.S)
    if not m:
        return {}, text
    head = {}
    for line in m.group(1).split('\n'):
        k, _, v = line.partition(':')
        if k.strip() and _:
            head[k.strip()] = v.strip().strip('"')
    return head, text[m.end():]


# ---------------- Markdown: the subset the manual and docs use ----------------
def inline(s, base):
    out, i = [], 0
    for m in re.finditer(r'`([^`]+)`', s):            # code spans first, so nothing inside them is touched
        out.append(_inline_text(s[i:m.start()], base))
        out.append('<code>%s</code>' % html.escape(m.group(1)))
        i = m.end()
    out.append(_inline_text(s[i:], base))
    return ''.join(out)


def _inline_text(s, base):
    s = html.escape(s, quote=False)
    s = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)\)', lambda m: '<img alt="%s" src="%s">' % (m.group(1), base(m.group(2), True)), s)
    s = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', lambda m: '<a href="%s">%s</a>' % (base(m.group(2), False), m.group(1)), s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![\w*])\*([^*\n]+)\*(?![\w*])', r'<em>\1</em>', s)
    return s


def markdown(text, base):
    lines, out, i = text.split('\n'), [], 0
    para = []

    def flush():
        if para:
            out.append('<p>%s</p>' % inline(' '.join(para), base))
            para.clear()
    while i < len(lines):
        line = lines[i]
        if line.startswith('```'):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].startswith('```'):
                j += 1
            out.append('<pre><code>%s</code></pre>' % html.escape('\n'.join(lines[i + 1:j])))
            i = j + 1
            continue
        m = re.match(r'(#{1,4}) (.*)', line)
        if m:
            flush()
            n = len(m.group(1)) + 1                       # a page's # is the chapter title (h2); ## becomes h3
            out.append('<h%d>%s</h%d>' % (min(n, 5), inline(m.group(2), base), min(n, 5)))
            i += 1
            continue
        if line.startswith('|') and i + 1 < len(lines) and re.match(r'\|\s*:?-', lines[i + 1]):
            flush()
            cells = lambda l: [c.strip() for c in l.strip().strip('|').split('|')]
            head = cells(line)
            rows = []
            i += 2
            while i < len(lines) and lines[i].startswith('|'):
                rows.append(cells(lines[i]))
                i += 1
            out.append('<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
                ''.join('<th>%s</th>' % inline(c, base) for c in head),
                ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % inline(c, base) for c in r) for r in rows)))
            continue
        m = re.match(r'(\s*)([-*]|\d+\.) (.*)', line)
        if m:
            flush()
            ordered = m.group(2)[0].isdigit()
            items, depth0 = [], len(m.group(1))
            while i < len(lines):
                m = re.match(r'(\s*)([-*]|\d+\.) (.*)', lines[i])
                if m and len(m.group(1)) == depth0:
                    items.append([m.group(3), []])
                elif items and lines[i].strip().startswith('```') and lines[i].startswith(' ' * (depth0 + 2)):
                    j = i + 1                                   # a code block inside a list item stays in the item
                    while j < len(lines) and not lines[j].strip().startswith('```'):
                        j += 1
                    items[-1][1].extend(l[depth0 + 3:] if l.startswith(' ' * (depth0 + 3)) else l.strip() for l in lines[i:j + 1])
                    i = j
                elif m and items:
                    items[-1][1].append(lines[i][depth0 + 2:] if len(m.group(1)) > depth0 else lines[i])
                elif lines[i].startswith('   ') and items and lines[i].strip():
                    if items[-1][1]:
                        items[-1][1].append(lines[i].strip())
                    else:
                        items[-1][0] += ' ' + lines[i].strip()
                else:
                    break
                i += 1
            tag = 'ol' if ordered else 'ul'
            out.append('<%s>%s</%s>' % (tag, ''.join('<li>%s%s</li>' % (inline(t, base), markdown('\n'.join(sub), base) if sub else '')
                                                     for t, sub in items), tag))
            continue
        if line.startswith('>'):
            flush()
            block = []
            while i < len(lines) and lines[i].startswith('>'):
                block.append(lines[i][1:].lstrip())
                i += 1
            out.append('<blockquote>%s</blockquote>' % markdown('\n'.join(block), base))
            continue
        if line.strip() in ('---', '***'):
            flush()
            out.append('<hr>')
        elif re.match(r'\s*<(p|img|div|br)', line):   # a little raw HTML (centered pictures in a README) passes through
            flush()
            out.append(re.sub(r'src="([^"]+)"', lambda m: 'src="%s"' % base(m.group(1), True), line))
        elif not line.strip():
            flush()
        else:
            para.append(line.strip())
        i += 1
    flush()
    return '\n'.join(out)


# ---------------- Books ----------------
def load_pages(spec):
    pages = []
    for kind, ref in spec['pages']:
        path = MANUAL / (ref + '.md') if kind == 'manual' else ROOT / ref
        head, body = front(path.read_text(encoding='utf-8'))
        if kind == 'manual':
            head.setdefault('product', 'core')
        pages.append({'path': path, 'head': head, 'body': body})
    return pages


def page_problems(page):
    h, rel = page['head'], page['path'].relative_to(ROOT).as_posix()
    out = []
    for k in ('title', 'product', 'status'):
        if not h.get(k):
            out.append('%s: no %s in its header' % (rel, k))
    if h.get('status') and h['status'] not in STATUS_WORDS:
        out.append('%s: status %r is not one of %s' % (rel, h['status'], ', '.join(STATUS_WORDS)))
    if h.get('audience') == 'assistant':
        out.append('%s: written for the assistant; it is not published' % rel)
    return out


def build(name, out_dir, problems):
    spec, ver = BOOKS[name], release()
    pages = load_pages(spec)
    for p in pages:
        problems.extend(page_problems(p))
    assets = out_dir / 'assets'

    def resolver(page):
        def base(ref, is_img):
            if re.match(r'[a-z]+:', ref) or ref.startswith('#'):
                return ref
            target = (page['path'].parent / ref.split('#')[0]).resolve()
            try:
                rel = target.relative_to(ROOT)
            except ValueError:
                problems.append('%s: link outside the repository: %s' % (page['path'].name, ref))
                return ref
            if not target.exists():
                problems.append('%s: %s %s does not exist' % (page['path'].relative_to(ROOT).as_posix(), 'image' if is_img else 'link', ref))
                return ref
            if is_img:
                dest = assets / 'img' / rel.as_posix().replace('/', '__')
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(target, dest)
                return 'assets/img/' + dest.name
            # a link to another page of this book stays inside it; anything else points at the repository file
            for q in pages:
                if q['path'] == target:
                    return '#' + anchor(q)
            return 'https://github.com/Primaris-Research-Group/procurator-core/blob/v%s/%s' % (ver, rel.as_posix())
        return base

    chapters, toc = [], []
    for n, p in enumerate(pages, 1):
        h = p['head']
        body = re.sub(r'^# .*\n', '', p['body'].lstrip(), count=1)    # the page title comes from the header
        status = h.get('status', '')
        chapters.append(
            '<section class="chapter" id="%s"><div class="meta"><span class="num">%02d</span><span class="pill %s">%s</span>'
            '<span class="pill">%s %s</span>%s</div><h1>%s</h1>%s</section>' % (
                anchor(p), n, status.replace(' ', '-'), html.escape(status.capitalize()), 'PROCURATOR' if h.get('product', 'core') == 'core' else 'PROCURATOR-X',
                html.escape(h.get('release', ver)), ('<span class="pill">%s</span>' % html.escape(h['audience'])) if h.get('audience') not in (None, '', 'both') else '',
                html.escape(h.get('title', p['path'].stem)), markdown(body, resolver(p))))
        toc.append('<li><a href="#%s"><span class="num">%02d</span>%s</a><span class="pill %s">%s</span></li>' % (
            anchor(p), n, html.escape(h.get('title', p['path'].stem)), status.replace(' ', '-'), html.escape(status)))
    assets.mkdir(parents=True, exist_ok=True)
    for f in ('guide.css',):
        shutil.copyfile(ROOT / 'docs' / 'assets' / f, assets / f)
    shutil.copytree(ROOT / 'docs' / 'assets' / 'fonts', assets / 'fonts', dirs_exist_ok=True)
    shutil.copyfile(ROOT / 'docs' / 'images' / 'procurator-logo-dark.svg', assets / 'logo-dark.svg')
    shutil.copyfile(ROOT / 'docs' / 'images' / 'procurator-logo-light.svg', assets / 'logo-light.svg')
    cover = ROOT / spec['cover']
    if cover.exists():
        shutil.copyfile(cover, assets / ('cover-' + name + cover.suffix))
    else:
        problems.append('%s: cover image %s does not exist' % (name, spec['cover']))
    doc = TEMPLATE.format(title=html.escape(spec['title']), sub=html.escape(spec['sub']), release=html.escape(ver),
                          cover='assets/cover-%s%s' % (name, cover.suffix), toc='\n'.join(toc), chapters='\n'.join(chapters))
    path = out_dir / ('PROCURATOR-%s-%s.html' % (spec['title'].replace(' ', '-'), ver))
    path.write_text(doc, encoding='utf-8')
    return path


def anchor(page):
    return re.sub(r'[^a-z0-9]+', '-', page['path'].relative_to(ROOT).as_posix().lower()).strip('-')


def chrome():
    for c in (os.environ.get('PROCURATOR_TEST_CHROME'), shutil.which('google-chrome'), shutil.which('google-chrome-stable'), shutil.which('chromium'),
              '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'):
        if c and Path(c).exists():
            return c
    return None


def pdf(html_path, browser):
    out = html_path.with_suffix('.pdf')
    with tempfile.TemporaryDirectory() as profile:
        r = subprocess.run([browser, '--headless=new', '--disable-gpu', '--no-sandbox', '--allow-file-access-from-files',
                            '--user-data-dir=' + profile, '--no-pdf-header-footer', '--virtual-time-budget=8000',
                            '--print-to-pdf=' + str(out), html_path.resolve().as_uri()], capture_output=True, text=True, timeout=180)
    if r.returncode or not out.exists():
        raise RuntimeError('Chrome could not print %s: %s' % (html_path.name, (r.stderr or r.stdout)[-400:]))
    return out


TEMPLATE = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PROCURATOR {title} · {release}</title><link rel="stylesheet" href="assets/guide.css"></head>
<body>
<section class="cover">
 <div class="lockup"><img src="assets/logo-dark.svg" alt="" width="64" height="64"><span>PROCURATOR</span></div>
 <h1>{title}</h1><p class="sub">{sub}</p>
 <div class="chips"><span>Release {release}</span><span>Apache-2.0</span><span>Public preview</span></div>
 <img class="cover-art" src="{cover}" alt="">
 <p class="fine">Status words on every chapter: Proven (ran on real sites and accounts), Partly proven, Tested (passes automated tests; not yet run live), Not proven, Reference. Illustrations use demo data.</p>
</section>
<nav class="toc"><div class="lab">Contents</div><ol>{toc}</ol></nav>
<main>{chapters}</main>
<footer><img src="assets/logo-light.svg" alt="" width="22" height="22"> PROCURATOR · Primaris Research Group · release {release}</footer>
</body></html>
'''


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=str(ROOT / 'dist' / 'guides'))
    ap.add_argument('--html-only', action='store_true')
    ap.add_argument('--check', action='store_true', help='build in a temporary folder; exit 1 on any problem')
    ap.add_argument('--book', choices=sorted(BOOKS), action='append')
    a = ap.parse_args(argv)
    problems = []
    tmp = tempfile.TemporaryDirectory() if a.check else None
    out = Path(tmp.name if tmp else a.out)
    out.mkdir(parents=True, exist_ok=True)
    built = [build(b, out, problems) for b in (a.book or BOOKS)]
    if not (a.check or a.html_only):
        browser = chrome()
        if browser:
            built += [pdf(p, browser) for p in list(built)]
        else:
            print('Google Chrome not found: HTML only (set PROCURATOR_TEST_CHROME to its path for PDFs)')
    for p in problems:
        print('PROBLEM: ' + p)
    if not a.check:
        for p in built:
            print('wrote ' + str(p))
    if tmp:
        tmp.cleanup()
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())

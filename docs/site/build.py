#!/usr/bin/env python3
"""Build the PROCURATOR developer site (docs.primaris-research.org/procurator/) from one release tree.

    python3 docs/site/build.py [--src REPO] [--out DIR] [--preview] [--denylist FILE]

One source per page. Nothing on the site is a second copy of the product's text:
  * the user guide is rendered from the manual topics the assistant answers from (integrations/web-plugin/manual/*.md);
  * the setup and engineering guides are the Markdown files under docs/ that bin/build_guides.py also turns into books,
    plus SECURITY.md and CONTRIBUTING.md;
  * reference pages are generated here from the release tree: commands and tools (manual/inventory.json), connectors,
    built-in agents, versions, and "Messages you may see" from every topic's troubleshooting table;
  * only a few site pages live in docs/site/content/: the home page, what it is, known issues, runbooks, getting help,
    the glossary and the releases page.

Links between source files are written as file links (as GitHub and the guides read them) and become site links here; a
link to a file the site does not show points at the file in the repository.

Build from the release repository (procurator-core) or an exported tree, never from an owner's working copy. Checks that
fail the build: a page without a title or a proof level; an unknown proof level; a command or tool named in a topic's
front matter that the inventory does not register; a tool no connector declares; a broken link or anchor (zensical
--strict); anything loaded from another host; an e-mail address, phone number or IP address outside the documentation
ranges; and, with --denylist, any line of the private denylist.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent
PRODUCT = 'PROCURATOR core'
REPO_URL = 'https://github.com/Primaris-Research-Group/procurator-core'   # the public name is the owner's decision (launch plan, decision 2)
SITE_URL = 'https://docs.primaris-research.org/procurator/'
# PROCURATOR-X's own pages sit beside the landing page (landing/x/...), written at the same path. They describe the add-on
# at its own release, so they carry no figures from this tree; @X_REPO_URL@ is the add-on's public repository.
X_REPO_URL = 'https://github.com/Primaris-Research-Group/procurator-x'
LANDING_PAGES = ('x/index.html', 'x/guide/index.html')
# The PROCURATOR releases the add-on's current release takes (its RELEASE.json, 'requires'). While this tree's release is
# outside it, the pages keep their <!--xwait-->...<!--/xwait--> notes, which say so; inside it, the notes are left off.
X_NEEDS = ((0, 59, 14), (0, 60, 0))   # PROCURATOR-X 0.3.15
# The product's public home (landing/home.json) is a GitHub Pages site of its own, built with --landing-only.
HOME_REDIRECT = (
    '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>PROCURATOR</title>\n'
    '<link rel="canonical" href="{home}">\n'
    "<script>location.replace('{home}' + location.search + location.hash);</script>\n"
    '<meta http-equiv="refresh" content="0; url={home}">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex"></head>\n'
    '<body style="background:#0A0C12;color:#EDEFF3;font-family:system-ui,sans-serif;padding:40px;line-height:1.5">'
    '<p>PROCURATOR\'s home is now <a href="{home}" style="color:#3BB8EE">{host}</a>. '
    'The documentation stays here: <a href="docs/" style="color:#3BB8EE">Documentation</a>.</p></body></html>\n')
# The home's 404 page sends any other path on the home host to the same path here, so a guessed or shortened address
# (procurator.primaris-research.org/setup/install/) still reaches its page. The host is fixed; only the path is carried.
HOME_404 = (
    '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>PROCURATOR</title>\n'
    "<script>(function(){{var p=location.pathname.replace(/^\\/+/,'').replace(/^procurator\\//,'');"
    "location.replace('{docs}' + p + location.search + location.hash);}})();</script>\n"
    '<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex"></head>\n'
    '<body style="background:#0A0C12;color:#EDEFF3;font-family:system-ui,sans-serif;padding:40px;line-height:1.5">'
    '<p><a href="{home}" style="color:#3BB8EE">PROCURATOR home</a> · <a href="{docs}docs/" style="color:#3BB8EE">Documentation</a></p>'
    '</body></html>\n')

# The manual's words (manual/about.md). "not in this release" is the site's own, for things the plan leaves out.
LEVELS = {
    'proven': ('Proven', 'pc-proven'),
    'partly proven': ('Partly proven', 'pc-partly'),
    'tested': ('Tested', 'pc-tested'),
    'not proven': ('Not proven', 'pc-notproven'),
    'limit': ('Limit', 'pc-limit'),
    'reference': ('Reference', 'pc-reference'),
    'not in this release': ('Not in this release', 'pc-planned'),
}

# Manual topic -> page. The assistant-only topic is not published.
TOPICS = {
    'start': 'use/index.md', 'setup': 'use/setup.md', 'approvals': 'use/approvals.md', 'browser': 'use/browser.md', 'tasks': 'use/tasks.md',
    'machines': 'use/machines.md', 'signin': 'use/signin.md', 'sites': 'use/sites.md', 'email': 'use/email.md', 'slack': 'use/slack.md',
    'calls': 'use/calls.md', 'work': 'use/work.md', 'packets': 'use/packets.md', 'memory': 'use/memory.md',
    'health': 'use/health.md', 'devices': 'use/devices.md', 'models': 'use/models.md', 'settings': 'use/settings.md',
    'dashboard': 'use/dashboard.md', 'about': 'use/about.md', 'routines': 'use/routines.md', 'research': 'use/research.md',
    'heavy': 'use/heavy.md', 'handover': 'use/handover.md', 'links': 'use/links.md', 'conversations': 'use/conversations.md',
    'conversation-work': 'use/conversation-work.md',
    'status': 'start/proven.md', 'troubleshooting': 'troubleshoot/index.md', 'testing': 'engineering/how-features-are-proven.md',
    'admin': 'setup/administer.md', 'updating': 'setup/updating.md', 'releases': 'releases/history.md',
}
UNPUBLISHED = {'assistant'}
# `/manual WORD` in the text becomes a link to the page that answers it.
MANUAL_LINKS = {**{k: v for k, v in TOPICS.items()}, 'commands': 'reference/commands.md', 'tools': 'reference/tools.md'}

# Guide pages (docs/) and root files -> site page. Their own header gives the title and the proof level.
DOCS = {
    'docs/setup/README.md': 'setup/index.md', 'docs/setup/requirements.md': 'setup/requirements.md',
    'docs/install.md': 'setup/install.md', 'docs/setup/accounts-and-passkeys.md': 'setup/accounts-and-passkeys.md',
    'docs/setup/check-your-install.md': 'setup/check-your-install.md', 'docs/setup/add-a-mac.md': 'setup/add-a-mac.md',
    'docs/setup/add-a-windows-pc.md': 'setup/add-a-windows-pc.md', 'docs/setup/downloads.md': 'setup/downloads.md', 'docs/setup/several-computers.md': 'setup/several-computers.md',
    'docs/setup/household-network.md': 'setup/household-network.md', 'docs/setup/add-a-family-member.md': 'setup/add-a-family-member.md',
    'docs/setup/shared-windows-pc.md': 'setup/shared-windows-pc.md', 'docs/setup/member-guide.md': 'setup/member-guide.md',
    'docs/setup/spanish.md': 'setup/spanish.md', 'docs/setup/voicemail.md': 'setup/voicemail.md', 'docs/setup/upgrade-and-backup.md': 'setup/upgrade-and-backup.md',
    'docs/engineering/README.md': 'engineering/index.md',
    **{'docs/engineering/%s.md' % n: 'engineering/%s.md' % n.split('-', 1)[1] for n in (
        '01-architecture', '02-security-model', '03-machines', '04-add-ons-and-layers', '05-testing', '06-releasing', '07-code-map',
        '08-approvals-and-risk-classes', '09-browsing-and-the-vault', '10-agents-and-background-work', '11-data-and-retention',
        '12-known-security-gaps', '13-remote-mcp-connector', '14-dashboard-api', '15-custom-agents', '16-tools-and-connectors',
        '17-site-policy-and-platform-kits', '18-task-packets', '19-writing-a-manual-topic', '20-benchmarks-and-grading',
        '21-languages', '22-two-agents-shared-context')},
}
ROOT_FILES = {   # files without a guide header: (site page, title, proof level)
    'SECURITY.md': ('engineering/reporting-a-vulnerability.md', 'Reporting a vulnerability', 'reference'),
    'CONTRIBUTING.md': ('engineering/contributing.md', 'Contributing', 'reference'),
}
# Other repository paths that have a page on the site.
SITE_OF = {
    'integrations/web-plugin/manual/inventory.json': 'reference/commands.md',
    'integrations/web/connectors/': 'reference/connectors.md',
    'integrations/web/agents/builtin/': 'reference/agents.md',
    'RELEASE.json': 'reference/versions.md',
}

RISK_WORDS = {   # integrations/web/connectors.py
    'read': 'looks something up; nothing changes anywhere',
    'draft': "prepares something (a draft, a packet, a preview); nothing leaves the owner's accounts",
    'own_write': "changes the owner's own data (own calendar event, task, note, memory)",
    'external': 'reaches a third party (send, call, submit, book); only after an approval bound to the exact content',
    'public': 'publishes to an audience (a post); only after an approval with the publish preview',
    'owner': 'an owner-only command, or a notice to the owner themselves',
}
# Example text in the release that reads like a real address. Fixed here so the site never shows it, and printed by every
# build until the source carries the fixed text itself (then the entry is removed).
SOURCE_FIXES = [
    ('scheduling@clinic.org', 'scheduling@clinic.example.org', 'integrations/web-plugin/health.mjs (/healthconnect help)'),
]
X_COMMANDS = {'buildapprove', 'buildcancel', 'buildfrom', 'buildlog', 'buildnote', 'buildreview', 'buildstatus', 'xconfirm', 'xproposals'}   # v0.4.0 MA-07: X's change commands
X_TOOLS = {'build_cancel', 'build_prepare', 'build_status', 'run_change_propose'}


def front_matter(text):
    if not text.startswith('---\n'):
        return {}, text
    head, _, body = text[4:].partition('\n---\n')
    meta = {}
    for line in head.splitlines():
        k, sep, v = line.partition(':')
        if not sep:
            continue
        v = v.strip()
        if v.startswith('[') and v.endswith(']'):
            v = [x.strip().strip('"\'') for x in v[1:-1].split(',') if x.strip()]
        else:
            v = v.strip('"\'')
        meta[k.strip()] = v
    return meta, body


def badge(level):
    word, cls = LEVELS[level]
    return '<span class="pc-badge %s">%s</span>' % (cls, word)


def rel(from_page, to_page):
    """Relative link from one page to another (both paths under the docs folder)."""
    return os.path.relpath(to_page, os.path.dirname(from_page) or '.').replace(os.sep, '/')


def md_cell(s):
    return str(s or '').replace('|', '\\|').replace('\n', ' ').strip()


# One recorded run on the landing page (landing/clips.json). data-clip names it in the analytics events.
CLIP_HTML = (
    '<figure style="margin: 0; display: flex; flex-direction: column; gap: 12px{span}">'
    '<video controls preload="none" playsinline {poster}data-clip="{id}" style="width: 100%; aspect-ratio: 16 / 9; '
    'border-radius: 14px; border: 1px solid #232938; background: #000"><source src="assets/{file}" type="video/mp4"></video>'
    '<figcaption style="display: flex; flex-direction: column; gap: 6px">'
    '<span style="font-size: 17px; font-weight: 600; letter-spacing: -0.01em">{title}</span>'
    '<span style="font-size: 13px; line-height: 1.6; color: #7C869B">{caption}</span></figcaption></figure>')

# Google Analytics 4 (landing/analytics.json). No ad features. In the EEA, the UK and Switzerland consent defaults to denied,
# so there Google receives only cookieless pings. Events: video_start / video_complete (data-clip), sign_up (the
# release-news forms) and select_content (links marked data-ga).
GA_TAG = (
    '<script async src="https://www.googletagmanager.com/gtag/js?id=@GA4@"></script>'
    '<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}'
    "var pcNo={ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'};"
    "gtag('consent','default',Object.assign({analytics_storage:'denied',region:['AT','BE','BG','HR','CY','CZ','DK','EE','FI',"
    "'FR','DE','GR','HU','IS','IE','IT','LV','LI','LT','LU','MT','NL','NO','PL','PT','RO','SK','SI','ES','SE','GB','CH']},pcNo));"
    "gtag('consent','default',Object.assign({analytics_storage:'granted'},pcNo));"
    "gtag('js',new Date());gtag('config','@GA4@',{allow_google_signals:false,allow_ad_personalization_signals:false});"
    "document.addEventListener('DOMContentLoaded',function(){"
    "document.querySelectorAll('video[data-clip]').forEach(function(v){var s=0;"
    "v.addEventListener('play',function(){if(!s){s=1;gtag('event','video_start',{video_title:v.dataset.clip});}});"
    "v.addEventListener('ended',function(){gtag('event','video_complete',{video_title:v.dataset.clip});});});"
    "document.querySelectorAll('form[data-waitlist]').forEach(function(f){f.addEventListener('submit',function(){"
    "gtag('event','sign_up',{method:'buttondown',form_location:f.dataset.where||''});});});"
    "document.querySelectorAll('[data-ga]').forEach(function(a){a.addEventListener('click',function(){"
    "gtag('event','select_content',{content_type:'link',item_id:a.dataset.ga});});});});</script>\n")

class Build:
    def __init__(self, src, preview, source='public'):
        self.source = source   # 'private' until the repository is public: no links into it, and the site says so
        self.src = Path(src).resolve()
        self.preview = preview
        self.work = SITE / '.work'
        self.docs = self.work / 'docs'
        self.problems = []
        self.versions = self.read_versions()
        self.release = self.versions['web']
        inv = (self.src / 'integrations/web-plugin/manual/inventory.json').read_text()
        self.source_notes = []
        for bad, good, where in SOURCE_FIXES:
            if bad in inv:
                inv = inv.replace(bad, good)
                self.source_notes.append('source fix still needed in %s: %r -> %r' % (where, bad, good))
        self.inventory = json.loads(inv)
        self.connectors = self.read_connectors()

    # ---------- sources ----------
    def read_versions(self):
        s = self.src
        pkg = lambda p: json.loads((s / p).read_text())['version']
        worker = re.search(r"^VERSION = '([^']+)'", (s / 'integrations/browser-worker/browser_worker.py').read_text(), re.M).group(1)
        driver = re.search(r"DRIVER_VERSION='([^']+)'", (s / 'integrations/web-plugin/runner.cjs').read_text()).group(1)
        env = (s / 'config/env.example').read_text() if (s / 'config/env.example').exists() else ''
        image = (re.search(r'^OPENCLAW_IMAGE=(.+)$', env, re.M) or [None, 'not pinned in config/env.example'])[1]
        mcp = re.search(r"^VERSION = '([^']+)'", (s / 'integrations/web/connector_http.py').read_text(), re.M).group(1)
        return {'web': pkg('integrations/web-plugin/package.json'), 'mail': pkg('integrations/mail-plugin/package.json'),
                'voice': pkg('integrations/voice-plugin/package.json'), 'worker': worker, 'driver': driver, 'gateway': image.strip(),
                'remote_connector': mcp}

    def read_connectors(self):
        out = {}
        for f in sorted((self.src / 'integrations/web/connectors').glob('*.json')):
            d = json.loads(f.read_text())
            out[d.get('id') or f.stem] = {**d, '_file': 'integrations/web/connectors/' + f.name}
        return out

    # ---------- page writing ----------
    def write(self, page, title, level, body, sources=(), since=None):
        if level not in LEVELS:
            self.problems.append('%s: unknown proof level %r' % (page, level))
            level = 'reference'
        fm = '---\ntitle: %s\nlevel: %s\nsources: [%s]\n%s---\n' % (json.dumps(title), level, ', '.join(json.dumps(x) for x in sources),
                                                                  'since: %s\n' % since if since else '')
        p = self.docs / page
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(fm + '# ' + title + '\n\n' + body.strip() + '\n')

    # ---------- generated: the user guide ----------
    def manual_pages(self):
        mdir = self.src / 'integrations/web-plugin/manual'
        registered_c = {c['name'] for c in self.inventory['commands']} | set(self.inventory.get('gateway') or [])
        registered_t = {t['name'] for t in self.inventory['tools']}
        seen = set()
        for f in sorted(mdir.glob('*.md')):
            meta, body = front_matter(f.read_text())
            tid = meta.get('id') or f.stem
            seen.add(tid)
            if tid in UNPUBLISHED:
                continue
            if tid not in TOPICS:
                self.problems.append('manual topic %s has no page on the site (add it to TOPICS)' % tid)
                continue
            page = TOPICS[tid]
            for c in meta.get('commands') or []:
                if c.lstrip('/') not in registered_c:
                    self.problems.append('%s names %s, which the inventory does not register' % (f.name, c))
            for t in meta.get('tools') or []:
                if t not in registered_t:
                    self.problems.append('%s names tool %s, which the inventory does not register' % (f.name, t))
            title = meta.get('title', tid)
            if tid == 'start':
                title = 'Use PROCURATOR: ' + title.split(': ', 1)[-1]
            text = self.manual_body(body, page)
            extra = []
            cmds = [c for c in meta.get('commands') or [] if c.lstrip('/') != 'manual']
            tools = [t for t in meta.get('tools') or [] if t != 'procurator_manual']
            if cmds or tools:
                extra.append('\n## Commands and tools in this topic\n')
                def ref(name, kind):
                    if (kind == 'cmd' and name in X_COMMANDS) or (kind == 'tool' and name in X_TOOLS):
                        return '`%s%s` (PROCURATOR-X)' % ('/' if kind == 'cmd' else '', name)
                    return '[`%s%s`](%s#%s-%s)' % ('/' if kind == 'cmd' else '', name,
                                                 rel(page, 'reference/%s.md' % ('commands' if kind == 'cmd' else 'tools')), kind, name)
                if cmds:
                    extra.append('Commands: ' + ', '.join(ref(c.lstrip('/'), 'cmd') for c in cmds) + '.\n')
                if tools:
                    extra.append('\nTools: ' + ', '.join(ref(t, 'tool') for t in tools) + '.\n')
            self.write(page, title, meta.get('status', 'reference'), text + '\n' + ''.join(extra),
                       sources=['integrations/web-plugin/manual/' + f.name], since=meta.get('since'))
        for tid in TOPICS:
            if tid not in seen:
                self.problems.append('TOPICS lists %s but the manual has no such topic' % tid)

    def manual_body(self, body, page):
        def link(m):
            word = m.group(1)
            target = MANUAL_LINKS.get(word)
            if not target:
                return m.group(0)
            return '[`/manual %s`](%s)' % (word, rel(page, target))
        body = re.sub(r'`/manual ([a-z]+)`', link, body)
        body = self.topic_column(body, page)
        return self.badge_cells(body)

    @staticmethod
    def topic_column(text, page):
        """In a table whose last column is "Topic" (the troubleshooting topic), the topic word becomes a link."""
        out, linking = [], False
        for line in text.splitlines():
            s = line.strip()
            if s.startswith('|') and s.endswith('|'):
                cells = s[1:-1].split('|')
                if cells and cells[-1].strip().lower() == 'topic':
                    linking = True
                elif linking and not re.fullmatch(r'[\s:-]*', cells[-1]):
                    word = cells[-1].strip()
                    if word in TOPICS:
                        cells[-1] = ' [%s](%s) ' % (word, rel(page, TOPICS[word]))
                    line = '|' + '|'.join(cells) + '|'
            else:
                linking = False
            out.append(line)
        return '\n'.join(out)

    @staticmethod
    def badge_cells(text):
        """A table cell that holds only a proof-level word becomes that level's badge."""
        out = []
        for line in text.splitlines():
            s = line.strip()
            if s.startswith('|') and s.endswith('|') and not re.fullmatch(r'\|[\s:|-]+\|', s):
                cells = s[1:-1].split('|')
                cells = [' %s ' % badge(c.strip().lower()) if c.strip().lower() in LEVELS else c for c in cells]
                line = '|' + '|'.join(cells) + '|'
            out.append(line)
        return '\n'.join(out)

    # ---------- the guides: docs/ and the root files ----------
    def site_of(self, repo_path):
        """The site page that shows a repository path, or None."""
        if repo_path in DOCS:
            return DOCS[repo_path]
        if repo_path in ROOT_FILES:
            return ROOT_FILES[repo_path][0]
        if repo_path in SITE_OF:
            return SITE_OF[repo_path]
        m = re.fullmatch(r'integrations/web-plugin/manual/([a-z]+)\.md', repo_path)
        if m and m.group(1) in TOPICS:
            return TOPICS[m.group(1)]
        return None

    def relink(self, body, src_path, page):
        """File links in a source file become site links; images are copied in; anything else points at the repository."""
        import posixpath
        src_dir = posixpath.dirname(src_path)

        def target(ref):
            path, _, frag = ref.partition('#')
            full = posixpath.normpath(posixpath.join(src_dir, path)) + ('/' if path.endswith('/') else '')
            if full.startswith('../') or full.startswith('/'):
                self.problems.append('%s: link outside the repository: %s' % (src_path, ref))
                return ref, full, frag
            return None, full, frag

        def link(m):
            label, ref = m.group(1), m.group(2)
            if re.match(r'[a-z]+:', ref) or ref.startswith('#'):
                return m.group(0)
            bad, full, frag = target(ref)
            if bad:
                return m.group(0)
            if not (self.src / full.rstrip('/')).exists():
                self.problems.append('%s: link to %s, which does not exist' % (src_path, ref))
                return m.group(0)
            site = self.site_of(full)
            if site:
                return '[%s](%s%s)' % (label, rel(page, site), '#' + frag if frag and full not in SITE_OF else '')
            kind = 'tree' if full.endswith('/') or (self.src / full).is_dir() else 'blob'
            return '[%s](%s/%s/main/%s%s)' % (label, REPO_URL, kind, full.rstrip('/'), '#' + frag if frag else '')

        def image(ref):
            bad, full, frag = target(ref)
            if bad or not (self.src / full).is_file():
                self.problems.append('%s: image %s does not exist' % (src_path, ref))
                return ref
            dest = 'files/' + full
            (self.docs / dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.src / full, self.docs / dest)
            return rel(page, dest)

        body = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)\)', lambda m: '![%s](%s)' % (m.group(1), image(m.group(2))), body)
        body = re.sub(r'(?<!!)\[([^\]]+)\]\(([^)\s]+)\)', link, body)
        body = re.sub(r'(<img\b[^>]*\bsrc=")([^"]+)(")', lambda m: m.group(1) + (m.group(2) if re.match(r'[a-z]+:', m.group(2)) else image(m.group(2))) + m.group(3), body)
        return body

    def guide_pages(self):
        for src, page in DOCS.items():
            f = self.src / src
            if not f.exists():
                self.problems.append('%s is in the page map but not in the tree' % src)
                continue
            meta, body = front_matter(f.read_text())
            title = meta.get('title') or f.stem
            if meta.get('audience') == 'assistant':
                self.problems.append('%s is written for the assistant; it is not published' % src)
                continue
            body = re.sub(r'^\s*# .*\n', '', body, count=1)
            self.write(page, title, (meta.get('status') or '').lower(), self.badge_cells(self.relink(body, src, page)), sources=[src])
        for src, (page, title, level) in ROOT_FILES.items():
            body = re.sub(r'^\s*# .*\n', '', (self.src / src).read_text(), count=1)
            self.write(page, title, level, self.relink(body, src, page), sources=[src])

    # ---------- generated: messages you may see ----------
    def messages_page(self):
        mdir = self.src / 'integrations/web-plugin/manual'
        rows = []
        for f in sorted(mdir.glob('*.md')):
            meta, body = front_matter(f.read_text())
            tid = meta.get('id') or f.stem
            if tid in UNPUBLISHED or tid == 'troubleshooting' or tid not in TOPICS:
                continue
            m = re.search(r'^## Troubleshooting\s*\n(.*?)(?=^## |\Z)', body, re.M | re.S)
            if not m:
                continue
            for line in m.group(1).splitlines():
                cells = [c.strip() for c in line.strip().strip('|').split('|')]
                if len(cells) != 3 or set(cells[0]) <= set('-: ') or cells[0].lower() == 'you see':
                    continue
                rows.append((tid, cells))
        page = 'troubleshoot/messages.md'
        out = ['What the assistant, the dashboard or a log may show you, what it means, and what to do. Collected at build time from the '
               'troubleshooting table of every user-guide topic, so it always matches the release. For symptoms rather than exact '
               'words, start with [Troubleshooting](index.md).\n']
        current = None
        for tid, (see, means, do) in rows:
            if tid != current:
                current = tid
                t = front_matter((mdir / (tid + '.md')).read_text())[0].get('title', tid)
                out.append('\n## %s\n\nFrom [%s](%s).\n\n| You see | What it means | What to do |\n|---|---|---|' % (t.split(':')[0], t, rel(page, TOPICS[tid])))
            out.append('| %s | %s | %s |' % (see, means, self.manual_body(do, page)))
        self.write(page, 'Messages you may see', 'reference', '\n'.join(out), sources=['integrations/web-plugin/manual/*.md'])
        return len(rows)

    # ---------- generated: reference ----------
    def commands_page(self):
        page = 'reference/commands.md'
        cmds = sorted(self.inventory['commands'], key=lambda c: c['name'])
        core = [c for c in cmds if c['name'] not in X_COMMANDS]
        by = {}
        for c in core:
            by.setdefault(c['plugin'], []).append(c)
        names = {'web': 'Web plugin (browser, tasks, memory, dashboard, health, manual)', 'mail': 'Mail plugin (email, calendar, contacts, texts)',
                 'voice': 'Voice plugin (phone calls)'}
        out = ['Every chat command PROCURATOR %s registers: **%d** (plus %d gateway built-ins: %s). Generated from '
               '`integrations/web-plugin/manual/inventory.json`, which `bin/manual-inventory.mjs` writes from the plugins themselves; '
               'the manual test fails when a registered command is undocumented. Commands are typed in your chat with the assistant; '
               'most have a plain-words equivalent ("show my jobs").\n' % (self.release, len(core), len(self.inventory.get('gateway') or []),
                                                                         ', '.join('`/%s`' % g for g in self.inventory.get('gateway') or [])),
               '!!! note "Approvals in these lines"\n    Lines such as `/mailsend ID CODE` show the shape of an approval. The ID and code come from '
               'the review card for that exact content; there is nothing to look up or invent.\n']
        for plugin in ('web', 'mail', 'voice'):
            if plugin not in by:
                continue
            out.append('\n## %s\n\n| Command | What it does |\n|---|---|' % names.get(plugin, plugin))
            for c in by[plugin]:
                out.append('| <span id="cmd-%s"></span>`/%s` | %s |' % (c['name'], c['name'], md_cell(c.get('description'))))
        gw = self.inventory.get('gateway') or []
        if gw:
            out.append('\n## Gateway built-ins\n\nProvided by the OpenClaw gateway itself, not by a PROCURATOR plugin.\n\n| Command | What it does |\n|---|---|')
            what = {'stop': 'Stops the current reply. `/stopall` (web plugin) also stops running tasks and browsers.',
                    'new': 'Starts a new conversation session.', 'think': 'Sets how much the model thinks before it answers.',
                    'reasoning': 'Shows or hides the model\'s reasoning, where the model offers it.'}
            for g in gw:
                out.append('| <span id="cmd-%s"></span>`/%s` | %s |' % (g, g, what.get(g, 'Gateway command.')))
        x = [c for c in cmds if c['name'] in X_COMMANDS]
        if x:
            out.append('\n## Not in this release: PROCURATOR-X\n\nThe build commands (%s) belong to the PROCURATOR-X add-on, which has '
                       'its own pages: [how it works](https://procurator.primaris-research.org/x/) and its '
                       '[user guide](https://procurator.primaris-research.org/x/guide/).' % ', '.join('`/%s`' % c['name'] for c in x))
        self.write(page, 'Commands', 'reference', '\n'.join(out), sources=['integrations/web-plugin/manual/inventory.json'])
        return len(core)

    def tools_page(self):
        page = 'reference/tools.md'
        where = {}
        for cid, d in self.connectors.items():
            for t, v in (d.get('tools') or {}).items():
                where[t] = (cid, v if isinstance(v, dict) else {'risk': v})
        tools = sorted((t for t in self.inventory['tools'] if t['name'] not in X_TOOLS), key=lambda t: t['name'])
        counts = {}
        for t in tools:
            r = where.get(t['name'], (None, {}))[1].get('risk', 'undeclared')
            counts[r] = counts.get(r, 0) + 1
        out = ['The **%d** tools the model can be offered in %s, each with the connector that declares it and its risk class. A tool '
               'that no connector declares is refused at run time and fails the inventory test (deny by default). Generated from '
               '`manual/inventory.json` and `integrations/web/connectors/*.json`.\n' % (len(tools), self.release),
               '| Risk class | Tools | Meaning |\n|---|---|---|']
        for r in ('read', 'draft', 'own_write', 'external', 'public', 'owner', 'undeclared'):
            if counts.get(r):
                out.append('| `%s` | %d | %s |' % (r, counts[r], RISK_WORDS.get(r, '**not declared: the build should fail**')))
        out.append('\nHow the classes are enforced: [Approvals and risk classes](%s).\n' % rel(page, 'engineering/approvals-and-risk-classes.md'))
        out.append('| Tool | Connector | Risk | Notes |\n|---|---|---|---|')
        for t in tools:
            cid, v = where.get(t['name'], (None, {}))
            if not cid:
                self.problems.append('tool %s is registered but no connector declares it' % t['name'])
            notes = '; '.join(x for x in (v.get('note'), 'leaves the box' if v.get('outbound') else '',
                                          'audience: %s' % v['audience'] if v.get('audience') else '') if x)
            out.append('| <span id="tool-%s"></span>`%s` | %s | `%s` | %s |' % (
                t['name'], t['name'], '[%s](connectors.md#%s)' % (cid, cid) if cid else '—', v.get('risk', '—'), md_cell(notes)))
        out.append('\nNot listed: the PROCURATOR-X build tools (%s), which belong to that add-on.' % ', '.join('`%s`' % t for t in sorted(X_TOOLS)))
        self.write(page, 'Tools', 'reference', '\n'.join(out), sources=['integrations/web-plugin/manual/inventory.json', 'integrations/web/connectors/'])
        return len(tools)

    def connectors_page(self):
        page = 'reference/connectors.md'
        out = ['Every connector manifest in %s (`integrations/web/connectors/*.json`, manifest version 2). A connector groups tools '
               'around one service or capability and declares how it signs in and what each tool may do. The format: '
               '[Tools and connectors](%s).\n' % (self.release, rel(page, 'engineering/tools-and-connectors.md'))]
        groups = {'general': [], 'health': []}
        for cid, d in self.connectors.items():
            groups.setdefault(d.get('class') or 'general', []).append((cid, d))
        out.append('| Connector | Class | Sign-in | Tools |\n|---|---|---|---|')
        for cls in sorted(groups):
            for cid, d in groups[cls]:
                out.append('| [%s](#%s) | %s | %s | %d |' % (cid, cid, cls, (d.get('auth') or {}).get('type', '—'), len(d.get('tools') or {})))
        for cls in sorted(groups):
            for cid, d in groups[cls]:
                out.append('\n## %s {#%s}\n\n**%s.** %s\n' % (cid, cid, md_cell(d.get('title')), md_cell(d.get('description'))))
                facts = ['Class: `%s`' % cls, 'plugin: `%s`' % d.get('plugin', '—'), 'sign-in: `%s`' % (d.get('auth') or {}).get('type', '—'),
                         'manifest: `%s`' % d['_file']]
                out.append(' · '.join(facts) + '\n')
                if d.get('setup'):
                    out.append('Setup: ' + md_cell(d['setup']) + '\n')
                tools = d.get('tools') or {}
                if tools:
                    out.append('| Tool | Risk | Notes |\n|---|---|---|')
                    for t, v in tools.items():
                        v = v if isinstance(v, dict) else {'risk': v}
                        out.append('| [`%s`](tools.md#tool-%s) | `%s` | %s |' % (t, t, v.get('risk'), md_cell(v.get('note'))))
                else:
                    out.append('No model tools.')
        self.write(page, 'Connectors', 'reference', '\n'.join(out), sources=['integrations/web/connectors/'])
        return len(self.connectors)

    def agents_page(self):
        page = 'reference/agents.md'
        adir = self.src / 'integrations/web/agents/builtin'
        agents = [json.loads(f.read_text()) for f in sorted(adir.glob('*.json')) if f.name != 'MANIFEST.json']
        out = ['The %d agents shipped with %s (`integrations/web/agents/builtin/`, schema %s). Background tasks pick one by its '
               '`select` rules, checked in code, not by the model. Each runs with only the connectors and access levels listed. '
               'To write your own: [Custom agents](%s).\n' % (len(agents), self.release, agents[0].get('schema'), rel(page, 'engineering/custom-agents.md')),
               '| Agent | Use for | Not for | Lead model | Verifier |\n|---|---|---|---|---|']
        for a in agents:
            lead = a.get('lead') or {}
            ver = (a.get('verifier') or {}).get('mode', '—')
            out.append('| [%s](#%s) | %s | %s | %s, %s effort | %s |' % (a['name'], a['id'], md_cell(a.get('use_for')), md_cell(a.get('not_for')),
                                                                     lead.get('model', '—'), lead.get('effort', '—'), ver))
        for a in agents:
            out.append('\n## %s {#%s}\n' % (a['name'], a['id']))
            if a['id'] == 'coding':
                out.append('!!! note "Code builds"\n    This agent plans and reviews code in core. Running builds on your Mac or PC is '
                           'PROCURATOR-X, an add-on with [its own pages](https://procurator.primaris-research.org/x/).\n')
            if a.get('rules'):
                out.append('Rules: ' + ' '.join(md_cell(r) for r in a['rules']) + '\n')
            conns = (a.get('tools') or {}).get('connectors') or {}
            if conns:
                out.append('Connectors and access: ' + ', '.join(('[%s](connectors.md#%s) (%s)' % (c, c, lvl)) if c in self.connectors
                                                              else '%s (%s; PROCURATOR-X)' % (c, lvl) for c, lvl in conns.items()) + '.\n')
            layer = (a.get('tools') or {}).get('layer_connectors') or {}
            if layer:
                out.append('Add-on connectors (used only where the add-on is installed): ' + ', '.join('%s (%s)' % (c, lvl) for c, lvl in layer.items()) + '.\n')
            h = a.get('helpers') or {}
            lim = a.get('limits') or {}
            pv = a.get('privacy') or {}
            bits = []
            if h:
                bits.append('helpers: up to %s (%s)' % (h.get('max'), h.get('agent') or h.get('model')))
            if lim.get('budget_usd') is not None:
                bits.append('budget: $%s a task' % lim['budget_usd'])
            if 'health' in pv:
                bits.append('health data: %s' % ('allowed' if pv['health'] else 'never'))
            if bits:
                out.append(' · '.join(bits) + '\n')
        self.write(page, 'Built-in agents', 'reference', '\n'.join(out), sources=['integrations/web/agents/builtin/'])
        return len(agents)

    def versions_page(self):
        v = self.versions
        rows = [('Web (broker, dashboard, web plugin, manual)', v['web'], 'integrations/web-plugin/package.json'),
                ('Mail plugin and broker', v['mail'], 'integrations/mail-plugin/package.json'),
                ('Voice plugin', v['voice'], 'integrations/voice-plugin/package.json'),
                ('Browser worker (Mac and PC)', v['worker'], 'integrations/browser-worker/browser_worker.py'),
                ('Browser driver (in the worker)', v['driver'], 'integrations/web-plugin/runner.cjs'),
                ('Remote MCP connector', v['remote_connector'], 'integrations/web/connector_http.py'),
                ('Gateway image (OpenClaw)', '`%s`' % v['gateway'], 'config/env.example')]
        out = ['What one release is made of. Read from the files at build time. The dashboard\'s Machines page and the deploy test '
               'compare a running box against the same numbers.\n', '| Part | Version | Read from |\n|---|---|---|']
        out += ['| %s | %s | `%s` |' % r for r in rows]
        out.append('\n**Compatibility rule:** a release is one set. The worker on each computer must match the driver version the '
                   'server expects; the dashboard says "needs the installer" when it does not. A release is *deployed* only when '
                   '`bin/test-deployment.sh` passes on the server, not when files are copied.\n')
        rel_json = self.src / 'RELEASE.json'
        if rel_json.exists():
            r = json.loads(rel_json.read_text())
            out.append('\n`RELEASE.json` names the same set (checked in CI by `bin/release.py check`): channel **%s**, released %s, '
                       'dashboard API version %s, connector manifest version %s, layer interface %s.'
                       % (r.get('channel', '—'), r.get('released', '—'), r.get('api_version', '—'), r.get('manifest_version', '—'), r.get('layer_api', '—')))
            for k, v in (r.get('components') or {}).items():
                mine = {'web-plugin': 'web', 'mail-plugin': 'mail', 'voice-plugin': 'voice', 'browser-worker': 'worker', 'browser-driver': 'driver'}.get(k)
                if mine and self.versions.get(mine) != v:
                    self.problems.append('RELEASE.json says %s %s, the tree says %s' % (k, v, self.versions.get(mine)))
        self.write('reference/versions.md', 'Versions in this release', 'reference', '\n'.join(out), sources=[r[2] for r in rows] + ['RELEASE.json'])

    # ---------- the home page's summary of the status table ----------
    def status_summary(self):
        meta, body = front_matter((self.src / 'integrations/web-plugin/manual/status.md').read_text())
        counts = {}
        for line in body.splitlines():
            cells = [c.strip().lower() for c in line.strip().strip('|').split('|')]
            if len(cells) >= 2 and cells[1] in LEVELS:
                counts[cells[1]] = counts.get(cells[1], 0) + 1
        total = sum(counts.values())
        items = ''.join('<li>%s <strong>%d</strong></li>' % (badge(k), counts[k]) for k in ('proven', 'partly proven', 'tested', 'not proven', 'limit') if counts.get(k))
        block = ('<ul class="pc-tally">%s</ul>\n\n<p class="pc-tally-note">%d features in the status table of release %s, counted when this site was built. '
                 'Each row says what the evidence is and what is missing.</p>' % (items, total, self.release))
        home = self.docs / 'docs' / 'index.md'   # the documentation's home; the site root is the landing page
        t = home.read_text()
        for key, val in (('<!-- STATUS_SUMMARY -->', block), ('@RELEASE@', self.release), ('@WORKER@', self.versions['worker']),
                         ('@DRIVER@', self.versions['driver']), ('@COMMANDS@', str(len([c for c in self.inventory['commands'] if c['name'] not in X_COMMANDS]))),
                         ('@TOOLS@', str(len([x for x in self.inventory['tools'] if x['name'] not in X_TOOLS]))),
                         ('@CONNECTORS@', str(len(self.connectors)))):
            t = t.replace(key, val)
        home.write_text(t)

    # ---------- every page: the line under the title ----------
    def decorate(self):
        for p in sorted(self.docs.rglob('*.md')):
            page = str(p.relative_to(self.docs))
            text = p.read_text()
            meta, body = front_matter(text)
            if not meta.get('title'):
                self.problems.append('%s: no title in its front matter' % page)
                continue
            level = (meta.get('level') or '').lower()
            if level not in LEVELS:
                self.problems.append('%s: missing or unknown proof level %r' % (page, meta.get('level')))
                continue
            if meta.get('home'):
                continue
            srcs = meta.get('sources') or []
            if isinstance(srcs, str):
                srcs = [srcs]
            parts = ['<span>%s</span>' % PRODUCT, '<span>release %s</span>' % self.release, badge(level)]
            if meta.get('since'):
                parts.append('<span>since %s</span>' % html.escape(meta['since']))
            if srcs:
                links = []
                for s in srcs[:3]:
                    target = REPO_URL + ('/tree/main/' if s.endswith('/') or '*' in s else '/blob/main/') + s.replace('*.md', '')
                    links.append('<a href="%s">%s</a>' % (html.escape(target), html.escape(s)))
            line = '<div class="pc-meta">%s</div>\n' % ''.join('<span class="pc-m">%s</span>' % x for x in parts)
            if srcs:
                line += '<div class="pc-source">Source: %s</div>\n' % ', '.join(links)
            m = re.search(r'^# .+\n', body, re.M)
            if not m:
                self.problems.append('%s: no H1 title line' % page)
                continue
            body = body[:m.end()] + '\n' + line + body[m.end():]
            head = '---\ntitle: %s\n---\n' % json.dumps(meta['title'])
            p.write_text(head + body)

    # ---------- build ----------
    def config(self):
        t = (SITE / 'zensical.toml').read_text()
        t = t.replace('@SITE_URL@', SITE_URL).replace('@USE_DIRECTORY_URLS@', 'false' if self.preview else 'true')
        t = t.replace('@PREVIEW@', 'true' if self.preview else 'false').replace('@RELEASE@', self.release)
        t = t.replace('@SOURCE_PRIVATE@', 'true' if self.source == 'private' else 'false')
        # The site root is the landing page, not a theme page, so pages load whole (no instant navigation).
        t = re.sub(r'\s*"navigation\.instant(?:\.prefetch)?",', '', t)
        (self.work / 'zensical.toml').write_text(t)
        shutil.copytree(SITE / 'overrides', self.work / 'overrides')

    def run(self, out, denylist):
        if self.work.exists():
            shutil.rmtree(self.work)
        shutil.copytree(SITE / 'content', self.docs)
        shutil.copytree(self.src / 'docs/assets/fonts', self.docs / 'assets/fonts')   # the guides' fonts, with their OFL licences
        # The documentation's header carries the one-colour mark (black; the theme CSS shows it white in the dark scheme).
        # The full-colour mark stays on the landing page (landing() below).
        shutil.copyfile(self.src / 'docs/images/procurator-logo-mono.svg', self.docs / 'assets/procurator-mark.svg')
        self.manual_pages()
        self.guide_pages()
        n_msg = self.messages_page()
        n_cmd = self.commands_page()
        n_tool = self.tools_page()
        n_conn = self.connectors_page()
        n_agent = self.agents_page()
        self.versions_page()
        self.status_summary()
        self.decorate()
        for p in self.docs.rglob('*.md'):
            if '@RELEASE@' in p.read_text():
                p.write_text(p.read_text().replace('@RELEASE@', self.release).replace('@WORKER@', self.versions['worker']).replace('@DRIVER@', self.versions['driver']))
        if self.problems:
            raise SystemExit('Site build stopped:\n  ' + '\n  '.join(self.problems))
        self.config()
        r = subprocess.run(['zensical', 'build', '--strict', '--clean'], cwd=self.work, capture_output=True, text=True,
                           env={**os.environ, 'NO_COLOR': '1', 'TERM': 'dumb'})
        log = (r.stdout + r.stderr).strip()
        warnings = [l for l in log.splitlines() if re.search(r'warn|error|not found|broken', l, re.I)]
        if r.returncode != 0 or warnings:
            log = re.sub(r'\x1b\[[0-9;]*m', '', log)
            keep = [l.rstrip() for l in log.splitlines() if re.search(r'Warning|Error|\[ \S+\.md:\d+', l)]
            raise SystemExit('zensical build failed:\n  ' + '\n  '.join(keep[:80] or log.splitlines()[-40:]))
        built = self.work / 'site'
        home, live = self.home()
        # Once the home is live the landing page and PROCURATOR-X's pages are published there only; no second copy here.
        self.landing(built, subpages=not (live and not self.preview))
        self.analytics(built)
        if live and not self.preview:
            # The landing page lives at the home now. This root only forwards there (with #anchors); the landing's
            # assets stay so old links to a clip or the sharing image keep working, and every deeper page is unchanged.
            (built / 'index.html').write_text(HOME_REDIRECT.format(home=home, host=home.split('/')[2]))
        if self.source == 'private':
            self.unlink_repository(built)
        self.check_output(built, denylist)
        out = Path(out).resolve()
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(built, out)
        for n in self.source_notes:
            print('NOTE: ' + n)
        print('Built %s for release %s: %d commands, %d tools, %d connectors, %d agents, %d messages -> %s'
              % (PRODUCT, self.release, n_cmd, n_tool, n_conn, n_agent, n_msg, out))

    # ---------- the site root: the landing page ----------
    def landing(self, built, home=None, subpages=True):
        """docs/site/landing/index.html becomes the site's index.html, with this release's figures. The documentation's
        own home is docs/. Its blocks <!--public-->...<!--/public--> and <!--private-->...<!--/private--> follow --source.
        With home (the --landing-only build for the product's own host), the page's links into the documentation become
        absolute addresses here, and its sharing address and canonical link name the home.
        The pages in LANDING_PAGES (PROCURATOR-X) are filled the same way and written beside it, at their own paths."""
        keep, drop = ('public', 'private') if self.source == 'public' else ('private', 'public')
        if self.source == 'public':
            # 0.56.1: download first, then run. Piped into bash the installer can stop after "Gateway configured" (I-2).
            install = '<br>'.join(html.escape(x) for x in (
                'curl -fsSL %s/main/bin/install.sh -o install.sh' % REPO_URL.replace('https://github.com/', 'https://raw.githubusercontent.com/'),
                'sudo bash install.sh --repo %s.git' % REPO_URL))
        else:
            install = ('<a href="setup/install/" style="color: #3BB8EE">Read the install guide</a>'
                       '<span style="color: #7C869B"> · the installer opens with the first public release</span>')
        # The waitlist (landing/waitlist.json: the Buttondown username), the recorded runs (landing/clips.json) and the
        # analytics notice (landing/analytics.json) appear only when they are set up, so the page never shows a form that
        # goes nowhere, an empty player or a notice for a tag that is not there.
        waitlist = ''
        try:
            waitlist = (json.loads((SITE / 'landing' / 'waitlist.json').read_text()).get('buttondown') or '').strip()
        except (OSError, ValueError):
            waitlist = ''
        if waitlist and not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', waitlist):
            raise SystemExit('landing/waitlist.json: "buttondown" must be the Buttondown username (letters, digits, - or _)')
        clips = self.clips()
        ga = self.analytics_id()
        n_cmd = len([c for c in self.inventory['commands'] if c['name'] not in X_COMMANDS])
        n_tool = len([x for x in self.inventory['tools'] if x['name'] not in X_TOOLS])
        here = tuple(int(n) for n in re.findall(r'\d+', self.release)[:3])
        x_fits = X_NEEDS[0] <= here < X_NEEDS[1]

        def fill(page):
            """One page of the landing folder, at its own path ('index.html', 'x/index.html', ...). Its links are written
            from the landing page's folder; a page below it gets them turned to its own depth."""
            t = (SITE / 'landing' / page).read_text()
            folder = page.rsplit('/', 1)[0] + '/' if '/' in page else ''
            up = '../' * folder.count('/')
            t = re.sub(r'<!--%s-->.*?<!--/%s-->' % (drop, drop), '', t, flags=re.S)
            t = re.sub(r'<!--/?%s-->' % keep, '', t)
            for name, on in (('waitlist', bool(waitlist)), ('clip', bool(clips)), ('analytics', bool(ga)), ('xwait', not x_fits)):
                if on:
                    t = re.sub(r'<!--/?%s-->' % name, '', t)
                else:
                    t = re.sub(r'<!--%s-->.*?<!--/%s-->' % (name, name), '', t, flags=re.S)
            # <!--from X.Y.Z-->...<!--/from--> is shown from that release on, <!--until X.Y.Z-->...<!--/until--> before it: what is announced
            # as the next update turns into "new" with the release itself, with nobody having to edit the page that day.
            for word, on in (('from', lambda v: here >= v), ('until', lambda v: here < v)):
                t = re.sub(r'<!--%s (\d+)\.(\d+)\.(\d+)-->(.*?)<!--/%s-->' % (word, word),
                           lambda m: m.group(4) if on(tuple(int(n) for n in m.groups()[:3])) else '', t, flags=re.S)
            if waitlist:
                t = t.replace('@WAITLIST_ACTION@', 'https://buttondown.com/api/emails/embed-subscribe/' + waitlist)
            if clips:
                t = t.replace('@CLIPS@', '\n'.join(CLIP_HTML.format(
                    id=html.escape(c['id']), file=html.escape(c['file']), title=html.escape(c['title']), caption=html.escape(c['caption']),
                    span='; grid-column: 1 / -1' if c.get('featured') else '',
                    poster=('poster="assets/%s" ' % html.escape(c['poster'])) if c.get('poster') else '') for c in clips))
            # @HOME@ is the landing page itself: its address on the home's own host, else the way back up to it.
            for key, val in (('@PAGE_URL@', (home or SITE_URL) + folder), ('@SITE_URL@', home or SITE_URL), ('@REPO_URL@', REPO_URL),
                             ('@X_REPO_URL@', X_REPO_URL), ('@INSTALL@', install), ('@RELEASE@', self.release),
                             ('@TOOLS@', str(n_tool)), ('@COMMANDS@', str(n_cmd)), ('@HOME@', home or up or './')):
                t = t.replace(key, val)
            if self.preview:   # file URLs: no directory indexes
                t = re.sub(r'href="((?:docs|start/proven|setup/install|setup/downloads)/)"', lambda m: 'href="%sindex.html"' % m.group(1) if m.group(1) == 'docs/' else 'href="%s.html"' % m.group(1).rstrip('/'), t)
                t = re.sub(r'href="((?:\./|(?:\.\./)+)(?:x/(?:guide/)?)?)(#[^"]*)?"', lambda m: 'href="%sindex.html%s"' % (m.group(1), m.group(2) or ''), t)
            if home:
                t = re.sub(r'(href|action)="(?!#|assets/|[a-z][a-z0-9+.-]*:|/)([^"]*)"', lambda m: '%s="%s%s"' % (m.group(1), SITE_URL, m.group(2)), t)
                t = t.replace('<link rel="icon"', '<link rel="canonical" href="%s">\n<link rel="icon"' % (home + folder), 1)
            elif up:   # a page below the landing page, on this site: its links into the guide start from the landing page's folder
                t = re.sub(r'(href|action)="(?!#|assets/|[a-z][a-z0-9+.-]*:|/|\.)([^"]*)"', lambda m: '%s="%s%s"' % (m.group(1), up, m.group(2)), t)
            if up:
                t = re.sub(r'((?:src|href|poster)="|url\(")assets/', lambda m: m.group(1) + up + 'assets/', t)
            left = re.findall(r'@[A-Z_]+@|<!--/?(?:public|private|waitlist|clip|analytics|xwait|from[^>]*|until[^>]*)-->', t)
            if left:
                raise SystemExit('landing page %s: unfilled %s' % (page, sorted(set(left))))
            (built / page).parent.mkdir(parents=True, exist_ok=True)
            (built / page).write_text(t)

        fill('index.html')
        for page in (LANDING_PAGES if subpages else ()):
            fill(page)
        shutil.copyfile(self.src / 'docs/images/procurator-logo-dark.svg', built / 'assets' / 'procurator-logo.svg')
        shutil.copyfile(SITE / 'landing' / 'procurator-social.png', built / 'assets' / 'procurator-social.png')
        # PROCURATOR-X's own mark (the octagons with a terminal prompt), its favicon and its sharing image: used by its pages and
        # by its section of the landing page.
        shutil.copyfile(self.src / 'docs/images/procurator-x-logo-dark.svg', built / 'assets' / 'procurator-x-logo.svg')
        shutil.copyfile(SITE / 'content/assets/favicon-x.svg', built / 'assets' / 'favicon-x.svg')
        shutil.copyfile(SITE / 'landing' / 'x' / 'procurator-x-social.png', built / 'assets' / 'procurator-x-social.png')
        for c in clips:
            for f in filter(None, (c['file'], c.get('poster'))):
                shutil.copyfile(SITE / 'landing' / f, built / 'assets' / f)
        for f in ('dashboard-desktop.webp', 'dashboard-phone.webp'):   # the real-dashboard section's screenshots (demo data)
            shutil.copyfile(SITE / 'landing' / f, built / 'assets' / f)

    def home(self):
        """landing/home.json: the product's public home, {"url": "https://procurator.primaris-research.org/", "live": false}.
        The home is a GitHub Pages site of its own (repository procurator-site) that builds this landing page with
        --landing-only. While "live" is false the landing page also stays the root of this site. Set "live": true only once
        the home answers over HTTPS: this site's root then forwards there, keeping #anchors."""
        try:
            h = json.loads((SITE / 'landing' / 'home.json').read_text())
        except OSError:
            return SITE_URL, False
        except ValueError as e:
            raise SystemExit('landing/home.json: %s' % e)
        url = str(h.get('url') or '').strip()
        if not re.fullmatch(r'https://[a-z0-9.-]+\.[a-z]{2,}/', url) or url == SITE_URL:
            raise SystemExit('landing/home.json: "url" must be an https:// host address ending in / (not this site)')
        if not isinstance(h.get('live', False), bool):
            raise SystemExit('landing/home.json: "live" must be true or false')
        return url, bool(h.get('live'))

    def run_landing(self, out, denylist):
        """--landing-only: the landing page alone, for the home's own host (landing/home.json). Its links into the
        documentation point here (SITE_URL); its fonts, logo, clips and screenshots are its own copies, so nothing loads
        from another host. A 404 page forwards any other path to the same page here."""
        home, _ = self.home()
        if home == SITE_URL:
            raise SystemExit('--landing-only needs landing/home.json')
        built = self.work / 'home'
        if self.work.exists():
            shutil.rmtree(self.work)
        (built / 'assets').mkdir(parents=True)
        shutil.copytree(self.src / 'docs/assets/fonts', built / 'assets/fonts')
        shutil.copyfile(SITE / 'content/assets/favicon.svg', built / 'assets/favicon.svg')
        self.landing(built, home=home)
        self.analytics(built)
        (built / '404.html').write_text(HOME_404.format(docs=SITE_URL, home=home))
        (built / 'robots.txt').write_text('User-agent: *\nAllow: /\n')
        (built / '.nojekyll').write_text('')
        self.check_output(built, denylist)
        for page in ('index.html',) + LANDING_PAGES:
            left = re.findall(r'href="(?!#|(?:\.\./)*assets/|https?:|mailto:)[^"]*"', (built / page).read_text())
            if left:
                raise SystemExit('landing-only: relative links left in %s: %s' % (page, sorted(set(left))[:10]))
        out = Path(out).resolve()
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(built, out)
        print('Built the home %s for release %s -> %s' % (home, self.release, out))

    def clips(self):
        """landing/clips.json: the recorded runs shown under "Watch real runs", in order. Each names its video and poster
        (files in landing/), a title and a caption that says when it was recorded and what was blurred or sped up.
        "featured": true shows a clip across the full width above the others."""
        f = SITE / 'landing' / 'clips.json'
        if not f.exists():
            return []
        try:
            clips = json.loads(f.read_text())
        except ValueError as e:
            raise SystemExit('landing/clips.json: %s' % e)
        for c in clips:
            for k in ('id', 'file', 'title', 'caption'):
                if not str(c.get(k) or '').strip():
                    raise SystemExit('landing/clips.json: every clip needs "%s"' % k)
            for k in ('file', 'poster'):
                v = c.get(k)
                if v and (not re.fullmatch(r'[a-z0-9][a-z0-9-]*\.(mp4|jpg|webp)', v) or not (SITE / 'landing' / v).exists()):
                    raise SystemExit('landing/clips.json: %s %r must be a file in landing/ (lower case, digits, -)' % (k, v))
        return clips

    def analytics_id(self):
        """landing/analytics.json: the Google Analytics 4 measurement ID ({"ga4": "G-..."}). Empty: no tag anywhere."""
        try:
            ga = (json.loads((SITE / 'landing' / 'analytics.json').read_text()).get('ga4') or '').strip()
        except (OSError, ValueError):
            ga = ''
        if ga and not re.fullmatch(r'G-[A-Z0-9]{4,20}', ga):
            raise SystemExit('landing/analytics.json: "ga4" must be a GA4 measurement ID such as G-ABC123XYZ')
        return ga

    def analytics(self, built):
        """Adds the Google Analytics tag to every page (the landing page and the guide). The only script this site loads
        from another host; check_output allows exactly this one address and nothing else."""
        ga = self.analytics_id()
        if not ga:
            return
        tag = GA_TAG.replace('@GA4@', ga)
        for f in built.rglob('*.html'):
            t = f.read_text()
            if '</head>' in t and 'googletagmanager.com' not in t:
                f.write_text(t.replace('</head>', tag + '</head>', 1))

    def unlink_repository(self, built):
        """While the repository is private, a link into it is a dead end for a visitor: keep the words, drop the link."""
        org = re.escape(REPO_URL.rsplit('/', 1)[0])
        rx = re.compile(r'<a\b[^>]*\bhref="%s[^"]*"[^>]*>(.*?)</a>' % org, re.S)
        for f in built.rglob('*.html'):
            t = f.read_text()
            n = rx.sub(lambda m: '<span class="pc-src">%s</span>' % m.group(1), t)
            if n != t:
                f.write_text(n)

    def check_output(self, built, denylist):
        bad = []
        pats = []
        if denylist:
            for line in Path(denylist).read_text().splitlines():
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                pats.append(re.compile(line[1:-1], re.I) if len(line) > 2 and line.startswith('/') and line.endswith('/') else re.compile(re.escape(line), re.I))
        email = re.compile(r'\b[A-Za-z0-9._%+-]+@(?![\w.-]*example\.(?:com|org)\b)(?!icloud\.example\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
        ipv4 = re.compile(r'\b(?!(?:203\.0\.113|198\.51\.100|192\.0\.2|127\.0\.0|10\.|0\.0\.0))\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b')
        phone = re.compile(r'(?<![\w.-])\+?1?[ (]*\d{3}[) .-]+\d{3}[ .-]\d{4}\b')
        loads = re.compile(r'''<(?:script|img|iframe|source|video|audio)\b[^>]*\bsrc=["']https?://|<link\b(?=[^>]*\brel=["'](?:stylesheet|preload|modulepreload|icon|prefetch|preconnect|dns-prefetch))[^>]*\bhref=["']https?://|url\(["']?https?://''', re.I)
        # The site's own public address is a decided public name; it is taken out before the denylist scan (which, in the
        # owner's copy, forbids the owner's apex domain) so that only other uses of that domain are caught.
        own_host = re.sub(r'^https?://([^/]+)/.*$', r'\1', SITE_URL)
        # The one exception to "nothing loads from another host": the Google Analytics loader, exactly as analytics() adds it.
        ga = self.analytics_id()
        ga_loader = ('<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>' % ga) if ga else ''
        for f in built.rglob('*'):
            if not f.is_file() or f.suffix not in ('.html', '.js', '.json', '.xml', '.txt', '.css', '.svg'):
                continue
            t = f.read_text(errors='ignore').replace(own_host, 'SITE-HOST')
            name = str(f.relative_to(built))
            for i, rx in enumerate(pats):
                if rx.search(t):
                    bad.append('%s: denylist line %d' % (name, i + 1))
            if f.suffix == '.html':
                plain = re.sub(r'<[^>]+>', ' ', t)
                for rx, what in ((email, 'an e-mail address'), (ipv4, 'an IP address'), (phone, 'a phone number')):
                    for m in rx.finditer(plain):
                        if not re.search(r'(^|\D)555(\D|$)', m.group(0)):
                            bad.append('%s: %s (%s)' % (name, what, m.group(0)))
                for m in loads.finditer(t.replace(ga_loader, '') if ga_loader else t):
                    bad.append('%s: loads from another host: %s' % (name, m.group(0)[:120]))
        if bad:
            raise SystemExit('Output check failed (nothing was copied):\n  ' + '\n  '.join(sorted(set(bad))[:80]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--src', default=str(SITE.parent.parent), help='an exported release tree (default: this repository)')
    ap.add_argument('--out', default=str(SITE / 'build'))
    ap.add_argument('--preview', action='store_true', help='file URLs (no server rewrites) and the preview banner')
    ap.add_argument('--denylist', help='private denylist (one literal or /regex/ per line); never committed')
    ap.add_argument('--source', choices=('public', 'private'), default='public',
                    help='private: the repository is not public yet; no links into it, and the landing page and banner say so')
    ap.add_argument('--landing-only', action='store_true',
                    help="only the landing page, for the product's own host (landing/home.json); no zensical needed")
    a = ap.parse_args()
    b = Build(a.src, a.preview, a.source)
    if a.landing_only:
        b.run_landing(a.out, a.denylist)
    else:
        b.run(a.out, a.denylist)


if __name__ == '__main__':
    main()

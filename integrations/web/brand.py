"""The PROCURATOR brand on the box's own pages (web 0.56.2, Dec 4 2026: the aesthetic release).

The dashboard, the setup wizard, the sign-in pages and the smaller private pages wear the landing page's brand: the colour
mark on an ink bar, ink and paper, the key blue and the signal amber, Montserrat for text and Geist Mono for labels and
figures. Everything is served by the box itself from integrations/web/assets (the fonts with their OFL licences, the mark,
the favicon): no CDN, no outside font host. Pages that cannot reach the files still render, in the system font.

    asset(name)        (bytes, content type) for a file in ASSETS, or None: a fixed list, never a path from the request
    css(base)          @font-face rules and the colour tokens, light and dark, for any page (base: the dashboard root)
    head(base)         the favicon link
    mark(base, size)   the colour mark as an <img> (it is drawn for the ink bar, so it always sits on ink)
    look(body, cookies) the page in the colours this device chose (dark unless Settings > Appearance says otherwise)
"""
import re
import secrets
from pathlib import Path

HERE = Path(__file__).resolve().parent / 'assets'

# The files the box serves at <dashboard root>/assets/<name>. A name not in this list is a 404.
ASSETS = {
    'procurator-mark.svg': 'image/svg+xml',
    'favicon.svg': 'image/svg+xml',
    'fonts/montserrat-latin-400-normal.woff2': 'font/woff2',
    'fonts/montserrat-latin-500-normal.woff2': 'font/woff2',
    'fonts/montserrat-latin-600-normal.woff2': 'font/woff2',
    'fonts/montserrat-latin-700-normal.woff2': 'font/woff2',
    'fonts/geist-mono-latin-400-normal.woff2': 'font/woff2',
    'fonts/geist-mono-latin-500-normal.woff2': 'font/woff2',
    'fonts/OFL-Montserrat.txt': 'text/plain; charset=utf-8',
    'fonts/OFL-GeistMono.txt': 'text/plain; charset=utf-8',
}

# The palette, named as on the landing page.
INK, SLATE, PANEL, EDGE, EDGE2, MIST, DIM, PAPER = '#0A0C12', '#10131C', '#141824', '#1F2534', '#2B3245', '#9AA3B5', '#7C869B', '#EDEFF3'
KEY, SIGNAL = '#3BB8EE', '#F1A429'

SANS = '"Montserrat","Helvetica Neue",Arial,system-ui,sans-serif'
MONO = '"Geist Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace'


def asset(name):
    ctype = ASSETS.get(name)
    if not ctype:
        return None
    try:
        return (HERE / name).read_bytes(), ctype
    except OSError:
        return None


def fonts(base):
    faces = [('Montserrat', w, 'montserrat-latin-%d-normal' % w) for w in (400, 500, 600, 700)] + [('Geist Mono', w, 'geist-mono-latin-%d-normal' % w) for w in (400, 500)]
    return ''.join('@font-face{font-family:"%s";font-style:normal;font-weight:%d;font-display:swap;src:url("%s/assets/fonts/%s.woff2") format("woff2")}' % (f, w, base, n)
                   for f, w, n in faces)


# Chart series (--s1..--s6): categorical, in this fixed order, checked with a colour-vision validator against the card colour of
# each scheme (lightness band, chroma, adjacent-pair separation for colour-blind readers, contrast). Slots 1 and 2 are the mark's blue
# and amber. Status colours (ok, warn, bad) are separate and never used for a series.
# Colour tokens. Dark is the landing page itself, and it is how the box looks (0.58.9). Light (paper ground, white cards, ink text,
# the mark's light-ground blue and amber) is the owner's choice for a device: Settings > Appearance keeps it in a cookie on that
# device, and look() puts it into the page on its way out. The ink bar (--bar*) is the same in both, because the colour mark is
# drawn for ink.
SHARED = (
    '--btn-bg:#F1A429;--btn-fg:#0A0C12;--btn-hover:#F5B44A;'
    '--bar:#0A0C12;--bar-fg:#EDEFF3;--bar-muted:#9AA3B5;--bar-line:#1A1F2C;--bar-on:#1A1F2C;'
    '--sans:' + SANS + ';--mono:' + MONO + ';')
LIGHT = (
    '--bg:#F5F6F9;--fg:#0A0C12;--muted:#4A5266;--label:#5A6378;--card:#FFFFFF;--line:#E4E7EE;--line2:#D5D9E2;--chip:#EEF0F4;--field:#FFFFFF;'
    '--accent:#12699A;--key:#1E8FC6;--signal:#9A5F00;--focus:#12699A;--dots:#DDE1EA;'
    '--ok-bg:#E3F3FB;--ok-fg:#0E5A80;--warn-bg:#FDF1DC;--warn-fg:#7A4D05;--bad-bg:#FDE3E1;--bad-fg:#8C1D16;--run-fg:#12699A;--side:#FFFFFF;'
    '--s1:#1E8FC6;--s2:#C47A00;--s3:#0E9F7E;--s4:#6A4CE2;--s5:#E0457B;--s6:#2B5FD9;')
DARK = (
    '--bg:#0A0C12;--fg:#EDEFF3;--muted:#C5CBD8;--label:#8B95A9;--card:#141824;--line:#1F2534;--line2:#2B3245;--chip:#1A1F2C;--field:#0A0C12;'
    '--accent:#3BB8EE;--key:#3BB8EE;--signal:#F1A429;--focus:#F1A429;--dots:#1B2030;'
    '--ok-bg:#0D2E40;--ok-fg:#6FCDF4;--warn-bg:#2A2010;--warn-fg:#F1A429;--bad-bg:#3B1414;--bad-fg:#FF9C9C;--run-fg:#3BB8EE;--side:#10131C;'
    '--s1:#239CD3;--s2:#D18A12;--s3:#1BA584;--s4:#8B78EA;--s5:#DD5A8A;--s6:#5F82F0;')
LOOKS = {'dark': ':root{color-scheme:dark;' + SHARED + DARK + '}',
         'light': ':root{color-scheme:light;' + SHARED + LIGHT + '}',
         'auto': ':root{color-scheme:light dark;' + SHARED + LIGHT + '}@media (prefers-color-scheme:dark){:root{' + DARK + '}}'}
TOKENS = LOOKS['dark']
LOOK_COOKIE = 'pc_look'


def look_of(cookies):
    """The look this device chose, from its Cookie header: 'dark' (also when nothing, or anything unknown, is there), 'light' or 'auto'."""
    m = re.search(r'(?:^|;\s*)%s=(light|auto)(?:;|$)' % LOOK_COOKIE, str(cookies or ''))
    return m.group(1) if m else 'dark'


def look(body, cookies):
    """A page with this device's colours. Only the token block changes; nothing from the cookie is ever written into the page."""
    mode = look_of(cookies)
    return body if mode == 'dark' or not isinstance(body, str) else body.replace(TOKENS, LOOKS[mode])


def css(base):
    return fonts(base) + TOKENS


def head(base):
    return '<link rel="icon" type="image/svg+xml" href="%s/assets/favicon.svg">' % base


def mark(base, size=30):
    return '<img class="mark" src="%s/assets/procurator-mark.svg" alt="" width="%d" height="%d">' % (base, size, size)


# The plain pages carry this in their style element; the dashboard's send() swaps in a fresh nonce for each response.
PLAIN_NONCE = '__PC_PLAIN_NONCE__'


# A plain branded page, in the manner of the landing page's opening: the ink bar with the mark, a dotted ground, then one card with
# a small amber label over its heading. For the sign-in, expired-link and message pages, which have no navigation. The style
# element needs the page's nonce.
DOTS = 'background-color:var(--bg);background-image:radial-gradient(var(--dots) 1px,transparent 1px);background-size:28px 28px'
PLAIN_CSS = (
    '*{box-sizing:border-box}body{margin:0;color:var(--fg);font:16px/1.55 var(--sans);-webkit-font-smoothing:antialiased;min-height:100vh;' + DOTS + '}'
    '.pc-bar{background:var(--bar);border-bottom:1px solid var(--bar-line);color:var(--bar-fg)}'
    '.pc-bar .w{max-width:1200px;margin:0 auto;padding:0 32px;min-height:72px;display:flex;align-items:center;gap:12px}'
    '.pc-bar b{font-weight:600;font-size:16px;letter-spacing:.1em}'
    '.pc-main{max-width:560px;margin:0 auto;padding:clamp(28px,9vh,96px) 20px 60px}'
    '.pc-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:32px}'
    '.pc-card h1{margin:0 0 12px;font-size:30px;line-height:1.12;letter-spacing:-.03em;font-weight:600}.pc-card p{margin:12px 0}.pc-card>:last-child{margin-bottom:0}'
    '.pc-main .pc-kicker{font:500 12px/1 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--signal);margin:0 0 14px}'
    '.pc-card .pc-msg{font-size:19px;line-height:1.45;margin-top:0}'
    '.pc-card button,.pc-card .btn{display:inline-flex;align-items:center;font:600 16px var(--sans);height:48px;padding:0 22px;border:0;border-radius:10px;background:var(--btn-bg);color:var(--btn-fg);cursor:pointer;text-decoration:none}'
    '.pc-card button:hover,.pc-card .btn:hover{background:var(--btn-hover);color:var(--btn-fg)}.pc-sub{color:var(--muted);font-size:14px}'
    'a{color:var(--accent)}a:hover{color:var(--signal)}:focus-visible{outline:2px solid var(--focus);outline-offset:3px;border-radius:4px}'
    '@media(max-width:560px){.pc-bar .w{padding:0 20px;min-height:64px}.pc-card{padding:24px 20px}.pc-card h1{font-size:26px}}'
)


def plain_page(base, title, inner, nonce, label=''):
    """A whole HTML page in the brand. inner is HTML (already escaped by the caller)."""
    import html as _h
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex"><title>%s</title>%s<style nonce="%s">%s%s</style></head><body>'
            '<header class="pc-bar"><div class="w">%s<b>PROCURATOR</b></div></header><main class="pc-main"><div class="pc-card">%s%s</div></main></body></html>') % (
        _h.escape(title), head(base), nonce, css(base), PLAIN_CSS, mark(base, 36), ('<p class="pc-kicker">%s</p>' % _h.escape(label)) if label else '', inner)


def seal(body):
    """(page, nonce) for a server that has no nonce of its own: a plain page gets a fresh one for its style element. Any other
    body comes back as it is, with None."""
    if not isinstance(body, str) or PLAIN_NONCE not in body:
        return body, None
    nonce = secrets.token_urlsafe(16)
    return body.replace(PLAIN_NONCE, nonce), nonce

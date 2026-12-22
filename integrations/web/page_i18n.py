"""The box's web pages in the owner's language (0.58.8): the dashboard, the passkey pages, the sign-in and message pages, and an
add-on's pages, translated on the way out by one function (dashboard.Handler.send calls page() and answer()).

The pages are written in English all over the code. The catalogue, i18n/pages_es.json (an add-on brings its own beside it,
pages_es.<id>.json), lists our own words:

    text      a piece of text between two tags, or a title/placeholder/aria-label/confirm question, exactly as written
    patterns  the same with {placeholders} where data goes ("added {when}"); {n} and {m} hold a number and nothing else, so a
              short pattern such as "{n} days" never reads the end of somebody's own sentence
    html      a run of our HTML, for a sentence with <b>, <code> or a link inside it (replaced first, the longest first)
    js        a string in a page's script, exactly as written between its quotes

Anything the catalogue does not know stays as it is. So:
  * data is not translated unless it is, letter for letter, one of our own phrases; what is inside <code>, <pre>, <textarea>,
    <style> and the data-* attributes that carry a request (data-post, data-body) is never read at all;
  * nothing a page sends changes: no path, id, field name, value or code is in the catalogue;
  * a page in English is byte for byte what the code built.
Standard library only."""
import functools
import html as _html
import json
import re
from pathlib import Path

import i18n

HERE = Path(__file__).resolve().parent
ATTRS = ('placeholder', 'aria-label', 'title', 'alt', 'data-confirm')
TOKEN = re.compile(r'<!--.*?-->|<(script|style|pre|code|textarea)\b[^>]*>.*?</\1>|<[^>]*>|[^<]+', re.S | re.I)
ATTR = re.compile(r'(\s(?:%s)=)("([^"]*)"|\'([^\']*)\')' % '|'.join(ATTRS))
PLACE = re.compile(r'\{(\w+)\}')
WORD = re.compile(r'[A-Za-z]{2}')
LONGEST = 900
DATE = re.compile(r'(?:(Mon|Tue|Wed|Thu|Fri|Sat|Sun) )?(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2})(, \d{4})?((?:, \d{1,2}:\d\d [AP]M)?)')
DAYS = dict(zip('Mon Tue Wed Thu Fri Sat Sun'.split(), 'lun mar mié jue vie sáb dom'.split()))
MONTHS = dict(zip('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(), 'ene feb mar abr may jun jul ago sep oct nov dic'.split()))


def date_es(s):
    """A date the dashboard wrote ("Mon Dec 21, 7:05 PM") as "lun 21 dic, 7:05 PM"; anything else: None."""
    m = DATE.fullmatch(s)
    if not m:
        return None
    return ((DAYS[m.group(1)] + ' ') if m.group(1) else '') + m.group(3) + ' ' + MONTHS[m.group(2)] + (m.group(4) or '').replace(', ', ' ') + (m.group(5) or '')


class Pages:
    def __init__(self, datas):
        self.text, self.js, self.html, pats = {}, {}, [], []
        for d in datas:
            self.text.update({self.key(k): v for k, v in (d.get('text') or {}).items()})
            self.js.update(d.get('js') or {})
            self.html += [tuple(p) for p in d.get('html') or []]
            pats += [tuple(p) for p in d.get('patterns') or []]
        self.html.sort(key=lambda p: -len(p[0]))
        self.patterns = []
        for en, es in sorted(pats, key=lambda p: -len(PLACE.sub('', p[0]))):
            out, last = [], 0
            for m in PLACE.finditer(en):
                out += [re.escape(en[last:m.start()]), '(?P<%s>%s)' % (m.group(1), r'[\d.,]+' if m.group(1) in ('n', 'm') else '.+?')]
                last = m.end()
            self.patterns.append((re.compile(''.join(out) + re.escape(en[last:]), re.S), es))
        self.phrase = functools.lru_cache(maxsize=8192)(self._phrase)
        self.script = functools.lru_cache(maxsize=64)(self._script)

    @staticmethod
    def key(s):
        return ' '.join(str(s).split())

    def _phrase(self, k):
        """One phrase of ours (plain text, spaces settled) in Spanish, or None."""
        hit = self.text.get(k)
        if hit is not None:
            return hit
        if len(k) > LONGEST:                  # a log, a document: data, and too long to try every pattern on
            return None
        for rx, es in self.patterns:
            m = rx.fullmatch(k)
            if m:
                return PLACE.sub(lambda g: self.inner(m.group(g.group(1))), es)
        return date_es(k)

    def inner(self, x):
        """What a {placeholder} held: data, as it is, unless it is one of our own phrases ("last used {when}" with
        "never") or a date the dashboard wrote."""
        return self.text.get(self.key(x)) or date_es(x) or x

    def words(self, raw):
        """Plain text or a sentence of it, escaped as it was found."""
        if not WORD.search(raw):
            return raw
        plain = _html.unescape(raw)
        got = self.phrase(self.key(plain))
        if got is None:
            return raw
        lead, tail = raw[:len(raw) - len(raw.lstrip())], raw[len(raw.rstrip()):]
        return lead + _html.escape(got, quote=False) + tail

    def tag(self, t):
        def one(m):
            v = m.group(3) if m.group(3) is not None else m.group(4)
            got = self.phrase(self.key(_html.unescape(v))) if v else None
            return m.group(0) if got is None else m.group(1) + '"' + _html.escape(got, quote=True) + '"'
        return ATTR.sub(one, t) if '=' in t else t

    def _script(self, s):
        for en, es in self.js.items():
            for q in ("'", '"', '`'):
                if q + en + q in s:
                    s = s.replace(q + en + q, q + es.replace('\\' + q, q).replace(q, '\\' + q) + q)
        return s

    def page(self, body):
        for en, es in self.html:
            if en in body:
                body = body.replace(en, es)
        out = []
        for m in TOKEN.finditer(body):
            t = m.group(0)
            if not t.startswith('<'):
                w = self.words(t)
                # an <option> with no value sends its own words: keep sending the English ones
                if w != t and out and re.match(r'<option\b', out[-1], re.I) and not re.search(r'\svalue\s*=', out[-1], re.I):
                    out[-1] = out[-1][:-1] + ' value="%s">' % _html.escape(_html.unescape(t).strip(), quote=True)
                out.append(w)
            elif m.group(1) and m.group(1).lower() == 'script':
                i, j = t.index('>') + 1, t.rindex('</')
                out.append(t[:i] + self.script(t[i:j]) + t[j:])
            elif t.lower().startswith('<html'):
                out.append(t.replace('lang="en"', 'lang="es"'))
            elif m.group(1) and m.group(1).lower() != 'textarea' or t.startswith('<!'):
                out.append(t)
            else:
                out.append(self.tag(t))
        return ''.join(out)


_pages = {}


def pages(lang):
    """The catalogue for a language, or None. An add-on's file is read with the core's; both are read once per process."""
    if lang not in _pages:
        datas = []
        for f in sorted((HERE / 'i18n').glob('pages_%s*.json' % lang)):
            try:
                datas.append(json.loads(f.read_text(encoding='utf8')))
            except (OSError, ValueError):
                print('[language] %s could not be read' % f.name, flush=True)
        _pages[lang] = Pages(datas) if datas else None
    return _pages[lang]


def page(body, lang=None):
    """A whole HTML page (or a fragment of one) in the owner's language."""
    lang = lang or i18n.language()
    p = pages(lang) if lang != 'en' and isinstance(body, str) else None
    if p is None:
        return body
    try:
        return p.page(body)
    except Exception as e:                    # a page in English is better than no page
        print('[language] page left in English: %s' % str(e)[:120], flush=True)
        return body


def say(text, lang=None):
    """One message a page shows (an answer's 'error' or 'message'): the pages' catalogue, then the messages' (i18n/es.json)."""
    lang = lang or i18n.language()
    if lang == 'en' or not isinstance(text, str) or not text:
        return text
    p = pages(lang)
    got = p.phrase(p.key(text)) if p else None
    return got if got is not None else i18n.strip_keep(i18n.tr(text, lang))


def answer(body, lang=None):
    """A JSON answer to a page: only the words it shows ('error', 'message') and the HTML it puts in place ('…_html')."""
    lang = lang or i18n.language()
    if lang == 'en' or not isinstance(body, str) or not body.startswith('{'):
        return body
    try:
        d = json.loads(body)
    except ValueError:
        return body
    changed, en = False, ''
    for k, v in list(d.items()):
        if not isinstance(v, str) or not v:
            continue
        got = say(v, lang) if k in ('error', 'message') else page(v, lang) if k.endswith('_html') else v
        if got != v:
            d[k], changed = got, True
            if k == 'error':
                en = v
    if en:
        d['error_en'] = en                    # a page's script decides by the English words (dashboard_passkeys.JS post())
    return json.dumps(d) if changed else body

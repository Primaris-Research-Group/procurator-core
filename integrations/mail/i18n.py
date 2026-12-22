"""The owner's language (0.58.7, Dec 21 2026): what PROCURATOR itself writes to the owner, in English or Spanish.

One setting per PROCURATOR. The web broker keeps it (owner_settings 'language') and mirrors it to a one-word file every part
can read: the brokers on the server and the three plugins in the gateway's container (/run/procurator-web is mounted there).
Setup's choice in config/owner.json is the starting value.

    language()        'en' or 'es'
    out(text)         text as the owner should see it: translated when the language is Spanish; always without keep marks
    keep(text)        marks text that must reach the owner exactly as it is (an email's body, a page's own words)
    T(text, **kw)     one sentence of ours, translated, then filled in: T('Stopped: {what}.', what=title)

How a message is translated. Cards and replies are built in English all over the code, from fixed sentences with the owner's
data put in. The catalogue (i18n/es.json) lists those sentences, with {placeholders} where data goes. out() reads a message
line by line: a whole line the catalogue knows, a "HEAD — id" line, a "Label: value" line whose label it knows (the value is
left alone), or a line of sentences it knows. Anything else is left exactly as it is, in English. So:
  * data is never translated: it is either inside a {placeholder}, after a known label, or on a line of its own that the
    catalogue does not know;
  * command lines (/mailsend ID CODE), codes, addresses and amounts are never changed;
  * what an approval covers is the same in both languages: approvals bind the content's hash, never the card's wording.
The same file is installed with the web broker and the mail broker, and i18n.mjs is the same logic for the plugins
(test_i18n.py keeps the copies and the two implementations equal). Standard library only.
"""
import json
import os
import re
from pathlib import Path

LANGS = {'en': 'English', 'es': 'Español'}
DEFAULT = 'en'
LANG_FILE = Path(os.environ.get('PROCURATOR_LANG_FILE', '/run/procurator-web/language'))
OWNER_FILE = Path(os.environ.get('PROCURATOR_OWNER_FILE', '/opt/procurator/config/owner.json'))
HERE = Path(__file__).resolve().parent
KEEP_OPEN, KEEP_CLOSE = '\ue000', '\ue001'
_KEEP = re.compile('\ue000(.*?)\ue001', re.S)

_cache = {'at': None, 'lang': None}


def normalize(code):
    """'es', 'ES', 'es-MX', 'español', 'spanish' -> 'es'; anything unknown -> None."""
    c = str(code or '').strip().lower()
    if c in ('es', 'esp', 'spa', 'espanol', 'español', 'spanish', 'castellano') or c.startswith('es-') or c.startswith('es_'):
        return 'es'
    if c in ('en', 'eng', 'english', 'ingles', 'inglés') or c.startswith('en-') or c.startswith('en_'):
        return 'en'
    return None


def language():
    """The owner's language now. Read from the one-word file (checked by its change time), then owner.json, then English."""
    try:
        st = LANG_FILE.stat()
        key = (st.st_mtime_ns, st.st_size)
        if _cache['at'] != key:
            _cache['at'], _cache['lang'] = key, normalize(LANG_FILE.read_text()[:16])
        if _cache['lang']:
            return _cache['lang']
    except OSError:
        pass
    return owner_language()


def installer_language():
    """0.58.8: what somebody chose while installing (bin/install.sh writes PROCURATOR_LANGUAGE to instance.env, which the web
    broker's unit reads). None when nobody chose: then the setup page may follow the browser."""
    return normalize(os.environ.get('PROCURATOR_LANGUAGE'))


def owner_language():
    try:
        lang = normalize(json.loads(OWNER_FILE.read_text()).get('language'))
    except (OSError, ValueError, AttributeError):
        lang = None
    return lang or installer_language() or DEFAULT


def write_language(code, path=None):
    """The broker's side: mirror the setting to the file the other parts read (group-readable, like the broker's sockets)."""
    lang = normalize(code)
    if not lang:
        raise ValueError('Language is en (English) or es (Español).')
    p = Path(path or LANG_FILE)
    tmp = p.with_name('.language.tmp')
    tmp.write_text(lang + '\n')
    os.chmod(tmp, 0o640)
    try:
        os.chown(tmp, 0, 1000)
    except (OSError, PermissionError):
        pass
    os.replace(tmp, p)
    _cache['at'] = None
    return lang


def keep(text, lang=None):
    """Text that is the owner's or a website's own: shown exactly, never translated. In English nothing is ever translated,
    so the text comes back as it is, with no mark (what the code built before 0.58.7, byte for byte)."""
    t = str(text if text is not None else '')
    return t if (lang or language()) == 'en' else KEEP_OPEN + t + KEEP_CLOSE


def strip_keep(text):
    return str(text).replace(KEEP_OPEN, '').replace(KEEP_CLOSE, '')


# ---------------------------------------------------------------------------------------------------------------------
class Catalogue:
    def __init__(self, data):
        self.lines = {self._key(k): v for k, v in (data.get('lines') or {}).items()}
        self.heads = dict(data.get('heads') or {})
        self.labels = dict(data.get('labels') or {})
        self.items = {self._key(k): v for k, v in (data.get('items') or {}).items()}
        pats = []
        for en, es in data.get('patterns') or []:
            rx, seps = self._compile(en)
            pats.append((rx, es, seps, len(self.PLACE.sub('', en))))
        pats.sort(key=lambda p: -p[3])          # the pattern with the most fixed text is tried first
        self.patterns = [(rx, es, seps) for rx, es, seps, _n in pats]

    @staticmethod
    def _key(s):
        return ' '.join(str(s).split())

    # {name} holds data. {name*; } holds a LIST of our own phrases joined by "; " (any separator after the star): each one is
    # looked up in the catalogue's "items" and the list is joined again; a phrase that is not there stays as it is.
    PLACE = re.compile(r'\{(\w+)(?:\*([^}]*))?\}')

    @classmethod
    def _compile(cls, en):
        out, last, seps = [], 0, {}
        for m in cls.PLACE.finditer(en):
            out.append(re.escape(en[last:m.start()]))
            out.append('(?P<%s>.+?)' % m.group(1))
            if m.group(2) is not None:
                seps[m.group(1)] = m.group(2)
            last = m.end()
        out.append(re.escape(en[last:]))
        return re.compile(''.join(out)), seps

    def sentence(self, s):
        """One sentence or line of ours in Spanish, or None when the catalogue does not know it."""
        k = self._key(s)
        if not k:
            return None
        hit = self.lines.get(k)
        if hit is not None:
            return hit
        for rx, es, seps in self.patterns:
            m = rx.fullmatch(k)
            if m:
                groups = m.groupdict()         # what a {placeholder} held is data: it goes into the Spanish sentence as it is
                for name, sep in seps.items():
                    groups[name] = sep.join(self.item(x) for x in groups[name].split(sep))
                try:
                    return self.PLACE.sub(lambda g: groups[g.group(1)], es)
                except KeyError:
                    return None
        return None

    def item(self, x):
        """One phrase of a list: from "items", else as a sentence of ours, else as it is."""
        hit = self.items.get(self._key(x))
        if hit is None:
            hit = self.sentence(x)
        return x if hit is None else hit

    HEAD = re.compile(r'^([A-Z][A-Z0-9 \-\'/&]{2,60}?)( — | - |: )(.*)$')
    LABEL = re.compile(r'^([^:\n]{1,48}):(\s+)(.*)$')
    LEAD = re.compile(r'^(\s*(?:[^A-Za-z0-9\s"\'(/\ue000]{1,4}\s+|\d{1,2}[.)]\s+)?)(.*)$', re.S)   # a bullet, an emoji or "1." in front
    SPLIT = re.compile(r'(?<=[.!?:])(\s+)')

    def line(self, raw):
        if not raw.strip() or KEEP_OPEN in raw:
            return raw
        whole = self.sentence(raw.strip())           # a line of ours that begins with its own mark ("✅ Copy approval line")
        if whole is not None:
            return raw[:len(raw) - len(raw.lstrip())] + whole + raw[len(raw.rstrip()):]
        lead, core = self.LEAD.match(raw).groups()
        tail = core[len(core.rstrip()):]
        core = core.rstrip()
        got = self.sentence(core)
        if got is not None:
            return lead + got + tail
        m = self.HEAD.match(core)
        if m and m.group(1) in self.heads:
            rest = self.sentence(m.group(3))
            return lead + self.heads[m.group(1)] + m.group(2) + (rest if rest is not None else m.group(3)) + tail
        if core in self.heads:
            return lead + self.heads[core] + tail
        m = self.LABEL.match(core)
        if m and m.group(1) in self.labels and not m.group(1).startswith('/'):
            return lead + self.labels[m.group(1)] + ':' + m.group(2) + m.group(3) + tail      # the value is data: never changed
        if core.endswith(':') and core[:-1] in self.labels:
            return lead + self.labels[core[:-1]] + ':' + tail
        parts = self.SPLIT.split(core)             # sentences (even places) and the spaces between them (odd places)
        if 1 < len(parts) <= 41:
            out, changed, i = [], False, 0
            while i < len(parts):
                if i % 2:
                    out.append(parts[i])
                    i += 1
                    continue
                for j in range(len(parts) - 1, i - 1, -2):     # the longest run of sentences the catalogue knows, first
                    got = self.sentence(''.join(parts[i:j + 1]))
                    if got is not None:
                        out.append(got)
                        changed, i = True, j + 1
                        break
                else:
                    out.append(parts[i])
                    i += 1
            if changed:
                return lead + ''.join(out) + tail
        return raw

    def text(self, text):
        return '\n'.join(self.line(x) for x in str(text).split('\n'))


_catalogues = {}


def catalogue(lang):
    if lang not in _catalogues:
        try:
            _catalogues[lang] = Catalogue(with_addons(json.loads((HERE / 'i18n' / (lang + '.json')).read_text(encoding='utf8')), lang))
        except (OSError, ValueError):
            _catalogues[lang] = None
    return _catalogues[lang]


def with_addons(data, lang):
    """0.58.8: an add-on's own words, i18n/es.<id>.json beside ours. Ours win; a file that cannot be read is left out."""
    for f in sorted((HERE / 'i18n').glob('%s.*.json' % lang)):
        try:
            more = json.loads(f.read_text(encoding='utf8'))
            for k in ('lines', 'heads', 'labels', 'items'):
                data[k] = {**(more.get(k) or {}), **(data.get(k) or {})}
            data['patterns'] = list(data.get('patterns') or []) + list(more.get('patterns') or [])
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return data


# The rest: a callable(original, translated) -> text that may put lines the catalogue left in English into Spanish
# (lang_rest.py; the web broker sets it). Never called for English, and never sees text marked keep().
REST = None


def _held(text):
    held = []

    def hold(m):
        held.append(m.group(1))
        return KEEP_OPEN + str(len(held) - 1) + KEEP_CLOSE
    return _KEEP.sub(hold, text), held


def _restore(text, held, marks=True):
    return re.sub('\ue000(\\d+)\ue001', lambda m: (KEEP_OPEN + held[int(m.group(1))] + KEEP_CLOSE) if marks else held[int(m.group(1))], text)


def tr(text, lang=None, rest=False):
    """text in the owner's language (keep marks left in). English, or no catalogue: unchanged."""
    lang = lang or language()
    if lang == 'en' or not isinstance(text, str) or not text:
        return text
    cat = catalogue(lang)
    if cat is None:
        return text
    marked, held = _held(text)
    done = cat.text(marked)
    if rest and REST is not None:
        try:
            more = REST(marked, done)
            if isinstance(more, str) and more.count('\n') == done.count('\n'):
                done = more
        except Exception:
            pass
    return _restore(done, held)


def out(text, lang=None, limit=4096):
    """What goes to the owner: translated for a Spanish owner, and never with a keep mark in it. A message Telegram would
    refuse for its length once translated (4096 UTF-16 units) goes as it was built, in English, rather than cut."""
    if not isinstance(text, str):
        return text
    done = strip_keep(tr(text, lang, rest=True))
    if limit and len(done.encode('utf-16-le')) // 2 > limit:
        plain = strip_keep(text)
        if len(plain.encode('utf-16-le')) // 2 <= limit:
            return plain
    return done


def T(text, lang=None, **values):
    """One sentence of ours with its data: translated first, filled in after, so the data is never read as a sentence."""
    lang = lang or language()
    s = text
    if lang != 'en':
        cat = catalogue(lang)
        got = cat.lines.get(Catalogue._key(text)) if cat else None
        if got is not None:
            s = got
    return s.format(**values) if values else s


def buttons(rows, lang=None):
    """Telegram inline keyboard rows with their texts translated (the copy_text, url and callback data are not touched)."""
    lang = lang or language()
    if lang == 'en' or not rows:
        return rows
    cat = catalogue(lang)
    if cat is None:
        return rows
    fixed = []
    for row in rows:
        new = []
        for b in row:
            if isinstance(b, dict) and isinstance(b.get('text'), str):
                t = cat.line(b['text'])
                new.append({**b, 'text': t})
            else:
                new.append(b)
        fixed.append(new)
    return fixed

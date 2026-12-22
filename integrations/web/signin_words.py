"""Sign-in pages in Spanish, the server's half (web 0.59.0 / worker 1.9.2, Dec 22 2026).

The computer that signs in (browser-worker/signin_words.cjs) and this module read ONE table, signin_words.json: Spanish phrases and
the English words the sign-in rules already use. The server holds copies of the computer's rules (signin_map.py), the rules of a
sign-in's second screen (signin_vault.py) and the buttons of the owner's sign-in page (site_logins.py); all were English only.

  es(text)       the text with the table's phrases in English; a text with none comes back as the same object.
  es(text, True) the words of a box: a few more phrases, and names written as one word.
  bi(pattern)    for a rule that ALLOWS or recognises: matches the text as written, or as es() reads it.
  strict(pattern) for a rule that REFUSES: also as the wider task rules read it (page_lang.gloss), so a Spanish word either list
                 knows is refused.

test_signin_words.py holds this reader and the computer's to the same answers (signin_words_cases.json). Standard library only.
"""
import json
import os
import re
import unicodedata
from functools import lru_cache

import page_lang as PL

RAW = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'signin_words.json'), encoding='utf-8'))
_FOLD = str.maketrans({a: b for b, group in {'a': 'áàäâã', 'e': 'éèëê', 'i': 'íìïî', 'o': 'óòöôõ', 'u': 'úùüû', 'n': 'ñ', 'c': 'ç'}.items() for a in group})


def _fold(t):
    return t.lower().translate(_FOLD)


def _expand(p):
    for _ in range(6):
        p, n = re.subn(r'\{([A-Z]+)\}', lambda m: RAW['macros'][m.group(1)], p)
        if not n:
            break
    return p.replace(' ', '[ \u00a0_\\-]+').replace('$', r'\Z')


def _table(rows):
    # the names say which phrase matched; the phrases themselves have no groups of their own
    return re.compile('(?:' + '|'.join('(?P<g%d>%s)' % (i, _expand(p)) for i, (p, _) in enumerate(rows)) + ')(?![a-z0-9])'), [en for _, en in rows]


_MAIN, _FIELD = _table(RAW['phrases']), _table(RAW['field_phrases'])
_WORD, _PROV = re.compile(r'[a-z0-9]+'), re.compile(RAW['macros']['PROV'] + r'\Z')


def _run(t, table):
    rx, out = table
    f = _fold(t)
    if len(f) != len(t):
        return None
    parts, last, pos, hits = [], 0, 0, 0
    while True:
        w = _WORD.search(f, pos)
        if not w:
            break
        m = rx.match(f, w.start())
        if not m or not m.group(0):
            pos = w.end()
            continue
        pos = m.end()
        # a match that ends inside a word is not possible (the look-ahead); the next word starts after it
        en = out[int(m.lastgroup[1:])]
        if '{PROV}' in en:
            p = _PROV.search(m.group(0))
            en = en.replace('{PROV}', p.group(0) if p else '')
        if en == m.group(0):
            continue
        parts += [t[last:m.start()], en]
        last, hits = m.end(), hits + 1
    return ''.join(parts) + t[last:] if hits else None


@lru_cache(maxsize=8192)
def _es(text, box):
    t = unicodedata.normalize('NFC', text).replace('\u00bf', '').replace('\u00a1', '')
    if box:
        t = re.sub(r'\s+', ' ', re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', t))
    r = _run(t, _FIELD) if box else None      # first: "número de documento" is one thing, not "number"
    m = _run(t if r is None else r, _MAIN)
    r = r if m is None else m
    if box:
        low = _fold(t)
        for part, en in RAW['field_inside']:
            if part in low and en not in (r or ''):
                r = (t if r is None else r) + ' ' + en
        r = r if r is None else r.lower()
    return r if r is None else r.strip()


def es(text, box=False):
    if not isinstance(text, str) or not text:
        return text
    r = _es(text, bool(box))
    return text if r is None else r


class Bi:
    """A rule's pattern, asked of the text as written and then of its readings. The first match wins, so English is as it was."""
    __slots__ = ('rx', 'wide', 'box')

    def __init__(self, rx, wide=False, box=False):
        self.rx, self.wide, self.box = rx, wide, box

    @property
    def pattern(self):
        return self.rx.pattern

    def _ask(self, how, s):
        m = getattr(self.rx, how)(s)
        if m or not isinstance(s, str) or not s:
            return m
        t = es(s, self.box)
        if t is not s:
            m = getattr(self.rx, how)(t)
        if not m and self.wide:
            g = PL.gloss(s)
            if g is not s and g != s:
                m = getattr(self.rx, how)(g)
        return m

    def search(self, s):
        return self._ask('search', s)

    def match(self, s):
        return self._ask('match', s)

    def fullmatch(self, s):
        return self._ask('fullmatch', s)


def bi(pattern, flags=re.I, box=False):
    return Bi(re.compile(pattern, flags), box=box)


def strict(pattern, flags=re.I, box=False):
    return Bi(re.compile(pattern, flags), wide=True, box=box)

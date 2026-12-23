"""0.59.2, bug 25: a sign-in code in an email's subject stayed readable in the chat every time emails were listed (seen on Dec 22, with a
code 90 minutes old). Lists of emails now show the subject without the code; the assistant says that a code came, and from whom. The code
itself comes only when the owner asks for it (show_codes on the same call, or opening the email).

Only codes that are clearly for signing in: an order, a booking, a postcode, a discount or a year keeps its number. The mail service and
the web service (Outlook) each have a copy of this file; test_code_mask_0592.py keeps them the same."""
import re

HIDDEN = '[code hidden]'
NOTE = ('Sign-in codes in subjects are hidden here. Tell the owner that a code arrived and from whom, never the code. Only when the owner asks for the '
        'code itself, make the same call with show_codes true, or open that email.')
DIGITS = r'(?:\d{3}[ -]\d{3}|\d{4}[ -]\d{4}|\d{4,8})(?!\d|[.,]\d|[ -]\d)'
MIXED = r'(?:[A-Z]{1,3}-\d{4,8}|(?=[A-Z]*\d)(?=\d*[A-Z])[A-Z0-9]{6,8})'
CODE = r'(?<![\w$€£#/.-])(?P<code>' + DIGITS + r'|' + MIXED + r')(?![\w%])'
NUMBER = r'(?<![\w$€£#/.-])(?P<code>' + DIGITS + r')(?![\w%])'
# words that are only used for signing in
SIGNIN = (r'(?:verification|security|sign[ -]?in|log[ -]?in|access|authentication|authori[sz]ation|one[ -]time|single[ -]use|temporary|two[ -]factor|2fa|2-step)\s+(?:\w+\s+)?(?:code|pin|passcode|password)'
          r'|passcode|otp|c[oó]digo\s+(?:\w+\s+)?(?:de|para)\s+(?:la\s+|el\s+|tu\s+|su\s+)?(?:verificaci[oó]n|verificar|seguridad|acceso|acceder|iniciar|inicio|ingreso|ingresar|entrar|autenticaci[oó]n|un\s+solo\s+uso|un\s+uso)'
          r'|c[oó]digo\s+(?:[uú]nico|temporal|otp)|(?:clave|contrase[nñ]a)\s+(?:temporal|din[aá]mica|de\s+(?:acceso|seguridad|un\s+solo\s+uso))')
OTHER = re.compile(r'\b(?:promo\w*|discount|coupon|gift|zip|postal|area|dress|building|booking|reservation|order|tracking|confirmation|error|qr|product|cup[oó]n|descuento|regalo|pedido|reserva|env[ií]o|rastreo|confirmaci[oó]n|producto|[aá]rea)\b', re.I)
RULES = [re.compile(p, re.I if ci else 0) for ci, p in (
    (True, r'(?<!\w)(?P<code>G-\d{6})(?!\d)'),                                                                       # Google's own form
    (True, NUMBER + r'\s+(?:is|es)\s+(?:your|tu|su|the|el)\b.{0,60}?\b(?:code|c[oó]digo|passcode|pin|otp|clave)\b'),     # 123456 is your X code
    (False, CODE + r'\s+(?:is|es)\s+(?:your|tu|su|the|el)\b.{0,60}?\b(?:code|c[oó]digo|passcode|PIN|OTP|clave)\b'),
    (True, r'(?:' + SIGNIN + r')\b(?P<mid>[^\d\n]{0,40}?)' + NUMBER),                                                   # verification code: 123456
    (False, r'(?:(?i:' + SIGNIN + r'))\b(?P<mid>\s*(?:(?i:is|es)\s*)?[:#–-]?\s*)' + CODE),
    (True, NUMBER + r'\s*(?:[-–—|:,)\]]\s*)*(?:is\s+|es\s+)?(?:your\s+|tu\s+|su\s+)?(?:\w+\s+)?(?:' + SIGNIN + r')\b'),  # 123456 - your security code
    (True, r'\b(?:your|tu|su)\s+(?P<what>(?:[\w.&\'-]+\s+){0,3})(?:code|pin|c[oó]digo)\b(?P<mid>(?:\s+(?:de|para|for)\s+[\w.&-]+){0,2}\s*(?:is|es)?\s*[:–-]?\s*)' + NUMBER),  # your Uber code is 1234
    (True, r'\b(?:use|enter|usa|usar?|utiliza|utilice|ingresa|ingrese|introduce|introduzca)\s+(?:the\s+code\s+|el\s+c[oó]digo\s+)?' + NUMBER + r'\s+(?:to|para)\s+(?:sign|log|verif|confirm|inici|acced|entrar|ingresar|continu)'),
)]
YEAR = re.compile(r'(?:19|20)\d\d$')


def mask(text):
    """(text without its sign-in codes, how many were hidden)."""
    if not isinstance(text, str) or not re.search(r'\d', text):
        return text, 0
    cuts = set()
    for rule in RULES:
        for m in rule.finditer(text):
            g = m.groupdict()
            if OTHER.search((g.get('what') or '') + ' ' + (g.get('mid') or '')):
                continue
            if re.search(r'\b(?:meeting|webinar|reuni[oó]n|zoom)\b[^\d]*$', text[:m.start('code')], re.I):
                continue                                                                                               # a meeting's number
            if YEAR.match(g['code']) and not re.search(r'(?:\bis|\bes|[:#–-])\s*$', g.get('mid') or ''):
                continue                                                                                               # "security code changes 2026"
            cuts.add(m.span('code'))
    out, at, n = '', 0, 0
    for a, b in sorted(cuts):
        if a < at:
            continue
        out, at, n = out + text[at:a] + HIDDEN, b, n + 1
    return out + text[at:], n


def mask_rows(rows, fields=('subject',)):
    """Hides the codes in a list of emails, in place. Returns what the answer adds."""
    hidden = 0
    for r in rows or []:
        if isinstance(r, dict):
            for f in fields:
                r[f], n = mask(r.get(f)) if f in r else (None, 0)
                if f in r and r[f] is None:
                    del r[f]
                hidden += n
    return {'codes_hidden': hidden, 'codes_note': NOTE} if hidden else {}

"""Which websites the browser may use: every one, unless the owner says otherwise (0.59.14).

Until 0.59.13 this file held a table of websites PROCURATOR did not browse or only read (LinkedIn, Facebook, Instagram, TikTok, Amazon,
eBay, Yelp, the airlines, Google search and others), taken from the site access map of Nov 5. The owner took it out on December 27:
"remove all website restrictions including Indeed, linked in etc". Several of those websites do not allow automation in their terms
and may restrict an account; that is the owner's to weigh, for his own accounts. What a website itself does stands: a human check, a
sign-in or a block is still shown to the owner and never worked around.

Modes (the owner's own rules, /sitepolicy SITE MODE):
  browser        normal rules (task approvals, final reviews, purchase approval): the default for every website
  read_only      public reading only: open pages and follow links; no typing, choosing, buttons or saved logins
  owner_final    the bot may fill the cart/checkout, but the final Buy/Place order is pressed by the owner
  never          no browser at all
Banks, brokerages and payment apps (FINANCE) are "never" until the owner opens one (/sitepolicy chase.com browser) or all of them
(/sitepolicy banks browser): money moved there does not come back. Until 0.59.13 he could not.
"""
import json
import re

FINANCE = ('chase.com', 'jpmorganchase.com', 'wellsfargo.com', 'bankofamerica.com', 'citi.com', 'citibank.com', 'schwab.com',
           'capitalone.com', 'usbank.com', 'pnc.com', 'truist.com', 'ally.com', 'discover.com', 'americanexpress.com', 'fidelity.com',
           'vanguard.com', 'etrade.com', 'morganstanley.com', 'robinhood.com', 'paypal.com', 'venmo.com', 'cash.app', 'zellepay.com',
           'sofi.com', 'navyfederal.org', 'synchrony.com', 'mysynchrony.com', 'chime.com', 'tdbank.com', 'regions.com', 'huntington.com',
           'citizensbank.com', 'key.com', 'mtb.com', 'santanderbank.com', 'td.com', 'usaa.com', 'penfed.org', 'coinbase.com',
           'kraken.com', 'binance.us', 'marcus.com', 'goldmansachs.com', 'barclaysus.com', 'bmo.com', 'firstcitizens.com')
BANKS = 'banks'          # the owner's word for all of FINANCE in one rule
FINANCE_WHY = ('Banks, brokerages and payment apps stay closed until the owner opens them (/sitepolicy SITE browser, or /sitepolicy banks browser for all): '
               'money moved there does not come back. Use statements in email, or ask them to check themselves.')
DEFAULTS = {}            # {domain: (mode, reason)}: none (0.59.14)
PATH_RULES = {}          # {domain: ((path prefix, mode, reason), ...)}: none (0.59.14; Google Flights and Maps needed them while google.com was closed)
MODES = ('never', 'read_only', 'owner_final', 'browser')
DOMAIN = re.compile(r'^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$')


def match(host, table):
    host = (host or '').lower().rstrip('.')
    best = None
    for d in table:
        if host == d or host.endswith('.' + d):
            if best is None or len(d) > len(best):
                best = d
    return best


def closed(overrides=None):
    """The banks and payment sites that are closed now (what a driver on a computer stops by itself)."""
    return [d for d in FINANCE if policy(d, overrides)['mode'] == 'never']


def policy(host, overrides=None, path=''):
    """Effective policy for a hostname (and, where a rule has one, the page path): {'domain','mode','reason','source'}. The owner's rule
    for a website first, then his rule for all banks, then what is built in."""
    overrides = overrides or {}
    o = match(host, [d for d in overrides if d != BANKS])
    if o:
        return {'domain': o, 'mode': overrides[o], 'reason': 'Set by the owner (/sitepolicy).', 'source': 'owner'}
    d = match(host, FINANCE)
    if d:
        if overrides.get(BANKS) in MODES:
            return {'domain': d, 'mode': overrides[BANKS], 'reason': 'Set by the owner for all banks and payment sites (/sitepolicy banks).', 'source': 'owner'}
        return {'domain': d, 'mode': 'never', 'reason': FINANCE_WHY, 'source': 'default'}
    pr = match(host, PATH_RULES)
    if pr and path:
        for prefix, mode, reason in PATH_RULES[pr]:
            if path.lower().startswith(prefix):
                return {'domain': pr + prefix.rstrip('/'), 'mode': mode, 'reason': reason, 'source': 'default'}
    d = match(host, DEFAULTS)
    if d:
        return {'domain': d, 'mode': DEFAULTS[d][0], 'reason': DEFAULTS[d][1], 'source': 'default'}
    return {'domain': host, 'mode': 'browser', 'reason': '', 'source': 'default'}


def set_override(overrides, domain, mode):
    domain = (domain or '').lower().strip().removeprefix('https://').removeprefix('http://').split('/')[0].removeprefix('www.')
    if domain != BANKS and not DOMAIN.match(domain):
        raise ValueError('Give a website like amazon.com, or "banks" for all banks and payment sites.')
    out = dict(overrides or {})
    if mode == 'default':
        out.pop(domain, None)
    elif mode in MODES:
        out[domain] = mode
    else:
        raise ValueError('Mode must be one of: browser, read_only, owner_final, never, default.')
    if len(out) > 200:
        raise ValueError('Too many site rules.')
    return domain, out


def describe(p):
    return {'never': 'not browsed', 'read_only': 'read only (no typing, buttons or sign-in)', 'owner_final': 'you press the final order button',
            'browser': 'normal rules'}[p['mode']]


def dumps(overrides):
    return json.dumps(overrides, sort_keys=True)


# ---------- 0.28.0 (plan v2 B7): what the Live view may show ----------
# show: the frame as captured (fields below still masked); mask: sensitive fields masked; hide: no image, a placeholder only.
VIEWS = ('show', 'mask', 'hide')
HEALTH_PORTAL_HINTS = ('mychart', 'patientportal', 'followmyhealth', 'myhealth', 'healthelife', 'patient-portal', 'mock-ehr')
SIGNIN_PATH = re.compile(r'(?i)/(?:log-?in|sign-?in|signon|auth(?:orize)?|sso|account/(?:login|signin)|oauth2?/authorize|session/new)\b')
# Selectors the runner passes to page.screenshot({mask}) on every page (any view but hide).
MASK_SELECTORS = ('input[type=password]', 'input[autocomplete=current-password]', 'input[autocomplete=new-password]',
                  'input[autocomplete^=cc-]', 'input[autocomplete=one-time-code]', 'input[name*=card i]', 'input[name*=cvv i]',
                  'input[name*=cvc i]', 'input[name*=otp i]', 'input[name*=ssn i]')


def view(host, path='', health_hosts=(), overrides=None):
    """{'view': show|mask|hide, 'reason'} for the Live view of a page."""
    host = (host or '').lower().rstrip('.')
    if match(host, FINANCE) or policy(host, {k: v for k, v in (overrides or {}).items() if v in MODES})['mode'] == 'never':
        return {'view': 'hide', 'reason': 'bank, payment or never-browsed site'}      # 0.59.14: a bank the owner opened is still not shown
    if match(host, set(health_hosts)) or any(h in host for h in HEALTH_PORTAL_HINTS):
        return {'view': 'hide', 'reason': 'health portal'}
    o = match(host, overrides or {})
    if o and overrides[o] in VIEWS:
        return {'view': overrides[o], 'reason': 'set by the owner'}
    if SIGNIN_PATH.search(path or ''):
        return {'view': 'mask', 'reason': 'sign-in page'}
    return {'view': 'show', 'reason': ''}


"""Phone calls and voicemail in the Install Manager (0.57.4, plan Track E).

Who holds the Twilio token. The owner pastes the Account SID and Auth Token once, on the Phone page. They go to the root
applier (setup_core action 'phone_connect'), which checks them with Twilio and saves /var/lib/procurator-voice/twilio.json
(root, 0600), the file the voice and text-message services already read. The page never shows the token again, and the web
broker keeps no copy: every later Twilio call (list numbers, search, price, buy, set the webhooks) runs in the root applier,
reads the token from that file and returns results without it.

What needs a passkey. Buying a number spends the owner's money: the page asks for a passkey approval bound to the exact number
and monthly price, and the applier buys only if Twilio's price has not changed since. Pointing a number at this server
(phone_wire) checks first that this server's phone webhook is live and refuses unsigned requests, keeps a copy of the number's
previous settings, and reads the settings back from Twilio.

Voicemail forwarding is the owner's own carrier setting. CARRIERS holds the codes, each taken from the carrier's own page on the
date shown. iPhone does not dial codes with * or # from a link, so the page shows them to type on the keypad.

Turning the phone service on for the first time on a new server is voice_setup.py (0.59.1): "Turn on calls" on the page. It
uses wire() here as its last step, once the phone service answers. choose() only remembers which number that will be.
"""
import base64
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = 'https://api.twilio.com/2010-04-01'
PRICING = 'https://pricing.twilio.com/v1/PhoneNumbers/Countries/US'
STATE_VOICE = Path(os.environ.get('PROCURATOR_VOICE_STATE', '/var/lib/procurator-voice'))
WEBHOOK_PATH = '/assistant/voice/webhook'
SID = re.compile(r'AC[0-9a-fA-F]{32}')
TOKEN = re.compile(r'[0-9a-fA-F]{32}')
PN = re.compile(r'PN[0-9a-fA-F]{32}')
US_NUMBER = re.compile(r'\+1[2-9]\d{2}[2-9]\d{6}')
MAX_BYTES = 262144
VOICEMAIL_DAILY, VOICEMAIL_PER_CALLER = 20, 6        # voice-http/admission.py (0.9.0)

# Conditional forwarding (busy, unanswered, unreachable) to the assistant's line. {n} is the line's 10 digits.
CARRIERS = {
    'verizon': {'title': 'Verizon', 'on': ['*71{n}'], 'off': ['*73'],
                'note': 'Verizon rings your phone about 3 to 6 times first. *73 also cancels any other forwarding.',
                'source': 'https://www.verizon.com/support/how-to-use-call-forwarding', 'checked': '2026-12-11'},
    'tmobile': {'title': 'T-Mobile (also Metro, Mint and other brands on its network)',
                'on': ['**61*1{n}#', '**67*1{n}#', '**62*1{n}#'], 'off': ['##004#'],
                'note': 'Three codes: when you do not answer, when you are on another call, when the phone is off. ##004# puts forwarding back to T-Mobile voicemail.',
                'source': 'https://www.t-mobile.com/support/plans-features/self-service-short-codes/', 'checked': '2026-12-11'},
    'other': {'title': 'AT&T or another carrier', 'on': [], 'off': [],
              'note': ('AT&T and many other carriers do not publish a code for this. Ask your carrier for "conditional call forwarding" '
                       '(also called no answer / busy transfer) to {pretty}, or look in your phone\'s call settings. Do not use "forward '
                       'all calls": your phone would stop ringing.'),
              'source': 'https://www.att.com/support/article-modal/wireless/KM1011513/', 'checked': '2026-12-11'},
}


class PhoneError(ValueError):
    pass


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None            # never send the Authorization header anywhere else


def _opener():
    return urllib.request.build_opener(NoRedirects()).open


class Twilio:
    def __init__(self, sid, token, opener=None):
        if not isinstance(sid, str) or not SID.fullmatch(sid):
            raise PhoneError('The Account SID starts with AC and has 34 characters (Twilio Console › Account info).')
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise PhoneError('The Auth Token has 32 letters and digits (Twilio Console › Account info › Auth Token, press Show).')
        self.sid, self.token, self.open = sid, token, opener or _opener()

    def _req(self, url, data=None):
        auth = base64.b64encode(('%s:%s' % (self.sid, self.token)).encode()).decode()
        req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data is not None else None,
                                     headers={'Authorization': 'Basic ' + auth, 'Accept': 'application/json',
                                              'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': 'PROCURATOR-setup/0.57.4'},
                                     method='POST' if data is not None else 'GET')
        try:
            with self.open(req, timeout=25) as r:
                raw = r.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as e:
            code = e.code
            try:
                body = json.loads(e.read(65536) or b'{}')
            except ValueError:
                body = {}
            e.close()
            if code == 401:
                raise PhoneError('Twilio did not accept this Account SID and Auth Token. Copy both again from the same Twilio account.') from None
            msg = re.sub(r'[^\w .,:()+-]', '', str(body.get('message') or ''))[:200]
            raise PhoneError('Twilio refused it (HTTP %d%s).' % (code, (': ' + msg) if msg else '')) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise PhoneError('This server could not reach Twilio. Nothing was changed.') from None
        if len(raw) > MAX_BYTES:
            raise PhoneError('Twilio sent an unexpectedly large answer. Nothing was changed.')
        try:
            return json.loads(raw)
        except ValueError:
            raise PhoneError('Twilio sent an answer this page cannot read. Nothing was changed.') from None

    def account(self):
        a = self._req('%s/Accounts/%s.json' % (API, self.sid))
        return {'name': str(a.get('friendly_name') or '')[:80], 'trial': str(a.get('type') or '').lower() == 'trial',
                'status': str(a.get('status') or '')[:20]}

    def numbers(self):
        r = self._req('%s/Accounts/%s/IncomingPhoneNumbers.json?PageSize=50' % (API, self.sid))
        out = []
        for n in r.get('incoming_phone_numbers') or []:
            if isinstance(n, dict) and PN.fullmatch(str(n.get('sid'))) and US_NUMBER.fullmatch(str(n.get('phone_number'))):
                out.append({'sid': n['sid'], 'number': n['phone_number'], 'voice': (n.get('capabilities') or {}).get('voice') is True,
                            'webhook': str(n.get('voice_url') or '')[:300], 'routed_elsewhere': bool(n.get('trunk_sid') or n.get('voice_application_sid'))})
        return out

    def search(self, area_code, limit=5):
        if not re.fullmatch(r'[2-9]\d{2}', str(area_code or '')):
            raise PhoneError('Give a 3-digit US area code.')
        q = urllib.parse.urlencode({'AreaCode': area_code, 'VoiceEnabled': 'true', 'PageSize': limit})
        r = self._req('%s/Accounts/%s/AvailablePhoneNumbers/US/Local.json?%s' % (API, self.sid, q))
        return [{'number': n['phone_number'], 'place': ', '.join(x for x in (str(n.get('locality') or ''), str(n.get('region') or '')) if x)[:60]}
                for n in r.get('available_phone_numbers') or [] if isinstance(n, dict) and US_NUMBER.fullmatch(str(n.get('phone_number')))][:limit]

    def monthly_price(self):
        r = self._req(PRICING)
        for p in r.get('phone_number_prices') or []:
            if isinstance(p, dict) and p.get('number_type') == 'local':
                try:
                    return round(float(p.get('current_price') or p.get('base_price')), 2)
                except (TypeError, ValueError):
                    break
        raise PhoneError('Twilio did not give a price for a US local number; nothing was bought.')

    def buy(self, number):
        r = self._req('%s/Accounts/%s/IncomingPhoneNumbers.json' % (API, self.sid), {'PhoneNumber': number})
        if not PN.fullmatch(str(r.get('sid'))) or r.get('phone_number') != number:
            raise PhoneError('Twilio did not confirm the purchase. Check Phone Numbers in the Twilio Console before trying again.')
        return {'sid': r['sid'], 'number': number}

    def number(self, pn):
        return self._req('%s/Accounts/%s/IncomingPhoneNumbers/%s.json' % (API, self.sid, pn))

    def set_webhook(self, pn, url):
        fields = {'VoiceUrl': url, 'VoiceMethod': 'POST', 'StatusCallback': url + '?type=status', 'StatusCallbackMethod': 'POST'}
        try:
            self._req('%s/Accounts/%s/IncomingPhoneNumbers/%s.json' % (API, self.sid, pn), fields)
        except PhoneError:
            pass           # a write that timed out is settled by the read-back below
        after = self.number(pn)
        if after.get('voice_url') != url or after.get('status_callback') != url + '?type=status':
            raise PhoneError('Twilio did not confirm the new settings. Check the number in the Twilio Console.')
        return after


# ---------------------------------------------------------------- files (root applier only)
def _write_private(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.twilio-', dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _dir(state):
    return Path(state or STATE_VOICE)


def saved(state=None):
    try:
        return json.loads((_dir(state) / 'twilio.json').read_text())
    except (OSError, ValueError):
        return {}


def client(state=None, opener=None):
    s = saved(state)
    if not s.get('account_sid'):
        raise PhoneError('Connect your Twilio account first.')
    return Twilio(s['account_sid'], s.get('auth_token'), opener)


# ---------------------------------------------------------------- the applier's steps (no token in any result)
def connect(sid, token, state=None, opener=None, now=time.time):
    sid, token = str(sid or '').strip(), str(token or '').strip()
    t = Twilio(sid, token, opener)
    acct = t.account()
    if acct['status'] and acct['status'] != 'active':
        raise PhoneError('That Twilio account is %s, not active.' % acct['status'])
    numbers = t.numbers()
    old = saved(state)
    keep = old.get('account_sid') == sid and old.get('from_number') in {n['number'] for n in numbers}
    data = {'account_sid': sid, 'auth_token': token, 'verified_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now())), 'trial': acct['trial']}
    if keep:
        data.update(from_number=old['from_number'], incoming_phone_number_sid=old.get('incoming_phone_number_sid'))
    _write_private(_dir(state) / 'twilio.json', data)
    return {'name': acct['name'], 'trial': acct['trial'], 'numbers': numbers, 'line': data.get('from_number')}


def numbers(area_code=None, state=None, opener=None):
    t = client(state, opener)
    out = {'owned': t.numbers(), 'available': [], 'monthly_usd': None, 'trial': bool(saved(state).get('trial')), 'line': saved(state).get('from_number')}
    if area_code:
        out['available'] = t.search(area_code)
        out['monthly_usd'] = t.monthly_price()
    return out


def buy(number, monthly_usd, state=None, opener=None):
    if not US_NUMBER.fullmatch(str(number or '')):
        raise PhoneError('Choose a number from the search.')
    t = client(state, opener)
    price = t.monthly_price()
    if monthly_usd is None or abs(float(monthly_usd) - price) > 0.005:
        raise PhoneError('Twilio\'s price is now $%.2f a month, not what you approved. Nothing was bought; search again.' % price)
    return t.buy(number)


def wire(number, public_base, state=None, opener=None, probe=None, gateway_line=None):
    """Point the number at this server. Refuses unless this server's phone webhook already answers and refuses unsigned
    requests (HTTP 401), and unless the phone service here is set up for this same number (or for none yet)."""
    if not US_NUMBER.fullmatch(str(number or '')):
        raise PhoneError('Choose one of your numbers.')
    base = str(public_base or '').rstrip('/')
    if not base.startswith('https://'):
        raise PhoneError('This server has no public https address yet (PROCURATOR_PUBLIC_BASE).')
    if gateway_line and gateway_line != number:
        raise PhoneError('The phone service on this server is set up for %s. Wiring another number needs the phone setup steps in the manual (Calls).' % gateway_line)
    t = client(state, opener)
    mine = {n['number']: n for n in t.numbers()}
    n = mine.get(number)
    if not n or not n['voice']:
        raise PhoneError('That number is not on your Twilio account with voice enabled.')
    if n['routed_elsewhere']:
        raise PhoneError('That number is routed to a Twilio app or trunk. Remove that in the Twilio Console first.')
    url = base + WEBHOOK_PATH
    code = (probe or _probe)(url)
    if code != 401:
        raise PhoneError('The phone service on this server is not answering yet (its webhook gave %s, not 401). Nothing was changed at Twilio.' % code)
    backup = _dir(state) / ('voice-routing-before-%s.json' % n['sid'])
    if not backup.exists():
        before = t.number(n['sid'])
        _write_private(backup, {k: before.get(k) for k in ('voice_url', 'voice_method', 'status_callback', 'status_callback_method')})
    t.set_webhook(n['sid'], url)
    s = saved(state)
    s.update(from_number=number, incoming_phone_number_sid=n['sid'])
    _write_private(_dir(state) / 'twilio.json', s)
    return {'number': number, 'webhook': url}


def choose(number, state=None, opener=None):
    """0.59.1: remember the assistant's number without touching Twilio's settings. Turning calls on points it here."""
    if not US_NUMBER.fullmatch(str(number or '')):
        raise PhoneError('Choose one of your numbers.')
    n = {x['number']: x for x in client(state, opener).numbers()}.get(number)
    if not n or not n['voice']:
        raise PhoneError('That number is not on your Twilio account with voice enabled.')
    s = saved(state)
    s.update(from_number=number, incoming_phone_number_sid=n['sid'])
    _write_private(_dir(state) / 'twilio.json', s)
    return {'number': number}


def unwire(number, public_base, state=None, opener=None):
    """0.59.1: calls off. The number gets back the settings it had before it was pointed here (kept by wire). When it had none, or
    they already pointed here, they are emptied. A number that points somewhere else by now is left alone."""
    t = client(state, opener)
    n = {x['number']: x for x in t.numbers()}.get(number)
    url = str(public_base or '').rstrip('/') + WEBHOOK_PATH
    if not n:
        return 'The number is no longer on the connected Twilio account.'
    if n['webhook'] != url:
        return '%s already pointed somewhere else, so Twilio was not changed.' % pretty(number)
    try:
        old = json.loads((_dir(state) / ('voice-routing-before-%s.json' % n['sid'])).read_text())
    except (OSError, ValueError):
        old = {}
    if not old.get('voice_url') or old['voice_url'] == url:
        old = {}
    fields = {'VoiceUrl': old.get('voice_url') or '', 'VoiceMethod': old.get('voice_method') or 'POST',
              'StatusCallback': old.get('status_callback') or '', 'StatusCallbackMethod': old.get('status_callback_method') or 'POST'}
    t._req('%s/Accounts/%s/IncomingPhoneNumbers/%s.json' % (API, t.sid, n['sid']), fields)
    if (t.number(n['sid']).get('voice_url') or '') != fields['VoiceUrl']:
        raise PhoneError('Twilio did not confirm the change. Check the number in the Twilio Console.')
    return ('%s is back to its earlier Twilio settings.' if old else '%s no longer rings this server.') % pretty(number)


def _probe(url):
    req = urllib.request.Request(url, data=b'CallSid=invalid', method='POST')
    try:
        with urllib.request.build_opener(NoRedirects()).open(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        code = e.code
        e.close()
        return code
    except (urllib.error.URLError, OSError):
        return 'no answer'


# ---------------------------------------------------------------- what the page shows (no token)
def status(state=None):
    s = saved(state)
    return {'connected': bool(s.get('account_sid')), 'trial': bool(s.get('trial')), 'line': s.get('from_number'),
            'account': (s.get('account_sid', '')[:6] + '…' + s.get('account_sid', '')[-4:]) if s.get('account_sid') else None}


def pretty(number):
    d = re.sub(r'\D', '', str(number or ''))[-10:]
    return '(%s) %s-%s' % (d[:3], d[3:6], d[6:]) if len(d) == 10 else str(number or '')


def forwarding(carrier, line):
    c = CARRIERS.get(carrier) or CARRIERS['other']
    n = re.sub(r'\D', '', str(line or ''))[-10:]
    return {'carrier': carrier if carrier in CARRIERS else 'other', 'title': c['title'], 'on': [x.format(n=n) for x in c['on']],
            'off': list(c['off']), 'note': c['note'].format(pretty=pretty(line)), 'source': c['source'], 'checked': c['checked']}


# ---------------------------------------------------------------- 0.57.5: text messages on/off from the Phone page
SMS_SETTINGS = Path(os.environ.get('PROCURATOR_SMS_SETTINGS', '/var/lib/procurator-mail/sms.json'))


def sms_status(path=None):
    try:
        d = json.loads(Path(path or SMS_SETTINGS).read_text())
    except (OSError, ValueError):
        d = {}
    return {'enabled': bool(d.get('enabled')), 'from': d.get('from') if d.get('enabled') else None, 'registration': d.get('registration') if d.get('enabled') else None}


def sms_set(on, registration=None, state=None, path=None, now=time.time):
    """Root (setup applier). The same as bin/connect-sms.py --on/--off: texts come from the assistant's verified Twilio number,
    only once the owner says how it is registered for business texting; every text still needs /smssend in Telegram."""
    p = Path(path or SMS_SETTINGS)
    try:
        cur = json.loads(p.read_text())
    except (OSError, ValueError):
        cur = {}
    stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now()))
    if not on:
        _write_private(p, {**cur, 'enabled': False, 'disabled_at': stamp})
        return {'ok': True, 'enabled': False}
    if registration not in ('10dlc', 'tollfree'):
        raise PhoneError('Register the number for business texting in the Twilio Console first (A2P 10DLC campaign, or toll-free verification), then choose which.')
    number = (saved(state) or {}).get('from_number')
    if not US_NUMBER.fullmatch(str(number or '')):
        raise PhoneError('Choose the assistant\'s number first (step 2).')
    _write_private(p, {'enabled': True, 'from': number, 'registration': registration, 'enabled_at': stamp})
    return {'ok': True, 'enabled': True, 'from': number}


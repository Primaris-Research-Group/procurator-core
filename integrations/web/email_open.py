"""Open a page straight from an email (web 0.38.0, Nov 16 2026).

The owner wants PROCURATOR to open his Acmelab results and Lakeview MyChart from the emails they sent, without anyone typing
a link. The assistant never sees or types the address: it names a message (folder, uidvalidity, uid) and a link number
from mail_icloud_links, and this module asks the mail service (owner socket) for that one link, then decides whether it may
be opened.

Checks, in order. Any failure opens nothing and says why.
 1. The sender. The receiving iCloud server's own Authentication-Results must report DMARC pass, or a DKIM pass aligned
    with the From domain, for the domain in the From address, and none of its results may report a DMARC/DKIM failure for
    it. Results written by any other server are ignored (a sender can put any header in its own message, but iCloud adds its
    own on delivery).
 2. Where the link goes. The final page must be on the sender's own website: the same registrable domain as the From
    address, a sister domain of a known institution (Acmelab: acmelab.example and myacmelab.example), or a pairing the owner set with
    /emailsite. Tracking links on another host are followed here, on the server, one redirect at a time (at most 5, public
    hosts only, nothing but the Location header read), and the page is opened only when the chain ends on an allowed site.
 3. Health. A page on a known health institution, a site the owner listed with /healthsite, or a patient-portal address
    (MyChart and similar) opens as a health portal session (broker: home browser only, read-only, nothing kept).
"""
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

from site_policy import HEALTH_PORTAL_HINTS

MAIL_OWNER_SOCK = '/run/procurator-mail/approval.sock'
ICLOUD_AUTHSERV = re.compile(r'(?:^|\.)(?:icloud\.com|me\.com|mac\.com|apple\.com)$', re.I)
TWO_LEVEL = {'co.uk', 'org.uk', 'ac.uk', 'gov.uk', 'nhs.uk', 'com.au', 'net.au', 'org.au', 'co.nz', 'com.br', 'com.mx', 'co.jp',
             'com.ec', 'gob.ec', 'edu.ec', 'co.in', 'com.co', 'com.ar'}
MAX_HOPS = 5

# Known health institutions: a page on one of these domains is a health portal, and an email from one of them may lead to any
# of its domains. Owner additions (/healthsite) are domains only.
HEALTH_INSTITUTIONS = {
    'acmelab': {'name': 'Acmelab', 'domains': ('acmelab.example', 'myacmelab.example')},
    'lakeview': {'name': 'Lakeview Health System', 'domains': ('lakeview.example',)},
}


def registrable(host):
    """example.com for www.mail.example.com; example.co.uk for a.example.co.uk (a short list of two-level suffixes)."""
    host = (host or '').lower().rstrip('.')
    parts = [p for p in host.split('.') if p]
    if len(parts) >= 3 and '.'.join(parts[-2:]) in TWO_LEVEL:
        return '.'.join(parts[-3:])
    return '.'.join(parts[-2:]) if len(parts) >= 2 else host


def institution_for(host, extra=()):
    """The health institution key for a host ('acmelab', 'lakeview', 'site:<domain>' for an owner-listed one), else None."""
    rd = registrable(host)
    for key, inst in HEALTH_INSTITUTIONS.items():
        if rd in inst['domains']:
            return key
    if rd in set(extra or ()):
        return 'site:' + rd
    h = (host or '').lower()
    if any(hint in h for hint in HEALTH_PORTAL_HINTS):
        return 'portal:' + rd
    return None


def institution_name(key):
    if not key:
        return ''
    if key in HEALTH_INSTITUTIONS:
        return HEALTH_INSTITUTIONS[key]['name']
    return key.split(':', 1)[-1]


def allowed_domains(sender_domain, owner_pairs=None):
    rd = registrable(sender_domain)
    out = {rd}
    for inst in HEALTH_INSTITUTIONS.values():
        if rd in inst['domains']:
            out |= set(inst['domains'])
    out |= set((owner_pairs or {}).get(rd) or ())
    return out


def auth_verdict(results, from_domain):
    """(True, 'dmarc pass') when the receiving iCloud server authenticated the sender's domain; else (False, why)."""
    rd = registrable(from_domain)
    passes, fails, seen = set(), [], False
    for r in results or []:
        r = str(r)
        authserv = (r.split(';', 1)[0].strip().split() or [''])[0]
        if not ICLOUD_AUTHSERV.search(authserv):
            continue
        seen = True
        for m in re.finditer(r'\b(dmarc|dkim)\s*=\s*([a-z]+)([^;]*)', r, re.I):
            method, result, rest = m.group(1).lower(), m.group(2).lower(), m.group(3)
            d = re.search(r'header\.(?:from|d|i)\s*=\s*@?([A-Za-z0-9.-]+)', rest)
            domain = d.group(1).lower() if d else ''
            aligned = bool(domain) and registrable(domain) == rd
            if result == 'pass' and aligned:
                passes.add(method)
            elif result in ('fail', 'permerror', 'temperror', 'quarantine', 'reject') and (aligned or (method == 'dmarc' and not domain)):
                fails.append('%s=%s' % (method, result))
    if fails:
        return False, 'iCloud reported %s for %s' % (', '.join(fails), from_domain)
    if passes:
        return True, ' and '.join(m.upper() for m in sorted(passes)) + ' pass (checked by iCloud)'
    if not seen:
        return False, 'iCloud did not record a sender check for this message, so it cannot be confirmed as coming from ' + from_domain
    return False, 'iCloud could not confirm the message really came from ' + from_domain + ' (no DMARC pass or matching DKIM signature)'


def public_host(host):
    """Refuse a host that resolves to a private, loopback or otherwise non-public address (no reaching into the server's network)."""
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        raise ValueError('The link points at ' + host + ', which does not resolve. Nothing was opened.')
    for info in infos:
        if not ipaddress.ip_address(info[4][0].split('%')[0]).is_global:
            raise ValueError('The link points at a private network address. Nothing was opened.')


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def next_hop(url, timeout=8):
    """The Location of one redirect (None when the address answers without redirecting). Only headers are read."""
    opener = urllib.request.build_opener(_NoRedirect())
    req = urllib.request.Request(url, method='GET', headers={'User-Agent': 'Mozilla/5.0 (PROCURATOR link check)', 'Accept': 'text/html'})
    try:
        r = opener.open(req, timeout=timeout)
        r.close()
        return None
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers.get('Location'):
            return urllib.parse.urljoin(url, e.headers['Location'])
        return None
    except (urllib.error.URLError, OSError) as e:
        raise ValueError('The email link could not be checked (%s). Nothing was opened.' % type(e).__name__)


def destination(url, allowed, hop=next_hop, public=public_host):
    """(final https URL, hosts passed through) for a link whose redirect chain ends on an allowed site; else ValueError."""
    chain = []
    for i in range(MAX_HOPS + 1):
        try:
            p = urllib.parse.urlsplit(url)
            host = (p.hostname or '').lower()
        except ValueError:
            raise ValueError('The email link is not a readable web address. Nothing was opened.')
        if p.scheme not in ('http', 'https') or not host or p.username or p.password:
            raise ValueError('The email link is not an ordinary web address. Nothing was opened.')
        if re.fullmatch(r'[0-9.]+', host) or ':' in host:
            raise ValueError('The email link points at a bare network address, not a website. Nothing was opened.')
        chain.append(host)
        if registrable(host) in allowed:
            if p.scheme == 'http':
                url = urllib.parse.urlunsplit(('https',) + tuple(p)[1:])
            return url, chain
        if i == MAX_HOPS:
            break
        public(host)
        nxt = hop(url)
        if not nxt:
            raise ValueError('The email link leads to %s, which is not the sender\'s own website (%s). Nothing was opened. If you trust '
                             'it, /emailsite %s %s lets links from that sender open there.' % (host, ', '.join(sorted(allowed)), sorted(allowed)[0], registrable(host)))
        url = nxt
    raise ValueError('The email link redirects more than %d times. Nothing was opened.' % MAX_HOPS)


def check_ref(ref):
    if not isinstance(ref, dict) or set(ref) - {'account', 'folder_id', 'uidvalidity', 'uid', 'link'}:
        raise ValueError('from_email takes account, folder_id, uidvalidity, uid and link (from mail_icloud_links).')
    if (ref.get('account') or 'icloud') != 'icloud':
        raise ValueError('Opening a page from an email works for iCloud mail for now (account "icloud").')
    folder = ref.get('folder_id') or 'inbox'
    if not isinstance(folder, str) or not re.fullmatch(r'inbox|f_[a-f0-9]{16}', folder):
        raise ValueError('Use the folder_id returned with the message.')
    for k in ('uid', 'uidvalidity'):
        if not isinstance(ref.get(k), str) or not re.fullmatch(r'[1-9][0-9]{0,9}', ref[k]):
            raise ValueError('Use the uid and uidvalidity returned with the message.')
    if type(ref.get('link')) is not int or not 1 <= ref['link'] <= 60:
        raise ValueError('link is the number from mail_icloud_links (1-60).')
    return {'folder_id': folder, 'uidvalidity': ref['uidvalidity'], 'uid': ref['uid'], 'link': ref['link']}


def mail_link(args, path=MAIL_OWNER_SOCK, timeout=60):
    """One email link from the mail service's owner socket."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        try:
            s.connect(path)
        except OSError:
            raise ValueError('The mail service is not reachable, so the email could not be read. Nothing was opened.')
        s.sendall(json.dumps({'action': 'icloud_link', 'args': args}).encode() + b'\n')
        data = b''
        while not data.endswith(b'\n') and len(data) < 1_000_000:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
    out = json.loads(data or b'{}')
    if not out.get('ok'):
        raise ValueError(str(out.get('error') or 'The email could not be read.')[:400])
    return out['result']


def resolve(ref, owner_pairs=None, health_extra=(), mail=None, hop=None, public=None):
    """What to open for an email link, after every check. Never returns the address to the assistant (the broker keeps it)."""
    mail, hop, public = mail or mail_link, hop or next_hop, public or public_host
    info = mail(check_ref(ref))
    address = str(info.get('from_address') or '').lower()
    domain = address.rsplit('@', 1)[1] if '@' in address else ''
    if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}', domain or ''):
        raise ValueError('That email has no readable sender address. Nothing was opened.')
    ok, why = auth_verdict(info.get('authentication_results'), domain)
    if not ok:
        raise ValueError('Not opened: %s. If you trust the email, open the link yourself.' % why)
    allowed = allowed_domains(domain, owner_pairs)
    link = info.get('link') or {}
    url, chain = destination(str(link.get('url') or ''), allowed, hop, public)
    host = urllib.parse.urlsplit(url).hostname or ''
    return {'url': url, 'host': host, 'sender': address[:200], 'sender_site': registrable(domain), 'sender_check': why,
            'via': [h for h in chain[:-1]][:MAX_HOPS], 'link_text': str(link.get('text') or '')[:120],
            'subject': str(info.get('subject') or '')[:200], 'date': str(info.get('date') or '')[:80],
            'institution': institution_for(host, health_extra)}

"""0.59.14: "Continue as NAME" in Chrome's own account box, and behind a site's Google button (tool web_continue_as).

Owner, December 27, on a jobs site in the PC's browser: "lets build a tool so that the ai can click "continue as NAME" which is a
google chrome box". Until 0.59.13 every kind of "Continue with Google" was refused in the chat, and the box itself belongs to Chrome, so no
page read showed it. The driver (0.50.0, runner.cjs "Chrome's own account box") reads it and presses it; this module decides.

One step of its own kind (account_box) goes through the same prepare, review and perform as every other browser step: no second way past
an approval. What it may do without a card, in the open browser mode, is what adds nothing new: an account the owner has used on that
website before. The FIRST time on a website Google gives it his name, email address and picture and an account is usually made there, so
that is a card, and the driver picks such an account only when the approved step says so (first_time_ok). Two accounts and no name: he is
asked, never guessed. A password, a passkey or "verify it's you" is his: Google's window is left open for him on the computer.
"""
import re
import urllib.parse

DRIVER = (0, 50)
OLD_DRIVER = ('The browser program on the owner\'s %s is too old for Chrome\'s account box: it needs version 1.9.7. Nothing was pressed. Tell him: run the new '
              'installer on that computer once (dashboard, Machines), or press the box there himself this time.')
BOX_NOTE = ('Chrome itself shows this account box over the page (it is not part of the page). To press "Continue as" for the owner, call web_continue_as with this browser\'s id. '
            'Leave it alone when the page already shows his account, or when he did not ask to sign in here.')
GOOGLE_BY_TOOL = ('"%s" is a Google sign-in. Do not click it as a page control: call web_continue_as with this browser\'s id (and account=EMAIL when the owner named one). It presses the '
                  'button and Chrome\'s own "Continue as" box, or Google\'s account window. For a website with a vault login use web_vault_signin instead.')
GOOGLE_LABEL = re.compile(r'\bgoogle\b', re.I)
WORDS = {
    'which_account': 'More than one Google account is offered and none was named. Nothing was pressed. Ask the owner which one, then call web_continue_as again with account=EMAIL.',
    'account_not_there': 'That Google account is not offered here. Nothing was pressed. Tell the owner which accounts are, or that he can add it in Chrome on that computer.',
    'google_signed_out': 'Google is not signed in in this browser. Nothing was pressed. The owner signs in to Google once in that Chrome window; after that this works.',
    'google_wants_the_owner': 'Google wants to see the owner himself (a password, a passkey or a code), in a window that is open on that computer. He finishes it there; then read the page again. Never type anything into it.',
    'google_asks_access': 'The website asks Google for more than a sign-in (access to his Google data). Nothing was granted and the window was closed. Tell the owner what the site wants; he decides at the computer.',
    'google_did_not_finish': 'Google\'s window did not finish. Read the page; if it still asks to sign in, tell the owner in one line.',
    'google_in_this_tab': 'The site opened Google in this same tab. Read the page and tell the owner what Google asks; he finishes it at the computer.',
    'google_error': 'Google answered with an error in Chrome\'s box. Nothing was signed in. Tell the owner in one line.',
    'not_google': 'The box that is open is not Google\'s. Nothing was pressed.',
    'other_site': 'The box that is open names another website than this page. Nothing was pressed.',
    'box_changed': 'The box changed or closed before it was pressed. Nothing was pressed. Read the page and try once more if it is still needed.',
    'nothing_opened': 'Google\'s button was pressed and nothing opened. Read the page; if it still asks to sign in, tell the owner in one line.',
    'no_box': 'There is no account box of Chrome\'s and no Google button on this page. Nothing was pressed. Read the page: he may be signed in already, or the sign-in is on another page.',
}
DID = {'google_wants_the_owner', 'google_did_not_finish'}      # an account was picked: never "nothing happened"


def google_control(control):
    """A Google sign-in button, as the page's own control or inside Google's frame (its label may only say "Continue as NAME")."""
    c = control or {}
    if str((c.get('frame') or {}).get('origin') or '') == 'https://accounts.google.com':
        return True
    href = str(c.get('href') or '') + ' ' + str(c.get('form_action') or '')
    return bool(GOOGLE_LABEL.search(str(c.get('label') or ''))) or 'accounts.google.com/' in href


def driver_old(snap):
    v = re.match(r'(\d+)\.(\d+)', str((snap or {}).get('driver') or ''))
    return bool(v) and (int(v.group(1)), int(v.group(2))) < DRIVER


def named(accounts, want):
    """The one account the owner meant: by address, else by name when only one fits; with nothing named, the only one there is."""
    w = ' '.join(str(want or '').lower().split())
    if not w:
        return accounts[0] if len(accounts) == 1 else None
    hit = [a for a in accounts if str(a.get('email') or '').lower() == w]
    if not hit and '@' not in w:
        hit = [a for a in accounts if re.search(r'\b' + re.escape(w) + r'\b', str(a.get('name') or '').lower())]
    return hit[0] if len(hit) == 1 else None


def listed(accounts):
    return [{k: a[k] for k in ('name', 'email', 'used_here') if a.get(k) not in (None, '')} for a in accounts or [] if isinstance(a, dict)][:8]


def step(snap, asked, home):
    """The frozen step for a request on the page as it is now: {'kind':'account_box', account, first_time_ok, control, target_class}."""
    site = (urllib.parse.urlsplit(str(snap.get('url') or '')).hostname or '').lower()
    if not str(snap.get('url') or '').startswith('https://'):
        raise ValueError('That page is not a secure (https) page. Nothing was pressed.')
    want = str(asked.get('account') or '').strip()
    first = asked.get('first_time') is True
    box = snap.get('chrome_box') if isinstance(snap.get('chrome_box'), dict) else None
    if box is None and home and driver_old(snap):
        raise ValueError(OLD_DRIVER % home)
    account, name = (want.lower() if '@' in want else ''), ''
    if box and box.get('type') == 'AccountChooser':
        mine = [a for a in box.get('accounts') or [] if isinstance(a, dict) and a.get('google')]
        if not mine:
            raise ValueError(WORDS['not_google'])
        if not box.get('for_this_site'):
            raise ValueError(WORDS['other_site'])
        a = named(mine, want)
        if a is None:
            raise ValueError(WORDS['account_not_there' if want else 'which_account'] + ' Offered: ' + '; '.join('%s <%s>' % (x.get('name') or '?', x.get('email')) for x in mine[:8]) + '.')
        account, name, first = a['email'], a.get('name') or '', first or not a.get('used_here')
    who = (name + ' <' + account + '>' if name else account) or 'the Google account in this browser'
    if first:
        cls = {'class': 'commit', 'reasons': ['first time on %s: Google gives it your name, email address and picture, and an account may be made there' % site]}
    else:
        cls = {'class': 'neutral', 'reasons': ['a Google account already used on this website; any other is not picked without your card']}
    label = 'Continue as ' + who
    return {'kind': 'account_box', 'account': account, 'first_time_ok': first, 'site': site, 'target_class': cls,
            'control': {'ref': 'chrome-box', 'tag': 'chrome-box', 'type': '', 'role': '', 'label': label[:200], 'name': '', 'id': '', 'href': '', 'form_action': '', 'value': '', 'disabled': False}}


def card_line(e, q, visible):
    s = 'Press %s in Google\'s account box, to sign in to %s' % (q(e['control']['label']), visible(e.get('site') or 'this website'))
    if e.get('first_time_ok'):
        s += '\n   First time there: Google gives %s your name, email address and profile picture, and it may make an account for you. Nothing else is granted.' % visible(e.get('site') or 'the website')
    return s


def settle(result):
    """What the driver answered for this step, as the result every step has: a step that pressed nothing did not happen."""
    r = result.get('account_box') if isinstance(result, dict) else None
    if not isinstance(r, dict):
        return result
    who = (r.get('name') + ' <' + r.get('email') + '>') if r.get('name') and r.get('email') else r.get('email') or 'the account'
    if r.get('status') == 'continued':
        note = 'Continued as ' + who + '. Read the snapshot in this result: say he is signed in only when the page shows it.' + (' A window of the site\'s sign-in is still open on that computer.' if r.get('window_open') else '')
        return {**result, 'note': ((result.get('note') or '') + ' ' + note).strip()}
    reason = 'first_time' if r.get('reason') == 'first_time' else (r.get('reason') or 'no_box')
    note = WORDS.get(reason) or 'The first time on this website needs the owner\'s card. Nothing was shared.'
    out = {**result, 'note': ((result.get('note') or '') + ' ' + note).strip()}
    if reason not in DID and result.get('ok'):
        out.update(ok=False, kind='not_dispatched', reason='account_box', error_stage='action', error_type='account_box')
    return out


def run(b, args):
    """web_continue_as: prepare and review in one call. A first time that only shows once Google's window is open becomes a card by itself."""
    if set(args) - {'id', 'request_id', 'account', 'note'}:
        raise ValueError('web_continue_as takes id, request_id, account and note.')
    rid, want = str(args.get('request_id') or ''), str(args.get('account') or '').strip()[:120]
    if not re.fullmatch(r'[A-Za-z0-9._:-]{8,80}', rid):
        raise ValueError('Use a stable request_id (8 to 80 letters, digits, dots or dashes).')
    note, asked, tries = str(args.get('note') or '')[:200], {'account': want}, []
    for n in range(3):
        p = b._call('prepare', {'id': args.get('id'), 'request_id': rid + ('' if not n else '-%d' % n), 'fresh_read': True, 'steps': [{'kind': 'account_box', **asked}]}, False)
        out = b._call('review', {'id': p['id'], **({'why': note} if note else {})}, False)
        res = (out.get('result') or {}) if isinstance(out.get('result'), dict) else {}
        r = res.get('account_box') if isinstance(res.get('account_box'), dict) else None
        if r is None:                                   # a card went to him, or the step ended before it began
            return {**out, 'owner_card': out.get('status') == 'reviewed'}
        tries.append(r)
        if r.get('status') == 'stopped' and r.get('reason') == 'first_time' and not asked.get('first_time') and (r.get('email') or want):
            asked = {'account': r.get('email') or want, 'first_time': True}
            continue
        if r.get('status') == 'stopped' and r.get('reason') == 'which_account' and want and '@' not in want:
            a = named(listed((r.get('box') or {}).get('accounts') or r.get('accounts')), want)
            if a and a.get('email'):
                asked, want = {'account': a['email']}, a['email']
                continue
        offered = listed((r.get('box') or {}).get('accounts') or r.get('accounts'))
        return {**out, 'account_box': {k: r[k] for k in ('status', 'reason', 'email', 'name', 'window_open') if r.get(k)}, **({'accounts_offered': offered} if offered and r.get('status') != 'continued' else {})}
    return {'status': 'not_dispatched', 'note': WORDS['google_did_not_finish'], 'account_box': tries[-1] if tries else {}}

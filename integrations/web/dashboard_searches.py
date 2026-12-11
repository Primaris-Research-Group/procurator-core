"""Dashboard: Searches (web 0.50.2). The Google Search cards google_search.py keeps for 30 days.

Pages:   /searches (status, caps, recent cards), /searches/N (one card), /searches/N/suggestions (Google's Search Suggestions, framed)
API:     POST /api/searches/forget {card}   (passkey)

Why a card page: Google's terms for grounded answers require the answer to be shown with its Search Suggestions, to the person who
asked, in an app the operator runs. Telegram cannot draw Google's suggestions, so every chat reply that used google_search links
here. The answer is shown exactly as returned; the sources are plain links (no redirect through PROCURATOR, no click log); the
suggestions are served as returned on their own address, in a sandboxed frame: their own styles apply, no script runs, and links
open in a new tab.
"""
import re

import dashboard_assets as A

esc = A.esc

FRAME_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src https: data:; font-src https: data:; base-uri 'self'; "
             "form-action 'none'; frame-ancestors 'self'")


def D():
    import dashboard
    return dashboard


def frame_page(suggestions):
    """Google's Search Suggestions as returned, in a document of their own (links open in a new tab)."""
    return ('<!doctype html><html><head><meta charset="utf-8"><meta name="robots" content="noindex"><base target="_blank">'
            '</head><body style="margin:0">%s</body></html>') % (suggestions or '')


class SearchViews:
    # ---------------------------------------------------------------- API
    def searches_api(self, method, parts, body, sid):
        if not parts or parts[0] != 'searches' or method != 'POST':
            return None
        verb = '/'.join(parts[1:])
        if verb == 'forget':
            self.need_passkey(sid)
            r = self.broker.call('gsearch_forget', {'card': str((body or {}).get('card') or '')}, True)
            return {'ok': True, 'message': 'Card %s deleted.' % r['forgotten']}
        return None

    # ---------------------------------------------------------------- pages
    def page_searches(self, rest, query, sid):
        if rest == '/searches':
            return self.page_searches_home(), 'searches'
        m = re.fullmatch(r'/searches/(\d{1,9})', rest)
        if m:
            return self.page_search_card(int(m.group(1))), 'searches'
        return None

    def searches_frame(self, rest):
        """(status, html) for /searches/N/suggestions, or None when the path is not one."""
        m = re.fullmatch(r'/searches/(\d{1,9})/suggestions', rest)
        if not m:
            return None
        try:
            c = self.broker.call('gsearch_card', {'card': int(m.group(1))}, True)
        except ValueError:
            return 404, frame_page('')
        return 200, frame_page(c.get('suggestions'))

    def page_searches_home(self):
        root = D().ROOT
        st = self.broker.call('gsearch_status', {'days': 30}, True)
        state = ('<span class="chip ok">on</span>' if st['available'] else
                 '<span class="chip bad">%s</span>' % ('no key' if not st['key_set'] else 'off'))
        rows = ''.join('<li><a href="%s/searches/%d"><b>%s</b></a> <span class="chip">%s</span> · %s%s%s</li>' % (
            root, c['id'], esc(c['query']), esc(c['card']), esc(c['when']), ' · task ' + esc(c['task']) if c.get('task') else '',
            '' if c['searched'] else ' · answered without searching') for c in self.broker.call('gsearch_cards', {'limit': 100}, True)['cards']) \
            or '<li class="empty">No searches kept.</li>'
        status = ('<section class="card"><h2>Google Search %s</h2><p class="sub">Google answers through the Gemini API (%s). Each answer is kept here '
                  '%d days with Google\'s suggestions and sources, then deleted. Nothing from these answers goes into memory.</p>'
                  '<table><tr><td>This month</td><td class="num">%d searches of %d (Google\'s free allowance %d)</td></tr>'
                  '<tr><td>Last 24 hours</td><td class="num">%s of %s</td></tr>'
                  '<tr><td>Last 30 days</td><td class="num">%d requests · %d searches · %s</td></tr>'
                  '<tr><td>Opening cited pages</td><td>%s</td></tr></table>'
                  '<p class="sub">Change these in Telegram: /gsearch on|off · /gsearch cap N · /gsearch budget AMOUNT · /gsearch finder on|off.%s</p>'
                  '</section>') % (
            state, esc(st['model']), st['card_days'], st['searches_month'], st['month_cap'], st['free_month'], A.fmt_usd(st['spent_24h_usd']),
            A.fmt_usd(st['daily_usd']), st['calls'], st['searches'], A.fmt_usd(st['cost_usd']),
            ('on: at most %d per search' % st['finder_pages']) if st['finder'] else 'off',
            '' if st['key_set'] else ' Set the key on the Mac: bash bin/set-web-key.sh gemini.')
        trail = ('<section class="card"><h2>Trail and ledger</h2><p>Every search and page read is kept 400 days, with its task (the cards above are '
                 'deleted after 30). <a href="%s/searches/trail">Trail</a></p><p class="sub">Questions a task settled are not searched again: '
                 'each matter\'s research ledger is on the trail page.</p></section>') % root
        return '<div class="grid">%s%s<section class="card wide"><h2>Searches</h2><ul class="plain">%s</ul></section></div>' % (status, trail, rows)

    def page_search_card(self, cid):
        root = D().ROOT
        c = self.broker.call('gsearch_card', {'card': cid}, True)
        sources = ''.join('<li><a href="%s" target="_blank" rel="noopener noreferrer">%s</a><div class="sub">%s</div></li>' % (
            esc(s['url']), esc(s.get('title') or s['url']), esc(s['url'])) for s in c['sources']) or '<li class="empty">No sources returned.</li>'
        frame = ('<iframe class="gsuggest" title="Google Search Suggestions" src="%s/searches/%d/suggestions" sandbox="allow-popups '
                 'allow-popups-to-escape-sandbox" referrerpolicy="no-referrer" style="width:100%%;height:120px;border:0"></iframe>') % (root, c['id']) \
            if c['suggestions'] else '<p class="sub">Gemini answered without running a Google search, so there are no suggestions.</p>'
        opened = ''.join('<li>%s</li>' % esc(u) for u in c['opened'])
        head = ('<section class="card wide"><h2>%s</h2><p class="sub">%s · %s · %s%s · kept until %s</p>'
                '<h3>%s</h3><div style="white-space:pre-wrap">%s</div>'
                '<h3>Google Search Suggestions</h3>%s<h3>Sources</h3><ul class="plain">%s</ul>%s'
                '<div class="actions"><button class="small danger" data-post="/searches/forget" data-body=\'{"card": "%s"}\' '
                'data-confirm="Delete this card now? It cannot be brought back.">Delete this card</button></div>'
                '<p class="sub"><a href="%s/searches">All searches</a></p></section>') % (
            esc(c['query']), esc(c['card']), esc(c['when']), esc(c['model']), (' · task ' + esc(c['task'])) if c.get('task') else '',
            esc(c['expires']), 'From Google Search' if c['searched'] else 'Answer (no search was run)', esc(c['answer']), frame, sources,
            ('<h3>Pages the assistant opened from these sources</h3><ul class="plain">%s</ul>' % opened) if opened else '', esc(c['card']), root)
        return '<div class="grid">%s</div>' % head

    def searches_usage_card(self):
        try:
            st = self.broker.call('gsearch_status', {'days': 30}, True)
        except Exception:
            return ''
        return ('<div class="grid"><section class="card"><h2>Google Search (30 days)</h2><p>%d requests · %d searches · about %s</p>'
                '<p class="sub">Charged to the Gemini API key\'s project (its monthly credit first). <a href="%s/searches">Searches</a></p></section></div>') % (
            st['calls'], st['searches'], A.fmt_usd(st['cost_usd']), D().ROOT)

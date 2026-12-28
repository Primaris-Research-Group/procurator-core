"""Direct calls to Anthropic's Messages API, shaped for the model they go to (web 0.59.17, Dec 27 2026).

Claude Sonnet 5.6 and Opus 5.6 (Dec 21) refuse requests that 5.5 took (Anthropic's migration guides, read Dec 27):
  - thinking is always on: "disabled" and token budgets are refused, and what it thinks counts toward max_tokens
  - a forced tool ("answer by calling this tool") is refused; the model may only be told to
  - temperature, top_p and top_k are refused, and a reply cannot be started for it
  - when its earlier thinking is sent back, everything before that thinking must be unchanged; with a header the API drops the part that
    no longer fits instead of refusing the request (our composer and agent builder change their instructions between two steps)

shape() turns a request written for 5.5 into one 5.6 takes. post() sends it, and when 5.6 still refuses it (400, 403, 404) or did not use
the tool it was told to use, the same request goes to the model before it, unshaped: a new model never costs a feature. Other models are
sent exactly what the caller wrote."""
import json
import re
import sys
import urllib.error
import urllib.request

URL = 'https://api.anthropic.com/v1/messages'
SONNET, OPUS = 'claude-sonnet-5-6', 'claude-opus-5-6'
BEFORE = {SONNET: 'claude-sonnet-5-5', OPUS: 'claude-opus-5-5'}
PRICES = {SONNET: (2.0, 10.0), OPUS: (4.0, 20.0), 'claude-sonnet-5-5': (2.0, 10.0), 'claude-opus-5-5': (4.0, 20.0)}      # USD per million tokens
BINDING = 'thinking-binding-controls-2026-08-01'
ROOM = 4000                  # added to max_tokens for the thinking, at low effort


def newer(model):
    return model in BEFORE


def forced_tool(body):
    tc = body.get('tool_choice')
    return tc.get('name') if isinstance(tc, dict) and tc.get('type') == 'tool' else None


def shape(body, effort='low'):
    """The request as its model takes it. The caller's body is not changed."""
    if not newer(body.get('model')):
        return body
    b = {k: v for k, v in body.items() if k not in ('temperature', 'top_p', 'top_k', 'tool_choice', 'thinking')}
    b['thinking'] = {'type': 'adaptive', 'block_binding': {'prefix_mismatch_behavior': 'drop_block'}}
    b['output_config'] = {'effort': effort, **(body.get('output_config') or {})}
    b['max_tokens'] = int(body.get('max_tokens') or 1000) + ROOM
    tc = body.get('tool_choice')
    if isinstance(tc, dict) and tc.get('type') in ('auto', 'none'):
        b['tool_choice'] = tc
    return _told(b, body)


def _told(b, body):
    """A tool that may not be forced is asked for in words."""
    tc, name = body.get('tool_choice'), forced_tool(body)
    if name or (isinstance(tc, dict) and tc.get('type') == 'any'):
        line = 'Answer only by calling the tool %s once. Write no other text.' % name if name else 'Answer only by calling one of the tools. Write no other text.'
        s = body.get('system')
        b['system'] = s + [{'type': 'text', 'text': line}] if isinstance(s, list) else (s + '\n\n' + line if s else line)
    return b


def _send(key, body, timeout, opener, headers):
    h = {'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json', **(headers or {})}
    if newer(body.get('model')):
        h['anthropic-beta'] = ','.join(x for x in (h.get('anthropic-beta'), BINDING) if x)
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers=h)
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _tool_missing(body, out):
    name = forced_tool(body)
    return bool(name) and not any(isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('name') == name and isinstance(b.get('input'), dict) for b in out.get('content') or [])


def post(key, body, timeout=60, effort='low', opener=None, headers=None, log=None):
    """One request, the answer as JSON. The model that answered is in answer['model'] (as Anthropic names it)."""
    model = body.get('model')
    if not newer(model):
        return _send(key, body, timeout, opener, headers)
    try:
        out = _send(key, shape(body, effort), timeout, opener, headers)
        if not _tool_missing(body, out) and out.get('stop_reason') != 'refusal':
            return out
        why = 'refused' if out.get('stop_reason') == 'refusal' else 'did not use the tool'
    except urllib.error.HTTPError as e:
        if e.code not in (400, 403, 404):
            raise
        try:
            why = 'HTTP %d %s' % (e.code, re.sub(r'\s+', ' ', str((json.loads(e.read().decode()).get('error') or {}).get('message') or ''))[:160])
        except Exception:
            why = 'HTTP %d' % e.code
    (log or (lambda m: print(m, file=sys.stderr, flush=True)))('claude: %s %s; the request goes to %s' % (model, why, BEFORE[model]))
    old = {**body, 'model': BEFORE[model]}
    try:
        return _send(key, old, timeout, opener, headers)
    except urllib.error.HTTPError as e:
        if e.code != 400 or not isinstance(body.get('tool_choice'), dict) or body['tool_choice'].get('type') not in ('tool', 'any'):
            raise
    return _send(key, _told({k: v for k, v in old.items() if k != 'tool_choice'}, body), timeout, opener, headers)      # it does not take a forced tool either


def text_of(out):
    return ''.join(b.get('text', '') for b in out.get('content') or [] if isinstance(b, dict) and b.get('type') == 'text')


def cost(out, model=None, default=(2.0, 10.0)):
    u = out.get('usage') or {}
    pin, pout = PRICES.get(out.get('model')) or PRICES.get(model) or default
    return round((u.get('input_tokens', 0) * pin + u.get('output_tokens', 0) * pout) / 1e6, 6)

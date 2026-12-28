"""The shape of a task, read from the owner's own words in code (0.58.5 hotfix 12, Dec 22 2026). No model call.

Why (T-157, Dec 22): "transcribe this email conversation ... take a look at my iCloud correspondence ... fold this into a task
packet ... so I can analyze this further with Codex" was run as research: Document analyst on Sonnet, three Sonnet helpers, a GPT
verifier, a $4.50 budget. Its helpers retyped every email into notes (70 notes, 158,000 characters), the same messages were read by
two helpers, one helper went back two months, and the task cost $5.30. The request asked for no reasoning at all: it asked for
records to be MOVED into a packet. Moving text is code's work; a model only has to find the records and open them.

Two shapes:
  transfer   the request asks to copy, transcribe, export, gather or package the owner's own records (mail, notes, documents) and
             asks PROCURATOR for no analysis, drafting or research of its own. One session on the agent's routine model at low
             effort finds and opens the records; code copies each one in full and builds the packet. No helpers, no verifier.
  analysis   everything else. Runs as before, under the guardrails (workguard.mjs).

Words about what the OWNER (or another app) will do afterwards do not count as a request for analysis: "so I can analyze this
with Codex", "for ChatGPT to review".

0.59.2: the same words in Spanish. A request is read by both sets, so an owner may write either language or mix them; the Spanish
set reads the text without its accents ("envíeme" and "envieme" are the same word).
"""
import re
import unicodedata

SHAPES = ('transfer', 'analysis')
TRANSFER_BUDGET = 0.75           # the cap of a transfer task (the collector of a prepared pack has cost $0.05 to $0.40)
RECORD_CAPS = {'transfer': 30, 'analysis': 60, 'research': 120}
VERIFIER_RECORDS = 8             # new records a verifier may open (it checks; it does not research)
NOTE_POINTER_CHARS = 1200        # a note longer than this may not be a copy of a record

# What the owner, or another app, will do with the result: not a request to PROCURATOR.
PURPOSE = re.compile(
    r"\bso\s+(?:that\s+)?(?:i|we|he|she|they|you and i|codex|chatgpt|chat gpt|claude|gemini|my \w+)\s+(?:can|could|may|will|am able to)\b[^.;\n]*"
    r"|\bfor\s+(?:me|us|codex|chatgpt|chat gpt|claude|gemini|my \w+)\s+to\s+[^.;\n]*"
    r"|\b(?:to|and)\s+(?:analy[sz]e|review|study|work on|go over)\s+(?:this|it|them|that)?\s*(?:further|later|myself)?\s*(?:with|in|on|using)\s+"
    r"(?:codex|chatgpt|chat gpt|claude|gemini|my (?:own )?\w+)[^.;\n]*", re.I)
TRANSFER = re.compile(
    r"\b(?:transcrib\w+|transcription|verbatim|word[- ]for[- ]word|copy|export|compile|collect|gather|assemble|bundle|package"
    r"|pull\s+(?:together|up|out)|fold\s+(?:(?:this|these|that|it|them|all|everything)\s+)*into"
    r"|put\s+(?:(?:this|these|that|it|them|all|everything)\s+)*(?:in|into|together)"
    r"|(?:task|codex|handover|handoff|hand-off|work|research)\s+(?:packet|pack|package)"
    r"|save\s+(?:this|these|them|it|that)\s+(?:as|to|in|into)|(?:show|send|give|get)\s+me\s+(?:the|all|my|those|these|every)"
    r"|list\s+(?:the|all|my|every)|dump|extract\s+the\s+text|full\s+text)\b", re.I)
# 0.59.9 (T-161, Dec 26): "review the guide ... fold it into a personal manual" was run as moving records: Haiku at low effort, no
# reasoning, and the result was an index with "0 of your records in full" where a readable guide was asked for. Writing a manual, a
# guide or a summary from what is read is reasoning, and so is being asked to review, study or learn something. And pages of a
# website are not the owner's records: nothing there can be "copied in full by code".
ANALYSIS = re.compile(
    r"\b(?:review\w*|study|learn\w*|understand\w*|familiar\w*|manual|guide|handbook|primer|overview|cheat\s*sheet|digest|readable|plain[- ]language|in[- ]depth"
    r"|analy[sz]e|analysis|assess\w*|evaluat\w+|advis\w+|advice|recommend\w*|opinion|strateg\w+|argu\w+|draft\w*|write|rewrite|compose"
    r"|reply|respond|answer\s+(?:him|her|them|it)|summar\w+|explain\w*|why|whether|should\s+(?:i|we)|compar\w+|research\w*|investigat\w+"
    r"|find\s+out|determin\w+|timeline|chronolog\w+|interpret\w*|critique|review\s+and|what\s+(?:are|is)\s+my\s+(?:options|chances|rights)"
    r"|what\s+do\s+you\s+think|look\s+up|search\s+the\s+web|online)\b", re.I)
ON_THE_WEB = re.compile(r"\b(?:websites?|web\s*pages?|site|browser|tab|online|link|url|https?://\S+|guidelines?|documentation|help\s+(?:center|pages?)|portal|platform)\b", re.I)
OWN_RECORDS = re.compile(
    r"\b(?:e-?mails?|mail|inbox|messages?|correspond\w+|threads?|conversations?|notes?|records?|documents?|docs?|files?|attachments?|pdfs?"
    r"|transcripts?|letters?|drive|folders?|packets?|texts?|voicemails?|calls?|library|icloud|gmail|outlook)\b", re.I)

# The period the owner named, in days back from today (0 = today only). None: no period in the words.
WINDOWS = (
    (re.compile(r"\b(?:today'?s?|tonight|this\s+(?:morning|afternoon|evening)|from\s+today|earlier\s+today)\b", re.I), 0, 'today'),
    (re.compile(r"\b(?:yesterday'?s?|since\s+yesterday|last\s+night)\b", re.I), 1, 'since yesterday'),
    (re.compile(r"\b(?:this\s+week'?s?|past\s+week|last\s+week|last\s+7\s+days|past\s+7\s+days)\b", re.I), 7, 'the last week'),
    (re.compile(r"\b(?:this\s+month'?s?|past\s+month|last\s+month|last\s+30\s+days|past\s+30\s+days)\b", re.I), 31, 'the last month'),
)
LAST_N = re.compile(r"\b(?:last|past)\s+(\d{1,3})\s+(day|week|month)s?\b", re.I)
ALL_HISTORY = re.compile(r"\b(?:all|entire|whole|full|complete|every)\s+(?:of\s+)?(?:the\s+|my\s+|our\s+)?(?:history|correspond\w+|thread|record|e-?mails?|messages?)\b"
                         r"|\b(?:everything|all\s+time|from\s+the\s+(?:start|beginning)|since\s+the\s+(?:start|beginning)|going\s+back)\b", re.I)

# ---- the same rules in Spanish (0.59.2), read on text without accents
_APPS = r"(?:codex|chatgpt|chat gpt|claude|gemini)"
_ALL_ES = r"(?:(?:esto|estos|estas|eso|esos|esas|todo|todos|todas|lo|los|las)\s+)*"
PURPOSE_ES = re.compile(
    r"\b(?:para\s+que|asi)\s+(?:yo\s+|nosotros\s+|" + _APPS + r"\s+|mi\s+\w+\s+)?(?:pueda|puedo|podamos|podemos|puedan)\b[^.;\n]*"
    r"|\bpara\s+que\s+(?:yo|" + _APPS + r"|mi\s+\w+)\s+[^.;\n]*"
    r"|\b(?:para|y)\s+(?:poder\s+)?(?:analizar|revisar|estudiar|trabajar)(?:lo|la|los|las)?\s+(?:(?:esto|eso|mas|a fondo|despues|luego|yo|mismo|misma)\s+)*(?:con|en)\s+"
    r"(?:" + _APPS + r"|mi\s+(?:propi[oa]\s+)?\w+)[^.;\n]*", re.I)
TRANSFER_ES = re.compile(
    r"\b(?:transcri\w+|palabra\s+por\s+palabra|copi(?:a|ar|e|eme|ame|alo|alos|alas|elo|elos|elas)|export(?:a|ar|e|ame|eme|alo|alos|elos)|compil(?:a|ar|e|ame|eme)"
    r"|recopil(?:a|ar|e|ame|eme)|reun(?:e|a|ir|eme|ame)|junt(?:a|ar|e|ame|eme|alos|elos)|empaquet(?:a|ar|e)"
    r"|(?:pon|ponga|poner|ponlo|pongalo|ponlos|pongalos|mete|meta|meter|metelos|metalos|pasa|pase|pasar|pasalo|paselo|pasalos|paselos)\s+" + _ALL_ES + r"(?:[^.;\n]{0,80}?\s)?(?:en|a)\s+(?:un|una|el|la|este|esta)\s+(?:solo\s+|unico\s+)?(?:paquete|archivo|documento|fichero)"
    r"|paquete\s+(?:de\s+(?:tarea|trabajo)|para\s+" + _APPS + r")"
    r"|(?:muestra|muestre|ensena|ensene|manda|mande|envia|envie|da|de)me\s+(?:el|la|los|las|todo|todos|todas|mis|mi|esos|esas|cada)"
    r"|lista(?:me)?\s+(?:los|las|todos|todas|mis)|liste\s+(?:los|las|todos|todas|mis)|extra(?:e|er|iga)\s+el\s+texto|texto\s+completo)\b", re.I)
ANALYSIS_ES = re.compile(
    r"\b(?:anali[zc]\w+|analisis|evalu\w+|aconsej\w+|consejos?|recom(?:iend|end)\w+|opin\w+|estrateg\w+|argument\w+|redact\w+|escrib\w+|borrador(?:es)?"
    r"|respond\w+|contest\w+|resum\w+|expli[cq]\w+|por\s+que|si\s+(?:debo|debemos|deberia|deberiamos|conviene|me\s+conviene|puedo|podemos)|compar[ae]\w*|investig\w+"
    r"|averigu\w+|determin\w+|linea\s+de\s+tiempo|cronologi\w+|interpret\w+|critic\w+|revis[ae]\w*\s+y|cuales\s+son\s+mis\s+(?:opciones|derechos)"
    r"|que\s+(?:opina|opinas|piensa|piensas|cree|crees)|busc\w+\s+en\s+(?:internet|la\s+web|google)|en\s+linea)\b", re.I)
OWN_RECORDS_ES = re.compile(
    r"\b(?:correos?|mensajes?|correspondencia|hilos?|conversacion(?:es)?|notas?|registros?|documentos?|archivos?|ficheros?|adjuntos?|transcripcion(?:es)?|cartas?"
    r"|carpetas?|paquetes?|textos?|llamadas?|biblioteca|buzon|bandeja)\b", re.I)
WINDOWS_ES = (
    (re.compile(r"\b(?:hoy|esta\s+(?:manana|tarde|noche))\b", re.I), 0, 'today'),
    (re.compile(r"\b(?:ayer|anoche)\b", re.I), 1, 'since yesterday'),
    (re.compile(r"\b(?:esta\s+semana|la\s+semana\s+pasada|(?:la\s+)?ultima\s+semana)\b", re.I), 7, 'the last week'),
    (re.compile(r"\b(?:este\s+mes|(?:el\s+)?mes\s+pasado|(?:el\s+)?ultimo\s+mes)\b", re.I), 31, 'the last month'),
)
LAST_N_ES = re.compile(r"\b(?:ultim[oa]s|pasad[oa]s)\s+(\d{1,3})\s+(dia|semana|mes)(?:es|s)?\b|\b(\d{1,3})\s+(?:ultim[oa]s|pasad[oa]s)\s+(dia|semana|mes)(?:es|s)?\b", re.I)
ALL_ES = re.compile(r"\b(?:tod[oa]s?|enter[oa]|complet[oa]s?)\s+(?:el\s+|la\s+|los\s+|las\s+|mis\s+|mi\s+|nuestra\s+)?(?:historial|correspondencia|hilo|registro|correos?|mensajes?|conversacion)\b"
                    r"|\b(?:desde\s+el\s+(?:principio|inicio|comienzo))\b", re.I)


def plain(text):
    """The text without accents, for the Spanish rules (ñ becomes n)."""
    return ''.join(c for c in unicodedata.normalize('NFD', str(text or '')) if not unicodedata.combining(c))


def own_words(request):
    """The request without what the owner, or another app, will do with the result."""
    return PURPOSE_ES.sub(' ', plain(PURPOSE.sub(' ', str(request or ''))))


def window(request):
    t = str(request or '')
    m = LAST_N.search(t)          # a period the owner named wins over "all my emails"
    if m:
        n = int(m.group(1)) * {'day': 1, 'week': 7, 'month': 31}[m.group(2).lower()]
        return {'days': min(n, 3660), 'words': 'the last %s %s%s' % (m.group(1), m.group(2).lower(), '' if m.group(1) == '1' else 's')}
    es = plain(t)
    m = LAST_N_ES.search(es)
    if m:
        n, unit = int(m.group(1) or m.group(3)), (m.group(2) or m.group(4)).lower()
        days, word = {'dia': (1, 'day'), 'semana': (7, 'week'), 'mes': (31, 'month')}[unit]
        return {'days': min(n * days, 3660), 'words': 'the last %d %s%s' % (n, word, '' if n == 1 else 's')}
    for rx, days, words in WINDOWS:
        if rx.search(t):
            return {'days': days, 'words': words}
    for rx, days, words in WINDOWS_ES:
        if rx.search(es):
            return {'days': days, 'words': words}
    if ALL_HISTORY.search(t) or ALL_ES.search(es):
        return {'days': None, 'words': 'all of it', 'all': True}
    return None


def classify(request, research=False, drafting=False, deep=False, health=False):
    """{'shape', 'why', 'window', 'records_cap'} for one request. research/drafting/deep: the owner's words already read by
    agent_profiles (RESEARCH_RE, DRAFT_RE, DEEP_RE); any of them, or health data, keeps the task an analysis."""
    text = own_words(request)
    win = window(request)
    shape, why = 'analysis', 'the request asks for reasoning'
    moves = TRANSFER.search(text) or TRANSFER_ES.search(text)
    records = OWN_RECORDS.search(text) or OWN_RECORDS_ES.search(text)
    thinks = ANALYSIS.search(text) or ANALYSIS_ES.search(text)
    if health:
        why = 'health work keeps its own rules'
    elif research or drafting or deep:
        why = 'you asked for research, a draft or depth'
    elif moves and records and not thinks and not ON_THE_WEB.search(text):
        shape, why = 'transfer', 'it asks to move your records ("%s"), not to reason about them' % moves.group(0).strip().lower()[:40]
    elif thinks:
        why = 'it asks for reasoning ("%s")' % thinks.group(0).strip().lower()[:30]
    elif not moves:
        why = 'no copy, export or packet words'
    else:
        why = 'it names no records of yours to move'
    cap = RECORD_CAPS['research' if (research or deep) else shape]
    return {'shape': shape, 'why': why, 'window': win, 'records_cap': cap}

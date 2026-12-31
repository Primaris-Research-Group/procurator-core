"""icloud.com in the browser (0.59.20, Dec 27 2026).

Until now every icloud.com address was refused, from the time when it stood for one thing only: iCloud mail, which has tools of its own.
The owner expected his iCloud to work "as an open iCloud page on my PC browser". It does now, under four rules:

  1. On his own Mac or PC only, never in the cloud browser: he signs in there once, by hand, and the sign-in stays in that Chrome.
  2. Reading runs like on any website: Drive, Notes, Reminders, Photos, a search, a download.
  3. Whatever changes something is his card, also in the open browser mode, inside an approved task and under its grants: iCloud saves
     as you type and has no Save button, so typing in a note, ticking a reminder and an icon without a name count as changes.
  4. Find My is looked at, never operated (no sound, no lost mode, no erase). Apple Account pages are read only.

iCloud mail stays with the mail tools. The rules can only raise what the other rules say about a step, never lower it: judge() marks a
step, broker.prepare puts the mark into the plan (and so into its hash), and task_policy asks for the mark first. The words are English
and Spanish; on a page in another language a button is a commit anyway (task_policy.classify_target).
"""
import re
import urllib.parse

HOSTS = ('icloud.com', 'www.icloud.com', 'share.icloud.com')
ACCOUNT_HOSTS = ('account.apple.com', 'appleid.apple.com', 'privacy.apple.com')
SIGNIN_FRAMES = ('idmsa.apple.com', 'appleid.apple.com')      # Apple's own sign-in box inside icloud.com: the sign-in rules judge it
HOME_ONLY = ('iCloud opens only in the owner\'s own Chrome, on their Mac or PC, where they sign in themselves; never in the cloud browser.')
OTHER_HOST = 'Only www.icloud.com and shared iCloud links open in the browser; this icloud.com address is not a page to read.'
NOTE = ('iCloud: reading runs at once (www.icloud.com/iclouddrive, /notes, /reminders, /photos). A change (typing in a note, a tick, New, Delete, Move, Share) is the owner\'s card: '
        'prepare it, send web_browser_review, say it waits. A download reaches their library by itself. Mail: the mail tools. A "Sign In" button instead of their data means signed out: '
        'web_home_signin site=icloud; never type an Apple password or code.')
FIND_NOTE = 'Find My: say where a device is shown, nothing else. Sound, lost mode, erase and remove are the owner\'s own, on their iPhone or here by hand.'
FIND_REFUSAL = 'Find My is only looked at: "%s" is the owner\'s own to press, on their iPhone or at that computer. Nothing was pressed, and no card is offered.'
ACCOUNT_REFUSAL = 'Apple Account pages are read only for the assistant: "%s" is the owner\'s own to do. Nothing was done, and no card is offered.'

CHANGE = re.compile(
    r'\b(?:delete|remove|trash|erase|empty|clear|move|rename|edit|new|add|create|compose|write|share|invite|collaborate|upload|import|restore|recover|'
    r'duplicate|copy\s+link|make\s+a\s+copy|favou?rite|hide|unhide|pin|unpin|lock|unlock|flag|unflag|complete|mark|set|save|change|update|reset|revoke|generate|replace|merge|convert|format|'
    r'checklist|table|attach|insert|undo|redo|manage|stop|leave|turn\s+(?:on|off)|sign\s*out|send|'
    r'eliminar|borrar|quitar|vaciar|mover|renombrar|cambiar|editar|nuev[oa]|agregar|a[ñn]adir|crear|redactar|escribir|compartir|invitar|colaborar|subir|cargar|'
    r'importar|restaurar|recuperar|duplicar|copiar\s+enlace|marcar|ocultar|fijar|bloquear|desbloquear|completar|guardar|reemplazar|combinar|convertir|formato|'
    r'lista\s+de\s+control|tabla|adjuntar|insertar|deshacer|rehacer|gestionar|administrar|dejar|activar|desactivar|cerrar\s+sesi[oó]n|enviar)\b', re.I)
FIND_ACTION = re.compile(r'\b(?:play|sound|ring|lost|notify|activate|directions|contact|reproducir|sonido|perdid[oa]|avisar|notificar|indicaciones)\b', re.I)
VIEW = re.compile(r'\b(?:view|sort(?:ed)?|show|filter|list|grid|icons?|columns?|zoom|ascending|descending|newest|oldest|by\s+(?:name|date|kind|size|title)|'
                  r'ver|vista|ordenar|mostrar|filtr\w+|lista|cuadr[ií]cula|iconos?|por\s+(?:nombre|fecha|tipo|tama[ñn]o|t[ií]tulo))\b', re.I)
ROWS = ('row', 'gridcell', 'cell', 'listitem', 'treeitem', 'article')      # items; an option can also be a line of a menu
TICKS = ('checkbox', 'switch', 'radio', 'menuitemcheckbox', 'menuitemradio')


def _host(url):
    try:
        return (urllib.parse.urlsplit(str(url or '')).hostname or '').lower().rstrip('.')
    except ValueError:
        return ''


def _path(url):
    try:
        return urllib.parse.unquote(urllib.parse.urlsplit(str(url or '')).path).lower()
    except ValueError:
        return ''


def on(url):
    h = _host(url)
    return h == 'icloud.com' or h.endswith('.icloud.com')


def account(url):
    return _host(url) in ACCOUNT_HOSTS


def mail_page(url):
    return on(url) and re.match(r'/(?:mail|applications/mail\w*)(?:/|$)', _path(url)) is not None


def signed_out(snapshot):
    """icloud.com without a sign-in (looked at on Dec 27 2026): every page of it is a heading and one "Sign In" button, no password field."""
    snapshot = snapshot or {}
    return on(snapshot.get('url')) and any(re.fullmatch(r'\s*(?:sign\s*in|iniciar\s+sesi[oó]n)\s*', str(c.get('label') or ''), re.I) is not None
                                           for c in snapshot.get('controls') or [])


def find_page(url):
    return on(url) and re.match(r'/(?:find|applications/find\w*)(?:/|$)', _path(url)) is not None


def note(url):
    """What the assistant is told with a read of this page, or None."""
    if not on(url):
        return None
    return FIND_NOTE if find_page(url) else NOTE


def _space(v):
    return ' '.join(str(v or '').split())


def _name(c):
    label = _space(c.get('label'))
    return '' if re.fullmatch(r'(?i)\W*|(?:button|bot[oó]n|image|icon|icono)', label) else label


def _change(step, search_field):
    """Why this step changes something in iCloud, or None when it only reads, opens, chooses a view or closes."""
    kind, c = step.get('kind'), step.get('control') or {}
    if kind == 'upload':
        return 'puts a file into iCloud'
    if kind == 'hover' or step.get('press') == 'right':
        return None                                # 0.60.0: looking; a menu that opens
    if kind in ('drag', 'slide') or step.get('press') == 'hold':
        return 'moves or changes something in iCloud by a gesture'
    if step.get('at') and not step['at'].get('told') and kind == 'click':
        return 'a press on something the page draws: what it does there cannot be read'
    if kind == 'click_xy':
        return 'a click by position: what it does there cannot be read'
    if kind == 'fill':
        return None if search_field(c) else 'iCloud saves what is typed as it is typed'
    if kind == 'key':
        return None if (step.get('target_class') or {}).get('class') in ('navigate', 'neutral') else 'Enter keeps what was typed'
    label = _name(c)
    if kind == 'select':
        return None if VIEW.search(label) else 'a choice iCloud saves at once'
    if kind != 'click':
        return None
    role, typ = (c.get('role') or '').lower(), (c.get('type') or '').lower()
    if typ in ('checkbox', 'radio') or role in TICKS:
        return None if VIEW.search(label) else 'a tick iCloud saves at once (a reminder done, an item chosen)'
    if not label:
        return 'a control without a name: what it does cannot be read'
    hit = CHANGE.search(label)
    # A row is an item of the owner's, and its label is his own words ("New lease draft", "Move to Tampa.pdf"): opening it is reading.
    # Only a label that begins with an action and is as short as a menu's ("Delete", "Move to…") is one.
    words = len(label.split())
    loose = role == 'option' or (c.get('scripted') and (c.get('tag') or '') not in ('button', 'a', 'input'))
    if hit and (words > 6 or loose or role in ROWS) and not (hit.start() <= 1 and words <= (2 if role in ROWS else 4)):
        return None
    return 'changes something in iCloud: "%s"' % hit.group(0).lower() if hit else None


def judge(step, page_url, search_field):
    """The mark for one prepared step on this page: None, or why it is the owner's card. Raises ValueError for what is never done.

    search_field(control): is this a search box. The open browser mode's own sign-in rule is NOT asked: it takes almost any click on any
    page for a sign-in step. Apple's sign-in box is a frame from Apple's address, and only that is left to the sign-in rules."""
    if step.get('kind') == 'navigate':
        return None
    if account(page_url):
        why = _change(step, search_field)
        if why:
            raise ValueError(ACCOUNT_REFUSAL % (_name(step.get('control') or {}) or step.get('kind') or 'this')[:60])
        return None
    if not on(page_url) or _host(((step.get('control') or {}).get('frame') or {}).get('origin')) in SIGNIN_FRAMES:
        return None
    why = _change(step, search_field)
    if find_page(page_url):
        label = _name(step.get('control') or {})
        if why or FIND_ACTION.search(label):
            raise ValueError(FIND_REFUSAL % (label or step.get('description') or 'this')[:60])
        return None
    return why

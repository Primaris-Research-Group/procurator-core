"""Find My: the owner looks for their own device, or makes it play a sound, on Apple's own page. PROCURATOR only shows the way.

  find_my(action, lang)         the steps and Apple's address; {'status': 'denied'} for anything but the two actions and two languages
  card(action, lang)            (text, rows): the owner's card with its one link button, or None
  deliver(send, action, lang)   puts that card in the owner's private chat; send is the broker's own send_with_buttons
  outcome(action, said)         what is known afterwards: only what the owner said, as one of the words in SAY

The address is fixed: nothing a caller gives becomes part of it. Nothing here opens it, and there is no port to Find My to give this module.
So 'verified' is always False and no word here means "found" or "played" on PROCURATOR's own account. outcome() takes one word and no text,
because a place, a code, a screenshot or a device's name has no use here. Whatever wires it up passes only what the owner answered in their
own private channel, never what the model or a page says; the same goes for send.
"""
URL = 'https://www.icloud.com/find'
ACTIONS = ('locate', 'play_sound')
LANGS = ('en', 'es')

OPEN = ('1. On your phone, open the Find My app, or open the link below in your browser. On a computer, use a Chrome window of your own, not the one PROCURATOR uses. Sign in to Apple yourself.\n'
        '2. In the list of devices, choose one of your own.\n',
        '1. En su teléfono, abra la app Buscar, o abra el enlace de abajo en su navegador. En una computadora, use una ventana de Chrome suya, no la que usa PROCURATOR. Inicie usted la sesión en Apple.\n'
        '2. En la lista de dispositivos, elija uno suyo.\n')
STEPS = {
    'locate': ('3. Look at the map and at the time shown with the device. A recent time is where it is now. An older time, or "Offline", means the last known place, and it may have moved since. Sometimes no place is shown at all.',
               '3. Mire el mapa y la hora que aparece con el dispositivo. Una hora reciente indica dónde está ahora. Una hora anterior, o «Sin conexión», indica el último lugar conocido, y puede que ya no esté allí. A veces no aparece ningún lugar.'),
    'play_sound': ('3. Check that it is the right device and whether it is online or offline.\n'
                   '4. Press Play Sound yourself, once. If the device is offline, the sound may play later, when it connects again.',
                   '3. Compruebe que es el dispositivo correcto y si está en línea o sin conexión.\n'
                   '4. Pulse usted Reproducir sonido, una sola vez. Si el dispositivo está sin conexión, el sonido puede sonar más tarde, cuando vuelva a conectarse.')}
TITLE = {'locate': ('📍 Find your device with Find My', '📍 Encuentre su dispositivo con Buscar'),
         'play_sound': ('🔔 Play a sound on your device with Find My', '🔔 Haga sonar su dispositivo con Buscar')}
FOOT = ('PROCURATOR has not opened Find My and cannot see it. Nothing has been done yet: this waits for you.\n'
        'Afterwards you can say here how it went: done, offline or cancelled. Do not send codes, places, screenshots or your list of devices.',
        'PROCURATOR no ha abierto Buscar y no puede verlo. Todavía no se ha hecho nada: esto queda en sus manos.\n'
        'Después puede decir aquí cómo fue: hecho, sin conexión o cancelado. No envíe códigos, lugares, capturas de pantalla ni su lista de dispositivos.')
BUTTON = ('Open Find My at Apple', 'Abrir Buscar en Apple')

SAY = {
    'pending': {a: ('The steps are with the owner. Nothing is known yet: PROCURATOR cannot see Find My.',
                    'El propietario tiene los pasos. Todavía no se sabe nada: PROCURATOR no puede ver Buscar.') for a in ACTIONS},
    'offline': {'locate': ('The owner said the device is offline. A place shown in Find My is the last known one, not where it is now.',
                           'El propietario dijo que el dispositivo está sin conexión. El lugar que muestra Buscar es el último conocido, no el actual.'),
                'play_sound': ('The owner said the device is offline. If they pressed Play Sound, it may still sound when the device connects again. Do not suggest pressing it again.',
                               'El propietario dijo que el dispositivo está sin conexión. Si pulsó Reproducir sonido, aún puede sonar cuando el dispositivo vuelva a conectarse. No sugiera pulsarlo otra vez.')},
    'cancelled': {'locate': ('The owner cancelled. PROCURATOR did nothing in Find My.', 'El propietario canceló. PROCURATOR no hizo nada en Buscar.'),
                  'play_sound': ('The owner cancelled. PROCURATOR did nothing in Find My. If Play Sound was already pressed, this does not stop it.',
                                 'El propietario canceló. PROCURATOR no hizo nada en Buscar. Si ya se pulsó Reproducir sonido, esto no lo detiene.')},
    'owner_reported': {'locate': ('The owner said they saw the device in Find My. PROCURATOR has not checked it.',
                                  'El propietario dijo que vio el dispositivo en Buscar. PROCURATOR no lo ha comprobado.'),
                       'play_sound': ('The owner said they pressed Play Sound. PROCURATOR has not checked that it sounded.',
                                      'El propietario dijo que pulsó Reproducir sonido. PROCURATOR no ha comprobado que sonara.')},
    'unconfirmed': {a: ('It is not certain that the steps reached the owner. Ask whether they see them before sending them again.',
                        'No es seguro que los pasos llegaran al propietario. Pregunte si los ve antes de enviarlos otra vez.') for a in ACTIONS}}
REPORTS = ('pending', 'offline', 'cancelled', 'owner_reported')      # 'unconfirmed' is deliver's own, never something the owner says


def _known(value, allowed):
    return isinstance(value, str) and value in allowed


def find_my(action, lang):
    if not _known(action, ACTIONS) or not _known(lang, LANGS):
        return {'status': 'denied'}
    i = LANGS.index(lang)
    return {'status': 'handoff', 'url': URL, 'instructions': OPEN[i] + STEPS[action][i], 'action': action}


def card(action, lang):
    r = find_my(action, lang)
    if r['status'] != 'handoff':
        return None
    i = LANGS.index(lang)                                    # the address is in the text too: a chat without buttons still has it
    return '\n\n'.join((TITLE[action][i], r['instructions'], r['url'], FOOT[i])), [[{'text': BUTTON[i], 'url': r['url']}]]


def _answer(action, status):
    en, es = SAY[status][action]
    return {'status': status, 'action': action, 'verified': False, 'say': {'en': en, 'es': es}}


def deliver(send, action, lang):
    """The answer holds neither the link nor the steps: those are the owner's. A failed send is not repeated, since it may have arrived."""
    made = card(action, lang)
    if made is None:
        return {'status': 'denied'}
    try:
        send(*made)
    except Exception:                                        # the reason may name the chat or its token
        return _answer(action, 'unconfirmed')
    return _answer(action, 'pending')


def outcome(action, said):
    if not _known(action, ACTIONS) or not _known(said, REPORTS):
        return {'status': 'denied'}
    return _answer(action, said)

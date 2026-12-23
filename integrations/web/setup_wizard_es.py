"""The setup page in Spanish (0.58.7). Each pair is a piece of setup_wizard.PAGE exactly as it is written there and its
Spanish. page_es() replaces them one by one; test_language.py fails when a piece is no longer found (the English changed and
the Spanish must follow), so the two pages cannot drift apart silently. Commands, addresses and codes are not in the list."""

PIECES = [
    ('<html lang="en">', '<html lang="es">'),
    ('<title>Set up PROCURATOR</title>', '<title>Configurar PROCURATOR</title>'),
    ('<b>PROCURATOR</b><span>setup</span>', '<b>PROCURATOR</b><span>configuración</span>'),
    ('<div class="kicker">First run</div>', '<div class="kicker">Primer uso</div>'),
    ("<h1>Four steps and you're done.</h1>", '<h1>Cuatro pasos y listo.</h1>'),
    ('About ten minutes. Keep your phone nearby: step 3 happens in Telegram, and step 4 puts your passkey on it. Nothing you paste here is shown again or sent anywhere except to check it.',
     'Unos diez minutos. Tenga su teléfono a mano: el paso 3 ocurre en Telegram, y el paso 4 guarda en él su llave de acceso. Nada de lo que pegue aquí se vuelve a mostrar ni se envía a ningún lado, salvo para comprobarlo.'),
    ('</span>Your AI model key</h2>', '</span>Su clave del modelo de IA</h2>'),
    ('<li>Open <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener">console.anthropic.com › API keys</a> (make an account and add a payment method if it asks).</li>',
     '<li>Abra <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener">console.anthropic.com › API keys</a> (cree una cuenta y añada un método de pago si se lo pide).</li>'),
    ('<li>Press <b>Create key</b>, name it "PROCURATOR", and copy it. It starts with <code>sk-ant-</code>.</li>',
     '<li>Pulse <b>Create key</b>, póngale el nombre "PROCURATOR" y cópiela. Empieza con <code>sk-ant-</code>.</li>'),
    ('<label for="key">Anthropic API key</label>', '<label for="key">Clave de API de Anthropic</label>'),
    ('<button id="b1">Check and save</button>', '<button id="b1">Comprobar y guardar</button>'),
    ('</span>Your Telegram bot</h2>', '</span>Su bot de Telegram</h2>'),
    ("<li>On your phone, install <b>Telegram</b> if you don't have it, then open <a href=\"https://t.me/BotFather\" target=\"_blank\" rel=\"noopener\">@BotFather</a>.</li>",
     '<li>En su teléfono, instale <b>Telegram</b> si no lo tiene, y luego abra <a href="https://t.me/BotFather" target="_blank" rel="noopener">@BotFather</a>.</li>'),
    ('<li>Send <code>/newbot</code>. Give it any name (e.g. "My Assistant"), then a username that ends in <b>bot</b> (e.g. <code>alex_assistant_bot</code>).</li>',
     '<li>Envíe <code>/newbot</code>. Póngale cualquier nombre (por ejemplo, "Mi Asistente") y luego un nombre de usuario que termine en <b>bot</b> (por ejemplo, <code>alex_asistente_bot</code>).</li>'),
    ('<li>BotFather replies with a token like <code>123456789:AA…</code>. Copy it (tap and hold), and paste it here. Using a computer? Telegram Desktop or web.telegram.org works too.</li>',
     '<li>BotFather responde con un token como <code>123456789:AA…</code>. Cópielo (mantenga pulsado) y péguelo aquí. ¿Usa una computadora? También sirven Telegram Desktop o web.telegram.org.</li>'),
    ('<label for="tok">Bot token</label>', '<label for="tok">Token del bot</label>'),
    ('<button id="b2">Check bot</button>', '<button id="b2">Comprobar bot</button>'),
    ('</span>Connect your phone</h2>', '</span>Conecte su teléfono</h2>'),
    ('Do this <b>on your phone</b>, where you have Telegram. Your bot opens: press <b>Start</b>. Then this page asks if it is you. The person you confirm here becomes the only one the assistant listens to.',
     'Hágalo <b>en su teléfono</b>, donde tiene Telegram. Se abre su bot: pulse <b>Iniciar</b> (Start). Después, esta página le pregunta si es usted. La persona que confirme aquí será la única a la que el asistente obedece.'),
    ("<b>Scan this with your phone's camera</b>, then press Start in Telegram.", '<b>Escanee esto con la cámara de su teléfono</b> y pulse Iniciar en Telegram.'),
    ('Is Telegram installed on this computer? <a href="#" id="plink2" target="_blank" rel="noopener">Open my bot here</a>. If nothing happens, it is not installed: use your phone.',
     '¿Tiene Telegram instalado en esta computadora? <a href="#" id="plink2" target="_blank" rel="noopener">Abrir mi bot aquí</a>. Si no pasa nada, no está instalado: use su teléfono.'),
    ('<button id="b3">Get my link</button>', '<button id="b3">Obtener mi enlace</button>'),
    ('>Open my bot in Telegram</a>', '>Abrir mi bot en Telegram</a>'),
    ('If the link does not open: in Telegram, search for <b id="pbot"></b> and send it exactly this: ',
     'Si el enlace no se abre: en Telegram, busque <b id="pbot"></b> y envíele exactamente esto: '),
    ('<b>Is this you?</b> This Telegram account pressed Start:', '<b>¿Es usted?</b> Esta cuenta de Telegram pulsó Iniciar:'),
    ("If the name or the picture is someone else's, press No. A new phone number that another person used before can open that person's Telegram account.",
     'Si el nombre o la foto son de otra persona, pulse No. Un número de teléfono nuevo que antes usó otra persona puede abrir la cuenta de Telegram de esa persona.'),
    ('<button id="byes">Yes, this is me</button>', '<button id="byes">Sí, soy yo</button>'),
    ('<button id="bno" class="btn2">No, this is not me</button>', '<button id="bno" class="btn2">No, no soy yo</button>'),
    ('<span id="pstate">Waiting for you to press Start…</span>', '<span id="pstate">Esperando a que pulse Iniciar…</span>'),
    ('</span>Your passkey</h2>', '</span>Su llave de acceso</h2>'),
    ('A passkey (Face ID, a fingerprint or your screen lock) signs you in to your dashboard and approves the sign-ins your assistant makes from your vault. <b>Create it on the phone you will sign in with.</b> A passkey lives on the device, and in the password manager, where it was made: one made on a computer is not offered on your phone.',
     'Una llave de acceso (Face ID, huella o el bloqueo de pantalla) le permite entrar a su panel y aprobar los inicios de sesión que su asistente hace desde su bóveda. <b>Créela en el teléfono con el que va a iniciar sesión.</b> Una llave de acceso vive en el dispositivo, y en el gestor de contraseñas, donde se creó: una creada en una computadora no se ofrece en su teléfono.'),
    ('<button id="b4">Make my passkey link</button>', '<button id="b4">Crear mi enlace de llave de acceso</button>'),
    ('>Create my passkey on this device</a>', '>Crear mi llave de acceso en este dispositivo</a>'),
    ("On a computer? Scan this with your phone's camera instead, and create the passkey on the phone.", '¿En una computadora? Mejor escanee esto con la cámara de su teléfono y cree la llave de acceso en el teléfono.'),
    ('The link works once, for 10 minutes. Open it in Chrome or Safari, not inside Telegram. <a href="#" id="pkagain">Make a new link</a>',
     'El enlace sirve una vez, durante 10 minutos. Ábralo en Chrome o Safari, no dentro de Telegram. <a href="#" id="pkagain">Crear un enlace nuevo</a>'),
    ('<b class="ok">Your passkey is on file.</b> You were shown recovery codes with it: keep them somewhere only you can open.',
     '<b class="ok">Su llave de acceso quedó registrada.</b> Junto con ella se le mostraron códigos de recuperación: guárdelos donde solo usted pueda abrirlos.'),
    ('<b>One step left.</b> Your assistant already answers in Telegram, but without a passkey you cannot sign in to your dashboard from a new device or approve anything from your vault.',
     '<b>Falta un paso.</b> Su asistente ya responde en Telegram, pero sin una llave de acceso no puede entrar a su panel desde un dispositivo nuevo ni aprobar nada de su bóveda.'),
    ('No phone with you? <a href="#" id="pkskip">Finish without a passkey</a>. You can make it later: on the server, <code>sudo procurator passkey-link</code> gives you a new link.',
     '¿No tiene su teléfono a mano? <a href="#" id="pkskip">Terminar sin llave de acceso</a>. Puede crearla más tarde: en el servidor, <code>sudo procurator passkey-link</code> le da un enlace nuevo.'),
    ('<b>You still have no passkey.</b> Your dashboard and your vault need it. When you are ready, run this on the server: ',
     '<b>Todavía no tiene una llave de acceso.</b> Su panel y su bóveda la necesitan. Cuando pueda, ejecute esto en el servidor: '),
    ("</span>You're set up</h2>", '</span>Todo listo</h2>'),
    ('<p class="sub" id="donetext">Your assistant just messaged you on Telegram.</p>', '<p class="sub" id="donetext">Su asistente acaba de escribirle por Telegram.</p>'),
    ('Say hi to it there: it asks a few quick questions — what to call you, he/she/they, and what you want help with.',
     'Salúdelo allí: le hará unas preguntas rápidas — cómo llamarle, cómo referirse a usted y en qué quiere ayuda.'),
    ('>Next: connect your Apple and Google accounts</a>', '>Siguiente: conecte sus cuentas de Apple y Google</a>'),
    ('That opens your dashboard. Later, send <code>/panel</code> to your bot whenever you want it again.', 'Eso abre su panel. Más adelante, envíe <code>/panel</code> a su bot cuando quiera volver a abrirlo.'),
    # the page's script
    ("msg(mid,'Checking…',true)", "msg(mid,'Comprobando…',true)"),
    ("j.error||'That did not work.'", "j.error||'Eso no funcionó.'"),
    ("'The server did not answer. Check your connection and try again.'", "'El servidor no respondió. Revise su conexión e inténtelo de nuevo.'"),
    ("msg('m1','Saved and working.',true)", "msg('m1','Guardada y funcionando.',true)"),
    ("msg('m2','Found your bot: '+s.bot,true)", "msg('m2','Encontré su bot: '+s.bot,true)"),
    ("'Paired'+(s.owner?' with '+s.owner:'')+'. Finishing — restarting your assistant (about a minute)…'", "'Vinculado'+(s.owner?' con '+s.owner:'')+'. Terminando — reiniciando su asistente (cerca de un minuto)…'"),
    ("$('b3').textContent='Try again'", "$('b3').textContent='Intentar de nuevo'"),
    ("$('b3').textContent='Get a new link'", "$('b3').textContent='Obtener un enlace nuevo'"),
    ("'Nothing was connected. Open the new link with your own Telegram account.'", "'No se conectó nada. Abra el enlace nuevo con su propia cuenta de Telegram.'"),
    ("'(no name)'", "'(sin nombre)'"),
    ("'(no username)'", "'(sin nombre de usuario)'"),
    ("'Your assistant just messaged you on Telegram. Send /panel there for your dashboard.'", "'Su asistente acaba de escribirle por Telegram. Envíe /panel allí para abrir su panel.'"),
    ("'Welcome, '+s.owner+'. Your assistant just messaged you on Telegram.'", "'Bienvenido(a), '+s.owner+'. Su asistente acaba de escribirle por Telegram.'"),
    ("'This page has made all the passkey links it can. On the server, run: sudo procurator passkey-link'", "'Esta página ya creó todos los enlaces de llave de acceso que puede. En el servidor, ejecute: sudo procurator passkey-link'"),
]

HELLO = {'en': 'PROCURATOR is set up and you are its owner. Say hi and I will ask a few quick questions (about two '
               'minutes) so I know what to call you and how I can help. Send /panel any time for your dashboard.',
         'es': 'PROCURATOR está configurado y usted es su propietario. Salúdeme y le haré unas preguntas rápidas (unos dos '
               'minutos) para saber cómo llamarle y en qué puedo ayudarle. Envíe /panel cuando quiera para abrir su panel. '
               'Para cambiar de idioma: /language en'}


def page_es(page):
    """The Spanish page, and the pieces that were not found in the English one (none, when the two are in step)."""
    missing = []
    for en, es in PIECES:
        if en not in page:
            missing.append(en)
            continue
        page = page.replace(en, es)
    return page, missing

'use strict';
// 1.9.2: a Spanish twin of every sign-in test page. The tests in vault_*.test.cjs hold pages, what is pressed on them and what must
// come out. A twin is the same test file with every word a person would see in Spanish: the page, the label the owner chooses, the label
// the answer must carry. Nothing else changes, so a Spanish page passes only by giving the English page's result.
//
// The Spanish was written as sites write it, without looking at the phrase table (web/signin_words.json), in two ways: `a` speaks as
// sites in Spain do (tú), `b` as sites in Latin America do (usted, celular, ingresar). A page word with no Spanish here is an error,
// not an English page passed off as a Spanish one.
//   node integrations/browser-worker/spanish_twins.cjs OUT_DIR [a|b]      writes OUT_DIR/*.test.cjs
const fs = require('node:fs'), path = require('node:path');
const FILES = ['vault_navigation', 'vault_1_7_4', 'vault_1_7_5', 'vault_1_7_9', 'vault_1_7_10', 'vault_1_7_12', 'vault_1_7_13', 'vault_1_7_14', 'vault_1_7_18', 'vault_1_7_27', 'vault_1_9_0_google'];

// [English, Spain, Latin America] (one Spanish text: the same in both)
const SAY = [
  // signing in
  ['Sign in', 'Iniciar sesión', 'Ingresar'], ['Sign In', 'Iniciar sesión', 'Ingresar'], ['Log in', 'Entrar', 'Iniciar sesión'], ['Log In', 'Acceder', 'Iniciar sesión'], ['Login', 'Acceder', 'Ingresar'],
  ['Login now', 'Inicia sesión ahora', 'Ingresar ahora'], ['Sign In / Register', 'Iniciar sesión / Registrarse', 'Ingresar / Registrarse'],
  ['Sign in or create account', 'Inicia sesión o crea una cuenta', 'Ingrese o cree una cuenta'], ['Sign in to your account', 'Inicia sesión en tu cuenta', 'Ingrese a su cuenta'],
  ['Already have an account?', '¿Ya tienes una cuenta?', '¿Ya tiene cuenta?'], ['Welcome back', 'Bienvenido de nuevo', 'Bienvenido de vuelta'], ['Back to sign in', 'Volver al inicio de sesión', 'Regresar al inicio de sesión'],
  ['Log in or sign up to apply', 'Inicia sesión o regístrate para enviar tu solicitud', 'Ingrese o regístrese para postularse'],
  ['Log in with the Larkspur account', 'Iniciar sesión con la cuenta Larkspur', 'Ingresar con la cuenta Larkspur'],
  ['Pay a bill without logging in', 'Pagar una factura sin iniciar sesión', 'Pagar una factura sin ingresar'], ['Sign up today', 'Regístrate hoy', 'Regístrese hoy'],
  ['Sign in with Google Button', 'Botón Iniciar sesión con Google'], ['Sign in with Google', 'Iniciar sesión con Google', 'Ingresar con Google'], ['Continue with Google', 'Continuar con Google', 'Continuar con su cuenta de Google'],
  ['Continue with Apple', 'Continuar con Apple'], ['Continue with Facebook', 'Continuar con Facebook'], ['Continue with email', 'Continuar con el correo electrónico', 'Continuar con correo'],
  ['Login with Apple', 'Acceder con Apple', 'Ingresar con Apple'], ['Login with Google', 'Acceder con Google', 'Ingresar con Google'], ['Join with Google', 'Registrarse con Google', 'Regístrese con Google'],
  ['Sign in to Example', 'Inicia sesión en Example', 'Ingrese a Example'], ['Sign in - Google Accounts', 'Iniciar sesión - Cuentas de Google'], ['Signing you in', 'Iniciando sesión'], ['Signing in…', 'Iniciando sesión…'],
  // accounts
  ['Create account', 'Crear cuenta', 'Crear una cuenta'], ['Create one!', '¡Crea una!', '¡Cree una!'], ['Continue to create Account', 'Continuar con el registro', 'Continuar con su registro'], ['Join ALDI', 'Únete a ALDI', 'Regístrese en ALDI'], ['Join', 'Registro'],
  ['Your account', 'Tu cuenta', 'Su cuenta'], ['My Account', 'Mi cuenta'], ['My account', 'Mi cuenta'], ['Sign out', 'Cerrar sesión'], ['Log out', 'Cerrar sesión', 'Cerrar la sesión'], ['Log Out', 'Cerrar sesión', 'Cierre de sesión'],
  ['Hi Owner', 'Hola, Owner'], ['Use another account', 'Usar otra cuenta'], ['Choose an account', 'Elige una cuenta', 'Seleccione una cuenta'], ['to continue to Example', 'para ir a Example'],
  // boxes
  ['Email address', 'Correo electrónico'], ['Email Address', 'Correo electrónico', 'Dirección de correo'], ['Email', 'Correo electrónico', 'Correo'], ['Work email', 'Correo del trabajo', 'Correo corporativo'],
  ['Password', 'Contraseña', 'Clave'], ['Username', 'Nombre de usuario', 'Usuario'], ['User ID', 'Usuario', 'Código de usuario'], ['Show password', 'Mostrar contraseña', 'Mostrar clave'],
  ['Phone number or email', 'Número de teléfono o correo electrónico', 'Celular o correo'], ['Email or mobile number', 'Correo electrónico o número de móvil', 'Correo o número de celular'], ['Email or username', 'Correo electrónico o nombre de usuario', 'Correo o usuario'],
  ['Email, phone, or Skype', 'Correo electrónico, teléfono o Skype'], ['Email, verified username or SSO code', 'Correo electrónico, nombre de usuario verificado o código SSO', 'Correo, usuario verificado o código SSO'],
  ['Username, verified email address, or SSO code', 'Nombre de usuario, correo electrónico verificado o código SSO', 'Usuario, correo verificado o código SSO'],
  ['Choose a password', 'Elige una contraseña', 'Elija una clave'], ['Confirm your password to continue', 'Confirma tu contraseña para continuar', 'Confirme su clave para continuar'], ['Forgot your password?', '¿Has olvidado tu contraseña?', '¿Olvidó su clave?'],
  ['Keep me signed in', 'Mantener la sesión iniciada', 'Mantenerme conectado'], ['Remember me', 'Recuérdame', 'Recordarme'], ['Search products, recipes, and more', 'Busca productos, recetas y más', 'Buscar productos y recetas'],
  ['What can we help you find?', '¿Qué estás buscando?', '¿Qué desea buscar?'], ['Search', 'Buscar'],
  ["Enter website. This input is for robots only, do not enter if you're human.", 'Introduce el sitio web. Este campo es solo para robots; no escribas nada si eres una persona.', 'Ingrese el sitio web. Este campo es solo para robots; no escriba nada si es una persona.'],
  // buttons
  ['Continue', 'Continuar'], ['Next', 'Siguiente'], ['Submit', 'Enviar'], ['Verify', 'Verificar', 'Validar'], ['Confirm', 'Confirmar'], ['Cancel', 'Cancelar'], ['Close', 'Cerrar'], ['Edit', 'Editar'], ['Yes', 'Sí'], ['No', 'No'], ['Not now', 'Ahora no', 'Por ahora no'], ['Help', 'Ayuda'],
  // the way in
  ['Choose how to sign in', 'Elige cómo iniciar sesión', 'Seleccione cómo desea ingresar'], ['How would you like to sign in?', '¿Cómo quieres iniciar sesión?', '¿Cómo desea ingresar?'], ['Use password', 'Usar contraseña', 'Usar mi clave'], ['Use your account password', 'Usa la contraseña de tu cuenta', 'Use la clave de su cuenta'],
  ['Send a code', 'Enviar un código', 'Recibir un código'], ['Sign in with a passkey', 'Iniciar sesión con una llave de acceso', 'Ingresar con una llave de acceso'], ['Try another way', 'Probar otro método', 'Intentar de otra manera'], ['Try a different method', 'Probar con otro método'],
  ['Sign in another way', 'Iniciar sesión de otra forma', 'Ingresar de otra manera'], ['Other options', 'Otras opciones'], ['Use a passkey instead', 'Usar una llave de acceso', 'Usar llave de acceso'], ['Use a passkey', 'Usar una llave de acceso', 'Usar llave de acceso'],
  ["Use your passkey to confirm it's really you", 'Usa tu llave de acceso para confirmar que eres tú', 'Use su llave de acceso para confirmar que es usted'], ['Your device will ask for your fingerprint, face or screen lock.', 'Tu dispositivo te pedirá tu huella digital, tu rostro o el bloqueo de pantalla.'], ['Passkey', 'Llave de acceso'],
  // codes
  ['How would you like to receive the code?', '¿Cómo quieres recibir el código?', '¿Cómo desea recibir el código?'], ['Text to my phone', 'Enviar un SMS a mi teléfono', 'Mensaje de texto a mi celular'], ['Send to my email', 'Enviar a mi correo electrónico', 'Enviar a mi correo'],
  ['Send a notification to my app', 'Enviar una notificación a mi aplicación', 'Enviar una notificación a mi app'], ['Send notification', 'Enviar notificación', 'Enviar una notificación'], ['Send code via:', 'Enviar el código por:', 'Enviar código por:'], ['Send code', 'Enviar código', 'Enviar el código'],
  ['Select how you want to verify', 'Selecciona cómo quieres verificar tu identidad', 'Seleccione cómo desea verificar su identidad'], ['How would you like to verify?', '¿Cómo quieres verificar tu identidad?', '¿Cómo desea verificarse?'],
  ['Choose how you want to receive your code', 'Elige cómo quieres recibir el código', 'Elija cómo desea recibir su código'], ['Choose a method', 'Elige un método', 'Seleccione un método'], ['Where should we send your code?', '¿Adónde te enviamos el código?', '¿Dónde desea recibir el código?'],
  ['Which number should we text?', '¿A qué número te enviamos el SMS?', '¿A qué número desea que enviemos el mensaje?'], ['Text a code to (***) ***-4417', 'Enviar un código por SMS al (***) ***-4417', 'Enviar código por mensaje de texto al (***) ***-4417'], ['Email a code to j***@example.com', 'Enviar un código por correo a j***@example.com', 'Enviar código al correo j***@example.com'],
  ['Text me a code', 'Enviarme un código por SMS', 'Recibir un código por mensaje de texto'], ['We will text a code to the phone ending 4970', 'Te enviaremos un código por SMS al teléfono acabado en 4970', 'Le enviaremos un código al celular terminado en 4970'],
  ['Text (***) ***-4417', 'SMS al (***) ***-4417', 'Mensaje de texto al (***) ***-4417'], ['Email j***@example.com', 'Correo electrónico j***@example.com', 'Correo j***@example.com'], ['Text ***-4417', 'SMS ***-4417', 'Mensaje de texto ***-4417'], ['Call ***-4417', 'Llamada ***-4417', 'Llamar al ***-4417'],
  ['Text (XXX-XXX-0142)', 'SMS (XXX-XXX-0142)', 'Mensaje de texto (XXX-XXX-0142)'], ['Email (j***@example.com)', 'Correo electrónico (j***@example.com)', 'Correo (j***@example.com)'], ['Number ending in 4417', 'Número acabado en 4417', 'Número terminado en 4417'], ['Number ending in 0199', 'Número acabado en 0199', 'Número terminado en 0199'],
  ['Text message', 'Mensaje de texto', 'SMS'], ['Message and data rates may apply.', 'Se pueden aplicar tarifas de mensajes y datos.'], ['Learn more about text messages', 'Más información sobre los mensajes de texto'], ['Learn more', 'Más información', 'Saber más'],
  ['You will now be required to enter a one-time use security code to verify your identity.', 'Ahora tendrás que introducir un código de seguridad de un solo uso para verificar tu identidad.', 'A continuación deberá ingresar un código de seguridad de un solo uso para verificar su identidad.'],
  ['Enter the code we sent', 'Introduce el código que te hemos enviado', 'Ingrese el código que le enviamos'], ['Enter your code', 'Introduce tu código', 'Ingrese su código'], ['Enter the code', 'Introduce el código', 'Ingrese el código'], ['Enter code', 'Introducir código', 'Ingresar código'], ['Code', 'Código'],
  ['Remember verification on this device', 'Recordar la verificación en este dispositivo', 'Recordar este dispositivo'], ["Don't remember this device", 'No recordar este dispositivo'], ['Remember this device', 'Recordar este dispositivo', 'Recordar este equipo'],
  // who are you
  ['Please verify your identity', 'Verifica tu identidad', 'Por favor, verifique su identidad'], ['Verify your identity', 'Verifica tu identidad', 'Verifique su identidad'], ["Let's make sure it's you.", 'Queremos asegurarnos de que eres tú.', 'Asegurémonos de que es usted.'], ["Let's make sure it's you", 'Queremos asegurarnos de que eres tú', 'Asegurémonos de que es usted'],
  ["Verify it's you", 'Verifica que eres tú', 'Verifique que es usted'], ["Confirm it's you", 'Confirma que eres tú', 'Confirme que es usted'], ["Looks like you're using a new device or your activity requires verification.", 'Parece que usas un dispositivo nuevo o que tu actividad necesita una verificación.', 'Parece que usa un dispositivo nuevo o que su actividad requiere una verificación.'],
  ["Looks like you're using a new device.", 'Parece que usas un dispositivo nuevo.', 'Parece que está usando un dispositivo nuevo.'], ['2-Step Verification', 'Verificación en dos pasos', 'Verificación en 2 pasos'], ['Extra Security', 'Seguridad adicional'],
  // on the phone
  ['Check your phone', 'Revisa tu teléfono', 'Revise su celular'], ['We sent a notification to your app. Tap Yes to approve the sign-in.', 'Hemos enviado una notificación a tu aplicación. Toca Sí para aprobar el inicio de sesión.', 'Enviamos una notificación a su aplicación. Toque Sí para aprobar el ingreso.'],
  ['We sent a request to your phone. Approve it to sign in.', 'Hemos enviado una solicitud a tu teléfono. Apruébala para iniciar sesión.', 'Enviamos una solicitud a su teléfono. Apruébela para ingresar.'], ['We sent a notification to your device. Approve the sign-in to continue.', 'Hemos enviado una notificación a tu dispositivo. Aprueba el inicio de sesión para continuar.', 'Enviamos una notificación a su dispositivo. Apruebe el inicio de sesión para continuar.'],
  ["We sent a notification to your phone. Tap Yes on the notification to verify it's you.", 'Te hemos enviado una notificación al teléfono. Toca Sí en la notificación para verificar que eres tú.', 'Enviamos una notificación a su teléfono. Toque Sí en la notificación para verificar que es usted.'],
  ["We didn't hear from you", 'No hemos recibido tu respuesta', 'No recibimos respuesta'], ['We sent a sign-in request to your phone and got no answer.', 'Hemos enviado una solicitud de inicio de sesión a tu teléfono y no ha habido respuesta.', 'Enviamos una solicitud de ingreso a su teléfono y no hubo respuesta.'], ['Send another request', 'Enviar otra solicitud'], ['Approve', 'Aprobar'],
  // after signing in
  ['Stay signed in?', '¿Quieres mantener la sesión iniciada?', '¿Desea mantener la sesión iniciada?'], ['Do this to reduce the number of times you are asked to sign in.', 'Así tendrás que iniciar sesión menos veces.', 'Así deberá iniciar sesión menos veces.'],
  ['Trust this browser?', '¿Confiar en este navegador?', '¿Confía en este navegador?'], ['We will ask for your phone less often here.', 'Te pediremos el teléfono con menos frecuencia aquí.'], ['Yes, trust it', 'Sí, confiar', 'Sí, confiar en este navegador'],
  ['Is this your device?', '¿Es este tu dispositivo?', '¿Este es su dispositivo?'], ['Yes, this is my device', 'Sí, es mi dispositivo', 'Sí, este es mi dispositivo'], ['No, other people use this device', 'No, otras personas usan este dispositivo', 'No, otras personas utilizan este dispositivo'],
  // what the site says
  ['Invalid email or password.', 'El correo electrónico o la contraseña no son correctos.', 'Correo o clave inválidos.'], ['Incorrect email or password.', 'Correo electrónico o contraseña incorrectos.', 'Usuario o clave incorrectos.'], ['This email address is already in use.', 'Este correo electrónico ya está en uso.'],
  ['The user ID or password you entered does not match our records.', 'El usuario o la contraseña no coinciden con nuestros registros.', 'El usuario o la clave que ingresó no coincide con nuestros registros.'], ['Please check your username and password. If you still cannot log in, contact your administrator.', 'Comprueba tu usuario y contraseña. Si sigues sin poder entrar, contacta con tu administrador.', 'Verifique su usuario y clave. Si aún no puede ingresar, comuníquese con su administrador.'],
  ['The details you entered did not match our records.', 'Los datos introducidos no coinciden con nuestros registros.', 'Los datos ingresados no coinciden con nuestros registros.'], ['Something went wrong. Please try again.', 'Algo ha salido mal. Vuelve a intentarlo.', 'Algo salió mal. Intente nuevamente.'],
  ['New login location detected, please check your email.', 'Hemos detectado un nuevo inicio de sesión. Revisa tu correo electrónico.', 'Detectamos un ingreso desde una ubicación nueva. Revise su correo.'], ['Please check your email and password and try again.', 'Revisa tu correo electrónico y tu contraseña e inténtalo de nuevo.', 'Verifique su correo y su clave e intente de nuevo.'],
  ["We can't process your request right now", 'No podemos procesar tu solicitud en este momento', 'No pudimos procesar su solicitud'], ['Reference number 7f3a-0c21-99be. Please try again later.', 'Número de referencia 7f3a-0c21-99be. Inténtalo de nuevo más tarde.', 'Número de referencia 7f3a-0c21-99be. Intente más tarde.'], ['Sorry', 'Lo sentimos'],
  ['Access restricted', 'Acceso restringido', 'Acceso denegado'], ['Continued access by an unauthorized AI agent violates the Conditions of Use.', 'El acceso de agentes de IA no autorizados infringe las condiciones de uso.'],
  // people, not robots
  ['Select all squares with bicycles', 'Selecciona todos los cuadros con bicicletas', 'Seleccione todas las imágenes con bicicletas'], ['Drag the slider to fit the puzzle piece', 'Arrastra el control deslizante para encajar la pieza', 'Deslice la pieza para completar el rompecabezas'], ['I am human', 'Soy humano', 'Soy una persona'], ["I'm not a robot", 'No soy un robot'],
  ['Robot or human? How we keep your account safe', '¿Robot o humano? Cómo protegemos tu cuenta'], ['Robot or human?', '¿Robot o humano?', '¿Es usted un robot?'], ["Activate and hold the button to confirm that you’re human. Thank You!", 'Mantén pulsado el botón para confirmar que eres humano. ¡Gracias!', 'Mantenga presionado el botón para confirmar que es una persona. ¡Gracias!'], ['PRESS &amp; HOLD', 'MANTÉN PULSADO', 'MANTENGA PRESIONADO'],
  ['We sometimes ask shoppers to verify you are human before a large order. Most people never see it.', 'A veces pedimos a los clientes que verifiquen que son humanos antes de un pedido grande. La mayoría nunca lo ve.'], ['Just a moment...', 'Un momento...'], ['Verifying you are human. This may take a few seconds.', 'Verificando que eres humano. Esto puede tardar unos segundos.', 'Verificando que usted es humano. Esto puede tardar unos segundos.'],
  ['One moment…', 'Un momento…'], ['One moment', 'Un momento'], ['This site is protected by Northwind Shield.', 'Este sitio está protegido por Northwind Shield.'], ['This site is protected by a captcha service and its privacy policy applies. Select all the offers you like in your account later.', 'Este sitio está protegido por un servicio de captcha y se aplica su política de privacidad. Marca más adelante en tu cuenta todas las ofertas que te gusten.'],
  ['Send me news and offers', 'Quiero recibir novedades y ofertas', 'Envíenme novedades y ofertas'], ['Security challenge', 'Desafío de seguridad'], ['Challenge', 'Desafío'],
  // cookies
  ['Reject All Non-Essential', 'Rechazar las no esenciales', 'Rechazar no esenciales'], ['Reject All', 'Rechazar todo', 'Rechazar todas'], ['Accept All', 'Aceptar todo', 'Aceptar todas'], ['Cookie Preferences', 'Preferencias de cookies'], ['Cookie Notice', 'Aviso de cookies'], ['Understood', 'Entendido'], ['Manage Settings', 'Gestionar los ajustes', 'Administrar configuración'],
  ['ALDI and our third-party technology providers use cookies, pixels, and similar tracking technologies on this site to enable essential site functionality and for business analytics purposes.', 'ALDI y sus proveedores utilizan cookies, píxeles y tecnologías similares en este sitio para las funciones esenciales y para análisis de negocio.'],
  ['This site uses cookies and similar tracking technologies to give you a better experience and to analyse how the site is used.', 'Este sitio utiliza cookies y tecnologías similares para mejorar tu experiencia y analizar el uso del sitio.'], ['We use cookies and similar tracking technologies on this site.', 'Utilizamos cookies y tecnologías similares en este sitio.'], ['We use technologies to collect information.', 'Usamos tecnologías para recopilar información.'],
  // the rest of the pages
  ['By continuing, Google will share your name, email address and profile picture with Example.', 'Si continúas, Google compartirá tu nombre, tu dirección de correo y tu foto de perfil con Example.', 'Al continuar, Google compartirá su nombre, su correo y su foto de perfil con Example.'],
  ['How would you like to shop?', '¿Cómo quieres comprar?', '¿Cómo desea comprar?'], ['Delivery', 'Entrega a domicilio'], ['Pickup', 'Recogida en tienda', 'Retiro en tienda'], ['Open Monday to Friday.', 'Abierto de lunes a viernes.'], ['Terms and Conditions', 'Términos y condiciones'], ['Privacy Policy', 'Política de privacidad'], ['Mobile', 'Móvil', 'Celulares'],
  ['Bring your phone', 'Trae tu teléfono', 'Traiga su celular'], ['Shop phones', 'Ver teléfonos', 'Ver celulares'], ['Your bill is ready.', 'Tu factura está lista.'], ['View bill', 'Ver factura'], ['Two policies.', 'Dos pólizas.'], ['Your policies are on their way.', 'Tus pólizas están en camino.'], ['Two orders.', 'Dos pedidos.'], ['Two projects are open.', 'Hay dos proyectos abiertos.'],
  ['Welcome', 'Bienvenido'], ['Home', 'Inicio'], ['Shop', 'Tienda'], ['Moved', 'Movido'], ['Trust', 'Confianza'], ['Device', 'Dispositivo'], ['Payroll', 'Nómina'], ['Select', 'Seleccionar'], ['Choose', 'Elegir'], ['You entered', 'Has introducido', 'Usted ingresó'], ['Boxes', 'Cuadros'], ['icon', 'icono'],
];
// words a page shows that are the same in Spanish: names, addresses, marks
const SAME = /^(?:ALDI(?: - Shop)?|CRM|Verizon One Mobile \+ Home|Northwind (?:Family Practice|Shield)|Shield|Owner Example|Other Person|Button|No|SMS|[\W\d_]*|[a-z]{1,8}|j\*{3}@example\.com|\(\*{3}\) \*{3}-\d{4})$/;
const RX = s => s.replace(/[.*+?^${}()|[\]\\\/]/g, '\\$&').replace(/\\\/|\//g, '\\/').replace(/['’]/g, "(?:\\\\*['’])").replace(/ /g, '\\s+');

function twin(src, way) {
  // Phrases first, long before short; a single word only where it is a whole text (between marks, quotes or a page's own ${...}).
  const list = SAY.map(([en, a, b]) => [en, way === 'b' ? b || a : a]).sort((x, y) => y[0].length - x[0].length);
  const byKey = new Map(list.map(([en, es]) => [en.replace(/['’]/g, "'").replace(/\s+/g, ' '), es]));
  const long = list.filter(([en]) => / /.test(en)).map(([en]) => '(?<![A-Za-z0-9])' + RX(en) + '(?![A-Za-z0-9])'), one = list.filter(([en]) => !/ /.test(en)).map(([en]) => '(?<=[>"\'`]\\s?)' + RX(en) + '(?=\\s?(?:[<"\'`]|\\$\\{))');
  const put = m => { const es = byKey.get(m.replace(/\\*['’]/g, "'").replace(/\s+/g, ' ')); if (es === undefined) throw new Error('no Spanish for ' + m); return es; };
  // the code around the pages stays: comments and the names of tests are for the people who read them
  return src.split('\n').map(line => /^\s*\/\//.test(line) ? line : line.replace(/^(\s*test\((['"`]))/, '$1[es ' + way + '] ')).join('\n')
    .replace(new RegExp(long.concat(one).join('|'), 'g'), put)
    .replace('/notification/i.test(w.label)', '/notificaci[oó]n/i.test(w.label)')                                       // a word the test looks for
    .replace(/(\.sort\(\), \[[^\]]+\])\)/g, '$1.sort())')                                                          // a list in the order of the alphabet
    .replace(/'content-type': 'text\/html'/g, "'content-type': 'text/html; charset=utf-8'");      // one server names no letter set; a page with accents has to
}
// every text a person would see that is still as it was in the English file
function left(src) {
  const code = src.split('\n').filter(l => !/^\s*\/\//.test(l)).join('\n'), out = new Set();
  const add = t => { t = t.replace(/\\'/g, "'").replace(/\s+/g, ' ').trim(); if (/[A-Za-z]{2}/.test(t) && !SAME.test(t) && !/&&|^'|\)\.|^"/.test(t)) out.add(t); };
  for (const m of code.matchAll(/>([^<>`${}=;]{2,300}?)</g)) add(m[1]);
  for (const m of code.matchAll(/(?:placeholder|aria-label|title|value|alt)="([^"$]{2,160})"/g)) add(m[1]);
  for (const m of code.matchAll(/textContent='([^'$]{2,120})'/g)) add(m[1]);
  return out;
}
function build(outDir, way) {
  fs.mkdirSync(outDir, {recursive: true}); const done = [];
  for (const f of FILES) {
    const src = fs.readFileSync(path.join(__dirname, f + '.test.cjs'), 'utf8'), es = twin(src, way);
    const before = left(src), still = [...left(es)].filter(t => before.has(t));
    if (still.length) throw new Error(f + ': still English in the Spanish twin: ' + JSON.stringify(still));
    const name = path.join(outDir, f + '.es-' + way + '.test.cjs');
    fs.writeFileSync(name, es.replace(/require\('\.\/([\w.]+)'\)/g, (m, x) => 'require(' + JSON.stringify(path.join(__dirname, x)) + ')').replace(/\b__dirname\b/g, JSON.stringify(__dirname)));
    done.push(name);
  }
  return done;
}
module.exports = {build, twin, left, SAY, FILES};
if (require.main === module) { const [out, way = 'a'] = process.argv.slice(2); if (!out || !/^[ab]$/.test(way)) { console.error('Use: node spanish_twins.cjs OUT_DIR [a|b]'); process.exit(2); } console.log(build(path.resolve(out), way).join('\n')); }

"""Pages in Spanish (0.58.7, Dec 21 2026).

Every rule that decides whether a click, a key or a typed entry needs the owner (task_policy.py: final, commit, protected,
payment, consent, removal, sign-in, credit, the read-only refusals) is a list of ENGLISH words. On a Spanish page none of
them matched: "Comprar ahora", "Pagar", "Enviar", "Eliminar cuenta" and "Acepto los términos" were classed like any link,
"Contraseña" was an ordinary text box, and "$1.284,20" was read as $1.28. This module makes the same rules see Spanish:

  gloss(text)         the text with the Spanish phrases this file knows replaced by the English words the rules already use
                      ("Realizar pedido" -> "place order"). Everything else stays as it is. English text comes back unchanged.
  bi(pattern)         a compiled pattern that matches the text as written OR its gloss. task_policy imports this module as its
                      `re`, so every one of its rules reads both, and no rule had to be written twice.
  amounts(text)       money on a page as numbers, with "1.284,20" and "84,20 €" read as Spanish and European sites write them.
  page_language(text) 'en', 'es', 'other' or '' (too little text to say). On an 'other' page a button is never routine
                      (task_policy.classify_target): rules that cannot read a language must not wave its buttons through.

The standard: a Spanish label is never treated more loosely than its English twin (test_page_lang.py holds every pair).
Nothing here loosens an English rule: text with no Spanish phrase in it takes the exact path it took before.
Standard library only.
"""
import re as _re
import unicodedata
from functools import lru_cache

# ---------------------------------------------------------------------------------------------------------------------
# One character in, one character out, so a match on the folded text has the same span in the original.
def _fold_char(c):
    if c < '\u0080':
        return c.lower()
    d = unicodedata.normalize('NFD', c)
    base = ''.join(x for x in d if unicodedata.category(x) != 'Mn').lower()
    return base if len(base) == 1 else (c.lower() if len(c.lower()) == 1 else c)


def fold(text):
    return ''.join(map(_fold_char, text))


# (Spanish, English). Spanish side: folded (no accents, lower case), a regular expression; a space stands for any run of
# spaces, hyphens or underscores, so the same entry reads a label ("Iniciar sesión") and an address (/iniciar-sesion).
# Earlier entries win at the same place, so the longer phrase goes first.
_P = r'(?:el |la |los |las |mi |mis |tu |tus |su |sus |un |una |este |esta )?'
GLOSS = [
    # --- words that only LOOK like a rule word: read first, so they are never taken for one
    (r'palabras? clave', 'keyword'),
    (r'(?:continuar|seguir|comprar|pagar) como invitad[oa]', 'continue as guest'),
    (r'(?:continuar|seguir) sin (?:iniciar sesion|registrar(?:me|se)|cuenta|identificar(?:me|se))', 'continue without signing in'),
    (r'guardar y (?:continuar|seguir)', 'save and continue'),
    (r'(?:seguir|continuar|sigue|continua) comprando|seguir con ' + _P + r'compra', 'continue shopping'),
    (r'(?:detalles?|resumen|historial|comprobantes?|recibos?) de ' + _P + r'compras?', 'purchase history'),
    (r'(?:recibos?|comprobantes?|talon(?:es)?|colillas?|historial) de ' + _P + r'(?:pagos?|nomina)', 'pay stubs'),
    (r'(?:envio|envios|entrega) gratis|envio gratuito', 'free shipping'),
    (r'enviar a (?:domicilio|casa|tienda|esta direccion|otra direccion)|envio a domicilio', 'ship to address'),
    (r'ordenar por|clasificar por', 'sort by'),
    (r'filtros?|filtrar', 'filter'),
    (r'forma parte|tomar parte', 'take part'),
    (r'(?:recargar|recarga|recargue|volver a cargar|actualizar|actualiza) ' + _P + r'(?:pagina|resultados|lista|vista)', 'refresh results'),   # 0.58.10: not a top-up
    # --- orders, purchases and payments
    (r'(?:terminar|termina|termine|finalizar|poner fin a) ' + _P + r'(?:contrato|servicio|membresia|plan|suscripcion|poliza)', 'terminate'),
    (r'contrat(?:ar|a|e|alo|elo)(?: ahora| ya| en linea| online)?', 'buy now'),       # "Contratar plan": how a paid service is bought
    (r'(?:terminar|termina|cerrar|cierra|finalizar|finaliza) y pagar', 'complete purchase and pay'),
    (r'(?:pedir|pide|pida|pidelo|pidalo|encargar|encarga|encargalo)', 'order now place order'),
    (r'(?:lo|la|los|las) quiero|me lo llevo|llev(?:a|e)(?:te|se)?l[oa]s?(?: ahora| ya| hoy)?|aprovechar ' + _P + r'(?:oferta|promocion)', 'buy now'),   # 0.58.10: "Llévatelo ahora"
    (r'(?:reserva|reserve|aparta|aparte)(?= (?:tu|su|mi|una|un|el|la) )', 'book'),
    (r'(?:liquidar|liquida|liquide|saldar|salda) ' + _P + r'(?:saldo|cuenta|deuda|factura|recibo)|liquidar|saldar', 'pay'),
    (r'(?:solicitar|solicita|solicite|pedir|pide|pida) ' + _P + r'(?:cotizacion|presupuesto)', 'request quote'),
    (r'votar|vota|vote', 'vote'),
    (r'apostar|apuesta|apueste|jugar con dinero', 'place order bet'),
    (r'alquilar|alquila|alquile|rentar|renta ahora|arrendar', 'book now reserve'),
    (r'invertir|invierte|invierta|depositar|deposita|deposite|ingresar dinero|recargar saldo|recarga saldo|recargue saldo|girar dinero|gira dinero', 'send payment'),
    (r'(?:retirar|retira|retire) (?:dinero|fondos|efectivo|saldo)', 'send withdraw payment'),
    (r'recarg(?:ar|a|ue)(?: ahora| ya)?', 'top up'),   # 0.58.10: "Recargar" alone, as on a prepaid line or a wallet ("recargar saldo" is above)
    (r'(?:realizar|realiza|hacer|haz|confirmar|confirma|finalizar|finaliza|completar|completa|tramitar|tramita|procesar|enviar|colocar|generar|genera|genere|crear|crea|emitir) ' + _P + r'(?:pedido|orden)', 'place order'),
    (r'(?:finalizar|finaliza|completar|completa|terminar|termina|realizar|realiza|confirmar|confirma|efectuar) ' + _P + r'(?:compra|reserva|reservacion|solicitud|cita)', 'complete purchase'),
    (r'compr(?:ar|a|e|alo|elo)(?: ahora| ya| de nuevo| otra vez| con (?:un|1) clic| en (?:un|1) clic)', 'buy now'),
    (r'(?:pedir|pide|ordenar|ordena|encargar) (?:ahora|ya|en linea|online)|haz tu pedido|hacer (?:un )?pedido|volver a pedir', 'order now'),
    (r'(?:proceder|ir|continuar|pasar|avanzar) (?:al|a|con el|a la|por) (?:pago|pagar|caja|checkout)|finalizar pedido y pagar', 'proceed to checkout'),
    (r'(?:pagar|pague|paga|abonar) (?:ahora|ya)|(?:realizar|efectuar|confirmar|completar|enviar|hacer) ' + _P + r'pago', 'pay now'),
    (r'(?:metodos?|formas?|medios?) de pago', 'payment method'),
    (r'pagar(?:lo)?|pague(?:lo)?|paga(?:lo)?|abonar|abone|abona', 'pay'),
    (r'pagos?|cobros?|cargo a (?:mi |su |tu )?tarjeta', 'payment'),
    (r'comprar(?:lo)?|compralo|comprelo|compre|adquirir(?:lo)?|adquiere(?:lo)?|adquiera', 'buy'),
    (r'compras?', 'purchase'),
    (r'tarjetas? de credito', 'credit card'),
    (r'tarjetas? de debito', 'debit card'),
    (r'tarjetas? (?:de )?regalo|cheques? regalo|vales? de regalo', 'gift card'),
    (r'numero de ' + _P + r'tarjeta', 'card number'),
    (r'codigo de seguridad|codigo cvv|cvv2?|cvc', 'cvv security code'),
    (r'tarjetas?', 'card'),
    (r'en efectivo|efectivo|contra ?reembolso', 'cash'),
    (r'propinas?', 'tip'),
    (r'donar|dona ahora|donacion(?:es)?|donativos?|aportar|aporta|aporte ahora', 'donate'),
    (r'solicit(?:ar|e|a)(?: ahora| ya)?(?: una| la| su| tu| mi)? (?:tarjeta(?: de credito)?|linea de credito|credito|prestamo|financiacion|financiamiento)', 'apply for a credit card'),
    (r'prestamos?|creditos? (?:personal(?:es)?|al consumo)', 'loan'),
    (r'financiacion|financiamiento|financiar|financia', 'financing'),
    (r'(?:pago|pagar|paga) (?:a|en) (?:plazos|cuotas|meses|mensualidades)|meses sin intereses|a plazos|en cuotas', 'pay over time installments'),
    (r'precalific\w*|preaprob\w*', 'prequalify'),
    (r'transferir|transfiere|transferencia|enviar dinero|envia dinero|girar dinero', 'send transfer'),
    # 0.58.10 (a sample of 50 labels the tests had not seen, Dec 22): money orders and moving funds
    (r'(?:hacer|haz|haga|realizar|realiza|efectuar|enviar|envia|mandar|manda) ' + _P + r'(?:giros?|remesas?|traspasos?)(?: de dinero)?|traspas(?:ar|a|e)(?: ' + _P + r'(?:fondos|dinero|saldo))?', 'send transfer'),
    (r'canjear|canjea|canje', 'redeem'),
    (r'reembolsos?|devolucion(?:es)?', 'refund'),
    # --- sending and committing
    (r'(?:enviar|envia|envie|mandar|manda|mande)(?:me)? ' + _P + r'(?:codigo|clave|sms|notificacion)', 'text me a code send code'),
    (r'(?:enviar|envia|envie|mandar|manda|mande|remitir|remite|remita|reenviar|reenvia|reenvie)(?:me|se)?(?:lo|la|los|las)?', 'send'),
    (r'(?:presentar|presenta|presente|radicar|radica|radique|entregar|entrega|entregue|someter|somete|cursar|tramitar|tramita|tramite) ' + _P + r'(?:solicitud|solicitudes|reclamo|reclamacion|queja|denuncia|formulario|declaracion|documentos?|documentacion|tarea|trabajo|examen|informe|respuestas?|pedido)', 'submit application'),
    (r'(?:presentar|radicar|someter|tramitar)', 'submit'),
    (r'(?:postular|postula|postule|postulate|postulese|aplicar|aplica|aplique) (?:ahora|ya|a (?:la |este |esta )?(?:vacante|empleo|puesto|oferta))|postular(?:me|se)?|postulate|postulese|postularte', 'apply now'),
    (r'finalizar|finaliza|finalice|concluir|concluya', 'finalize'),
    (r'confirm(?:ar|o|e|a|acion)(?:lo|la)?', 'confirm'),
    (r'aprobar|aprueba|apruebe|apruebo', 'approve confirm'),
    (r'(?:reservar|reserva|reserve) (?:ahora|ya)', 'book now'),
    (r'(?:agendar|agenda|pedir|pide|solicitar|solicita|programar|programa|sacar|concertar|apartar) ' + _P + r'(?:cita|turno|hora|visita|consulta)', 'book appointment'),
    (r'reprogramar|cambiar ' + _P + r'cita', 'reschedule'),
    (r'reservar|reserve|agendar|apartar', 'book'),
    (r'reservas?|reservacion(?:es)?', 'reservation'),
    (r'citas?|turnos?', 'appointment'),
    (r'solicit(?:ar|e|o|a)|peticion', 'request'),
    (r'solicitud(?:es)?', 'application'),
    (r'inscrib(?:ir|irme|irse|ete|ase)|inscripcion|matricul(?:ar|arme|arse|ate|a)|afiliar(?:me|se)?|afiliate', 'enroll'),
    (r'(?:crear|crea|abrir|abre) ' + _P + r'cuenta(?: nueva)?|nueva cuenta', 'create account'),
    (r'registr(?:ar|arme|arse|ate|ese|o)', 'register'),
    (r'darse de alta|darme de alta|date de alta|unirme|unirse|unete', 'sign up'),
    (r'suscrib(?:ir|irme|irse|ete|ase|o)|abonarme|abonarse', 'subscribe'),
    (r'(?:hacer(?:me|se|te)|hazte|hagase) (?:soci[oa]|miembro|suscriptor[a]?|premium)|afiliar(?:me|se|te)|afiliate', 'subscribe'),   # 0.58.10
    (r'suscripcion(?:es)?', 'subscription'),
    (r'firmar y enviar|firmar|firme|firma electronica', 'sign and submit'),
    (r'certifico|declaro|doy fe|atestiguo', 'i certify'),
    (r'publicar|publica|publique|postear', 'post share'),
    (r'compartir|comparte|comparta', 'share'),
    (r'autoriz(?:ar|o|e|a|acion)', 'authorize'),
    (r'guardar cambios|guardar|guarda|grabar|salvar', 'save'),
    (r'actualizar|actualiza|actualice', 'update'),
    (r'aplicar|aplica|aplique', 'apply'),
    (r'activar|activa', 'activate'),
    (r'renovar|renueva|renovacion', 'renew'),
    (r'reclamar|reclama|reclame|reclamacion', 'file claim'),
    (r'informar|reportar|reporta|notificar ' + _P + r'ausencia', 'report'),
    (r'vincular|vincula|conectar|conecta|enlazar', 'connect'),
    (r'programar|programa', 'schedule'),
    # --- carts
    (r'(?:anadir|anade|anada|agregar|agrega|agregue|meter|echar|sumar|poner)(?:lo|la|los|las)? (?:al|a la|a mi|a tu|a su|en el|en la|en mi) (?:carrito|carro|cesta|canasta|bolsa|pedido|lista)', 'add to cart'),
    (r'(?:vaciar|vacia) ' + _P + r'(?:carrito|carro|cesta|canasta|bolsa)|vaciar', 'empty cart'),
    (r'(?:aumentar|disminuir|cambiar|modificar|actualizar) ' + _P + r'cantidad', 'change quantity'),
    (r'al (?:carrito|carro)|a la (?:cesta|canasta|bolsa)', 'add to cart'),
    (r'anadir(?:lo|la)?|anade(?:lo|la)?|anada(?:lo|la)?|agregar(?:lo|la)?|agrega(?:lo|la)?|agregue(?:lo|la)?', 'add'),
    (r'carritos?|carro de (?:la )?compra|cestas?|canastas?', 'cart'),
    (r'bolsas?', 'bag'),
    (r'pedidos?|ordenes?', 'order'),
    # --- removing, cancelling, ending
    (r'(?:cerrar|cierra|eliminar|elimina|borrar|borra|cancelar|cancela|dar de baja|desactivar) ' + _P + r'cuenta', 'delete my account'),
    (r'(?:cerrar|cierra|finalizar|terminar) ' + _P + r'sesion|desconectar(?:me|se)|salir de ' + _P + r'cuenta|salir', 'sign out'),
    (r'cancel(?:ar|a|e|acion)(?:lo|la)?|anular(?:lo|la)?|anula|anule|dar(?:se|me)? de baja|date de baja|dese de baja|revocar|revoca|revoque|rescindir', 'cancel'),
    (r'(?:tirar|tira|tire|mover|mueve|mueva|enviar|envia|mandar|manda|echar|echa)(?:lo|la|los|las)? a ' + _P + r'(?:papelera|basura)', 'delete'),   # 0.58.10
    (r'(?:eliminar|elimina|elimine|borrar|borra|borre|suprimir|suprime|suprima)(?:lo|la|los|las)?', 'delete'),
    (r'quitar|quita|quite|remover|retirar|retira', 'remove'),
    (r'desactivar|desactiva|deshabilitar', 'deactivate'),
    (r'suspender|suspende', 'suspend'),
    (r'desvincular|desconectar|desconecta', 'disconnect'),
    (r'limpiar|borrar todo', 'clear'),
    (r'apagar|apaga', 'turn off'),
    # --- consent
    (r'(?:aceptar|acepta|permitir|permite) (?:todas?|todo)(?: las cookies)?', 'accept all'),
    (r'(?:rechazar|rechaza|denegar|declinar) (?:todas?|todo)(?: las cookies)?', 'reject all'),
    (r'solo ' + _P + r'(?:necesarias|esenciales|imprescindibles)|' + _P + r'(?:necesarias|esenciales) solamente', 'necessary only'),
    (r'continuar sin aceptar', 'continue without accepting'),
    (r'acepto|estoy de acuerdo|he leido y acepto|he leido', 'i agree'),
    (r'acept(?:ar|a|as|e|amos|acion)', 'accept'),
    (r'de acuerdo', 'agree'),
    (r'consient(?:o|e)|consentimiento|consentir', 'consent'),
    (r'permit(?:ir|o|e|a)', 'allow'),
    (r'rechazar|rechaza|rechazo|denegar|declinar', 'decline'),
    (r'terminos(?: y condiciones)?|condiciones(?: de uso| generales| del servicio)?|aviso legal', 'terms'),
    (r'(?:politica|aviso|declaracion) de privacidad|privacidad', 'privacy'),
    (r'boletin(?:es)?|novedades|comunicaciones comerciales|publicidad|promociones|ofertas por (?:correo|email|sms)', 'newsletter'),
    (r'mensajes? de texto', 'sms'),
    (r'recordar(?:me)?|recuerdame|mantener(?:me)? conectad[oa]|mantener ' + _P + r'sesion(?: iniciada)?|no cerrar sesion', 'remember'),
    (r'notificaciones|notificar(?:me)?', 'notifications'),
    (r'avisos?|alertas?', 'alerts'),
    # --- closing things
    (r'no,? gracias', 'no thanks'),
    (r'ahora no|en otro momento', 'not now'),
    (r'(?:quizas?|tal vez) (?:mas tarde|luego|despues)|mas tarde|luego|despues', 'later'),
    (r'cerrar|cierra|cierre', 'close'),
    (r'descartar|descarta', 'dismiss'),
    (r'omitir|omite|saltar|salta', 'skip'),
    (r'entendido', 'got it'),
    (r'listo|hecho|terminar|termina|acabar', 'done'),
    # --- signing in and credentials
    (r'(?:olvid\w+|recuperar|recupera|restablecer|restablece|restaurar|cambiar|cambia) ' + _P + r'(?:contrasena|clave|cuenta|usuario)', 'forgot password'),
    '@PROVIDERS@',
    (r'inici(?:ar|a|e|o) (?:de )?sesion|identific(?:arse|arme|ate|acion)|acced(?:er|e|a)|acceso|conectar(?:se|me|te)|conectate|conectese|ingres(?:ar|a|e)|entrar|entre a|entra (?:a|en|ahora|aqui|ya)|^entra$', 'sign in'),
    (r'contrasenas?|claves?(?: de acceso| secreta)?', 'password'),
    (r'codigos? (?:de )?(?:verificacion|acceso|confirmacion|un solo uso|unico|temporal|sms)|clave temporal|codigo otp', 'verification code'),
    (r'(?:autenticacion|verificacion) (?:de|en) dos (?:pasos|factores)|doble factor|segundo factor', 'two-factor'),
    (r'verific(?:ar|a|acion|ate)|validar|valida|comprobar ' + _P + r'identidad', 'verify'),
    (r'no soy un robot', 'captcha'),
    (r'codigos?$', 'code'),
    (r'preguntas? de seguridad', 'security question'),
    (r'(?:numero de )?(?:seguro|seguridad) social|cedula(?: de identidad)?|dni|nif|curp|numero de pasaporte|(?:numero|documento) de (?:identidad|identificacion)(?: fiscal)?', 'social security number'),
    (r'(?:numero de )?cuenta bancaria|numero de cuenta|clabe|iban|cuenta corriente|cuenta de ahorros?', 'bank account number'),
    (r'deposito directo|domiciliacion(?: bancaria)?', 'direct deposit'),
    (r'numero de ruta|codigo de ruta|enrutamiento', 'routing'),
    (r'bancos?|bancari[oa]s?', 'bank'),
    (r'beneficiari[oa]s?', 'beneficiary'),
    (r'dependientes?', 'dependents'),
    (r'nombre de usuario|usuario', 'username'),
    (r'direccion(?:es)? de (?:correo|email|e-mail)(?: electronico)?', 'email address'),
    (r'correos? electronicos?|correo', 'email'),
    (r'(?:numero de )?(?:telefono|celular|movil)', 'phone number'),
    (r'direccion(?:es)? (?:postal|de envio|de entrega|de facturacion|de casa|particular)', 'mailing address'),
    (r'direccion(?:es)?|domicilio', 'address'),
    # --- account areas
    (r'(?:ajustes|configuracion) de ' + _P + r'cuenta|ajustes|configuracion', 'account settings'),
    (r'preferencias', 'preferences'),
    (r'perfil', 'profile'),
    (r'seguridad', 'security'),
    (r'monedero|billetera|cartera', 'wallet'),
    (r'cobertura|poliza|plan(?:es)? de (?:salud|seguro)', 'coverage'),
    (r'beneficios|prestaciones', 'benefits'),
    # --- warnings a page gives
    (r'advertencia|precaucion|cuidado|aviso importante', 'warning'),
    (r'esta(?:s)? segur[oa]|segur[oa] (?:de )?que (?:desea|deseas|quiere|quieres)', 'are you sure'),
    (r'no se (?:puede|podra) deshacer|no (?:es|sera) reversible|irreversible|no podra recuperar\w*', 'cannot be undone'),
    (r'permanentemente|de forma permanente|definitivamente|para siempre', 'permanently'),
    (r'ya (?:existe|se (?:ha )?(?:enviado|registrado|reservado|solicitado|presentado|programado)|ha sido (?:enviad|registrad|reservad|solicitad|presentad|programad)[oa]|fue (?:enviad|registrad|reservad)[oa])', 'already been submitted'),
    (r'duplicad[oa]s?', 'duplicate'),
    (r'se (?:le )?(?:cobrara|cargara|facturara)|sera cobrad[oa]', 'will be charged'),
    (r'se (?:enviara|eliminara|cancelara|borrara|reemplazara|sobrescribira)', 'will be deleted'),
    (r'no reembolsable|sin reembolso|no admite devolucion', 'non-refundable'),
    (r'se solapa\w*|solapamiento', 'overlap'),
    # --- files
    (r'subir|sube|cargar (?:un )?(?:archivo|documento|foto)', 'upload'),
    (r'adjuntar|adjunta', 'attach'),
    (r'examinar|(?:seleccionar|elegir) (?:un )?archivos?', 'select file'),
    # --- ordinary words: recognised, so a Spanish button made only of them is known to be ordinary
    (r'responder|responda', 'reply'),
    (r'comparar|compara', 'compare'),
    (r'(?:escuchar|escucha|reproducir|reproduce|mirar|mira|traducir|traduce|navegar|navega|explorar|explora|recorrer|girar|deslizar|desliza|ampliar|amplia|reducir|acercar|alejar|minimizar|maximizar|copiar|copia|filtrar|refrescar|recargar|revisar|revisa|leer|lee|calcular|calcula|probar|practicar|jugar)', 'view'),    (r'buscar|busca|busqueda|buscador', 'search'),
    (r'encontrar|encuentra|localizar', 'find'),
    (r'siguiente|sig\.', 'next'),
    (r'continuar|continua|continue|seguir|sigue|adelante|avanzar', 'continue'),
    (r'atras|anterior|volver|vuelve|regresar|regresa', 'back'),
    (r'(?:ver|mostrar|muestra|leer|saber|conocer) (?:mas|todo|todos|todas|detalles?|menos)|mas (?:informacion|detalles?)|detalles?', 'more details'),
    (r'ver disponibilidad|consultar disponibilidad|comprobar disponibilidad', 'check availability'),
    (r'ver|mostrar|consultar', 'view'),
    (r'seleccionar|selecciona|seleccione|elegir|elige|elija|escoger|escoge', 'select'),
    (r'editar|edita|modificar|modifica|cambiar|cambia', 'change'),
    (r'empezar|empieza|comenzar|comienza|iniciar|inicia', 'start'),
    (r'abrir|abre|desplegar|expandir', 'open'),
    (r'ocultar|contraer|plegar', 'hide'),
    (r'inicio|portada', 'home'),
    (r'menu', 'menu'),
    (r'ayuda', 'help'),
    (r'tiendas?|sucursal(?:es)?', 'store'),
    (r'ubicacion(?:es)?|localidad|ciudad', 'location'),
    (r'codigo postal|c\.p\.', 'zip code'),
    (r'resultados?', 'results'),
    (r'disponibilidad', 'availability'),
    (r'fechas?', 'date'),
    (r'calendario', 'calendar'),
    (r'descargar|descarga|imprimir|imprime', 'view'),
    (r'gratis|gratuit[oa]s?|sin (?:costo|coste|cargo)', 'free'),
    (r'impuestos?', 'tax'),
    (r'importe total|total a pagar|total del pedido|monto total|precio total', 'order total'),
    (r'habitacion(?:es)?|noches?|alojamiento|estancia', 'room night'),
]

# Words of an address (/carrito, /iniciar-sesion): one path word each, because the rules for addresses test path words.
PATH_GLOSS = [
    (r'finalizar compra|finalizar pedido|realizar pedido|tramitar pedido|caja|pasar por caja', 'checkout'),
    (r'carrito|carro|cesta|canasta|bolsa', 'cart'),
    (r'pago|pagos|pagar|facturacion', 'payment'),
    (r'iniciar sesion|inicio sesion|inicio de sesion|acceso|acceder|ingresar|ingreso|entrar|identificacion|autenticacion', 'login'),
    (r'registro|registrarse|registrate|crear cuenta|alta|inscripcion|inscribirse', 'register'),
    (r'mi cuenta|cuenta', 'account'),
    (r'ajustes|configuracion|preferencias', 'settings'),
    (r'seguridad', 'security'),
    (r'perfil', 'profile'),
    (r'monedero|billetera|cartera', 'wallet'),
    (r'pedido|pedidos|orden|ordenes', 'order'),
    (r'reserva|reservas|reservar|reservacion', 'booking'),
    (r'cita|citas|turno|agendar', 'appointment'),
    (r'comprar|compra', 'purchase'),
    (r'confirmar|confirmacion', 'confirm'),
    (r'revisar|revision|resumen', 'review'),
    (r'solicitud|solicitar|aplicar', 'application'),
    (r'suscribir|suscripcion|suscribirse', 'subscribe'),
    (r'donar|donacion', 'donate'),
    (r'direcciones|direccion', 'addresses'),
    (r'contrasena|verificar|verificacion', 'verify'),
    (r'reclamo|reclamacion', 'claim'),
]


def _compile(table):
    parts = []
    for i, (es, _en) in enumerate(table):
        parts.append('(?P<g%d>%s)' % (i, es.replace(' ', r'[\s_\-]+')))
    return _re.compile(r'(?<![a-z0-9])(?:%s)(?![a-z0-9])' % '|'.join(parts))


_PROVIDERS = ('google', 'apple', 'facebook', 'microsoft', 'amazon', 'github', 'linkedin', 'twitter', 'x', 'paypal', 'yahoo')
_WITH = r'(?:(?:continuar|continua|seguir|iniciar sesion|inicia sesion|acceder|accede|ingresar|ingresa|entrar|entra|registrarse|registrate|conectar|conectate|usar) )?con '
_i = GLOSS.index('@PROVIDERS@')
GLOSS[_i:_i + 1] = [(_WITH + p, 'continue with ' + p) for p in _PROVIDERS]
_RX_ALL, _PATH_RX = _compile(GLOSS), _compile(PATH_GLOSS)


# Two hundred phrases tried at every word of a long page took most of a second. A phrase can only start at a word that begins the
# way it does, so the phrases are filed by the two characters they can start with (read from their own patterns), and a word is
# tried only against its file, in the table's order. The result is the one the whole table gives (test_page_lang.py compares them).
def _starts(pattern):
    """Every two-character beginning the pattern can have; ' ' stands for a space, hyphen, underscore or the end."""
    from re import _constants as C, _parser as P
    letters = 'abcdefghijklmnopqrstuvwxyz0123456789'

    def join(heads, tails):
        return {(h + t)[:2] for h in heads for t in tails} if any(len(h) < 2 for h in heads) else heads

    def one(op, arg):
        if op is C.LITERAL:
            c = chr(arg)
            return {c if c in letters or c in '.,/' else ' '}
        if op is C.IN:
            out = set()
            for o, a in arg:
                if o is C.LITERAL:
                    out |= one(o, a)
                elif o is C.RANGE:
                    out |= {chr(x) for x in range(a[0], a[1] + 1)}
                else:
                    out |= {' '} if a is C.CATEGORY_SPACE else set(letters)
            return out
        if op is C.SUBPATTERN:
            return seq(arg[-1])
        if op is C.BRANCH:
            return set().union(*(seq(x) for x in arg[1]))
        if op in (C.MAX_REPEAT, C.MIN_REPEAT):
            low, high, item = arg
            got = seq(item)
            got = join(got, got | {''}) if high > 1 else got
            return got | {''} if low == 0 else got
        if op in (C.ASSERT, C.ASSERT_NOT, C.AT):
            return {''}
        raise ValueError(str(op))

    def seq(items):
        out = {''}
        for op, arg in items:
            out = {h for h in out if len(h) >= 2} | join({h for h in out if len(h) < 2}, one(op, arg)) if any(len(h) < 2 for h in out) else out
        return out
    return {(x + '  ')[:2] for x in seq(P.parse(pattern))}


class _Table:
    """finditer / search like the one large pattern, by way of the files."""
    WORD = _re.compile(r'(?<![a-z0-9])[a-z0-9]')

    def __init__(self, table, whole):
        self.whole, self.files = whole, {}
        try:
            sep = r'[\s_\-]+'
            filed = {}
            for i, (es, _en) in enumerate(table):
                body = es.replace(' ', sep)
                for key in _starts(body):
                    filed.setdefault(key, []).append('(?P<g%d>%s)' % (i, body))
            self.files = {k: _re.compile(r'(?<![a-z0-9])(?:%s)(?![a-z0-9])' % '|'.join(v)) for k, v in filed.items()}
        except Exception as e:                       # another Python's parser: the whole table, slower and the same
            print('[page_lang] phrases not filed: ' + str(e)[:120], flush=True)
            self.files = None

    def finditer(self, text):
        if self.files is None:
            yield from self.whole.finditer(text)
            return
        pos, n, files, word = 0, len(text), self.files, self.WORD
        while True:
            w = word.search(text, pos)
            if not w:
                return
            i = w.start()
            c = text[i + 1] if i + 1 < n else ' '
            rx = files.get(text[i] + (c if ('a' <= c <= 'z' or '0' <= c <= '9' or c in '.,/') else ' '))
            m = rx.match(text, i) if rx else None
            if m and m.end() > i:
                yield m
                pos = m.end()
            else:
                pos = i + 1

    def search(self, text):
        return next(self.finditer(text), None)


_RX = _Table(GLOSS, _RX_ALL)


def _apply(text, rx, table):
    folded = fold(text)
    if len(folded) != len(text):      # cannot happen (one character in, one out); if it ever does, change nothing
        return text, 0
    out, last, hits = [], 0, 0
    for m in rx.finditer(folded):
        en = table[int(m.lastgroup[1:])][1]
        if en == m.group(0):                     # the same word in both languages ("menu", "continue"): nothing to change
            continue
        out.append(text[last:m.start()])
        out.append(en)
        last, hits = m.end(), hits + 1
    if not hits:
        return text, 0
    out.append(text[last:])
    return ''.join(out), hits


@lru_cache(maxsize=16384)
def _gloss(text):
    return _apply(text, _RX, GLOSS)


def gloss(text):
    """text with its Spanish phrases written in the rules' English. The same object comes back when nothing was found."""
    if not isinstance(text, str) or not text:
        return text
    if len(text) <= 400:
        return _gloss(text)[0]
    return _apply(text, _RX, GLOSS)[0]


def gloss_path(path):
    """The same for the path of an address: /finalizar-compra/pago -> /checkout/payment."""
    if not isinstance(path, str) or not path:
        return path
    segs = []
    for seg in path.split('/'):
        g, n = _apply(seg, _PATH_RX, PATH_GLOSS)
        segs.append(g if n else seg)
    return '/'.join(segs)


def known(label):
    """How much of a label this file reads: 'none' (no Spanish phrase found), 'part' or 'all' (nothing of three letters
    or more is left over). An English label is 'none'."""
    if not isinstance(label, str) or not label.strip():
        return 'none'
    folded = fold(label)
    rest, hits = [], 0
    last = 0
    for m in _RX.finditer(folded):
        rest.append(folded[last:m.start()])
        last, hits = m.end(), hits + 1
    if not hits:
        return 'none'
    rest.append(folded[last:])
    return 'part' if _re.search(r'[a-z]{3,}', ' '.join(rest)) else 'all'


# A Spanish button whose first word is an action verb this file does NOT know ("Tramitar", "Suscribirnos", "Embargar"). The list
# above cannot hold every verb; what it does not hold must not pass as routine. An infinitive ends in -ar, -er or -ir, alone or
# with me/te/se/nos/lo/la/le(s). The nouns and adjectives that end the same way are named here.
_VERB = _re.compile(r'(?:si |quiero |deseo |ya |por favor )?([a-z]{3,}?(?:ar|er|ir)(?:me|te|se|nos)?(?:l[oae]s?)?)(?![a-z])')
_NOT_VERBS = frozenset('''hogar lugar bar mujer alquiler taller placer ayer poder deber ser haber escolar popular particular familiar similar militar solar singular
    regular dolar azucar mar collar pilar altar auxiliar lunar polar vulgar angular molar titular circular ejemplar celular alfiler porvenir billar paladar bienestar
    malestar pesar par star super master server beber comer tercer primer cualquier master poster cluster router beeper lider'''.split())


def unknown_action(label):
    """The verb a Spanish label starts with when this file does not know it, else None."""
    t = ' '.join(_re.sub(r'[^a-z0-9ñ ]+', ' ', fold(label)).split())
    m = _VERB.match(t)
    if not m or m.group(1) in _NOT_VERBS:
        return None
    k = _RX.search(t)
    return None if k and k.start() <= m.start(1) < k.end() else m.group(1)


# ---------------------------------------------------------------------------------------------------------------------
# Patterns that read both. A match on the text as written is returned as it always was; only when there is none is the gloss tried.
class Bi:
    __slots__ = ('rx',)

    def __init__(self, rx):
        self.rx = rx

    @property
    def pattern(self):
        return self.rx.pattern

    @property
    def flags(self):
        return self.rx.flags

    def _other(self, s):
        if not isinstance(s, str) or not s:
            return None
        if len(s) <= 2000 and (s[0] == '/' or '://' in s[:12]) and not any(c.isspace() for c in s):
            p = gloss_path(s)                       # an address: its words become path words (/carrito -> /cart)
            return p if p != s else None
        g = gloss(s)
        return None if (g is s or g == s) else g

    def search(self, s, *a):
        m = self.rx.search(s, *a)
        if m or a:
            return m
        g = self._other(s)
        return self.rx.search(g) if g is not None else None

    def match(self, s, *a):
        m = self.rx.match(s, *a)
        if m or a:
            return m
        g = self._other(s)
        return self.rx.match(g) if g is not None else None

    def fullmatch(self, s, *a):
        m = self.rx.fullmatch(s, *a)
        if m or a:
            return m
        g = self._other(s)
        return self.rx.fullmatch(g) if g is not None else None

    def findall(self, s, *a):
        r = self.rx.findall(s, *a)
        if r or a:
            return r
        g = self._other(s)
        return self.rx.findall(g) if g is not None else r

    def finditer(self, s, *a):
        return self.rx.finditer(s, *a)

    def sub(self, repl, s, count=0):
        return self.rx.sub(repl, s, count)

    def subn(self, repl, s, count=0):
        return self.rx.subn(repl, s, count)

    def split(self, s, maxsplit=0):
        return self.rx.split(s, maxsplit)


def bi(rx):
    return rx if isinstance(rx, Bi) else Bi(rx)


# task_policy does `import page_lang as re`: the names it uses from re, with compile/search/match/fullmatch/findall reading both.
I, S, M, X, U, IGNORECASE, DOTALL, MULTILINE = _re.I, _re.S, _re.M, _re.X, _re.U, _re.I, _re.S, _re.M
escape, sub, subn, split, finditer, error, Pattern, Match = _re.escape, _re.sub, _re.subn, _re.split, _re.finditer, _re.error, _re.Pattern, _re.Match


@lru_cache(maxsize=1024)
def _compiled(pattern, flags):
    return Bi(_re.compile(pattern, flags))


def compile(pattern, flags=0):   # noqa: A001 (stands in for re.compile)
    return Bi(_re.compile(pattern, flags))


def search(pattern, string, flags=0):
    return _compiled(pattern, flags).search(string)


def match(pattern, string, flags=0):
    return _compiled(pattern, flags).match(string)


# Checks of a VALUE's shape (a date is YYYY-MM-DD, a code is letters and digits) read the value as written, never its gloss.
fullmatch, findall = _re.fullmatch, _re.findall


# ---------------------------------------------------------------------------------------------------------------------
# Money. "$1,284.20" (US), "$1.284,20" and "1.284,20 €" (Spain, most of South America), "$1 284,20", "84,20 EUR".
_CUR_BEFORE = r'(?:US\$|U\$S|MX\$|R\$|S/\.?|\$|€|£|USD|EUR|MXN|COP|ARS|CLP|PEN)'
_CUR_AFTER = r'(?:€|£|\$|USD|EUR|MXN|COP|ARS|CLP|PEN|euros?|dolares?|dólares?|pesos?)'
_NUM = r'\d{1,3}(?: \d{3})+[.,]\d{2}(?!\d)|\d{1,3}(?:[.,\u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?'
MONEY_ANY = _re.compile(r'(?:%s\s?(%s))|(?:(?<![\w.,])(%s)\s?%s(?![a-z]))' % (_CUR_BEFORE, _NUM, _NUM, _CUR_AFTER), _re.I)


def number(text):
    """One written amount as a number, or None. The LAST separator followed by one or two digits is the decimal point;
    a separator followed by exactly three digits groups thousands ("1.284" is one thousand two hundred eighty-four)."""
    t = _re.sub(r'[\u00a0\u202f ]', '', str(text or ''))
    if not _re.fullmatch(r'\d[\d.,]*', t):
        return None
    m = _re.search(r'[.,](\d{1,2})$', t)
    if m:
        whole, dec = t[:m.start()], m.group(1)
    else:
        whole, dec = t, ''
    whole = _re.sub(r'[.,]', '', whole)
    if not whole.isdigit():
        return None
    try:
        return float(whole + ('.' + dec if dec else ''))
    except ValueError:
        return None


def amounts(text):
    """Every money amount in text, as numbers, in the order they appear."""
    out = []
    for m in MONEY_ANY.finditer(text or ''):
        v = number(m.group(1) or m.group(2))
        if v is not None:
            out.append(v)
    return out


def has_money(text):
    return bool(MONEY_ANY.search(text or ''))


# ---------------------------------------------------------------------------------------------------------------------
# What language a page is in, from its commonest small words. Only English and Spanish have rules; the others are told
# apart so that a French or German page is not taken for one of the two.
_WORDS = {
    'en': 'the and of to is in for with you your that this are on be or by an as have from at not we can will it our all more',
    'es': 'el los las una con del y es su al pero este esta mas muy tambien sus hay ya sin para por que se lo le como nuestro sobre tu si',
    'fr': 'les des une est pour dans avec sur pas vous votre nous ce cette aux du au et ou mais plus tout sont par qui',
    'pt': 'os uma com nao para em do da dos das ao voce seu sua mais muito tambem ja sem mas pelo pela se que e um',
    'it': 'il gli che non per sono con della delle dei nel alla piu anche questo questa tuo tua come ma una di e un',
    'de': 'der die das und ist nicht mit fur von sie ein eine den dem zu auf im auch sich wir ihr oder aber bei',
}
_LEX = {k: frozenset(v.split()) for k, v in _WORDS.items()}


def page_language(text):
    """'en', 'es', 'other', or '' when there is too little to judge by (fewer than 40 words, unless they are plainly Spanish)."""
    words = _re.findall(r'[a-z]+', fold(str(text or '')[:20000]))
    if len(words) < 40:
        # Too short to tell every language, but enough to say Spanish: three Spanish small words or more, and no English one.
        es = sum(1 for w in words if w in _LEX['es'])
        return 'es' if es >= 3 and not any(w in _LEX['en'] for w in words) else ''
    score = {k: sum(1 for w in words if w in lex) for k, lex in _LEX.items()}
    best = max(score, key=lambda k: score[k])
    if score[best] < max(4, len(words) * 0.04):
        return 'other'
    # English and Spanish win a near tie: their rules exist, and their pages often quote other languages.
    for k in ('en', 'es'):
        if score[k] >= score[best] * 0.9:
            return k
    return 'other'

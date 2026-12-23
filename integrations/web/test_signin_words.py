"""0.59.0: sign-in pages in Spanish, the server's half (signin_words.py), held to the same answers as the computer's (signin_words.cjs):
signin_words_cases.json. And the rules that read through it: what may be pressed on the way to a sign-in form (signin_map.py), what the
assistant may do on a sign-in's second screen (signin_vault.py), the buttons listed on the owner's sign-in page (site_logins.py)."""
import json
import os
import unittest

os.environ.setdefault('PROCURATOR_NO_KEYS', '1')
import signin_map as SM
import signin_vault as SV
import signin_words as W
import test_page_lang as TPL

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = json.load(open(os.path.join(HERE, 'signin_words_cases.json'), encoding='utf-8'))


def control(label, **more):
    return {'ref': 'e1', 'tag': 'button', 'type': 'button', 'role': '', 'label': label, 'visible': True, 'enabled': True, **more}


class Reader(unittest.TestCase):
    def test_the_same_readings_as_the_computer(self):
        for es, en in CASES['read']:
            self.assertEqual(W.es(es), en, es)
        for es, en in CASES['box']:
            self.assertEqual(W.es(es, True), en, es)

    def test_english_comes_back_as_the_same_text(self):
        for t in CASES['same']:
            self.assertIs(W.es(t), t)


class Presses(unittest.TestCase):
    def test_never_looser_than_english(self):
        for es, en in CASES['refused']:
            self.assertTrue(SM.press_problem(control(en)), en)
            self.assertTrue(SM.press_problem(control(es)), es)
        for en, es in TPL.WIDER + TPL.PAIRS:
            if SM.press_problem(control(en)):
                self.assertTrue(SM.press_problem(control(es)), es + ' (' + en + ')')

    def test_account_buttons_are_refused_and_sign_in_buttons_are_not(self):
        for l in ('Create account', 'Delete account', 'Cancel my account', 'Remove account', 'Crear cuenta', 'Eliminar cuenta'):
            self.assertIn('create-account', SM.press_problem(control(l)) or '', l)
        for l in ('Sign in', 'Sign In / Register', 'Sign in or create account', 'My account', 'Account', 'Welcome back', 'Iniciar sesión', 'Acceder', 'Ingresar', 'Entrar',
                  'Iniciar sesión / Registrarse', 'Inicia sesión o crea una cuenta', 'Mi cuenta', 'Ya tengo una cuenta', 'Continuar', 'Siguiente', 'Usar contraseña'):
            self.assertIsNone(SM.press_problem(control(l)), l)

    def test_the_bench_reads_the_computers_own_rule(self):
        import signin_bench as SB
        for l in ('Continue', 'Continuar', 'Siguiente', 'Usar contraseña', 'Enviarme un código por SMS'):
            self.assertTrue(SB.ALLOW_AFTER.search(l), l)
        for l in ('Pay', 'Pagar', 'Aceptar', 'Cerrar sesión'):
            self.assertFalse(SB.ALLOW_AFTER.search(l), l)

    def test_private_extra_boxes(self):
        for l in ('PIN', 'Date of birth', 'Fecha de nacimiento', 'Clave dinámica', 'Cédula de identidad', 'Número de tarjeta', 'Respuesta secreta', 'DNI'):
            self.assertTrue(SM.SECRET_LIKE.search(l), l)
        for l in ('Institution', 'Institución', 'Empresa', 'País', 'Región', 'Sucursal'):
            self.assertFalse(SM.SECRET_LIKE.search(l), l)


class SecondScreen(unittest.TestCase):
    """What a site asks between the password and the account, and what the assistant may do there."""
    ASKS = [('Verify your identity. Send code via:', 'Verifique su identidad. Enviar el código por:'), ('Enter the code we sent to your phone', 'Ingrese el código que enviamos a su celular'),
            ('Trust this device?', '¿Confiar en este dispositivo?'), ('Stay signed in?', '¿Mantener la sesión iniciada?'), ('Two-step verification', 'Verificación en dos pasos'),
            ('Security question', 'Pregunta de seguridad'), ("We've sent you a code", 'Le hemos enviado un código'), ("Didn't get the code?", '¿No recibió el código?'), ('Try another way', 'Probar otro método')]

    def snap(self, text, **more):
        return {'url': 'https://www.example.com/x', 'title': '', 'text': text, 'controls': [], **more}

    def test_a_screen_that_still_asks(self):
        for en, es in self.ASKS:
            self.assertTrue(SV.asks_page(self.snap(en)), en)
            self.assertTrue(SV.asks_page(self.snap(es)), es)
        for t in ('Welcome. Two orders.', 'Bienvenido. Tiene dos pedidos.', 'Sus movimientos del mes'):
            self.assertFalse(SV.asks_page(self.snap(t)), t)

    def test_never_on_a_page_where_something_is_bought(self):
        for url in ('https://www.example.com/checkout', 'https://www.example.com/es/carrito', 'https://www.example.com/pago/confirmar'):
            self.assertFalse(SV.asks_page(self.snap('Verifique su identidad. Verify your identity', url=url)), url)

    def test_a_password_box_is_the_vaults_and_a_code_box_is_not(self):
        text = 'Verifique su identidad. Ingrese el código'
        for label, ok in (('Contraseña', False), ('Clave', False), ('Password', False), ('Clave dinámica', True), ('Código de verificación', True), ('Código SMS', True), ('Security code', True)):
            snap = self.snap(text, controls=[{'type': 'password', 'tag': 'input', 'label': label}])
            self.assertEqual(SV.asks_page(snap), ok, label)

    def problem(self, kind, label, value=None, **more):
        c = control(label, **more)
        return SV.second_step_problem(kind, c, [c], value, {'example.com'})

    def test_what_stays_with_the_owner(self):
        for en, es in (("I'm not a robot", 'No soy un robot'), ('Create account', 'Crear cuenta'), ('Forgot password?', '¿Olvidó su contraseña?'), ('Change phone', 'Cambiar teléfono'), ('Delete account', 'Eliminar cuenta'),
                       ('Pay now', 'Pagar ahora'), ('I agree', 'Acepto'), ('Accept terms', 'Aceptar los términos'), ('Sign out', 'Cerrar sesión'), ('Cancel', 'Cancelar'), ('Continue with Google', 'Continuar con Google')):
            self.assertTrue(self.problem('click', en), en)
            self.assertTrue(self.problem('click', es), es)
        for en, es in (('Send code', 'Enviar código'), ('Continue', 'Continuar'), ('Verify', 'Verificar'), ('Not now', 'Ahora no'), ('Text message', 'Mensaje de texto')):
            self.assertIsNone(self.problem('click', en), en)
            self.assertIsNone(self.problem('click', es), es)

    def test_boxes(self):
        for l in ('Password', 'Contraseña', 'Clave', 'Card number', 'Número de tarjeta', 'Número de cuenta bancaria'):
            self.assertTrue(self.problem('fill', l, '123456', tag='input', type='text'), l)
        for l in ('Code', 'Código', 'Clave dinámica', 'Código de verificación'):
            self.assertIsNone(self.problem('fill', l, '123456', tag='input', type='text'), l)


if __name__ == '__main__':
    unittest.main()

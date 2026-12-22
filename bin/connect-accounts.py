#!/usr/bin/env python3
"""Console setup: model key, Telegram bot, and pairing your phone — typed hidden, never printed, never sent to chat.

    sudo python3 bin/connect-accounts.py                 # everything (what the installer offers in the terminal)
    sudo python3 bin/connect-accounts.py --anthropic-only
    sudo python3 bin/connect-accounts.py --telegram-only # new bot token and re-pair, keeping the model key
    sudo python3 bin/connect-accounts.py --lang es       # in Spanish (0.58.8; without it, the language this server has)

Pairing needs no code and no user-id lookup: the script prints a link (https://t.me/<your bot>?start=<one-time code>); open it on
your phone and press Start. Whoever presses Start with that link becomes the owner: config/owner.json and PROCURATOR_OWNER_ID are
written, and the Telegram channel is set to an allow-list holding only you (integrations/web/setup_core.py).

The browser does the same thing: the installer prints a one-time setup link (integrations/web/setup_wizard.py).
"""
import argparse
import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'integrations' / 'web'))
import i18n  # noqa: E402
import setup_core as core  # noqa: E402

LANG = ['en']           # 0.58.8: set in main(); every sentence below is written in both languages


def t(en, es):
    return es if LANG[0] == 'es' else en


def why(e):
    """A SetupError in the language of this setup (i18n/es.json knows setup_core's messages)."""
    return i18n.strip_keep(i18n.tr(str(e), LANG[0]))


def ask(prompt, check, attempts=3):
    for i in range(attempts):
        value = getpass.getpass(prompt).strip()
        try:
            return check(value)
        except core.SetupError as e:
            print('  ' + why(e) + ('' if i == attempts - 1 else t(' Try again.', ' Inténtelo de nuevo.')))
    raise SystemExit(t('No changes saved.', 'No se guardó ningún cambio.'))


# 0.56.1: the assistant warns before a key lapses if it knows the date (web/provider_health.py). Only the date is kept.
EXPIRY_HINT = ('If this key has an expiry date, tell your bot so it warns you 14 and 3 days before:\n'
               '  /keyexpiry anthropic YYYY-MM-DD')
EXPIRY_HINT_ES = ('Si esta clave tiene fecha de vencimiento, dígasela a su bot para que le avise 14 y 3 días antes:\n'
                  '  /keyexpiry anthropic AAAA-MM-DD')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--telegram-only', action='store_true', help='New bot token and re-pair; keep the model key.')
    mode.add_argument('--anthropic-only', action='store_true', help='Replace only the Anthropic key.')
    ap.add_argument('--timeout', type=int, default=900, help='Seconds to wait for you to press Start (default 15 minutes).')
    ap.add_argument('--lang', default='', help='es (Español) or en (English); without it, the language this server has.')
    a = ap.parse_args(argv)
    LANG[0] = i18n.normalize(a.lang) or i18n.language()
    if not sys.stdin.isatty():
        raise SystemExit(t('Run this in your own server console (input must be a terminal).', 'Ejecute esto en la consola de su propio servidor (debe ser una terminal).'))
    if os.geteuid() != 0:
        raise SystemExit(t('Run as root:  sudo python3 bin/connect-accounts.py', 'Ejecútelo como root:  sudo python3 bin/connect-accounts.py'))
    os.umask(0o077)
    box = core.Box(ROOT)
    if not box.env.exists():
        raise SystemExit(t('The box is not initialised yet. Run:  sudo bash bin/install.sh --local', 'El servidor todavía no está preparado. Ejecute:  sudo bash bin/install.sh --local'))
    env = core.read_env(box.env)

    key = None
    if not a.telegram_only:
        print(t('\nStep 1 of 3 — your AI model key', '\nPaso 1 de 3 — su clave del modelo de IA'))
        print(t('  Make one at https://console.anthropic.com/settings/keys (Create key). It starts with sk-ant- and is hidden as you paste.',
                '  Cree una en https://console.anthropic.com/settings/keys (Create key). Empieza con sk-ant- y no se ve al pegarla.'))
        key = ask(t('  Anthropic API key: ', '  Clave de API de Anthropic: '), core.verify_anthropic)
        print(t('  Checked with Anthropic: it works.', '  Comprobada con Anthropic: funciona.'))
        if a.anthropic_only:
            core.write_env(box.env, {'ANTHROPIC_API_KEY': key})
            print(t('Saving and restarting the assistant…', 'Guardando y reiniciando el asistente…'), flush=True)
            try:
                box.start_gateway()
            except core.SetupError as e:
                # 0.56.1 (Dec 2): a slow restart ended this script with a traceback although the key was saved and the
                # assistant came up a minute later.
                print(t('The key is saved, but the restart was not confirmed: %s', 'La clave se guardó, pero no se confirmó el reinicio: %s') % why(e))
                print(t('Check it in a minute:  docker compose ps openclaw-gateway   (it should say "healthy")', 'Compruébelo en un minuto:  docker compose ps openclaw-gateway   (debe decir "healthy")'))
                print(t('If it is not healthy then:  docker compose up -d --no-build --force-recreate openclaw-gateway', 'Si entonces no dice healthy:  docker compose up -d --no-build --force-recreate openclaw-gateway'))
                print(t(EXPIRY_HINT, EXPIRY_HINT_ES))
                return 0
            print(t('Done. The new key is in use.', 'Listo. La clave nueva ya está en uso.'))
            print(t(EXPIRY_HINT, EXPIRY_HINT_ES))
            return 0
    elif not core.ANTHROPIC_KEY.fullmatch(env.get('ANTHROPIC_API_KEY', '')):
        raise SystemExit(t('No saved Anthropic key. Run without --telegram-only first.', 'No hay una clave de Anthropic guardada. Ejecútelo primero sin --telegram-only.'))

    print(t('\nStep 2 of 3 — your Telegram bot', '\nPaso 2 de 3 — su bot de Telegram'))
    print(t('  On your phone open Telegram › @BotFather › /newbot › any name › a username ending in "bot".',
            '  En su teléfono abra Telegram › @BotFather › /newbot › cualquier nombre › un nombre de usuario que termine en "bot".'))
    print(t('  BotFather replies with a token like 123456789:AA… — paste it here (hidden).', '  BotFather responde con un token como 123456789:AA… — péguelo aquí (no se ve).'))
    bot = ask(t('  Bot token: ', '  Token del bot: '), core.verify_bot)
    print(t('  Found your bot: @%s', '  Encontré su bot: @%s') % bot['username'])

    print(t('\nStep 3 of 3 — connect your phone', '\nPaso 3 de 3 — conecte su teléfono'))
    code = core.new_code()
    print(t('  Open this link ON YOUR PHONE and press Start:\n\n      %s\n', '  Abra este enlace EN SU TELÉFONO y pulse Iniciar (Start):\n\n      %s\n') % core.pair_link(bot['username'], code))
    print(t('  (Whoever presses Start with this link becomes the only person the assistant listens to.)', '  (Quien pulse Iniciar con este enlace será la única persona a la que el asistente obedece.)'))
    print(t('  Waiting…', '  Esperando…'), flush=True)
    try:
        owner = core.wait_for_start(bot['token'], code, timeout_s=a.timeout)
    except core.GatewayBusy:
        print(t('  The assistant is currently reading this bot; pausing it for a moment…', '  El asistente está leyendo este bot; se pausa un momento…'), flush=True)
        box.stop_gateway()
        owner = core.wait_for_start(bot['token'], code, timeout_s=a.timeout)
    except core.SetupError as e:
        raise SystemExit('  ' + why(e) + t(' No changes saved.', ' No se guardó ningún cambio.'))
    who = ' '.join(x for x in (owner.get('first_name'), owner.get('last_name')) if x) or t('you', 'usted')
    print(t('  Paired with %s.', '  Vinculado con %s.') % who)

    print(t('\nSaving and restarting the assistant (about a minute)…', '\nGuardando y reiniciando el asistente (cerca de un minuto)…'), flush=True)
    tz = env.get('OPENCLAW_TZ', '')
    try:
        out = core.finish(box, key, bot, owner, timezone=tz, language=LANG[0])
    except core.SetupError as e:
        raise SystemExit(why(e))
    print(t('\nDone. %s now answers only to %s on Telegram.', '\nListo. Ahora %s solo le responde a %s en Telegram.') % (out['bot'], who))
    print(t('Next: say hi to your bot — it asks a few quick questions (what to call you, he/she/they, what you need).',
            'Ahora salude a su bot: le hará unas preguntas rápidas (cómo llamarle, cómo referirse a usted, en qué necesita ayuda).'))
    print(t('Then send /panel and open Accounts to connect iCloud and Gmail.', 'Después envíe /panel y abra Cuentas para conectar iCloud y Gmail.'))
    return 0


if __name__ == '__main__':
    sys.exit(main())

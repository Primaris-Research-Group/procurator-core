"""The real Reminders companion (integrations/icloud-assets/macos/reminders.py) on Linux: its own engine and its own private files, with
reminders_fixture.py in place of the EventKit app. Only what macOS itself answers is replaced.

  python3 mac_reminders.py FOLDER serve        FOLDER holds pairing.json, world.json and who.json ([user, account], as macOS would say)
"""
import importlib.util
import json
import os
import sys

MACOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'integrations', 'icloud-assets', 'macos')


def module(name):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name + '_under_test', os.path.join(MACOS, name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load(folder):
    m = module('reminders')
    m.c.HOME = str(folder)
    m.OPEN = [sys.executable, '-I', '-B', os.path.join(MACOS, 'reminders_fixture.py'), os.path.join(str(folder), 'world.json')]

    def who():
        with open(os.path.join(str(folder), 'who.json')) as f:
            return json.load(f)
    m.c.this_mac, m.c.this_account = lambda: who()[0], lambda: who()[1]
    return m


if __name__ == '__main__':
    companion = load(sys.argv[1])
    companion.c.ES[0] = False
    companion.Engine().serve(sys.stdin.buffer, sys.stdout.buffer) if sys.argv[2:] == ['serve'] else sys.exit(2)

"""The real Mac companion (integrations/icloud-assets/macos/companion.py) on Linux: its own engine and its own notes.js, run by Node with
made-up notes (harness.js) in place of osascript and Notes. Only what macOS itself answers is replaced.

  python3 mac_companion.py FOLDER serve        FOLDER holds pairing.json, world.json and who.json ([user, account], as macOS would say)
"""
import importlib.util
import json
import os
import shutil
import sys

MACOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'integrations', 'icloud-assets', 'macos')


def load(folder):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('mac_companion_under_test', os.path.join(MACOS, 'companion.py'))
    c = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(c)
    c.HOME = str(folder)
    c.OSASCRIPT = [shutil.which('node'), os.path.join(MACOS, 'harness.js'), os.path.join(MACOS, 'notes.js'), os.path.join(str(folder), 'world.json')]

    def who():
        with open(os.path.join(str(folder), 'who.json')) as f:
            return json.load(f)
    c.this_mac, c.this_account = lambda: who()[0], lambda: who()[1]
    return c


if __name__ == '__main__':
    companion = load(sys.argv[1])
    companion.ES[0] = False
    companion.Engine().serve(sys.stdin.buffer, sys.stdout.buffer) if sys.argv[2:] == ['serve'] else sys.exit(2)

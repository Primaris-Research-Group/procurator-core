#!/usr/bin/env python3
"""The Reminders companion against the real Reminders app, on one empty list the owner made for it. By hand, at the Mac, never from a server.

  python3 disposable_list_test.py          after install-reminders.sh; from this folder, it is not installed

Make a list called exactly "PROCURATOR TEST" in your iCloud account and leave it empty. This writes a few test reminders into that list and
nowhere else, and reads them back. It does not use or change the pairing. It cannot delete: remove the list yourself afterwards.
"""
import importlib.util
import os
import sys

LIST = 'PROCURATOR TEST'
INSTALLED = os.path.expanduser('~/Library/Application Support/PROCURATOR/icloud-reminders/reminders.py')


def load(path):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('procurator_reminders_installed', path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(m, read=lambda: sys.stdin.readline()):
    try:
        got = m.ask('accounts', wait=180)
        hits = [(s['id'], x) for s in got['sources'] for x in s['lists'] if x['name'] == LIST]
        if len(got['sources']) != 1 or got['sharing'] is not True or len(hits) != 1 or hits[0][1]['shared'] is not False:
            print('  STOPPED: there is not exactly one list called "%s", plainly not shared, in one iCloud account. Nothing was written.' % LIST)
            return 1
        source, place = hits[0][0], hits[0][1]['id']
        if m.ask('items', source=source, lists=[place]) != {'rows': [], 'closed': []}:
            print('  STOPPED: the list is not empty. Nothing was written.')
            return 1
    except m.Refusal as e:
        print('  STOPPED: %s. Nothing was written.' % e)
        return 1
    print('  This writes test reminders into the empty list "%s". Type TEST to go on.' % LIST)
    if read().strip() != 'TEST':
        print('  Stopped. Nothing was written.')
        return 1
    pairing = {**m.SYNTHETIC, 'source': source, 'lists': [place]}
    engine = m.Engine(lambda: pairing, m.ask, lambda *_: (pairing['user'], pairing['account']))
    go, ref, failures = m.caller(engine, pairing), m.c.scope_of(pairing)['reminders'][0], []

    def check(what, ok):
        print(('  PASS  ' if ok else '  FAIL  ') + what)
        if not ok:
            failures.append(what)
    m.checks(go, ref, check)
    print('  Now add two reminders to that list by hand, in the Reminders app:\n'
          '    "By hand"     with a note, a flag, a tag, an alert at a time and a subtask\n'
          '    "Repeating"   every week\n'
          '  Then press Return.')
    read()
    rows = {r['title']: r for r in m.everything(go, ref)}
    hand, again = rows.get('By hand'), rows.get('Repeating')
    check('both are found, and the repeating one is known as such', bool(hand and again) and again['recurring'] and not hand['recurring'])
    if hand and again:
        check('a new title leaves its alert, note and date as they were', go('reminders.edit', list=ref, item=hand['id'], rev=hand['rev'], title='By hand, renamed').get('ok') is True)
        check('the repeating one is not completed', go('reminders.complete', list=ref, item=again['id'], rev=again['rev']).get('error') == 'unsafe')
    print('  Look in Reminders: "By hand, renamed" must still have its note, flag, tag, alert and subtask. EventKit does not show all of these to a program.\n'
          '  Then delete the list "%s" yourself.' % LIST)
    print('  %d failed.' % len(failures) if failures else '  All good, on this Mac. This does not show that iCloud has synced it: look on another device.')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(run(load(INSTALLED)))

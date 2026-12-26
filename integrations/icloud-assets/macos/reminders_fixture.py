#!/usr/bin/env python3
"""Made-up reminders in a JSON file, answering as the app does (Reminders.swift): for "reminders.py diagnose" and Core's tests. No EventKit.

  python3 reminders_fixture.py WORLD REQUEST ANSWER

World: {access, sharing, sources: [{id, title, type, lists: [{id, name, shared, readonly, items: [a reminder as the app tells it]}]}], faults, log}
faults: {COMMAND: "before" | "lost" | "crash" | "garble"}; {"race": {cmd, id, set}} an edit made just before that command looks.
It shows that the companion treats these answers rightly. It cannot show that EventKit gives them.
"""
import datetime as dt
import hashlib
import json
import sys
from zoneinfo import ZoneInfo


class No(Exception):
    pass


def seal(r):
    return {**r, 'seal': hashlib.sha256(json.dumps({k: v for k, v in r.items() if k != 'seal'}, sort_keys=True).encode()).hexdigest()}


def blank(ref, place, title, **more):
    """A reminder as the app tells it. Core's tests make theirs with this too."""
    return seal({'id': ref, 'list': place, 'title': title, 'notes': '', 'due': None, 'start': None, 'completed': False, 'completed_at': None, 'created': '1',
                 'modified': '1', 'priority': 0, 'url': None, 'location': None, 'recurring': False, 'rules': [], 'alarms': [], 'shared': False, **more})


def checked_due(d):
    """As the app: the day exists, the clock time exists in the zone, and the offset is that of its first occurrence."""
    if d is None:
        return None
    try:
        if d['time'] is None:
            dt.date.fromisoformat(d['day'])
            return d
        zone = ZoneInfo(d['zone'])
        wall = dt.datetime.fromisoformat(d['day'] + 'T' + d['time'])
    except (ValueError, KeyError):
        raise No('denied') from None
    t = wall.replace(tzinfo=zone)
    if t.astimezone(dt.timezone.utc).astimezone(zone).replace(tzinfo=None) != wall or t.utcoffset().total_seconds() != d['offset']:
        raise No('denied')
    return d


def answer(w, q, save):
    cmd, faults, touched = q['cmd'], w.get('faults', {}), []
    try:
        if w.get('access', True) is not True:
            raise No('permission')
        good = [s for s in w['sources'] if s['type'] == 'caldav' and s['title'] == 'iCloud']
        if cmd == 'accounts':
            return {'ok': True, 'out': {'sharing': w.get('sharing', True), 'sources': [{'id': s['id'], 'lists': [
                {'id': x['id'], 'name': x['name'], 'shared': x.get('shared', False)} for x in s['lists']]} for s in good]}}
        source = next((s for s in good if s['id'] == q['source']), None)
        if not source:
            raise No('mismatch')
        lists = {x['id']: x for x in source['lists']}
        if cmd == 'lists':
            return {'ok': True, 'out': [{'id': i, 'name': lists[i]['name'], 'shared': lists[i].get('shared', False)} for i in q['lists'] if i in lists]}
        if cmd == 'items':
            open_ = [i for i in q['lists'] if i in lists and lists[i].get('shared', False) is False]
            return {'ok': True, 'out': {'rows': [r for i in open_ for r in lists[i]['items']], 'closed': [i for i in q['lists'] if i not in open_]}}
        place = lists.get(q['list'])
        if not place or place.get('shared', False) is not False or place.get('readonly'):
            raise No('denied')
        due = checked_due(q.get('due'))
        race = faults.get('race')
        if race and race['cmd'] == cmd:
            for i, r in enumerate(place['items']):
                if r['id'] == race['id']:
                    place['items'][i] = seal({**r, **race['set']})
            save()
        tick = str(w.setdefault('clock', 1) + 1)
        if cmd == 'create':
            r = blank('made-' + tick, q['list'], q['title'], due=due, created=tick, modified=tick)
        else:
            hits = [r for r in place['items'] if r['id'] == q['id']]
            if len(hits) != 1:
                raise No('denied')
            if hits[0]['seal'] != q['seal']:
                raise No('stale')
            if hits[0]['recurring'] is not False:
                raise No('unsafe')
            done = {'complete': {'completed': True, 'completed_at': tick}, 'reopen': {'completed': False, 'completed_at': None}}
            r = seal({**hits[0], **(done.get(cmd) or {k: q[k] for k in ({'edit': ('title',), 'reschedule': ('due',)}[cmd])}), 'modified': tick})
        touched.append(True)
        if faults.get(cmd) == 'before':
            raise No('failed')
        if faults.get(cmd) == 'garble':
            r = seal({**r, 'alarms': [], 'priority': 9})
        w['clock'] += 1
        place['items'] = [x for x in place['items'] if x['id'] != r['id']] + [r]
        w.setdefault('log', []).append(cmd + ' ' + r['id'])
        save()
        if faults.get(cmd) == 'crash':
            sys.exit(3)
        if faults.get(cmd) == 'lost':
            raise No('failed')
        return {'ok': True, 'out': r}
    except No as e:
        return {'ok': False, 'error': 'unknown' if touched else str(e)}


def main(world, request, reply):
    with open(world) as f:
        w = json.load(f)
    with open(request) as f:
        q = json.load(f)

    def save():
        with open(world, 'w') as f:
            json.dump(w, f)
    a = answer(w, q, save)
    with open(reply, 'w') as f:
        json.dump(a, f)


if __name__ == '__main__':
    main(*sys.argv[1:])

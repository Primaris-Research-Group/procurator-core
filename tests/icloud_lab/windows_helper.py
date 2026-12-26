"""A stand-in for the Windows helper: the same frames on the same pipe, synthetic items, no Windows and no iCloud.

  python3 windows_helper.py WORLD.json serve

The world file is read again for every request, so a test can change the PC between two frames. `faults` makes it misbehave.
Every request is appended to WORLD.json.log.
"""
import base64
import hashlib
import json
import struct
import sys
import time

CHUNK = 768 * 1024


def answer(w, f, held):
    op, fault = f['op'], w.get('faults', {}).get(f['op'])
    if fault == 'die':
        sys.exit(3)
    if fault == 'hang':
        time.sleep(30)
    if isinstance(fault, dict) and 'error' in fault:
        return {'ok': False, 'error': fault['error']}
    if op == 'hello':
        return {'ok': True, 'cap': w.get('cap', 'icloud-assets.v1'), 'max_chunk': CHUNK, 'enabled': w['enabled'], 'bind': w['bind'], 'scope': w['scope']}
    if not w['enabled']:
        return {'ok': False, 'error': 'off'}
    if f['bind'] != w['bind']:
        return {'ok': False, 'error': 'mismatch'}
    row = lambda i: {k: v for k, v in i.items() if k not in ('text', 'times', 'b64')}
    if op == 'list':
        rows = [row(i) for i in w['items'] if i['kind'] == f['kind'] and f['query'].lower() in i['name'].lower()]
        return {'ok': True, 'rows': rows, 'truncated': False, 'hidden': w.get('hidden', 0)}
    if op == 'chunk':
        data = held.get(f['transfer'], b'')[f['seq'] * CHUNK:(f['seq'] + 1) * CHUNK]
        if fault == 'short':
            data = data[:-1]
        if fault == 'flip':
            data = bytes([data[0] ^ 1]) + data[1:]
        return {'ok': True, 'seq': f['seq'], 'data': base64.b64encode(data).decode()}
    if op == 'close':
        held.pop(f['transfer'], None)
        return {'ok': True}
    hits = [i for i in w['items'] if i['id'] == f['item'] and i['kind'] == f['kind']]
    if op == 'open':
        data = base64.b64decode(hits[0]['b64']) if 'b64' in hits[0] else hits[0]['text'].encode() * hits[0].get('times', 1)
        tid = hashlib.sha256(f['id'].encode()).hexdigest()[:32]
        held[tid] = data
        return {'ok': True, 'transfer': tid, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    rows = [row(i) for i in hits]
    if op == 'hydrate':
        for r in rows:
            r['local'] = True
    return {'ok': True, 'rows': rows, 'truncated': False, 'hidden': 0}


def main(world):
    held = {}
    while True:
        head = sys.stdin.buffer.read(4)
        if len(head) < 4:
            return
        f = json.loads(sys.stdin.buffer.read(struct.unpack('>I', head)[0]))
        with open(world + '.log', 'a') as log:
            log.write(json.dumps(f) + '\n')
        with open(world) as src:
            w = json.load(src)
        r = json.dumps({'v': 1, 'id': f['id'], **answer(w, f, held)}).encode()
        size = 2 ** 31 if w.get('faults', {}).get(f['op']) == 'huge' else len(r)
        sys.stdout.buffer.write(struct.pack('>I', size) + r)
        sys.stdout.buffer.flush()
        if f['op'] == w.get('after', {}).get('op'):          # something changes on the PC right after this frame
            for path, value in w['after']['set']:
                at = w
                for k in path[:-1]:
                    at = at[k]
                at[path[-1]] = value
            w.pop('after')
            with open(world, 'w') as out:
                json.dump(w, out)


if __name__ == '__main__':
    main(sys.argv[1])

"""What the Windows source may do. Pure functions; every unknown, missing or oddly typed value is a refusal."""
import re

BIND = ('pc', 'user', 'account', 'epoch', 'model')      # what the owner pinned; all five must still be true
READS = ('drive.search', 'drive.read', 'photos.read', 'photos.analyze')
PREVIEWS = ('library.import',)                          # never runs from here: it only leads to a preview the owner decides on
KINDS = ('drive', 'photos')
REF = re.compile(r'[a-f0-9]{16,64}')                    # opaque references only: a file name or a path never matches
REV = re.compile(r'[A-Za-z0-9._:-]{1,64}')               # a token of the helper's own. Free words would reach the model outside the fence
ROW = ('id', 'kind', 'rev', 'root', 'private', 'redirect', 'epoch', 'local')


def _epoch(v):
    return type(v) is int and v > 0


def _text(v):
    return isinstance(v, str) and 0 < len(v) <= 200


def route(pin, live, op):
    """'windows' (read there), 'preview' (prepare an import preview) or 'denied'. There is no other source to fall back to."""
    if not isinstance(op, str) or op not in READS + PREVIEWS or not isinstance(pin, dict) or not isinstance(live, dict):
        return 'denied'
    for k in BIND:
        want = pin.get(k)
        if not (_epoch(want) if k == 'epoch' else _text(want)) or type(live.get(k)) is not type(want) or live[k] != want:
            return 'denied'
    if live.get('online') is not True or live.get('enabled') is not True:
        return 'denied'
    return 'windows' if op in READS else 'preview'


def select(scope, rows, ref, rev):
    """'ready', 'not_local', 'stale' or 'denied' for one item, by its opaque reference and the revision the caller saw."""
    if not isinstance(scope, dict) or not _epoch(scope.get('epoch')) or not isinstance(rows, (list, tuple)):
        return 'denied'
    if not isinstance(ref, str) or not REF.fullmatch(ref) or not isinstance(rev, str) or not REV.fullmatch(rev) or not all(isinstance(r, dict) for r in rows):
        return 'denied'
    hits = [r for r in rows if r.get('id') == ref]
    if len(hits) != 1:                                  # not listed, or two items answer to one reference
        return 'denied'
    row = hits[0]
    if any(k not in row for k in ROW) or row['kind'] not in KINDS or not _text(row['rev']) or type(row['local']) is not bool:
        return 'denied'
    roots = scope.get(row['kind'])
    if not isinstance(roots, (list, tuple)) or not _text(row['root']) or row['root'] not in roots:
        return 'denied'
    if type(row['epoch']) is not int or row['epoch'] != scope['epoch'] or row['private'] is not True or row['redirect'] is not False:
        return 'denied'
    if row['rev'] != rev:
        return 'stale'
    return 'ready' if row['local'] else 'not_local'

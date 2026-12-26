"""A safe copy of one JPEG or PNG, for reading it once: the same pixels at the same size, and nothing else the file carried.

derive() decides the type from the bytes, never from a name, and builds a new file from only the parts that draw the picture. Location,
camera, dates, owner names, comments, colour profiles, embedded thumbnails and anything after the end of the picture do not come along.
The way up is kept (a number from 1 to 8, written into a new, otherwise empty tag): without it a page photographed sideways is unreadable.
The original is never changed.

Standard library only, so the rules hold on a server without Pillow:
  PNG   unpacked in bounded steps, every row checked, packed again
  JPEG  rebuilt from its checked tables and scans. The compressed pixels are copied, not decoded: no quality is lost, and what a JPEG
        reader makes of them is limited by the size checked here
Other types (HEIC, GIF, WebP and so on) are refused by name: there is no tested converter on the server.
"""
import re
import struct
import time
import zlib

MAX_BYTES = 25 * 1024 * 1024         # library.MAX_UPLOAD; a test keeps the two equal
MAX_OUT = 30 * 1024 * 1024
MAX_SIDE = 16384
MAX_PIXELS = 50_000_000              # a 48-megapixel phone photo fits
MAX_RAW = 256 * 1024 * 1024          # unpacked PNG rows, counted before unpacking; they are never all in memory
MAX_PARTS = 20000                    # segments or chunks in one file
MAX_SCANS = 24                       # a progressive JPEG has about ten; each one costs a reader a pass over the whole picture
DECODE_S = 20
STEP = 1024 * 1024
PNG = b'\x89PNG\r\n\x1a\n'
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))
MARKER = re.compile(rb'\xff[^\x00\xff\xd0-\xd7]')      # the next real marker after compressed data
HEIF = (b'heic', b'heix', b'hevc', b'hevx', b'heim', b'heis', b'mif1', b'msf1', b'avif', b'avis')


class Unusable(Exception):
    """status: 'invalid', 'unsupported' or 'too_large'. why: one fixed word, never anything from the file."""

    def __init__(self, status, why):
        super().__init__(why)
        self.status, self.why = status, why


def other_type(raw):
    """The name of a picture type this server does not read, or None."""
    if raw[4:8] == b'ftyp' and raw[8:12] in HEIF:
        return 'avif' if raw[8:11] == b'avi' else 'heic'
    if raw[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        return 'webp'
    if raw[:4] in (b'II*\0', b'MM\0*'):
        return 'tiff'
    return None


def derive(raw, clock=time.monotonic):
    """(the safe copy, {'type', 'width', 'height'}). Raises Unusable."""
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise Unusable('invalid', 'not_a_picture')
    if len(raw) > MAX_BYTES:
        raise Unusable('too_large', 'bytes')
    raw, end = bytes(raw), clock() + DECODE_S

    def tick():
        if clock() > end:
            raise Unusable('too_large', 'time')
    if raw.startswith(PNG):
        mime, make = 'image/png', _png
    elif raw.startswith(b'\xff\xd8\xff'):
        mime, make = 'image/jpeg', _jpeg
    else:
        kind = other_type(raw)
        raise Unusable('unsupported', kind) if kind else Unusable('invalid', 'not_a_picture')
    try:
        out, w, h = make(raw, tick)
    except (struct.error, IndexError, zlib.error):
        raise Unusable('invalid', 'damaged') from None
    if len(out) > MAX_OUT:
        raise Unusable('too_large', 'output')
    return out, {'type': mime, 'width': w, 'height': h}


def _size(w, h):
    if not w or not h:
        raise Unusable('invalid', 'damaged')
    if w > MAX_SIDE or h > MAX_SIDE or w * h > MAX_PIXELS:
        raise Unusable('too_large', 'pixels')


def _need(ok):
    if not ok:
        raise Unusable('invalid', 'damaged')


# -------------------------------------------------------------------- the way up
def _orientation(tiff):
    """Tag 0x0112 of the first directory, 1 to 8. Anything odd is 1; nothing else is read."""
    try:
        order = {b'II*\0': '<', b'MM\0*': '>'}[tiff[:4]]
        at = struct.unpack_from(order + 'I', tiff, 4)[0]
        for i in range(min(struct.unpack_from(order + 'H', tiff, at)[0], 200)):
            tag, kind, count, value = struct.unpack_from(order + 'HHIH', tiff, at + 2 + 12 * i)
            if tag == 0x0112:
                return value if kind == 3 and count == 1 and 1 <= value <= 8 else 1
    except (KeyError, struct.error):
        pass
    return 1


def _upright(n):
    return b'MM\0*' + struct.pack('>IHHHIHHI', 8, 1, 0x0112, 3, 1, n, 0, 0)


# -------------------------------------------------------------------- PNG
def _chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))


def _png(raw, tick):
    at, parts, head, palette, clear, turn, idat, closed, ended = len(PNG), 0, None, None, None, 1, [], False, False
    while not ended:
        size, kind = struct.unpack_from('>I4s', raw, at)
        data = raw[at + 8:at + 8 + size]
        parts += 1
        _need(len(data) == size and parts <= MAX_PARTS and struct.unpack_from('>I', raw, at + 8 + size)[0] == zlib.crc32(kind + data))
        at += 12 + size
        _need((head is None) == (kind == b'IHDR'))
        closed = closed or bool(idat and kind != b'IDAT')
        if kind == b'IHDR':
            _need(size == 13)
            head = data
            w, h, depth, colour, packing, filters, laced = struct.unpack('>IIBBBBB', data)
            _need(depth in DEPTHS.get(colour, ()) and packing == filters == 0 and laced in (0, 1))
            _size(w, h)
        elif kind == b'PLTE':
            _need(palette is None and not idat and colour in (2, 3, 6) and 0 < size <= 768 and size % 3 == 0)
            palette = data
        elif kind == b'tRNS':
            if not idat and (size == {0: 2, 2: 6}.get(colour) or (colour == 3 and palette and 0 < size <= len(palette) // 3)):
                clear = data
        elif kind == b'eXIf':
            turn = _orientation(data)
        elif kind == b'acTL':
            raise Unusable('unsupported', 'animated')
        elif kind == b'IDAT':
            _need(not closed)
            idat.append(data)
        elif kind == b'IEND':
            ended = True
        else:
            _need(kind[0] & 0x20)                       # an unknown part a reader may skip is dropped; one it may not skip is an error
    _need(idat and (palette or colour != 3))
    body = _repack(idat, w, h, depth * CHANNELS[colour], laced, tick)
    out = [PNG, _chunk(b'IHDR', head)]
    if turn != 1:
        out.append(_chunk(b'eXIf', _upright(turn)))
    if palette and colour == 3:
        out.append(_chunk(b'PLTE', palette))
    if clear:
        out.append(_chunk(b'tRNS', clear))
    return b''.join(out + [_chunk(b'IDAT', body), _chunk(b'IEND', b'')]), w, h


def _repack(idat, w, h, bits, laced, tick):
    passes = [((w - x + dx - 1) // dx, (h - y + dy - 1) // dy) for x, y, dx, dy in (ADAM7 if laced else ((0, 0, 1, 1),))]
    passes = [(1 + (pw * bits + 7) // 8, ph) for pw, ph in passes if pw > 0 and ph > 0]
    total = sum(n * rows for n, rows in passes)
    if total > MAX_RAW:
        raise Unusable('too_large', 'pixels')
    lengths = (n for n, rows in passes for _ in range(rows))
    unpack, pack = zlib.decompressobj(), zlib.compressobj(6 if total <= 32 * STEP else 1)
    out, seen, row, made = [], 0, 0, 0

    def take(data):
        nonlocal seen, row, made
        tick()
        _need(seen + len(data) <= total)                # more than the picture has: a bomb, or something hidden behind it
        while row < seen + len(data):
            _need(data[row - seen] <= 4)                # each row starts with its filter
            row += next(lengths)
        seen += len(data)
        out.append(pack.compress(data))
        made += len(out[-1])
        if made > MAX_OUT:
            raise Unusable('too_large', 'output')
    for part in idat:
        while part and not unpack.eof:
            take(unpack.decompress(part, STEP))
            part = unpack.unconsumed_tail
    while not unpack.eof:
        data = unpack.decompress(b'', STEP)
        _need(data)
        take(data)
    _need(seen == total)
    return b''.join(out) + pack.flush()


# -------------------------------------------------------------------- JPEG
def _segment(marker, data):
    return b'\xff' + bytes([marker]) + struct.pack('>H', len(data) + 2) + data


def _jpeg(raw, tick):
    at, parts, frame, scans, turn, plain, adobe, body = 2, 0, None, 0, 1, False, None, []
    while True:
        tick()
        parts += 1
        _need(raw[at] == 0xFF and parts <= MAX_PARTS)
        while raw[at] == 0xFF:
            at += 1
        marker = raw[at]
        at += 1
        if marker == 0xD9:
            break
        _need(marker >= 0xC0 and not 0xD0 <= marker <= 0xD8)
        size = struct.unpack_from('>H', raw, at)[0]
        data = raw[at + 2:at + size]
        _need(size >= 2 and len(data) == size - 2)
        at += size
        if marker in (0xC0, 0xC1, 0xC2):
            _need(frame is None)
            depth, h, w, n = struct.unpack_from('>BHHB', data)
            if depth != 8 or n not in (1, 3):
                raise Unusable('unsupported', 'jpeg_kind')
            _need(len(data) == 6 + 3 * n and all(1 <= s >> 4 <= 4 and 1 <= s & 15 <= 4 for s in data[7::3]) and all(t < 4 for t in data[8::3]))
            _size(w, h)
            frame = set(data[6::3])
            _need(len(frame) == n)
        elif marker == 0xC4:
            _tables(data, lambda d, i: (d[i] >> 4 < 2 and d[i] & 15 < 4 and sum(d[i + 1:i + 17]) <= 256, 17 + sum(d[i + 1:i + 17])))
        elif marker == 0xDB:
            _tables(data, lambda d, i: (d[i] >> 4 < 2 and d[i] & 15 < 4, 65 + 64 * (d[i] >> 4)))
        elif marker == 0xDD:
            _need(len(data) == 2)
        elif marker == 0xDA:
            n = data[0]
            _need(frame and 1 <= n <= 3 and len(data) == 4 + 2 * n and set(data[1:1 + 2 * n:2]) <= frame)
            scans += 1
            if scans > MAX_SCANS:
                raise Unusable('too_large', 'scans')
            found = MARKER.search(raw, at)
            _need(found)                                # cut off before its end
            pixels = raw[at:found.start()].rstrip(b'\xff')
            _need(pixels)
            body += [_segment(marker, data), pixels]
            at = found.start()
            continue
        elif 0xC3 <= marker <= 0xCF:                    # lossless, hierarchical or arithmetic coding
            raise Unusable('unsupported', 'jpeg_kind')
        elif 0xE0 <= marker <= 0xEF or marker == 0xFE:
            if marker == 0xE0 and data[:5] == b'JFIF\0':
                plain = True
            elif marker == 0xE1 and data[:6] == b'Exif\0\0' and turn == 1:
                turn = _orientation(data[6:])
            elif marker == 0xEE and data[:5] == b'Adobe' and len(data) >= 12:
                adobe = data[11]
            continue
        else:
            _need(False)
        body.append(_segment(marker, data))
    _need(frame and scans)
    front = [b'\xff\xd8']
    if plain:
        front.append(_segment(0xE0, b'JFIF\0' + struct.pack('>HBHHBB', 0x0101, 0, 1, 1, 0, 0)))
    if turn != 1:
        front.append(_segment(0xE1, b'Exif\0\0' + _upright(turn)))
    if adobe in (0, 1):                                 # how the colours are stored; without it some pictures come out in false colours
        front.append(_segment(0xEE, b'Adobe' + struct.pack('>HHHB', 100, 0, 0, adobe)))
    return b''.join(front + body + [b'\xff\xd9']), w, h


def _tables(data, rule):
    """Whole tables, one after the other, and no byte left over."""
    at = 0
    _need(data)
    while at < len(data):
        ok, size = rule(data, at)
        at += size
        _need(ok and at <= len(data))

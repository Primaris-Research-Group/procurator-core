"""A small QR code encoder (0.57.0), standard library only: byte mode, error-correction level L, versions 1 to 13 (up to 425 bytes).

Why it exists: the first passkey belongs on the phone the owner will sign in with, and the one-time enrollment link is long. The
setup page and the passkey page show the link as a QR code drawn here (inline SVG, no script and nothing from another site), and
`procurator passkey-link` prints one in the terminal, so the link is scanned instead of pasted into a chat.

    matrix(text) -> list of rows of booleans (True = dark)       svg(text) -> an <svg> element       terminal(text) -> printable text

The encoder is checked module for module against an independent implementation in test_qr.py.
"""

# version: (error-correction codewords per block, [(blocks, data codewords per block), ...]) for level L
BLOCKS = {1: (7, [(1, 19)]), 2: (10, [(1, 34)]), 3: (15, [(1, 55)]), 4: (20, [(1, 80)]), 5: (26, [(1, 108)]), 6: (18, [(2, 68)]),
          7: (20, [(2, 78)]), 8: (24, [(2, 97)]), 9: (30, [(2, 116)]), 10: (18, [(2, 68), (2, 69)]), 11: (20, [(4, 81)]),
          12: (24, [(2, 92), (2, 93)]), 13: (26, [(4, 107)])}
ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46],
         10: [6, 28, 50], 11: [6, 30, 54], 12: [6, 32, 58], 13: [6, 34, 62]}
MAX_BYTES = 425

EXP, LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    EXP[_i], LOG[_x] = _x, _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    EXP[_i] = EXP[_i - 255]


def _mul(a, b):
    return 0 if not a or not b else EXP[LOG[a] + LOG[b]]


def _rs(data, n):
    """The n Reed-Solomon error-correction codewords for one block."""
    gen = [1]
    for i in range(n):
        gen = [(_mul(gen[j], EXP[i]) if j < len(gen) else 0) ^ (gen[j - 1] if j else 0) for j in range(len(gen) + 1)]
    gen = gen[::-1]                       # highest degree first, monic
    rem = [0] * n
    for b in data:
        f = b ^ rem[0]
        rem = rem[1:] + [0]
        for j in range(n):
            rem[j] ^= _mul(gen[j + 1], f)
    return rem


def data_capacity(version):
    return sum(c * d for c, d in BLOCKS[version][1])


def pick_version(n_bytes):
    for v in sorted(BLOCKS):
        if n_bytes <= data_capacity(v) - (2 if v < 10 else 3):
            return v
    raise ValueError('too long for a QR code here (%d bytes; the limit is %d)' % (n_bytes, MAX_BYTES))


def codewords(data, version):
    """Data codewords with padding, split into blocks, error correction added, interleaved."""
    cap = data_capacity(version)
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in range((8 if version < 10 else 16) - 1, -1, -1)]
    for b in data:
        bits += [(b >> i) & 1 for i in range(7, -1, -1)]
    bits += [0] * min(4, cap * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    cw = [int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = (0xEC, 0x11)
    cw += [pad[i % 2] for i in range(cap - len(cw))]
    ec_n, groups = BLOCKS[version]
    blocks, at = [], 0
    for count, size in groups:
        for _ in range(count):
            blocks.append(cw[at:at + size])
            at += size
    ecs = [_rs(b, ec_n) for b in blocks]
    out = []
    for i in range(max(len(b) for b in blocks)):
        out += [b[i] for b in blocks if i < len(b)]
    for i in range(ec_n):
        out += [e[i] for e in ecs]
    return out


def _mask_bit(mask, x, y):
    return (((x + y) % 2 == 0), (y % 2 == 0), (x % 3 == 0), ((x + y) % 3 == 0), ((x // 3 + y // 2) % 2 == 0), (x * y % 2 + x * y % 3 == 0),
            ((x * y % 2 + x * y % 3) % 2 == 0), (((x + y) % 2 + x * y % 3) % 2 == 0))[mask]


def _penalty(m):
    n, score = len(m), 0
    lines = [row for row in m] + [[m[y][x] for y in range(n)] for x in range(n)]
    finder = [True, False, True, True, True, False, True]
    for line in lines:
        run, prev = 0, None
        for v in line:
            if v == prev:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                run, prev = 1, v
        for i in range(n - 6):
            if line[i:i + 7] == finder:
                before = line[max(0, i - 4):i]
                after = line[i + 7:i + 11]
                if (len(before) == 4 or i < 4) and not any(before) or not any(after):
                    score += 40
    for y in range(n - 1):
        for x in range(n - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                score += 3
    dark = sum(sum(1 for v in row if v) for row in m)
    score += 10 * (abs(dark * 20 - n * n * 10) // (n * n))
    return score


def build(data, version, mask):
    """The finished symbol for these bytes, this version and this mask (0-7)."""
    n = version * 4 + 17
    m = [[False] * n for _ in range(n)]
    fn = [[False] * n for _ in range(n)]

    def put(x, y, dark):
        m[y][x], fn[y][x] = bool(dark), True

    for i in range(n):                                   # timing
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):      # finders with their separators
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < n and 0 <= y < n:
                    d = max(abs(dx), abs(dy))
                    put(x, y, d not in (2, 4))
    pos = ALIGN[version]
    for i, cy in enumerate(pos):                         # alignment
        for j, cx in enumerate(pos):
            if (i == 0 and j == 0) or (i == 0 and j == len(pos) - 1) or (i == len(pos) - 1 and j == 0):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    put(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)

    def fmt(mask):
        d = (1 << 3) | mask                              # level L = 01
        rem = d
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = ((d << 10) | rem) ^ 0x5412
        g = lambda i: (bits >> i) & 1
        for i in range(6):
            put(8, i, g(i))
        put(8, 7, g(6))
        put(8, 8, g(7))
        put(7, 8, g(8))
        for i in range(9, 15):
            put(14 - i, 8, g(i))
        for i in range(8):
            put(n - 1 - i, 8, g(i))
        for i in range(8, 15):
            put(8, n - 15 + i, g(i))
        put(8, n - 8, True)

    fmt(0)                                               # reserves the format area before the data goes in
    if version >= 7:
        rem = version
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        bits = (version << 12) | rem
        for i in range(18):
            a, b = n - 11 + i % 3, i // 3
            put(a, b, (bits >> i) & 1)
            put(b, a, (bits >> i) & 1)
    cw = codewords(data, version)
    i, total, right = 0, len(cw) * 8, n - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(n):
            for j in range(2):
                x = right - j
                y = (n - 1 - vert) if ((right + 1) & 2) == 0 else vert
                if not fn[y][x]:
                    if i < total:
                        m[y][x] = bool((cw[i >> 3] >> (7 - (i & 7))) & 1)
                        i += 1
                    if _mask_bit(mask, x, y):
                        m[y][x] = not m[y][x]
        right -= 2
    fmt(mask)
    return m


def matrix(text, mask=None):
    data = text.encode('utf-8') if isinstance(text, str) else bytes(text)
    version = pick_version(len(data))
    if mask is not None:
        return build(data, version, mask)
    return min((build(data, version, k) for k in range(8)), key=_penalty)


def svg(text, px=220, label='QR code'):
    """An inline <svg>, dark on white with the 4-module quiet zone, sized px by px."""
    m = matrix(text)
    n = len(m)
    d = []
    for y, row in enumerate(m):
        x = 0
        while x < n:
            if row[x]:
                x0 = x
                while x < n and row[x]:
                    x += 1
                d.append('M%d %dh%dv1h-%dz' % (x0 + 4, y + 4, x - x0, x - x0))
            else:
                x += 1
    return ('<svg class="qr" xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%s" shape-rendering="crispEdges">'
            '<rect width="100%%" height="100%%" fill="#fff"/><path fill="#000" d="%s"/></svg>') % (px, px, n + 8, n + 8, label, ''.join(d))


def terminal(text, ansi=True):
    """Two modules per character row (half blocks). With ansi, black on white whatever the terminal's colours are."""
    m = matrix(text)
    n = len(m)
    q = 2 if ansi else 4
    rows = [[False] * (n + 2 * q) for _ in range(q)] + [[False] * q + r + [False] * q for r in m] + [[False] * (n + 2 * q) for _ in range(q)]
    if len(rows) % 2:
        rows.append([False] * (n + 2 * q))
    out = []
    for y in range(0, len(rows), 2):
        line = ''.join((' ', '▄', '▀', '█')[(2 if a else 0) | (1 if b else 0)] for a, b in zip(rows[y], rows[y + 1]))
        out.append(('\033[47m\033[30m' + line + '\033[0m') if ansi else line)
    return '\n'.join(out)

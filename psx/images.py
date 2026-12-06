"""PSX image text: English art applied as XOR deltas (assets/deltas/<name>.xz) to the decoded original.

An asset is a path into the DAT: (entry, part, part, ...). Each level is a sub-archive or an lh5 blob;
get()/put() walk the path, decoding and re-encoding each level.
"""
import os
from common import lh5, delta

DELTAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'deltas')
ASSETS = {
    'menu': (192,),                # main menu words, 160x64 RGB555
    'defeat': (189,),              # defeat screen, 512-byte CLUT + 320x224 8bpp
    'tiles_filter': (93, 0),       # Book Edit filter tiles, 192x192 4bpp (12 tiles of 48x64)
    'tiles_book': (93, 1),         # Book menu tiles, 192x128 4bpp
    'tiles_lobby': (93, 8),        # Versus lobby sprites, 128 px wide 4bpp, CLUT in row 0
    'pause_tiles': (90, 6),        # board command tiles, 128 px wide 4bpp, CLUT in row 0, 2 x 4 tiles of 48x64
    'pause_suspend': (90, 7),      # board pause tile 'Suspend', 48 px wide 4bpp
}
ASSETS.update({'plate%d' % e: (e, 5) for e in range(98, 109)})          # map-start banners
ASSETS.update({'card%d' % k: (111, k) for k in range(10)})              # chapter title cards, 32-byte CLUT + 200x96 4bpp
U16_TABLE = {111}     # entries whose top-level container has a u16 BE offset table (others: 3-byte)
REPACK = {111}        # top level packed tight, entry padded back to its size. Not 093: that reset the console.
LATE = {90}           # entries whose text insert.py rewrites: their art goes in after the text


def _unwrap(raw):
    return (lh5.decompress(raw), True) if raw[:1] == b'\x08' else (bytes(raw), False)


def _width(path, depth): return 2 if depth == 0 and path[0] in U16_TABLE else 3


def _split(d, w):
    """offset-table container with null (0) offsets allowed -> (offsets, [(start, end) or None])"""
    n = int.from_bytes(d[:w], 'big') // w
    offs = [int.from_bytes(d[w * i:w * i + w], 'big') for i in range(n)]
    ends = sorted(set(o for o in offs if o) | {len(d)})
    return offs, [None if not o else (o, next(e for e in ends if e > o)) for o in offs]


def get(dat, path):
    cur, _ = _unwrap(dat[path[0]])
    for k, i in enumerate(path[1:]):
        _, sp = _split(cur, _width(path, k)); cur, _ = _unwrap(cur[sp[i][0]:sp[i][1]])
    return cur


def _rebuild(raw, rest, new, w, pad):
    """raw with the part at `rest` replaced by new decoded bytes. A shorter lh5 leaf is zero-padded back to its
    length (nothing after it moves); a longer one shifts the later offsets."""
    dec, wrapped = _unwrap(raw)
    if not rest: out = new
    else:
        offs, sp = _split(dec, w); a, b = sp[rest[0]]
        sub = _rebuild(dec[a:b], rest[1:], new, 3, pad)
        grow = len(sub) - (b - a); offs = [o + grow if o >= b else o for o in offs]
        hdr = b''.join(o.to_bytes(w, 'big') for o in offs)
        out = hdr + dec[len(hdr):a] + sub + dec[b:]
    if not wrapped: return bytes(out)
    c = lh5.compress(out)
    if len(c) > len(raw): c = lh5.compress(out, tune=True)
    return c + bytes(max(0, len(raw) - len(c)) if pad else 0)


def apply(b, late=False):
    n = 0; sizes = {e: len(b.dat[e]) for e in REPACK}
    for name, path in ASSETS.items():
        if (path[0] in LATE) != late: continue
        new = delta.apply(get(b.dat, path), os.path.join(DELTAS, name + '.xz'))
        b.dat[path[0]] = _rebuild(b.dat[path[0]], path[1:], new, _width(path, 0), path[0] not in REPACK)
        n += 1
    for e, size in sizes.items():
        r = b.dat[e]
        if len(r) < size: b.dat[e] = r + bytes(size - len(r))
        elif len(r) > size: b.log.append('images: e%03d grew %d -> %d bytes' % (e, size, len(r)))
    b.log.append('images: %d assets replaced' % n)

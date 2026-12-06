"""Overlay strings referenced by absolute 32-bit pointers (DT0 entries 0-2, base 0x06030000).

Each translated string's old slot (up to the next 4-byte boundary) joins a pool. Strings without a pointer,
and one-word labels that fit their slot, stay in place; the others are packed into the pool, longest first,
and every pointer to them is rewritten.
"""
import struct
from .text import enc, enc_pair, pad_ui

# Not padded with 0x7F: overlay 2 struct data (>= 0x3A000) and ability tokens; character, avatar and map
# names (substituted into sentences, a trailing blank shows as a gap); Book Edit category labels.
NOPAD_RANGES = {'ovl1': [(0x18F8, 0x1A80), (0x10840, 0x10858), (0x11500, 0x115C0)],
                'ovl2': [(0x3160, 0x3240), (0x25400, 0x25800), (0x3A000, 1 << 30)]}


def _no_pad(name, off):
    return any(a <= off < b for a, b in NOPAD_RANGES.get(name, ()))


def _is_ui(en):
    """formatted UI text (format specs, line breaks, right-align, spaces) as opposed to a plain word"""
    return any(k in en for k in '%\n② ')


def insert(d, base, rows, log=print, name=''):
    d = bytearray(d)
    items = {}           # offset -> (Japanese length, English bytes, plain word)
    for r in rows:
        off = int(r[1], 16); j = enc(r[3])
        if not r[4].strip() or d[off:off + len(j)] != j or d[off + len(j)] != 0: continue
        e = enc_pair(r[3], r[4])
        if _is_ui(r[4]): e = pad_ui(e)
        items[off] = (len(j), e, not _is_ui(r[4]))
    regions = []; region_end = {}
    for off, (jl, e, w) in items.items():
        end = off + jl + 1
        while end % 4 and end < len(d) and d[end] == 0: end += 1
        regions.append([off, end]); region_end[off] = end
    # one-word labels: pad the last narrow glyph within the old slot only (some are stride-referenced)
    padded = []; not_padded = []; words = set()
    for off, (jl, e, w) in list(items.items()):
        if w and 0x21 <= e[-1:][0] < 0x7F and not _no_pad(name, off):
            p = pad_ui(e)
            if p != e and len(p) + 1 <= region_end[off] - off: e = p; padded.append(off)
            elif p != e: not_padded.append(off)
        if w: words.add(off)
        items[off] = (jl, e)
    regions.sort()
    merged = []; nested = set()           # strings inside another string's slot (shared tails) stay as they are
    for a, b in regions:
        if merged and a < merged[-1][1]:
            nested.add(a); merged[-1][1] = max(merged[-1][1], b)
        else: merged.append([a, b])
    for a in nested: items.pop(a)
    if nested: log(f'{name}: {len(nested)} nested strings left as-is')
    ptrs = {}
    for off in items:
        p = struct.pack('>I', base + off); q = d.find(p); found = []
        while q >= 0:
            if q % 2 == 0: found.append(q)
            q = d.find(p, q + 1)
        ptrs[off] = found
    no_ptr = [o for o in items if not ptrs[o]]
    for a, b in merged: d[a:b] = bytes(b - a)
    free = [list(c) for c in merged]
    placed = {}
    stay = [o for o in items if o not in no_ptr and (o in padded or o in words) and len(items[o][1]) + 1 <= region_end[o] - o]
    for off in sorted(no_ptr + stay):
        jl, e = items[off]
        reg = next(c for c in merged if c[0] <= off < c[1])
        room = reg[1] - off - 1
        if len(e) > room: log(f'{name}: no pointer for {off:X}, truncated {len(e)}->{room}'); e = e[:room]
        placed[off] = (off, e)
        for c in free:
            if c[0] <= off < c[1]:
                free.remove(c)
                if off > c[0]: free.append([c[0], off])
                if off + len(e) + 1 < c[1]: free.append([off + len(e) + 1, c[1]])
                break
    fail = []
    for off in sorted((o for o in items if o not in placed), key=lambda o: -len(items[o][1])):
        e = items[off][1]; need = len(e) + 1
        best = None
        for c in free:
            if c[1] - c[0] >= need and (best is None or c[1] - c[0] < best[1] - best[0]): best = c
        if best is None: fail.append(off); continue
        placed[off] = (best[0], e); best[0] += need
    for off in fail: log(f'{name}: no room for {off:X}')
    for off, (at, e) in placed.items():
        d[at:at + len(e)] = e; d[at + len(e)] = 0
        for q in ptrs[off]: struct.pack_into('>I', d, q, base + at)
    total = sum(b - a for a, b in merged); used = sum(len(e) + 1 for _, e in placed.values())
    if padded or not_padded:
        log(f'{name}: one-word pad in place {len(padded)}, no room {len(not_padded)}: ' + ' '.join('%X' % o for o in sorted(not_padded)))
    log(f'{name}: {len(placed)} strings placed, pool {total} used {used}, failed {len(fail)}')
    return bytes(d)

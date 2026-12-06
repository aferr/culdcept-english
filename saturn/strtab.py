"""String-table entries (DT0 070 story dialogue): a u16 offset table (first entry = table length), then text
segments. Rows are matched by their Japanese bytes; segments grow or shrink and the table is rewritten."""
import struct
from .text import enc, pad_line_ends, enc_pair


def rebuild(d, R, log=print, name=''):
    tl = struct.unpack('>H', d[:2])[0]
    tab = [struct.unpack('>H', d[i:i + 2])[0] for i in range(0, tl, 2)]
    cuts = sorted(set(t for t in tab if tl <= t <= len(d)) | {len(d)})
    if cuts[0] != tl: cuts = [tl] + cuts
    segs = {a: bytearray(d[a:b]) for a, b in zip(cuts, cuts[1:])}
    reps = {}   # (seg, pos) -> (oldlen, new)
    miss = 0
    for r in R:
        if not r[4].strip(): continue
        j = enc(r[3]); o = int(r[1], 16)
        occ = []; q = d.find(j)
        while q >= 0: occ.append(q); q = d.find(j, q + 1)
        if not occ: miss += 1; continue
        q = min(occ, key=lambda x: abs(x - o))
        a = max(c for c in cuts if c <= q)
        if q + len(j) > a + len(segs[a]): miss += 1; continue
        key = (a, q - a)
        if key in reps: continue
        reps[key] = (len(j), pad_line_ends(enc_pair(r[3], r[4])))
    # apply per segment, right to left
    for a in segs:
        ks = sorted((k for k in reps if k[0] == a), key=lambda k: -k[1])
        last = None
        for k in ks:
            ol, e = reps[k]
            if last is not None and k[1] + ol > last: continue   # overlap
            segs[a][k[1]:k[1] + ol] = e; last = k[1]
    out = bytearray(tl); pos = {}
    for a in cuts[:-1]:
        pos[a] = len(out); out += segs[a]
    pos[len(d)] = len(out)
    for i, t in enumerate(tab):
        struct.pack_into('>H', out, 2 * i, pos.get(t, t))
    assert len(out) < 0x10000, len(out)
    log(f'{name}: {len(reps)} texts replaced, {miss} unmatched, {len(d)} -> {len(out)}')
    return bytes(out)

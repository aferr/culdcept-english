"""Card records (DT0 entry 3, even sub-entries): rewrite name/ability/description by text match."""
import struct
from .text import enc, pad_ui


def groups(R):
    g = []; last = 1 << 30
    for r in R:
        o = int(r[1], 16)
        if o <= last and (not g or o < 0x40): g.append([])
        g[-1].append(r); last = o
    return g


def fields(q):
    h = [int.from_bytes(q[i:i + 2], 'big') for i in range(0, 0x2C, 2)]
    def cstr(o): e = q.index(0, o); return bytes(q[o:e])
    name = cstr(0x2C); ao = 0x2C + len(name) + 1
    return h, name, cstr(ao), cstr(h[1])


def rebuild(q, rows, log=None, idx=0):
    q = bytearray(q)
    h, name, abil, dsc = fields(q)
    creature = h[13] != 0
    img = h[13] if creature else h[12]; engn = bytes(q[h[0]:q.index(0, h[0])])
    new = {}
    for r in rows:
        j = enc(r[3]); e = enc(r[4], True) if r[4].strip() else None
        if e is None: continue
        for k, v in (('name', name), ('abil', abil), ('desc', dsc)):
            if v == j and k not in new:
                new[k] = e if k == 'name' else pad_ui(e); break
        else:
            if log: log(f'card {idx}: unmatched {r[3][:12]!r}')
    body = bytearray(new.get('name', name) + b'\0' + new.get('abil', abil) + b'\0')
    while len(body) % 4: body.append(0)
    # parameter block: h[17], h[19], h[21] are record offsets into it (0 = none; h[17] can be 0 while h[19]/h[21] are set,
    # e.g. Pegasus). Move it as a whole and shift every live pointer (as cardtab does for the compact table).
    live = [f for f in (17, 19, 21) if h[f]]
    t0 = min(h[f] for f in live) if live else h[0]
    assert 0x2C + len(name) + len(abil) + 2 <= t0 <= h[0] and t0 % 4 == 0, (idx, hex(t0))
    pd = 0x2C + len(body) - t0; body += q[t0:h[0]]
    e_off = 0x2C + len(body); body += engn + b'\0'
    d_off = 0x2C + len(body); body += new.get('desc', dsc) + b'\0'
    while len(body) % 4: body.append(0)
    newimg = 0x2C + len(body)
    if newimg < img: body += bytes(img - newimg); newimg = img
    delta = newimg - img
    out = bytearray(q[:0x2C]) + body + q[img:]
    for f in live: struct.pack_into('>H', out, 2 * f, h[f] + pd)
    struct.pack_into('>H', out, 0, e_off); struct.pack_into('>H', out, 2, d_off)
    for k in ((12, 13, 14) if creature else (12,)):
        struct.pack_into('>H', out, 2 * k, h[k] + delta)
    blk = h[12] + delta
    for k in range(0, 16, 2):
        if int.from_bytes(out[blk + k:blk + k + 2], 'big') == h[0] and out[blk + k + 2:blk + k + 4] == b'\x7f\xff':
            struct.pack_into('>H', out, blk + k, e_off); break
    nh = [int.from_bytes(out[i:i + 2], 'big') for i in range(0, 0x2C, 2)]   # build-time check: pointers still hit the same bytes
    for f in live: assert out[nh[f]:nh[0]] == q[h[f]:h[0]], (idx, f)
    assert out[nh[0]:nh[1]] == q[h[0]:h[1]] and [nh[f] for f in range(22) if f not in (0, 1, 12, 13, 14, 17, 19, 21)] == \
        [h[f] for f in range(22) if f not in (0, 1, 12, 13, 14, 17, 19, 21)], idx
    return bytes(out)

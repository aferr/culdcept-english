"""DT0 069 part 29: resident compact card table (361 records: 0x2C header, name\\0 ability\\0, pad4, params at h[17]).
Used by the Book Edit browser bottom bar. Entry 69 is resident at a fixed address: the part must keep its size."""
import struct


def rebuild(p, tr, abil=True, padab=lambda b: b):
    """tr: {jp bytes: en bytes}. Returns new part of exactly len(p), or None if it doesn't fit."""
    n = struct.unpack('>H', p[:2])[0] // 2
    T = [struct.unpack('>H', p[2 * i:2 * i + 2])[0] for i in range(n)] + [len(p)]
    out = []
    for k in range(n):
        r = p[T[k]:T[k + 1]]
        ptr = {f: struct.unpack('>H', r[2 * f:2 * f + 2])[0] for f in (17, 19, 21)}   # in-record offsets of the tail
        e = r.index(0, 0x2C); jn = r[0x2C:e]; e2 = r.index(0, e + 1); ab = r[e + 1:e2]
        nm = tr.get(jn, jn); ab2 = padab(tr[ab]) if abil and ab in tr else ab
        body = bytearray(r[:0x2C]) + nm + b'\0' + ab2 + b'\0'
        while len(body) % 4: body.append(0)
        live = [v for v in ptr.values() if v]
        if live:
            t0 = min(live); assert t0 >= e2 + 1; d = len(body) - t0
            for f, v in ptr.items():
                if v: struct.pack_into('>H', body, 2 * f, v + d)
            body += r[t0:]
        out.append(bytes(body))
    tab = bytearray(); o = 2 * n
    for b in out: tab += struct.pack('>H', o); o += len(b)
    new = bytes(tab) + b''.join(out)
    if len(new) > len(p) or o > 0xFFFF: return None
    return new + bytes(len(p) - len(new))

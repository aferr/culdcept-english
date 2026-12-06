"""DT0 069 part 37: 66 x 20-byte records (u16 self-relative offsets at +0 name, +2 desc, +0xE bytecode),
then per record: name\\0 desc\\0 [pad 0x09 to even, bytecode]; pad 0x09 to even before each name."""
import struct
from .text import enc, pad_line_ends, enc_pair


def rebuild(p, R, log=print):
    T = {}
    for r in R:
        if r[4].strip(): T.setdefault(enc(r[3]), enc_pair(r[3], r[4]))
    n = 66; recs = [bytearray(p[20 * k:20 * k + 20]) for k in range(n)]
    absn = lambda k, f: 20 * k + struct.unpack('>H', recs[k][f:f + 2])[0]
    names = [absn(k, 0) for k in range(n)]
    out = bytearray(p[:20 * n]); hit = 0
    for k in range(n):
        a = names[k]; e1 = p.index(b'\0', a); name = p[a:e1]
        d0 = absn(k, 2); e2 = p.index(b'\0', d0); desc = p[d0:e2]
        bc = struct.unpack('>H', recs[k][0xE:0x10])[0]
        nxt = names[k + 1] if k + 1 < n else len(p)
        code = p[20 * k + bc:nxt] if bc else b''
        en_n = T[name] if name in T else name
        en_d = pad_line_ends(T[desc]).rstrip(b'\x7f') if desc in T else desc
        hit += (name in T) + (desc in T)
        if len(out) % 2: out.append(9)
        na = len(out); out += en_n + b'\0'
        da = len(out); out += en_d + b'\0'
        struct.pack_into('>H', out, 20 * k, na - 20 * k); struct.pack_into('>H', out, 20 * k + 2, da - 20 * k)
        if bc:
            if len(out) % 2: out.append(9)
            ca = len(out); out += code
            struct.pack_into('>H', out, 20 * k + 0xE, ca - 20 * k)
    log(f'069/037: {hit} of {2 * n} strings translated, {len(p)} -> {len(out)}')
    return bytes(out)

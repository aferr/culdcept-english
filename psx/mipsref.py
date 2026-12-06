"""Reference finder for string relocation (MIPS little-endian code + data pointer words).
find(buf, base, targets) -> {target: [ref,...]}, ref = ('ptr', off) | ('lo', off, op, hi_off) with off = byte offset in buf of the word to patch.
A 'lo' ref is a lui/<addiu|ori|load|store> pair proven to form exactly a target address (register not overwritten between)."""
import struct, collections
USE = {8, 9, 0xd, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x28, 0x29, 0x2a, 0x2b, 0x2e, 0x31, 0x39, 0x32, 0x3a}


def _dst(v):
    op = v >> 26
    if op == 0:
        f = v & 0x3f
        return None if f in (8, 0xc, 0xd, 0x18, 0x19, 0x1a, 0x1b, 0x11, 0x13) else (v >> 11) & 31
    if op == 1 or 4 <= op <= 7 or 0x28 <= op <= 0x2e or op in (0x2f, 0x2a) or op in (0x31, 0x39, 0x32, 0x3a): return 31 if op == 1 and (v >> 16) & 0x1e == 0x10 else None
    if op == 3: return 31
    if op == 2: return None
    if op == 0x10 or op == 0x12: return (v >> 16) & 31 if (v >> 21) & 31 in (0, 2) else None
    return (v >> 16) & 31


def find(buf, base, targets, window=48):
    n = len(buf) // 4; W = struct.unpack('<%dI' % n, buf[:n * 4]); out = collections.defaultdict(list)
    for i, w in enumerate(W):
        if w >> 26 == 0x0f:
            rt = (w >> 16) & 31; hi = w & 0xffff
            for j in range(i + 1, min(n, i + window)):
                v = W[j]; op = v >> 26
                if op in USE and (v >> 21) & 31 == rt:
                    imm = v & 0xffff
                    a = (hi << 16) + (imm if op == 0xd else imm - 0x10000 if imm & 0x8000 else imm); a &= 0xffffffff
                    if a in targets: out[a].append(('lo', j * 4, op, i * 4))
                if _dst(v) == rt: break
    # data pointer words
    for i, w in enumerate(W):
        if w in targets: out[w].append(('ptr', i * 4))
    return out

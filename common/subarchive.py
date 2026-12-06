"""Sub-archives inside DT0/DAT entries: a table of 3-byte big-endian part offsets, the first offset is
also the table length. Used on both consoles."""


def _u24(d, i): return (d[i] << 16) | (d[i + 1] << 8) | d[i + 2]


def split3(d):
    """-> (parts, offsets)"""
    n = _u24(d, 0) // 3
    offs = [_u24(d, 3 * i) for i in range(n)]
    return [d[offs[i]:(offs[i + 1] if i + 1 < n else len(d))] for i in range(n)], offs


def split3_checked(d):
    """parts, or None when d does not look like a sub-archive (offsets out of range or not ascending)"""
    if len(d) < 6: return None
    first = _u24(d, 0)
    if first < 6 or first > len(d) or first > 3 * 4000: return None
    n = first // 3
    offs = [_u24(d, 3 * i) for i in range(n)]
    if any(offs[i] > offs[i + 1] for i in range(n - 1)) or offs[-1] > len(d): return None
    return [d[offs[i]:(offs[i + 1] if i + 1 < n else len(d))] for i in range(n)]


def join3(parts, align=1, first=None):
    """parts -> sub-archive. align: pad each part to a multiple; first: original first offset (keeps the
    padding after the table), else the table is padded to `align`."""
    hdr = 3 * len(parts)
    pad = (-hdr) % align if first is None else first - hdr
    body = bytearray(pad); offs = []; pos = hdr + pad
    for p in parts:
        offs.append(pos); q = (-len(p)) % align
        body += p + bytes(q); pos += len(p) + q
    out = bytearray()
    for o in offs: out += bytes([(o >> 16) & 255, (o >> 8) & 255, o & 255])
    return bytes(out + body)


def keep4(new, old):
    """pad new so that len(new) == len(old) (mod 4): later parts keep their alignment"""
    return new + bytes((len(old) - len(new)) % 4)

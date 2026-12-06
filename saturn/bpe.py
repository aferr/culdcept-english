"""Culdcept type-07 blobs: byte-pair encoding (decoder at 0x060062DE). Decode only; re-encode as lh5 (type 08)."""
from common import lh5


def decompress(d):
    assert d[0] & 0x0F == 7, hex(d[0])
    size, i = lh5.parse_header(bytes([8]) + d[1:])
    out = bytearray()
    while len(out) < size:
        left = list(range(256)); right = [0] * 256; c = 0
        while True:   # pair table
            b = d[i]; i += 1
            if b >= 128:
                c += 256 - b
                if c == 256: break
                b = 0
            for _ in range(b + 1):
                l = d[i]; i += 1; left[c] = l
                if l != c: right[c] = d[i]; i += 1
                c += 1
            if c == 256: break
        n = (d[i] << 8) | d[i + 1]; i += 2
        stack = []
        while True:
            if stack: x = stack.pop()
            else:
                if n == 0: break
                n -= 1; x = d[i]; i += 1
            if left[x] == x:
                out.append(x)
                if len(out) == size: return bytes(out)
            else:
                stack.append(right[x]); stack.append(left[x])
    return bytes(out)

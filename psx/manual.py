"""In-game manual (main menu -> Manual): DAT entries 194-275, one page each.

Each page is one MDEC frame (PlayStation "BS" v2: 8-byte header, then Huffman codes in 16-bit little-endian
words, MSB first) of a 320x448 picture, 20x28 macroblocks in column-major order, 6 blocks each (Cr, Cb,
Y0-Y3). Block = 10-bit signed DC (v2: no prediction) + run/level AC codes, end of block '10'.

English pages ship as assets/deltas/man<entry>.xz = lzma(levels_orig XOR levels_new), levels being an int16
array [macroblock][block][64] of the DC and zig-zag AC levels decoded from the user's page. Unchanged
macroblocks stay bit-exact; the page is re-encoded with the original quantiser scale.
"""
import lzma, os, struct
import numpy as np

FIRST, LAST = 194, 275
MBW, MBH = 20, 28
DELTAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'deltas')

# AC run/level codes without the sign bit: MPEG-1 video, ISO/IEC 11172-2 table B.14. Escape '000001'.
_T = "0 1 11|0 2 0100|0 3 00101|0 4 0000110|0 5 00100110|0 6 00100001|0 7 0000001010|0 8 000000011101|0 9 000000011000|0 10 000000010011|0 11 000000010000|0 12 0000000011010|0 13 0000000011001|0 14 0000000011000|0 15 0000000010111|0 16 00000000011111|0 17 00000000011110|0 18 00000000011101|0 19 00000000011100|0 20 00000000011011|0 21 00000000011010|0 22 00000000011001|0 23 00000000011000|0 24 00000000010111|0 25 00000000010110|0 26 00000000010101|0 27 00000000010100|0 28 00000000010011|0 29 00000000010010|0 30 00000000010001|0 31 00000000010000|0 32 000000000011000|0 33 000000000010111|0 34 000000000010110|0 35 000000000010101|0 36 000000000010100|0 37 000000000010011|0 38 000000000010010|0 39 000000000010001|0 40 000000000010000|1 1 011|1 2 000110|1 3 00100101|1 4 0000001100|1 5 000000011011|1 6 0000000010110|1 7 0000000010101|1 8 000000000011111|1 9 000000000011110|1 10 000000000011101|1 11 000000000011100|1 12 000000000011011|1 13 000000000011010|1 14 000000000011001|1 15 0000000000010011|1 16 0000000000010010|1 17 0000000000010001|1 18 0000000000010000|2 1 0101|2 2 0000100|2 3 0000001011|2 4 000000010100|2 5 0000000010100|3 1 00111|3 2 00100100|3 3 000000011100|3 4 0000000010011|4 1 00110|4 2 0000001111|4 3 000000010010|5 1 000111|5 2 0000001001|5 3 0000000010010|6 1 000101|6 2 000000011110|6 3 0000000000010100|7 1 000100|7 2 000000010101|8 1 0000111|8 2 000000010001|9 1 0000101|9 2 0000000010001|10 1 00100111|10 2 0000000010000|11 1 00100011|11 2 0000000000011010|12 1 00100010|12 2 0000000000011001|13 1 00100000|13 2 0000000000011000|14 1 0000001110|14 2 0000000000010111|15 1 0000001101|15 2 0000000000010110|16 1 0000001000|16 2 0000000000010101|17 1 000000011111|18 1 000000011010|19 1 000000011001|20 1 000000010111|21 1 000000010110|22 1 0000000011111|23 1 0000000011110|24 1 0000000011101|25 1 0000000011100|26 1 0000000011011|27 1 0000000000011111|28 1 0000000000011110|29 1 0000000000011101|30 1 0000000000011100|31 1 0000000000011011"
DEC = {}; ENC = {}
for _e in _T.split('|'):
    _r, _l, _c = _e.split(); DEC[_c] = (int(_r), int(_l)); ENC[(int(_r), int(_l))] = _c


class _BitReader:
    def __init__(self, data):
        self.w = np.frombuffer(data[:len(data) // 2 * 2], '<u2').tolist(); self.pos = 0

    def bit(self):
        p = self.pos; self.pos += 1
        return (self.w[p >> 4] >> (15 - (p & 15))) & 1

    def bits(self, k):
        v = 0
        for _ in range(k): v = (v << 1) | self.bit()
        return v


def _signed10(v): return v - 1024 if v & 512 else v


def _read_block(br):
    """-> (dc level, [(zig-zag index, level)])"""
    dc = _signed10(br.bits(10))
    acs = []; k = 0
    while True:
        code = ''
        while True:
            code += str(br.bit())
            if code == '10': return dc, acs
            if code == '000001':
                run = br.bits(6); lev = _signed10(br.bits(10))
                break
            if code in DEC:
                run, lev = DEC[code]
                if br.bit(): lev = -lev
                break
            if len(code) > 17: raise ValueError('bad VLC at bit %d' % br.pos)
        k += run + 1
        if k > 63: raise ValueError('AC index overflow at bit %d' % br.pos)
        acs.append((k, lev))


def _write_block(bits, block):
    dc, acs = block
    bits.append(format(dc & 1023, '010b')); last = 0
    for k, lev in acs:
        run = k - last - 1; last = k; a = abs(lev); code = ENC.get((run, a))
        if code is not None and a < 41:
            bits.append(code); bits.append('1' if lev < 0 else '0')
        else:
            bits.append('000001'); bits.append(format(run & 63, '06b')); bits.append(format(lev & 1023, '010b'))
    bits.append('10')


def parse_page(raw):
    """-> (macroblocks, quantiser scale, bytes after the bit stream)"""
    _, magic, qs, ver = struct.unpack('<HHHH', raw[:8])
    if magic != 0x3800 or ver != 2: raise ValueError('not a BS v2 frame')
    br = _BitReader(raw[8:])
    mbs = [[_read_block(br) for _ in range(6)] for _ in range(MBW * MBH)]
    return mbs, qs, raw[8 + (br.pos + 15) // 16 * 2:]


def build_page(mbs, qs, tail):
    bits = []; n = 0
    for mb in mbs:
        for b in mb: _write_block(bits, b); n += 2 + len(b[1])
    s = ''.join(bits); s += '0' * (-len(s) % 16)
    body = b''.join(struct.pack('<H', int(s[i:i + 16], 2)) for i in range(0, len(s), 16))
    words = ((n + 1) // 2 + 31) // 32 * 32
    return struct.pack('<HHHH', words, 0x3800, qs, 2) + body + tail


def _to_levels(mbs):
    a = np.zeros((len(mbs), 6, 64), np.int16)
    for i, mb in enumerate(mbs):
        for j, (dc, acs) in enumerate(mb):
            a[i, j, 0] = dc
            for k, lev in acs: a[i, j, k] = lev
    return a


def _from_levels(a):
    return [[(int(blk[0]), [(k, int(blk[k])) for k in np.nonzero(blk[1:])[0] + 1]) for blk in mb] for mb in a]


def _delta(e): return os.path.join(DELTAS, 'man%03d.xz' % e)


def apply(b):
    """replace every page that has a delta; no page may exceed the largest original (the load buffer)"""
    cap = max(len(b.dat[e]) for e in range(FIRST, LAST + 1)); n = 0
    for e in range(FIRST, LAST + 1):
        if not os.path.exists(_delta(e)): continue
        mbs, qs, tail = parse_page(b.dat[e])
        d = np.frombuffer(lzma.decompress(open(_delta(e), 'rb').read()), np.int16).reshape(len(mbs), 6, 64)
        new = build_page(_from_levels(_to_levels(mbs) ^ d), qs, tail)
        if len(new) > cap: raise SystemExit('manual page %d: %d bytes exceeds the largest original page (%d)' % (e, len(new), cap))
        b.dat[e] = new; n += 1
    b.log.append('manual: %d pages replaced' % n)

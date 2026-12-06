"""CULDCEPT.BIN (SH-2 main program, loaded at 0x06004000): proportional ASCII text.

The game draws ASCII through full-width glyphs of the 12x12 font (a table maps 0x18-0x7F to glyph codes).
This patch
  - copies cropped ASCII glyphs into unused font slots and points the table at them,
  - hooks fetch_char (0x060075FC) to latch each glyph's pixel width (width table in unused slots 0x82F2-),
  - wraps the narrow-glyph draw routine (vtable 0x06027A44) so the cursor advances by that width, and skips
    one extra cell slot when a 10-px glyph box ended in a cell the next string does not continue
    (otherwise that slot is reused and shows a stray glyph after the string),
  - wraps the bitmap-renderer draw (vtable 0x06027AC0, battle VS panel) whose measure sums the widths but
    whose draw advanced a fixed 10 px.
Returns the patched BIN and the width table (index = ASCII code) used for layout and lint.
"""
import struct
from .fixes import patch_bin_names

BASE = 0x06004000
FONT = 0x060120AC          # 12x12 glyphs, 24 bytes each
TAB = 0x0600764C           # u16 glyph code per character 0x18-0x7F


def glyph_offset(code):
    hi = code >> 8; lo = code & 0xFF
    return ((hi - 0x81) * 0xBC + lo - 0x40 - (lo >= 0x80)) * 24


def free_slots():
    """glyph codes the game never draws"""
    return (list(range(0x8397, 0x83BF)) + list(range(0x83C1, 0x83D7)) + list(range(0x8240, 0x824F))
            + list(range(0x81AD, 0x81B8)) + list(range(0x81C0, 0x81C8)))


class Asm:
    """minimal SH-2 assembler: raw words, PC-relative literal loads and short branches to labels"""
    def __init__(self, base): self.base = base; self.items = []; self.addr = {}

    def _pos(self):
        return self.base + sum(len(x[1]) if x[0] == 'raw' else (4 if x[0] == 'lit' else 2) for x in self.items)

    def lbl(self, n): self.addr[n] = self._pos()
    def w(self, v): self.items.append(('raw', struct.pack('>H', v)))
    def raw(self, d): self.items.append(('raw', bytes(d)))

    def align(self):
        if self._pos() % 4: self.w(0x0009)                     # nop

    def ldl(self, rn, name): self.items.append(('ldl', rn, name, self._pos()))   # mov.l @(disp,pc),rn
    def br(self, op, name): self.items.append(('br', op, name, self._pos()))
    def lit(self, name, val): self.addr['@' + name] = self._pos(); self.items.append(('lit', val))

    def build(self):
        out = bytearray()
        for it in self.items:
            if it[0] == 'raw': out += it[1]
            elif it[0] == 'lit':
                v = it[1]; v = self.addr[v] if isinstance(v, str) else v; out += struct.pack('>I', v)
            elif it[0] == 'ldl':
                _, rn, name, pc = it; t = self.addr['@' + name]; d = (t - ((pc & ~3) + 4)) // 4
                assert 0 <= d < 256 and t % 4 == 0; out += struct.pack('>H', 0xD000 | (rn << 8) | d)
            elif it[0] == 'br':
                _, op, name, pc = it; d = (self.addr[name] - (pc + 4)) // 2
                assert -128 <= d < 128; out += struct.pack('>H', op | (d & 0xFF))
        return bytes(out)


def patch(b):
    b = bytearray(b)
    A = lambda a: a - BASE
    tab = [struct.unpack('>H', b[A(TAB) + 2 * i:A(TAB) + 2 * i + 2])[0] for i in range(104)]

    def glyph(code):
        o = A(FONT) + glyph_offset(code); return [(b[o + 2 * y] << 8) | b[o + 2 * y + 1] for y in range(12)]

    def put(code, rows):
        o = A(FONT) + glyph_offset(code)
        for y, r in enumerate(rows): b[o + 2 * y] = r >> 8; b[o + 2 * y + 1] = r & 0xFF

    # cropped glyphs, digits centred in the widest digit (tabular)
    widths = [10] * 128
    crops = {}; digit_w = 0
    for c in range(0x21, 0x7F):
        rows = glyph(tab[c - 24]); ink = 0
        for r in rows: ink |= r
        if not ink: crops[c] = (rows, 3); continue
        left = 0
        while not (ink & (0x8000 >> left)): left += 1
        right = 15
        while not (ink & (0x8000 >> right)): right -= 1
        crops[c] = ([(r << left) & 0xFFFF for r in rows], right - left + 1)
        if 0x30 <= c <= 0x39: digit_w = max(digit_w, right - left + 1)
    slots = iter(free_slots())
    for c in range(0x21, 0x7F):
        rows, w = crops[c]
        if 0x30 <= c <= 0x39:
            sh = (digit_w - w) // 2; rows = [r >> sh for r in rows]; w = digit_w
        code = next(slots)
        put(code, rows)
        struct.pack_into('>H', b, A(TAB) + 2 * (c - 24), code)
        widths[c] = w + 1
    widths[0x20] = 4; widths[0x7F] = 10; widths[0x1A] = 1; widths[0x1B] = 2   # 0x1A/0x1B: fine padding

    # fetch hook and width table in unused glyph slots 0x82F2-0x82FC (264 bytes)
    H = FONT + glyph_offset(0x82F2); assert H % 4 == 0
    asm = Asm(H)
    asm.lbl('fetch')
    asm.ldl(0, 'WT'); asm.w(0x032C); asm.w(0x72E8); asm.w(0x4200)
    asm.ldl(0, 'CT'); asm.w(0x002D); asm.w(0x600D); asm.w(0x4328); asm.w(0x203B)
    asm.ldl(1, 'G'); asm.w(0x000B); asm.w(0x2102)
    asm.align()
    asm.lit('WT', 'WTAB'); asm.lit('CT', TAB); asm.lit('G', 'GVAR')
    asm.lbl('WTAB'); asm.raw(bytes(widths))
    asm.align(); asm.lbl('GVAR'); asm.raw(bytes(8))      # +0 width latch, +4 dangling-cell flag
    blob = asm.build(); assert len(blob) <= 11 * 24, len(blob)
    b[A(H):A(H) + len(blob)] = blob

    # draw wrappers in unused glyph slots 0x81CF-0x81D9 (264 bytes)
    H2 = FONT + glyph_offset(0x81CF); assert H2 % 4 == 0
    d = Asm(H2)
    d.lbl('draw')
    # a narrow glyph's 10-px box can end one cell past the next glyph's cell (slot = counter + 2). If the next
    # draw on the same text object is not adjacent, skip that slot too.
    d.ldl(1, 'DFL'); d.w(0x6212)                                                 # r2 = flag
    d.ldl(0, 'OBJP'); d.w(0x6302); d.w(0x732C); d.w(0x3320); d.br(0x8B00, 'nodang')   # same object?
    d.w(0xE000); d.w(0x2102)                                                     # clear flag
    d.w(0x8536); d.w(0x204A); d.w(0x4009); d.w(0x4001); d.w(0x2008); d.br(0x8B00, 'bump')    # x cell differs?
    d.w(0x8537); d.w(0x205A); d.w(0x4009); d.w(0x4001); d.w(0x2008); d.br(0x8900, 'nodang')  # y cell same?
    d.lbl('bump')
    d.w(0x8532); d.w(0x7002); d.w(0x8132)                                        # counter += 2
    d.lbl('nodang')
    d.ldl(0, 'CUT'); d.w(0x3602); d.br(0x8B00, 'narrow')
    d.ldl(0, 'WIDE'); d.w(0x402B); d.w(0x0009)
    d.lbl('narrow')
    d.ldl(1, 'G'); d.w(0x6212); d.w(0xE300); d.w(0x2132); d.w(0x612D); d.w(0x3610); d.br(0x8F00, 'use10'); d.w(0xE30A)
    d.w(0x4229); d.w(0x6323)
    d.lbl('use10')
    for x in (0x4F22, 0x2F86, 0x2F96, 0x2FA6,
              0x6043, 0xC907, 0x303C, 0x4009, 0x4001, 0x6903,      # r9 = k
              0x6043, 0xC907, 0x7009, 0x4009, 0x4001, 0x6803):     # r8 = last column
        d.w(x)
    d.ldl(1, 'CMDP'); d.w(0x6A12); d.w(0x7A0C)                  # r10 = data start
    for x in (0x6043, 0x303C, 0x2F06, 0x2F96): d.w(x)           # push x+w, k
    d.ldl(1, 'NARROW'); d.w(0x410B); d.w(0x0009)
    d.w(0x7F08); d.w(0x3980); d.br(0x8900, 'done')
    for x in (0x6193, 0x4118, 0x4109, 0x3A1C): d.w(x)
    d.ldl(1, 'OBJP'); d.w(0x6112)
    d.w(0x6313); d.w(0x732C); d.ldl(2, 'DFL'); d.w(0x2232)      # flag = object (dangling cell left)
    d.w(0x713C); d.w(0xE210)
    d.lbl('loop')
    d.w(0x63A2); d.w(0x7A04); d.w(0x2132); d.w(0x4210); d.br(0x8F00, 'loop'); d.w(0x7104)
    d.lbl('done')
    for x in (0x6AF6, 0x69F6, 0x68F6, 0x4F26, 0x000B, 0x0009): d.w(x)
    # bitmap renderer: return x + latched width instead of x + 10
    d.lbl('draw2')
    d.w(0x4F22); d.w(0x2F66); d.ldl(0, 'D2'); d.w(0x400B); d.w(0x0009); d.w(0x66F6); d.w(0x4F26)
    d.ldl(1, 'CUT'); d.w(0x3612); d.br(0x8900, 'd2done')        # wide glyph: keep +12
    d.ldl(1, 'G'); d.w(0x6212); d.w(0xE300); d.w(0x2132)         # r2 = latch, clear it
    d.w(0x632D); d.w(0x3630); d.br(0x8B00, 'd2done')             # latched code must match
    d.w(0x4229); d.w(0x70F6); d.w(0x302C)                        # r0 = r0 - 10 + width
    d.lbl('d2done'); d.w(0x000B); d.w(0x0009)
    d.align()
    d.lit('CUT', 0x83D7); d.lit('WIDE', 0x06007764); d.lit('G', asm.addr['GVAR']); d.lit('NARROW', 0x06007998)
    d.lit('CMDP', 0x060FFC08); d.lit('OBJP', 0x060FFC28)
    d.lit('D2', 0x06007C8C)
    d.lit('DFL', asm.addr['GVAR'] + 4)
    blob2 = d.build(); assert len(blob2) <= 11 * 24, len(blob2)
    b[A(H2):A(H2) + len(blob2)] = blob2

    def set_u32(addr, old, new):
        assert struct.unpack('>I', b[A(addr):A(addr) + 4])[0] == old, hex(addr)
        struct.pack_into('>I', b, A(addr), new)
    set_u32(0x06027A44, 0x06007754, d.addr['draw'])
    set_u32(0x06027AC0, 0x06007C8C, d.addr['draw2'])
    # narrow routine: take span/advance from the wrapper's stack values
    for addr, old, new in [(0x06007B5A, 0x700A, 0x50FA), (0x06007B5E, 0xC907, 0x51F9), (0x06007B60, 0x2008, 0x0009),
                           (0x06007B62, 0x8D01, 0x0009), (0x06007B64, 0x6193, 0x0009), (0x06007B66, 0x4110, 0x0009)]:
        assert struct.unpack('>H', b[A(addr):A(addr) + 2])[0] == old, hex(addr)
        struct.pack_into('>H', b, A(addr), new)
    struct.pack_into('>I', b, A(TAB), asm.addr['fetch'])         # hook literal in unused table entries 0x18/0x19
    assert b[A(0x060075FC):A(0x06007606)].hex() == '72e8c7134200a004022d'
    for i, x in enumerate([0xD013, 0x402B, 0x1410, 0x0009, 0x0009]):   # fetch_char ASCII path -> hook
        struct.pack_into('>H', b, A(0x060075FC) + 2 * i, x)
    patch_bin_names(b)
    return bytes(b), widths

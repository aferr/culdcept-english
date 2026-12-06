"""Saturn text encoding: symbol notation -> bytes, PC (Xbox) button names -> Saturn pad, padding rules of
the Saturn renderer.

Renderer notes. ASCII glyphs are drawn proportionally (fontpatch.py) but each glyph still occupies a
10-pixel cell span. A line ending in a narrow glyph can therefore expose a stale tile in the next cell;
the pad_* functions end such runs with 0x7F (a one-byte blank, 10 px wide).
"""
from common.textcodes import encode, sanitize, PC_ONLY_MARKUP

# PC Xbox button names -> Saturn pad. Applied in order to all English text.
_BUTTONS = [("A, B, RT Button", "A/B/C Button"), ("A, RT Button", "A/C Button  "), ("A or RT Button", "A or C Button"),
            ("RB Button", "R Button"), ("LB Button", "L Button"), ("RB:", "R:"), ("\u2261Button", "START Button"),
            ("\u2261 button", "START button"), ("\u2261", "START ")]
# longer PC phrases as recipes (resolved by init): (index to insert at, recipe, replacement)
_BUTTON_PHRASES = [(3, '{071_00_en_xbox:60:168:23}', '(A, B, C, X, Y, or Z)'),
                   (None, '{001_08_en_xbox:176:17:59}', 'Do not press Power or Reset\n③while saving.')]
BUTTONS = None

PARAMS = {0x0F: 1, 0x11: 1, 0x13: 1, 0x0E: 1, 0x18: 2}


def init(pc):
    global BUTTONS
    BUTTONS = list(_BUTTONS)
    for at, recipe, new in _BUTTON_PHRASES:
        pair = (pc.resolve(recipe), new)
        if at is None: BUTTONS.append(pair)
        else: BUTTONS.insert(at, pair)


def enc(s, en=False):
    if en:
        for a, b in BUTTONS: s = s.replace(a, b)
        for k in PC_ONLY_MARKUP: s = s.replace(k, '')
    out = encode(s, en)
    if en and 0x0B in out: out = pad_right_aligned(out)
    return out


def enc_pair(jp, en):
    return sanitize(enc(jp), enc(en, True))


def _is_lead(c): return 0x81 <= c <= 0x9F or 0xE0 <= c <= 0xFC


def pad_right_aligned(b):
    """A right-aligned (0x0B) run ending in a narrow ASCII glyph overflows the window edge and wraps into column 0.
    End such lines with 0x7F. Normal font (0x0E 0x01) only: in icon mode (0x0E 0x04) 0x7F draws a map tile."""
    out = bytearray(); i = 0; mode = 1
    seen_b = False; last_ascii = False

    def flush():
        if seen_b and last_ascii and mode == 1: out.extend(b'\x7f')
    while i < len(b):
        c = b[i]
        if _is_lead(c):
            out += b[i:i + 2]; i += 2; last_ascii = False; continue
        if c == 0x0E and i + 1 < len(b):
            n = 3 if b[i + 1] == 4 else 2
            mode = b[i + 1]
            out += b[i:i + n]; i += n; last_ascii = False; continue
        if c == 0x0A:
            flush(); seen_b = False; last_ascii = False; out.append(c); i += 1; continue
        if c == 0x0B: seen_b = True
        last_ascii = 0x20 < c < 0x7F
        out.append(c); i += 1
    flush()
    return bytes(out)


def pad_line_ends(b):
    """Dialogue: a line ending in a narrow ASCII glyph makes the line sprite one tile wider and shows the next
    line's first tile. End such lines with 0x7F. Nothing is padded after an unknown 0x10 command."""
    out = bytearray(); i = 0; last_ascii = False; unknown = False

    def end_line():
        if last_ascii and not unknown: out.extend(b'\x7f')
    while i < len(b):
        c = b[i]
        if _is_lead(c):
            out += b[i:i + 2]; i += 2; last_ascii = False; continue
        if c in (0x0A, 0x07, 0x00):
            end_line(); out.append(c); i += 1; last_ascii = False; unknown = False; continue
        if c == 0x10: unknown = True; out.append(c); i += 1; continue
        if c in PARAMS and not unknown:
            n = PARAMS[c] + (1 if c == 0x0E and i + 1 < len(b) and b[i + 1] == 4 else 0)
            out += b[i:i + 1 + n]; i += 1 + n; last_ascii = False
            continue
        last_ascii = 0x20 <= c < 0x7F and not unknown
        out.append(c); i += 1
    end_line()
    return bytes(out)


def pad_ui(b):
    """UI strings: pad with 0x7F where an ASCII run ends (line end, string end, before 0x0B). Normal font only."""
    out = bytearray(); i = 0; mode = 1; last = False

    def pad():
        if last and mode == 1 and not (out and out[-1] == 0x7F): out.append(0x7F)
    while i < len(b):
        c = b[i]
        if _is_lead(c):
            out += b[i:i + 2]; i += 2; last = False; continue
        if c in (0x0A, 0x0B, 0x07):
            pad(); out.append(c); i += 1; last = False; continue
        if c == 0x0E and i + 1 < len(b):
            n = 3 if b[i + 1] == 4 else 2
            pad()
            mode = b[i + 1]
            out += b[i:i + n]; i += n; last = False; continue
        if c in PARAMS:
            n = PARAMS[c]; out += b[i:i + 1 + n]; i += 1 + n; last = False; continue
        last = 0x20 <= c < 0x7F
        out.append(c); i += 1
    pad()
    return bytes(out)


def textwidth(s, widths):
    return sum(widths[ord(ch)] if ord(ch) < 128 else 10 for ch in s)


def layout(segs, widths):
    """[(text, x)] -> one string with pixel-exact gaps (full-width space 10 px, ' ' 4, 0x1B 2, 0x1A 1)"""
    out = ''; x = 0
    for t, tx in segs:
        gap = tx - x; assert gap >= 0, (t, gap)
        out += '\\x81\\x40' * (gap // 10); gap %= 10
        out += ' ' * (gap // 4); gap %= 4
        out += '\\x1B' * (gap // 2) + '\\x1A' * (gap % 2)
        out += t; x = tx + textwidth(t, widths)
    return out

"""Game text notation shared by both consoles (Shift-JIS strings with one-byte control codes).

Control codes are written as circled numbers (the notation of the PC CSVs), parameter bytes and other
unprintable bytes as \\xNN, newline as a real newline. Codes seen in the game:
  0x07 page break        0x0B right-align        0x0C centre line       0x0E xx colour / renderer
  0x0F xx speaker/face   0x11 xx (PC wait)       0x13 xx insert name    0x18 xx xx scene
  0x08 xx PC markup      0x0D xx page speaker    0x10 script command    0x15/0x16 tab stop set/jump
"""
CC = {'Ⅲ': 0x18, '⑭': 0x09, '①': 1, '②': 0x0B, '③': 0x0C, '④': 0x0E, '⑤': 0x15, '⑥': 0x16, '⑧': 6, '⑨': 7,
      '⑩': 0x0D, '⑪': 0x0F, '⑫': 0x13, '⑬': 8, '⑮': 0x11, '⑲': 0x10}
CC_SYMBOL = {v: k for k, v in CC.items()}
PARAMS = {0x0F: 1, 0x11: 1, 0x13: 1, 0x0E: 1, 0x18: 2, 0x08: 1}   # parameter bytes per code ('0x0E 0x04' takes 2)
PC_ONLY_MARKUP = '⑯⑰⑱'   # circled 16-18: PC layout markup with no console equivalent

# PC typography -> ASCII (English only, and not right after a full-width character)
EN_MAP = {'\u2019': "'", '\u2018': "'", '\u201c': '"', '\u201d': '"', '\u2026': '...', '\u2014': '-', '\u2013': '-',
          '\u00e9': 'e', '\u00d7': 'x', '\u3000': ' ', '\u301c': '~', '\u30fc': '-'}
# characters of the Windows code page that plain Shift-JIS spells differently
JIS_COMPAT = {'\u2212': '\uff0d', '\u301c': '\uff5e', '\u2016': '\u2225', '\u2014': '\u2015', '\u00a2': '\uffe0',
              '\u00a3': '\uffe1', '\u00ac': '\uffe2'}


def is_sjis_lead(c): return 0x81 <= c <= 0x9F or 0xE0 <= c <= 0xFC


def encode(s, en=False, jis_compat=False):
    """symbol notation -> bytes. en: map PC typography to ASCII. jis_compat: fall back to JIS_COMPAT."""
    out = bytearray(); i = 0; s = s.replace('\r', '')
    while i < len(s):
        c = s[i]
        if s[i:i + 2] == '\\x': out.append(int(s[i + 2:i + 4], 16)); i += 4; continue
        if c in CC: out.append(CC[c])
        elif c == '⑳': out += b'\x81\x57'          # circled 20: a literal Shift-JIS 0x8157
        else:
            if en and c in EN_MAP and not (0xFF01 <= ord(s[i - 1] if i else 'a') <= 0xFF5E):
                c = EN_MAP[c]
            try: out += c.encode('cp932')
            except UnicodeEncodeError:
                if not jis_compat: raise
                out += JIS_COMPAT.get(c, c).encode('cp932')
        i += 1
    return bytes(out)


def decode(b):
    """bytes -> symbol notation (inverse of encode for game strings)"""
    out = []; i = 0
    while i < len(b):
        c = b[i]
        if is_sjis_lead(c) and i + 1 < len(b) and (0x40 <= b[i + 1] <= 0x7E or 0x80 <= b[i + 1] <= 0xFC):
            pair = b[i:i + 2]
            if pair == b'\x81\x57': out.append('⑳')
            else:
                try:
                    t = pair.decode('cp932')
                    if 0xE000 <= ord(t) <= 0xF8FF or t in CC or t == '⑳' or t.encode('cp932') != pair: raise ValueError
                    out.append(t)
                except (UnicodeDecodeError, ValueError): out.append('\\x%02x\\x%02x' % (pair[0], pair[1]))
            i += 2; continue
        if c in PARAMS and c in CC_SYMBOL:
            out.append(CC_SYMBOL[c]); n = PARAMS[c]
            if c == 0x0E and i + 1 < len(b) and b[i + 1] == 4: n = 2
            for k in range(n):
                if i + 1 + k < len(b): out.append('\\x%02x' % b[i + 1 + k])
            i += 1 + n; continue
        if c == 0x0A: out.append('\n')
        elif c in CC_SYMBOL: out.append(CC_SYMBOL[c])
        elif 0x20 <= c <= 0x7E: out.append(chr(c))
        elif 0xA1 <= c <= 0xDF: out.append(bytes([c]).decode('cp932'))
        else: out.append('\\x%02x' % c)
        i += 1
    return ''.join(out)


def _drop_code(e, code):
    """remove every `code` + its one parameter byte (Shift-JIS pairs are skipped intact)"""
    out = bytearray(); i = 0
    while i < len(e):
        c = e[i]
        if is_sjis_lead(c): out += e[i:i + 2]; i += 2; continue
        if c == code: i += 2; continue
        out.append(c); i += 1
    return out


def sanitize(j, e):
    """Fit PC English control codes to the console string j: drop PC-only codes the Japanese original does not
    use, keep the original's speaker/scene prefixes, turn PC line feeds (0x01) into newlines."""
    e = bytearray(e)
    if 0x11 not in j: e = e.replace(b'\x11', b'')
    if j[:1] != b'\x0f' and e[:1] == b'\x0f': e = e[2:]
    if j[:1] == b'\x0f' and e[:1] != b'\x0f': e = bytearray(j[:2]) + e      # keep the speaker/face set
    if 0x08 not in j: e = _drop_code(e, 0x08)
    if 0x0E not in j:
        # a string ending in a non-default colour leaves the renderer switched: later panel text gets garbled
        e = _drop_code(e, 0x0E)
    if 0x01 not in j and not any(x in j for x in (0x0E, 0x13, 0x0F)):
        # 0x01 -> newline, but never a parameter byte ('0x0E 0x01' must not become colour 0x0A)
        out = bytearray(); i = 0
        while i < len(e):
            c = e[i]
            if is_sjis_lead(c) or c in (0x0E, 0x0F, 0x08, 0x13): out += e[i:i + 2]; i += 2; continue
            out.append(0x0A if c == 0x01 else c); i += 1
        e = out
    e = bytes(e)
    if j[:1] == b'\x18' and e[:1] != b'\x18':        # scene code dropped by the PC text: keep the original prefix
        k = 1
        while k < len(j) and (j[k] < 0x20 or k < 3): k += 1
        e = j[:k] + e
    jp_pages, en_pages = j.split(b'\x07'), e.split(b'\x07')   # page-leading 0x0D xx dropped by the PC text
    if len(jp_pages) == len(en_pages) and any(p[:1] == b'\x0d' and q[:1] != b'\x0d' for p, q in zip(jp_pages, en_pages)):
        e = b'\x07'.join(p[:2] + q if p[:1] == b'\x0d' and q[:1] != b'\x0d' else q for p, q in zip(jp_pages, en_pages))
    return e

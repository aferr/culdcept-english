"""English byte-string helpers: encoding of the table's symbol notation, control-code parity vs the JP original,
fixed-pitch word wrap (half-width ASCII = ~9 px per char, ~28 chars per dialogue line)."""
import difflib, re
from common.textcodes import encode, is_sjis_lead as SJ

# control codes with parameter bytes (page-leading 0x0d takes one parameter, see ctl_seq(strict_0d))
PARAMS = {0x0f: 1, 0x11: 1, 0x13: 1, 0x0e: 1, 0x18: 2, 0x08: 1}

def enc(en):
    """symbol-notation English -> bytes. PC-only markup (circled 16-18) dropped; residual non-ASCII is a lint error (checked by caller)."""
    for k in '\u246f\u2470\u2471': en = en.replace(k, '')
    return encode(en, True, True)

def ctl_seq(b, d0=True):
    """sequence of control tokens (code + parameter bytes); page breaks (0x07) excluded. 0x0d = page-leading speaker command (1 param)"""
    out = []; i = 0; n = len(b); start = True
    while i < n:
        c = b[i]
        if SJ(c) and i + 1 < n: i += 2; start = False; continue
        if c < 0x20 and c not in (0x0a, 0x07):
            k = PARAMS.get(c, 1 if (c == 0x0d and d0) else 0)
            if c == 0x0e and i + 1 < n and b[i + 1] == 4: k = 2
            out.append(bytes(b[i:i + 1 + k])); i += 1 + k; continue
        i += 1
    return out

# arrows, shapes, full-width symbols and Latin, the kanji used as the 'end' glyph
ALLOWED = (set('\u2190\u2192\u2191\u2193\u25c6\u25c7\u25b3\u25a1\u25cb\uff0a\uff05\uff08\uff09\uff1a\uff06\u00d7\u221e\u03b1\u03b2\u3000'
               '\u300c\u300d\u7d42\uff4f\uff4e\uff54\uff44\uff45\uff49\uff52\uff41\uff43\uff53\uff4d\uff34')
           | set(chr(c) for c in range(0xFF21, 0xFF5B)) | set(chr(c) for c in range(0xFF10, 0xFF1A)))
def sj_ok(b, jb=b''):
    """English text may contain only ASCII, control codes, half-width icon glyphs (0xA1-0xDF) and a small set of deliberate JP-font glyphs (arrows, full-width Latin...)"""
    i = 0; n = len(b)
    while i < n:
        c = b[i]
        if SJ(c) and bytes(b[i:i + 2]) in jb or (SJ(c) and bytes(b[i:i + 1]) in jb and b[i + 1:i + 2] and not (0x40 <= b[i + 1] <= 0xfc)): i += 2 if (i + 1 < n and (0x40 <= b[i + 1] <= 0xfc)) else 1; continue
        if SJ(c) and i + 1 < n:
            try: ch = b[i:i + 2].decode('cp932')
            except Exception: return False
            if ch not in ALLOWED: return False
            i += 2
        elif SJ(c): return False
        else: i += 1
    return True

# ------------------------------------------------------------------ wrapping
def _tokens(b):
    """-> list of (kind, bytes): 'c' control token, 'w' space/newline, 'x' ordinary char / 2-byte char"""
    out = []; i = 0; n = len(b)
    while i < n:
        c = b[i]
        if SJ(c) and i + 1 < n: out.append(('x', bytes(b[i:i + 2]))); i += 2; continue
        if c in (0x20, 0x0a): out.append(('w', bytes([c]))); i += 1; continue
        if c < 0x20 and c != 0x07:
            k = PARAMS.get(c, 1 if c == 0x0d else 0)
            if c == 0x0e and i + 1 < n and b[i + 1] == 4: k = 2
            out.append(('c', bytes(b[i:i + 1 + k]))); i += 1 + k; continue
        out.append(('x', bytes([c]))); i += 1
    return out

NAMEW = 8   # width reserved for a substituted name / %s
def _w(t):
    k, v = t
    if k == 'x': return 2 if len(v) == 2 else 1
    if k == 'c': return NAMEW if v[0] == 0x13 else 0
    return 1

def _words(tokens):
    words = []; cur = []
    for t in tokens:
        if t[0] == 'w':
            if cur: words.append(cur); cur = []
        else: cur.append(t)
    if cur: words.append(cur)
    return words

def fill(tokens, width):
    """greedy word fill; tokens may contain 'w' breaks. -> list of lines (each a bytes object)"""
    words = []; cur = []; wd = 0
    for t in tokens:
        if t[0] == 'w':
            if cur: words.append((cur, wd)); cur = []; wd = 0
        else: cur.append(t); wd += _w(t)
    if cur: words.append((cur, wd))
    lines = []; line = b''; lw = 0
    for w, wd in words:
        wb = b''.join(v for _, v in w)
        if lw == 0: line, lw = wb, wd
        elif lw + 1 + wd <= width: line += b' ' + wb; lw += 1 + wd
        else: lines.append(line); line, lw = wb, wd
        while lw > width and len(line) > width:   # single over-long word: hard split
            lines.append(line[:width]); line = line[width:]; lw = len(line)
    if line or not lines: lines.append(line)
    return lines

def wrap_pages(e, width, maxlines, split_pages=True, namew=None, balance=False):
    """Dialogue text: re-flow each page (pages start after 0x07 or at a 0x0f speaker command); leading control tokens and trailing control
    tokens stay where they are. Text longer than maxlines lines is continued on a new page (0x07)."""
    # split into page chunks: boundaries after 0x07 and before 0x0f
    pages = []; cur = bytearray(); i = 0; n = len(e)
    while i < n:
        c = e[i]
        if SJ(c) and i + 1 < n: cur += e[i:i + 2]; i += 2; continue
        if c == 0x07: pages.append((bytes(cur), True)); cur = bytearray(); i += 1; continue
        if c == 0x0f and cur and any(not (x < 0x20 or x == 0x20) for x in cur) :
            pages.append((bytes(cur), False)); cur = bytearray()
        if c in PARAMS or c == 0x0d:
            k = PARAMS.get(c, 1)
            if c == 0x0e and i + 1 < n and e[i + 1] == 4: k = 2
            cur += e[i:i + 1 + k]; i += 1 + k; continue
        cur.append(c); i += 1
    pages.append((bytes(cur), None))
    out = bytearray()
    for pg, sep in pages:
        toks = _tokens(pg)
        # leading control tokens (and whitespace between them) / trailing control tokens
        a = 0
        # opponent quotes (namew set): a name at the start of the text takes box width, so it stays in the body
        while a < len(toks) and toks[a][0] == 'c' and not (namew and toks[a][1][0] == 0x13): a += 1
        lead = b''.join(v for _, v in toks[:a]); rest = toks[a:]
        z = len(rest)
        while z > 0 and rest[z - 1][0] == 'c': z -= 1
        body, tail = rest[:z], b''.join(v for _, v in rest[z:])
        global NAMEW
        old_w = NAMEW
        if namew: NAMEW = namew
        try:
            lines = fill(body, width) if body else []
            if balance and len(lines) > 1:       # same number of lines, as even as possible (no one-word last lines)
                n = len(lines)
                longest = max(sum(_w(t) for t in w) for w in _words(body))
                for w_ in range(longest, width):
                    f_ = fill(body, w_)
                    if len(f_) == n: lines = f_; break
        finally: NAMEW = old_w
        if split_pages and maxlines and len(lines) > maxlines:
            per = maxlines
            if balance: per = -(-len(lines) // -(-len(lines) // maxlines))       # 4 lines -> 2 + 2 instead of 3 + 1
            groups = [lines[k:k + per] for k in range(0, len(lines), per)]
            txt = b'\x07'.join(b'\n'.join(g) for g in groups)
        else: txt = b'\n'.join(lines)
        out += lead + txt + tail
        if sep: out += b'\x07'
    return bytes(out)

# ------------------------------------------------------------------ control-code repair (PC text -> PSX control codes)
def spans(b, d0=True):
    """control tokens with byte spans: [(start, end, bytes)] (page breaks 0x07 excluded; NUL = stray token)"""
    out = []; i = 0; n = len(b)
    while i < n:
        c = b[i]
        if SJ(c) and i + 1 < n: i += 2; continue
        if c < 0x20 and c not in (0x0a, 0x07):
            k = PARAMS.get(c, 1 if (c == 0x0d and d0) else 0)
            if c == 0x0e and i + 1 < n and b[i + 1] == 4: k = 2
            out.append((i, min(n, i + 1 + k), bytes(b[i:i + 1 + k]))); i += 1 + k; continue
        i += 1
    return out

def repair(jb, e, d0=True):
    """make the control-token sequence of e equal to jb's: PC-only tokens deleted, tokens only the JP original has inserted
    next to their JP neighbours, differing parameters taken from the JP token"""
    jt, et = spans(jb, d0), spans(e, d0)
    if [t[2] for t in jt] == [t[2] for t in et]: return e
    sm = difflib.SequenceMatcher(None, [t[2] for t in jt], [t[2] for t in et], autojunk=False)
    dele = []; ins = []   # (pos, bytes)
    rep = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal': continue
        if tag == 'replace' and i2 - i1 == j2 - j1:
            for k in range(i2 - i1): rep[j1 + k] = jt[i1 + k][2]
            continue
        for k in range(j1, j2): dele.append(k)
        if i2 > i1:
            run = b''.join(jt[k][2] for k in range(i1, i2))
            if i1 > 0 and jt[i1 - 1][1] == jt[i1][0] and j1 > 0: pos = et[j1 - 1][1]
            elif i2 < len(jt) and jt[i2 - 1][1] == jt[i2][0] and j2 < len(et): pos = et[j2][0]
            elif i2 == len(jt): pos = len(e)
            elif i1 == 0: pos = 0
            else: pos = et[j1 - 1][1] if j1 > 0 else 0
            ins.append((pos, run))
    out = bytearray(); cut = {}
    for k in dele: cut[et[k][0]] = et[k][1]
    for k, v in rep.items(): cut[et[k][0]] = (et[k][1], v)
    insat = {}
    for pos, run in ins: insat[pos] = insat.get(pos, b'') + run
    i = 0; n = len(e)
    while i <= n:
        if i in insat: out += insat[i]
        if i == n: break
        if i in cut:
            c = cut[i]
            if isinstance(c, tuple): out += c[1]; i = c[0]
            else: i = c
            continue
        out.append(e[i]); i += 1
    return bytes(out)

def rewrap_lines(e, limit, dup=(0x0c,)):
    """UI text: split only lines wider than `limit` characters at spaces (greedy); a leading centre code (0x0c) is repeated on the new lines.
    Existing line breaks are kept. Page breaks (0x07) end a line."""
    if b'\x07' in e: return b'\x07'.join(rewrap_lines(p, limit, dup) for p in e.split(b'\x07'))
    out = []
    for line in e.split(b'\n'):
        toks = _tokens(line)
        w = sum(_w(t) for t in toks)
        if w <= limit: out.append(line); continue
        lead = b''
        k = 0
        while k < len(toks) and toks[k][0] == 'c' and toks[k][1][0] in dup: lead += toks[k][1]; k += 1
        body = toks[k:]
        out += [lead + l for l in fill(body, limit)]
    return b'\n'.join(out)

def pad_first_line(e):
    """centred popups (0x0c per line) are sized from their FIRST line: widen it with trailing spaces when another line is wider"""
    lines = e.split(b'\n')
    if len(lines) < 2 or not lines[0] or not all(l.startswith(b'\x0c') for l in lines if l): return e
    ws = [sum(_w(t) for t in _tokens(l)) for l in lines]
    if ws[0] >= max(ws[1:]): return e
    lines[0] += b' ' * (max(ws[1:]) - ws[0])
    return b'\n'.join(lines)

def px(b):
    """pixel width estimate of a text run: ASCII ~9 px, full-width and half-width icon glyphs (0xA1-0xDF) 12 px, control codes 0"""
    w = 0; i = 0
    while i < len(b):
        c = b[i]
        if SJ(c): w += 12; i += 2; continue
        if c >= 0xa1: w += 12
        elif c >= 0x20: w += 9
        i += 1
    return w
TABSTOP = 90   # help key hints: 0x15 sets a tab stop at the end of the label, 0x16 jumps to it (JP: colon column at ~88 px)
def tabpad(e):
    """help key-hint lines 'label<0x15>: text' / 'label<0x16>: text': the label before 0x15 must be at least as wide as every label before a 0x16
    (a label past the stop makes the text overprint it): pad the 0x15 label with spaces up to TABSTOP px."""
    out = []
    for l in e.split(b'\n'):
        k = l.find(b'\x15')
        if k >= 0:
            j = l.rfind(b'\x07', 0, k) + 1       # label starts after a page break
            lab = l[j:k]
            while px(lab) < TABSTOP: lab += b' '
            l = l[:j] + lab + l[k:]
        out.append(l)
    return b'\n'.join(out)

def reflow_help(e, width=28, maxlines=4):
    """help pages: prose lines are re-filled to `width`; header (◆) and key-hint lines (colour codes / button names) keep their line breaks"""
    pages = e.split(b'\x07'); out = []
    for pg in pages:
        lines = pg.split(b'\n'); res = []; run = []
        def flush():
            if run:
                toks = []
                for l in run:
                    if toks: toks.append(('w', b' '))
                    toks += _tokens(l)
                res.extend(fill(toks, width)); run.clear()
        lead = b''
        for i, l in enumerate(lines):
            keep = (b'\x15' in l or b'\x16' in l or l.lstrip(b'\x0f\x05').startswith((b'\x81\x9f', b'D-pad', b'L1 ', b'R1 ', b'SELECT')))
            if keep: flush(); res.append(l)
            else: run.append(l)
        flush()
        out.append(b'\n'.join(res))
    return b'\x07'.join(out)

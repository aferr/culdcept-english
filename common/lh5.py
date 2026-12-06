"""Culdcept type-08 compressed blobs: [0x08][size, 2 or 3 bytes][LHA -lh5- bit stream].

Same container on Saturn and PlayStation. Size field: big-endian u16; if bit 15 is set the size is
(byte 3 << 15) | (u16 & 0x7FFF).
"""
NC, NT, NP = 510, 19, 14          # literal/length, code-length and position alphabets
CBIT, TBIT, PBIT = 9, 5, 4
WINDOW, MAX_MATCH, MIN_MATCH = 8192, 255, 3


def parse_header(d):
    """-> (decoded size, offset of the bit stream)"""
    assert d[0] == 0x08, hex(d[0])
    v = (d[1] << 8) | d[2]
    if v & 0x8000:
        return (d[3] << 15) | (v & 0x7FFF), 4
    return v, 3


# ---------------------------------------------------------------------------------------------- decoder


class _BitReader:
    def __init__(self, data, pos):
        self.d = data; self.p = pos; self.buf = 0; self.n = 0

    def get(self, k):
        while self.n < k:
            b = self.d[self.p] if self.p < len(self.d) else 0
            self.p += 1; self.buf = (self.buf << 8) | b; self.n += 8
        self.n -= k
        v = (self.buf >> self.n) & ((1 << k) - 1)
        self.buf &= (1 << self.n) - 1
        return v

    def peek(self, k):
        saved = (self.p, self.buf, self.n)
        v = self.get(k)
        self.p, self.buf, self.n = saved
        return v


class _Table:
    """Huffman decoder for one alphabet, or a constant symbol when the block uses a single one."""
    def __init__(self, lens, const=None):
        self.const = const
        if const is not None: return
        count = [0] * 17
        for l in lens:
            if l: count[l] += 1
        start = [0] * 18          # LHA code assignment: codes left-aligned in 16 bits
        for i in range(1, 17):
            start[i + 1] = start[i] + (count[i] << (16 - i))
        self.codes = {}
        self.maxlen = max(lens) if lens else 0
        for sym, l in enumerate(lens):
            if l:
                self.codes[(l, start[l] >> (16 - l))] = sym
                start[l] += 1 << (16 - l)

    def read(self, br):
        if self.const is not None: return self.const
        for l in range(1, self.maxlen + 1):
            sym = self.codes.get((l, br.peek(l)))
            if sym is not None:
                br.get(l); return sym
        raise ValueError('bad lh5 code')


def _read_pt_len(br, nn, nbit, special):
    n = br.get(nbit)
    if n == 0:
        return _Table(None, br.get(nbit))
    lens = [0] * nn; i = 0
    while i < n:
        c = br.get(3)
        if c == 7:
            while br.get(1): c += 1
        lens[i] = c; i += 1
        if i == special:
            for _ in range(br.get(2)): lens[i] = 0; i += 1
    return _Table(lens)


def _read_c_len(br, pt):
    n = br.get(CBIT)
    if n == 0:
        return _Table(None, br.get(CBIT))
    lens = [0] * NC; i = 0
    while i < n:
        c = pt.read(br)
        if c <= 2:
            run = 1 if c == 0 else br.get(4) + 3 if c == 1 else br.get(CBIT) + 20
            i += run
        else:
            lens[i] = c - 2; i += 1
    return _Table(lens)


def decompress(d):
    size, pos = parse_header(d)
    br = _BitReader(d, pos); out = bytearray(); left = 0
    while len(out) < size:
        if left == 0:
            left = br.get(16)
            pt = _read_pt_len(br, NT, TBIT, 3)
            ctab = _read_c_len(br, pt)
            ptab = _read_pt_len(br, NP, PBIT, -1)
        left -= 1
        c = ctab.read(br)
        if c < 256:
            out.append(c)
        else:
            p = ptab.read(br)
            if p > 1: p = (1 << (p - 1)) + br.get(p - 1)
            src = len(out) - p - 1
            for k in range(c - 253): out.append(out[src + k])
    return bytes(out[:size])


def unpack(blob):
    """content of a blob that is lh5 (type 08) or stored raw"""
    return decompress(blob) if blob[:1] == b'\x08' else bytes(blob)


# ---------------------------------------------------------------------------------------------- encoder


class _BitWriter:
    def __init__(self): self.out = bytearray(); self.acc = 0; self.n = 0

    def put(self, k, v):
        for i in range(k - 1, -1, -1):
            self.acc = (self.acc << 1) | ((v >> i) & 1); self.n += 1
            if self.n == 8: self.out.append(self.acc); self.acc = 0; self.n = 0

    def flush(self):
        if self.n: self.out.append(self.acc << (8 - self.n)); self.acc = 0; self.n = 0
        return bytes(self.out)


def _huffman_lengths(freq, maxlen=16):
    """length-limited code lengths (package-merge) -> (lens, None), or (zeros, symbol) for a single symbol"""
    syms = [i for i, f in enumerate(freq) if f]
    lens = [0] * len(freq)
    if len(syms) < 2: return lens, (syms[0] if syms else 0)
    items = sorted((freq[s], [s]) for s in syms)
    cur = list(items)
    for _ in range(maxlen - 1):
        packages = [(cur[i][0] + cur[i + 1][0], cur[i][1] + cur[i + 1][1]) for i in range(0, len(cur) - 1, 2)]
        cur = sorted(items + packages, key=lambda x: x[0])
    for _, ss in cur[:2 * len(syms) - 2]:
        for s in ss: lens[s] += 1
    return lens, None


def _codes(lens):
    count = [0] * 18
    for l in lens:
        if l: count[l] += 1
    start = [0] * 18
    for i in range(1, 17): start[i + 1] = start[i] + (count[i] << (16 - i))
    assert start[17] == 1 << 16, 'incomplete code'
    c = [0] * len(lens)
    for s, l in enumerate(lens):
        if l: c[s] = start[l] >> (16 - l); start[l] += 1 << (16 - l)
    return c


def _put_sym(bw, tab, s):
    lens, const, cd = tab
    if const is None: bw.put(lens[s], cd[s])


def _write_pt(bw, lens, const, nn, nbit, special):
    if const is not None:
        bw.put(nbit, 0); bw.put(nbit, const); return
    n = nn
    while n > 0 and lens[n - 1] == 0: n -= 1
    bw.put(nbit, n); i = 0
    while i < n:
        k = lens[i]; i += 1
        if k <= 6: bw.put(3, k)
        else: bw.put(k - 3, (1 << (k - 3)) - 2)
        if i == special:
            j = i
            while j < 6 and j < n and lens[j] == 0: j += 1
            bw.put(2, j - i); i = j


def _c_runs(clen):
    """code lengths of the literal/length alphabet -> (count, [(code-length symbol, extra bits)])"""
    n = NC
    while n > 0 and clen[n - 1] == 0: n -= 1
    out = []; i = 0
    while i < n:
        k = clen[i]; i += 1
        if k == 0:
            cnt = 1
            while i < n and clen[i] == 0: i += 1; cnt += 1
            if cnt <= 2: out += [(0, None)] * cnt
            elif cnt <= 18: out.append((1, cnt - 3))
            elif cnt == 19: out += [(0, None), (1, 15)]
            else: out.append((2, cnt - 20))
        else: out.append((k + 2, None))
    return n, out


def _find_matches(d):
    """greedy LZ77 parse with one-step lazy matching -> tokens: int (literal) or (length, distance - 1)"""
    head = {}; prev = [-1] * len(d); toks = []
    n = len(d)

    def best(i):
        if i + MIN_MATCH > n: return 0, 0
        j = head.get(d[i:i + 3], -1); bl = 0; bp = 0; chain = 256
        lim = min(MAX_MATCH, n - i)
        while j >= 0 and i - j <= WINDOW - 1 and chain:
            if bl < lim and d[j + bl] == d[i + bl]:
                l = 3
                while l < lim and d[j + l] == d[i + l]: l += 1
                if l > bl:
                    bl, bp = l, i - j - 1
                    if l == lim: break
            j = prev[j]; chain -= 1
        return bl, bp

    def insert(i):
        if i + 3 <= n:
            k = d[i:i + 3]; prev[i] = head.get(k, -1); head[k] = i

    i = 0
    while i < n:
        l, p = best(i)
        if l >= MIN_MATCH and i + 1 < n:
            insert(i)
            l2, _ = best(i + 1)
            if l2 > l + 1:
                toks.append(d[i]); i += 1; continue
            toks.append((l, p))
            for k in range(1, l): insert(i + k)
            i += l; continue
        insert(i)
        if l >= MIN_MATCH:
            toks.append((l, p)); i += l
        else:
            toks.append(d[i]); i += 1
    return toks


def _encode_block(bw, toks):
    cf = [0] * NC; pf = [0] * NP
    for t in toks:
        if isinstance(t, int): cf[t] += 1
        else: cf[t[0] + 253] += 1; pf[t[1].bit_length()] += 1
    clen, cconst = _huffman_lengths(cf)
    if cconst is None:
        n, runs = _c_runs(clen)
        tf = [0] * NT
        for s, _ in runs: tf[s] += 1
        tlen, tconst = _huffman_lengths(tf)
    plen, pconst = _huffman_lengths(pf)
    bw.put(16, len(toks))
    if cconst is None:
        _write_pt(bw, tlen, tconst, NT, TBIT, 3)
        ttab = (tlen, tconst, _codes(tlen) if tconst is None else None)
        bw.put(CBIT, n)
        for s, x in runs:
            _put_sym(bw, ttab, s)
            if s == 1: bw.put(4, x)
            elif s == 2: bw.put(CBIT, x)
    else:
        bw.put(TBIT, 0); bw.put(TBIT, 0); bw.put(CBIT, 0); bw.put(CBIT, cconst)
    _write_pt(bw, plen, pconst, NP, PBIT, -1)
    ctab = (clen, cconst, _codes(clen) if cconst is None else None)
    ptab = (plen, pconst, _codes(plen) if pconst is None else None)
    for t in toks:
        if isinstance(t, int): _put_sym(bw, ctab, t)
        else:
            l, p = t; _put_sym(bw, ctab, l + 253); s = p.bit_length(); _put_sym(bw, ptab, s)
            if s > 1: bw.put(s - 1, p - (1 << (s - 1)))


def compress(d, tune=False):
    """tune: also try smaller Huffman blocks and keep the smallest stream (helps noisy 8bpp art)"""
    toks = _find_matches(bytes(d)); best = None
    for blk in ((0xFFFF, 8192, 4096, 2048) if tune else (0xFFFF,)):
        bw = _BitWriter()
        for i in range(0, len(toks), blk): _encode_block(bw, toks[i:i + blk])
        body = bw.flush()
        if best is None or len(body) < len(best): best = body
    n = len(d)
    if n < 0x8000: hdr = bytes([8, n >> 8, n & 0xFF])
    else:
        assert n < (1 << 23)
        v = 0x8000 | (n & 0x7FFF); hdr = bytes([8, v >> 8, v & 0xFF, n >> 15])
    return hdr + best

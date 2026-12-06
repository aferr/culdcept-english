"""Write the translation table into the PSX game.

  EXE                 in place, must fit
  DAT 000/001         overlays: strings with proven references (pointers, lui/addiu pairs) are packed into the
                      pool of their own slots; unreferenced ones stay in place and must fit
  DAT 095/276         u16 BE offset tables, repacked
  DAT 096, 071-089    script streams, re-assembled and checked against the original
  DAT 090/110         resident UI parts / map info: in place, sizes kept
  DAT 003             card records, repacked including the ability-parameter offsets
Anything that cannot be done safely is collected as an error and fails the build.
"""
import re, struct
from common import lh5, script
from common.subarchive import split3
from . import mipsref, table, textfit as F
from .dat import set_decoded, set_parts

# re-wrap per source: (width, max lines per page, split into pages[, name width, balance])
WRAP = {'e095': (27, 3, True), 'script': (27, 3, True, 9, True)}
BUTTONS = [("'Up Button'", 'D-pad Up'), ("'Down Button'", 'D-pad Down')]   # PSX pad wording
DIALOGUE = ('e095', 'script', 'e096')
OVL_BASE = 0x80080000


class Insert:
    def __init__(self, b, pc):
        self.b = b; self.log = []; self.errs = []
        self.rows = table.make(b.orig_exe, b.dat, pc)
        self.fit = table.load_tsv('fit.tsv', pc)

    def L(self, m): self.log.append(m)
    def E(self, id_, m): self.errs.append(f'{id_}: {m}')

    def decoded(self, e):
        raw = self.b.dat.orig[e]
        return lh5.decompress(raw) if raw[:1] == b'\x08' else raw

    # ---------------------------------------------------------------- row -> English bytes
    def english(self, id_):
        """prepared English bytes for a row, None = keep the Japanese"""
        x = self.rows[id_]
        en = self.fit.get(id_, x['en'])
        if not en: return None
        for a, b in BUTTONS: en = en.replace(a, b)
        jb = x['b']; src = x['src']
        try: e = F.enc(en)
        except ValueError as ex: self.E(id_, 'encode failed: %s' % ex); return None
        if src in DIALOGUE: e = self.fix_speaker(jb, e)
        d0 = src in DIALOGUE
        e = F.repair(jb, e, d0)
        if src not in DIALOGUE + ('e276', 'card.desc', 'card.ability'):   # UI: keep the original's leading/trailing line breaks
            if jb.endswith(b'\n') and not e.endswith(b'\n'): e += b'\n'
            elif not jb.endswith(b'\n') and e.endswith(b'\n'): e = e[:-1]
            if jb.startswith(b'\n') and not e.startswith(b'\n'): e = b'\n' + e
            elif not jb.startswith(b'\n') and e.startswith(b'\n'): e = e[1:]
        specs = lambda b_: [m[-1:] for m in re.findall(rb'%[-0-9.*]*(?:z|l)?[dscxuf%]', b_)]
        if [m for m in specs(jb) if m != b'%'] != [m for m in specs(e) if m != b'%']:
            self.E(id_, 'printf specs differ: JP %s EN %s' % (specs(jb), specs(e)))
        unwrapped = e
        if src in ('exe', 'e000', 'e001'):
            # popups are ~28 characters wide (centred, several lines); single-line bars take ~38
            jpw = max(sum(8 if c < 0x80 else 6 for c in re.sub(rb'[\x00-\x1f]', b'', l)) for l in jb.split(b'\n'))
            lim = int(min(40, max(30, jpw / 8.5)))
            hand_laid = src == 'exe' and (self.fit.get(id_, '').startswith(' ') or b'z' in e and re.search(rb'%[-0-9]*z', e))
            if not hand_laid:
                e = F.rewrap_lines(e, lim if (b'\n' in e.rstrip(b'\n') or b'\x0c' in e) else 40)
            if src != 'e000': e = F.pad_first_line(e)
        elif src == 'e096': e = F.tabpad(F.reflow_help(F.rewrap_lines(e, 40, ())))
        if src in WRAP: e = F.wrap_pages(e, *WRAP[src])
        elif src in ('card.desc', 'card.ability'): e = F.wrap_pages(e, 14, 0, False)    # info panels ~14 characters
        elif src == 'e276':
            if e.count(b'\x0c') == 1:      # gallery caption: 18-character panel, title + 7 body lines
                e = F.rewrap_lines(e, 17)
                if e.count(b'\n') + 1 > 8: self.E(id_, 'gallery caption is %d lines (panel shows 8)' % (e.count(b'\n') + 1))
            else: e = F.wrap_pages(e, 27, 0, False)    # centred story panels (hand-broken lines)
        if id_ == 'EXE@80046be1':      # Memory Card block title: 64 bytes max; the name field starts at byte 24
            n = len(re.sub(rb'%-?\d*zs', b'x' * 14, re.sub(rb'%2zd', b'xxxx', re.sub(rb'%3zd', b'x' * 6, e))))
            if n > 64: self.E(id_, 'Memory Card title is %d bytes at the longest name (64 max)' % n)
            if e.find(b'%-7zs') != 24: self.E(id_, 'Memory Card title: the name field must start at byte 24')
        pc = unwrapped if src in ('exe', 'e000', 'e001') else e
        if F.ctl_seq(jb, d0) != F.ctl_seq(pc, d0):
            self.E(id_, 'control codes differ: JP %s EN %s' % (F.ctl_seq(jb, d0), F.ctl_seq(pc, d0)))
        if not F.sj_ok(e, jb): self.E(id_, 'non-ASCII bytes in English')
        if sum(t[2] == b'\x00' for t in F.spans(e, d0)) > sum(t[2] == b'\x00' for t in F.spans(jb, d0)):
            self.E(id_, 'stray NUL inside English text')
        return e

    @staticmethod
    def fix_speaker(jb, e):
        """the PC text may lack a speaker parameter after 0x0F (the next letter was taken as the parameter)"""
        jp = [t[1] for t in F.ctl_seq(jb) if t[0] == 0x0F]
        if not jp: return e
        out = bytearray(); k = 0; i = 0
        while i < len(e):
            c = e[i]
            if F.SJ(c): out += e[i:i + 2]; i += 2; continue
            if c == 0x0F and k < len(jp):
                if i + 1 < len(e) and e[i + 1] != jp[k] and 0x20 <= e[i + 1] < 0x7F: out += bytes([0x0F, jp[k]]); k += 1; i += 1; continue
                if i + 1 < len(e): out += e[i:i + 2]; k += 1; i += 2; continue
            out.append(c); i += 1
        return bytes(out)

    def rows_of(self, prefix):
        return [(k, x) for k, x in self.rows.items() if k.startswith(prefix)]

    def inplace(self, buf, items, name):
        """items [(offset, id)]: English at the Japanese position, NUL padded. -> [(offset, id, English)] that do not fit"""
        over = []
        for off, id_ in items:
            jb = self.rows[id_]['b']
            if bytes(buf[off:off + len(jb)]) != jb: self.E(id_, f'{name}: JP bytes not at 0x{off:x}'); continue
            e = self.english(id_)
            if e is None: continue
            if len(e) <= len(jb): buf[off:off + len(jb) + 1] = e + bytes(len(jb) + 1 - len(e))
            else: over.append((off, id_, e))
        return over

    # ---------------------------------------------------------------- regions
    def do_exe(self):
        items = [(int(k[4:], 16) - 0x80010000 + 0x800, k) for k, x in self.rows_of('EXE@')]
        for off, id_, e in self.inplace(self.b.exe, items, 'exe'):
            self.E(id_, f'EXE: English {len(e)} bytes > JP {len(self.rows[id_]["b"])} (add a shorter text to data/fit.tsv)')

    def do_overlay(self, ent, name):
        buf = bytearray(self.decoded(ent))
        S = {}   # offset -> [id, Japanese length, English]
        for k, x in self.rows_of(name + '@'):
            off = int(k.split('@')[1], 16); jb = x['b']
            if bytes(buf[off:off + len(jb)]) != jb: self.E(k, f'{name}: JP bytes not at 0x{off:x}'); continue
            e = self.english(k)
            if e is not None: S[off] = [k, len(jb), e]
        starts = {OVL_BASE + o for o in S}; interior = set()
        for o, (k, jl, e) in S.items(): interior.update(range(OVL_BASE + o + 1, OVL_BASE + o + jl + 1))
        refs = mipsref.find(bytes(buf), OVL_BASE, starts | interior)
        movable = {}; fixed = {}
        for o, (k, jl, e) in S.items():
            a = OVL_BASE + o
            if any(refs.get(x) for x in range(a + 1, a + jl + 1)): fixed[o] = 'interior reference'
            elif refs.get(a): movable[o] = refs[a]
            else: fixed[o] = 'no reference'
        for o, why in fixed.items():
            k, jl, e = S[o]
            if len(e) > jl: self.E(k, f'{name}: English {len(e)} bytes > JP {jl} and string is not relocatable ({why})'); continue
            buf[o:o + jl + 1] = e + bytes(jl + 1 - len(e))
        # pool = slots of the movable strings (+ zero padding up to 4-byte alignment)
        free = []
        for o in sorted(movable):
            end = o + S[o][1] + 1
            while end % 4 and end < len(buf) and buf[end] == 0 and end not in S: end += 1
            if free and free[-1][1] == o: free[-1][1] = end
            else: free.append([o, end])
        for a, b in free: buf[a:b] = bytes(b - a)
        pool0 = [list(c) for c in free]

        def reachable(o):
            """new address must keep the same lui value for every lui/lo reference"""
            old = OVL_BASE + o

            def ok(addr):
                for r in movable[o]:
                    if r[0] == 'lo':
                        if r[2] == 0xD:          # ori: unsigned low half
                            if addr >> 16 != old >> 16: return False
                        elif (addr + 0x8000) >> 16 != (old + 0x8000) >> 16: return False
                return True
            return ok
        order = sorted(movable, key=lambda o: -len(S[o][2]))

        def attempt(stay, displaced=frozenset()):
            fr = [list(c) for c in pool0]; placed = {}; fail = []

            def carve(a, n):
                for c in fr:
                    if c[0] <= a and a + n <= c[1]:
                        fr.remove(c)
                        if a > c[0]: fr.append([c[0], a])
                        if a + n < c[1]: fr.append([a + n, c[1]])
                        return True
                return False
            if stay:   # strings that fit their own slot stay
                for o in order:
                    need = len(S[o][2]) + 1
                    if o not in displaced and need <= S[o][1] + 1 and carve(o, need): placed[o] = o
            for o in order:
                if o in placed: continue
                need = len(S[o][2]) + 1; ok = reachable(o)
                if ok(OVL_BASE + o) and carve(o, need): placed[o] = o; continue
                best = None
                for c in fr:
                    if c[1] - c[0] >= need and ok(OVL_BASE + c[0]) and (best is None or c[1] - c[0] < best[1] - best[0]): best = c
                if best is None: fail.append(o); continue
                at = best[0]; carve(at, need); placed[o] = at
            return placed, fail, fr
        placed, fail, free = attempt(True); displaced = set(); srt = sorted(movable)
        for _ in range(40):
            if not fail: break
            for o in fail:
                k = srt.index(o)
                for j in (k - 1, k + 1, k - 2, k + 2):
                    if 0 <= j < len(srt): displaced.add(srt[j])
                displaced.add(o)
            placed, fail, free = attempt(True, frozenset(displaced))
        if fail:
            self.L(f'{name}: {len(fail)} strings still unplaced after displacement; packing all movable strings')
            placed, fail, free = attempt(False)
        self.L(f'{name}: {len(displaced)} strings displaced to fit')
        for o in fail: self.E(S[o][0], f'{name}: no pool room for {len(S[o][2]) + 1} bytes')
        moved = 0
        for o, at in placed.items():
            k, jl, e = S[o]; buf[at:at + len(e) + 1] = e + b'\0'
            if at != o:
                moved += 1; new = OVL_BASE + at
                for r in movable[o]:
                    if r[0] == 'ptr': struct.pack_into('<I', buf, r[1], new)
                    else:
                        w, = struct.unpack_from('<I', buf, r[1]); struct.pack_into('<I', buf, r[1], (w & 0xFFFF0000) | (new & 0xFFFF))
        self.L(f'{name}: {len(S)} strings: {len(fixed)} fixed, {len(placed)} packed ({moved} moved), '
               f'free pool left {sum(b - a for a, b in free)} bytes')
        self.put_decoded(ent, bytes(buf))

    def put_decoded(self, ent, data):
        if self.b.dat[ent][:1] == b'\x08': set_decoded(self.b.dat, ent, data)
        else: self.b.dat[ent] = data

    def do_table(self, ent, name):
        """u16 BE offset table (entries >= table length point at strings): replace strings, rewrite the table"""
        blob = self.decoded(ent); tl = struct.unpack('>H', blob[:2])[0]
        tab = [struct.unpack('>H', blob[i:i + 2])[0] for i in range(0, tl, 2)]
        ops = []
        for k, x in self.rows_of(name + '@'):
            off = int(k.split('@')[1], 16); jb = x['b']
            if blob[off:off + len(jb)] != jb: self.E(k, f'{name}: JP bytes not at 0x{off:x}'); continue
            e = self.english(k)
            if e is not None: ops.append((off, len(jb), e))
        ops.sort(); out = bytearray(blob[:tl]); pos = tl
        for off, jl, e in ops:
            out += blob[pos:off]; out += e; pos = off + jl
        out += blob[pos:]
        for i, o in enumerate(tab):     # every boundary shifts by the growth of the strings that end before it
            if tl <= o <= len(blob):
                n = o + sum(len(e) - jl for a, jl, e in ops if a + jl <= o)
                if n > 0xFFFF: self.E(name, 'table offset overflow')
                struct.pack_into('>H', out, 2 * i, n & 0xFFFF)
        self.L(f'{name}: {len(ops)} strings, {len(blob)} -> {len(out)} bytes')
        self.put_decoded(ent, bytes(out))

    def translate_stream(self, p, prefix, threshold=0xF0):
        start, tab, ins = script.load(p, threshold)
        for i in ins:
            if i['k'] != 'text': continue
            id_ = '%s@%x' % (prefix, i['at'])
            if id_ not in self.rows: continue
            e = self.english(id_)
            if e is not None: i['txt'] = e
        try:
            out = script.assemble(start, tab, ins, len(p), threshold); script.verify(p, out, threshold)
        except script.ScriptError as ex: self.E(prefix, str(ex)); return p
        return out

    def do_scripts(self):
        for e in range(71, 90):
            parts = list(split3(self.decoded(e))[0])
            parts[2] = self.translate_stream(parts[2], 'e%03d.s' % e)
            set_parts(self.b.dat, e, parts)
        self.put_decoded(96, self.translate_stream(self.decoded(96), 'e096.s', 0xEF))

    # ---------------------------------------------------------------- e090 (resident: parts keep their size), e110
    def edit_parts(self, ent, edits):
        """edits: {part: fn(decoded part) -> new decoded part}"""
        parts = list(split3(self.decoded(ent))[0])
        for i, fn in edits.items():
            raw = parts[i]; packed = False; dec = raw
            if raw[:1] == b'\x08':
                try: dec = lh5.decompress(raw); packed = True
                except Exception: pass   # not lh5 after all
            new = fn(dec)
            if new == dec: continue
            parts[i] = lh5.compress(new) if packed else new
        set_parts(self.b.dat, ent, parts)

    def card_names_part(self, p):
        n = struct.unpack('>H', p[:2])[0] // 2
        tab = [struct.unpack('>H', p[2 * i:2 * i + 2])[0] for i in range(n)] + [len(p)]
        out = []
        for k in range(n):
            r = p[tab[k]:tab[k + 1]]; id_ = 'e090.p5@%x' % (tab[k] + 0x2A)
            e = self.english(id_) if id_ in self.rows else None
            out.append(r if e is None else self.rebuild_name_record(r, e, id_))
        pos = 2 * n; hdr = bytearray()
        for r in out: hdr += struct.pack('>H', pos); pos += len(r)
        new = bytes(hdr) + b''.join(out)
        if len(new) > len(p): self.E('e090.p5', f'card name table grew {len(p)} -> {len(new)}'); return p
        self.L(f'e090.p5: card name table {len(p)} -> {len(new)} (padded to original size)')
        return new + bytes(len(p) - len(new))

    def rebuild_name_record(self, r, e, id_):
        h = [struct.unpack_from('<H', r, 2 * i)[0] for i in range(21)]
        ne = r.index(0, 0x2A)
        live = [f for f in (16, 18, 20) if h[f]]
        t0 = min(h[f] for f in live) if live else (ne + 4) & ~3
        if not (ne + 1 <= t0 and not any(r[ne + 1:t0])): self.E(id_, f'unexpected record layout (t0={t0})'); return r
        body = bytearray(r[:0x2A]) + e + b'\0'
        while len(body) % 4: body.append(0)
        d = len(body) - t0; body += r[t0:]
        for f in live: struct.pack_into('<H', body, 2 * f, h[f] + d)
        return bytes(body)

    def spell_part(self, p):
        """73 x 16-byte records (LE u16 self-relative offsets: +0 name, +2 description, +10 bytecode), then the
        strings; 0x09 pads to even before each name and bytecode"""
        n = 0x490 // 16
        recs = [bytearray(p[16 * k:16 * k + 16]) for k in range(n)]
        at = lambda k, f: 16 * k + struct.unpack('<H', recs[k][f:f + 2])[0]
        names = [at(k, 0) for k in range(n)]
        out = bytearray(p[:16 * n]); hit = 0
        for k in range(n):
            a = names[k]; name = p[a:p.index(b'\0', a)]
            d0 = at(k, 2); desc = p[d0:p.index(b'\0', d0)]
            bc = struct.unpack('<H', recs[k][10:12])[0]
            code = p[16 * k + bc:names[k + 1] if k + 1 < n else len(p)] if bc else b''
            ids = ['e090.p14@%x' % a, 'e090.p14@%x' % d0]
            en_n = self.english(ids[0]) if ids[0] in self.rows else None
            en_d = self.english(ids[1]) if ids[1] in self.rows else None
            hit += (en_n is not None) + (en_d is not None)
            if en_n is None: en_n = name
            if en_d is None: en_d = desc
            if len(out) % 2: out.append(9)
            na = len(out); out += en_n + b'\0'
            da = len(out); out += en_d + b'\0'
            struct.pack_into('<H', out, 16 * k, na - 16 * k); struct.pack_into('<H', out, 16 * k + 2, da - 16 * k)
            if bc:
                if len(out) % 2: out.append(9)
                ca = len(out); out += code
                struct.pack_into('<H', out, 16 * k + 10, ca - 16 * k)
        if len(out) > len(p): self.E('e090.p14', f'spell text part grew {len(p)} -> {len(out)} bytes'); return p
        self.L(f'e090.p14: {hit} strings translated, {len(p)} -> {len(out)} (padded to original size)')
        return bytes(out) + bytes(len(p) - len(out))

    def do_e090(self):
        self.edit_parts(90, {5: self.card_names_part, 14: self.spell_part})

    def do_e110(self):
        def fn_for(pi):
            def fn(p):
                p = bytearray(p)
                items = [(int(k.split('@')[1], 16), k) for k, x in self.rows_of('e110.p%d@' % pi)]
                for off, id_, e in self.inplace(p, items, 'e110'):
                    self.E(id_, f'e110: English {len(e)} > JP {len(self.rows[id_]["b"])}')
                return bytes(p)
            return fn
        parts = sorted({int(k.split('.p')[1].split('@')[0]) for k in self.rows if k.startswith('e110.p')})
        self.edit_parts(110, {pi: fn_for(pi) for pi in parts})

    # ---------------------------------------------------------------- cards (DAT 003 even parts)
    def do_cards(self):
        parts = list(split3(self.decoded(3))[0])
        for k in range(361):
            raw = parts[2 * k]; packed = raw[:1] == b'\x08'
            q = lh5.decompress(raw) if packed else raw
            new = self.rebuild_card(q, k)
            if new != q: parts[2 * k] = lh5.compress(new) if packed else new
        set_parts(self.b.dat, 3, parts)

    def rebuild_card(self, q, k):
        h = [struct.unpack_from('<H', q, 2 * i)[0] for i in range(21)]
        creature = h[13] != 0; img_field = 12 if creature else 11; img = h[img_field]
        ne = q.index(0, 0x2A); name = q[0x2A:ne]; ae = q.index(0, h[0]); abil = q[h[0]:ae]
        ee = q.index(0, ae + 1); dev = q[ae + 1:ee]; de = q.index(0, ee + 1); desc = q[ee + 1:de]
        new = {}
        for fld, v in (('name', name), ('ability', abil), ('desc', desc)):
            id_ = 'card%03d.%s' % (k, fld)
            if id_ in self.rows and self.rows[id_]['b'] == v:
                e = self.english(id_)
                if e is not None: new[fld] = e
        if not new: return q
        live = [f for f in (16, 18, 20) if h[f]]
        t0 = min(h[f] for f in live) if live else h[0]
        if not (ne + 1 <= t0 <= h[0] and not any(q[ne + 1:t0])): self.E('card%03d' % k, f'unexpected layout t0={t0} h0={h[0]}'); return q
        body = bytearray(q[:0x2A]) + new.get('name', name) + b'\0'
        while len(body) % 4: body.append(0)
        pd = len(body) - t0
        body += q[t0:h[0]]
        h0 = len(body); body += new.get('ability', abil) + b'\0'
        body += (b'' if 'name' in new else dev) + b'\0'   # the developers' English name would repeat the new name
        body += new.get('desc', desc) + b'\0'
        while len(body) % 4: body.append(0)
        if len(body) < img: body += bytes(img - len(body))
        delta = len(body) - img
        out = bytearray(body) + q[img:]
        for f in live: struct.pack_into('<H', out, 2 * f, h[f] + pd)
        struct.pack_into('<H', out, 0, h0)
        for f in ((11, 12, 13) if creature else (11,)): struct.pack_into('<H', out, 2 * f, h[f] + delta)
        nh = [struct.unpack_from('<H', out, 2 * i)[0] for i in range(21)]
        for f in live:
            if out[nh[f]:nh[0]] != q[h[f]:h[0]]: self.E('card%03d' % k, 'param pointer check failed')
        if out[nh[img_field]:] != q[img:]: self.E('card%03d' % k, 'image data check failed')
        return bytes(out)

    def run(self):
        self.do_exe()
        self.do_overlay(0, 'e000'); self.do_overlay(1, 'e001')
        self.do_table(95, 'e095'); self.do_table(276, 'e276')
        self.do_scripts()
        self.do_e090(); self.do_e110(); self.do_cards()


def apply(b, pc):
    ins = Insert(b, pc); ins.run()
    b.log += ins.log
    if ins.errs:
        b.log += ['ERROR ' + e for e in ins.errs]
        raise SystemExit('BUILD FAILED: %d insertion errors:\n' % len(ins.errs) + '\n'.join(ins.errs[:60]))

"""Translation table: one row per Japanese string of the PSX game, with its English.

Strings are collected from the EXE, the overlays (DAT 000/001), string tables (095, 276), the help and
script streams (096, 071-089), resident UI parts (090), map info (110) and the card records (003). Each is
matched against the PC CSVs:
  exact   same Japanese (or same after removing control codes) -> PC English with PSX control codes
  other   data/new.tsv, keyed by text_key of the Japanese: our English (may be a recipe), '@pc' (English of
          the closest PC row) or '@adapt <recipe>' (like '@pc' for an edited PC text): both get PSX control codes
Row ids name the location: 'EXE@<RAM address>', 'e000@<offset>', 'e071.s@<offset>', 'card012.desc', ...
"""
import collections, difflib, os, re, struct
from common import lh5
from common.cardnames import full_name
from common.pctext import text_key
from common.script import load as script_load
from common.subarchive import split3_checked
from common.textcodes import CC, decode, encode, is_sjis_lead, sanitize
from . import mipsref

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')


def esc(s): return s.replace('\t', '\\t').replace('\n', '\\n')
def unesc(s): return s.replace('\\t', '\t').replace('\\n', '\n')


def plain(t):
    """text without control codes, escapes, format specs and blanks (for matching)"""
    t = re.sub(r'\\x[0-9a-fA-F]{2}', '', t)
    t = re.sub('[\u2460-\u2473\u2162]', '', t)
    t = re.sub('%[-0-9]*z?[dsxc]', '%', t)
    return re.sub('[\\x00-\\x20\u3000]', '', t)


# PC icon markup '④\x04\x81④\x01' (element/race icons) is one half-width glyph byte (+0x20) on the PSX
_ICON = re.compile(r'④\\x04((?:\\x[89a-fA-F][0-9a-fA-F])+)④\\x01')


def iconize(s):
    def f(m):
        out = ''
        for h in re.findall(r'\\x([0-9a-fA-F]{2})', m.group(1)):
            v = int(h, 16) + 0x20
            out += bytes([v]).decode('cp932') if 0xA1 <= v <= 0xDF else '\\x%02x' % v
        return out
    return _ICON.sub(f, s)


def pc_rows(pc):
    rows = []
    for name in pc.names():
        if '_jp_xbox' in name: continue
        for r in pc.raw_records(name[:-4]):
            if len(r) >= 5 and re.fullmatch('[0-9A-Fa-f]+', r[1]) and r[3].strip():
                jp, en = iconize(r[3].replace('\r', '')), iconize(r[4].replace('\r', ''))
                try: jb = encode(jp, jis_compat=True)
                except (UnicodeEncodeError, ValueError): continue
                rows.append({'file': name[:3], 'jp': jp, 'en': en, 'jb': jb})
    return rows


# ---------------------------------------------------------------- string inventory

def _kana_kanji(t):
    """(Japanese characters, other visible characters), ignoring codes and escapes"""
    t = re.sub(r'\\x[0-9a-f]{2}', '', t); t = re.sub('%[-0-9]*z?[dscx]', '', t)
    jp = tot = 0
    for c in t:
        o = ord(c)
        if o < 0x20 or c in "0123456789-+/:.,%()[]' !*": continue
        tot += 1
        if (o > 0x2FFF and not 0xFF61 <= o <= 0xFF9F) or 0x2190 <= o <= 0x25FF or c in '\u3001\u3002\u30fb\u300c\u300d\u30fc':
            jp += 1
    return jp, tot


def _text_ok(b, known_kanji):
    """strict filter for string pools next to code: real Japanese with known kanji only"""
    if len(b) < 2: return False
    t = decode(b)
    for c in t:
        if 0x4E00 <= ord(c) <= 0x9FFF and c not in known_kanji: return False
        if 0xE000 <= ord(c) <= 0xF8FF or c == '\ufffd': return False
    jp, tot = _kana_kanji(t)
    ctrl = len(re.findall('[\u2460-\u246e\u2472\u2162]|\\\\x', t))
    if jp >= 3 and jp >= 0.6 * tot and ctrl <= max(1, len(b) // 5): return True
    return jp == 2 and tot == 2 and ctrl == 0


_CC_CLASS = '[' + ''.join(CC) + ']'


def _real_jp(t):
    return sum(1 for c in t if 0x3040 <= ord(c) <= 0x30FF or 0x4E00 <= ord(c) <= 0x9FFF or 0xFF10 <= ord(c) <= 0xFF5A)


def _clean(b):
    """plausible text: strict cp932, known control codes only, few icons, controls not dominating"""
    t = decode(b)
    if re.search('[\ue000-\uf8ff\ufffd]', t): return False
    ctl = len(re.findall(_CC_CLASS, t))
    if '\\x' in re.sub(_CC_CLASS + r'(?:\\x[0-9a-f]{2})+', '', t): return False
    if sum(1 for c in t if 0xFF61 <= ord(c) <= 0xFF9F) > 2: return False
    return ctl <= max(1, _real_jp(t))


def _segments(b, start=0):
    p = start
    for s in b[start:].split(b'\x00'):
        yield p, s; p += len(s) + 1


def card_records(dat):
    """DAT 003, even parts: 21 LE u16 header (0x2A bytes), name at 0x2A, ability at h[0], then the developers'
    English name and the description. -> [(card, header, name, ability, description)]"""
    parts = split3_checked(dat.orig[3]); out = []
    for k in range(0, len(parts), 2):
        p = parts[k]; q = lh5.decompress(p) if p[:1] == b'\x08' else p
        h = [struct.unpack_from('<H', q, i)[0] for i in range(0, 0x2A, 2)]

        def cs(o): return q[o:q.index(0, o)]
        name = cs(0x2A); abil = cs(h[0]); dev = cs(h[0] + len(abil) + 1); desc = cs(h[0] + len(abil) + 1 + len(dev) + 1)
        out.append((k // 2, h, name, abil, desc))
    return out


def _decoded(dat, e):
    b = dat.orig[e]
    return lh5.decompress(b) if b[:1] == b'\x08' else b


def _parts(dat, e):
    out = []
    for p in split3_checked(_decoded(dat, e)) or []:
        if p[:1] == b'\x08':
            try: p = lh5.decompress(p)
            except Exception: pass   # not lh5 after all
        out.append(p)
    return out


def inventory(exe, dat, known_kanji):
    """-> [dict(id, src, b)] of every Japanese string"""
    R = []
    def add(i, src, b): R.append({'id': i, 'src': src, 'b': b})
    body = exe[0x800:]                    # RAM address = 0x80010000 + offset in the EXE body
    for o, s in _segments(body):
        if 0x36200 <= o < 0x37600 or 0x4D600 <= o < 0x4E000:
            k = 0
            while k < len(s) - 2 and s[k] in (2, 3, 4, 5, 6, 7): k += 1   # binary record fields glued to a name
            if _text_ok(s[k:], known_kanji): add('EXE@%08x' % (0x80010000 + o + k), 'exe', s[k:])
    for e, nm in ((0, 'e000'), (1, 'e001')):
        buf = _decoded(dat, e); cand = [(o, s) for o, s in _segments(buf) if len(s) >= 1]
        ext = []
        for o, s in cand:
            if len(s) > 2 and _real_jp(decode(s)) >= 1 and (not _clean(s) or len(s) > 12 and b'\x80' in s[:12]):
                # binary junk can precede a string without a NUL: every suffix is a candidate (kept when referenced)
                for p in range(1, min(len(s) - 1, 300)):
                    t = s[p:]
                    if len(t) >= 2 and _real_jp(decode(t)) >= 1 and _clean(t): ext.append((o + p, t))
        ext_set = {o for o, _ in ext}; cand += ext
        refd = mipsref.find(buf, 0x80080000, {0x80080000 + o for o, s in cand if _real_jp(decode(s)) >= 1 and _clean(s)})
        for o, s in cand:
            if (_text_ok(s, known_kanji) and o not in ext_set) or \
               (0x80080000 + o in refd and _real_jp(decode(s)) >= 1 and _clean(s) and len(s) < 400):
                add('%s@%x' % (nm, o), nm, s)
        # a referenced string inside an unreferenced junk-prefixed segment replaces that segment
        here = [r for r in R if r['src'] == nm]; starts = sorted(int(r['id'].split('@')[1], 16) for r in here)
        drop = set()
        for r in here:
            o = int(r['id'].split('@')[1], 16)
            if any(o < q < o + len(r['b']) and (0x80080000 + q) in refd and (0x80080000 + o) not in refd for q in starts):
                drop.add(r['id'])
        R[:] = [r for r in R if r['id'] not in drop]
    # e095: u16 BE string table (segments between table offsets; a NUL can be a speaker parameter)
    b = _decoded(dat, 95); tl = struct.unpack('>H', b[:2])[0]
    cuts = sorted({struct.unpack('>H', b[i:i + 2])[0] for i in range(0, tl, 2)} | {tl, len(b)})
    for x, y in zip(cuts, cuts[1:]):
        s = b[x:y]; t = s.rstrip(b'\x00'); extra = len(s) - len(t)
        for back in range(3):   # a trailing 0x18 takes two parameter bytes, which may be NULs
            if len(t) > back and t[len(t) - 1 - back] == 0x18 and extra - (2 - back) >= 1: t += b'\x00' * (2 - back); break
        if x >= tl and _kana_kanji(decode(t))[0] >= 1: add('e095@%x' % x, 'e095', t)
    b = _decoded(dat, 276); tl = struct.unpack('>H', b[:2])[0]
    for o, s in _segments(b, tl):
        if _kana_kanji(decode(s))[0] >= 1: add('e276@%x' % o, 'e276', s)
    # e096 help: script stream with commands between the pages (command threshold 0xEF)
    for i in script_load(_decoded(dat, 96), 0xEF)[2]:
        if i['k'] == 'text' and _kana_kanji(decode(i['txt']))[0] >= 1: add('e096.s@%x' % i['at'], 'e096', i['txt'])
    # script streams: battle quotes (e071-e080), tutorial (e081-e088), chapter script (e089)
    for e in range(71, 90):
        for i in script_load(split3_checked(_decoded(dat, e))[2])[2]:
            if i['k'] == 'text' and _kana_kanji(decode(i['txt']))[0] >= 1:
                add('e%03d.s@%x' % (e, i['at']), 'script', i['txt'])
    # e090: part 5 = card name list, part 14 = spell descriptions
    for pi, nm in ((5, 'e090.cardnames'), (14, 'e090.spells')):
        for o, s in _segments(_parts(dat, 90)[pi]):
            if _text_ok(s, known_kanji) or (_kana_kanji(decode(s))[0] >= 1 and pi == 14 and len(s) > 8):
                add('e090.p%d@%x' % (pi, o), nm, s)
    # e110: map info parts
    for pi, p in enumerate(_parts(dat, 110)):
        if len(p) <= 256:
            for o, s in _segments(p):
                if _text_ok(s, known_kanji): add('e110.p%d@%x' % (pi, o), 'e110', s)
    for i, h, n, a, ds in card_records(dat):
        for k, v in (('name', n), ('ability', a), ('desc', ds)):
            if v.strip(b'\n\0'): add('card%03d.%s' % (i, k), 'card.' + k, v)
    return R


# ---------------------------------------------------------------- matching

# preferred PC files per source when several PC rows have the same Japanese
PREFERRED = {'exe': '001 002', 'e000': '002', 'e001': '001', 'e095': '070', 'e096': '071', 'e110': '082',
             'e090.spells': '069', 'e090.cardnames': '003', 'card.name': '003', 'card.ability': '003', 'card.desc': '003',
             'script': '052 053 054 055 056 057 058 059 060 061 062 068'}


def match(R, rows):
    """sets x['exact'] and x['pc_en'] (English of the exact or closest PC row)"""
    by_bytes = collections.defaultdict(list); by_plain = collections.defaultdict(list)
    for r in rows:
        by_bytes[r['jb'].strip(b'\n')].append(r); by_plain[plain(decode(r['jb']))].append(r)
    keys = sorted(by_plain)
    for x in R:
        x['jp'] = decode(x['b'])
        pref = PREFERRED.get(x['src'], '').split()

        def pick(lst): return ([r for r in lst if r['file'] in pref] or lst)[0]
        x['pc_en'] = ''; x['exact'] = False
        key = x['b'].strip(b'\n')
        if key in by_bytes:
            x['exact'] = True; x['pc_en'] = pick(by_bytes[key])['en']; continue
        pl = plain(x['jp'])
        if pl in by_plain:
            x['exact'] = True; x['pc_en'] = pick(by_plain[pl])['en']; continue
        best = (0, None); sm = difflib.SequenceMatcher(autojunk=False); sm.set_seq2(pl)
        for k in keys:
            n = len(k)
            if abs(n - len(pl)) > max(len(pl), n) * 0.4 or n == 0: continue
            sm.set_seq1(k)
            if sm.real_quick_ratio() < 0.6 or sm.quick_ratio() < 0.6: continue
            q = sm.ratio()
            if q > best[0]: best = (q, k)
        if best[1] is not None and best[0] >= 0.6:
            x['pc_en'] = pick(by_plain[best[1]])['en']


_PARAMS = {0x0F: 1, 0x11: 1, 0x13: 1, 0x0E: 1, 0x18: 2, 0x08: 1}


def _ctl_tokens(b):
    out = []; i = 0
    while i < len(b):
        c = b[i]
        if is_sjis_lead(c): i += 2; continue
        if c in _PARAMS:
            n = _PARAMS[c] + (1 if c == 0x0E and i + 1 < len(b) and b[i + 1] == 4 else 0)
            out.append((i, c, n)); i += 1 + n; continue
        i += 1
    return out


def _fix_params(j, e):
    """PC text carries its own parameter bytes (speaker ids...): use the PSX ones when the code sequence matches"""
    tj, te = _ctl_tokens(j), _ctl_tokens(e)
    if [c for _, c, _ in tj] != [c for _, c, _ in te] or any(a[2] != b[2] for a, b in zip(tj, te)): return e
    if any(0x20 <= e[ie + 1 + k] < 0x7F and e[ie + 1 + k] != j[ij + 1 + k]
           for (ij, c, n), (ie, _, _) in zip(tj, te) for k in range(n)): return e   # parameter lost (it is text)
    e = bytearray(e)
    for (ij, c, n), (ie, _, _) in zip(tj, te): e[ie + 1:ie + 1 + n] = j[ij + 1:ij + 1 + n]
    return bytes(e)


def _adapt(x, pc_en):
    """PC English with the PSX control codes"""
    try: return decode(_fix_params(x['b'], sanitize(x['b'], encode(pc_en, True, True))))
    except (UnicodeEncodeError, ValueError, IndexError): return pc_en


def load_tsv(name, pc):
    """data/<name>.tsv: key <TAB> English [<TAB> notes...]. English: \\n newline, \\t tab, \\uXXXX a full-width
    or half-width glyph character, recipes resolved (common/pctext.py)."""
    out = {}
    for line in open(os.path.join(DATA, name), encoding='utf-8'):
        line = line.rstrip('\n')
        if not line or line.startswith('#'): continue
        f = line.split('\t')
        en = re.sub(r'\\u([0-9a-f]{4})', lambda m: chr(int(m.group(1), 16)), f[1] if len(f) > 1 else '')
        if en.startswith('@adapt '): en = '@adapt ' + pc.resolve(unesc(en[7:]))
        elif en != '@pc': en = pc.resolve(unesc(en))
        out[f[0]] = en
    return out


def make(exe, dat, pc):
    """-> {id: row} with row['b'] (Japanese bytes), row['src'] and row['en'] (symbol notation, '' = keep Japanese)"""
    rows = pc_rows(pc)
    kanji = set(c for r in rows for c in r['jp'] if 0x4E00 <= ord(c) <= 0x9FFF)
    for e in (95, 96, 276):
        kanji.update(c for c in _decoded(dat, e).decode('cp932', 'replace') if 0x4E00 <= ord(c) <= 0x9FFF)
    for _, h, n, ab, ds in card_records(dat):
        kanji.update(c for c in (n + ab + ds).decode('cp932', 'replace') if 0x4E00 <= ord(c) <= 0x9FFF)
    R = inventory(exe, dat, kanji); match(R, rows)
    new = load_tsv('new.tsv', pc)
    for x in R:
        assert encode(x['jp'], jis_compat=True) == x['b'], x['id']   # notation round-trips
        en = new.get(text_key(x['jp']), '')
        if x['exact']:
            x['en'] = _adapt(x, x['pc_en'])
        elif en == '@pc':
            x['en'] = _adapt(x, x['pc_en'])
        elif en.startswith('@adapt '):
            x['en'] = _adapt(x, en[7:])
        else:
            x['en'] = en
        if x['src'] in ('card.name', 'e090.cardnames'): x['en'] = full_name(x['en'])
    return {x['id']: x for x in R}

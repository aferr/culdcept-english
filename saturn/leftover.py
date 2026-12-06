"""Overlay strings that are referenced by pointers but have no CSV row: when the same Japanese text is
translated in another CSV row, synthesize a row for it."""
import re, struct
from common.pctext import text_key
from .text import enc
from .fixes import WEEKDAYS

_dictionary = None


def _japanese(b):
    try: s = b.decode('cp932')
    except UnicodeDecodeError: return None
    return s if re.search('[\u3040-\u30ff\u4e00-\u9fff]', s) else None


def _uncovered(d, base, covered):
    """(offset, bytes) of pointer-referenced Japanese strings not in `covered`"""
    ptrs = set()
    for i in range(0, len(d) - 3, 2):
        v = struct.unpack('>I', d[i:i + 4])[0]
        if base <= v < base + len(d): ptrs.add(v - base)
    out = []
    for o in sorted(ptrs):
        if o in covered: continue
        e = d.find(b'\0', o)
        if e < 0 or e - o > 400 or e == o: continue
        if _japanese(d[o:e]) and e - o >= 2: out.append((o, d[o:e]))
    return out


def _dict(pc):
    """Japanese bytes (trimmed) -> English, from every English CSV"""
    global _dictionary
    if _dictionary is None:
        _dictionary = {}
        for name in pc.names():
            if '_jp' in name: continue
            for r in pc.rows(name[:-4]):
                if r[4].strip():
                    try: _dictionary.setdefault(enc(r[3]).strip(b'\n \t\x0c'), r[4].strip('\n \t③'))
                    except ValueError: pass   # not encodable
    return _dictionary


def extra_rows(d, base, rows, pc, ovl):
    D = _dict(pc); covered = set(int(r[1], 16) for r in rows); out = []
    for o, b in _uncovered(d, base, covered):
        core = b.strip(b'\n \t\x0c')
        if not core or o % 4: continue          # unaligned hits are data
        if ovl == 2 and o >= 0x3A000: continue  # overlay 2 data area: names inside structs
        try: en = WEEKDAYS.get(text_key(core.decode('cp932')))
        except UnicodeDecodeError: en = None
        if en is None: en = D.get(core)
        if en is None: continue
        i = b.index(core); pre = b[:i]; suf = b[i + len(core):]

        def lit(x): return ''.join('\\x%02X' % c if c < 0x20 and c != 10 else chr(c) for c in x)
        out.append(['FFFFFFFF', '%08X' % o, '0', lit(pre) + core.decode('cp932') + lit(suf), lit(pre) + en + lit(suf)])
    return out

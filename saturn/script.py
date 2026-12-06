"""Translate script streams (DT0 052-062 and 068 part 2: battle and story text; 071: in-game help).

A CSV row is matched to the text run that contains its Japanese bytes (nearest to the row's offset); the
English replaces those bytes and the stream is re-assembled (common/script.py).
"""
import re
from common import script
from common.textcodes import sanitize
from .text import enc, enc_pair, pad_line_ends


def _occurrences(p, j):
    out = []; q = p.find(j)
    while q >= 0: out.append(q); q = p.find(j, q + 1)
    return out


def _strip_param_bytes(x):
    return x[re.match(r'(?:\\x[0-9A-Fa-f]{2})*', x).end():]


def _pieces(r, inrun, o, log, name):
    """A help row whose text spans script commands (⑲). The PC rows carry the PC's own command bytes, so never
    copy them: split both sides at ⑲, drop the command bytes, translate each Japanese piece in place and keep
    the Saturn commands. When the English has fewer pieces its last piece takes the rest, except that a single
    trailing Japanese page gets the English last page."""
    J = r[3].split('⑲'); E = r[4].split('⑲')
    J = J[:1] + [_strip_param_bytes(x) for x in J[1:]]; E = E[:1] + [_strip_param_bytes(x) for x in E[1:]]
    rest = [k for k in range(len(E), len(J)) if J[k].strip()]
    if len(rest) == 1 and '⑨' in E[-1]:
        a, b = E[-1].rsplit('⑨', 1); E = E[:-1] + [a] + [''] * (rest[0] - len(E)) + [b]
    out = []; last = o
    for k, jp in enumerate(J):
        if not jp: continue
        en = (E[k] if k < len(E) else '').lstrip(' ') if k else E[0]   # ' ' = leftover byte of a PC command
        jb = enc(jp); occ = inrun(jb)
        if not occ and len(jp) > 1:   # leading byte was the command's last parameter byte
            jp = jp[1:]; jb = enc(jp); occ = inrun(jb)
        if not occ: log(f'{name}: piece unmatched at row {r[1]}'); continue
        q = min(occ, key=lambda x: (x < last, abs(x - last))); last = q + len(jb)
        e = pad_line_ends(enc_pair(jp, en)) if en.strip() else b''
        out.append((q, jb, e))
    return out


def translate(p, rows, log=print, name=''):
    start, tab, ins = script.load(p)
    texts = [i for i in ins if i['k'] == 'text']
    done = 0; miss = 0; used = set(); reps = {}

    def inrun(jj):
        return [q for q in _occurrences(p, jj)
                if any(t['at'] <= q and q + len(jj) <= t['at'] + len(t['txt']) for t in texts)]
    for r in rows:
        if not r[4].strip(): continue
        j = enc(r[3]); o = int(r[1], 16); pre = b''
        if name == 'e071' and '⑲' in r[3] and not inrun(j):
            for q, jj, e in _pieces(r, inrun, o, log, name):
                if q not in used: used.add(q); reps[q] = (jj, e)
            continue
        if not inrun(j) and '⑪' in r[3] and not r[3].startswith('⑪'):   # row starts before a speaker code: text part only
            j = enc(r[3][r[3].index('⑪'):]); pre = j[:2]
        occ = inrun(j)
        if not occ: miss += 1; log(f'{name}: unmatched row {r[1]}'); continue
        q = min(occ, key=lambda x: abs(x - o - 3))
        if q in used: continue
        e = pre + pad_line_ends(sanitize(j[2:], enc(r[4], True))) if pre else pad_line_ends(enc_pair(r[3], r[4]))
        used.add(q); reps[q] = (j, e)
    for t in texts:
        b = bytearray(t['txt'])
        for q in sorted((q for q in reps if t['at'] <= q < t['at'] + len(t['txt'])), reverse=True):
            j, e = reps[q]; k = q - t['at']
            assert b[k:k + len(j)] == j
            b[k:k + len(j)] = e; done += 1
        t['txt'] = bytes(b)
    out = script.assemble(start, tab, ins, len(p))
    script.verify(p, out)
    log(f'{name}: {done} texts, {miss} unmatched, {len(p)} -> {len(out)}')
    return out

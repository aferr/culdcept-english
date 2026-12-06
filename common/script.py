"""Story/battle script streams (same format on both consoles, big-endian).

Layout: [u16 table; entry 0 = start of the byte stream][byte stream]. Table entries >= start are stream
offsets, smaller ones are values. Stream tokens:
  10 OP A ..   command. OP >= threshold (0xF0; 0xEF in the PSX help stream): pad to 4, u32 value, s16 R.
               Otherwise pad to 2, s16 R. Branch target = address of R + R.
  04           goto: pad to 2, s16 R (the random turn hints)
  00           end / wait
  other        text: Shift-JIS pairs; 0F/11/13 take one parameter byte; 0A newline.
Maximal text runs are the translatable units. After translation the stream is re-assembled with every
branch and table offset moved, then checked against the original (same tokens, same targets).
"""
import struct
from .textcodes import is_sjis_lead

PARAM1 = {0x0F, 0x11, 0x13}   # one parameter byte. Not 0x0D: a '12 0D' text run can sit right before a command.


class ScriptError(Exception): pass


def parse(p, threshold=0xF0):
    """-> (start, table, tokens); token = dict(k=text|nop|jmp|cmd, at=offset, ...)"""
    start = struct.unpack('>H', p[:2])[0]
    tab = [struct.unpack('>H', p[i:i + 2])[0] for i in range(0, start, 2)]
    pc = start; ins = []
    while pc < len(p):
        c = p[pc]
        if c == 0x00:
            ins.append({'k': 'nop', 'at': pc}); pc += 1
        elif c == 0x04:
            q = (pc + 2) & ~1
            if any(p[pc + 1:q]): raise ScriptError('goto padding at %x' % pc)
            r = struct.unpack('>h', p[q:q + 2])[0]
            ins.append({'k': 'jmp', 'at': pc, 'tgt': q + r}); pc = q + 2
        elif c == 0x10:
            op = p[pc + 1]
            if op >= threshold:
                q = (pc + 6) & ~3; v = struct.unpack('>I', p[q:q + 4])[0]; rp = q + 4
            else:
                q = (pc + 4) & ~1; v = None; rp = q
            if any(p[pc + 3:q]): raise ScriptError('command padding at %x' % pc)
            r = struct.unpack('>h', p[rp:rp + 2])[0]
            ins.append({'k': 'cmd', 'at': pc, 'op': op, 'a': p[pc + 2], 'v': v, 'tgt': rp + r}); pc = rp + 2
        else:
            e = pc
            while e < len(p) and p[e] not in (0, 0x10, 0x04):
                e += 2 if (is_sjis_lead(p[e]) or p[e] in PARAM1) else 1
            ins.append({'k': 'text', 'at': pc, 'txt': p[pc:e]}); pc = e
    return start, tab, ins


def _split_at(ins, points):
    """split text runs so that every branch/table target is a run boundary"""
    out = []
    for i in ins:
        if i['k'] != 'text': out.append(i); continue
        end = i['at'] + len(i['txt'])
        cuts = sorted(t for t in points if i['at'] < t < end)
        a = i['at']
        for c in cuts + [end]:
            out.append({'k': 'text', 'at': a, 'txt': i['txt'][a - i['at']:c - i['at']]}); a = c
    return out


def load(p, threshold=0xF0):
    start, tab, ins = parse(p, threshold)
    targets = {i['tgt'] for i in ins if i['k'] in ('cmd', 'jmp')} | {t for t in tab if t >= start}
    ins = _split_at(ins, targets)
    bounds = {i['at'] for i in ins} | {len(p)}
    bad = [hex(t) for t in targets if t not in bounds]
    if bad: raise ScriptError('targets inside tokens: %s' % bad)
    return start, tab, ins


def assemble(start, tab, ins, total_old=None, threshold=0xF0):
    out = bytearray(start); addr = {}; fix = []
    for i in ins:
        addr[i['at']] = len(out)
        if i['k'] == 'text': out += i['txt']
        elif i['k'] == 'nop': out += b'\0'
        elif i['k'] == 'jmp':
            out += b'\x04'; q = (len(out) + 1) & ~1; out += bytes(q - len(out))
            fix.append((len(out), i['tgt'])); out += b'\0\0'
        else:
            pc = len(out); out += bytes([0x10, i['op'], i['a']])
            if i['op'] >= threshold:
                q = (pc + 6) & ~3; out += bytes(q - len(out)); out += struct.pack('>I', i['v'])
            else:
                q = (pc + 4) & ~1; out += bytes(q - len(out))
            fix.append((len(out), i['tgt'])); out += b'\0\0'
    if total_old is not None: addr[total_old] = len(out)
    for pos, t in fix:
        d = addr[t] - pos
        if not -32768 <= d < 32768: raise ScriptError('branch out of range')
        struct.pack_into('>h', out, pos, d)
    for k, t in enumerate(tab):
        struct.pack_into('>H', out, 2 * k, addr[t] if t >= start else t)
    return bytes(out)


def _shape(p, threshold):
    """non-text tokens, with every target expressed as ('at', k) / ('after', k) relative to them"""
    start, tab, ins = load(p, threshold)
    nt = [i for i in ins if i['k'] != 'text']
    idx = {i['at']: k for k, i in enumerate(nt)}
    text = {i['at'] for i in ins if i['k'] == 'text'}

    def ref(t):
        if t in idx: return ('at', idx[t])
        if not (t in text or t == len(p)): raise ScriptError('target %x not on a token boundary' % t)
        prev = [k for k, i in enumerate(nt) if i['at'] < t]
        return ('after', prev[-1] if prev else -1)

    toks = [(i['k'], i.get('op'), i.get('a'), i.get('v'), ref(i['tgt']) if 'tgt' in i else None) for i in nt]
    return start, toks, [ref(t) if t >= start else ('val', t) for t in tab]


def verify(orig, new, threshold=0xF0):
    """new must equal orig except for text: same tokens and values, every target on the same token"""
    so, to, bo = _shape(orig, threshold); sn, tn, bn = _shape(new, threshold)
    if so != sn or bo != bn: raise ScriptError('script table differs')
    while to and to[-1][0] == 'nop' and len(to) > len(tn): to.pop()     # trailing alignment padding
    while tn and tn[-1][0] == 'nop' and len(tn) > len(to): tn.pop()
    if to != tn: raise ScriptError('script structure differs (%d vs %d tokens)' % (len(to), len(tn)))

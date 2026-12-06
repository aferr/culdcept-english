"""Text fit checks over the built text, for the input tests. Each function returns a list of problem strings.

Saturn: dialogue lines are measured in pixels (the patched font's widths) against the widest Japanese line of
the same file; pages are counted against the Japanese. Unhandled markup is flagged in every CSV.
PlayStation: runs the insertion on the user's disc (it already checks byte budgets, control codes and
printf specs) and then measures the finished lines against the box each source type is wrapped to.
"""
import re
from common import iso9660
from common.archive import Archive
from common.pctext import PCText
from common.textcodes import CC, PC_ONLY_MARKUP

SEC = 2048

# ---------------------------------------------------------------- Saturn
DIALOGUE = ['052_002_00', '053_002_00', '054_002_00', '055_002_00', '056_002_00', '057_002_00', '058_002_00',
            '059_002_00', '060_002_00', '061_002_00', '062_002_00_en_xbox', '068_002_00', '070_00', '071_00_en_xbox']
PAGE_LIMITED = ('062_002_00_en_xbox', '070_00')       # files whose English may not exceed the Japanese page height
PAGE = re.compile(r'⑨|⑮|③|⑪\\x[0-9A-Fa-f]{2}|⑪.|Ⅲ..|⑭')
CTRL = re.compile(r'⑯|⑰|⑱|[①②④⑤⑥⑧⑩⑫⑬⑲⑳⑪]\\x[0-9A-Fa-f]{2}|\\x[0-9A-Fa-f]{2}|[①②④⑤⑥⑧⑩⑫⑬⑲⑳]')
# Saturn log lines that mean text was cut or could not be placed
LOG_PROBLEMS = ('truncated', 'no room for', 'grew past', 'card group unmatched')


def _saturn_rows(pc, name, dt0):
    from saturn import fixes
    rows = pc.rows(name)
    if name.startswith('071'): rows = rows + fixes.help_rows_071(dt0[71], pc)
    for idx in range(52, 69):
        if name.startswith('%03d_' % idx): rows = fixes.script_rows(idx, rows, pc)
    return rows


def saturn_problems(cue, pc_dir, log_text=''):
    from saturn import disc, fontpatch, text
    pc = PCText(pc_dir); text.init(pc)
    iso, _ = disc.read_track1(cue)
    _, files = iso9660.root_files(lambda lba, size: bytes(iso[lba * SEC:lba * SEC + size]))
    lba, size, _ = files['CULDCEPT.BIN']
    _, widths = fontpatch.patch(iso[lba * SEC:lba * SEC + size])
    lba, size, _ = files['CULDCEPT.DT0']
    dt0 = Archive(iso[lba * SEC:lba * SEC + size], '>')
    del iso
    out = ['build.log: ' + l for l in log_text.splitlines() if any(k in l for k in LOG_PROBLEMS)]
    out += ['build.log: ' + l for l in log_text.splitlines() if re.search(r'failed [1-9]', l)]

    def px(s): return text.textwidth(CTRL.sub('', s), widths)

    def apply_buttons(s):
        for a, b in text.BUTTONS: s = s.replace(a, b)
        return s
    for name in DIALOGUE:
        if name + '.csv' not in pc.files: continue
        rows = [r for r in pc.rows(name) if r[4].strip()]
        jp_w = max((px(l) for r in rows for p in PAGE.split(r[3]) for l in p.split('\n')), default=0)
        jp_h = max((len(p.split('\n')) for r in rows for p in PAGE.split(r[3])), default=0)
        for r in _saturn_rows(pc, name, dt0):
            if not r[4].strip(): continue
            for p in PAGE.split(apply_buttons(r[4].replace('\r', ''))):
                w = max(px(l) for l in p.split('\n')); n = len(p.split('\n'))
                if w > jp_w: out.append(f'{name}@{r[1]}: line {w}px > Japanese max {jp_w}px')
                if n > jp_h and name in PAGE_LIMITED: out.append(f'{name}@{r[1]}: {n} lines > Japanese max {jp_h}')
    handled = set(CC) | set(PC_ONLY_MARKUP) | {'⑳'}
    for name in pc.names():
        if '_jp' in name: continue
        for r in pc.rows(name[:-4]):
            bad = [c for c in r[4] if '①' <= c <= '⑳' and c not in handled]
            if bad: out.append(f'{name}@{r[1]}: unhandled markup {bad}')
            e = text.enc(r[4], True)
            if any(text.enc(k) in e for k in PC_ONLY_MARKUP): out.append(f'{name}@{r[1]}: PC-only markup left')
    return out


# ---------------------------------------------------------------- PlayStation
def _boxes(e, namew):
    """finished bytes -> [[line width, ...]] per page; a page ends at 0x07 or where a speaker code follows text"""
    from psx import textfit as F
    old = F.NAMEW
    F.NAMEW = namew
    try:
        pages = []
        for chunk in e.split(b'\x07'):
            lines = [0]; seen = False
            for kind, v in F._tokens(chunk):
                if kind == 'c' and v[0] == 0x0F and seen: pages.append(lines); lines = [0]; seen = False
                if kind == 'w' and v == b'\n': lines.append(0)
                else: lines[-1] += F._w((kind, v))
                seen = seen or kind == 'x'
            pages.append(lines)
        return pages
    finally: F.NAMEW = old


def psx_problems(cue, pc_dir):
    from psx import insert as I, textfit as F
    from psx.build import Disc
    from common.textcodes import decode
    ins = I.Insert(Disc(cue), PCText(pc_dir))
    ins.run()
    out = list(ins.errs)
    for id_, x in ins.rows.items():
        e = ins.english(id_)
        if e is None: continue
        src = x['src']
        if any(k in decode(e) for k in PC_ONLY_MARKUP): out.append(f'{id_}: PC-only markup left')
        if src in I.WRAP: width, maxlines, _, *rest = I.WRAP[src]; namew = rest[0] if rest else F.NAMEW
        elif src in ('card.desc', 'card.ability'): width, maxlines, namew = 14, 0, F.NAMEW
        else: continue
        for lines in _boxes(e, namew):
            if maxlines and len(lines) > maxlines: out.append(f'{id_}: {len(lines)} lines > {maxlines}')
            if max(lines) > width: out.append(f'{id_}: line of {max(lines)} > {width}')
    return out

"""Hand-fitted English for the Saturn build.

Strings adapted from the PC text are recipes (common/pctext.py): references into the user's own CSVs plus
our edits. Japanese strings that have no CSV row are read from the user's disc by offset and checked
against a hash; the repository holds only the English.
"""
import hashlib
from common.textcodes import decode
from .text import layout, textwidth


def _hash(b): return hashlib.sha256(bytes(b)).hexdigest()[:16]


# ---- overlay strings: (CSV name, offset) -> English. Replaces the CSV row's English.
OVERRIDES = {
    ('001_08_en_xbox', 0xDC78): '③%d Cards',        # reward screen; PC 'Rew.%dpc'
    ('001_08_en_xbox', 0xDC8C): '③Won %d',          # PC 'Won %dpc'
    ('001_08_en_xbox', 0x10E94): 'System',           # same words as the memory-select buttons
    ('001_08_en_xbox', 0x10E84): 'Cart',
    ('001_08_en_xbox', 0x10E78): 'Disk 1',
    ('001_08_en_xbox', 0x10E6C): 'Disk 2',
    ('001_08_en_xbox', 0x82B4): '{001_08_en_xbox:73:0:15}\\x81\\x40',
    ('001_08_en_xbox', 0xA204): "%s's %s②%d pc",    # the default book name is 'Book': no 'Book Book'
    ('001_08_en_xbox', 0x69DC): 'Free\n②???',        # PC kept the Japanese
    ('001_08_en_xbox', 0x69F0): 'Free{001_08_en_xbox:54:6:15}',
    ('001_08_en_xbox', 0x924C): '{001_08_en_xbox:253:0:18}',
    ('001_08_en_xbox', 0x73C8): 'Need [%d]{000_08:6:16:13}{001_08_en_xbox:61:16:14}',
    ('001_08_en_xbox', 0x7DB8): '③Story\\x81\\x40\\x81\\x40',
    # level-up panel: the PC text drops the colour reset after %c, which leaves the label renderer selected
    ('002_08', 0xCCB8): '③④\\x01{002_08:71:2:16}④\\x01\nValue②%d→{002_08:71:30:12}%5d\n',
    # control codes as in the Japanese string (colour resets, no extra right-align)
    ('001_08_en_xbox', 0x109B8): '{001_08_en_xbox:184:0:22}④\\x01{001_08_en_xbox:184:22:247}',
    # Land Info panel: colons aligned with the tab stop like the Japanese
    ('002_08', 0xC82C): 'Value⑥\uff1a%4d\n',
    ('002_08', 0xC83C): 'Toll⑥\uff1a%4d\n',
    ('002_08', 0xC84C): 'Level⑥{002_08:66:5:17}',
    ('002_08', 0xC624): '④\\x01{002_08:61:0:16}④\\x02{002_08:61:16:15}④\\x01',
    ('002_08', 0x21C1C): '{002_08:264:0:16}{002_08:144:12:12}',
    ('002_08', 0x1850C): '{002_08:131:0:18}/R:SFX\nA:Play SFX\nL:Prev\nR:Next\nY:Stop\nB:Stop a{002_08:131:103:30}',
}


def _settings_rows(widths):
    """Settings screen rows laid out to the pixel columns of the option values"""
    def centre(t, x0, x1):
        return (t, x0 + max(0, (x1 - x0 - textwidth(t, widths)) // 2))
    sound = layout([('Sound', 0), centre('Stereo', 90, 130), centre('Mono', 160, 200)], widths)
    message = layout([('Message', 0), ('Fast', 64), ('\uff11', 100), ('\uff12', 120), ('\uff13', 140),
                      ('\uff14', 160), ('\uff15', 180), ('Slow', 200)], widths)
    return {('001_08_en_xbox', 0xD1D4): sound, ('001_08_en_xbox', 0xD1A4): message,
            ('002_08', 0x10280): sound, ('002_08', 0x10250): message}


# Strings without a CSV row: (offset, Japanese or None = read from the disc, English). The added 0x7F ends a
# line after a card name that ends in a narrow glyph (else the next line's first tile shows).
EXTRA = {'002_08': [(0x20DAC, None, "'{002_08:241:1:20}"), (0x145CC, '③%s\n%s', '③%s\x7F\n%s'),
                    (0xC46C, '%s\n', '%s\x7F\n')]}


def apply_overrides(name, rows, widths, pc, data):
    """rows of one overlay CSV -> rows with EXTRA added and OVERRIDES applied"""
    table = {k: pc.resolve(v) for k, v in OVERRIDES.items()}
    table.update(_settings_rows(widths))
    rows = list(rows)
    for off, jp, en in EXTRA.get(name, []):
        if jp is None: jp = decode(data[off:data.index(0, off)])
        rows.append(['FFFFFFFF', '%08X' % off, '0', jp, pc.resolve(en)])
    return [r[:4] + [table[(name, int(r[1], 16))]] + r[5:] if (name, int(r[1], 16)) in table else r for r in rows]


# ---- overlay 2 struct fields (names inside records, never moved): offset -> (length, hash, English)
OVL2_NAMES = {0x3C458: (6, '7f4855ed98c3fccc', 'Zeneth'), 0x3C574: (12, '6db1ec984c965842', 'Sebas'),
              0x3C690: (8, '04eaa7b6259d7ff1', 'KouTetsu'), 0x3C7AC: (10, 'bff86ddb408bdce9', 'Weyden')}


def patch_ovl2_names(d):
    d = bytearray(d)
    for off, (n, h, en) in OVL2_NAMES.items():
        if _hash(d[off:off + n]) != h: raise SystemExit('overlay 2: unexpected data at 0x%X' % off)
        d[off:off + n] = en.encode('ascii') + bytes(n - len(en))
    return bytes(d)


# ---- CULDCEPT.BIN device names used in '%s is not ready' messages: offset -> (length incl. NUL, hash, English)
BIN_NAMES = {0x5B5C: (10, '5c50e02139aaba32', 'Disc 2'), 0x5B68: (10, '7dd60bdb457fbad6', 'Disc 1'),
             0x5B74: (16, 'f8b1ca26ebcb5202', 'Cartridge RAM'), 0x5B84: (8, '3adc3a1418ea4623', 'Sys RAM')}


def patch_bin_names(b):
    for off, (n, h, en) in BIN_NAMES.items():
        if _hash(b[off:off + n]) != h: raise SystemExit('CULDCEPT.BIN: unexpected data at 0x%X' % off)
        b[off:off + n] = en.encode('ascii') + bytes(n - len(en))


# ---- weekday names (save dates), keyed by text_key of the Japanese
WEEKDAYS = {
    'h:85217f7aff7784143843': 'Sun', 'h:1625179badc027f0d0a2': 'Mon', 'h:d4cfe8c82c9c3045cd06': 'Tue',
    'h:327b54d04f71f2126114': 'Wed', 'h:9213ab05890bafa22324': 'Thu', 'h:3c1e31a193cda379e8e8': 'Fri',
    'h:7c18dba3144b6dcd05de': 'Sat',
}

# ---- scripts
# 062 random turn hints: the box shows two lines; a third wraps over the first
HINTS_062 = {
    0xDA9: '{062_002_00_en_xbox:42:0:16}one Element\nboost{062_002_00_en_xbox:42:38:13} and Toll!⑮⑯',
    0xDF1: '{062_002_00_en_xbox:30:8:17}raise{062_002_00_en_xbox:21:110:25}⑮⑯',
    0xE39: 'Fighting{062_002_00_en_xbox:31:26:12} own Land\ngives Support (ST+10).⑮⑯',
    0xE91: "'L{062_002_00_en_xbox:32:11:20}\n'R{062_002_00_en_xbox:32:39:20}⑮⑯",
    0xEDC: "After{071_00_en_xbox:19:67:25}your Book starts over.⑨So don'{062_002_00_en_xbox:33:99:17}"
           "about{062_002_00_en_xbox:33:120:12}Cards.⑮⑯",
}
# 062 tutorial: last page of a row, ending in ⑮ (box stays open). Two lines, a third breaks later boxes.
LASTPAGE_062 = {
    0x6D8: 'P{062_002_00_en_xbox:14:350:18} to\nenter{062_002_00_en_xbox:48:111:14}Mode.⑮\\x00',
    0x98A: 'U{062_002_00_en_xbox:21:30:28}Lands you {062_002_00_en_xbox:17:92:22}',
    0xC46: 'P{062_002_00_en_xbox:14:350:18}{062_002_00_en_xbox:23:324:34}',
    0xF60: "'R{062_002_00_en_xbox:38:73:19}, to\n{062_002_00_en_xbox:38:102:19} time.⑮③",
    0x102F: 'If{062_002_00_en_xbox:21:142:24} an\nElement,{062_002_00_en_xbox:12:193:13}rises.⑮⑧',
    0x1392: 'To avoi{062_002_00_en_xbox:40:43:11}{062_002_00_en_xbox:48:104:11}{003_001-361:61:14:10}on {062_002_00_en_xbox:48:128:20}',
}
# 055: the PC row merges two Japanese pages
ROW_055 = {0x378: '{055_002_00:13:0:17}⑨{055_002_00:13:18:24}'}


def script_rows(idx, rows, pc):
    """rows of script entry idx with the fitted English applied"""
    out = []
    for r in rows:
        o = int(r[1], 16)
        if idx == 55 and o in ROW_055:
            r = r[:4] + [pc.resolve(ROW_055[o])] + r[5:]
        if idx == 62 and o in HINTS_062:
            r = r[:4] + [pc.resolve(HINTS_062[o])] + r[5:]
        if idx == 62 and o in LASTPAGE_062:
            pages = r[4].split('⑨'); pages[-1] = pc.resolve(LASTPAGE_062[o])
            r = r[:4] + ['⑨'.join(pages)] + r[5:]
        out.append(r)
    return out

# 071 help pages without a PC row: (row id, stream offset, length, hash, English)
HELP_071 = [
    ('00001053', 0x1053, 55, '02871a9ced190e56', '{071_00_en_xbox:17:121:55}'),
    ('00000E70', 0xE70, 113, '11b8ba6dc33da404', '{071_00_en_xbox:49:0:104}'),
    # general help (game goal and controls); the PC version left it Japanese
    ('00000036', 0x36, 515, '6e7157b46aa6b129',
     '◆Goal of the Game\nReach the Target{062_002_00_en_xbox:6:126:18}\nand be firs{058_002_00:32:8:14}Castle.'
     '⑨◆Gaining{002_08:313:7:13}1. Pass all Forts and{060_002_00:32:27:14}\nCastle for bonu{062_002_00_en_xbox:21:252:15}'
     '◆Gaining{002_08:313:7:13}\n2. Owning more Lands raises Land{062_002_00_en_xbox:18:47:13}{062_002_00_en_xbox:6:129:17}'
     '◆Gaining{002_08:313:7:13}\n3. Enemies stopping on your Land\npay{062_002_00_en_xbox:0:234:17}⑨◆Basic Controls'
     '{071_00_en_xbox:25:263:15}{071_00_en_xbox:4:145:12}{071_00_en_xbox:6:98:15}witch Mode⑨A/C '
     '{071_00_en_xbox:39:303:12}onfirm{071_00_en_xbox:6:219:22}\nX{071_00_en_xbox:6:221:14}Toll/HP/ST View'
     '⑨L{071_00_en_xbox:6:221:14}Help\nR{071_00_en_xbox:6:221:14}Info'),
]


def help_rows_071(stream, pc):
    """CSV-style rows for HELP_071; the Japanese comes from the user's stream"""
    rows = []
    for row_id, off, n, h, en in HELP_071:
        jb = stream[off:off + n]
        if _hash(jb) != h: raise SystemExit('entry 071: unexpected data at 0x%X' % off)
        rows.append(['FFFFFFFF', row_id, '0', decode(jb), pc.resolve(en)])
    return rows

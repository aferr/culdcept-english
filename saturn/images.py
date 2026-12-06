"""Saturn image text: menu buttons redrawn at build time, other art applied as XOR deltas.

DT0 entry 69 is the resident UI-graphics archive (sub-archive of 261 parts, loaded at a fixed address in
LWRAM 0x00200000, so it must keep its size and part offsets). Its boxed menu buttons are lh5 parts holding
[16-colour RGB555 LUT, 32 bytes] + N x [48x60 4bpp sprite]:

    part 10  main menu         part 11  data menu       part 12  book menu
    part 13  player count      part 14  memory select   part 30  board commands (48x64)
    part 9   card types (7 LUTs, 224 bytes, then 12 sprites)

Labels are 1-pixel dark core strokes with a 1-pixel light outline over a marble backdrop. The English
labels are drawn with the pixel fonts below; the backdrop under the old label is rebuilt from the other
buttons of the set (majority vote per pixel).

Delta art (assets/deltas):
    dt069_084, dt069_086   entry 69 parts 84/86, 144x50 RGB555 result plates
    dt072 .. dt081         part 5 of the map entries: map-start banner, 2 zero bytes + 200x64 RGB555
    dt161                  defeat screen, 352x224 RGB555
    dt083_00 .. dt083_09   entry 83: chapter title cards behind a u16 offset table, 32-byte LUT + 200x96 4bpp
    man167 .. man229       in-game manual pages (manual.py)
Every rebuilt part is recompressed and zero-padded to its original length.
"""
import os
from common import lh5, delta
from common.subarchive import split3, join3
from . import manual

DELTAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'deltas')
ENTRY = 69
W, H = 48, 60
SPR = W * H // 2

# ---------------------------------------------------------------------------------------------- fonts
# 10 rows per glyph: rows 0-7 cap height (baseline under row 7), x-height rows 2-7, descenders rows 8-9.
# '-' is an empty row.
_G = {
 'A': ".###. #...# #...# #...# ##### #...# #...# #...#",
 'B': "####. #...# #...# ####. #...# #...# #...# ####.",
 'C': ".###. #...# #.... #.... #.... #.... #...# .###.",
 'D': "####. #...# #...# #...# #...# #...# #...# ####.",
 'E': "##### #.... #.... ####. #.... #.... #.... #####",
 'F': "##### #.... #.... ####. #.... #.... #.... #....",
 'G': ".###. #...# #.... #.... #.### #...# #...# .###.",
 'H': "#...# #...# #...# ##### #...# #...# #...# #...#",
 'I': "### .#. .#. .#. .#. .#. .#. ###",
 'J': "..### ...#. ...#. ...#. ...#. #..#. #..#. .##..",
 'K': "#...# #..#. #.#.. ##... ##... #.#.. #..#. #...#",
 'L': "#.... #.... #.... #.... #.... #.... #.... #####",
 'M': "#.....# ##...## #.#.#.# #..#..# #.....# #.....# #.....# #.....#",
 'N': "#...# ##..# ##..# #.#.# #.#.# #..## #..## #...#",
 'O': ".###. #...# #...# #...# #...# #...# #...# .###.",
 'P': "####. #...# #...# #...# ####. #.... #.... #....",
 'Q': ".###. #...# #...# #...# #...# #.#.# #..#. .##.#",
 'R': "####. #...# #...# #...# ####. #.#.. #..#. #...#",
 'S': ".###. #...# #.... .###. ....# ....# #...# .###.",
 'T': "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
 'U': "#...# #...# #...# #...# #...# #...# #...# .###.",
 'V': "#...# #...# #...# #...# #...# .#.#. .#.#. ..#..",
 'W': "#.....# #.....# #.....# #..#..# #..#..# #.#.#.# ##...## #.....#",
 'X': "#...# #...# .#.#. ..#.. ..#.. .#.#. #...# #...#",
 'Y': "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#.. ..#..",
 'Z': "##### ....# ...#. ..#.. ..#.. .#... #.... #####",
 'a': "- - .###. ....# .#### #...# #..## .##.#",
 'b': "#.... #.... ####. #...# #...# #...# #...# ####.",
 'c': "- - .###. #...# #.... #.... #...# .###.",
 'd': "....# ....# .#### #...# #...# #...# #...# .####",
 'e': "- - .###. #...# ##### #.... #...# .###.",
 'f': "..## .#.. .#.. #### .#.. .#.. .#.. .#..",
 'g': "- - .#### #...# #...# #...# #..## .##.# ....# .###.",
 'h': "#.... #.... #.##. ##..# #...# #...# #...# #...#",
 'i': "# . # # # # # #",
 'j': "..# ... ..# ..# ..# ..# ..# ..# ..# ##.",
 'k': "#... #... #..# #.#. ##.. ##.. #.#. #..#",
 'l': "# # # # # # # #",
 'm': "- - ###.##. #..#..# #..#..# #..#..# #..#..# #..#..#",
 'n': "- - #.##. ##..# #...# #...# #...# #...#",
 'o': "- - .###. #...# #...# #...# #...# .###.",
 'p': "- - ####. #...# #...# #...# #...# ####. #.... #....",
 'q': "- - .#### #...# #...# #...# #...# .#### ....# ....#",
 'r': "- - #.## ##.. #... #... #... #...",
 's': "- - .#### #.... .###. ....# ....# ####.",
 't': "- .#. ### .#. .#. .#. .#. ..#",
 'u': "- - #...# #...# #...# #...# #..## .##.#",
 'v': "- - #...# #...# #...# .#.#. .#.#. ..#..",
 'w': "- - #...# #...# #.#.# #.#.# #.#.# .#.#.",
 'x': "- - #...# .#.#. ..#.. ..#.. .#.#. #...#",
 'y': "- - #...# #...# #...# #...# #..## .##.# ....# .###.",
 'z': "- - ##### ...#. ..#.. .#... #.... #####",
 '0': ".###. #...# #..## #.#.# #.#.# ##..# #...# .###.",
 '1': "..#.. .##.. ..#.. ..#.. ..#.. ..#.. ..#.. .###.",
 '2': ".###. #...# ....# ...#. ..#.. .#... #.... #####",
 '3': ".###. #...# ....# ..##. ....# ....# #...# .###.",
 '4': "...#. ..##. .#.#. #..#. ##### ...#. ...#. ...#.",
 '5': "##### #.... #.... ####. ....# ....# #...# .###.",
 '6': ".###. #.... #.... ####. #...# #...# #...# .###.",
 '7': "##### ....# ...#. ...#. ..#.. ..#.. ..#.. ..#..",
 '8': ".###. #...# #...# .###. #...# #...# #...# .###.",
 '9': ".###. #...# #...# #...# .#### ....# ....# .###.",
 '.': "- - - - - - - #",
 '-': "- - - - ### - - -",
 "'": "# # - - - - - -",
 ' ': "-- -- -- -- -- -- -- --",
}

_N = {   # narrow glyphs (same grid)
 'A': ".##. #..# #..# #..# #### #..# #..# #..#",
 'C': ".##. #..# #... #... #... #... #..# .##.",
 'E': "#### #... #... ###. #... #... #... ####",
 'I': "### .#. .#. .#. .#. .#. .#. ###",
 'S': ".### #... #... .##. ...# ...# ...# ###.",
 'a': "- - .##. ...# .### #..# #..# .###",
 'd': "...# ...# .### #..# #..# #..# #..# .###",
 'e': "- - .##. #..# #### #... #..# .##.",
 'g': "- - .### #..# #..# #..# #..# .### ...# .##.",
 'l': "# # # # # # # #",
 'm': "- - ####. #.#.# #.#.# #.#.# #.#.# #.#.#",
 'o': "- - .##. #..# #..# #..# #..# .##.",
 'p': "- - ###. #..# #..# #..# #..# ###. #... #...",
 'r': "- - #.# ##. #.. #.. #.. #..",
 's': "- - .### #... .##. ...# ...# ###.",
 't': "- .#. ### .#. .#. .#. .#. ..#",
 'u': "- - #..# #..# #..# #..# #..# .###",
 ' ': "-- -- -- -- -- -- -- --",
}


def _mask(text, font, gap=1):
    """core pixel set {(x, y)} of a string, y 0..9 (0 = cap top) -> (pixels, width)"""
    px = set(); x = 0
    for i, ch in enumerate(text):
        rows = font[ch].split(); w = max(len(r) for r in rows if r != '-')
        for y, r in enumerate(rows):
            if r == '-': continue
            for gx, c in enumerate(r):
                if c == '#': px.add((x + gx, y))
        x += w + (gap if i + 1 < len(text) else 0)
    return px, x


def _ring(core):
    """8-neighbour outline around a pixel set"""
    return {(x + dx, y + dy) for x, y in core for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - core


# ---------------------------------------------------------------------------------------------- button sets
# part: (labels, core colour index, outline colour index, interior columns [x0, x1])
SETS = {
    10: (['Story', 'Versus', 'Data', 'Settings', 'Manual'], 14, 15, (2, 44)),
    11: (['Edit', 'Info', 'Delete', 'Exit', 'Copy', 'Name'], 14, 15, (5, 39)),
    12: (['Book', 'Stock', 'Delete', 'Info', 'Move', 'Trade'], 14, 15, (5, 39)),
    13: (['None', '1P', '2P', '3P', '4P'], 14, 15, (5, 39)),
    14: (['System', 'Cart', 'Disk 1', 'Disk 2'], 15, 1, (1, 44)),
}
TEXT_ROWS = (5, 31)       # labels sit above the icons (icons start at row 31)
BOARD = (['Land', 'Map', 'Info', 'Options', 'End', 'Back', 'Done'], 14, 15, (5, 42))
# card-type selector: thin light strokes (index 15) on a flat dark panel (index 1); 'Exit' uses the outlined
# style (outline index 2). 'Creature' and 'All Cards' need the narrow font.
CARDTYPE = ['Creature'] * 6 + ['Item', 'Spell', None, 'All Cards', 'Catalog', 'Exit']


def _sprites(raw, hdr, h):
    n = (len(raw) - hdr) // (W * h // 2)
    out = []
    for k in range(n):
        d = raw[hdr + k * W * h // 2:]
        out.append([[(d[(y * W + x) // 2] >> 4) if x % 2 == 0 else (d[(y * W + x) // 2] & 15)
                     for x in range(W)] for y in range(h)])
    return out


def _unsprites(raw, hdr, sprites):
    out = bytearray(raw[:hdr])
    for b in sprites:
        for row in b:
            for x in range(0, W, 2): out.append((row[x] << 4) | row[x + 1])
    out += raw[len(out):]
    return bytes(out)


def _majority(vals): return max(set(vals), key=vals.count)


def _fill_holes(bg, holes, neighbours):
    """grow the known backdrop into pixels that are label in every button (neighbour majority)"""
    while holes:
        fill = {}
        for x, y in holes:
            nv = [bg[(x + dx, y + dy)] for dx, dy in neighbours if (x + dx, y + dy) in bg]
            if nv: fill[(x, y)] = _majority(nv)
        if not fill: break
        bg.update(fill); holes -= set(fill)


_NB8_SQUARE = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
_NB8 = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)]


def render_set(raw, labels, core, outl, interior):
    btns = _sprites(raw, 32, H)
    assert len(btns) == len(labels), (len(btns), len(labels))
    boxes = []
    for b in btns:
        pts = [(x, y) for y in range(*TEXT_ROWS) for x in range(W) if b[y][x] in (core, outl)]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))

    def old_text(k, x, y):
        return (boxes[k][0] <= x <= boxes[k][2] and boxes[k][1] <= y <= boxes[k][3]
                and btns[k][y][x] in (core, outl))
    y0 = min(b[1] for b in boxes); y1 = max(b[3] for b in boxes)
    x0 = min(b[0] for b in boxes); x1 = max(b[2] for b in boxes)
    bg = {}
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            vals = [btns[k][y][x] for k in range(len(btns)) if not old_text(k, x, y)]
            if vals: bg[(x, y)] = _majority(vals)
    _fill_holes(bg, {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if (x, y) not in bg}, _NB8)
    ytop = (y0 + y1 + 1) // 2 - 5        # centre the cap box on the old label rows
    ix0, ix1 = interior
    out = []
    for k, (b, text) in enumerate(zip(btns, labels)):
        nb = [row[:] for row in b]
        bx0, by0, bx1, by1 = boxes[k]
        for y in range(by0, by1 + 1):
            for x in range(bx0, bx1 + 1):
                if old_text(k, x, y): nb[y][x] = bg[(x, y)]
        px, tw = _mask(text, _G)
        assert tw + 2 <= ix1 - ix0 + 1, (text, tw, interior)
        left = ix0 + 1 + ((ix1 - ix0 + 1) - 2 - tw) // 2
        core_px = {(left + x, ytop + y) for x, y in px}
        for x, y in _ring(core_px): nb[y][x] = outl
        for x, y in core_px: nb[y][x] = core
        out.append(nb)
    return _unsprites(raw, 32, out)


def render_board(raw):
    labels, core, outl, (ix0, ix1) = BOARD
    rows = (8, 25)               # old label rows; icons start at row 30 and use no index 14/15
    btns = _sprites(raw, 32, 64)

    def is_text(b, x, y): return rows[0] <= y < rows[1] and ix0 <= x <= ix1 and b[y][x] in (core, outl)
    bg = {}
    for y in range(*rows):
        for x in range(ix0, ix1 + 1):
            vals = [b[y][x] for b in btns if not is_text(b, x, y)]
            if vals: bg[(x, y)] = _majority(vals)
    _fill_holes(bg, {(x, y) for y in range(*rows) for x in range(ix0, ix1 + 1)} - set(bg), _NB8_SQUARE)
    out = []
    for b, text in zip(btns, labels):
        nb = [r[:] for r in b]
        for y in range(*rows):
            for x in range(ix0, ix1 + 1):
                if is_text(b, x, y): nb[y][x] = bg[(x, y)]
        px, tw = _mask(text, _G)
        assert tw + 2 <= ix1 - ix0 + 1, (text, tw)
        left = ix0 + 1 + ((ix1 - ix0 + 1) - 2 - tw) // 2
        cp = {(left + x, 12 + y) for x, y in px}           # cap rows 12-19
        for x, y in _ring(cp): nb[y][x] = outl
        for x, y in cp: nb[y][x] = core
        out.append(nb)
    return _unsprites(raw, 32, out)


def render_cardtype(raw):
    out = []
    for b, text in zip(_sprites(raw, 224, H), CARDTYPE):
        nb = [r[:] for r in b]
        if text is not None:
            bold = text == 'Exit'
            for y in range(14, 27):
                for x in range(6, 42):
                    if nb[y][x] != 1 and (bold or nb[y][x] == 15): nb[y][x] = 1
            px, tw = _mask(text, _G if bold else _N)
            assert tw <= 36, (text, tw)
            left = 24 - (tw + 1) // 2
            cp = {(left + x, 16 + y) for x, y in px}
            if bold:
                for x, y in _ring(cp): nb[y][x] = 2
            for x, y in cp: nb[y][x] = 15
        out.append(nb)
    return _unsprites(raw, 224, out)


# ---------------------------------------------------------------------------------------------- deltas

PLATES = (84, 86)                                  # entry 69 parts: 'Goal Reached', 'Out of Magic'
BANNER_ENTRIES, BANNER_PART = range(72, 82), 5     # map-start banners
SCREEN_ENTRY = 161                                 # defeat screen
CARD_ENTRY = 83                                    # chapter title cards


def _delta(name): return os.path.join(DELTAS, name + '.xz')


def _recompress_padded(new, old, what):
    c = lh5.compress(new)
    assert len(c) <= len(old), ('%s grew' % what, len(c), len(old))
    return c + bytes(len(old) - len(c))


def patch69(ent69):
    parts, offs = split3(ent69)
    jobs = [(k, lambda raw, a=args: render_set(raw, *a)) for k, args in SETS.items()]
    jobs += [(30, render_board), (9, render_cardtype)]
    jobs += [(k, lambda raw, k=k: delta.apply(raw, _delta('dt069_%03d' % k))) for k in PLATES]
    for k, fn in jobs:
        raw = lh5.decompress(parts[k])
        new = fn(raw)
        assert len(new) == len(raw)
        c = lh5.compress(new)
        if len(c) <= len(parts[k]): c = c + bytes(len(parts[k]) - len(c))
        parts[k] = c
    return join3(parts, first=offs[0])


def _u16_parts(ent):
    n = int.from_bytes(ent[:2], 'big') // 2
    offs = [int.from_bytes(ent[2 * i:2 * i + 2], 'big') for i in range(n)] + [len(ent)]
    return [ent[offs[i]:offs[i + 1]] for i in range(n)]


def patch_cards(ent):
    """entry 83: parts re-packed behind the u16 table, entry padded to its old size"""
    parts = [lh5.compress(delta.apply(lh5.decompress(p), _delta('dt%03d_%02d' % (CARD_ENTRY, k))))
             for k, p in enumerate(_u16_parts(ent))]
    n = len(parts); body = bytearray(); offs = []
    for p in parts:
        offs.append(2 * n + len(body)); body += p
    new = b''.join(o.to_bytes(2, 'big') for o in offs) + bytes(body)
    assert len(new) <= len(ent), ('entry 83 grew', len(new), len(ent))
    return new + bytes(len(ent) - len(new))


def patch_entries(ents):
    """DT0 entry list -> new list. Touched entries keep their size, except the manual pages."""
    ents = list(ents)
    ents[ENTRY] = patch69(ents[ENTRY])
    for e in BANNER_ENTRIES:
        parts, offs = split3(ents[e])
        old = parts[BANNER_PART]
        part = _recompress_padded(delta.apply(lh5.decompress(old), _delta('dt%03d' % e)), old, 'banner %d' % e)
        o = offs[BANNER_PART]     # spliced in place (entry 78 has a 0 offset in its table, so no join3)
        ents[e] = ents[e][:o] + part + ents[e][o + len(part):]
    old = ents[SCREEN_ENTRY]
    ents[SCREEN_ENTRY] = _recompress_padded(delta.apply(lh5.decompress(old), _delta('dt%03d' % SCREEN_ENTRY)), old, 'screen')
    ents[CARD_ENTRY] = patch_cards(ents[CARD_ENTRY])
    for e, blob in manual.build(ents).items(): ents[e] = blob
    return ents

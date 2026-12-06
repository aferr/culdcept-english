"""Saturn: English Culdcept from the Japanese Rev A disc and the PC CSVs.

Track 1 is read into a 2048-byte ISO in memory; CULDCEPT.BIN and CULDCEPT.DT0 are patched in place and
Track 1 is re-encoded as Mode 1. Tracks 2-4 (audio) are copied unchanged.
"""
import hashlib, os
from multiprocessing import get_context
from common import lh5, cdsector, iso9660
from common.archive import Archive
from common.cardnames import full_name
from common.pctext import PCText, EXPECTED_SET_HASH
from common.subarchive import split3, join3, keep4
from . import bpe, cards, cardtab, disc, fixes, fontpatch, images, leftover, mapinfo, script, spelldesc, strtab, text
from .insert import insert
from .text import enc, pad_ui

TITLE = 'Culdcept (English)'
OVL_BASE = 0x06030000                 # load address of the overlays (DT0 0-2)
OVERLAYS = [(0, '000_08'), (1, '001_08_en_xbox'), (2, '002_08')]
SCRIPTS = [(x, '%03d_002_00' % x) for x in range(52, 62)] + [(62, '062_002_00_en_xbox'), (68, '068_002_00')]
MAPS = list(range(72, 82))            # 076 holds the area names; the others repeat them in their part 4
SEC = 2048


def card_rows(pc):
    return [r[:4] + [full_name(r[4])] + r[5:] if r[1] == '0000002C' else r for r in pc.rows('003_001-361')]


def patch_overlays(dt0, pc, widths, log):
    for idx, csv in OVERLAYS:
        raw = lh5.decompress(dt0[idx])
        rows = pc.rows(csv)
        rows = rows + leftover.extra_rows(raw, OVL_BASE, rows, pc, idx)
        rows = fixes.apply_overrides(csv, rows, widths, pc, raw)
        new = insert(raw, OVL_BASE, rows, log, f'ovl{idx}')
        if idx == 2: new = fixes.patch_ovl2_names(new)
        c = lh5.compress(new)
        log(f'ovl{idx}: {len(dt0[idx])} -> {len(c)} bytes compressed')
        dt0[idx] = c


def patch_cards(dt0, pc, log):
    """entry 3: one lh5 record per card in the even parts"""
    parts, _ = split3(dt0[3])
    recs = [lh5.decompress(parts[2 * i]) for i in range(len(parts) // 2)]
    by_name = {}
    for i, q in enumerate(recs): by_name.setdefault(cards.fields(q)[1], i)
    jobs = {}
    for g in cards.groups(card_rows(pc)):
        i = by_name.get(enc(g[0][3]))
        if i is None: log('card group unmatched at row', g[0][1]); continue
        jobs[i] = cards.rebuild(recs[i], g, log, i)
    with get_context('fork').Pool(8) as pool:
        comp = pool.map(lh5.compress, [jobs[i] for i in sorted(jobs)])
    for i, c in zip(sorted(jobs), comp): parts[2 * i] = c
    new = join3(parts, 4)
    log('cards:', len(jobs), 'records;', len(dt0[3]), '->', len(new))
    dt0[3] = new


def patch_text_entries(dt0, pc, log):
    dt0[70] = strtab.rebuild(dt0[70], pc.rows('070_00'), log, 'e070')
    # 071 (help) is a script stream; its load buffer size is unknown, so it must not outgrow the Japanese
    rows = pc.rows('071_00_en_xbox') + fixes.help_rows_071(dt0[71], pc)
    new = script.translate(dt0[71], rows, log, 'e071')
    assert len(new) <= len(dt0[71]), ('071 grew', len(new), len(dt0[71]))
    dt0[71] = new
    for idx, csv in SCRIPTS:
        parts, offs = split3(dt0[idx])
        rows = fixes.script_rows(idx, pc.rows(csv), pc)
        parts[2] = keep4(script.translate(parts[2], rows, log, f'e{idx:03d}'), parts[2])
        dt0[idx] = join3(parts, 1, offs[0])


def patch_maps(dt0, pc, log):
    parts, offs = split3(dt0[82])
    new = mapinfo.rebuild_all(list(parts), pc.rows('082_001-011'), log)
    dt0[82] = join3([keep4(a, b) for a, b in zip(new, parts)], 1, offs[0])
    areas = {}
    parts, offs = split3(dt0[76]); raw = bytearray(lh5.decompress(parts[4]))
    for r in pc.rows('076_004_08'):
        o = int(r[1], 16); j = enc(r[3]); e = enc(r[4], True)
        assert raw[o:o + len(j)] == j and len(e) <= len(j)
        raw[o:o + len(j)] = e + bytes(len(j) - len(e))
        areas[j] = e
    parts[4] = keep4(lh5.compress(bytes(raw)), parts[4]); dt0[76] = join3(parts, 1, offs[0])
    log('076: area names')
    for n in MAPS:
        if n == 76: continue
        parts, offs = split3(dt0[n])
        p4 = parts[4]
        raw = bytearray(bpe.decompress(p4) if p4[0] & 0x0F == 7 else lh5.decompress(p4))   # 077 is type 07
        k = 0
        for j, e in areas.items():
            q = raw.find(j + b'\0')
            while q >= 0:
                if q and raw[q - 1] in (0, 9): raw[q:q + len(j)] = e + bytes(len(j) - len(e)); k += 1
                q = raw.find(j + b'\0', q + 1)
        if not k: continue
        c = lh5.compress(bytes(raw))
        if len(c) <= len(p4):            # splice in place
            o = offs[4]; c = c + bytes(len(p4) - len(c)); dt0[n] = dt0[n][:o] + c + dt0[n][o + len(c):]
        else:
            parts[4] = keep4(c, p4); dt0[n] = join3(parts, 1, offs[0])
        log(f'{n:03d}: {k} area names')


def patch_entry69(dt0, pc, log):
    """resident UI archive: spell descriptions (part 37) and the compact card table (part 29) keep their size"""
    parts, offs = split3(dt0[69])
    new37 = spelldesc.rebuild(parts[37], pc.rows('069_037_05'), log)
    assert len(new37) <= len(parts[37]), 'entry 69 is resident: part 37 must not grow'
    parts[37] = new37 + bytes(len(parts[37]) - len(new37))
    names = {}
    for g in cards.groups(card_rows(pc)):
        for r in g:
            if r[4].strip(): names.setdefault(enc(r[3]), enc(r[4], True))
    new29 = cardtab.rebuild(parts[29], names, True, pad_ui) or cardtab.rebuild(parts[29], names, False)
    if new29: parts[29] = new29; log('069/29: compact card table translated')
    else: log('069/29: compact card table does not fit; left Japanese')
    dt0[69] = join3(parts, 1, offs[0])
    n69 = len(dt0[69])
    dt0.entries = images.patch_entries(dt0.entries)
    assert len(dt0[69]) == n69
    log('images: entry 69 button labels')


def build(cue, pc_dir, out, link_tracks=False):
    os.makedirs(out, exist_ok=True)
    logf = open(os.path.join(out, 'build.log'), 'w')

    def log(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); logf.write(s + '\n')
    pc = PCText(pc_dir)
    h = pc.set_hash()
    log('PC CSV set hash', h, '' if h == EXPECTED_SET_HASH else '(expected %s: output will differ)' % EXPECTED_SET_HASH)
    text.init(pc)
    iso, sha1 = disc.read_track1(cue)
    log('Rev A Track 1 sha1', sha1, '' if sha1 == disc.REV_A_TRACK1_SHA1 else '(expected %s: unsupported disc)' % disc.REV_A_TRACK1_SHA1)
    root_lba, files = iso9660.root_files(lambda lba, size: bytes(iso[lba * SEC:lba * SEC + size]))

    lba, size, _ = files['CULDCEPT.BIN']
    new_bin, widths = fontpatch.patch(iso[lba * SEC:lba * SEC + size])
    iso[lba * SEC:lba * SEC + size] = new_bin
    log('BIN patched')

    lba, size, rec = files['CULDCEPT.DT0']
    dt0 = Archive(iso[lba * SEC:lba * SEC + size], '>')
    patch_overlays(dt0, pc, widths, log)
    patch_cards(dt0, pc, log)
    patch_text_entries(dt0, pc, log)
    patch_maps(dt0, pc, log)
    patch_entry69(dt0, pc, log)
    blob = dt0.pack()
    log('DT0', size, '->', len(blob))
    cap = (size + SEC - 1) // SEC * SEC
    if len(blob) > cap: raise SystemExit('DT0 grew past its sectors (%d > %d bytes)' % (len(blob), cap))
    iso[lba * SEC:lba * SEC + cap] = blob + bytes(cap - len(blob))
    iso9660.set_extent(iso, root_lba * SEC + rec, size=len(blob))

    t1 = os.path.join(out, f'{TITLE} (Track 1).bin')
    cdsector.write_mode1_image(iso, t1)
    del iso
    disc.write_other_tracks(cue, out, TITLE, link_tracks)
    h = hashlib.sha256()
    with open(t1, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 24), b''): h.update(chunk)
    log('Track 1 sha256', h.hexdigest())
    log('done')
    return h.hexdigest()

"""Replacing CULDCEPT.DAT entries (common.archive.Archive, little-endian)."""
from common import lh5
from common.subarchive import split3, join3


def set_decoded(dat, i, data):
    """replace an lh5 entry by new decoded content; unchanged content keeps the original blob"""
    data = bytes(data)
    if data == lh5.decompress(dat.orig[i]): dat[i] = dat.orig[i]; return
    dat[i] = lh5.compress(data)


def set_parts(dat, i, parts):
    """replace a sub-archive entry, keeping its table padding and part alignment"""
    old = dat.orig[i]
    first = (old[0] << 16) | (old[1] << 8) | old[2]
    _, offs = split3(old)
    align = 4 if all(o % 4 == 0 for o in offs) else 1
    dat[i] = join3([bytes(p) for p in parts], align, first if first >= 3 * len(parts) else None)

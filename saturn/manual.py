"""In-game manual (main menu -> Manual): DT0 entries 167-229, one page each, page 167 is the contents.

Each entry is one lh5 blob of 315392 bytes = 44x56 cells of 8x8 RGB555 pixels (bit 15 set), a 352x448
picture (VDP2 NBG0, 32K-colour cell mode, double-density interlace). English pages ship as XOR deltas
assets/deltas/man<entry>.xz against the user's page. The DT0 is re-packed, so pages may change size, but
none may exceed the largest original page (the load buffer)."""
import os
from multiprocessing import get_context
from common import lh5, delta

FIRST, LAST = 167, 229
PAGE_BYTES = 352 * 448 * 2
DELTAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'deltas')


def _delta(e): return os.path.join(DELTAS, 'man%03d.xz' % e)


def _page(args):
    e, old = args
    raw = lh5.decompress(old)
    assert len(raw) == PAGE_BYTES, (e, len(raw))
    new = delta.apply(raw, _delta(e))
    c = lh5.compress(new)
    assert lh5.decompress(c) == new
    return e, c


def build(ents):
    """-> {entry: new blob}"""
    jobs = [(e, ents[e]) for e in range(FIRST, LAST + 1) if os.path.exists(_delta(e))]
    with get_context('fork').Pool(8) as pool: res = dict(pool.map(_page, jobs))
    cap = max(len(ents[e]) for e in range(FIRST, LAST + 1))
    for e, b in res.items(): assert len(b) <= cap, ('manual page %d too large for the load buffer' % e, len(b), cap)
    return res

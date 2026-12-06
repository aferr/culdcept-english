from psx import textfit as F

SAMPLE = b'The quick brown fox jumps over the lazy dog and keeps running far away'


def widths(lines): return [len(l) for l in lines]


def test_fill_respects_width():
    lines = F.fill(F._tokens(SAMPLE), 20)
    assert all(w <= 20 for w in widths(lines))
    assert b' '.join(lines) == SAMPLE


def test_fill_splits_overlong_word():
    lines = F.fill(F._tokens(b'abcdefghijklmnopqrstuvwxyz'), 10)
    assert widths(lines) == [10, 10, 6]


def test_fill_empty():
    assert F.fill([], 10) == [b'']


def test_name_code_takes_reserved_width():
    toks = F._tokens(b'\x13\x01 says hi')
    assert F._w(toks[0]) == F.NAMEW
    assert F.fill(toks, 14) == [b'\x13\x01 says', b'hi']


def test_wrap_pages_plain():
    out = F.wrap_pages(SAMPLE, 27, 3)
    lines = out.split(b'\n')
    assert len(lines) == 3 and all(len(l) <= 27 for l in lines)


def test_wrap_pages_splits_into_pages():
    text = b' '.join([b'word%02d' % i for i in range(30)])
    out = F.wrap_pages(text, 20, 2)
    pages = out.split(b'\x07')
    assert len(pages) > 1
    assert all(len(p.split(b'\n')) <= 2 and all(len(l) <= 20 for l in p.split(b'\n')) for p in pages)


def test_wrap_pages_keeps_existing_page_breaks_and_control_codes():
    out = F.wrap_pages(b'\x0f\x03Hello there\x07Second page', 27, 3)
    assert out.startswith(b'\x0f\x03Hello there') and out.count(b'\x07') == 1


def test_wrap_pages_balance_avoids_short_last_line():
    text = b'aaaa bbbb cccc dddd eeee ffff'
    plain = F.wrap_pages(text, 24, 3).split(b'\n')
    even = F.wrap_pages(text, 24, 3, balance=True).split(b'\n')
    assert len(plain) == len(even) and max(map(len, even)) <= max(map(len, plain))


def test_rewrap_lines_only_long_lines():
    assert F.rewrap_lines(b'short\nline', 10) == b'short\nline'
    assert F.rewrap_lines(b'aaa bbb ccc ddd', 7) == b'aaa bbb\nccc ddd'


def test_rewrap_lines_repeats_centre_code():
    assert F.rewrap_lines(b'\x0caaa bbb ccc', 7) == b'\x0caaa bbb\n\x0cccc'


def test_pad_first_line():
    assert F.pad_first_line(b'\x0cab\n\x0cabcdef') == b'\x0cab    \n\x0cabcdef'
    assert F.pad_first_line(b'one line') == b'one line'


def test_ctl_seq_and_repair():
    jp = b'\x0f\x05hello'
    assert F.ctl_seq(jp) == [b'\x0f\x05']
    assert F.ctl_seq(F.repair(jp, b'hello')) == [b'\x0f\x05']   # token only the Japanese has is restored
    assert F.repair(b'hello', b'\x0f\x05hello') == b'hello'    # PC-only token removed
    assert F.repair(jp, b'\x0f\x09hello') == jp                 # parameter taken from the Japanese


def test_enc_drops_pc_only_markup():
    assert F.enc('a⑯b') == b'ab'


def test_sj_ok():
    assert F.sj_ok(b'plain \xb1 text')
    assert not F.sj_ok('あ'.encode('cp932'))


def test_px_and_tabpad():
    assert F.px(b'abc') == 27
    assert F.px(b'\x0cab') == 18
    out = F.tabpad(b'Key\x15: text')
    assert F.px(out.split(b'\x15')[0]) >= F.TABSTOP


def test_reflow_help_keeps_key_lines():
    out = F.reflow_help(b'This is prose that should be re-filled\nto the width of the box\n\x81\x9f key hint')
    lines = out.split(b'\n')
    assert lines[-1] == b'\x81\x9f key hint' and all(len(l) <= 28 for l in lines[:-1])

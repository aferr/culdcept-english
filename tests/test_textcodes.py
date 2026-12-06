import pytest
from common import textcodes as T


def test_ascii_and_newline():
    assert T.encode('Hi\nthere') == b'Hi\nthere'


def test_control_codes_and_params():
    assert T.encode('⑪\\x05Hello⑨next') == b'\x0f\x05Hello\x07next'
    assert T.encode('③④\\x01x') == b'\x0c\x0e\x01x'


def test_literal_sjis_pair():
    assert T.encode('⑳') == b'\x81\x57'
    assert T.decode(b'\x81\x57') == '⑳'


@pytest.mark.parametrize('s', ['Plain text', '⑪\\x05Hi⑨Bye', '④\\x04\\x81④\\x01x', 'a\nb', 'Ⅲ\\x01\\x02go', '％あ'])
def test_round_trip(s):
    assert T.decode(T.encode(s)) == s


def test_decode_unknown_bytes():
    assert T.decode(b'\x1f') == '\\x1f'
    assert T.decode(b'\xb1') == 'ｱ'          # half-width katakana


def test_en_typography():
    assert T.encode('it’s…', en=True) == b"it's..."
    with pytest.raises(UnicodeEncodeError):
        T.encode('…')[0:0]; T.encode('é', en=False)


def test_en_map_not_after_fullwidth():
    assert T.encode('Ａ’', en=True) != T.encode('Ａ\'')


def test_jis_compat():
    with pytest.raises(UnicodeEncodeError): T.encode('\u2014')
    assert T.encode('−', jis_compat=True) == '－'.encode('cp932')


def test_sjis_lead():
    assert T.is_sjis_lead(0x81) and T.is_sjis_lead(0xE0) and not T.is_sjis_lead(0x41) and not T.is_sjis_lead(0xA1)


# sanitize(j, e): fit PC English control codes to the console original j
def test_sanitize_drops_pc_wait_and_markup():
    assert T.sanitize(b'ab', b'a\x11b') == b'ab'
    assert T.sanitize(b'ab', b'a\x08\x02b') == b'ab'


def test_sanitize_keeps_wait_when_original_has_it():
    assert T.sanitize(b'a\x11\x01b', b'a\x11\x01b') == b'a\x11\x01b'


def test_sanitize_line_feed():
    assert T.sanitize(b'ab', b'a\x01b') == b'a\nb'
    assert T.sanitize(b'a\x0e\x01b', b'a\x0e\x01b') == b'a\x0e\x01b'      # parameter byte is not a line feed


def test_sanitize_speaker_prefix():
    assert T.sanitize(b'\x0f\x03Hi', b'Hi') == b'\x0f\x03Hi'
    assert T.sanitize(b'Hi', b'\x0f\x03Hi') == b'Hi'


def test_sanitize_colour_dropped_when_original_has_none():
    assert T.sanitize(b'ab', b'\x0e\x02ab') == b'ab'


def test_sanitize_scene_prefix_restored():
    assert T.sanitize(b'\x18\x01\x02Hi', b'Hi') == b'\x18\x01\x02Hi'


def test_sanitize_page_speaker_restored():
    j = b'\x0d\x01one\x07\x0d\x02two'
    assert T.sanitize(j, b'one\x07two') == j

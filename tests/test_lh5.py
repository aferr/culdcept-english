import random
import pytest
from common import lh5


def rnd(n, seed=1, alphabet=256):
    r = random.Random(seed)
    return bytes(r.randrange(alphabet) for _ in range(n))


SAMPLES = {
    'one byte': b'a',
    'run': b'x' * 1000,
    'text': b'the quick brown fox jumps over the lazy dog. ' * 40,
    'noise': rnd(3000),
    'few symbols': rnd(2000, 2, 4),
    'two symbols': b'ab' * 7 + b'a',
}


@pytest.mark.parametrize('name', SAMPLES)
def test_round_trip(name):
    d = SAMPLES[name]
    assert lh5.decompress(lh5.compress(d)) == d


def test_round_trip_tuned():
    d = rnd(5000, 3, 8) * 2
    assert lh5.decompress(lh5.compress(d, tune=True)) == d


def test_empty():
    c = lh5.compress(b'')
    assert c[0] == 8 and lh5.decompress(c) == b''


def test_repetitive_input_shrinks():
    d = SAMPLES['text']
    assert len(lh5.compress(d)) < len(d) // 4


def test_header_two_byte_size():
    assert lh5.parse_header(b'\x08\x01\x02')[0] == 0x102
    assert lh5.compress(b'a' * 0x7FFF)[:3] == bytes([8, 0x7F, 0xFF])


def test_header_three_byte_size():
    n = 0x8000 + 5
    c = lh5.compress(b'q' * n)
    assert lh5.parse_header(c) == (n, 4)
    assert lh5.decompress(c) == b'q' * n


def test_unpack_raw_blob():
    raw = b'\x01\x02 not lh5'
    assert lh5.unpack(raw) == raw
    assert lh5.unpack(b'') == b''


def test_unpack_compressed_blob():
    d = SAMPLES['text']
    assert lh5.unpack(lh5.compress(d)) == d

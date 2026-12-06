import struct
import pytest
from common.archive import Archive
from common.subarchive import split3, split3_checked, join3, keep4

BLOBS = [b'abc', b'', b'x' * 10, bytes(range(256)), b'12']


def packed(endian):
    a = Archive(struct.pack(endian + 'II', 8, 0), endian)   # one empty entry as a seed
    a.entries = list(BLOBS)
    return a.pack()


@pytest.mark.parametrize('endian', ['>', '<'])
def test_round_trip(endian):
    data = packed(endian)
    a = Archive(data, endian)
    assert len(a) == len(BLOBS)
    # entries come back padded to 4 bytes
    for got, want in zip(a.entries, BLOBS):
        assert got == want
    assert a.pack() == data


@pytest.mark.parametrize('endian', ['>', '<'])
def test_layout(endian):
    data = packed(endian)
    assert struct.unpack_from(endian + 'I', data, 0)[0] == 8 * len(BLOBS)
    for i in range(len(BLOBS)):
        off, size = struct.unpack_from(endian + 'II', data, 8 * i)
        assert off % 4 == 0 and size == len(BLOBS[i])
        assert data[off:off + size] == BLOBS[i]


def test_byte_order_differs():
    assert packed('>') != packed('<')


def test_changed_and_setitem():
    a = Archive(packed('>'), '>')
    assert not a.changed()
    a[0] = b'new'
    assert a.changed() and a[0] == b'new'


def test_decoded():
    from common import lh5
    a = Archive(packed('<'), '<')
    a[0] = lh5.compress(b'hello hello hello')
    assert a.decoded(0) == b'hello hello hello'


def test_subarchive_round_trip():
    parts = [b'one', b'two2', b'', b'x' * 9]
    d = join3(parts)
    assert split3(d)[0] == parts
    assert split3_checked(d) == parts


def test_subarchive_align_and_first_offset():
    parts = [b'a', b'bb', b'ccc', b'd']
    got, offs = split3(join3(parts, 4))
    assert [p.rstrip(b'\0') for p in got] == parts
    assert all(o % 4 == 0 for o in offs)
    assert split3(join3(parts, 1, 16))[1][0] == 16


def test_subarchive_checked_rejects_junk():
    assert split3_checked(b'') is None
    assert split3_checked(b'\xff' * 12) is None
    assert split3_checked(b'\x00\x00\x09\x00\x00\x06' + b'x' * 10) is None   # offsets descend


def test_keep4():
    assert len(keep4(b'ab', b'wxyz1')) % 4 == 1
    assert keep4(b'abcd', b'efgh') == b'abcd'

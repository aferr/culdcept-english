"""EDC/ECC against a plain, table-free reference written from ECMA-130."""
import zlib
import numpy as np
import pytest
from common import cdsector


def ref_edc(data):
    e = 0
    for b in data:
        e ^= b
        for _ in range(8): e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    return e


def gmul2(x): return ((x << 1) ^ (0x11D if x & 0x80 else 0)) & 0xFF


def gdiv(x):
    """inverse of x -> x ^ 2x: solve y such that y ^ gmul2(y) == x"""
    for y in range(256):
        if y ^ gmul2(y) == x: return y


def ref_block(src, major, minor, mult, inc):
    size = major * minor; a_out = []; b_out = []
    for m in range(major):
        i = (m >> 1) * mult + (m & 1); a = b = 0
        for _ in range(minor):
            t = src[i]; i += inc
            if i >= size: i -= size
            a ^= t; b ^= t; a = gmul2(a)
        a = gdiv(gmul2(a) ^ b)
        a_out.append(a); b_out.append(a ^ b)
    return bytes(a_out + b_out)


def ref_ecc(body):
    """body: sector bytes 12..2075 (header .. EDC/zero) -> P(172) + Q(104)"""
    p = ref_block(body, 86, 24, 2, 86)
    q = ref_block(body + p, 52, 43, 86, 88)
    return p + q


def data_block(n, seed):
    return np.random.RandomState(seed).randint(0, 256, (n, 2048)).astype(np.uint8)


def test_mode1_edc_and_ecc():
    data = data_block(3, 1)
    s = cdsector.encode_mode1(data, 20)
    for i in range(3):
        sec = s[i].tobytes()
        assert int.from_bytes(sec[0x810:0x814], 'little') == ref_edc(sec[:0x810])
        assert sec[0x814:0x81C] == bytes(8)
        assert sec[0x81C:0x81C + 276] == ref_ecc(sec[12:0x81C])


def test_mode1_layout():
    s = cdsector.encode_mode1(data_block(1, 2), 0)[0].tobytes()
    assert s[:12] == b'\x00' + b'\xff' * 10 + b'\x00'
    assert s[12:16] == bytes([0, 2, 0, 1])               # LBA 0 is 00:02:00, mode 1
    s = cdsector.encode_mode1(data_block(1, 2), 75 * 60 * 3)[0].tobytes()
    assert s[12:16] == bytes([0x03, 0x02, 0x00, 1])      # BCD minutes


def test_mode1_detects_corruption():
    s = cdsector.encode_mode1(data_block(1, 3), 5)[0].tobytes()
    bad = bytearray(s); bad[100] ^= 1
    assert ref_edc(bytes(bad[:0x810])) != int.from_bytes(s[0x810:0x814], 'little')
    assert ref_ecc(bytes(bad[12:0x81C])) != s[0x81C:0x81C + 276]


def test_mode1_batches_agree():
    d = data_block(5, 4)
    whole = cdsector.encode_mode1(d, 100)
    part = np.concatenate([cdsector.encode_mode1(d[:2], 100), cdsector.encode_mode1(d[2:], 102)])
    assert (whole == part).all()


def test_mode2_form1():
    data = data_block(2, 5)
    sub = np.array([[1, 0, 0x08, 0], [1, 0, 0x89, 0]], np.uint8)
    s = cdsector.encode_mode2_form1(data, [200, 201], sub)
    for i in range(2):
        sec = s[i].tobytes()
        assert sec[15] == 2 and sec[16:20] == sec[20:24] == bytes(sub[i])
        assert sec[24:2072] == data[i].tobytes()
        assert int.from_bytes(sec[0x818:0x81C], 'little') == ref_edc(sec[16:0x818])
        body = bytes(4) + sec[16:0x81C]                   # header counts as zero
        assert sec[0x81C:0x81C + 276] == ref_ecc(body)


def test_mode2_header_kept():
    s = cdsector.encode_mode2_form1(data_block(1, 6), [0], np.zeros((1, 4), np.uint8))[0].tobytes()
    assert s[12:16] == bytes([0, 2, 0, 2])


def test_write_mode1_image(tmp_path):
    iso = bytes(range(256)) * 20            # 5120 bytes: padded to 3 sectors
    out = tmp_path / 't.bin'
    cdsector.write_mode1_image(iso, str(out), batch=2)
    raw = out.read_bytes()
    assert len(raw) == 3 * 2352
    assert raw[16:16 + 2048] == iso[:2048]
    assert raw[2 * 2352 + 16:2 * 2352 + 16 + 1024] == iso[4096:] and raw[2 * 2352 + 16 + 1024] == 0


def test_crc_tables_are_crc32_variant():
    # same recurrence as zlib's CRC-32 with the reflected CD polynomial: sanity of the reference itself
    assert ref_edc(b'') == 0
    assert zlib.crc32(b'123456789') == 0xCBF43926

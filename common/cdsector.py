"""Raw 2352-byte CD-ROM sectors with EDC and ECC (P/Q parity), vectorised with numpy.

Mode 1 (Saturn):          sync(12) header(4) data(2048) EDC(4) zero(8) P(172) Q(104)
Mode 2 Form 1 (PSX):      sync(12) header(4) subheader(8) data(2048) EDC(4) P(172) Q(104)
EDC is CRC-32 with polynomial 0xD8018001. ECC is Reed-Solomon over GF(2^8) (0x11D); for Mode 2 the
four header bytes are treated as zero.
"""
import numpy as np


def _tables():
    f = np.zeros(256, np.uint8); b = np.zeros(256, np.uint8); edc = np.zeros(256, np.uint32)
    for i in range(256):
        j = ((i << 1) ^ (0x11D if i & 0x80 else 0)) & 0xFF
        f[i] = j; b[i ^ j] = i
        e = i
        for _ in range(8): e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
        edc[i] = e
    return f, b, edc


_F, _B, _EDC = _tables()


def _plan(major, minor, major_mult, minor_inc):
    """byte indices (relative to sector offset 12) feeding each parity byte"""
    size = major * minor; idx = np.zeros((major, minor), np.int64)
    for a in range(major):
        i = (a >> 1) * major_mult + (a & 1)
        for k in range(minor):
            idx[a, k] = i; i += minor_inc
            if i >= size: i -= size
    return idx


_PLAN_P = _plan(86, 24, 2, 86)
_PLAN_Q = _plan(52, 43, 86, 88)
P_OFF, Q_OFF = 0x81C, 0x81C + 0xAC


def _parity(sec, plan, major, dst):
    t = sec[:, 12:][:, plan]
    ea = np.zeros(t.shape[:2], np.uint8); eb = np.zeros_like(ea)
    for k in range(t.shape[2]):
        x = t[:, :, k]; ea ^= x; eb ^= x; ea = _F[ea]
    ea = _B[_F[ea] ^ eb]
    sec[:, dst:dst + major] = ea; sec[:, dst + major:dst + 2 * major] = ea ^ eb


def _edc(sec, start, end):
    e = np.zeros(sec.shape[0], np.uint32)
    for k in range(start, end): e = (e >> 8) ^ _EDC[(e ^ sec[:, k]) & 0xFF]
    return e


def _bcd(v): return (v // 10) * 16 + v % 10


def _header(sec, lbas, mode):
    a = np.asarray(lbas) + 150
    sec[:, 0] = 0; sec[:, 1:11] = 0xFF; sec[:, 11] = 0
    sec[:, 12] = [_bcd(int(v) // 4500) for v in a]
    sec[:, 13] = [_bcd(int(v) // 75 % 60) for v in a]
    sec[:, 14] = [_bcd(int(v) % 75) for v in a]
    sec[:, 15] = mode


def encode_mode1(data, lba0):
    """data (N, 2048) uint8 -> (N, 2352) Mode 1 sectors starting at lba0"""
    n = data.shape[0]; s = np.zeros((n, 2352), np.uint8)
    _header(s, np.arange(lba0, lba0 + n), 1)
    s[:, 16:2064] = data
    e = _edc(s, 0, 0x810)
    for j in range(4): s[:, 0x810 + j] = (e >> (8 * j)) & 0xFF
    _parity(s, _PLAN_P, 86, P_OFF)
    _parity(s, _PLAN_Q, 52, Q_OFF)
    return s


def write_mode1_image(iso, out_path, batch=4096):
    """2048-byte-sector image -> raw Mode 1 track file (first sector LBA 0)"""
    if len(iso) % 2048: iso = bytes(iso) + bytes(2048 - len(iso) % 2048)
    arr = np.frombuffer(iso, np.uint8).reshape(-1, 2048)
    with open(out_path, 'wb') as o:
        for i in range(0, len(arr), batch):
            o.write(encode_mode1(arr[i:i + batch], i).tobytes())


def encode_mode2_form1(data, lbas, subheaders):
    """data (N, 2048), lbas (N), subheaders (N, 4) [file, channel, submode, coding] -> (N, 2352)"""
    n = len(lbas); s = np.zeros((n, 2352), np.uint8)
    _header(s, lbas, 2)
    s[:, 16:20] = subheaders; s[:, 20:24] = subheaders; s[:, 24:2072] = data
    e = _edc(s, 16, 0x818)
    for j in range(4): s[:, 0x818 + j] = (e >> (8 * j)) & 0xFF
    hdr = s[:, 12:16].copy(); s[:, 12:16] = 0
    _parity(s, _PLAN_P, 86, P_OFF)
    _parity(s, _PLAN_Q, 52, Q_OFF)
    s[:, 12:16] = hdr
    return s

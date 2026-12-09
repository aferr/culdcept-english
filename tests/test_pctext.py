import random
import pytest
from common.pctext import PCText


def make_dir(tmp_path, data):
    d = tmp_path / 'CSV' / 'en'
    d.mkdir(parents=True)
    (d / 'x.csv').write_bytes(data)
    return str(tmp_path)


def test_encrypted_csv(tmp_path):
    r = random.Random(1)
    header = bytearray(r.randbytes(256) + bytes(1792))
    header[256:258] = (2048).to_bytes(2, 'little')
    body = b'\x81\x00' + r.randbytes(500)    # 0x81 0x00 is not valid cp932
    with pytest.raises(SystemExit, match='encrypted.*Aug 2026.*README'):
        PCText(make_dir(tmp_path, bytes(header) + body))


def test_undecodable_csv(tmp_path):
    with pytest.raises(SystemExit, match='x.csv: not cp932'):
        PCText(make_dir(tmp_path, b'\x81\x00'))


def test_cp932_csv(tmp_path):
    text = '"FFFFFFFF","00000010","0","\u3042\u3044","Hello"\r\n'
    pc = PCText(make_dir(tmp_path, text.encode('cp932')))
    assert pc.rows('x')[0][3:] == ['\u3042\u3044', 'Hello']

import lzma
import numpy as np
import pytest
from common import delta


def make(tmp_path, orig, new):
    x = (np.frombuffer(orig, np.uint8) ^ np.frombuffer(new, np.uint8)).tobytes()
    p = tmp_path / 'd.xz'
    p.write_bytes(lzma.compress(x))
    return str(p)


def test_apply_restores_new(tmp_path):
    orig = bytes(range(200)); new = bytes(reversed(range(200)))
    assert delta.apply(orig, make(tmp_path, orig, new)) == new


def test_identical_data_is_zero_delta(tmp_path):
    orig = b'same' * 50
    assert set(delta.load(make(tmp_path, orig, orig))) == {0}


def test_accepts_bytearray(tmp_path):
    orig = bytes(range(16)); new = bytes(16)
    assert delta.apply(bytearray(orig), make(tmp_path, orig, new)) == new


def test_wrong_length(tmp_path):
    p = make(tmp_path, b'abcd', b'wxyz')
    with pytest.raises(ValueError):
        delta.apply(b'abc', p)

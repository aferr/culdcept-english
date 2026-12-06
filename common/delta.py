"""Image patches: <name>.xz = lzma(original XOR new), applied to the original data from the user's disc.
Only the difference is shipped; without the original the delta is meaningless."""
import lzma
import numpy as np


def load(path):
    return lzma.decompress(open(path, 'rb').read())


def apply(orig, path):
    d = load(path)
    if len(d) != len(orig):
        raise ValueError('%s: delta length %d != original %d (wrong disc?)' % (path, len(d), len(orig)))
    return (np.frombuffer(bytes(orig), np.uint8) ^ np.frombuffer(d, np.uint8)).tobytes()

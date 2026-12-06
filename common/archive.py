"""Top-level game archive: CULDCEPT.DT0 (Saturn, big-endian) and CULDCEPT.DAT (PlayStation, little-endian).

Layout: a table of (offset, size) u32 pairs, the first offset equals the table length, then the entries
back to back, each starting on a 4-byte boundary. Entries are raw blobs; many are lh5 (type 08) or
sub-archives (see subarchive.py).
"""
import struct
from . import lh5


class Archive:
    def __init__(self, data, endian):
        """endian: '>' (Saturn) or '<' (PlayStation)"""
        self.fmt = endian + 'II'
        n = struct.unpack(endian + 'I', data[:4])[0] // 8
        table = [struct.unpack_from(self.fmt, data, i * 8) for i in range(n)]
        self.entries = [bytes(data[o:o + s]) for o, s in table]
        self.orig = list(self.entries)

    def __len__(self): return len(self.entries)
    def __getitem__(self, i): return self.entries[i]
    def __setitem__(self, i, blob): self.entries[i] = bytes(blob)

    def decoded(self, i):
        return lh5.decompress(self.entries[i])

    def changed(self):
        return self.entries != self.orig

    def pack(self):
        n = len(self.entries)
        out = bytearray(8 * n)
        for i, e in enumerate(self.entries):
            struct.pack_into(self.fmt, out, i * 8, len(out), len(e))
            out += e + bytes((-len(e)) % 4)
        return bytes(out)

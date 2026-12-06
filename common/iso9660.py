"""Root directory of an ISO 9660 volume (both games keep their files in the root)."""
import struct

SEC = 2048


def root_files(read):
    """read(lba, size) -> bytes. Returns (root lba, {name: (lba, size, record offset in the root directory)})."""
    pvd = read(16, SEC)
    root_lba, = struct.unpack('<I', pvd[158:162]); root_size, = struct.unpack('<I', pvd[166:170])
    root = read(root_lba, root_size); p = 0; files = {}
    while p < len(root):
        n = root[p]
        if n == 0: p = (p // SEC + 1) * SEC; continue
        name = root[p + 33:p + 33 + root[p + 32]]
        if name not in (b'\x00', b'\x01'):
            lba, = struct.unpack('<I', root[p + 2:p + 6]); size, = struct.unpack('<I', root[p + 10:p + 14])
            files[name.decode('ascii').split(';')[0]] = (lba, size, p)
        p += n
    return root_lba, files


def set_extent(buf, rec, lba=None, size=None):
    """update a directory record (both-endian fields) at offset rec of buf"""
    if lba is not None: struct.pack_into('<I', buf, rec + 2, lba); struct.pack_into('>I', buf, rec + 6, lba)
    if size is not None: struct.pack_into('<I', buf, rec + 10, size); struct.pack_into('>I', buf, rec + 14, size)

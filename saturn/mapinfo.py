"""DT0 082: map info records (even parts): u32 name_off(0x18), u32 desc_off, 4 x u32 values, name, desc."""
import struct
from .text import enc, pad_line_ends, enc_pair
def rebuild_all(parts, R, log=print):
    pairs = {}
    for i in range(0, len(R) - 1):
        if int(R[i][1], 16) == 0x18 and int(R[i + 1][1], 16) != 0x18:
            pairs[enc(R[i][3])] = (enc_pair(R[i][3], R[i][4]), enc_pair(R[i + 1][3], R[i + 1][4]))
    n = 0
    for k in range(0, len(parts), 2):
        p = parts[k]
        no, do = struct.unpack('>II', p[:8])
        if no != 0x18: continue
        name = p[no:p.index(b'\0', no)]
        if name not in pairs: log('mapinfo: no row for', name.decode('cp932', 'replace')); continue
        en_name, en_desc = pairs[name]
        nb = en_name + b'\0'; nb += bytes((-len(nb)) % 4)
        db = pad_line_ends(en_desc) + b'\0'; db += bytes((-len(db)) % 4)
        hdr = bytearray(p[:0x18]); struct.pack_into('>I', hdr, 4, 0x18 + len(nb))
        parts[k] = bytes(hdr) + nb + db; n += 1
    log(f'mapinfo: {n} records')
    return parts

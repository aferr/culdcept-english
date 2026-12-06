"""PlayStation: English Culdcept Expansion from the Japanese disc and the PC CSVs.

The single MODE2/2352 track is kept as raw sectors. SLPM_862.23 and CULDCEPT.DAT are rewritten in place;
sectors whose payload did not change are left untouched, the rest are re-encoded as Mode 2 Form 1. The EXE
may grow into the gap before the DAT (LBA 194), the DAT into the free sectors before CULDCEPT.MOV (LBA 16194).
"""
import hashlib, os, re, struct
import numpy as np
from common import cdsector, iso9660
from common.archive import Archive
from common.pctext import PCText, EXPECTED_SET_HASH
from . import images, insert, manual

SEC = 2048
JP_SHA1 = 'f00cd612247e743231b1677c18a03cb1819f47fd'
EXE, DAT = 'SLPM_862.23', 'CULDCEPT.DAT'


def _hash(path, algo):
    h = hashlib.new(algo)
    with open(path, 'rb') as f:
        for c in iter(lambda: f.read(1 << 24), b''): h.update(c)
    return h.hexdigest()


class Disc:
    def __init__(self, cue):
        m = re.search(r'FILE\s+"(.+?)"\s+BINARY', open(cue).read())
        if not m: raise SystemExit('cue: no FILE "x.bin" BINARY line')
        self.binpath = os.path.join(os.path.dirname(os.path.abspath(cue)), m.group(1))
        if os.path.getsize(self.binpath) % 2352: raise SystemExit('bin size is not a multiple of 2352 (not MODE2/2352?)')
        self.sec = np.fromfile(self.binpath, np.uint8).reshape(-1, 2352)
        if self.sec[16, 24:30].tobytes() != b'\x01CD001': raise SystemExit('no ISO 9660 volume at LBA 16')
        self.root_lba, self.files = iso9660.root_files(self.read)
        for n in (EXE, DAT, 'CULDCEPT.MOV'):
            if n not in self.files: raise SystemExit(f'{n} not found in the image; wrong disc?')
        self.orig_exe = self.read_file(EXE)
        self.exe = bytearray(self.orig_exe)
        self.dat = Archive(self.read_file(DAT), '<')
        self.log = []

    def read(self, lba, size):
        return self.sec[lba:lba + (size + SEC - 1) // SEC, 24:24 + SEC].tobytes()[:size]

    def read_file(self, name):
        lba, size, _ = self.files[name]; return self.read(lba, size)

    def _room(self, name):
        """sectors up to the next file"""
        lba = self.files[name][0]
        return min([l for l, _, _ in self.files.values() if l > lba] or [len(self.sec)]) - lba

    def put_file(self, name, data):
        lba, old_size, rec = self.files[name]; n = (len(data) + SEC - 1) // SEC
        if n > self._room(name):
            raise SystemExit(f'{name} grew to {len(data)} bytes, {(n - self._room(name)) * SEC} bytes past the next file')
        padded = np.frombuffer(bytes(data) + bytes(n * SEC - len(data)), np.uint8).reshape(n, SEC)
        submode = int(self.sec[lba, 18]) & 0x7E; first_sub = self.sec[lba, 16:20].copy()
        sub = np.tile(first_sub, (n, 1)); sub[:, 2] = submode; sub[-1, 2] = submode | 0x81   # end of record + file
        have = self.sec[lba:lba + n]
        same = (have[:, 24:24 + SEC] == padded).all(axis=1) & (have[:, 18] == sub[:, 2]) & ((have[:, 18] & 0x20) == 0)
        idx = np.nonzero(~same)[0]
        if len(idx): self.sec[lba + idx] = cdsector.encode_mode2_form1(padded[idx], lba + idx, sub[idx])
        old_n = (old_size + SEC - 1) // SEC
        if old_n > n:      # file shrank: zero the rest, without end-of-file flags
            k = np.arange(n, old_n); sb = np.tile(first_sub, (len(k), 1)); sb[:, 2] = submode
            self.sec[lba + k] = cdsector.encode_mode2_form1(np.zeros((len(k), SEC), np.uint8), lba + k, sb)
        if len(data) != old_size:
            dsec = self.root_lba + rec // SEC; d = bytearray(self.sec[dsec, 24:24 + SEC])
            iso9660.set_extent(d, rec % SEC, size=len(data))
            self.sec[dsec] = cdsector.encode_mode2_form1(np.frombuffer(bytes(d), np.uint8)[None], [dsec],
                                                         self.sec[dsec, 16:20].copy()[None])[0]
            self.files[name] = (lba, len(data), rec)

    def write(self, out_dir, name):
        if bytes(self.exe) != self.orig_exe: self.put_file(EXE, bytes(self.exe))
        if self.dat.changed(): self.put_file(DAT, self.dat.pack())
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, name + '.bin'); self.sec.tofile(path)
        open(os.path.join(out_dir, name + '.cue'), 'w', newline='\r\n').write(
            f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
        return path


def exe_word(b, addr, old, new):
    """replace one u32 code word of the EXE (RAM address), checking the original"""
    o = addr - 0x80010000 + 0x800
    if struct.unpack_from('<I', b.exe, o)[0] != old: raise SystemExit('EXE code at %08x is not the expected %08x' % (addr, old))
    struct.pack_into('<I', b.exe, o, new)


def build(cue, pc_dir, out, name):
    b = Disc(cue)
    sha1 = _hash(b.binpath, 'sha1')
    print('Japanese bin sha1', sha1, '' if sha1 == JP_SHA1 else '(expected %s: unsupported disc)' % JP_SHA1, flush=True)
    pc = PCText(pc_dir)
    h = pc.set_hash()
    print('PC CSV set hash', h, '' if h == EXPECTED_SET_HASH else '(expected %s: output will differ)' % EXPECTED_SET_HASH, flush=True)
    try:
        images.apply(b)
        manual.apply(b)
        insert.apply(b, pc)
        # sprintf '%Nzs' pads with full-width spaces in a loop stepping 2 bytes that ends on '!=': an odd-length
        # ASCII string never ends it and the console hangs (card spoils screen). Fall through to the 1-byte loop.
        exe_word(b, 0x80028E44, 0x14200007, 0)
        b.log.append('code fix: %zs pads with ASCII spaces')
        images.apply(b, late=True)
    finally:
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, 'build.log'), 'w', encoding='utf-8').write('\n'.join(b.log) + '\n')
    path = b.write(out, name)
    sha = _hash(path, 'sha256')
    print('wrote', path)
    print('Output sha256', sha)
    return sha

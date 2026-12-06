"""Saturn disc image: cue sheet, Track 1 (MODE1/2352) <-> 2048-byte ISO, cue for the output."""
import hashlib, os, re, shutil

REV_A_TRACK1_SHA1 = '82003c2bf26d23f8824f8934ce5ca9ae403f0043'


def parse_cue(cue):
    """-> [(track file path, track type)] in cue order"""
    base = os.path.dirname(os.path.abspath(cue)); out = []; cur = None
    for line in open(cue, encoding='utf-8', errors='replace'):
        m = re.match(r'\s*FILE\s+"(.+)"\s+BINARY', line)
        if m: cur = os.path.join(base, m.group(1))
        m = re.match(r'\s*TRACK\s+(\d+)\s+(\S+)', line)
        if m and cur: out.append((cur, m.group(2)))
    return out


def read_track1(cue):
    """-> (ISO bytes, 2048 per sector; sha1 of the Track 1 file)"""
    tracks = parse_cue(cue)
    if not tracks or tracks[0][1] != 'MODE1/2352': raise SystemExit('first track of the cue is not MODE1/2352')
    sha = hashlib.sha1(); out = bytearray()
    with open(tracks[0][0], 'rb') as f:
        for chunk in iter(lambda: f.read(2352 * 4096), b''):
            if len(chunk) % 2352: raise SystemExit('Track 1 size is not a multiple of 2352')
            sha.update(chunk)
            for i in range(0, len(chunk), 2352):
                if chunk[i + 15] != 1: raise SystemExit('Track 1 has a non-Mode1 sector')
                out += chunk[i + 16:i + 2064]
    return out, sha.hexdigest()


def write_other_tracks(cue, out_dir, title, link=False):
    """copy (or symlink) tracks 2.. next to the new Track 1 and write the renamed cue"""
    text = open(cue, encoding='utf-8', errors='replace').read()
    for t, (src, _) in enumerate(parse_cue(cue), 1):
        dst = f'{title} (Track {t}).bin'
        text = text.replace('"' + os.path.basename(src) + '"', '"' + dst + '"')
        if t == 1: continue
        d = os.path.join(out_dir, dst)
        if os.path.lexists(d): os.remove(d)
        if link: os.symlink(os.path.abspath(src), d)
        else: shutil.copyfile(src, d)
    open(os.path.join(out_dir, f'{title}.cue'), 'w').write(text)

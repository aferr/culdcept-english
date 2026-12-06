"""Build an English Culdcept disc image from your own files.

  python build.py saturn --cue "Culdcept (Japan) (Rev A) (10M).cue" --pc-dir "Culdcept The First" [out]
  python build.py psx --cue "Culdcept - Expansion (Japan).cue" --pc-dir "Culdcept The First" [out]
"""
import argparse, sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='console', required=True)
    s = sub.add_parser('saturn', help='Culdcept (Saturn, Japan, Rev A)')
    s.add_argument('--cue', '--revA-cue', dest='cue', required=True, help='cue sheet of the Rev A image')
    s.add_argument('--link-tracks', action='store_true', help='symlink audio tracks 2-4 instead of copying them')
    p = sub.add_parser('psx', help='Culdcept Expansion (PlayStation, Japan)')
    p.add_argument('--cue', '--jp-cue', dest='cue', required=True, help='cue sheet of the Japanese image')
    p.add_argument('--name', default='Culdcept Expansion (English)', help='output file name without extension')
    for x in (s, p):
        x.add_argument('--pc-dir', required=True, help='Culdcept The First install folder (contains CSV/en, CSV/jp)')
        x.add_argument('out', nargs='?', default='out', help='output folder (default: out)')
    a = ap.parse_args()
    if a.console == 'saturn':
        from saturn.build import build
        build(a.cue, a.pc_dir, a.out, a.link_tracks)
    else:
        from psx.build import build
        build(a.cue, a.pc_dir, a.out, a.name)


if __name__ == '__main__':
    sys.exit(main())

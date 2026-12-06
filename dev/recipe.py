"""Convert hand-fitted text to and from recipes (see common/pctext.py).

  python dev/recipe.py --pc-dir DIR encode 'text'     -> recipe
  python dev/recipe.py --pc-dir DIR decode 'recipe'   -> text

Text arguments use \\n for newlines. Runs of MIN_REF or more characters that occur in the English column
of the PC CSVs become references; the rest stays literal (and so holds no PC run of MIN_REF characters).
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common.pctext import PCText

MIN_REF = 12
KEY = 4       # shortest possible reference


class Encoder:
    def __init__(self, pc):
        self.cells = []
        for name in pc.names():
            stem = name[:-4]
            for row, r in enumerate(pc.records(stem)):
                if len(r) >= 5 and r[4]: self.cells.append((stem, row, r[4]))
        self.index = {}
        for c, (_, _, t) in enumerate(self.cells):
            for i in range(len(t) - KEY + 1):
                self.index.setdefault(t[i:i + KEY], []).append((c, i))

    def longest(self, s, i):
        """-> (length, cell, pos) of the longest PC run starting at s[i]"""
        best = (0, None, 0)
        for c, p in self.index.get(s[i:i + KEY], ()):
            t = self.cells[c][2]; n = KEY
            while i + n < len(s) and p + n < len(t) and s[i + n] == t[p + n]: n += 1
            if n > best[0]: best = (n, c, p)
        return best

    def max_run(self, s):
        return max((self.longest(s, i)[0] for i in range(len(s))), default=0)

    def encode(self, s, min_ref=MIN_REF):
        out = []; i = 0
        while i < len(s):
            n, c, p = self.longest(s, i)
            if n >= min_ref:
                stem, row, _ = self.cells[c]
                out.append('{%s:%d:%d:%d}' % (stem, row, p, n)); i += n
            else:
                out.append(s[i].replace('{', '{{').replace('}', '}}')); i += 1
        return ''.join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pc-dir', required=True)
    ap.add_argument('mode', choices=('encode', 'decode'))
    ap.add_argument('text')
    a = ap.parse_args()
    pc = PCText(a.pc_dir)
    s = a.text.replace('\\n', '\n')
    r = Encoder(pc).encode(s) if a.mode == 'encode' else pc.resolve(s)
    print(r.replace('\n', '\\n'))


if __name__ == '__main__':
    main()

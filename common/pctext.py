"""Text of the user's "Culdcept The First" (PC) install: CSV/en/*.csv and CSV/jp/*.csv, cp932.

Rows: "FFFFFFFF","<hex offset>","0","<Japanese>","<English>". Text uses the symbol notation of
textcodes.py. Nothing read here is stored in the repository.

Fitted strings
--------------
Hand-fitted English (re-wrapped or shortened PC lines) is stored as a recipe instead of a copy of the PC
text: literal text plus references {file:row:start:length} into the English column of the user's CSV
(file = CSV name without .csv, row = 0-based record number). Literal braces are written {{ and }}.
dev/recipe.py converts between plain text and recipes.
"""
import csv, glob, hashlib, io, os, re

# sha256 over 'name:sha256(utf-8 text)' lines of the CSV set the patches were made with
EXPECTED_SET_HASH = '1ac0cef855ae9f93fda067ebadd111d86dbb93c9ae9b281844fff123f837da31'

_REF = re.compile(r'\{([^{}:]+):(\d+):(\d+):(\d+)\}|\{\{|\}\}')


def _decode(data, path):
    try:
        return data.decode('cp932')
    except UnicodeDecodeError:
        pass
    # encrypted CSV (Steam update of Aug 2026): 2048-byte header, 0x0800 at offset 256
    if len(data) > 2048 and int.from_bytes(data[256:258], 'little') == 2048:
        raise SystemExit(f'{path} is encrypted. The Steam update of Aug 2026 stores the text encrypted, '
                         'which this builder cannot read. Use the Jul 30, 2026 launch build of Culdcept '
                         'The First instead (see "Which Culdcept The First build" in the README).')
    raise SystemExit(f'{path}: not cp932 text')


class PCText:
    def __init__(self, pc_dir):
        self.files = {}           # 'name.csv' -> decoded text (en/ first, then jp/, like a merged folder)
        for sub in ('en', 'jp'):
            for fn in sorted(glob.glob(os.path.join(pc_dir, 'CSV', sub, '*.csv'))):
                self.files[os.path.basename(fn)] = _decode(open(fn, 'rb').read(), fn)
        if not self.files:
            raise SystemExit(f'no CSV files found under {pc_dir}/CSV/en and CSV/jp')
        self._records = {}

    def set_hash(self):
        h = hashlib.sha256()
        for name in sorted(self.files):
            h.update(f'{name}:{hashlib.sha256(self.files[name].encode("utf-8")).hexdigest()}\n'.encode())
        return h.hexdigest()

    def names(self):
        return sorted(self.files)

    def records(self, stem):
        """all CSV records of a file (line ends normalised to \\n)"""
        if stem not in self._records:
            t = self.files[stem + '.csv'].replace('\r\n', '\n').replace('\r', '\n')
            self._records[stem] = list(csv.reader(io.StringIO(t)))
        return self._records[stem]

    def raw_records(self, stem):
        """records parsed without newline translation (cells may contain \\r)"""
        return list(csv.reader(io.StringIO(self.files[stem + '.csv'], newline='')))

    def rows(self, stem):
        """text rows: at least 5 fields and a hex offset in field 1"""
        return [r for r in self.records(stem) if len(r) >= 5 and re.fullmatch('[0-9A-Fa-f]+', r[1])]

    def resolve(self, recipe):
        """recipe (see module docstring) -> text"""
        def sub(m):
            if m.group(0) == '{{': return '{'
            if m.group(0) == '}}': return '}'
            stem, row, start, n = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
            cell = self.records(stem)[row][4]
            if start + n > len(cell): raise SystemExit(f'PC text reference {m.group(0)} is out of range: different PC files?')
            return cell[start:start + n]
        return _REF.sub(sub, recipe)


def text_key(s):
    """short hash key of a game string (used instead of storing the Japanese text)"""
    return 'h:' + hashlib.sha256(s.encode('utf-8')).hexdigest()[:20]

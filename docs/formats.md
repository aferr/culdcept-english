# Formats shared by both consoles

Module docstrings carry the details; this is the overview.

## lh5 blobs (common/lh5.py)

Type byte 0x08, then a big-endian u16 size. If bit 15 is set the size is `(byte3 << 15) | (v & 0x7FFF)`
and the header is 4 bytes. The payload is LHA -lh5- (8 KB window). The encoder is our own
(package-merge Huffman lengths, lazy LZ77); `tune=True` also tries smaller blocks when a blob must not grow.

## Top-level archive (common/archive.py)

Saturn `CULDCEPT.DT0` (big-endian, 230 entries) and PlayStation `CULDCEPT.DAT` (little-endian, 319
entries): a table of (u32 offset, u32 size), first offset = 8 x count, entries back to back, each padded to
4 bytes. Rebuilding with that rule reproduces both originals.

## Sub-archives (common/subarchive.py)

3-byte big-endian offsets, first offset = table length, sometimes padded. Parts may be lh5. Rebuilds keep
the original table padding and 4-byte part alignment where the original had it.

## Script streams (common/script.py)

Battle quotes and help. A u16 offset table, then a byte stream of text runs, commands `10 OP A`
(operand threshold 0xF0, 0xEF for PlayStation help), gotos `04` and NUL. Re-assembly moves the jump and
table targets; `verify()` checks that the new stream has the same command sequence as the old one.

## Text notation (common/textcodes.py)

Shift-JIS with one-byte control codes, written as the circled numbers the PC CSVs use. `\xNN` is a raw
byte. `sanitize()` fits the PC control codes to the console string (drops PC-only codes, keeps speaker and
scene prefixes).

## References into the PC text (common/pctext.py)

`{stem:row:start:length}` is replaced by `length` characters from `start` of the English column of record
`row` (0-based, after newline normalisation) of `CSV/en/<stem>.csv`. `{{` and `}}` are literal braces.
Japanese strings are keyed by `text_key()`, a truncated sha256 of the string.

## CD sectors (common/cdsector.py, common/iso9660.py)

Mode 1 (Saturn) and Mode 2 Form 1 (PlayStation) EDC and Reed-Solomon P/Q parity. Only the root directory
is read; file records are updated in place when a file changes size.

# Saturn notes

Input: Culdcept (Japan) Rev A. Track 1 is MODE1/2352; tracks 2-4 are audio and are copied.

| File | Contents |
|---|---|
| CULDCEPT.BIN | SH-2 main program, loaded at 0x06004000 |
| CULDCEPT.DT0 | 230 entries, 30,599,652 bytes; the rebuilt DT0 must fit its original extent |

| DT0 | Contents | Module |
|---|---|---|
| 0-2 | code overlays at 0x06030000, string pointers in SH-2 literal pools | insert.py, leftover.py |
| 3 | card records (even parts, lh5) and art | cards.py |
| 52-62, 68 | battle-quote and tutorial script streams | script.py |
| 69 | resident UI archive (261 parts, fixed address, must keep its size) | images.py, cardtab.py, spelldesc.py |
| 70 | story dialogue, u16 offset table | strtab.py |
| 71 | help script, must not grow | build.py |
| 72-81 | per-map bundles: banners (part 5), area names (076 part 4) | images.py, build.py |
| 82 | map info texts | mapinfo.py |
| 83 | chapter title cards | images.py |
| 161 | defeat screen | images.py |
| 167-229 | manual pages, 352x448 RGB555 cells | manual.py |

Type-07 blobs are byte-pair encoded (decoder at 0x060062DE); bpe.py decodes them and they are stored back as lh5.

## Proportional ASCII (fontpatch.py)

The game draws ASCII as 12x12 glyphs (font at 0x060120AC, code table 0x0600764C) on a fixed pitch. The
patch hooks the character fetch at 0x060075FC to latch each glyph's width and wraps the draw routines
behind the vtable slots 0x06027A44 and 0x06027AC0, so the cursor advances by the glyph width. The
width table and new code go into unused space of CULDCEPT.BIN. Because each glyph still covers a 10-pixel
cell, runs ending in a narrow glyph are closed with 0x7F (text.py).

## Hand-fitted strings

`fixes.py` holds the strings the PC text could not supply as-is: shorter labels, line breaks for the
two-line hint box, the general help page, device and opponent names inside binary records. PC-derived
parts are references; binary records are checked against a hash before they are overwritten.

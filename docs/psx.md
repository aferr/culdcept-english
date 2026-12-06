# PlayStation notes

Input: Culdcept Expansion (Japan), SLPM-86223, one MODE2/2352 track.

| File | LBA | Contents |
|---|---|---|
| SLPM_862.23 | 24 | PS-X EXE, loaded at 0x80010000; may grow up to LBA 194 |
| CULDCEPT.DAT | 194 | 319 entries, little-endian table; may grow into the free sectors before LBA 16194 |
| CULDCEPT.MOV | 16194 | movies, untouched |

Entry 318 of the DAT is never modified. Unchanged sectors are kept byte for byte; changed ones get new
Mode 2 Form 1 EDC/ECC with the original subheader.

| DAT | Contents | Module |
|---|---|---|
| EXE | ~270 strings at 0x80046230-, in place | insert.py |
| 0, 1 | code overlays at 0x80080000; strings relocated through pointers and lui/addiu pairs | insert.py, mipsref.py |
| 3 | card records (even parts, lh5), little-endian header | insert.py |
| 71-89 | battle-quote script streams (part 2 of each bundle) | insert.py |
| 90 | resident UI: card names (part 5), spells (part 14), pause tiles (parts 6, 7); parts keep their size | insert.py, images.py |
| 93 | menu tiles | images.py |
| 95 | story dialogue, u16 offset table | insert.py |
| 96 | help script (command threshold 0xEF) | insert.py |
| 98-108 | map banners (part 5) | images.py |
| 110 | map info texts, in place | insert.py |
| 111 | chapter title cards (u16 table) | images.py |
| 189, 192 | defeat screen, main menu words | images.py |
| 194-275 | manual pages, MDEC frames | manual.py |
| 276 | gallery captions, u16 offset table | insert.py |

## Translation table (table.py)

Every Japanese string is found by scanning the regions above and matched to a PC CSV row by its
Japanese text. Strings with no exact match take their English from `data/new.tsv` (keyed by `text_key`):
our own English, `@pc` (English of the closest PC row) or `@adapt` (an edited PC text). `data/fit.tsv`
replaces the English of a row where it does not fit its slot. The fixed-pitch font fits about 28
characters per dialogue line; textfit.py wraps and checks that control codes and printf specifiers match
the Japanese.

## Code fix

0x80028E44: `bne` 0x14200007 replaced by `nop`. The `%Nzs` padding loop steps two bytes and stops on
`!=`, so an odd-length ASCII string never ended it and the console hung on the card spoils screen.

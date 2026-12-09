# Culdcept English patch builder

Builds an English disc image of either

- **Saturn**: Culdcept (Japan) (Rev A), or
- **PlayStation**: Culdcept Expansion (Japan)

from your own disc image and your own copy of Culdcept The First (Windows, Steam launch build, see below). The English text is read
from the PC version's `CSV/en` and `CSV/jp` folders at build time.

## Notice

This is an unofficial fan translation. It is not affiliated with or endorsed by
OmiyaSoft or any publisher of Culdcept. Culdcept and related names are
trademarks of their respective owners.

The repository contains no game data, text or art. The English images are
stored only as differences against the originals on your disc
(`*/assets/deltas`), and the English adapted from Culdcept The First is stored
as references into your own copy. Both are useless without your copies of
the games. To use it you need your own legally obtained copy of the game disc
and of Culdcept The First. Do not distribute patched images.

## Inputs

| Input | Check |
|---|---|
| Saturn Rev A cue + 4 bins, Track 1 MODE1/2352 | Track 1 sha1 `82003c2bf26d23f8824f8934ce5ca9ae403f0043`, 273,264,768 bytes |
| PlayStation cue + 1 bin, MODE2/2352 | bin sha1 `f00cd612247e743231b1677c18a03cb1819f47fd` |
| Culdcept The First launch build (25 CSVs) | set hash `1ac0cef855ae9f93fda067ebadd111d86dbb93c9ae9b281844fff123f837da31` |

The build prints both input hashes first and warns if they differ. The set hash
is the sha256 of the lines `name.csv:sha256(utf8 content)\n`, sorted by name,
over the 25 CSVs (decoded from cp932).

## Which Culdcept The First build

The builder needs the launch build (Jul 30, 2026; Steam app 3825600, depot 3825601, manifest
`6780721950993767434`). The Aug 2026 update (Steam build 24729591) stores the CSV text encrypted. The builder
cannot read it and stops with a message. If you own the game on Steam you can still download the launch
build:

- Steam client: open `steam://open/console` and run

      download_depot 3825600 3825601 6780721950993767434

  The files land in `<Steam>/steamapps/content/app_3825600/depot_3825601/`, typically
  `C:\Program Files (x86)\Steam\steamapps\content\...` on Windows and
  `~/.local/share/Steam/ubuntu12_32/steamapps/content/...` on Linux.
- [DepotDownloader](https://github.com/SteamRE/DepotDownloader) (open source):

      DepotDownloader -app 3825600 -depot 3825601 -manifest 6780721950993767434 -qr -dir <dir>

  `-qr` logs in by scanning a QR code with the Steam mobile app.

Pass that folder as `--pc-dir`. The build prints the set hash of the PC CSVs; it should match the table above.

## Requirements

Python 3.10 or later and numpy. Free disk: about 1 GB (Saturn) or 2 GB (PlayStation). About 2 GB RAM.

    python3 -m venv venv
    venv/bin/pip install -r requirements.txt

## Build

    venv/bin/python build.py saturn --cue "/path/Culdcept (Japan) (Rev A) (10M).cue" --pc-dir "/path/Culdcept The First" out
    venv/bin/python build.py psx --cue "/path/Culdcept - Expansion (Japan).cue" --pc-dir "/path/Culdcept The First" out

Saturn writes `Culdcept (English).cue`, the patched Track 1 and copies of audio tracks 2-4
(`--link-tracks` symlinks them instead). PlayStation writes `Culdcept Expansion (English).cue` and `.bin`
(`--name` changes the file name). Both write `build.log`. A build takes one to three minutes.

Expected output with the inputs above:

| Output | sha256 |
|---|---|
| Saturn Track 1 (273,264,768 bytes) | `6ea08ee5616d89fb86392fc7bba2f2d1023c54083518ab5301f7989184bda173` |
| PlayStation bin | `380d12fda5481d120dbfb5f4a5f745c1f3d2cb45090a009850bfc2ff0dad67f1` |

If the output differs, check the two input hashes first.

## What is in the repository

- `build.py`: entry point.
- `common/`: code shared by both consoles: lh5 compression, the DT0/DAT archive and its sub-archives,
  script streams, the text notation, ISO 9660 and CD sector EDC/ECC, access to the PC CSVs.
- `saturn/`, `psx/`: console-specific patching.
- `*/assets/deltas/*.xz`: English art. Each file is the lzma-compressed XOR of the new bitmap (or, for the
  PlayStation manual, the MDEC coefficient levels) against the original read from your disc. They are
  useless without the original image.
- `saturn/fixes.py`, `psx/data/*.tsv`: hand-fitted English. Where it is adapted from the PC text it is stored
  as references into your CSVs (`{file:row:start:length}`, see `common/pctext.py`), so the repository holds
  only our edits. Japanese strings are identified by offset and hash, never stored.
- `dev/recipe.py`: helper to write such references.
- `tests/`: unit tests (synthetic data) and input tests (hash and text fit, skipped without your files); see
  `CONTRIBUTING.md`.
- `docs/`: format notes and addresses.

## Known limitations

Both:

- Name entry keeps the original Japanese character grid. Scroll down past the kana to reach the English letters.
- Movie text is Japanese (opening, story prologue, captions, staff roll).
- Manual pages are re-lettered bitmaps. A few small captions inside screenshots stay Japanese.

Saturn:

- A stray character can appear after some numbers (for example "300s"). The Japanese game does this too.
- Story mode was tested through the first match and the start of chapter 2.
- Image-only screens (story prologue slides, attract-mode character profiles) are Japanese. The manual
  text is a translation of the Saturn manual, not the PC one.

PlayStation:

- Fixed-width font: about 28 characters per dialogue line and 14 in the card info panel. Some labels are
  abbreviated.
- Some manual pages show faint residue where Japanese lettering was removed.
- Opponent quotes were seen in game for four opponents only; two-player card trading was not seen in game;
  chapter 2-10 title cards and the defeat screen were checked as decoded images only.
- Card names without a PC equivalent are our own translation.
- Tested in Beetle/Mednafen PSX only.

## License

Our code and patch data are under the MIT license (`LICENSE`). It does not cover the games, the PC text,
or any image built from them.

## Credits

English text: Culdcept The First (Windows), read from your copy. Saturn and
PlayStation patching, PlayStation-only translations, image and manual
re-lettering: Andrew Ferraiuolo.

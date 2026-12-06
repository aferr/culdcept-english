# Contributing

## No game data

The project can only be published because it contains nothing from the games. Pull requests that add any of
the following will be closed:

- Japanese text, text from the Culdcept The First CSVs, or other game text;
- images, fonts, disc data, executables, savestates, BIOS files or memory dumps;
- patched images or patches made from them (xdelta, IPS, BPS);
- game screenshots in the repository. Put screenshots in the pull request conversation instead.

New or changed art goes in as a delta against the original from your disc (`common/delta.make`). English
adapted from the PC text goes in as a recipe (below). Tests use synthetic data or read your own files at test
time.

## Tests

    pip install -r requirements.txt -r requirements-dev.txt
    python -m pytest tests

The unit tests use synthetic data and run in a few seconds. The input tests need your own files and skip
without them:

    export CULDCEPT_SATURN_CUE="/path/Culdcept (Japan) (Rev A) (10M).cue"
    export CULDCEPT_PSX_CUE="/path/Culdcept - Expansion (Japan).cue"
    export CULDCEPT_PC_DIR="/path/Culdcept The First"
    python -m pytest tests/test_inputs.py

They build each console into a temporary folder, compare the sha256 with the README (`tests/expected.py`)
and delete the output. Free disk: about 2 GB. A run takes a few minutes.

## Changes

- A change that is not meant to alter the output must keep both hashes. If output changes on purpose, update
  `tests/expected.py` and the README table in the same commit.
- Changes to visible text must pass the fit check (`test_saturn_text_fit`, `test_psx_text_fit`: byte budget,
  line width, lines per page, no leftover PC markup). Put an emulator screenshot of the changed text in the
  pull request.
- Hand-fitted English is stored as a recipe: literal text plus `{file:row:start:length}` references into the
  PC CSVs, so the repository holds only our edits (see `common/pctext.py`). `python dev/recipe.py --pc-dir DIR
  encode 'text'` writes one, `decode` reads one. Japanese strings are keyed by offset and hash.
- Keep code and comments short and plain, in the style of the existing files.

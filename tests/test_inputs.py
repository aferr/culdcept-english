"""Tests that need your own files. Set CULDCEPT_SATURN_CUE, CULDCEPT_PSX_CUE and CULDCEPT_PC_DIR; without
them these tests are skipped. Builds go to a temporary folder that is deleted right after hashing."""
import glob, hashlib, os, shutil, subprocess, sys
import pytest
import expected, fitcheck

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SATURN_CUE = os.environ.get('CULDCEPT_SATURN_CUE')
PSX_CUE = os.environ.get('CULDCEPT_PSX_CUE')
PC_DIR = os.environ.get('CULDCEPT_PC_DIR')

need_saturn = pytest.mark.skipif(not (SATURN_CUE and PC_DIR), reason='CULDCEPT_SATURN_CUE / CULDCEPT_PC_DIR not set')
need_psx = pytest.mark.skipif(not (PSX_CUE and PC_DIR), reason='CULDCEPT_PSX_CUE / CULDCEPT_PC_DIR not set')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for c in iter(lambda: f.read(1 << 24), b''): h.update(c)
    return h.hexdigest()


def build(console, cue, tmp_path_factory, extra=()):
    """run build.py, return (sha256 of the main output, build.log); the output is deleted"""
    out = str(tmp_path_factory.mktemp(console))
    try:
        subprocess.run([sys.executable, os.path.join(ROOT, 'build.py'), console, '--cue', cue, '--pc-dir', PC_DIR, *extra, out],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        main = glob.glob(os.path.join(out, '*Track 1*.bin' if console == 'saturn' else '*.bin'))
        assert len(main) == 1, main
        return sha256(main[0]), open(os.path.join(out, 'build.log'), encoding='utf-8').read()
    finally:
        shutil.rmtree(out, ignore_errors=True)


@pytest.fixture(scope='session')
def saturn_build(tmp_path_factory):
    return build('saturn', SATURN_CUE, tmp_path_factory, ('--link-tracks',))


@pytest.fixture(scope='session')
def psx_build(tmp_path_factory):
    return build('psx', PSX_CUE, tmp_path_factory)


@need_saturn
def test_saturn_hash(saturn_build):
    assert saturn_build[0] == expected.SATURN_TRACK1_SHA256


@need_psx
def test_psx_hash(psx_build):
    assert psx_build[0] == expected.PSX_BIN_SHA256


@need_saturn
def test_saturn_text_fit(saturn_build):
    problems = fitcheck.saturn_problems(SATURN_CUE, PC_DIR, saturn_build[1])
    assert not problems, '\n'.join(problems[:40])


@need_psx
def test_psx_text_fit():
    problems = fitcheck.psx_problems(PSX_CUE, PC_DIR)
    assert not problems, '\n'.join(problems[:40])

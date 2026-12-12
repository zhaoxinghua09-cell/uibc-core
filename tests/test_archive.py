"""The exit archive has to be checkable by someone who does not have us.

Same tree, same bytes; every file listed; one flipped byte caught.
"""

import os
import zipfile

from uibc_core import archive

HEAD = "# pkg\n"


def _pkg(tmp_path, name="pkg"):
    root = tmp_path / name
    (root / "evidence" / "files").mkdir(parents=True)
    (root / "manifest.json").write_text('{"a": 1}\n', encoding="utf-8")
    (root / "evidence" / "files" / "log.txt").write_text("one\ntwo\n",
                                                        encoding="utf-8")
    return str(root)


def test_same_tree_same_bytes(tmp_path):
    pkg = _pkg(tmp_path)
    one = archive.build(pkg, str(tmp_path / "one.zip"))
    two = archive.build(pkg, str(tmp_path / "two.zip"))
    assert one["digest"] == two["digest"]
    assert one["files"] == 2


def test_the_archive_says_what_it_is(tmp_path):
    pkg = _pkg(tmp_path)
    out = str(tmp_path / "a.zip")
    archive.build(pkg, out)
    with zipfile.ZipFile(out) as zf:
        names = set(zf.namelist())
        readme = zf.read("README.txt").decode("utf-8")
        sums = zf.read("SHA256SUMS").decode("utf-8")
    assert {"README.txt", "SHA256SUMS"} <= names
    assert "pkg/manifest.json" in sums and "pkg/evidence/files/log.txt" in sums
    # the instructions have to be readable without a renderer
    assert readme.startswith("UIBC package archive")
    assert "sha256sum -c SHA256SUMS" in readme


def test_a_flipped_byte_inside_the_archive_is_caught(tmp_path):
    pkg = _pkg(tmp_path)
    out = str(tmp_path / "a.zip")
    archive.build(pkg, out)
    assert archive.verify(out) == []
    # rewrite the archive with one evidence byte changed and the sums left alone
    with zipfile.ZipFile(out) as zf:
        items = [(i, zf.read(i.filename)) for i in zf.infolist()]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for info, data in items:
            if info.filename.endswith("log.txt"):
                data = b"X" + data[1:]
            zf.writestr(info, data)
    problems = archive.verify(out)
    assert any("digest does not match" in p for p in problems)


def test_an_unlisted_file_is_a_problem(tmp_path):
    pkg = _pkg(tmp_path)
    out = str(tmp_path / "a.zip")
    archive.build(pkg, out)
    with zipfile.ZipFile(out, "a") as zf:
        zf.writestr("extra.txt", "smuggled\n")
    problems = archive.verify(out)
    assert any("present but not listed" in p for p in problems)


def test_cli_check_exits_by_the_archive(tmp_path):
    import subprocess
    import sys

    pkg = _pkg(tmp_path)
    out = str(tmp_path / "a.zip")
    archive.build(pkg, out)
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ok = subprocess.run([sys.executable, "-m", "uibc_core.cli", "archive", pkg,
                         "-o", out, "--check"], cwd=repo, capture_output=True,
                        text=True)
    assert ok.returncode == 0, ok.stderr
    with zipfile.ZipFile(out) as zf:
        items = [(i, zf.read(i.filename)) for i in zf.infolist()]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for info, data in items:
            if info.filename.endswith("log.txt"):
                data = data.replace(b"one", b"won")
            zf.writestr(info, data)
    bad = subprocess.run([sys.executable, "-m", "uibc_core.cli", "archive", pkg,
                          "-o", out, "--check"], cwd=repo, capture_output=True,
                         text=True)
    assert bad.returncode != 0
"""The CI gate has to be able to say no. These tests make it say no."""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import repro_gate  # noqa: E402


def _fake_build(root: pathlib.Path) -> pathlib.Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "uibc_core-0.5.9-py3-none-any.whl").write_bytes(b"PK\x03\x04" + bytes(range(64)))
    (root / "uibc_core-0.5.9.tar.gz").write_bytes(b"\x1f\x8b" + bytes(range(64)))
    return root


def test_self_test_notices_a_flipped_byte(tmp_path, capsys):
    build = _fake_build(tmp_path / "b1")
    assert repro_gate.self_test(build) == 0
    out = capsys.readouterr().out
    assert "as it should" in out


def test_self_test_does_not_compare_a_directory_with_itself(tmp_path):
    # The first version of self_test did exactly that and passed on a broken file.
    build = _fake_build(tmp_path / "b1")
    mutated = sorted(p.name for p in build.iterdir())[0]  # the self-test breaks the first one
    before = (build / mutated).read_bytes()
    assert repro_gate.self_test(build) == 0
    assert (build / mutated).read_bytes() != before
    untouched = tmp_path / "b1-untouched"
    assert untouched.is_dir(), "the self-test must keep an unmodified copy to compare against"
    assert (untouched / mutated).read_bytes() == before


def test_self_test_refuses_an_empty_build(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert repro_gate.self_test(empty) == 3
    assert "cannot run" in capsys.readouterr().out


def test_expect_matches(tmp_path):
    build = _fake_build(tmp_path / "b1")
    import repro_build as rb
    hashes = {p.name: rb.sha(p) for p in sorted(build.iterdir())}
    pin = tmp_path / "pin.json"
    pin.write_text(json.dumps({"sha256": hashes}), encoding="utf-8")
    assert repro_gate.check_expect({"sha256": hashes}, pin) == 0


def test_expect_catches_a_drifted_pin(tmp_path, capsys):
    build = _fake_build(tmp_path / "b1")
    import repro_build as rb
    hashes = {p.name: rb.sha(p) for p in sorted(build.iterdir())}
    pin = tmp_path / "pin.json"
    pin.write_text(json.dumps({"sha256": {"uibc_core-0.5.9.tar.gz": "0" * 64}}), encoding="utf-8")
    assert repro_gate.check_expect({"sha256": hashes}, pin) == 1
    assert "pinned as" in capsys.readouterr().out


def test_expect_absent_is_not_a_pass_claim(tmp_path, capsys):
    assert repro_gate.check_expect({"sha256": {}}, tmp_path / "nope.json") == 0
    assert "nothing to compare against" in capsys.readouterr().out


def test_pristine_tree_drops_build_leftovers(tmp_path):
    src = tmp_path / "src"
    (src / "pkg").mkdir(parents=True)
    (src / "pkg" / "a.py").write_text("x = 1\n")
    (src / "build").mkdir()
    (src / "build" / "junk.txt").write_text("leftover")
    (src / "pkg.egg-info").mkdir()
    (src / "pkg.egg-info" / "PKG-INFO").write_text("stale")
    dest = tmp_path / "tree"
    how = repro_gate.pristine_tree(src, dest)
    assert (dest / "pkg" / "a.py").is_file()
    assert not (dest / "build").exists()
    assert not (dest / "pkg.egg-info").exists()
    assert how.startswith("git archive") or how.startswith("working tree copy")

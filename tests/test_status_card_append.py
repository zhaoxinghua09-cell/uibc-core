"""Two status cards are one file, or they are a rumour.

Round 99's delivery compared the two copies by reading two hashes and eyeballing
them. Round 100 makes that machine-checked: `tools/status_card_append.py` appends
the same bytes to both, refuses when the pair has already drifted, and prints the
shared sha256. These tests pin the refusals, because the refusals are the point -
a helper that appends regardless would make drift invisible instead of loud.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "status_card_append.py")


def _pair(tmp_path, left_body, right_body):
    left = os.path.join(str(tmp_path), "a.md")
    right = os.path.join(str(tmp_path), "b.md")
    open(left, "w", encoding="utf-8").write(left_body)
    open(right, "w", encoding="utf-8").write(right_body)
    return left, right


def _entry(tmp_path, body):
    path = os.path.join(str(tmp_path), "entry.md")
    open(path, "w", encoding="utf-8").write(body)
    return path


def _run(*args):
    proc = subprocess.run([sys.executable, TOOL] + list(args),
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout


def test_an_identical_pair_takes_the_same_bytes(tmp_path):
    left, right = _pair(tmp_path, "# card\n\n- one\n", "# card\n\n- one\n")
    entry = _entry(tmp_path, "- two\n")
    code, out = _run("--left", left, "--right", right, "--text", entry)
    assert code == 0, out
    assert "CARD PAIR OK" in out
    assert open(left, "rb").read() == open(right, "rb").read()
    assert open(left, encoding="utf-8").read().endswith("- two\n")


def test_a_drifted_pair_is_refused_before_anything_is_written(tmp_path):
    """The dangerous case: A and B already differ. Appending would make both
    differ from the truth in the same way, and the drift would vanish."""
    left, right = _pair(tmp_path, "# card\n\n- one\n", "# card\n\n- one!\n")
    entry = _entry(tmp_path, "- two\n")
    before = open(left, "rb").read()
    code, out = _run("--left", left, "--right", right, "--text", entry)
    assert code == 1, out
    assert "differ before the append" in out
    assert open(left, "rb").read() == before


def test_an_empty_entry_is_refused(tmp_path):
    left, right = _pair(tmp_path, "# card\n", "# card\n")
    entry = _entry(tmp_path, "   \n\n")
    code, out = _run("--left", left, "--right", right, "--text", entry)
    assert code == 2, out
    assert "empty entry" in out


def test_check_reports_the_shared_hash_when_the_pair_agrees(tmp_path):
    left, right = _pair(tmp_path, "# card\n", "# card\n")
    code, out = _run("--left", left, "--right", right, "--check")
    assert code == 0, out
    assert "CARD PAIR OK" in out
    assert len(out.split("CARD PAIR OK: ")[1].split()[0]) == 64

"""Every published board has to survive being run by its own script, headless.

`docs/parity-board.html` was checked this way from the day it landed. The
reader-facing board (`docs/OUTSIDER-BOARD.html`) was not: it was verified
through the receipt pipeline that writes it, never by running the script the
reader actually executes. Two boards, two generators, one contract -- so one
checker, and a test that pins each of the checker's answers, including the
answers that mean "this page is wrong".
"""

import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(ROOT, "tools", "board_check.js")
BOARDS = ["docs/parity-board.html", "docs/OUTSIDER-BOARD.html"]

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def run(path):
    proc = subprocess.run(["node", CHECK, path], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    return proc.returncode, proc.stdout + proc.stderr


def tampered(tmp_path, rel, old, new):
    src = os.path.join(ROOT, rel)
    text = open(src, encoding="utf-8").read()
    assert old in text, "fixture drifted: %r not found in %s" % (old, rel)
    out = tmp_path / os.path.basename(rel)
    out.write_text(text.replace(old, new, 1), encoding="utf-8")
    return str(out)


@needs_node
@pytest.mark.parametrize("rel", BOARDS)
def test_every_published_board_passes_its_own_check_headless(rel):
    code, out = run(os.path.join(ROOT, rel))
    assert code == 0, out
    assert "SELF-CHECK PASS" in out, out
    assert re.search(r"verdict=\w+", out), out


@needs_node
@pytest.mark.parametrize("rel", BOARDS)
def test_every_published_board_is_one_file_with_no_outside_reference(rel):
    text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
    assert "http://" not in text and "https://" not in text
    assert not re.search(r"(?:src|href)\s*=", text)


@needs_node
def test_a_duplicated_digest_makes_the_reader_board_say_fail(tmp_path):
    """Two of the three digests carrying the same value is a copy-paste, not a
    receipt: the page must refuse. (A single flipped hex character is *not*
    caught -- the page has no file to hash; its verdict now says "64-hex shape
    and mutually distinct" rather than implying it verified the values.)"""
    text = open(os.path.join(ROOT, BOARDS[1]), encoding="utf-8").read()
    lf = re.search(r'"content_lf_sha256":\s*"([0-9a-f]{64})"', text).group(1)
    content = re.search(r'"content_sha256":\s*"([0-9a-f]{64})"', text).group(1)
    path = tmp_path / "reader-board.html"
    path.write_text(text.replace(lf, content, 1), encoding="utf-8")
    code, out = run(str(path))
    assert code == 1, out
    assert "SELF-CHECK FAIL" in out and "same value" in out, out


@needs_node
def test_a_failed_step_makes_the_reader_board_say_fail(tmp_path):
    text = open(os.path.join(ROOT, BOARDS[1]), encoding="utf-8").read()
    assert '"rc": 0' in text
    path = tmp_path / "reader-board.html"
    path.write_text(text.replace('"rc": 0', '"rc": 1', 1), encoding="utf-8")
    code, out = run(str(path))
    assert code == 1, out
    assert "did not pass" in out, out


@needs_node
def test_a_page_that_says_pass_but_renders_too_few_rows_is_refused(tmp_path):
    """Exit 2 exists for the row contract specifically: a page whose own check
    passes can still render a table that does not match its snapshot."""
    path = tmp_path / "rows-wrong.html"
    path.write_text(
        '<script id="snap">{"summary_repos": 3}</script>\n<script>\n'
        'document.getElementById("sc").textContent = "SELF-CHECK PASS";\n'
        'document.getElementById("rows").innerHTML = "<tr></tr><tr></tr>";\n'
        '</script>\n',
        encoding="utf-8")
    code, out = run(str(path))
    assert code == 2, out
    assert "expected 4" in out, out


@needs_node
def test_a_page_that_does_not_self_check_is_not_passed_by_default(tmp_path):
    path = tmp_path / "no-verdict.html"
    path.write_text(
        '<script id="snap">{"a": 1}</script>\n<script>\ndocument.getElementById("x").textContent = "hello";\n</script>\n',
        encoding="utf-8")
    code, out = run(str(path))
    assert code == 5, out
    assert "does not self-check" in out or "found 0" in out


@needs_node
def test_an_outside_reference_is_refused(tmp_path):
    path = tampered(tmp_path, BOARDS[0], "</html>", '<a href="https://example.com">x</a>\n</html>')
    code, out = run(path)
    assert code == 3, out


@needs_node
def test_a_page_without_a_snapshot_is_refused(tmp_path):
    path = tampered(tmp_path, BOARDS[0], '<script id="snap"', '<script id="not-snap"')
    code, out = run(path)
    assert code == 4, out

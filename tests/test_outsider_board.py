"""The outsider board is one page, and it has to keep saying what the receipt says."""

import importlib.util
import json
import os
import re

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_tool():
    spec = importlib.util.spec_from_file_location(
        "render_outsider_board", os.path.join(HERE, "tools", "render_outsider_board.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def tool():
    return load_tool()


def _require_board():
    if not os.path.exists(os.path.join(HERE, "docs", "OUTSIDER-BOARD.html")):
        pytest.skip("the board has not been generated in this extraction")


def test_the_page_matches_the_receipt(tool, capsys):
    _require_board()
    assert tool.check() == 0


def test_one_flipped_character_is_caught(tool, tmp_path, monkeypatch, capsys):
    """A hand-edited number must not survive --check."""
    _require_board()
    text = open(os.path.join(HERE, "docs", "OUTSIDER-BOARD.html"), encoding="utf-8").read()
    snap = json.loads(re.search(r'<script id="snap" type="application/json">\s*(.*?)\s*</script>',
                                text, re.S).group(1))
    digits = snap["tree_sha256"]
    snap["tree_sha256"] = ("f" if digits[0] != "f" else "0") + digits[1:]
    edited = text.replace(digits, snap["tree_sha256"], 1)
    path = tmp_path / "board.html"
    path.write_text(edited, encoding="utf-8")
    monkeypatch.setattr(tool, "BOARD", str(path))
    assert tool.check() == 1
    out = capsys.readouterr().out
    assert "tree_sha256" in out


def test_the_page_links_nowhere(tool):
    """Offline is a property, not a promise: no stylesheet, no script, no URL."""
    _require_board()
    text = open(os.path.join(HERE, "docs", "OUTSIDER-BOARD.html"), encoding="utf-8").read()
    assert "https://" not in text and "http://" not in text
    assert "<link" not in text and "<img" not in text
    assert 'src="' not in text
    # the gate names are read out of the checker, not retyped
    names = [g["name"] for g in tool.snapshot()["gates"]]
    assert len(names) == 10
    for n in names:
        assert n in text


def test_the_page_carries_the_parity_row(tool):
    """One page should answer "超越在哪" without opening a second file."""
    _require_board()
    snap = tool.snapshot()
    assert snap["parity"], "docs/competitor-parity.json is missing or empty"
    par = snap["parity"]
    assert par["repos"] >= 20
    assert par["dimensions"] == 5
    assert par["ours"] == par["dimensions"] * 2, "we must score full marks on our own ruler"
    assert par["best_score"] <= par["ours"], "a competitor must not outscore us on this ruler"
    text = open(os.path.join(HERE, "docs", "OUTSIDER-BOARD.html"), encoding="utf-8").read()
    assert str(par["best_score"]) in text and par["best_repo"] in text


def test_a_flipped_parity_number_is_caught(tool, tmp_path, monkeypatch):
    """If the page says a competitor scored better than the file does, --check must fail."""
    _require_board()
    text = open(os.path.join(HERE, "docs", "OUTSIDER-BOARD.html"), encoding="utf-8").read()
    snap = tool.snapshot()
    wrong = dict(snap["parity"])
    wrong["best_score"] = wrong["ours"] + 1
    edited = text.replace('"best_score": %d' % snap["parity"]["best_score"],
                          '"best_score": %d' % wrong["best_score"], 1)
    assert edited != text, "the JSON snapshot no longer spells best_score the way the page test expects"
    path = tmp_path / "board.html"
    path.write_text(edited, encoding="utf-8")
    monkeypatch.setattr(tool, "BOARD", str(path))
    assert tool.check() == 1

def test_a_stale_receipt_is_named_not_crashed(tool, tmp_path, monkeypatch, capsys):
    """A legacy receipt must produce a verdict, not a KeyError."""
    legacy = {"tree_sha256": "0" * 64, "files_hashed": 1, "generated_at": "x",
              "steps": [], "ok": True}
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(legacy), encoding="utf-8")
    monkeypatch.setattr(tool, "RECEIPT", str(path))
    assert tool.check() == 1
    out = capsys.readouterr().out
    assert "STALE RECEIPT" in out


def test_the_page_promises_only_status_words_the_verifier_prints(tool):
    """The page used to say a confirmed proof reads `confirmed`; nothing prints that.

    `tools/anchor_ots.py` prints `pending_calendar`, `bitcoin_attested` or
    `still_pending_calendar`. A reader who greps the documented word finds nothing,
    and a page that invents a status word is a claim the code cannot back.
    """
    _require_board()
    page = open(os.path.join(HERE, "docs", "OUTSIDER-RERUN.md"), encoding="utf-8").read()
    verifier = open(os.path.join(HERE, "tools", "anchor_ots.py"), encoding="utf-8").read()
    for word in ("pending_calendar", "bitcoin_attested", "still_pending_calendar"):
        assert "status=" + word in verifier
    assert "bitcoin_attested" in page
    assert "`confirmed`" not in page

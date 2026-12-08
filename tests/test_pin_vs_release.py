"""The page and the repository must not disagree about the bytes of a version.

No network here: this checks the tool's decision logic and that the page records the
measurement it claims, so a future drift in the tool gets caught without CI calling GitHub.
"""
import importlib.util
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "compare_release.py")
PAGE = os.path.join(ROOT, "docs", "PIN-VS-RELEASE.md")


def mod():
    spec = importlib.util.spec_from_file_location("cr", TOOL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.REPO = ROOT
    return m


def test_it_reads_a_digest_out_of_a_pin_file():
    assert mod()._pin_digest("0.5.4").startswith("f0cb9293")
    assert mod()._pin_digest("9.9.9") is None


def test_differing_bytes_are_reported_as_differing(monkeypatch, capsys):
    m = mod()
    m.fetch = lambda v, owner="UIBC": ("u", b"not the pinned file", None)
    assert m.main(["0.5.4"]) == 1
    assert "DIFFERS" in capsys.readouterr().out


def test_a_404_is_not_a_verdict(monkeypatch, capsys):
    m = mod()
    m.fetch = lambda v, owner="UIBC": ("u", None, "HTTP 404")
    assert m.main(["0.5.4"]) == 0
    assert "nothing to disagree with" in capsys.readouterr().out


def test_an_unpinned_release_is_its_own_finding(monkeypatch, capsys):
    m = mod()
    m.fetch = lambda v, owner="UIBC": ("u", b"bytes", None)
    assert m.main(["9.9.9"]) == 1
    assert "UNPINNED" in capsys.readouterr().out


def test_the_page_carries_the_two_digests_it_is_about():
    text = open(PAGE, encoding="utf-8").read()
    assert "285919ffbe2bd073" in text and "f0cb92932f1e1039" in text
    assert re.search(r"166,309", text) and re.search(r"166,293", text)

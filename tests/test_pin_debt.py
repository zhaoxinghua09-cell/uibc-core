"""A 0 that nobody owns is a bug report; a 0 that someone owns is a debt.

`docs/PIN-DEBT.md` exists so that "0 of 10" does not get re-read as a mistake to fix by
loosening a check. It also carries the rule that stops the same debt from growing: every
pin from 0.5.10 on must ship a `BUILT-FROM`, or appear in the table with a written reason.

These checks are the enforcement: a new pinned archive with no sidecar and no row fails here,
which is exactly the moment someone would otherwise re-create the ten-year problem in one
afternoon.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINS = os.path.join(ROOT, "anchors", "pins")
PAGE = os.path.join(ROOT, "docs", "PIN-DEBT.md")
REPRO = os.path.join(ROOT, "docs", "PIN-REPRO.md")

PIN = re.compile(r"^uibc-conformance-(\d+\.\d+\.\d+)\.sha256$")


def pinned():
    return sorted(m.group(1) for m in
                  (PIN.match(n) for n in os.listdir(PINS)) if m)


def text():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def rows():
    return {m.group(1): m.group(2) for m in re.finditer(r"^\| (\d+\.\d+\.\d+) \| [^|]+ \| (.+) \|$",
                                                        text(), re.M)}


def has_sidecar(version):
    return os.path.isfile(os.path.join(PINS, "uibc-conformance-%s.BUILT-FROM" % version))


def test_every_unreproducible_pin_is_claimed():
    """A pin with no BUILT-FROM and no row is an unclaimed debt, and it fails here."""
    unclaimed = [v for v in pinned() if not has_sidecar(v) and v not in rows()]
    assert not unclaimed, (
        "these pins carry neither a BUILT-FROM nor a written reason:\n  " + "\n  ".join(unclaimed)
    )


def test_every_row_names_a_version_that_is_really_pinned():
    assert set(rows()) == set(pinned()), "the debt table and anchors/pins disagree"


def test_every_reason_is_a_reason():
    thin = [v for v, why in rows().items() if len(why.strip()) < 40]
    assert not thin, "these rows say a version but not why: %s" % thin


def test_the_rule_is_written_and_dated():
    body = " ".join(text().split())
    assert "2026-12-08" in body
    assert "BUILT-FROM" in body
    assert "0.5.10" in body, "the page must name the version the rule starts from"


def test_the_page_separates_repairability_from_content():
    body = " ".join(text().split())
    assert "verify_corpus" in body, "the page must say where contents are judged instead"
    assert "not the content" in body.lower() or "≠" in body or "not the same thing" in body.lower()



def test_pin_repro_points_here_so_the_page_is_not_an_orphan():
    with open(REPRO, encoding="utf-8") as fh:
        assert "PIN-DEBT.md" in fh.read(), "nothing links the measurement to the debt table"


def test_the_tool_splits_the_same_zero_and_finds_nothing_unclaimed():
    """`--debt` must agree with this file: 10 pins, 10 claimed, 0 unclaimed."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("pr", os.path.join(ROOT, "tools", "pin_recompute.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.REPO = ROOT
    assert mod.debt(as_json=False) == 0
    claimed = mod.claimed_in_debt()
    assert claimed == pinned(), "the tool reads a different set of pins than the table carries"
    sidecars = [v for v in pinned() if has_sidecar(v)]
    assert sidecars == [], "a BUILT-FROM appeared: the page is now out of date"


def test_make_exposes_the_split():
    with open(os.path.join(ROOT, "Makefile"), encoding="utf-8") as fh:
        body = fh.read()
    assert "pin-debt:" in body
    assert "tools/pin_recompute.py --debt" in body

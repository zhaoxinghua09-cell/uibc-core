"""A reason must point at bytes; otherwise it is only a sentence."""

from __future__ import annotations

import pathlib

import pytest

from uibc_core.reason_locator import Locator, Reason, audit, load, resolve, verdict_of

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_every_reason_in_the_repository_resolves_today():
    reasons = load(ROOT / "docs" / "CLAIM-REASONS.json")
    verdict, checks = audit(ROOT, reasons)
    broken = "; ".join("%s: %s" % (c.name, c.reason) for c in checks if c.verdict != "pass")
    assert verdict == "ready", broken


def test_the_two_versions_are_located_separately():
    """The version split is a fact about two files, so it needs two locators."""
    reasons = {r.code: r for r in load(ROOT / "docs" / "CLAIM-REASONS.json")}
    assert reasons["package-version"].locator.path == "pyproject.toml"
    assert reasons["archived-version"].locator.path == "CITATION.cff"
    assert reasons["package-version"].locator.needle != reasons["archived-version"].locator.needle


@pytest.mark.parametrize(
    "locator, why",
    [
        (Locator("CITATION.cff", 27, 'version: "0.5.6"'), "needle not on that line"),
        (Locator("CITATION.cff", 26, 'version: "0.5.5"'), "one line off is still wrong"),
        (Locator("CITATION.cff", 999999, "anything"), "line beyond the end"),
        (Locator("docs/does-not-exist.md", 1, "x"), "no such file"),
        (Locator("/etc/passwd", 1, "root"), "absolute path refused"),
        (Locator("../pyproject.toml", 3, 'version = "0.5.8"'), "traversal refused"),
        (Locator("CITATION.cff", 0, 'version: "0.5.5"'), "line 0 is not 1-based"),
        (Locator("CITATION.cff", 27, ""), "empty needle locates nothing"),
    ],
)
def test_a_locator_that_does_not_resolve_is_refused(locator, why):
    ok, detail = resolve(ROOT, locator)
    assert not ok, "%s: %s" % (why, detail)


def test_a_refused_locator_makes_the_reason_a_failure_not_an_unknown():
    bad = Reason("x", "a sentence with no address", Locator("CITATION.cff", 26, 'version: "0.5.5"'))
    assert verdict_of(ROOT, bad).verdict == "fail"


def test_empty_code_or_message_is_unknown_and_blocks():
    reasons = [Reason("", "no code", Locator("CITATION.cff", 27, 'version: "0.5.5"')),
               Reason("b", "", Locator("CITATION.cff", 4, "pins the 0.5.5"))]
    verdict, checks = audit(ROOT, reasons)
    assert verdict == "blocked"
    assert any(c.verdict == "unknown" for c in checks)


def test_duplicate_codes_are_a_failure():
    good = Locator("CITATION.cff", 27, 'version: "0.5.5"')
    reasons = [Reason("same", "one", good), Reason("same", "two", good)]
    verdict, checks = audit(ROOT, reasons)
    assert verdict == "blocked"
    assert any(c.name == "reasons:unique-codes" and c.verdict == "fail" for c in checks)


def test_no_reasons_at_all_is_unknown_not_ready():
    verdict, _ = audit(ROOT, [])
    assert verdict == "blocked"

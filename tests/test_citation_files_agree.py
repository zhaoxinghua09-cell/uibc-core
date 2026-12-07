"""The BibTeX entry and the CFF entry must describe the same archive.

For four rounds the report ended with "`CITATION.bib` still says 0.2.1" - a one-line fix
nobody made, in the one file a stranger copies when they cite us. Fixing it by hand fixes
today; what makes it stay fixed is that the two citation files are read against each other:

  * same `version` (the deposited archive, not the tree - the tree is 0.5.9 and is not a
    release),
  * same `doi` - the CONCEPT DOI in both, because a concept DOI resolves to whatever is
    latest and therefore cannot go stale the way a version DOI can,
  * every identifier DOI in the CFF appears somewhere in the BibTeX entry, so a version
    DOI cannot be dropped from one file and kept in the other.

This is not a check that the DOI resolves - that needs the network and belongs to
`tools/check_doi_resolves.py` if we ever write it. It checks that we are not telling two
different stories in two files a reader may open either way.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
BIB = ROOT / "CITATION.bib"
CFF = ROOT / "CITATION.cff"


def _bib_entry():
    text = BIB.read_text(encoding="utf-8")
    start = text.index("@software{")
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise AssertionError("the @software entry is not closed")


def _field(entry, name):
    m = re.search(r"\b%s\s*=\s*\{" % name, entry)
    if not m:
        return None
    depth, i = 0, m.end() - 1
    while i < len(entry):
        if entry[i] == "{":
            depth += 1
        elif entry[i] == "}":
            depth -= 1
            if depth == 0:
                return " ".join(entry[m.end():i].split())
        i += 1
    return None


def _cff():
    text = CFF.read_text(encoding="utf-8")
    version = re.search(r'^version:\s*"([^"]+)"', text, re.M).group(1)
    doi = re.search(r'^doi:\s*"([^"]+)"', text, re.M).group(1)
    ids = re.findall(r'value:\s*"(10\.5281/zenodo\.\d+)"', text)
    return version, doi, ids


def test_the_two_files_agree_on_the_archive_version():
    version, _, _ = _cff()
    assert _field(_bib_entry(), "version") == version, (
        "CITATION.bib and CITATION.cff name different archives; the bib is the file people "
        "copy, so a stale one is a wrong citation")


def test_the_two_files_agree_on_the_concept_doi():
    _, doi, _ = _cff()
    assert _field(_bib_entry(), "doi") == doi


def test_the_version_doi_is_named_in_the_bibtex_entry():
    _, _, ids = _cff()
    whole = BIB.read_text(encoding="utf-8")
    missing = [i for i in ids if i not in whole]
    assert not missing, (
        "these DOIs live in CITATION.cff but appear nowhere in the BibTeX entry: %r - a reader "
        "citing from the .bib would not know which snapshot they got" % missing)


def test_the_bibtex_version_is_not_the_tree_version():
    """The tree is a dev version with no deposit. Citing it would claim a DOI over bytes
    nobody deposited."""
    version, _, _ = _cff()
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    tree = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M).group(1)
    if tree == version:
        return  # a deposit exists for the tree version; nothing to say
    assert _field(_bib_entry(), "version") == version
    assert "*" not in (version or "")


def test_the_scoped_claim_survives_in_the_note():
    """0.2.1 covered six checks. The note has to keep saying so, because that is the
    sentence that stops someone citing S7-S19 against an archive that predates them."""
    note = _field(_bib_entry(), "note")
    assert "0.2.1" in note and "six checks" in note
    assert "CONCEPT DOI" in note

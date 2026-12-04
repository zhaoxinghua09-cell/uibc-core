"""Two version numbers, and they are not the same number.

The first version of this check demanded that `pyproject.toml`,
`CITATION.cff` and `CITATION.bib` agree. CI said no, and CI was right:
`CITATION.cff` pins the **archived** version (0.5.5, DOI ...4551514), while
`pyproject.toml` declares the **package** version in development (0.5.8). Those
are two different facts about the repository, and forcing them equal would
either freeze development or mis-describe the archive.

What is a defect is a single file contradicting itself. Editing the CFF's
`version:` to 0.5.8 while its own `message:` block still said "this entry pins
the 0.5.5 archive" is exactly that: the file now claims two versions at once,
and a citation built from it would resolve to a 0.5.5 archive while presenting
itself as 0.5.8.

So this module checks:

1. both readers work (`pyproject` package version, CFF `version:` field);
2. the CFF's message block names the same archived version as its `version:`
   field — self-consistency inside one file;
3. the split is declared: the repository says somewhere which archive it pins
   (`docs/ARCHIVE-GAP.md` exists), rather than leaving the reader to infer it.

It deliberately does **not** compare package and archived versions. Two facts
may differ; one file may not contradict itself.
"""

from __future__ import annotations

import pathlib
import re

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check, normalise_version

__all__ = [
    "ARCHIVE_DECLARATION",
    "check_identity",
    "read_cff_archive_mention",
    "read_cff_version",
    "read_project_version",
    "versions_in",
]

ARCHIVE_DECLARATION = "docs/ARCHIVE-GAP.md"

_PROJECT_HEADER = re.compile(r"^\[project\]$", re.M)
_PROJECT_VERSION = re.compile(r'^version\s*=\s*"([^"]+)"\s*$', re.M)
_CFF_VERSION = re.compile(r'^version:\s*"?([0-9][^"\s]*)"?\s*$', re.M)
_CFF_MESSAGE = re.compile(r"^message:\s*>?[-\s]*$([\s\S]*?)^[a-z][a-z-]*:", re.M)
_ARCHIVE_MENTION = re.compile(r"pins the ([0-9]+(?:\.[0-9]+)+)")


def read_project_version(path: pathlib.Path) -> str | None:
    text = pathlib.Path(path).read_text(encoding="utf-8")
    header = _PROJECT_HEADER.search(text)
    if header is None:
        return None
    section = text[header.end():]
    nxt = re.search(r"^\[", section, re.M)
    if nxt is not None:
        section = section[: nxt.start()]
    match = _PROJECT_VERSION.search(section)
    return match.group(1) if match else None


def read_cff_version(path: pathlib.Path) -> str | None:
    match = _CFF_VERSION.search(pathlib.Path(path).read_text(encoding="utf-8"))
    return match.group(1) if match else None


def read_cff_archive_mention(path: pathlib.Path) -> str | None:
    """The archived version named inside the CFF's own message block."""
    text = pathlib.Path(path).read_text(encoding="utf-8")
    block = _CFF_MESSAGE.search(text)
    if block is None:
        return None
    match = _ARCHIVE_MENTION.search(block.group(1))
    return match.group(1) if match else None


def versions_in(root: pathlib.Path) -> dict[str, str | None]:
    root = pathlib.Path(root)
    return {
        "package": read_project_version(root / "pyproject.toml"),
        "cff": read_cff_version(root / "CITATION.cff"),
        "cff_scope": read_cff_archive_mention(root / "CITATION.cff"),
    }


def check_identity(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    checks: list[Check] = []
    package, why_p = normalise_version(read_project_version(root / "pyproject.toml"))
    cff, why_c = normalise_version(read_cff_version(root / "CITATION.cff"))
    scope, why_s = normalise_version(read_cff_archive_mention(root / "CITATION.cff"))
    checks.append(Check("version:package", PASS if package else UNKNOWN, "" if package else why_p))
    checks.append(Check("version:cff", PASS if cff else UNKNOWN, "" if cff else why_c))
    checks.append(Check("version:cff-scope", PASS if scope else UNKNOWN, "" if scope else why_s))
    if cff and scope:
        agree = cff == scope
        checks.append(Check("cff:self-consistent", PASS if agree else FAIL,
                            "" if agree else "cff says %s but its message pins %s" % (cff, scope)))
    else:
        checks.append(Check("cff:self-consistent", UNKNOWN, "a version is unreadable"))
    declared = (root / ARCHIVE_DECLARATION).is_file()
    checks.append(Check("declaration:archive", PASS if declared else UNKNOWN,
                        "" if declared else ARCHIVE_DECLARATION + " is missing"))
    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    if any(c.verdict == UNKNOWN for c in checks):
        return BLOCKED, checks
    return READY, checks

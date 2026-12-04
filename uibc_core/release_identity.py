"""One version, or no release: the repository's own three version strings.

`release_gate.py` checks a release manifest that is handed to it. This module
checks the repository itself, because the drift it catches is the kind that
happens quietly: `pyproject.toml` says 0.5.8, `CITATION.cff` says 0.5.5 and
`CITATION.bib` says 0.2.1, and nothing fails until somebody tries to publish.

Three readers, one comparison, and a test that runs in CI. The point is not
that the numbers are equal today; it is that they cannot diverge again without
the suite going red. A version that appears in three files and is checked in
none of them is a version in name only.

Parsing is deliberately dumb: no TOML library (the floor is Python 3.10, which
has no `tomllib`), no YAML round-trip. A dumb reader that a human can audit
beats a clever one that a human cannot - and if the file shape changes, the
reader fails loudly rather than guessing.
"""

from __future__ import annotations

import pathlib
import re

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check, normalise_version

__all__ = [
    "FILES",
    "check_identity",
    "read_bib_version",
    "read_cff_version",
    "read_project_version",
    "versions_in",
]

FILES = ("pyproject.toml", "CITATION.cff", "CITATION.bib")

_PROJECT_HEADER = re.compile(r"^\[project\]$", re.M)
_PROJECT_VERSION = re.compile(r'^version\s*=\s*"([^"]+)"\s*$', re.M)
_CFF_VERSION = re.compile(r'^version:\s*"?([0-9][^"\s]*)"?\s*$', re.M)
_BIB_VERSION = re.compile(r"version\s*=\s*\{([^}]+)\}")


def _text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def read_project_version(path: pathlib.Path) -> str | None:
    text = _text(path)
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
    match = _CFF_VERSION.search(_text(path))
    return match.group(1) if match else None


def read_bib_version(path: pathlib.Path) -> str | None:
    match = _BIB_VERSION.search(_text(path))
    return match.group(1).strip() if match else None


def versions_in(root: pathlib.Path) -> dict[str, str | None]:
    root = pathlib.Path(root)
    return {
        "project": read_project_version(root / "pyproject.toml"),
        "cff": read_cff_version(root / "CITATION.cff"),
        "bib": read_bib_version(root / "CITATION.bib"),
    }


def check_identity(versions: dict[str, str | None], tag: str | None = None) -> tuple[str, list[Check]]:
    checks: list[Check] = []
    parsed: dict[str, str | None] = {}
    for label, raw in sorted(versions.items()):
        value, why = normalise_version(raw)
        parsed[label] = value
        if value is None:
            checks.append(Check("version:" + label, UNKNOWN, why or "unreadable"))
        else:
            checks.append(Check("version:" + label, PASS, ""))
    if tag is not None:
        value, why = normalise_version(tag)
        checks.append(Check("version:tag", PASS if value else UNKNOWN, "" if value else why))
        if value:
            parsed["tag"] = value
    if len([v for v in parsed.values() if v]) != len(parsed):
        checks.append(Check("version:agreement", UNKNOWN, "at least one version could not be read"))
    else:
        distinct = sorted(set(v for v in parsed.values() if v))
        agree = len(distinct) == 1
        checks.append(Check("version:agreement", PASS if agree else FAIL,
                            "" if agree else "versions differ: " + repr(parsed)))
    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    if any(c.verdict == UNKNOWN for c in checks):
        return BLOCKED, checks
    return READY, checks

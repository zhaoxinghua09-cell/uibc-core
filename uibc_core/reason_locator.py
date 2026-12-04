"""A reason that cannot be located is not a reason.

Every refusal this project makes ends with a sentence of the form "X but Y".
Those sentences are written by hand, and hand-written sentences drift: a
"line 12" becomes line 14 after an edit, a quoted phrase is reworded, a file is
renamed. The sentence keeps sounding right and nobody checks it, which is the
same failure mode as a version check that only compares strings.

So a reason here carries a **locator**: a repo-relative path, a 1-based line,
and the exact substring that must appear on that line. `audit()` re-reads the
repository and refuses any reason whose locator does not resolve. The verdict
is about the *claim's* addressability, not about whether anyone agrees with it.

What this cannot do: it cannot tell whether the reason is *right*, only whether
it points at bytes that exist. That is stated, not glossed.
"""

from __future__ import annotations

import dataclasses
import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["Locator", "Reason", "audit", "load", "resolve", "verdict_of"]


@dataclasses.dataclass(frozen=True)
class Locator:
    path: str
    line: int
    needle: str


@dataclasses.dataclass(frozen=True)
class Reason:
    code: str
    message: str
    locator: Locator


def _safe_path(root: pathlib.Path, rel: str) -> pathlib.Path | None:
    """Reject absolute paths and any traversal outside the root."""
    if not rel or rel.startswith(("/", "\\")) or ":" in rel:
        return None
    parts = pathlib.PurePath(rel).parts
    if any(p in ("..", ".") for p in parts):
        return None
    return (pathlib.Path(root) / rel).resolve()


def resolve(root: pathlib.Path, loc: Locator) -> tuple[bool, str]:
    """True when the file, the line and the needle all exist as stated."""
    target = _safe_path(root, loc.path)
    if target is None:
        return False, "locator path is not repo-relative: %r" % (loc.path,)
    if not target.is_file():
        return False, "no such file: %s" % (loc.path,)
    if loc.line < 1:
        return False, "line must be 1-based, got %d" % (loc.line,)
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return False, "not utf-8 text: %s" % (loc.path,)
    if loc.line > len(lines):
        return False, "%s has %d lines, locator says %d" % (loc.path, len(lines), loc.line)
    text = lines[loc.line - 1]
    if not loc.needle:
        return False, "needle is empty, so nothing can be located"
    if loc.needle not in text:
        return False, "%s:%d does not contain %r" % (loc.path, loc.line, loc.needle)
    return True, ""


def verdict_of(root: pathlib.Path, reason: Reason) -> Check:
    if not reason.code.strip():
        return Check("reason:%s" % (reason.code or "<blank>",), UNKNOWN, "empty code")
    if not reason.message.strip():
        return Check("reason:%s" % (reason.code,), UNKNOWN, "empty message")
    ok, why = resolve(root, reason.locator)
    return Check("reason:%s" % (reason.code,), PASS if ok else FAIL, why)


def audit(root: pathlib.Path, reasons: list[Reason]) -> tuple[str, list[Check]]:
    checks = [verdict_of(root, r) for r in reasons]
    codes = [r.code.strip() for r in reasons if r.code.strip()]
    dupes = sorted({c for c in codes if codes.count(c) > 1})
    checks.append(Check("reasons:unique-codes", PASS if not dupes else FAIL,
                        "" if not dupes else "duplicated: %s" % (", ".join(dupes),)))
    if not reasons:
        return BLOCKED, checks + [Check("reasons:present", UNKNOWN, "no reasons at all")]
    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    if any(c.verdict == UNKNOWN for c in checks):
        return BLOCKED, checks
    return READY, checks


def load(path: pathlib.Path) -> list[Reason]:
    raw = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return [Reason(code=r["code"], message=r["message"],
                   locator=Locator(path=r["locator"]["path"], line=int(r["locator"]["line"]),
                                   needle=r["locator"]["needle"]))
            for r in raw["reasons"]]

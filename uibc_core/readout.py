"""Bytes you did not finish reading are not evidence that anything changed.

The competitive failure this file answers is specific and ordinary: a step fetches
a tarball, the stream stops early, and the step compares the fragment it got with
the hash it expected, calls the difference a fact about the repository, and goes
red. Nobody looked at the bytes at all. On a link where short reads are routine,
that red says "the inventory is not what the server serves" when the truth is
"the download did not finish".

Here a read is a value with three outcomes, and no comparison may pass judgement
unless both of its reads completed:

- `complete` - the declared length was reached (or no length was declared and the
  stream ended cleanly);
- `short` - the stream ended before the declared length, or the length was not
  reached in the bytes handed over;
- `unread` - the read raised, or the source could not be opened.

`same(a, b)` returns `same`, `differ`, or `unknown`. `differ` requires both
readouts complete. A short read and a complete read are `unknown`, with the
reason saying which side was short by how many bytes - so the caller cannot
report a mismatch it did not establish.

`audit(root)` applies this to every path in `docs/TRACKED-FILES.txt` (each read
against the length the filesystem declares), then re-runs the two properties that
make the audit itself non-blind: a truncated stream must be `short` and must not
be called a difference, and a genuinely different pair of complete reads must be
called a difference. If the second control stops firing, the audit is blind and
the station fails.
"""

from __future__ import annotations

import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["COMPLETE", "SHORT", "UNREAD", "Readout", "audit", "read", "read_stream", "same", "summary"]

COMPLETE = "complete"
SHORT = "short"
UNREAD = "unread"

TRACKED = "docs/TRACKED-FILES.txt"
CHUNK = 32768


class Readout:
    """What a read actually produced, as opposed to what the caller hoped."""

    __slots__ = ("path", "status", "data", "declared", "reason")

    def __init__(self, path, status, data=b"", declared=None, reason=""):
        self.path = path
        self.status = status
        self.data = data
        self.declared = declared
        self.reason = reason

    @property
    def complete(self) -> bool:
        return self.status == COMPLETE

    def __repr__(self):
        return "Readout(%r, %r, %d bytes, declared=%r, %r)" % (
            self.path, self.status, len(self.data), self.declared, self.reason)


def read_stream(stream, declared_length=None, path="<stream>") -> Readout:
    """Drain a stream in chunks; a short stream is `short`, never a mismatch."""
    buf = b""
    try:
        while True:
            chunk = stream.read(CHUNK)
            if not chunk:
                break
            buf += chunk
    except Exception as exc:  # noqa: BLE001 - the point is that any failure is a readout
        return Readout(path, UNREAD, buf, declared_length, "%s: %s" % (type(exc).__name__, exc))
    if declared_length is not None and len(buf) != declared_length:
        return Readout(path, SHORT, buf, declared_length,
                       "read %d of %d declared bytes" % (len(buf), declared_length))
    return Readout(path, COMPLETE, buf, declared_length, "")


def read(path, declared_length=None) -> Readout:
    """Read a file; the declared length defaults to what the filesystem reports."""
    path = pathlib.Path(path).as_posix()
    try:
        with open(path, "rb") as handle:
            if declared_length is None:
                try:
                    declared_length = pathlib.Path(path).stat().st_size
                except OSError:
                    declared_length = None
            return read_stream(handle, declared_length, path)
    except OSError as exc:
        return Readout(path, UNREAD, b"", declared_length, "%s: %s" % (type(exc).__name__, exc))


def same(a: Readout, b: Readout) -> tuple[str, str]:
    """`same` / `differ` / `unknown`. `differ` only when both reads completed."""
    if not (a.complete and b.complete):
        sides = [r for r in (a, b) if not r.complete]
        why = "; ".join("%s %s (%s)" % (r.path, r.status, r.reason or "no reason") for r in sides)
        return "unknown", "cannot compare: " + why
    if a.data == b.data:
        return "same", ""
    return "differ", "%s and %s differ in %d and %d bytes" % (a.path, b.path, len(a.data), len(b.data))


def _tracked(root: pathlib.Path) -> list[str]:
    listing = pathlib.Path(root) / TRACKED
    if not listing.is_file():
        return []
    return [l for l in listing.read_text(encoding="utf-8").splitlines() if l.strip()]


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    """Every tracked file reads complete, and the audit is proven non-blind."""
    root = pathlib.Path(root)
    checks: list[Check] = []

    paths = _tracked(root)
    if not paths:
        checks.append(Check("tracked:readable", UNKNOWN, "%s missing or empty" % TRACKED))
        return BLOCKED, checks

    present, absent, short = [], [], []
    for rel in paths:
        if not (root / rel).exists():
            absent.append(rel)
            continue
        out = read(root / rel)
        if out.complete:
            present.append(rel)
        else:
            short.append(out)
    if short:
        checks.append(Check("files:complete", FAIL,
                            "%d of %d readable tracked paths did not read complete: %s" % (
                                len(short), len(paths),
                                "; ".join("%s %s" % (o.path, o.reason) for o in short[:4]))))
    else:
        checks.append(Check("files:complete", PASS,
                            "%d of %d tracked paths present here read complete" % (len(present), len(paths))))

    # Absent is a packaging fact, named rather than silently green: an sdist does
    # not carry every dot-path, and a reader that calls a missing file a mismatch
    # would be wrong for the same reason a short read is not one.
    checks.append(Check("absent:noted", PASS,
                        "%d tracked path(s) not in this tree%s" % (
                            len(absent), (": " + ", ".join(absent[:6])) if absent else "")))

    # control 1: a truncated stream is `short`, and `same` refuses to judge it.
    declared = 100
    truncated = read_stream(_Stream(b"x" * 40), declared, "truncated-stream")
    whole = read_stream(_Stream(b"x" * 100), declared, "whole-stream")
    verdict_trunc, why_trunc = same(truncated, whole)
    ok1 = truncated.status == SHORT and verdict_trunc == "unknown"
    checks.append(_check("short:not-differ", ok1,
                         "short stream read %d of %d, comparison said %s (%s)" % (
                             len(truncated.data), declared, verdict_trunc, why_trunc)))

    # control 2: the audit must still be able to say `differ`, or it is blind.
    left = read_stream(_Stream(b"a" * 100), declared, "left")
    right = read_stream(_Stream(b"a" * 99 + b"b"), declared, "right")
    verdict_diff, _ = same(left, right)
    checks.append(_check("control:differ", verdict_diff == "differ",
                         "complete reads differing in one byte said %s" % verdict_diff))

    # control 3: `unread` is not `differ` either - a read that raised judged nothing.
    raised = read_stream(_Boom(), declared, "boom")
    verdict_boom, _ = same(raised, whole)
    checks.append(_check("unread:not-differ", raised.status == UNREAD and verdict_boom == "unknown",
                         "raising stream was %s and comparison said %s" % (raised.status, verdict_boom)))

    return (READY if all(c.verdict == PASS for c in checks) else BLOCKED), checks


def summary(root: pathlib.Path) -> str:
    """One line a receipt can quote."""
    paths = _tracked(root)
    complete = sum(1 for rel in paths if read(root / rel).complete)
    return '{"tracked": %d, "complete": %d}' % (len(paths), complete)


def _check(name, ok, reason):
    return Check(name, PASS if ok else FAIL, reason)


class _Stream:
    """A stream that hands over exactly `payload`, then ends."""

    def __init__(self, payload):
        self._payload = payload
        self._at = 0

    def read(self, n):
        chunk = self._payload[self._at:self._at + n]
        self._at += len(chunk)
        return chunk


class _Boom:
    def read(self, n):
        raise OSError("connection reset")

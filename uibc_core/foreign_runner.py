"""The mechanics a foreign implementation has to satisfy, checked today.

`docs/THIRD-RUNNER-SPEC.md` asks someone outside this repository to write a
runner in a language this machine does not have. The risk with that plan is
that the submission arrives and nobody can say, without arguing, whether it
behaves like ours: it runs, it prints something, the author says the numbers
match.

So the protocol is turned into a harness that can be run **before** the
submission exists, against stand-in implementations. A runner is any command
that takes one request file and prints one JSON line. This module:

1. derives the expected answer from the vector (the vector states the rule, not
   the answer, so a runner cannot pass by echoing the file);
2. runs the command twice and demands byte-identical output — a nondeterministic
   runner is not a runner;
3. compares verdict and reason codes, not prose;
4. refuses on crash, timeout, extra output, or an unrecognised verdict.

What this is not: it is not the conformance corpus. It checks the **mechanics**
of a foreign runner on a three-valued rule small enough to implement twice by
hand. Judgment parity against the real corpus is a later, separate step, and
saying so is cheaper than letting readers assume this proves more.
"""

from __future__ import annotations

import dataclasses
import json
import os
import pathlib
import subprocess
import sys
import tempfile

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["Contract", "Vector", "check", "expected", "run_once"]

VERDICTS = ("pass", "fail", "unknown")


@dataclasses.dataclass(frozen=True)
class Vector:
    id: str
    a: int
    b: int
    expect: int | None


@dataclasses.dataclass(frozen=True)
class Contract:
    command: tuple[str, ...]
    timeout: float = 10.0

    def argv(self, request_path: pathlib.Path) -> list[str]:
        return [str(request_path) if part == "{request}" else part for part in self.command]


def expected(vector: Vector) -> tuple[str, tuple[str, ...]]:
    """The rule, applied here so the vector cannot smuggle in its own answer."""
    if vector.expect is None:
        return "unknown", ("sum-unknown",)
    if vector.a + vector.b == vector.expect:
        return "pass", ()
    return "fail", ("sum-mismatch",)


DEFAULT_VECTORS = (
    Vector("sum-ok", 2, 3, 5),
    Vector("sum-off-by-one", 2, 3, 6),
    Vector("sum-negative", -4, 1, -3),
    Vector("sum-zero", 0, 0, 0),
    Vector("sum-unknown", 7, 7, None),
)


@dataclasses.dataclass(frozen=True)
class Result:
    ok: bool
    verdict: str | None
    reasons: tuple[str, ...]
    raw: bytes
    detail: str


def _clean_env() -> dict[str, str]:
    """No tokens, no proxies, no project variables.

    `PATH` is kept because a runner is *a command* - hiding where its interpreter
    lives would refuse implementations for the wrong reason. Everything a hostile
    or accidental dependency would want to read (tokens, proxy settings, project
    variables) is dropped, and `SYSTEMROOT` stays on Windows only because the
    process loader needs it.
    """
    env = {"LANG": "C", "LC_ALL": "C", "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    if sys.platform == "win32":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
    return env


def run_once(contract: Contract, vector: Vector, workdir: pathlib.Path) -> Result:
    req = workdir / ("%s.json" % vector.id)
    req.write_text(json.dumps({"a": vector.a, "b": vector.b, "expect": vector.expect}), encoding="utf-8")
    try:
        proc = subprocess.run(contract.argv(req), cwd=str(workdir), capture_output=True,
                              timeout=contract.timeout, env=_clean_env())
    except FileNotFoundError as exc:
        return Result(False, None, (), b"", "cannot launch: %s" % (exc,))
    except subprocess.TimeoutExpired:
        return Result(False, None, (), b"", "timeout after %.1fs" % (contract.timeout,))
    if proc.returncode != 0:
        return Result(False, None, (), proc.stdout, "exit %d: %s" % (proc.returncode, proc.stderr.decode("utf-8", "replace")[:200]))
    lines = [l for l in proc.stdout.decode("utf-8", "replace").splitlines() if l.strip()]
    if len(lines) != 1:
        return Result(False, None, (), proc.stdout, "expected one JSON line, got %d" % (len(lines),))
    try:
        doc = json.loads(lines[0])
    except json.JSONDecodeError as exc:
        return Result(False, None, (), proc.stdout, "not JSON: %s" % (exc,))
    verdict = doc.get("verdict")
    reasons = doc.get("reasons", [])
    if verdict not in VERDICTS:
        return Result(False, None, (), proc.stdout, "verdict %r is not one of %s" % (verdict, ", ".join(VERDICTS)))
    if not isinstance(reasons, list) or not all(isinstance(r, str) for r in reasons):
        return Result(False, verdict, (), proc.stdout, "reasons must be a list of strings")
    return Result(True, verdict, tuple(reasons), proc.stdout, "")


def check(contract: Contract, vectors: list[Vector]) -> tuple[str, list[Check]]:
    checks: list[Check] = []
    with tempfile.TemporaryDirectory(prefix="foreign-runner-") as tmp:
        work = pathlib.Path(tmp)
        for v in vectors:
            first = run_once(contract, v, work)
            second = run_once(contract, v, work)
            if not first.ok or not second.ok:
                checks.append(Check("exec:%s" % v.id, UNKNOWN, first.detail or second.detail))
                continue
            checks.append(Check("exec:%s" % v.id, PASS, ""))
            checks.append(Check("deterministic:%s" % v.id, PASS if first.raw == second.raw else FAIL,
                                "" if first.raw == second.raw else "two runs differ on the same request"))
            want_v, want_r = expected(v)
            got_v, got_r = first.verdict, first.reasons
            checks.append(Check("verdict:%s" % v.id, PASS if got_v == want_v else FAIL,
                                "" if got_v == want_v else "expected %s, got %s" % (want_v, got_v)))
            checks.append(Check("reasons:%s" % v.id, PASS if got_r == want_r else FAIL,
                                "" if got_r == want_r else "expected %s, got %s" % (list(want_r), list(got_r))))
    if not vectors:
        return BLOCKED, checks + [Check("vectors:present", UNKNOWN, "no vectors at all")]
    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    if any(c.verdict == UNKNOWN for c in checks):
        return BLOCKED, checks
    return READY, checks

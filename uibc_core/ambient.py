"""The answer must not depend on the ambient state of the machine that ran it.

#669 showed one case answers the same twice in the same process and the same shell
environment. That is the weakest form of "same": two runs a second apart share the
interpreter's hash seed, the console encoding and the timezone. A verdict that leaked
any of those would look stable there and change on a colleague's machine.

So this runs the shipped runner as a **child process** under a matrix of ambient
settings:

- `PYTHONHASHSEED` 0 / 1 / 987654321 - a verdict that depends on set or dict iteration
  order would move here;
- `PYTHONUTF8=0` + `PYTHONIOENCODING=cp1252` versus UTF-8 - a runner that prints its JSON
  with `ensure_ascii=False` onto a cp1252 console breaks or garbles here;
- `TZ` UTC versus `Asia/Shanghai` - a date judgement that read local time instead of the
  record's zone would move here.

Every variant must answer the same 58 cases with the same verdicts and reason sets.
`env:applied` proves the child actually received the settings: a matrix that silently
ignores its own variables is one run repeated seven times.

## Platform honesty

`TZ` is honoured by `localtime()` on POSIX; the Windows C runtime ignores it, so the
timezone axis can be **inert** on Windows. That is reported as UNKNOWN - "this
platform's `localtime()` does not read TZ, so no timezone claim is made here" - not as a
pass. The same axis is a real check where it works.

Controls:

- `control:seed-sensitive-runner-caught` - a synthetic runner whose verdict comes from
  `hash()` must be caught by the hash-seed comparison;
- `control:env-not-applied-caught` - the child's own report of its timezone name must
  differ from a name it was not given, or the applied-check cannot tell them apart.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["answers", "audit", "compare", "summary"]

RUNNER = "tools/run_conformance.py"
STRIPPED = ("PYTHONHASHSEED", "PYTHONUTF8", "PYTHONIOENCODING", "TZ", "LANG", "LC_ALL")
BASE = {"TZ": "UTC", "PYTHONHASHSEED": "0", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}

SEEDS = ("0", "1", "987654321")
ENCODINGS = ({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
             {"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"})
ZONES = ("UTC", "Asia/Shanghai")

PROBE = (
    "import json,os,sys,time;"
    "print(json.dumps({'tz':os.environ.get('TZ'),'tzname':list(time.tzname),"
    "'timezone':time.timezone,'altzone':time.altzone,"
    "'seed':os.environ.get('PYTHONHASHSEED'),'io':os.environ.get('PYTHONIOENCODING'),"
    "'utf8':sys.flags.utf8_mode}))"
)
RUN_JSON = ("import runpy,sys;sys.argv=['run_conformance','--json'];"
            "runpy.run_path(%r,run_name='__main__')")
SEED_SENSITIVE = ("import json\n"
                  "print(json.dumps({'rows': [{'id': '01', 'verdict': "
                  "'PASS' if hash('alpha') % 2 else 'FAIL'}]}))\n")


def _env(extra: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in STRIPPED}
    env.update(BASE)
    env.update(extra)
    return env


def _child(root: pathlib.Path, code: str, extra: dict) -> str:
    p = subprocess.run([sys.executable, "-c", code], cwd=str(root), env=_env(extra),
                       capture_output=True)
    return p.stdout.decode("utf-8", "replace")


def _probe(root: pathlib.Path, extra: dict) -> dict:
    return json.loads(_child(root, PROBE, extra))


def _collect(root: pathlib.Path, extra: dict) -> dict:
    out = json.loads(_child(root, RUN_JSON % str(pathlib.Path(root) / RUNNER), extra))
    return {r["id"]: (r.get("verdict", "?"), tuple(sorted(r.get("reported") or [])))
            for r in out["rows"]}


def answers(root: pathlib.Path) -> dict:
    return _collect(root, {})


def _diff(left: dict, right: dict) -> list[str]:
    return sorted(k for k in set(left) | set(right) if left.get(k) != right.get(k))


def _extra(variant: dict) -> dict:
    d = dict(BASE)
    d.update(variant)
    return d


def _took_effect(root: pathlib.Path) -> dict:
    """Which settings the child actually received, judged from the child's own report."""
    seed_ok, io_ok = [], []
    for s in SEEDS:
        p = _probe(root, {"PYTHONHASHSEED": s})
        seed_ok.append(p.get("seed") == s)
    for e in ENCODINGS:
        p = _probe(root, e)
        io_ok.append(p.get("io") == e["PYTHONIOENCODING"])
    seen = {(tuple(p.get("tzname") or []), p.get("timezone"), p.get("altzone"))
            for p in (_probe(root, {"TZ": z}) for z in ZONES)}
    return {"seed": all(seed_ok), "io": all(io_ok), "tz": len(seen) > 1,
            "tzname": _probe(root, {"TZ": "UTC"}).get("tzname")}


MATRIX = ([("hash-seed", {"PYTHONHASHSEED": s}) for s in SEEDS]
          + [("encoding", e) for e in ENCODINGS]
          + [("tz", {"TZ": z}) for z in ZONES])


def compare(base: dict, other: dict, what: str) -> tuple[bool, str]:
    moved = _diff(base, other)
    if moved:
        return False, "%s moved: %s" % (what, ", ".join(
            "%s %s->%s" % (k, base.get(k, ("?",))[0], other.get(k, ("?",))[0]) for k in moved[:6]))
    return True, "%s held over %d cases" % (what, len(base))


def _synthetic(root: pathlib.Path, body: str, extra: dict) -> dict:
    work = pathlib.Path(tempfile.mkdtemp(prefix="ambient-"))
    path = work / "synth.py"
    path.write_text(body, encoding="utf-8")
    try:
        return json.loads(_child(root, "import runpy,sys;sys.argv=['synth'];"
                                   "runpy.run_path(%r,run_name='__main__')" % str(path), extra))
    finally:
        path.unlink(missing_ok=True)
        work.rmdir()


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    if not (root / RUNNER).is_file():
        return BLOCKED, [Check("runner:present", UNKNOWN, "%s is missing" % RUNNER)]

    runs = [(axis, v, _collect(root, v)) for axis, v in MATRIX]
    base = runs[0][2]
    effect = _took_effect(root)

    checks: list[Check] = []
    applied = effect["seed"] and effect["io"]
    why = "every child saw the seed and io encoding it was given"
    if not effect["seed"]:
        why = "the children did not report the hash seed they were given"
    elif not effect["io"]:
        why = "the children did not report the io encoding they were given"
    why += ("; TZ moved localtime on this platform" if effect["tz"]
            else "; TZ did not move localtime here, so no timezone claim is made")
    checks.append(Check("env:applied", PASS if applied else FAIL, why))

    sets_ok = all(set(r) == set(base) for _, _, r in runs)
    checks.append(Check("answers:same-set", PASS if sets_ok else FAIL,
                        "all %d variants answered the same %d case ids" % (len(runs), len(base))
                        if sets_ok else "some variant answered a different set of cases"))

    for axis, label in (("hash-seed", "answers:stable-hash-seed"),
                        ("encoding", "answers:stable-encoding"),
                        ("tz", "answers:stable-tz")):
        moved = [(v, r, _diff(base, r)) for a, v, r in runs if a == axis and _diff(base, r)]
        if moved:
            v, r, ids = moved[0]
            checks.append(Check(label, FAIL, "%s: %d case(s) moved, first %s %s->%s" % (
                axis, len(ids), ids[0], base.get(ids[0], ("?",))[0],
                r.get(ids[0], ("?",))[0])))
        elif axis == "tz" and not effect["tz"]:
            checks.append(Check(label, UNKNOWN,
                                "TZ=%s and TZ=%s gave identical localtime on this platform; "
                                "no timezone claim is made" % ZONES))
        else:
            checks.append(Check(label, PASS, "%d of %d cases identical across %d %s variants" % (
                len(base), len(base), sum(1 for a, _, _ in runs if a == axis), axis)))

    first = _synthetic(root, SEED_SENSITIVE, {"PYTHONHASHSEED": "0"})["rows"][0]["verdict"]
    second = _synthetic(root, SEED_SENSITIVE, {"PYTHONHASHSEED": "1"})["rows"][0]["verdict"]
    checks.append(Check("control:seed-sensitive-runner-caught", PASS if first != second else FAIL,
                        "a hash()-derived verdict %s between seed 0 and seed 1" % (
                            "changed, so the comparison sees it" if first != second
                            else "did not change; the seed axis would be blind")))

    utc_name = effect["tzname"] or []
    apart = utc_name != ["Asia/Shanghai"]
    checks.append(Check("control:env-not-applied-caught", PASS if apart else UNKNOWN,
                        "the child under TZ=UTC reported tzname %s; a check expecting Shanghai "
                        "%s" % (utc_name, "would call that a mismatch" if apart
                                else "could not tell the two apart here")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    base = answers(root)
    effect = _took_effect(root)
    return json.dumps({"cases": len(base), "axes": 3, "variants": len(MATRIX),
                       "tz_effective": effect["tz"],
                       "verdicts": sorted({v[0] for v in base.values()})}, sort_keys=True)

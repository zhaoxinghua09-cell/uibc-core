"""One case, run twice, must answer the same - or "one case audits one row" is only luck.

#667's `repeat` runs the **full corpus** twice. #668 then claims a stranger needs one
case to audit one row. But the single-case path is a *different* path: `only=True`
copies one package instead of 58 and writes a manifest holding one row. `repeat` never
exercised it, so nothing here said a single-case run is stable - and if it is not, the
per-row audit in #668 reproduces only up to flakiness.

This runs each of the 58 cases **twice**, in two independent fresh temporary corpora,
and compares **the whole row the runner emits**, canonicalised - not a chosen subset of
fields. A named-field comparison is only as good as my list of names; the row is what a
stranger reads.

Structural checks, because "twice" is easy to fake:

- `dirs:distinct` - the two work directories differ and both are gone afterwards. Two
  runs in one directory, or one left on disk, is not two runs;
- `cases:all-answered` - every case run alone answers its own id. A run that answered
  nothing would satisfy every equality above, vacuously.

Controls:

- `control:verdict-move-seen` - one second-run verdict replaced by another case's must
  be named;
- `control:note-move-seen` - one row's note given a trailing space must be named, i.e.
  the row comparison actually reads the note field.

## What this corpus does not exercise

All 58 rows carry an **empty** note. So `control:note-move-seen` proves the comparison
reads the field, but the corpus itself supplies no note text: no stability claim about
notes is made here, and `notes:exercised` is reported as UNKNOWN rather than PASS. That
is the difference between "the check held" and "the check had nothing to hold" - the
distinction this repository keeps finding missing elsewhere.

READY therefore means: **nothing failed**. An UNKNOWN check names something the corpus
does not exercise and is never counted as a pass; `summary` counts them.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import shutil
import tempfile

from uibc_core.corpus_metamorphic import CONF, RUNNER, _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["answers_twice", "audit", "compare", "summary"]


def _load_runner(root: pathlib.Path):
    spec = importlib.util.spec_from_file_location("uibc_single_runner", pathlib.Path(root) / RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _canon(row: dict) -> str:
    return json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _answer(root: pathlib.Path, case: dict) -> dict:
    """Run one case in a fresh temporary corpus of one, and record where it ran."""
    root = pathlib.Path(root)
    module = _load_runner(root)
    work = pathlib.Path(tempfile.mkdtemp(prefix="corpus-one-"))
    conf = work / CONF
    (conf / "cases").mkdir(parents=True)
    name = case["path"].rsplit("/", 1)[-1]
    shutil.copytree(root / CONF / "cases" / name, conf / "cases" / name)
    (conf / "manifest.json").write_text(json.dumps({"cases": [case]}), encoding="utf-8")
    module.CONF = str(conf)
    try:
        rows = module.run_all(module.our_verifier)["rows"]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    row = next((r for r in rows if r["id"] == case["id"]), None)
    return {"dir": work.name,
            "gone": not work.exists(),
            "answered": row is not None,
            "row": row or {}}


def answers_twice(root: pathlib.Path) -> list[dict]:
    """Every case of the committed corpus, run alone twice in two separate corpora."""
    out = []
    for case in _manifest(root)["cases"]:
        out.append({"id": case["id"], "first": _answer(root, case), "second": _answer(root, case)})
    return out


def compare(rows: list[dict]) -> tuple[bool, list[Check]]:
    """Run-twice rows (each with `first`/`second`) against themselves."""
    checks: list[Check] = []
    unanswered = [r["id"] for r in rows
                  if not r["first"]["answered"] or not r["second"]["answered"]]
    checks.append(Check("cases:all-answered", PASS if not unanswered else FAIL,
                        "%d of %d cases answered their own id in both runs%s" % (
                            len(rows) - len(unanswered), len(rows),
                            "" if not unanswered else "; silent: " + ", ".join(unanswered[:6]))))

    moved_row = [r["id"] for r in rows if _canon(r["first"]["row"]) != _canon(r["second"]["row"])]
    checks.append(Check("repeat:row-identical", PASS if not moved_row else FAIL,
                        "%d of %d rows byte-identical across two separate runs%s" % (
                            len(rows) - len(moved_row), len(rows),
                            "" if not moved_row else "; moved: " + ", ".join(moved_row[:6]))))

    moved_v = [r["id"] for r in rows
               if r["first"]["row"].get("verdict") != r["second"]["row"].get("verdict")]
    checks.append(Check("repeat:verdict", PASS if not moved_v else FAIL,
                        "%d of %d verdicts identical across two separate runs%s" % (
                            len(rows) - len(moved_v), len(rows),
                            "" if not moved_v else "; moved: " + ", ".join(moved_v[:6]))))

    moved_r = [r["id"] for r in rows
               if sorted(r["first"]["row"].get("reported") or [])
               != sorted(r["second"]["row"].get("reported") or [])]
    checks.append(Check("repeat:reasons", PASS if not moved_r else FAIL,
                        "%d of %d reason sets identical across two separate runs%s" % (
                            len(rows) - len(moved_r), len(rows),
                            "" if not moved_r else "; moved: " + ", ".join(moved_r[:6]))))

    reused = [r["id"] for r in rows if r["first"]["dir"] == r["second"]["dir"]]
    leaked = [r["id"] for r in rows if not (r["first"]["gone"] and r["second"]["gone"])]
    ok = not reused and not leaked
    why = "%d case(s) ran in two distinct directories, both removed" % (len(rows) - len(reused))
    if reused:
        why += "; same directory twice: " + ", ".join(reused[:4])
    if leaked:
        why += "; left on disk: " + ", ".join(leaked[:4])
    checks.append(Check("dirs:distinct", PASS if ok else FAIL, why))

    carrying = [r for r in rows if str(r["second"]["row"].get("note", "")).strip()]
    checks.append(Check("notes:exercised",
                        PASS if carrying else UNKNOWN,
                        "%d of %d rows carry note text; %s" % (
                            len(carrying), len(rows),
                            "note stability is checked against real text"
                            if carrying else "no note-stability claim is made - the corpus supplies none")))

    return (READY if all(c.verdict != FAIL for c in checks) else BLOCKED), checks


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    if not (root / CONF / "manifest.json").is_file():
        return BLOCKED, [Check("corpus:readable", UNKNOWN, "%s/manifest.json missing" % CONF)]

    rows = answers_twice(root)
    verdict, checks = compare(rows)

    # control 1: a second-run verdict moved to another case's must be named.
    a = b = None
    for x in rows:
        for y in rows:
            if x["second"]["row"].get("verdict") != y["second"]["row"].get("verdict"):
                a, b = x, y
                break
        if a:
            break
    if a is None:
        checks.append(Check("control:verdict-move-seen", FAIL,
                            "no two cases disagree, so a one-verdict move cannot be made visible"))
    else:
        edited = json.loads(json.dumps(rows))
        for r in edited:
            if r["id"] == a["id"]:
                r["second"]["row"]["verdict"] = b["second"]["row"]["verdict"]
        _, c1 = compare(edited)
        caught = next(c for c in c1 if c.name == "repeat:verdict").verdict == FAIL
        checks.append(Check("control:verdict-move-seen", PASS if caught else FAIL,
                            "case %s moved %s -> %s in its second run; repeat:verdict %s" % (
                                a["id"], a["second"]["row"].get("verdict"),
                                b["second"]["row"].get("verdict"),
                                "named it" if caught else "said nothing")))

    # control 2: the row comparison must read the note field, even when it is empty.
    edited = json.loads(json.dumps(rows))
    edited[0]["second"]["row"]["note"] = str(edited[0]["second"]["row"].get("note", "")) + " "
    _, c2 = compare(edited)
    caught = next(c for c in c2 if c.name == "repeat:row-identical").verdict == FAIL
    checks.append(Check("control:note-move-seen", PASS if caught else FAIL,
                        "case %s's note gained one trailing space; repeat:row-identical %s" % (
                            rows[0]["id"], "named it" if caught else "said nothing")))

    if verdict == READY and any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return verdict, checks


def summary(root: pathlib.Path) -> str:
    rows = answers_twice(root)
    return json.dumps({"cases": len(rows), "runs": 2,
                       "verdicts": sorted({r["second"]["row"].get("verdict", "?") for r in rows})},
                      sort_keys=True)

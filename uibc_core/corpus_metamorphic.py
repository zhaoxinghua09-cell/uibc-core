"""Relations on the real corpus: the bytes decide, not the label, the order, or the set.

Two layers already exist. #644 showed this repository's *proofs* can fail. #664 showed
its *freshness kernel* does not move when calendar placement, spelling or link names
change. Neither touches the 58-case corpus, and the corpus is where a verdict is
produced by copying a package, verifying it and judging the result.

The relations here run the repository's own runner (`tools/run_conformance.py`) over
transformed copies of `conformance/`:

- `baseline` - the corpus as committed, run once, is the reference;
- `order` - reversing the manifest's case order must not move any verdict: the answer
  is a function of the package, not of the position of a row in a JSON array;
- `relabel` - renaming every case id consistently (same paths) must not move any
  verdict: the verdict is about the bytes, not the label;
- `subset` - removing one case must not move the verdicts of the ones that remain: a
  case is judged alone, and a neighbour's presence is not evidence about it;
- `repeat` - the same corpus twice must give the same verdicts, byte for byte.

Controls, so the family cannot pass by being blind:

- `control:path-decides` - swapping two case ids' **paths** must make each id report
  the verdict of the package it now points at, not the one its label used to carry.
  If a relabelled run is indistinguishable from a path-swapped run, `relabel` proves
  nothing.

Every relation reports `held` or `violated` with the ids that moved.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import pathlib
import shutil
import tempfile

from uibc_core.release_gate import BLOCKED, FAIL as GATE_FAIL, PASS as GATE_PASS, READY, Check

__all__ = ["audit", "order", "relabel", "repeat", "subset", "swap_paths", "summary"]

RUNNER = "tools/run_conformance.py"
CONF = "conformance"


def _load_runner(root: pathlib.Path):
    path = pathlib.Path(root) / RUNNER
    spec = importlib.util.spec_from_file_location("uibc_conformance_runner", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _manifest(root: pathlib.Path) -> dict:
    return json.loads((pathlib.Path(root) / CONF / "manifest.json").read_text(encoding="utf-8"))


def _run(root: pathlib.Path, manifest: dict) -> list[dict]:
    """Run the shipped runner against a manifest, with the corpus copied as committed."""
    root = pathlib.Path(root)
    module = _load_runner(root)
    work = pathlib.Path(tempfile.mkdtemp(prefix="corpus-mm-"))
    conf = work / CONF
    conf.mkdir(parents=True)
    shutil.copytree(root / CONF / "cases", conf / "cases")
    (conf / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    module.CONF = str(conf)
    try:
        result = module.run_all(module.our_verifier)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return [{"id": r["id"], "verdict": r.get("verdict", "?"), "ok": bool(r.get("ok")),
             "note": r.get("note", "")} for r in result["rows"]]


def baseline(root: pathlib.Path) -> list[dict]:
    return _run(root, _manifest(root))


def _per_id(rows: list[dict]) -> dict[str, str]:
    return {r["id"]: r["verdict"] for r in rows}


def _per_path(rows: list[dict], manifest: dict) -> dict[str, str]:
    paths = {c["id"]: c["path"] for c in manifest["cases"]}
    return {paths.get(r["id"], r["id"]): r["verdict"] for r in rows}


def _compare(left: dict, right: dict, what: str) -> tuple[bool, str]:
    moved = sorted(k for k in left if k in right and left[k] != right[k])
    missing = sorted(set(left) ^ set(right))
    if moved or missing:
        return False, "%s moved: %s%s" % (what, ", ".join(moved[:6]) or "nothing",
                                          "" if not missing else "; asymmetric: " + ", ".join(missing[:4]))
    return True, "%s held over %d" % (what, len(left))


def order(root: pathlib.Path) -> tuple[bool, str]:
    manifest = _manifest(root)
    reference = _per_id(baseline(root))
    flipped = copy.deepcopy(manifest)
    flipped["cases"] = list(reversed(flipped["cases"]))
    return _compare(reference, _per_id(_run(root, flipped)), "verdicts under reversed order")


def relabel(root: pathlib.Path) -> tuple[bool, str]:
    manifest = _manifest(root)
    reference = _per_path(baseline(root), manifest)
    renamed = copy.deepcopy(manifest)
    for case in renamed["cases"]:
        case["id"] = "x" + case["id"]
    return _compare(reference, _per_path(_run(root, renamed), renamed), "verdicts under relabelled ids")


def subset(root: pathlib.Path) -> tuple[bool, str]:
    manifest = _manifest(root)
    reference = _per_id(baseline(root))
    trimmed = copy.deepcopy(manifest)
    dropped = trimmed["cases"][0]["id"]
    trimmed["cases"] = trimmed["cases"][1:]
    left = _per_id(_run(root, trimmed))
    held = all(reference[k] == v for k, v in left.items())
    return held, "dropped %s; %d remaining verdicts %s" % (
        dropped, len(left), "unchanged" if held else "moved")


def repeat(root: pathlib.Path) -> tuple[bool, str]:
    first = _per_id(baseline(root))
    second = _per_id(baseline(root))
    return _compare(first, second, "verdicts of two identical runs")


def swap_paths(root: pathlib.Path) -> tuple[bool, str]:
    """Two cases with *different* verdicts exchange paths; each id must follow its path."""
    manifest = _manifest(root)
    reference = _per_id(baseline(root))
    swapped = copy.deepcopy(manifest)
    pair = None
    for i, first in enumerate(swapped["cases"]):
        for second in swapped["cases"][i + 1:]:
            if reference.get(first["id"]) != reference.get(second["id"]):
                pair = (first, second)
                break
        if pair:
            break
    if pair is None:
        return False, "no two cases disagree, so a path swap cannot be told from a relabel"
    a, b = pair
    a["path"], b["path"] = b["path"], a["path"]
    after = _per_id(_run(root, swapped))
    expected = {a["id"]: reference[b["id"]], b["id"]: reference[a["id"]]}
    followed = all(after.get(k) == v for k, v in expected.items())
    if followed:
        return True, "%s %s<->%s %s: each id now reports the other package's verdict" % (
            a["id"], reference[a["id"]], b["id"], reference[b["id"]])
    return False, "%s and %s kept %s and %s; the label decided, not the path" % (
        a["id"], b["id"], after.get(a["id"]), after.get(b["id"]))


RELATIONS = (("order", order), ("relabel", relabel), ("subset", subset), ("repeat", repeat))
CONTROLS = (("control:path-decides", swap_paths),)


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    if not (root / CONF / "manifest.json").is_file():
        return BLOCKED, [Check("corpus:readable", "unknown", "%s/manifest.json missing" % CONF)]
    checks: list[Check] = []
    for name, fn in RELATIONS + CONTROLS:
        ok, why = fn(root)
        checks.append(Check(name, GATE_PASS if ok else GATE_FAIL, why))
    return (READY if all(c.verdict == GATE_PASS for c in checks) else BLOCKED), checks


def summary(root: pathlib.Path) -> str:
    rows = baseline(root)
    return json.dumps({"cases": len(rows), "ok": sum(1 for r in rows if r["ok"]),
                       "relations": len(RELATIONS), "controls": len(CONTROLS)}, sort_keys=True)

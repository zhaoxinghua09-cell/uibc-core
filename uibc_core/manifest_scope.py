"""The manifest is the whole truth about what gets judged - in both directions.

The corpus is a directory of packages plus a manifest naming 58 of them. Which one wins if
they disagree? Today only the manifest is read, so the answer is "the manifest" - but
nothing says so, and nothing would notice if the runner started globbing the directory, or
if a stray package left behind by a crashed build were picked up and judged as a 59th case.

Two directions, one module:

* **On disk, not registered** - run the corpus with one extra package dropped into
  `conformance/cases/` that the manifest does not name: a copy of a case this corpus
  already expects to `FAIL`, so it would be heard if it were judged. All 58 answers must
  stay identical and no 59th row may appear. Control: register the same directory and the
  run must judge it, failing exactly as its donor does - otherwise "nothing changed" could
  just mean "the copy was an empty folder".
* **Registered, not on disk** - a manifest naming a case whose directory is absent must
  stop the run. The dangerous alternative is not a crash; it is 57 clean rows silently
  standing in for the 58 that were promised.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import pathlib
import shutil
import tempfile

from uibc_core.corpus_metamorphic import CONF, RUNNER, _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "run_with_stranger", "summary"]

STRANGER = "zz-unlisted"
STRANGER_ID = "zz"


def _load_runner(root: pathlib.Path):
    spec = importlib.util.spec_from_file_location("uibc_unlisted_runner", pathlib.Path(root) / RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_with_stranger(root: pathlib.Path, manifest: dict, source: str | None = None) -> list[dict]:
    """Run the corpus as committed, optionally with one unregistered package beside it."""
    root = pathlib.Path(root)
    module = _load_runner(root)
    work = pathlib.Path(tempfile.mkdtemp(prefix="corpus-stranger-"))
    conf = work / CONF
    shutil.copytree(root / CONF / "cases", conf / "cases")
    if source:
        shutil.copytree(root / CONF / "cases" / source, conf / "cases" / STRANGER)
    (conf / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    module.CONF = str(conf)
    try:
        result = module.run_all(module.our_verifier)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return [{"id": r["id"], "verdict": r.get("verdict", "?"),
             "reported": sorted(r.get("reported") or [])} for r in result["rows"]]


def _rows(rows: list[dict]) -> dict[str, tuple]:
    return {r["id"]: (r["verdict"], tuple(sorted(r.get("reported") or []))) for r in rows}


def compare(before: list[dict], after: list[dict]) -> tuple[bool, list[Check]]:
    """Two runs of the same manifest must agree, and must not have gained a row."""
    checks: list[Check] = []
    left, right = _rows(before), _rows(after)
    extra = sorted(set(right) - set(left))
    missing = sorted(set(left) - set(right))
    checks.append(Check("rows:no-strangers", PASS if not extra and not missing else FAIL,
                        "%d rows without the unlisted package, %d with it%s%s" % (
                            len(left), len(right),
                            "" if not extra else "; unlisted rows appeared: " + ", ".join(extra[:6]),
                            "" if not missing else "; rows vanished: " + ", ".join(missing[:6]))))
    moved = sorted(k for k in set(left) & set(right) if left[k] != right[k])
    checks.append(Check("answers:unchanged", PASS if not moved else FAIL,
                        "%d of %d answers identical with an unregistered package beside them%s" % (
                            len(set(left) & set(right)) - len(moved), len(left),
                            "" if not moved else "; moved: " + ", ".join(moved[:6]))))
    return (READY if all(c.verdict == PASS for c in checks) else BLOCKED), checks


def _run_or_raise(root: pathlib.Path, manifest: dict, source: str | None) -> dict:
    """Like run_with_stranger, but reports an abort instead of pretending to have rows."""
    try:
        return {"rows": run_with_stranger(root, manifest, source), "error": None}
    except Exception as exc:  # noqa: BLE001 - the point is to record it, not to swallow it
        return {"rows": [], "error": "%s: %s" % (type(exc).__name__, exc)}


def absent_check(root: pathlib.Path, manifest: dict) -> Check:
    """A case named in the manifest but not on disk must stop the run, not vanish from it."""
    renamed = copy.deepcopy(manifest)
    renamed["cases"][0]["path"] = "cases/00-named-but-absent"
    outcome = _run_or_raise(root, renamed, None)
    if outcome["error"]:
        return Check("absent:not-silent", PASS,
                     "a listed case with no package stops the run (%s) instead of leaving %d "
                     "rows and calling them the answer" % (
                         outcome["error"].split(":")[0], len(manifest["cases"]) - 1))
    rows = outcome["rows"]
    silent = len(rows) == len(manifest["cases"]) - 1 and all(
        str(r["verdict"]).lower() == PASS for r in rows)
    return Check("absent:not-silent", FAIL if silent else PASS,
                 "a listed case with no package returned %d rows%s" % (
                     len(rows), "; the missing case was skipped and the rest reported clean"
                     if silent else ", and the absence was visible"))


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    manifest = _manifest(root)
    if not manifest.get("cases"):
        return BLOCKED, [Check("corpus:readable", UNKNOWN, "the manifest names no cases")]

    donor = next((c for c in manifest["cases"] if c.get("expected_result") == "FAIL"), None)
    if donor is None:
        return BLOCKED, [Check("donor:present", UNKNOWN,
                               "no case is expected to FAIL, so a smuggled package would look "
                               "like a passing one")]
    name = donor["path"].rsplit("/", 1)[-1]

    clean = run_with_stranger(root, manifest)
    dirty = run_with_stranger(root, manifest, name)
    verdict, checks = compare(clean, dirty)

    # Register the same directory: it must be judged, and fail exactly as its donor does.
    listed = copy.deepcopy(manifest)
    entry = copy.deepcopy(donor)
    entry["id"] = STRANGER_ID
    entry["path"] = "cases/" + STRANGER
    listed["cases"] = list(manifest["cases"]) + [entry]
    judged = _rows(run_with_stranger(root, listed, name))
    same = judged.get(STRANGER_ID) == _rows(clean).get(donor["id"])
    checks.append(Check("control:unlisted-would-be-judged", PASS if same else FAIL,
                        "registered, the copied package %s" % (
                            "is judged and answers exactly as %s does (%s)" % (
                                donor["id"], judged.get(STRANGER_ID, ("?",))[0])
                            if same else "was not judged the way %s is (%s)" % (
                                donor["id"], judged.get(STRANGER_ID, ("missing",))[0]))))

    # Naming: the stranger check itself must fail on a row set that gained one.
    smuggled = clean + [{"id": STRANGER, "verdict": "FAIL", "reported": ["S4"]}]
    _, c2 = compare(clean, smuggled)
    caught = next(c for c in c2 if c.name == "rows:no-strangers").verdict == FAIL
    checks.append(Check("control:stranger-seen", PASS if caught else FAIL,
                        "a 59th row %s" % ("was named" if caught else "went unseen")))

    checks.append(absent_check(root, manifest))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    manifest = _manifest(root)
    return json.dumps({"cases": len(manifest["cases"]), "stranger": STRANGER,
                       "stranger_registered": False}, sort_keys=True)

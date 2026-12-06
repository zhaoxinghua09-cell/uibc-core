"""The answer artifact itself must be well formed and internally consistent.

#674 validated the manifest before it judges a package. The other end of the pipeline is
the JSON the runner emits; nothing validated it either. An envelope could drop a case,
repeat an id, name a code the validator never emits, count the refused rows one way in
`refused` and another in the rows, or leave a row without its verdict field. Downstream
reports would read that artifact and repeat whatever inconsistency it carried.

This module runs `tools/run_conformance.py --json` on the real corpus and audits the
artifact, not the packages:

* the envelope carries `cases`, `passed`, `refused`, `rows`, `ok` with the expected types;
* the row ids are unique and cover exactly the manifest's ids - no stranger, no missing;
* every verdict is one of PASS / FAIL / INCONCLUSIVE;
* every reported code is declared in `conformance/coverage.json`;
* `refused` counts the FAIL rows, `passed` counts the rows produced;
* every row carries its verdict, reported/expected lists, and a note field.

Controls on a synthetic envelope: a duplicated id, a stranger id, a bad verdict, and a
`refused` count that disagrees with the rows must each be named.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

from uibc_core.corpus_metamorphic import CONF, _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary", "run_envelope", "ALLOWED_VERDICTS"]

ALLOWED_VERDICTS = {"PASS", "FAIL", "INCONCLUSIVE"}
RUNNER = "tools/run_conformance.py"
ENVELOPE_KEYS = ("cases", "passed", "refused", "rows", "ok")


def _declared_codes(root: pathlib.Path) -> set[str]:
    coverage = root / CONF / "coverage.json"
    if not coverage.is_file():
        return set()
    data = json.loads(coverage.read_text(encoding="utf-8"))
    return {item["id"] for item in data.get("checks", []) if isinstance(item, dict)}


def run_envelope(root: pathlib.Path) -> dict:
    """Run the real runner and return its parsed JSON envelope."""
    root = pathlib.Path(root)
    proc = subprocess.run(
        [sys.executable, RUNNER, "--json"],
        cwd=root, capture_output=True, text=True, check=False, timeout=300)
    return json.loads(proc.stdout)


def audit(root: pathlib.Path, envelope: dict | None = None,
          manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    envelope = envelope if envelope is not None else run_envelope(root)
    manifest = manifest if manifest is not None else _manifest(root)
    checks: list[Check] = []

    rows = envelope.get("rows")
    if not isinstance(rows, list):
        return BLOCKED, [Check("envelope:rows-list", FAIL,
                              "rows is not a list; envelope keys: %s" % sorted(envelope.keys()))]

    missing_keys = [k for k in ENVELOPE_KEYS if k not in envelope]
    checks.append(Check("envelope:keys", PASS if not missing_keys else FAIL,
                        "envelope carries cases/passed/refused/rows/ok%s" % (
                            "; missing: " + ", ".join(missing_keys) if missing_keys else "")))

    ids = [str(r.get("id", "")) for r in rows]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    checks.append(Check("rows:ids-unique", PASS if not dup else FAIL,
                        "row ids are unique%s" % ("; duplicates: " + ", ".join(dup) if dup else "")))

    manifest_ids = {str(c["id"]) for c in manifest.get("cases", [])}
    row_ids = set(ids)
    stranger = sorted(row_ids - manifest_ids)
    missing = sorted(manifest_ids - row_ids)
    checks.append(Check("rows:cover-manifest", PASS if not stranger and not missing else FAIL,
                        "rows cover the manifest exactly%s%s" % (
                            "; strangers: " + ", ".join(stranger) if stranger else "",
                            "; missing: " + ", ".join(missing) if missing else "")))

    bad_verdict = [r["id"] for r in rows if r.get("verdict") not in ALLOWED_VERDICTS]
    checks.append(Check("rows:verdict-vocabulary", PASS if not bad_verdict else FAIL,
                        "verdicts are PASS/FAIL/INCONCLUSIVE%s" % (
                            "; outside: " + ", ".join(bad_verdict) if bad_verdict else "")))

    declared = _declared_codes(root)
    unknown = sorted({code for r in rows for code in (r.get("reported") or [])
                      if declared and code not in declared})
    checks.append(Check("rows:reported-declared", PASS if not unknown else FAIL,
                        "reported codes are declared%s" % (
                            "; unknown: " + ", ".join(unknown) if unknown else "")))

    fail_count = sum(1 for r in rows if r.get("verdict") == "FAIL")
    refused = envelope.get("refused")
    refused_ok = isinstance(refused, int) and refused == fail_count
    checks.append(Check("counts:refused-agrees", PASS if refused_ok else FAIL,
                        "refused %s the %d FAIL rows" % (
                            "agrees with" if refused_ok else "does not match", fail_count)))

    cases = envelope.get("cases")
    passed = envelope.get("passed")
    counts_ok = isinstance(cases, int) and isinstance(passed, int) and cases == len(rows) and passed == cases
    checks.append(Check("counts:passed-agrees", PASS if counts_ok else FAIL,
                        "cases/passed match the row count (%d)%s" % (
                            len(rows), "" if counts_ok else
                            "; cases=%r passed=%r" % (cases, passed))))

    bad_fields = [r.get("id", "?") for r in rows
                  if not isinstance(r.get("reported"), list) or not isinstance(r.get("expected"), list)
                  or "note" not in r or "ok" not in r]
    checks.append(Check("row:fields", PASS if not bad_fields else FAIL,
                        "every row carries verdict/reported/expected/note/ok%s" % (
                            "; malformed: " + ", ".join(bad_fields) if bad_fields else "")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    return json.dumps({"rows": len(env.get("rows", [])),
                       "refused": env.get("refused"), "ok": env.get("ok")}, sort_keys=True)

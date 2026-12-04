"""One id space, one owner of each id - and the answer must not depend on array order.

The competitive failure this answers, taken from a sibling project's round 23: two
records claimed the same id, nothing refused them, references were resolved through
a dict built from the record set, and the verdict flipped with the order of the
array.

```
wrong twin first   -> pass
wrong twin last    -> fail F11
```

The judge's answer was decided by which duplicate came later in the file. That is
not a property of the record; it is a property of the sort order of a JSON array.
Any fixture set with one duplicated row could flip silently, and `disagreed=0`
would still print.

This repository has the same shape in four places, each a list projected into a
dict or a set: case directories (`conformance/cases/<id>-...`), oracle case names,
check ids in `conformance/coverage.json`, reason codes in
`docs/CLAIM-REASONS.json`. So `audit()` checks:

- `space:unique:<space>` - within each space, no id appears twice;
- `space:prefix` - a case id is taken from the directory name before the first
  dash, so two directories sharing that prefix are one id claimed by two cases;
- `space:disjoint` - a case id and an oracle case name may not be the same string,
  because "17" would then mean two different things depending on which reader
  asked;
- `pairs:resolve` - every case id a check claims resolves to exactly one
  directory; a resolver that silently keeps the last of two twins is the defect;
- `control:duplicate-detected` - a set known to contain a duplicate must be
  reported, with the colliding id named, or the detector is blind;
- `control:order-invariance` - the same set in two orders must produce the same
  verdict, so a green cannot come from the order of a list.

`space:disjoint` compares case ids against oracle names only where both spaces are
populated; a repository with no oracle cases is not failed for a collision it
cannot have.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "case_ids", "case_twins", "oracle_names", "check_ids", "reason_codes", "summary"]

CASES = "conformance/cases"
ORACLE = "conformance/oracle/cases"
COVERAGE = "conformance/coverage.json"
REASONS = "docs/CLAIM-REASONS.json"


def _dirs(base: pathlib.Path) -> list[str]:
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir())


def case_ids(root: pathlib.Path) -> list[str]:
    """The id a case directory carries: everything before the first dash."""
    return [name.split("-")[0] for name in _dirs(pathlib.Path(root) / CASES)]


def case_twins(root: pathlib.Path) -> list[tuple[str, list[str]]]:
    """Ids claimed by more than one case directory, with the claiming names."""
    by_id: dict[str, list[str]] = {}
    for name in _dirs(pathlib.Path(root) / CASES):
        by_id.setdefault(name.split("-")[0], []).append(name)
    return sorted((k, v) for k, v in by_id.items() if len(v) > 1)


def oracle_names(root: pathlib.Path) -> list[str]:
    return _dirs(pathlib.Path(root) / ORACLE)


def check_ids(root: pathlib.Path) -> list[str]:
    path = pathlib.Path(root) / COVERAGE
    if not path.is_file():
        return []
    return [c["id"] for c in json.loads(path.read_text(encoding="utf-8"))["checks"]]


def reason_codes(root: pathlib.Path) -> list[str]:
    path = pathlib.Path(root) / REASONS
    if not path.is_file():
        return []
    return [r["code"] for r in json.loads(path.read_text(encoding="utf-8"))["reasons"]]


def duplicates(values: list[str]) -> list[str]:
    """Ids appearing more than once, in order of first appearance."""
    seen: dict[str, int] = {}
    for v in values:
        seen[v] = seen.get(v, 0) + 1
    return [v for v, n in seen.items() if n > 1]


def resolve(ids: list[str], directories: list[str]) -> dict[str, str | None]:
    """Map an id to its directory; a twin claims one id twice, so the map holds None."""
    out: dict[str, str | None] = {}
    for name in directories:
        key = name.split("-")[0]
        out[key] = None if key in out else name
    for i in ids:
        out.setdefault(i, None)
    return out


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    checks: list[Check] = []

    spaces = {
        "cases": case_ids(root),
        "oracle": oracle_names(root),
        "checks": check_ids(root),
        "reasons": reason_codes(root),
    }
    for name, ids in spaces.items():
        dup = duplicates(ids)
        if not ids:
            checks.append(Check("space:unique:" + name, UNKNOWN, "space is empty here"))
        elif dup:
            checks.append(Check("space:unique:" + name, FAIL,
                                "%d id(s) appear twice: %s" % (len(dup), ", ".join(dup[:6]))))
        else:
            checks.append(Check("space:unique:" + name, PASS, "%d ids, all distinct" % len(ids)))

    twins = case_twins(root)
    if twins:
        checks.append(Check("space:prefix", FAIL, "%d id(s) claimed by two case directories: %s" % (
            len(twins), "; ".join("%s -> %s" % (k, " / ".join(v)) for k, v in twins[:3]))))
    else:
        checks.append(Check("space:prefix", PASS,
                            "%d case directories, each prefix claimed once" % len(_dirs(root / CASES))))

    both = set(spaces["cases"]) & set(spaces["oracle"])
    if not both:
        checks.append(Check("space:disjoint", PASS, "no string means both a case and an oracle case"))
    else:
        checks.append(Check("space:disjoint", FAIL,
                            "%d string(s) name both a case and an oracle case: %s" % (
                                len(both), ", ".join(sorted(both)[:6]))))

    claimed, malformed = _claimed_case_ids(root)
    resolved = resolve(claimed, _dirs(root / CASES))
    unresolved = [i for i in claimed if not resolved.get(i)]
    if malformed:
        checks.append(Check("coverage:shape", FAIL,
                            "%d case id(s) are not strings: %s" % (
                                len(malformed), ", ".join(malformed[:4]))))
    else:
        checks.append(Check("coverage:shape", PASS, "every claimed case id is a string"))
    if not claimed:
        checks.append(Check("pairs:resolve", UNKNOWN, "no check claims a case here"))
    elif unresolved:
        checks.append(Check("pairs:resolve", FAIL,
                            "%d claimed case id(s) do not resolve to exactly one directory: %s" % (
                                len(unresolved), ", ".join(unresolved[:6]))))
    else:
        checks.append(Check("pairs:resolve", PASS,
                            "%d claimed case id(s) each resolve to one directory" % len(claimed)))

    # control 1: a known duplicate must be reported, with the id named.
    planted = ["S1", "S2", "S1"]
    found = duplicates(planted)
    checks.append(Check("control:duplicate-detected", PASS if found == ["S1"] else FAIL,
                        "planted duplicate reported as %r" % (found,)))

    # control 2: a twin must not let array order decide; both orders resolve to None.
    a = resolve(["11"], ["11-a", "11-wrong"])
    b = resolve(["11"], ["11-wrong", "11-a"])
    same_answer = a == b and a["11"] is None
    checks.append(Check("control:order-invariance", PASS if same_answer else FAIL,
                        "a twin resolved to %r in one order and %r in the other" % (
                            a.get("11"), b.get("11"))))

    return (READY if all(c.verdict == PASS for c in checks) else BLOCKED), checks


def _coverage_checks(root: pathlib.Path) -> list[dict]:
    path = pathlib.Path(root) / COVERAGE
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["checks"]


def _claimed_case_ids(root: pathlib.Path) -> tuple[list[str], list[str]]:
    """Case ids the checks claim; entries that are not strings are named, not crashed on."""
    ids: list[str] = []
    malformed: list[str] = []
    for check in _coverage_checks(root):
        for entry in check.get("cases", []) or []:
            if isinstance(entry, str):
                ids.append(entry)
            else:
                malformed.append("%s under %s" % (type(entry).__name__, check.get("id", "?")))
    return sorted(set(ids)), malformed


def summary(root: pathlib.Path) -> str:
    root = pathlib.Path(root)
    return json.dumps({
        "cases": len(case_ids(root)),
        "oracle": len(oracle_names(root)),
        "checks": len(check_ids(root)),
        "reasons": len(reason_codes(root)),
        "twins": len(case_twins(root)),
    }, sort_keys=True)

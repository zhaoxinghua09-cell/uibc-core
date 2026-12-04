"""Every conformance case belongs to exactly one family, and no family is empty.

Measured 2026-12-04: 58 case directories sat in one flat list, and nothing in the
repository could say whether a new directory was *in* the corpus or beside it.
docs/FAMILIES.json puts them in 12 families; this tool is the thing that keeps the
map honest, because a map that is only read has already drifted -- the first draft
of the map left cases 16 and 35 out and looked perfectly fine to a human reader.

The check is deliberately dull: numbers only, no case bodies, no network, no token.
It has to be able to fail on a one-line mistake, which is the only kind of mistake
a map like this ever makes.
"""

import argparse
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP_PATH = os.path.join("docs", "FAMILIES.json")
CASES_ROOT = os.path.join("conformance", "cases")
NUMBERED = re.compile(r"^(\d{2})-")


def case_numbers(cases_root):
    """The case numbers the tree actually has, as strings like '07'."""
    out = []
    for name in sorted(os.listdir(cases_root)):
        match = NUMBERED.match(name)
        if match and os.path.isdir(os.path.join(cases_root, name)):
            out.append(match.group(1))
    return out


def load_map(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def check(doc, cases_root):
    """Every number in the tree in exactly one family, and nothing else.

    Returns (violations, counts). Violations are short strings a person can act on;
    they are never a bare boolean, because 'the map is stale' is not a fix.
    """
    violations = []
    on_disk = set(case_numbers(cases_root))
    families = doc.get("families") or {}
    if not families:
        violations.append("the map declares no families at all")

    seen = {}
    for family, spec in sorted(families.items()):
        members = [str(case).zfill(2) for case in (spec.get("cases") or [])]
        if not members:
            violations.append("family %s has no cases - an empty family is a label, not a family" % family)
        for case in members:
            if case not in on_disk:
                violations.append("family %s points at case %s, which is not in %s" % (family, case, CASES_ROOT))
            if case in seen:
                violations.append("case %s is in both %s and %s - one case, one family" % (case, seen[case], family))
            seen[case] = family

    for case in sorted(on_disk - set(seen)):
        violations.append("case %s is in no family" % case)

    counts = {"on_disk": len(on_disk), "assigned": len(set(seen) & on_disk), "families": len(families)}
    return violations, counts


def _write_fixture(tmp, families, case_numbers):
    os.makedirs(os.path.join(tmp, "docs"))
    os.makedirs(os.path.join(tmp, "conformance", "cases"))
    for number in case_numbers:
        os.makedirs(os.path.join(tmp, "conformance", "cases", "%s-a-case" % number))
    with open(os.path.join(tmp, "docs", "FAMILIES.json"), "w", encoding="utf-8") as handle:
        json.dump({"schema": "uibc.conformance.families/1", "families": families}, handle)


def self_test():
    """Five fixtures: the good map, and each of the four ways it breaks."""
    passed = 0
    total = 0

    def expect(label, families, case_numbers, should_fail):
        nonlocal passed, total
        total += 1
        with tempfile.TemporaryDirectory() as tmp:
            _write_fixture(tmp, families, case_numbers)
            violations, _counts = check(
                load_map(os.path.join(tmp, "docs", "FAMILIES.json")),
                os.path.join(tmp, "conformance", "cases"))
        ok = bool(violations) == should_fail
        print("  %-46s %s" % (label, "ok" if ok else "FAIL: %s" % (violations or "no violation raised")))
        if ok:
            passed += 1

    good = {"F-a": {"cases": ["01", "02"]}, "F-b": {"cases": ["03"]}}
    expect("a complete map passes", good, ["01", "02", "03"], False)
    expect("a case in no family fails", good, ["01", "02", "03", "04"], True)
    expect("a case in two families fails", {"F-a": {"cases": ["01", "02"]}, "F-b": {"cases": ["02", "03"]}}, ["01", "02", "03"], True)
    expect("a family pointing at a missing case fails", {"F-a": {"cases": ["01", "09"]}, "F-b": {"cases": ["02"]}}, ["01", "02"], True)
    expect("an empty family fails", {"F-a": {"cases": ["01"]}, "F-empty": {"cases": []}}, ["01"], True)
    print("self-test %d/%d" % (passed, total))
    return 0 if passed == total else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true", help="run the fixtures instead of the repository map")
    parser.add_argument("--root", default=ROOT, help="repository root to check (default: this checkout)")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    map_path = os.path.join(args.root, MAP_PATH)
    cases_root = os.path.join(args.root, CASES_ROOT)
    if not os.path.isfile(map_path):
        print("MAP MISSING: %s - the map is not in this tree, so nothing can be checked" % MAP_PATH)
        return 3
    violations, counts = check(load_map(map_path), cases_root)
    print("%d case directories, %d families, %d assigned" % (counts["on_disk"], counts["families"], counts["assigned"]))
    if violations:
        for violation in violations:
            print("VIOLATION: %s" % violation)
        return 1
    print("OK: every case in exactly one family, every family non-empty")
    return 0


if __name__ == "__main__":
    sys.exit(main())

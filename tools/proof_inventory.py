"""What proof bytes we ship, who is supposed to check them, and which ones a test names.

Round 32 measured a comparable axis across six other projects: *of the proof-format files
this repository ships outside `tests/`, how many does a test name?* The answer for this
repository was 8 of 100. That number is uncomfortable and it is also not yet a finding,
because 100 files of five different kinds are not 100 of the same thing:

  * a release anchor is the point of the release and is checked by an outside party;
  * a CA certificate is baggage for a verifier and is checked by being used, not named;
  * a foreign vector is somebody else's bytes, kept so our reader can be tested against
    a producer we do not control;
  * the receipt's own `.ots` is checked by `anchor_ots.py --verify`, a command a stranger
    runs, not by a unit test that reads the file.

Counting all of them against one denominator says "we are at 8%" without saying whether
8% is the wrong number or the wrong denominator. This tool splits the denominator, names
the checker for each class, and lists what is neither named nor checked by a command -
which is the only part of the 100 that is a defect.

The classification is by directory, written down here rather than inferred, so that a file
landing in a new directory shows up as UNCLASSIFIED instead of being silently absorbed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROOF_EXT = (".ots", ".sig", ".bundle", ".att", ".intoto", ".pem", ".crt", ".jws", ".asc", ".gpg")

# class -> (predicate on the repo-relative path, who verifies it, how)
CLASSES = [
    ("release-anchor",
     lambda p: p.startswith("anchors/attestations/"),
     "`tools/check_release_anchors.py`, and an outside party running `docs/OUTSIDER-RERUN.md`",
     "named"),
    ("superseded-anchor",
     lambda p: p.startswith("docs/anchor-history/"),
     "`tests/test_anchor_history.py`, which re-parses each .ots offline and checks the block height",
     "named"),
    ("oracle-ca",
     lambda p: p.startswith("conformance/oracle/") and p.endswith(".pem"),
     "used as trust material by the conformance runner; a test asserts the token verifies against it",
     "used"),
    ("fetched-key",
     lambda p: p.startswith("tools/out/") and p.endswith(".pem"),
     "fetched at run time by `tools/anchor_rekor.py` / `tools/anchor_tsa.py`; never trusted from the tree alone",
     "regenerated"),
    ("foreign-vector",
     lambda p: p.startswith("docs/foreign-vectors/"),
     "`tools/ccs_canonicalization_crossrun.py` and the negative-signature test, which require a refusal",
     "named"),
    ("bundle-case",
     lambda p: p.startswith("docs/outsider-bundle/"),
     "`tools/outsider_bundle.py`, which must accept the allow case and refuse the tampered one",
     "named"),
    ("old-root-anchor",
     lambda p: p.startswith("docs/anchors/") or p.startswith("timestamps/"),
     "`docs/anchors/README.md` records when each was taken; nothing re-verifies them, and none is cited as current",
     "historical"),
    ("generated-status-proof",
     lambda p: p.startswith("tools/out/") and p.endswith(".ots"),
     "produced by `tools/release_status.py`; it proves a status file that is regenerated, so it is gitignored output, not evidence",
     "regenerated"),
    ("own-receipt-proof",
     lambda p: p == "docs/outsider-rerun-receipt.json.ots",
     "`tools/anchor_ots.py --verify`, run by whoever re-runs the receipt",
     "named"),
]


def classify(rel):
    for name, pred, who, how in CLASSES:
        if pred(rel):
            return name, who, how
    return "UNCLASSIFIED", "", ""


def shipped():
    out = []
    for dp, dn, fn in os.walk(REPO):
        if ".git" in dp.split(os.sep):
            continue
        rel_dir = os.path.relpath(dp, REPO)
        for f in fn:
            if not f.endswith(PROOF_EXT):
                continue
            rel = f if rel_dir == "." else os.path.join(rel_dir, f).replace(os.sep, "/")
            parts = rel.split("/")[:-1]
            if any(p in ("test", "tests", "testdata", "fixtures") for p in parts):
                continue
            out.append(rel)
    return sorted(out)


def named_by_a_test():
    names = set()
    for rel in shipped():
        names.add(os.path.basename(rel))
    hit = set()
    many = set()
    tdir = os.path.join(REPO, "tests")
    files = sorted(os.listdir(tdir)) if os.path.isdir(tdir) else []
    for name in files:
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        try:
            with open(os.path.join(tdir, name), encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        for base in names:
            if base in text:
                hit.add(base)
        for rel in shipped():
            if rel in text:
                many.add(rel)
    return hit, many


def reading():
    files = shipped()
    hit, path_hit = named_by_a_test()
    classes = {}
    for rel in files:
        cls, who, how = classify(rel)
        c = classes.setdefault(cls, {"files": 0, "named": 0, "named_by_path": 0,
                                     "who": who, "how": how, "examples": [], "unnamed": []})
        c["files"] += 1
        if os.path.basename(rel) in hit:
            c["named"] += 1
        else:
            c["unnamed"].append(rel)
        if rel in path_hit:
            c["named_by_path"] += 1
        if len(c["examples"]) < 3:
            c["examples"].append(rel)
    return {"total": len(files), "named": sum(c["named"] for c in classes.values()),
            "named_by_path": sum(c["named_by_path"] for c in classes.values()),
            "classes": classes,
            "unclassified": classes.get("UNCLASSIFIED", {}).get("files", 0)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    r = reading()
    if args.json:
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0
    print("PROOF INVENTORY (a reading, not a gate)")
    print("  proof-format files shipped outside tests/   %d" % r["total"])
    print("  a test names its basename somewhere          %d" % r["named"])
    print("  a test names its full path                   %d" % r["named_by_path"])
    print("  %-20s %6s %6s %7s  %s" % ("class", "files", "base", "path", "who verifies it"))
    for cls in sorted(r["classes"], key=lambda c: -r["classes"][c]["files"]):
        c = r["classes"][cls]
        print("  %-20s %6d %6d %7d  %s" % (cls, c["files"], c["named"], c["named_by_path"],
                                         (c["who"] or "NOBODY NAMED")[:64]))
    if r["unclassified"]:
        print("  UNCLASSIFIED: %d file(s) landed in a directory no class claims:" % r["unclassified"])
        for rel in r["classes"]["UNCLASSIFIED"]["unnamed"][:10]:
            print("    " + rel)
    print("  'named' is the weaker bar: a basename appearing in any tests/test_*.py, including a")
    print("  comment. The column that matters is 'who verifies it' - a class with an empty one is")
    print("  a set of bytes nobody has said how to check.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        os._exit(0)

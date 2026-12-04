"""Do the points rest on files, or on names?

The reproduction ruler (`tools/repro_axis.py`) gives one point for each of: a CI
workflow, a conformance corpus, a root entry script, a hash manifest. It looks
at *names* in the tree. So a repository can score 4/4 with four files of zero
bytes - a table that looks measured and is not, which is the exact defect this
project keeps hunting in other people's work.

The rule is deliberately not changed here: changing it would move every
historical reading and make the 2026-12-01..2026-12-02 numbers incomparable.
This is a separate audit that says, per object, which points would collapse if a
name had to carry content.

Emptiness is read from the git object id, not from the file size, because the
ruler's clones are `--filter=blob:none`: the size column is blank there, but the
blob hash is always present, and every empty file in git shares one hash.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

EMPTY_BLOBS = ("e69de29bb2d1d6434b8b29ae775ad8c2e48c5391", "e69de29bb2d")


def thin_axes(empty_by_axis):
    """Axes where every matched file is empty, i.e. the point rests on nothing."""
    thin = []
    for axis in ("ci", "corpus", "entry", "sums"):
        matched = empty_by_axis.get(axis, [])
        if matched and all(matched):
            thin.append(axis)
    return thin


def read_tree(clone):
    """(names, empty-flags) for a clone, without needing the blobs themselves."""
    r = subprocess.run(["git", "-C", str(clone), "ls-tree", "-r", "HEAD"],
                       capture_output=True, text=True, timeout=180)
    names, empty = [], {}
    for line in r.stdout.splitlines():
        meta, _, path = line.partition("\t")
        if not path.strip():
            continue
        parts = meta.split()
        names.append(path)
        empty[path] = len(parts) >= 3 and parts[2].startswith(EMPTY_BLOBS)
    return names, empty


def audit(snapshot, work, regex):
    doc = json.loads(Path(snapshot).read_text(encoding="utf-8"))
    out = []
    for row in doc.get("rows", []):
        if row.get("status") != "OK":
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", row["name"].lower())[:24]
        clone = Path(work) / slug
        if not clone.exists():
            out.append({"name": row["name"], "status": "NO_LOCAL_CLONE"})
            continue
        names, empty = read_tree(clone)
        head = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()[:12]
        axes = {
            "ci": [empty[n] for n in names if regex["CI"].match(n)],
            "corpus": [empty[n] for n in names if regex["CORPUS"].match(n) and regex["EXT"].search(n)],
            "entry": [empty[n] for n in names if regex["ENTRY"].match(n)
                      and not n.lower().endswith((".html", ".md", ".txt", ".json"))],
            "sums": [empty[n] for n in names if regex["SUMS"].search(n)],
        }
        thin = thin_axes(axes)
        out.append({"name": row["name"], "score": row["score"], "head_now": head,
                    "head_in_snapshot": row.get("head"),
                    "head_matches": head == row.get("head"),
                    "thin": thin, "files": len(names)})
    flagged = [r for r in out if r.get("thin")]
    return {
        "kind": "axis_thin_audit",
        "about": "which reproduction points rest on zero-byte files only",
        "snapshot": Path(snapshot).name,
        "rows": out,
        "totals": {"rows": len(out), "flagged": len(flagged),
                   "points_resting_on_nothing": sum(len(r["thin"]) for r in flagged)},
        "limit": "reads blobs' object ids on the same clones the ruler used; the score itself is "
                 "unchanged, and the test is weak by design: a file of two bytes passes it",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default="docs/repro-axis-snapshot.json")
    ap.add_argument("--work", required=True, help="directory holding the ruler's clones")
    ap.add_argument("--out", default="docs/axis-thin-audit.json")
    ap.add_argument("--check", action="store_true", help="compare against the committed audit, no write")
    a = ap.parse_args()
    import repro_axis as ra
    result = audit(a.snapshot, a.work, {"CI": ra.CI, "CORPUS": ra.CORPUS, "EXT": ra.CORPUS_EXT,
                                        "ENTRY": ra.ENTRY, "SUMS": ra.SUMS})
    skipped = [r["name"] for r in result["rows"] if r.get("status") == "NO_LOCAL_CLONE"]
    for r in result["rows"]:
        if r.get("status") == "NO_LOCAL_CLONE":
            print(f"SKIP {r['name']}: no local clone")
            continue
        mark = f"thin={r['thin']}" if r["thin"] else ""
        warn = "" if r["head_matches"] else f"  HEAD NOW {r['head_now']} != SNAPSHOT {r['head_in_snapshot']}"
        print(f"{r['score']}/4 {r['name'][:24]:24} {mark}{warn}")
    # On 2026-12-03 this tool was pointed at an empty --work, skipped two of
    # eighteen objects and wrote the audit anyway: 'thin: 0/18' from sixteen
    # rows, i.e. a sample wearing the name of an audit. A row it cannot look at
    # makes the artefact wrong by construction, so nothing is written.
    if skipped:
        print(f"refusing to write: {len(skipped)} of {len(result['rows'])} rows have no local clone "
              f"under {a.work} ({', '.join(skipped[:4])}{' ...' if len(skipped) > 4 else ''})")
        print("point --work at the directory the ruler's own clones live in; a partial audit is not an audit")
        sys.exit(3)
    print(f"thin: {result['totals']['flagged']}/{result['totals']['rows']} objects earn at least "
          f"one point from zero-byte files only")
    if a.check:
        have = json.loads(Path(a.out).read_text(encoding="utf-8"))
        sys.exit(0 if have["rows"] == result["rows"] else 2)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"written: {a.out}")


if __name__ == "__main__":
    main()

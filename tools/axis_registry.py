#!/usr/bin/env python3
"""The registry gate: an object on record may change state, but may not vanish.

Round 57 found five rows (duvera, useorgx, uibc-bench, UIBC/vectors, scvd)
that had scores in one table and no address at all; the honest handling was to
stop scoring them - but nothing stopped the next table from simply *dropping*
them. A dropped row is indistinguishable from a row that was never there, and
"the competitor set shrank" is a claim nobody would notice was false.

So the registry is the list of objects this project has ever measured or
declared; the snapshot is what was measured today. The rule:

  every registry object appears in the snapshot, unless it is declared
  `unresolved` - and an unresolved row carries no score, ever
  every snapshot row appears in the registry (new objects are added on purpose,
  not by accident)
  a registry object declared `measured` must appear in the snapshot with a url

Nothing here touches the network: it compares two committed files.
"""
import argparse
import json
import sys
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def coverage(snapshot_rows, registry_objects):
    """Return {missing, unregistered, url_missing, duplicates, ok}.

    missing        : on record, not in the snapshot, not declared unresolved
    unregistered   : in the snapshot, not on record
    url_missing    : declared measured / on record, but carries no url
    duplicates     : the same name twice on record
    """
    by_name = {}
    dup = []
    for o in registry_objects:
        name = o.get("name")
        if name in by_name:
            dup.append(name)
        by_name[name] = o

    snap_names = {r.get("name") for r in snapshot_rows}

    missing, url_missing, scored_while_unresolved = [], [], []
    for name, o in by_name.items():
        if o.get("status") == "unresolved":
            # Declared unresolvable, so it must not also be scored in the
            # snapshot: "we cannot open it" and "it scored 2" cannot both hold.
            for r in snapshot_rows:
                if r.get("name") == name and r.get("score") is not None:
                    scored_while_unresolved.append(name)
            continue
        if name not in snap_names:
            missing.append(name)
        if not (o.get("url") or "").strip():
            url_missing.append(name)

    unregistered = sorted(n for n in snap_names if n not in by_name)

    problems = bool(missing or unregistered or url_missing or dup or scored_while_unresolved)
    return {"missing": sorted(missing), "unregistered": unregistered,
            "url_missing": sorted(url_missing), "duplicates": sorted(set(dup)),
            "scored_while_unresolved": sorted(scored_while_unresolved),
            "ok": not problems,
            "on_record": len(by_name), "measured_today": len(snap_names),
            "unresolved": sorted(n for n, o in by_name.items() if o.get("status") == "unresolved")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", nargs=2, metavar=("SNAPSHOT", "REGISTRY"),
                    help="compare a measured snapshot with the registry of objects on record")
    a = ap.parse_args()

    if not a.check:
        ap.print_help()
        sys.exit(2)

    snap, reg = a.check
    rows = load(snap).get("rows", [])
    objs = load(reg).get("objects", [])
    r = coverage(rows, objs)
    for k in ("missing", "unregistered", "url_missing", "duplicates", "scored_while_unresolved"):
        if r[k]:
            print(f"{k.upper():12} " + ", ".join(str(x) for x in r[k]))
    print(f"registry: {r['on_record']} on record, {r['unresolved'] and len(r['unresolved']) or 0} unresolved, "
          f"{r['measured_today']} measured in the snapshot -> {'PASS' if r['ok'] else 'FAIL'}")
    sys.exit(0 if r["ok"] else 2)


if __name__ == "__main__":
    main()

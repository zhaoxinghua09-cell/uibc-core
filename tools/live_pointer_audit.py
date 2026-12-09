#!/usr/bin/env python3
"""Count where the old repository name is still live, and say what each hit is.

The repository moved from `zhaoxinghua09-cell/uibc-core` to `UIBC/uibc-core`.
GitHub serves a 301, so nothing breaks -- which is exactly why the old name
survived: a redirect makes a wrong pointer look like a working one. Rounds #841,
#845 and #848 fixed the pointers that were found by hand, one file at a time; "the
rest" was described in reports as "about a hundred places", which is a guess, not
a count.

This tool counts. Every occurrence of the old slug in a tracked text file gets
exactly one class, and the classes are not judgement calls:

  identifier   the string is a name, not an address: the MCP registry name
               `io.github.zhaoxinghua09-cell/uibc-core` (assigned at publication),
               a JSON-Schema `$id`, a Software-Heritage origin, an anchored pin.
               Renaming these would break the thing that references them.
  record       a measurement that happened before the move: dated evidence,
               changelogs, run records, PR/issue permalinks. Rewriting a record
               to match today would falsify it.
  live-command a command a reader will paste today: `git clone`, `curl`,
               `codeload`, `raw.githubusercontent`, `gh ... --repo`, a
               GitHub Action `uses:`. The redirect hides it; the reader still
               ends up on a name the project no longer uses.
  live-other   a URL or name a reader or program will follow, in neither of the
               above forms. Needs a decision, and is listed rather than guessed.

The corpus is the git index when there is one. A source distribution has no
`.git`, so `git ls-files` returns nothing; this tool used to print "0 occurrences
... live pointers: 0" in that case -- a green light with no corpus behind it.
The `sdist-self-check` job caught that: a test that passes on an empty corpus
proves nothing. The tool now falls back to a filesystem walk, records which
corpus it used, and exits 7 when it walked a tree and found nothing, instead of
reporting the absence of hits as a result.

    python3 tools/live_pointer_audit.py            # report, exit 1 if live hits
    python3 tools/live_pointer_audit.py --write    # also write docs/live-pointer-audit.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(HERE, "docs", "live-pointer-audit.json")
OLD = "zhaoxinghua09-cell/uibc-core"
NEW = "UIBC/uibc-core"

# Directories that are records by construction: they hold dated measurements.
RECORD_DIRS = ("docs/evidence/", "docs/external-review/", "audit/", "anchors/pins/",
               "drafts/", "dist/", "docs/rulers/", "docs/upstream-package/")
# Files that are records by construction, or that quote one verbatim.
RECORD_FILES = ("CHANGELOG.md", "docs/RUN-RECORD-linux-20261119.md",
                "docs/REVIEW-LOG.md", "docs/expert-review-2026-09-18.md",
                "docs/NAME-COLLISIONS.md", "docs/GATE-RESULTS.md",
                "docs/LGD-MedAI_问题应对手册.md",
                "tests/test_live_repository_identity.py",
                "tests/test_account_gate.py", "tests/test_adoption_state.py",
                "tests/test_outsider_entry.py", "tests/test_repro_axis_gate.py")
# The instruments name the old slug in order to count it. Skipping them is not a
# fresh judgement: counting the counter made the total read 267 instead of 180,
# and every one of those extra hits was this file talking about itself.
SELF_FILES = ("tools/live_pointer_audit.py", "tests/test_live_pointer_audit.py",
              "docs/live-pointer-audit.json")
IDENTIFIER_PATTERNS = (
    "io.github." + OLD,
    "$id", "$schema", "swh:1:", "swhid", "anchors/pins",
)
COMMAND_PATTERNS = (
    "git clone", "curl ", "wget ", "codeload.github.com", "raw.githubusercontent.com",
    "gh attestation", "gh api", "uses:", "--repo ",
)
URL_PATTERN = re.compile(r"https?://[^\s)\]\"<>]+")
SUFFIXES = (".md", ".txt", ".json", ".html", ".yml", ".yaml", ".py",
            ".cff", ".bib", ".svg", ".csv", ".js", ".mjs", ".toml")
SKIP_DIRS = (".git", "__pycache__", ".pytest_cache", "build", "dist", "node_modules",
             ".tox", "htmlcov", ".mypy_cache", "subdist")

# What the last scan actually measured: {"source": "git-index"|"filesystem-walk",
# "files": n}. A run is only a measurement if it says which corpus it read.
LAST = {}


def corpus():
    """The files to read, and where the list came from.

    `git ls-files` is the right corpus in a clone and the wrong one in an sdist:
    an sdist has no `.git`, so it returns nothing. Falling back to a walk keeps
    the tool honest there, and naming the source keeps the caller honest.
    """
    out = subprocess.run(["git", "ls-files", "-z"], cwd=HERE, capture_output=True).stdout
    names = [p.decode("utf-8", "replace") for p in out.split(b"\0") if p]
    if names:
        return [n for n in names if n.endswith(SUFFIXES)], "git-index"
    walked = []
    for dirpath, dirnames, filenames in os.walk(HERE):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if not name.endswith(SUFFIXES):
                continue
            walked.append(os.path.relpath(os.path.join(dirpath, name), HERE).replace(os.sep, "/"))
    return walked, "filesystem-walk"


def classify(rel, line):
    """One label per occurrence. Order matters: name-forms first, then records."""
    if any(p in line for p in IDENTIFIER_PATTERNS):
        return "identifier"
    if rel.startswith(RECORD_DIRS) or rel in RECORD_FILES:
        return "record"
    if re.search(r"(pull|issues|commit|tree|blob)/", line) and "/releases/" not in line:
        return "record"
    if any(p in line for p in COMMAND_PATTERNS):
        return "live-command"
    return "live-other"


def scan():
    paths, source = corpus()
    LAST.clear()
    LAST.update({"source": source, "files": len(paths), "read": 0})
    hits = []
    for rel in paths:
        if rel in SELF_FILES:
            continue
        try:
            text = open(os.path.join(HERE, rel), encoding="utf-8", errors="ignore").read()
        except (IsADirectoryError, FileNotFoundError, OSError):
            continue
        LAST["read"] += 1
        if OLD not in text:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if OLD in line:
                hits.append({"file": rel, "line": i, "class": classify(rel, line),
                             "text": line.strip()[:160]})
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="write docs/live-pointer-audit.json")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    hits = scan()
    by_class = {}
    for h in hits:
        by_class.setdefault(h["class"], []).append(h)
    counts = {k: len(v) for k, v in sorted(by_class.items())}
    files = len({h["file"] for h in hits})

    # A walk that found nothing is not the same result as an index that found
    # nothing. The first means the corpus may be the wrong one; the second is a
    # real zero.
    source = LAST.get("source")
    measured = bool(hits) or source == "git-index"

    led = {"old": OLD, "new": NEW, "occurrences": len(hits), "files": files,
           "classes": counts,
           "corpus": {"source": source, "files": LAST.get("files", 0),
                      "read": LAST.get("read", 0), "measured": measured},
           "live": [h for h in hits if h["class"].startswith("live")]}
    if args.write:
        with open(LEDGER, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("written: %s" % os.path.relpath(LEDGER, HERE))
    if args.json:
        print(json.dumps(led, indent=2, sort_keys=True))
        return 7 if not measured else (
            1 if counts.get("live-command") or counts.get("live-other") else 0)

    print("%d occurrences of %s in %d files (corpus: %s, %d files read)"
          % (len(hits), OLD, files, source, LAST.get("files", 0)))
    for k in ("identifier", "record", "live-command", "live-other"):
        print("  %-13s %3d" % (k, counts.get(k, 0)))
    for h in led["live"]:
        print("  %-13s %s:%d  %s" % (h["class"], h["file"], h["line"], h["text"][:120]))
    if not measured:
        print("\nUNMEASURED: no git index here and no occurrence in the files on disk;"
              " this tree is not the repository, so a clean count here means nothing.")
        return 7
    live = len(led["live"])
    print("\nlive pointers: %d (commands %d, other %d)"
          % (live, counts.get("live-command", 0), counts.get("live-other", 0)))
    return 1 if live else 0


if __name__ == "__main__":
    sys.exit(main())

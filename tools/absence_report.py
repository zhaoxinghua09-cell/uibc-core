#!/usr/bin/env python3
"""Find the sentences where we admit something is not done, and see if anyone lists them.

The controls page carries a limits section, and a test now keeps that section from
shrinking. But the section was written by hand: it can be complete-looking and still
miss a limitation that a document states plainly three directories away.

This tool does not fix that, and it does not judge. It extracts, from every tracked
markdown page, the lines that read as an admission ("does not", "cannot", "no
third-party", "not covered", "we do not"), collapses them to a keyword signature, and
reports which signatures appear nowhere in the limits section of docs/CONTROLS.md.

A name in the report is not a defect: some admissions belong in a page about the log,
not in a list about our controls. The report exists so that the omission is a decision
someone made, rather than something nobody noticed.

`--check` exits 0 always - this is a reading, not a gate. Making it a gate would mean
asserting that prose is complete, which is the same mistake as trusting a list because
it is long.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTROLS = os.path.join(REPO, "docs", "CONTROLS.md")
SECTION = "## What this mechanism does not cover"

# Deliberately narrow. A bare "cannot" appears in every paragraph that explains a
# verification step; counting those produces hundreds of rows and a report nobody reads,
# which is worse than no report. What is collected here is a statement about *scope*:
# something we do not cover, do not prove, have not established, or refuse to claim.
ADMIT = re.compile(
    r"(not covered|does not cover|is not covered|not established|no third-party|"
    r"we have no|we do not|deliberately not|not a proof|cannot prove|not provable|"
    r"left open|not audited|not verified by|no proof of|nowhere to|not a release)",
    re.IGNORECASE,
)
STOP = {"the", "and", "that", "this", "with", "from", "into", "have", "does", "not",
        "are", "for", "but", "its", "our", "you", "can", "one", "only", "than", "them",
        "they", "what", "when", "which", "will", "would", "there", "here", "his", "her"}


def tracked_pages():
    try:
        out = subprocess.check_output(["git", "ls-files", "docs", "README.md"], cwd=REPO)
    except Exception:
        out = b""
    paths = [p for p in out.decode().splitlines() if p.endswith(".md")]
    if not paths:
        # No git here - an sdist, an unpacked archive, a copy someone made. The docs walk
        # alone would silently drop the root README, which is the page with the most
        # readers, so it is added explicitly rather than assumed to be inside docs/.
        for root, _dirs, files in os.walk(os.path.join(REPO, "docs")):
            paths += [os.path.relpath(os.path.join(root, f), REPO) for f in files if f.endswith(".md")]
        if os.path.exists(os.path.join(REPO, "README.md")):
            paths.append("README.md")
    return sorted(paths)


def signature(line):
    words = [w for w in re.findall(r"[a-z][a-z0-9-]{3,}", line.lower()) if w not in STOP]
    return " ".join(sorted(set(words))[:3])


def limits_text():
    if not os.path.exists(CONTROLS):
        return ""
    with open(CONTROLS, encoding="utf-8") as fh:
        text = fh.read()
    if SECTION not in text:
        return ""
    return text.split(SECTION, 1)[1]


def collect():
    section = limits_text().lower()
    rows, seen = [], set()
    for rel in tracked_pages():
        try:
            with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        except OSError:
            continue
        for n, line in enumerate(lines, 1):
            s = line.strip()
            if len(s) < 40 or not ADMIT.search(s):
                continue
            sig = signature(s)
            if not sig or (rel, sig) in seen:
                continue
            seen.add((rel, sig))
            # Matching a limitation to a sentence by keyword overlap does not work - the two
            # are paraphrases of each other by construction. What can be checked is narrower
            # and still useful: does the limits section cite the page that admits it?
            cited = (rel in section) or (os.path.basename(rel) in section)
            rows.append({"page": rel, "line": n, "signature": sig, "page_cited_in_limits": cited,
                         "text": s[:160]})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    rows = collect()
    pages = {}
    for r in rows:
        pages.setdefault(r["page"], {"n": 0, "cited": False})
        pages[r["page"]]["n"] += 1
        pages[r["page"]]["cited"] = pages[r["page"]]["cited"] or r["page_cited_in_limits"]
    cited = {p: v for p, v in pages.items() if v["cited"]}
    if args.json:
        print(json.dumps({"admissions": len(rows), "pages_with_admissions": len(pages),
                          "pages_cited_in_limits": len(cited),
                          "by_page": pages, "rows": rows}, indent=1, ensure_ascii=False))
        return 0
    print("ABSENCE REPORT (a reading, not a gate)")
    print("  pages scanned          %d" % len(tracked_pages()))
    print("  admissions found       %d" % len(rows))
    print("  pages carrying them    %d" % len(pages))
    print("  of those, cited in the limits section  %d" % len(cited))
    top = sorted(pages.items(), key=lambda kv: (-kv[1]["n"], kv[0]))
    print("  the pages that admit the most:")
    for p, v in top[:12]:
        mark = "cited" if v["cited"] else "     "
        print("    %-4s %-40s %d" % (mark, p, v["n"]))
    print("  A page that is not cited there is not a defect: some admissions belong to the page")
    print("  that owns the fact. The report makes the omission a decision instead of an oversight.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        os._exit(0)

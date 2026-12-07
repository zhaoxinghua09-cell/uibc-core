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


def pages_named_by_a_test():
    """Which markdown pages does some test file mention at all?

    A page is "named" when a `tests/test_*.py` mentions its path or its basename. This is
    a weaker thing than being asserted on - a test can name a page in a comment - and it
    is deliberately weak: the point of the reading below is to find the pages that nothing
    in `tests/` has ever heard of, not to grade the tests that do.
    """
    named = set()
    tdir = os.path.join(REPO, "tests")
    for name in sorted(os.listdir(tdir)) if os.path.isdir(tdir) else []:
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        try:
            with open(os.path.join(tdir, name), encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        for rel in tracked_pages():
            if rel in text or os.path.basename(rel) in text:
                named.add(rel)
    return named


# Three is the threshold at which a page is saying something about scope in more than
# passing: one admission can be a hedge inside a paragraph, three is a page whose job is
# to admit things. Reported, not enforced - a gate here would demand that every page be
# interesting to a test, which is a rule about taste dressed as a rule about evidence.
CONTENT_ORPHAN_THRESHOLD = 3


def content_orphans(pages, named):
    return {p: v["n"] for p, v in pages.items()
            if v["n"] >= CONTENT_ORPHAN_THRESHOLD and p not in named}


ADJUDICATION_PAGE = "docs/ABSENCE-ORPHANS.md"
ROW = re.compile(r"^\|\s*`(?P<page>[^`]+)`\s*\|\s*(?P<n>\d+)\s*\|")


def adjudications():
    """The decision table, read back as data: page -> the admission count it claims.

    The table says what will be done about each orphan. Until this existed, it was prose:
    a row could name a page that had been deleted, quote a count that had moved, or keep
    sitting there for a page that had stopped being an orphan. Those three are facts about
    the table, not tastes about the pages, so they are reading, not decoration.
    """
    path = os.path.join(REPO, ADJUDICATION_PAGE)
    try:
        with open(path, encoding="utf-8") as fh:
            return parse_adjudication(fh.read())
    except OSError:
        return {}


def parse_adjudication(text):
    rows = {}
    for line in text.splitlines():
        m = ROW.match(line.strip())
        if m:
            rows[m.group("page").strip()] = int(m.group("n"))
    return rows


def adjudication_findings(pages, named, table=None):
    if table is None:
        table = adjudications()
    orphans = content_orphans(pages, named)
    exists = {p: os.path.exists(os.path.join(REPO, p)) for p in table}
    return {
        "page": ADJUDICATION_PAGE,
        "rows": len(table),
        "orphans_without_a_decision": sorted(p for p in orphans if p not in table),
        "decisions_pointing_at_nothing": sorted(p for p, ok in exists.items() if not ok),
        "decisions_quoting_a_wrong_count": sorted(
            p for p in table if p in pages and pages[p]["n"] != table[p]),
        "decisions_whose_reason_is_gone": sorted(
            p for p in table if p in pages and pages[p]["n"] < CONTENT_ORPHAN_THRESHOLD
            or (p in table and p in named)),
        "counts": {p: {"claimed": table[p], "measured": pages[p]["n"] if p in pages else None}
                   for p in sorted(table)},
    }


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
    named = pages_named_by_a_test()
    orphans = content_orphans(pages, named)
    adj = adjudication_findings(pages, named)
    if args.json:
        print(json.dumps({"admissions": len(rows), "pages_with_admissions": len(pages),
                          "pages_cited_in_limits": len(cited),
                          "pages_named_by_a_test": len(named),
                          "content_orphan_threshold": CONTENT_ORPHAN_THRESHOLD,
                          "content_orphans": orphans,
                          "adjudication": adj,
                          "by_page": pages, "rows": rows}, indent=1, ensure_ascii=False))
        return 0
    print("ABSENCE REPORT (a reading, not a gate)")
    print("  pages scanned          %d" % len(tracked_pages()))
    print("  admissions found       %d" % len(rows))
    print("  pages carrying them    %d" % len(pages))
    print("  of those, cited in the limits section  %d" % len(cited))
    print("  pages any test names at all            %d" % len(named))
    print("  content orphans (>= %d admissions, no test names the page)  %d"
          % (CONTENT_ORPHAN_THRESHOLD, len(orphans)))
    top = sorted(pages.items(), key=lambda kv: (-kv[1]["n"], kv[0]))
    print("  the pages that admit the most:")
    for p, v in top[:12]:
        mark = "cited" if v["cited"] else "     "
        print("    %-4s %-40s %d" % (mark, p, v["n"]))
    print("  the decision table (%s): %d row(s)" % (adj["page"], adj["rows"]))
    print("    orphans with no decision      %d" % len(adj["orphans_without_a_decision"]))
    print("    decisions pointing at nothing %d" % len(adj["decisions_pointing_at_nothing"]))
    print("    decisions quoting a wrong count %d" % len(adj["decisions_quoting_a_wrong_count"]))
    print("    decisions whose reason is gone  %d" % len(adj["decisions_whose_reason_is_gone"]))
    if orphans:
        print("  the content orphans, by admissions:")
        for p, n in sorted(orphans.items(), key=lambda kv: (-kv[1], kv[0]))[:12]:
            print("    %-4d %s" % (n, p))
    print("  A page that is not cited there is not a defect: some admissions belong to the page")
    print("  that owns the fact. The report makes the omission a decision instead of an oversight.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        os._exit(0)

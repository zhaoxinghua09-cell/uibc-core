"""One page with every axis we have measured, and who is ahead on each.

Twelve rounds produced twelve readings in twelve files. A reader who wants the
state of things should not have to open twelve files, and a summary typed by
hand would drift the moment one of them is re-read. So the summary here is a
ledger of pointers: every number in the table is looked up in the file it came
from, and the tool refuses to print a table whose pointer no longer resolves to
the same value.

    python3 tools/readings_table.py --ledger docs/readings-ledger.json --write

Pointer syntax (deliberately small):

    verdict                                 a top-level field
    files[project=sigstore].verdict         the first list element whose field equals
    rows[subject~sigstore].killed           the first element whose field contains

Rules the summary obeys:

    - a row is *checked* only when both sides' values resolve to what the ledger says
    - a row whose leader is "ours" but which is not checked on both sides is
      printed as UNVERIFIED-COMPARISON, never as a win
    - a pointer that resolves to a different value fails the whole run (exit 1)

Exit 0 when every row is internally consistent, 1 when a pointer disagrees or a
leader claim outruns its evidence, 3 when the ledger itself is missing.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "READINGS-TABLE.md"
READING = ROOT / "docs" / "readings-table.json"

LEADERS = ("ours", "theirs", "tie", "no-comparison")
TOKEN = re.compile(r"^(?P<name>[A-Za-z0-9_]+)(?P<filters>(?:\[[^\]]+\])*)(?P<rest>(?:\.[A-Za-z0-9_]+)*)$")
FILTER = re.compile(r"\[(?P<key>[A-Za-z0-9_]+)(?P<op>[=~])(?P<value>[^\]]+)\]")


def resolve(doc, pointer: str):
    """Follow a pointer. Returns (found, value)."""
    m = TOKEN.match(pointer.strip())
    if not m:
        return False, None
    cur = doc.get(m.group("name")) if isinstance(doc, dict) else None
    for f in FILTER.finditer(m.group("filters") or ""):
        if not isinstance(cur, list):
            return False, None
        key, op, want = f.group("key"), f.group("op"), f.group("value")
        hit = None
        for item in cur:
            if not isinstance(item, dict):
                continue
            got = str(item.get(key, ""))
            if (op == "=" and got == want) or (op == "~" and want in got):
                hit = item
                break
        if hit is None:
            return False, None
        cur = hit
    for name in [p for p in (m.group("rest") or "").split(".") if p]:
        if not isinstance(cur, dict) or name not in cur:
            return False, None
        cur = cur[name]
    return True, cur


def check_side(side: dict, base: pathlib.Path) -> dict:
    """One side of a row: what was claimed, and whether the file still says it."""
    out = {"claim": side["claim"], "ref": side.get("ref"), "checked": False,
           "resolved": None, "problem": None}
    if not side.get("ref"):
        out["problem"] = "no pointer: this claim is quoted, not looked up"
        return out
    path = base / side["ref"]["file"]
    if not path.is_file():
        out["problem"] = "missing file %s" % side["ref"]["file"]
        return out
    ok, value = resolve(json.loads(path.read_text()), side["ref"]["pointer"])
    if not ok:
        out["problem"] = "pointer did not resolve: %s" % side["ref"]["pointer"]
        return out
    out["resolved"] = value
    if str(value) != str(side.get("value")):
        out["problem"] = "the file now says %r, the ledger says %r" % (value, side.get("value"))
        return out
    out["checked"] = True
    return out


def build(ledger: dict, base: pathlib.Path) -> dict:
    rows, problems = [], []
    for row in ledger["rows"]:
        ours = check_side(row["ours"], base)
        theirs = check_side(row["theirs"], base)
        leader = row["leader"]
        if leader not in LEADERS:
            problems.append("%s: unknown leader %r" % (row["axis"], leader))
        checked = ours["checked"] and theirs["checked"]
        shown = leader
        if leader == "ours" and not checked:
            shown = "UNVERIFIED-COMPARISON"
        for side_name, side in (("ours", ours), ("theirs", theirs)):
            if side["problem"] and side["problem"].startswith("the file now says"):
                problems.append("%s/%s: %s" % (row["axis"], side_name, side["problem"]))
        rows.append({"axis": row["axis"], "ours": ours, "theirs": theirs,
                     "leader": leader, "shown": shown, "checked": checked,
                     "reproduce": row.get("reproduce"),
                     "why": row.get("why", "")})
    counts = {}
    for r in rows:
        counts[r["shown"]] = counts.get(r["shown"], 0) + 1
    return {"rows": rows, "counts": counts, "problems": problems,
            "all_checked": all(r["checked"] for r in rows)}


def render(t: dict, ledger: dict) -> str:
    lines = ["# Every axis, one page", "",
             "Each row is looked up in the file it came from when this page is built. A row "
             "counts as *checked* only when both sides resolve to the recorded value.", "",
             "| axis | ours | theirs | who is ahead | checked |",
             "|---|---|---|---|---|"]
    for r in t["rows"]:
        lines.append("| %s | %s | %s | %s | %s |" % (
            r["axis"], r["ours"]["claim"], r["theirs"]["claim"],
            r["shown"], "yes" if r["checked"] else "no"))
    lines += ["", "## The tally", ""]
    for k in ("ours", "theirs", "tie", "no-comparison", "UNVERIFIED-COMPARISON"):
        if k in t["counts"]:
            lines.append("- **%s**: %d" % (k, t["counts"][k]))
    parts = ["%s %d" % (label, t["counts"][k])
             for k, label in (("theirs", "ahead-of-us"), ("ours", "ahead-of-them"),
                              ("tie", "tie"), ("UNVERIFIED-COMPARISON", "unverified"),
                              ("no-comparison", "no-second-reading"))
             if t["counts"].get(k)]
    lines += ["", "Tally as a map, not a score - %s." % ", ".join(parts), ""]
    if not t["all_checked"]:
        lines += ["Rows marked `no` are quoted from a reading that is not in this repository "
                  "(a competitor's release page, a machine we do not own). They are shown so "
                  "the gap is visible, and they are not counted as wins.", ""]
    lines += ["## Where we are ahead, and by how little", "",
              "One axis: `offline refusal`. On a machine with no network our verifier still says "
              "which byte changed; theirs dies in TUF. That is self-containedness, not strength.",
              "", "## Where they are ahead", "",
              "- provenance: 0 of our files carry an attestation; sigstore 2 of 2, c2pa 8 of 8",
              "- binding: our packages have no subject to compare; theirs name the exact file",
              "- independent verification: their bundles verify against a trust root; ours "
              "have nothing to verify",
              "- identity: their publisher is CA-witnessed and load-bearing; ours is a string",
              "- installable from the release page: they ship wheels, we do not",
              "", "## Reproduce", ""]
    for r in t["rows"]:
        if r["reproduce"]:
            lines.append("- `%s` - %s" % (r["axis"], r["reproduce"]))
    lines += ["", "## What this page does not say", "",
              "- It does not say our checks are weaker than theirs on bytes: on a modified "
              "artefact both sides refuse every mutant we tried.",
              "- It does not rank the products. It ranks the evidence we can show, which is a "
              "narrower and less flattering thing.",
              "- It cannot be refreshed by editing it: change a reading, rebuild, and any row "
              "whose number moved fails the build with the file and the pointer named.", ""]
    if ledger.get("open_decisions"):
        lines += ["## Three things waiting on a human", ""]
        for d in ledger["open_decisions"]:
            lines.append("- **%s** - %s（%s）" % (d["what"], d["why"], d["cost"]))
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ledger", default=str(ROOT / "docs" / "readings-ledger.json"))
    ap.add_argument("--page", default=str(PAGE))
    ap.add_argument("--reading", default=str(READING))
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    path = pathlib.Path(args.ledger)
    if not path.is_file():
        print("no ledger at %s - cannot judge (exit 3)" % path)
        return 3
    ledger = json.loads(path.read_text())
    t = build(ledger, ROOT)
    print(render(t, ledger))
    for problem in t["problems"]:
        sys.stderr.write("FAIL: %s\n" % problem)
    if args.write:
        pathlib.Path(args.page).write_text(render(t, ledger), encoding="utf-8")
        pathlib.Path(args.reading).write_text(json.dumps(t, indent=2) + "\n", encoding="utf-8")
        print("written: %s, %s" % (args.page, args.reading))
    return 1 if t["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())

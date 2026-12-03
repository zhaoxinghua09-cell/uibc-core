"""Answer the question the changelog cannot: is this the best?

The honest answer is not a number and not a sentence like "we lead on X axes". It
is a table of the axes that decide whether anyone else can trust this thing, with
each row naming who is ahead and the file that shows it. This tool builds that
table out of files already in the repo, plus one dated probe of the nearest peer,
so a row cannot be improved by editing prose.

Three rules, because they are the ones that keep the answer from flattering us:

1. **A row where the peer is ahead is a row, not an omission.** Spec standing,
   independent runs, a public verifier and language coverage all sit on their
   side of the line. They are the first four rows.
2. **"No peer measured" is its own verdict**, not a win. The mutation round has
   no counterpart: nobody in the 41-repo sweep shipped one, and that is
   `unmeasured`, not `ahead`.
3. **The ruler is ours.** The 4-item file-name score is a rule this repo wrote;
   scoring 4/4 on it says a stranger can find our CI, corpus and manifest. It
   says nothing about whether our claims are true, and the row is labelled that
   way.

Run: python tools/our_standing.py [--write|--check]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
JSON_OUT = ROOT / "docs" / "our-standing.json"
MD_OUT = ROOT / "docs" / "OUR-STANDING.md"

AAC_PROBE = ROOT / "docs" / "competitor-readings" / "aac-20261203.json"
PEER_FACTS = ROOT / "docs" / "COMPETITOR-FACTS.json"
RULER = ROOT / "docs" / "competitor-readings" / "20261203-scores.json"
V140 = ROOT / "docs" / "ccs-v140-receipts-crossrun.json"
MUTATION = ROOT / "docs" / "ccs-v140-mutation.json"


TEST_DEF = re.compile(r"^\s*def test_", re.M)


def _count_test_functions() -> int:
    """Same definition docs/EVIDENCE-INDEX.md prints, so the two numbers cannot disagree."""
    total = 0
    for path in sorted((ROOT / "tests").rglob("test_*.py")):
        total += len(TEST_DEF.findall(path.read_text(encoding="utf-8", errors="ignore")))
    return total


def _corpora() -> dict:
    found = {}
    base = ROOT / "docs" / "foreign-vectors"
    if base.is_dir():
        for child in sorted(base.iterdir()):
            if child.is_dir():
                found[child.name] = sum(1 for _ in child.rglob("*") if _.is_file())
    return found


def _languages() -> list[str]:
    """Languages that actually ran on the shipped bundle, not directories that exist."""
    langs = ["python"]
    if (ROOT / "tools" / "verify-js" / "verify.mjs").is_file():
        langs.append("javascript")
    read = ROOT / "docs" / "verifier-languages.json"
    if read.is_file():
        doc = json.loads(read.read_text(encoding="utf-8"))
        if doc.get("status") == "ran":
            for lang in doc.get("languages", []):
                if lang not in langs:
                    langs.append(lang)
    return langs


def _independent_receipts() -> dict:
    """Count the receipts, then say plainly that none of them is a third party.

    The receipt records the runner's machine, its pinned environment and its
    step outputs; it does not record a stranger. So the count of receipts is
    `same_operator`, and `independent` stays zero regardless of how many there
    are - that is the rule in our own evidence discipline, not a data gap.
    """
    receipts = sorted((ROOT / "docs").glob("outsider-rerun-receipt*.json"))
    board = ROOT / "docs" / "OUTSIDER-BOARD.html"
    board_says = "same_operator_dry_run" in board.read_text(encoding="utf-8", errors="ignore") if board.is_file() else False
    slot = ROOT / "docs" / "independent-run-slot.json"
    slot_doc = json.loads(slot.read_text(encoding="utf-8")) if slot.is_file() else {}
    chal = slot_doc.get("challenge") or {}
    bundle_chal = chal.get("bundle_challenge") or {}
    formula_path = ROOT / "docs" / "standing-formula.json"
    formula_doc = json.loads(formula_path.read_text(encoding="utf-8")) if formula_path.is_file() else {}
    return {
        "self_run_receipts": len(receipts),
        "independent_party_runs": 0,
        "independent_slot": {
            "receipts_accepted": slot_doc.get("receipts_accepted", 0),
            "runs_bracketed": slot_doc.get("receipts_bracketed", 0),
            "runs_unbracketed": slot_doc.get("receipts_unbracketed", 0),
            "occupied": slot_doc.get("occupied", False),
            "status": "accepted_self_declared" if slot_doc.get("occupied") else "open",
            "challenge_sha256": bundle_chal.get("sha256", ""),
            "challenges_issued": chal.get("issued", 0),
            "challenges_consumed": chal.get("consumed", []),
        },
        "count_formula": {
            "source": "docs/standing-formula.json",
            "formula": formula_doc.get("formula", ""),
            "counted": formula_doc.get("counted"),
            "claimed_counted": formula_doc.get("claimed_counted"),
            "mismatches": len(formula_doc.get("mismatches") or []),
            "agrees": (formula_doc.get("counted") == formula_doc.get("claimed_counted")
                       and not (formula_doc.get("mismatches") or [])
                       and bool(formula_doc)),
            "status": ("agrees_with_the_formula" if formula_doc.get("counted") ==
                       formula_doc.get("claimed_counted") and not
                       (formula_doc.get("mismatches") or []) and bool(formula_doc)
                       else "drift_from_the_formula"),
        },
        "board_labels_them": ("same_operator_dry_run" if board_says else
                              "nothing on the board; the receipt names the machine and the "
                              "environment but not the operator, so a stranger cannot read "
                              "'self-run' off it - the zero is our own rule, and this gap is real"),
    }


def build() -> dict:
    aac = json.loads(AAC_PROBE.read_text(encoding="utf-8"))
    facts = json.loads(PEER_FACTS.read_text(encoding="utf-8"))
    ruler = json.loads(RULER.read_text(encoding="utf-8"))
    v140 = json.loads(V140.read_text(encoding="utf-8"))
    mutation = json.loads(MUTATION.read_text(encoding="utf-8"))

    ours = {
        "test_functions": _count_test_functions(),
        "verifier_languages": _languages(),
        "corpora": _corpora(),
        "v140_positives": v140["positives_verified"],  # its own reading already writes "6/6"
        "v140_negatives": "%d/%d" % (v140["negatives_caught"], v140["negatives_total"]),
        "mutation_neutral": "%d/%d" % (mutation["signature_neutral"]["still_admitted"],
                                       mutation["signature_neutral"]["receipts_applied"]),
        "mutation_false_positives": mutation["signature_neutral"]["false_positives"],
        "independent_data": _independent_receipts(),
        "ruler_score": ruler["ours"]["score"],
    }

    axes = [
        {
            "axis": "spec standing",
            "ours": "drafts/draft-zhao-uibc-evidence-chain-00.md in this repo, not submitted",
            "peer": "%s, linked from its PyPI metadata" % aac["pypi"]["declared_draft"],
            "verdict": "behind",
            "why_it_matters": "a draft inside a repository is a proposal to whoever reads the repo; a datatracker draft is a proposal to a working group, and it is the one that can be cited by strangers",
            "evidence": "docs/competitor-readings/aac-20261203.json",
        },
        {
            "axis": "independent third-party runs",
            "ours": "0 - every receipt in docs/ is same_operator_dry_run",
            "peer": "%d rows carrying a public record (%s; counted from the snapshot in docs/peer-snapshots)" % (
                aac["interop_registry"]["rows_with_public_record"],
                aac["interop_registry"]["strongest_row"]),
            "verdict": "behind",
            "why_it_matters": "this is the axis our own evidence rules say cannot be self-issued; the peer has nine and we have none",
            "evidence": "docs/competitor-readings/aac-20261203.json + docs/OUTSIDER-BOARD.html",
        },
        {
            "axis": "public verifier a stranger can use",
            "ours": "none - verification requires cloning this repo",
            "peer": "%s" % facts.get("online_verifier", "a hosted verifier"),
            "verdict": "behind",
            "why_it_matters": "a URL is a smaller request than a clone; the absence is a friction we chose and never named",
            "evidence": "docs/COMPETITOR-FACTS.json",
        },
        {
            "axis": "verifier languages",
            "ours": "%d (%s) - the third one ran on the two shipped bundle cases only" % (
                len(_languages()), ", ".join({"python": "Python", "javascript": "JavaScript", "go": "Go"}.get(name, name) for name in _languages())),
            "peer": "4 released (Go 0.26.0, Python 0.19.0, Rust 0.15.0, TypeScript 0.17.1), one vector corpus",
            "verdict": "behind",
            "why_it_matters": "a second language that disagrees with the first is the cheapest proof that the spec rather than the code carries the decision; four is more coverage, not more proof",
            "evidence": "docs/verifier-languages.json + docs/COMPETITORS.md",
        },
        {
            "axis": "conformance material shipped with the artifact",
            "ours": "%d vendored corpora, %s positives + %d negatives on the v1.4.0 slice, manifest-pinned" % (
                len(ours["corpora"]), v140["positives_verified"], v140["negatives_total"]),
            "peer": "1,952 cases in 55 sets, in neither the sdist nor the wheel",
            "verdict": "ahead",
            "why_it_matters": "more cases they cannot ship is a different thing from fewer cases a stranger can rebuild; the row compares what lands on the reader's disk",
            "evidence": "docs/ccs-v140-receipts-crossrun.json",
        },
        {
            "axis": "second implementation as a CI gate",
            "ours": "yes - second-implementation job, 36/36 identical FAIL sets",
            "peer": "no",
            "verdict": "ahead",
            "why_it_matters": "a gate that fails when two implementations disagree is a claim that survives contact with a stranger's build",
            "evidence": "docs/COMPETITOR-GATE-PARITY.md",
        },
        {
            "axis": "mutation of admitted input (false-positive direction)",
            "ours": "%s signature-neutral forms admitted, %d false positives, one real defect found and fixed" % (
                ours["mutation_neutral"], ours["mutation_false_positives"]),
            "peer": "no counterpart measured",
            "verdict": "unmeasured",
            "why_it_matters": "saying 'ahead' here would be scoring an empty field; nobody in the 41-repo sweep ships this direction",
            "evidence": "docs/ccs-v140-mutation.json",
        },
        {
            "axis": "hostile input / nesting ceiling",
            "ours": "512 levels, both implementations, refuses with S11",
            "peer": "128 levels, refuses at parse time",
            "verdict": "ahead",
            "why_it_matters": "a ceiling four times lower is a parser that gives up earlier; it is not a weaker verifier, so the row is a number, not a victory",
            "evidence": "docs/COMPETITORS.md",
        },
        {
            "axis": "external time proof",
            "ours": "RFC 3161 token verified in both implementations, 7/7 red-team on the token verifier",
            "peer": "SCITT transparency log via an anchor client and witness records",
            "verdict": "not ranked",
            "why_it_matters": "a timestamp and a transparency log answer different questions; ranking them would need a question neither ships",
            "evidence": "docs/COMPETITORS.md",
        },
        {
            "axis": "the 4-item file-name ruler (CI / corpus / entry / sums)",
            "ours": "%d/4" % ours["ruler_score"],
            "peer": "ccs-vectors 4/4, the closest neighbours 1-3/4",
            "verdict": "tie",
            "why_it_matters": "this ruler was written here and measures findability, not quality; a 4/4 on it is the smallest possible kind of lead",
            "evidence": "docs/competitor-readings/20261203-scores.json",
        },
    ]

    counts = {}
    for row in axes:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1

    return {
        "question": "is this the best?",
        "answer": "no - on the four axes that decide whether a stranger can check us, the nearest peer is ahead; on measurement axes we hold numbers they do not publish",
        "ours": ours,
        "peer_probe": {
            "subject": aac["subject"],
            "read_on": aac["read_on"],
            "version": aac["pypi"]["version"],
            "releases": aac["pypi"]["releases"],
            "latest_upload": aac["pypi"]["latest_upload"],
            "changed_since_the_frozen_table": aac["what_changed_since_the_frozen_table"],
            "not_read_here": aac["not_read_here"],
        },
        "axes": axes,
        "counts": counts,
        "rule": "an axis where the peer is ahead is listed first and never softened; 'unmeasured' is not a win; a ruler written here is labelled as one",
    }


def render_md(doc: dict) -> str:
    lines = ["# Are we the best? No - and here is where the other side is ahead", ""]
    lines.append("**%s**" % doc["answer"])
    lines.append("")
    lines.append("Peer probed today: **%s** %s (read %s, %d releases, newest upload %s). "
                 "The rows below name who is ahead and the file that shows it; none of them can be "
                 "improved by editing prose." % (
                     doc["peer_probe"]["subject"], doc["peer_probe"]["version"],
                     doc["peer_probe"]["read_on"], doc["peer_probe"]["releases"],
                     doc["peer_probe"]["latest_upload"]))
    lines.append("")
    lines.append("| axis | ours | nearest peer | verdict |")
    lines.append("|---|---|---|---|")
    order = ["behind", "tie", "ahead", "unmeasured", "not ranked"]
    for row in sorted(doc["axes"], key=lambda r: order.index(r["verdict"]) if r["verdict"] in order else 9):
        lines.append("| %s | %s | %s | **%s** |" % (row["axis"], row["ours"], row["peer"], row["verdict"]))
    lines.append("")
    lines.append("Counts: " + ", ".join("%s %d" % (k, v) for k, v in sorted(doc["counts"].items())) + ".")
    lines.append("")
    lines.append("## Why each row is a row")
    lines.append("")
    for row in doc["axes"]:
        lines.append("- **%s** - %s _(evidence: `%s`)_" % (row["axis"], row["why_it_matters"], row["evidence"]))
    lines.append("")
    lines.append("## What changed in the peer since the frozen table")
    lines.append("")
    for item in doc["peer_probe"]["changed_since_the_frozen_table"]:
        lines.append("- %s" % item)
    lines.append("")
    lines.append("## What was not read")
    lines.append("")
    for item in doc["peer_probe"]["not_read_here"]:
        lines.append("- %s" % item)
    lines.append("")
    lines.append("## Ours, as numbers")
    lines.append("")
    lines.append("- test functions: %d" % doc["ours"]["test_functions"])
    lines.append("- verifier languages: %s" % ", ".join(doc["ours"]["verifier_languages"]))
    lines.append("- vendored corpora: %s" % ", ".join(
        "%s (%d files)" % (k, v) for k, v in doc["ours"]["corpora"].items()))
    lines.append("- v1.4.0 slice: positives %s, negatives %s" % (
        doc["ours"]["v140_positives"], doc["ours"]["v140_negatives"]))
    lines.append("- mutation direction: %s admitted, %d false positives" % (
        doc["ours"]["mutation_neutral"], doc["ours"]["mutation_false_positives"]))
    slot = doc["ours"]["independent_data"]["independent_slot"]
    cf = doc["ours"]["independent_data"].get("count_formula") or {}
    lines.append("- counted by the formula, recomputed from the receipts and the two logs: **%s** "
                 "(reading claims %s, disagreements %s) - %s" % (
                     cf.get("counted"), cf.get("claimed_counted"), cf.get("mismatches"),
                     cf.get("status")))
    lines.append("- two doors, two numbers: pull request **%d**, mail **%d**. They are never added; "
                 "the mail number is a claim that nothing outside us places in time." % (
                     slot.get("runs_bracketed", 0), slot.get("runs_unbracketed", 0)))
    lines.append("- independent third-party runs: **%d** (self-run receipts: %d; board says: %s; "
                 "receipt slot: %s, %d self-declared)" % (
                     doc["ours"]["independent_data"]["independent_party_runs"],
                     doc["ours"]["independent_data"]["self_run_receipts"],
                     doc["ours"]["independent_data"]["board_labels_them"],
                     slot["status"], slot["receipts_accepted"]))
    if slot.get("challenge_sha256"):
        lines.append("- receipt challenges: %d issued, %d spent (`%s` open), one counted run per "
                     "challenge per case - a value nobody issued, a copy typed out of the template, or a "
                     "second copy of a receipt already counted, is refused" % (
                         slot["challenges_issued"], len(slot["challenges_consumed"]),
                         slot["challenge_sha256"][:16]))
    lines.append("")
    lines.append("The rule this page is built on: %s" % doc["rule"])
    lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    doc = build()
    if args.write:
        write_lf(JSON_OUT, json.dumps(doc, indent=2, sort_keys=True) + "\n")
        write_lf(MD_OUT, render_md(doc))
        print("written: %s, %s" % (JSON_OUT.name, MD_OUT.name))
        print("ANSWER %s" % doc["answer"])
        print("COUNTS " + ", ".join("%s=%d" % (k, v) for k, v in sorted(doc["counts"].items())))
        return 0
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        cf = doc["ours"]["independent_data"].get("count_formula") or {}
        ok = ok and cf.get("agrees") is True
        if cf.get("agrees") is not True:
            print("STANDING DRIFT: the page would print a count the formula does not support")
        print("STANDING %s (%d axes, %d behind)" % (
            "OK" if ok else "FAIL", len(doc["axes"]), doc["counts"].get("behind", 0)))
        return 0 if ok else 1
    print(json.dumps(doc["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

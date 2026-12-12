"""Order 24/25: what an outside participant is, and what a zero has to prove.

Both orders ask for the same number from opposite directions. Order 24 wants a
low-threshold path a stranger can walk; order 25 wants ecosystem metrics that do
not depend on the founder's energy. Both end up reporting *how many people
outside this project have actually taken part*, and both were reporting `0`
because nobody had, which is true today and unverifiable forever after.

A number that only goes up when we say so is not a measurement. So this module
makes the zero expensive to fake:

- every entry in the ledger names an **artifact** (a commit, a vector, a report,
  a review) that exists in the tree;
- every entry names a **receipt**: a file produced by that person's own run,
  whose sha256 is recorded in the entry and recomputed here;
- the rung the entry claims must be the rung its artifact supports, and the
  ladder is fixed in this file rather than typed into the ledger;
- an entry that claims a rung with no receipt, or with a receipt whose hash has
  moved, is a **problem**, not a count.

The consequence: adding one to this number requires a file somebody else wrote.
`0` therefore reads as "nobody outside has done any of these, and here is the
rule that would have caught it if we had padded it".

What this module deliberately does not do:

- it does not call the network: whether a GitHub handle exists is not checked
  here, because CI has no token and a check that only runs on my laptop is not a
  check. The ledger records the handle; the receipt is what is verified.
- it does not judge quality. A receipt proves a run happened, not that the run
  was good; the rung says what kind of contribution it was, nothing more.
- it does not award anything. There is no score, no rank and no permission
  granted by an entry -- order 25's rule that standing cannot be bought or
  granted by affiliation is easier to keep when the ledger only counts.

Determinism: the report carries counts, booleans, sha256 prefixes and fixed
prose. No timestamps, no absolute paths, no file sizes.
"""

import hashlib
import json
import os

LEDGER = os.path.join("governance", "participation", "ledger.json")

# The ladder, lowest rung first. Order 24 §5 lists eight ways in; these are the
# ones a receipt can prove without asking us to take anyone's word.
RUNGS = [
    ("doc-fix", "a documentation correction, with the diff in the artifact"),
    ("test-case", "a test or a test vector, with the run that exercises it"),
    ("bug-report", "a defect report, with the run that reproduces it"),
    ("compat-run", "a compatibility run on someone else's implementation"),
    ("independent-impl", "an implementation not derived from this code"),
    ("security-report", "a security finding, with the reproduction"),
    ("spec-proposal", "a change to the specification, with the text"),
    ("maintainer", "ongoing responsibility for part of the tree"),
]

RUNG_IDS = [r[0] for r in RUNGS]

REQUIRED = ("id", "who", "rung", "artifact", "receipt", "receipt_sha256", "no_official_assist")


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate(root):
    """Return (entries, problems) for the ledger as committed.

    `entries` counts only rows that survive every check; `problems` names the
    rows that did not, so a bad ledger is loud instead of merely smaller.
    """
    ledger = _load(os.path.join(root, LEDGER), {"version": 1, "entries": []})
    rows = ledger.get("entries") or []
    entries, problems = [], []
    seen = set()

    for i, row in enumerate(rows):
        where = "entry %d (%s)" % (i, row.get("id") or "no id")
        missing = [k for k in REQUIRED if not row.get(k) and row.get(k) != 0]
        if missing:
            problems.append("%s: missing %s" % (where, ", ".join(missing)))
            continue
        if row["id"] in seen:
            problems.append("%s: duplicate id" % where)
            continue
        if row["rung"] not in RUNG_IDS:
            problems.append("%s: rung %r is not on the ladder" % (where, row["rung"]))
            continue
        artifact = os.path.join(root, row["artifact"])
        if not os.path.exists(artifact):
            problems.append("%s: artifact %s does not exist" % (where, row["artifact"]))
            continue
        receipt = os.path.join(root, row["receipt"])
        if not os.path.exists(receipt):
            problems.append("%s: receipt %s does not exist" % (where, row["receipt"]))
            continue
        got = _sha256_file(receipt)
        if got != str(row["receipt_sha256"]).lower():
            problems.append("%s: receipt hash is %s on disk, %s in the ledger"
                            % (where, got[:12], str(row["receipt_sha256"])[:12]))
            continue
        # A rung is a claim about the artifact as much as about the receipt: an
        # "independent-impl" entry whose artifact is a markdown file is a
        # mislabelled rung, and mislabelling is how a ladder gets climbed without
        # doing the work.
        if row["rung"] in ("independent-impl", "compat-run") and not row["artifact"].endswith(
                (".py", ".js", ".go", ".rs", ".ts", ".java", ".sh")):
            problems.append("%s: rung %s needs code as its artifact, %s is not code"
                            % (where, row["rung"], row["artifact"]))
            continue
        if row["rung"] in ("doc-fix", "security-report", "spec-proposal", "bug-report") and not (
                row["artifact"].endswith((".md", ".txt", ".json"))):
            problems.append("%s: rung %s needs a written artifact, %s is not one"
                            % (where, row["rung"], row["artifact"]))
            continue
        if not isinstance(row["no_official_assist"], bool):
            problems.append("%s: no_official_assist must be true or false, not %r"
                            % (where, row["no_official_assist"]))
            continue
        seen.add(row["id"])
        entries.append({
            "id": row["id"],
            "rung": row["rung"],
            "who": row["who"],
            "artifact": row["artifact"],
            "no_official_assist": row["no_official_assist"],
            "receipt_sha256": got[:12],
        })

    return entries, problems


def report(root):
    entries, problems = validate(root)
    rungs = {}
    for e in entries:
        rungs[e["rung"]] = rungs.get(e["rung"], 0) + 1
    unaided = sum(1 for e in entries if e["no_official_assist"])
    return {
        "version": 1,
        "entries": len(entries),
        "problems": problems,
        "people": len({e["who"] for e in entries}),
        "rungs": [{"rung": r, "count": rungs.get(r, 0)} for r in RUNG_IDS],
        "rungs_covered": len(rungs),
        "rungs_total": len(RUNG_IDS),
        "without_official_assist": unaided,
        "valid": not problems,
        "detail": [e for e in entries],
    }


def summary(rep):
    if rep["problems"]:
        return ("PARTICIPATION INVALID: %d entr(ies) survive, %d row(s) do not; a "
                "row that cannot prove itself is a problem, not a count"
                % (rep["entries"], len(rep["problems"])))
    return ("PARTICIPATION: %d entry(ies) from %d person(s), %d of %d rung(s) "
            "covered, %d without official assist; every entry carries a receipt "
            "whose sha256 is recomputed here"
            % (rep["entries"], rep["people"], rep["rungs_covered"],
               rep["rungs_total"], rep["without_official_assist"]))
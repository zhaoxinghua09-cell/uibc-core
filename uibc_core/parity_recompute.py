"""A row of the parity table must be a property of its own case.

`parity_table` freezes this repository's answers over 58 cases into a table, binds
it to the corpus by `conformance/MANIFEST.sha256`, and binds it to itself by a digest
over its rows. That catches a hand-edited row and a swapped corpus - but both halves
of the comparison are **full-corpus runs**: the table was produced by one, and CI
re-checks it with another. If a verdict depended on its neighbours, the two runs
would agree and nothing would see it.

#667 showed per-case independence for the *corpus*. This asks the same question of
the *published artefact*: re-run each table row's case alone, on disk with no other
package beside it, and require the same verdict **and** the same reason-code set.
Then recompute the table's own digest from the per-case answers: if the published
digest is reproducible case by case, a stranger needs one case to audit one row, not
the whole corpus.

Controls, so the comparison cannot pass by being blind:

- `control:verdict-move-seen` - one row's verdict is replaced by another row's; the
  comparison must name it;
- `control:reasons-move-seen` - one reason code is dropped from a row that has one;
  the comparison must name it (a verdict-only comparison would not);
- `control:digest-binds-rows` - after the verdict move, the digest recomputed from
  the mutated rows must differ from the published one; otherwise the digest is a
  constant and the table is not bound to anything.
"""

from __future__ import annotations

import copy
import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest, _run
from uibc_core.parity_table import Case, digest_of, load
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["answers", "audit", "compare", "summary", "table_path"]

TABLE = "docs/PARITY-TABLE.json"


def table_path(root: pathlib.Path) -> pathlib.Path:
    return pathlib.Path(root) / TABLE


def answers(root: pathlib.Path) -> list[dict]:
    """Each case of the committed corpus, run alone, as this repository answers it."""
    manifest = _manifest(root)
    rows = []
    for case in manifest["cases"]:
        got = _run(root, {"cases": [case]}, only=True)
        row = next((r for r in got if r["id"] == case["id"]), None)
        rows.append({"id": case["id"],
                     "verdict": (row or {}).get("verdict", "?"),
                     "reported": sorted((row or {}).get("reported", []) or [])})
    return rows


def _cases(rows) -> list[Case]:
    return [Case(r["id"], r["verdict"], tuple(sorted(r.get("reported", [])))) for r in rows]


def compare(published, recomputed) -> tuple[bool, list[Check]]:
    """Does every published row reproduce from that case alone?"""
    checks: list[Check] = []
    want = {r["id"]: r for r in published}
    have = {r["id"]: r for r in recomputed}

    missing = sorted(set(want) - set(have))
    extra = sorted(set(have) - set(want))
    checks.append(Check("rows:same-set", PASS if not missing and not extra else FAIL,
                        "%d published, %d recomputed%s%s" % (
                            len(want), len(have),
                            "; not recomputed: " + ", ".join(missing[:6]) if missing else "",
                            "; recomputed but unpublished: " + ", ".join(extra[:6]) if extra else "")))

    moved_v = sorted(k for k in set(want) & set(have)
                     if want[k]["verdict"] != have[k]["verdict"])
    checks.append(Check("rows:verdict", PASS if not moved_v else FAIL,
                        "%d of %d verdicts reproduce from the case alone%s" % (
                            len(set(want) & set(have)) - len(moved_v), len(want),
                            "" if not moved_v else "; moved: " + ", ".join(
                                "%s %s->%s" % (k, want[k]["verdict"], have[k]["verdict"])
                                for k in moved_v[:6]))))

    moved_r = sorted(k for k in set(want) & set(have)
                     if sorted(want[k].get("reported", [])) != sorted(have[k].get("reported", [])))
    checks.append(Check("rows:reasons", PASS if not moved_r else FAIL,
                        "%d of %d reason sets reproduce from the case alone%s" % (
                            len(set(want) & set(have)) - len(moved_r), len(want),
                            "" if not moved_r else "; moved: " + ", ".join(
                                "%s %s->%s" % (k, sorted(want[k].get("reported", [])),
                                               sorted(have[k].get("reported", [])))
                                for k in moved_r[:6]))))

    frames = _cases([have[k] for k in sorted(have)])
    published_digest = digest_of(_cases([want[k] for k in sorted(want)]))
    recomputed_digest = digest_of(frames)
    digest_same = published_digest == recomputed_digest
    digest_why = "digest %s recomputed case by case" % published_digest[:12]
    if not digest_same:
        digest_why += " (published) vs %s (recomputed)" % recomputed_digest[:12]
    checks.append(Check("digest:per-case", PASS if digest_same else FAIL, digest_why))
    return (READY if all(c.verdict == PASS for c in checks) else BLOCKED), checks

def _moved(published) -> tuple[dict, dict]:
    """Find two published rows that disagree, so a one-row move can be made visible."""
    for i, a in enumerate(published):
        for b in published[i + 1:]:
            if (a["verdict"], a.get("reported")) != (b["verdict"], b.get("reported")):
                return a, b
    raise ValueError("no two published rows disagree; a one-row move cannot be made visible")


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    path = table_path(root)
    if not path.is_file():
        return BLOCKED, [Check("table:present", UNKNOWN, "%s is missing" % TABLE)]
    raw = json.loads(path.read_text(encoding="utf-8"))
    published = raw["cases"]
    if not published:
        return BLOCKED, [Check("table:present", UNKNOWN, "the table holds no rows")]

    recomputed = answers(root)
    verdict, checks = compare(published, recomputed)

    # control 1: a one-row verdict move must be named.
    a, b = _moved(published)
    edited = copy.deepcopy(published)
    for row in edited:
        if row["id"] == a["id"]:
            row["verdict"] = b["verdict"]
    _, c1 = compare(edited, recomputed)
    seen_v = next(c for c in c1 if c.name == "rows:verdict")
    # The control passes when the comparison *failed* on the moved row: a named move is
    # the control firing, not the control breaking.
    caught = seen_v.verdict == FAIL
    checks.append(Check("control:verdict-move-seen", PASS if caught else FAIL,
                        "row %s moved %s -> %s; rows:verdict %s" % (
                            a["id"], a["verdict"], b["verdict"], "named it" if caught else "said nothing")))

    # control 2: a dropped reason code must be named (a verdict-only check is blind here).
    with_reasons = next((r for r in published if r.get("reported")), None)
    if with_reasons is None:
        checks.append(Check("control:reasons-move-seen", FAIL,
                            "no published row carries a reason code, so this control is vacuous"))
    else:
        edited = copy.deepcopy(published)
        for row in edited:
            if row["id"] == with_reasons["id"]:
                row["reported"] = list(with_reasons["reported"])[1:]
        _, c2 = compare(edited, recomputed)
        seen_r = next(c for c in c2 if c.name == "rows:reasons")
        caught = seen_r.verdict == FAIL
        checks.append(Check("control:reasons-move-seen", PASS if caught else FAIL,
                            "row %s lost %s; rows:reasons %s" % (
                                with_reasons["id"], list(with_reasons["reported"])[0],
                                "named it" if caught else "said nothing")))

    # control 3: the digest must move with the rows, or it binds nothing.
    moved_digest = digest_of(_cases(edited_published_table(published, a, b)))
    binds = moved_digest != digest_of(_published_frames(published))
    effect = "changed" if binds else "left"
    checks.append(Check("control:digest-binds-rows", PASS if binds else FAIL,
                        "one row moved and the digest %s; a digest that does not move binds nothing" % effect))

    if verdict == READY and any(c.verdict != PASS for c in checks):
        return BLOCKED, checks
    return verdict, checks


def _published_frames(published) -> list:
    return _cases(sorted(published, key=lambda r: r["id"]))


def edited_published_table(published, a, b) -> list:
    """The published rows with `a`'s verdict replaced by `b`'s."""
    edited = copy.deepcopy(published)
    for row in edited:
        if row["id"] == a["id"]:
            row["verdict"] = b["verdict"]
    return edited


def summary(root: pathlib.Path) -> str:
    table = load(table_path(root))
    return json.dumps({"rows": len(table.cases),
                       "verdicts": sorted({c.verdict for c in table.cases}),
                       "digest": table.digest[:12]}, sort_keys=True)

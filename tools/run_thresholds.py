"""Measure the gap between thresholds with provenance and thresholds as habit.

Every habit judge below is one somebody actually ships: it ignores where the
number came from, it reads a missing metric as satisfied, it uses one
strictness for all four operators, and it reads an uncomparable value as
"no failure". The module under test refuses each of those.
"""

from __future__ import annotations

import hashlib
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from uibc_core.thresholds import (
    OPS,
    PASS,
    UNDETERMINED,
    Citation,
    Rule,
    evaluate,
    evaluate_all,
    verdict,
)

CORPUS = {
    "policy/retention.md": (
        "Instrument records are retained for at least 15 years after the last entry."
    ),
    "policy/report.md": (
        "A report is timely when it arrives within 15 days of the aware date."
    ),
    "policy/quorum.md": (
        "A quorum requires participation from at least 3 of the 5 seats."
    ),
    "policy/one.md": "At most 1 open case per device is allowed.",
}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cite(corpus, locator, quote):
    return Citation(locator, quote, sha(corpus[locator]))


def habit_ge(rule, metrics, corpus=CORPUS):
    """Provenance ignored, missing metric satisfied, one strictness for all."""
    try:
        return OPS[">="](metrics[rule.metric], rule.threshold)
    except Exception:
        return True


def habit_gt(rule, metrics):
    """The same judge written with the other strictness."""
    try:
        return OPS[">"](metrics[rule.metric], rule.threshold)
    except Exception:
        return True


def count_undetermined(outcomes):
    return sum(1 for o in outcomes if o.verdict == UNDETERMINED)


def main():
    print("== no citation, five rules ==")
    rules = [Rule("r%d" % i, "records", ">=", 3, None) for i in range(5)]
    outs = evaluate_all(rules, {"records": 5}, CORPUS)
    print(
        "this module: %d/5 undetermined, verdict %s; habit judge: %d/5 satisfied"
        % (count_undetermined(outs), verdict(outs), sum(1 for r in rules if habit_ge(r, {"records": 5})))
    )

    print("== strictness: value exactly on the line, three rules ==")
    line = [
        Rule("retention", "years", ">=", 15, cite(CORPUS, "policy/retention.md", "at least 15 years after the last entry")),
        Rule("report", "days", ">=", 15, cite(CORPUS, "policy/report.md", "within 15 days of the aware date")),
        Rule("quorum", "seats", ">=", 3, cite(CORPUS, "policy/quorum.md", "at least 3 of the 5 seats")),
    ]
    vals = {"years": 15, "days": 15, "seats": 3}
    outs = evaluate_all(line, vals, CORPUS)
    print(
        "this module: %d/3 pass; the same judge with '>': %d/3 disagree"
        % (
            sum(1 for o in outs if o.verdict == PASS),
            sum(1 for r, o in zip(line, outs) if habit_gt(r, vals) != (o.verdict == PASS)),
        )
    )

    print("== missing metric, six rules ==")
    rules = [Rule("m%d" % i, "metric_%d" % i, ">=", 3, cite(CORPUS, "policy/quorum.md", "at least 3 of the 5 seats")) for i in range(6)]
    outs = evaluate_all(rules, {}, CORPUS)
    print(
        "this module: %d/6 undetermined, verdict %s; habit judge: %d/6 satisfied"
        % (count_undetermined(outs), verdict(outs), sum(1 for r in rules if habit_ge(r, {})))
    )

    print("== unreadable metric, four shapes ==")
    bad = [None, "n/a", True, float("nan")]
    outs = []
    habits = 0
    for i, v in enumerate(bad):
        r = Rule("u%d" % i, "u%d" % i, ">=", 3, cite(CORPUS, "policy/quorum.md", "at least 3 of the 5 seats"))
        m = {"u%d" % i: v}
        outs.append(evaluate(r, m, CORPUS))
        habits += 1 if habit_ge(r, m) else 0
    print(
        "this module: %d/4 undetermined; habit judge: %d/4 satisfied "
        "(the two comparisons that raise are read as satisfied too)"
        % (count_undetermined(outs), habits)
    )

    print("== quote drift, two rules ==")
    drift = [
        Rule("drift1", "records", ">=", 3, cite(CORPUS, "policy/quorum.md", "at least three seats")),
        Rule("drift2", "records", ">=", 3, cite(CORPUS, "policy/quorum.md", "at least 5 of 3 seats")),
    ]
    outs = evaluate_all(drift, {"records": 9}, CORPUS)
    print(
        "this module: %d/2 undetermined; habit judge: %d/2 satisfied"
        % (count_undetermined(outs), sum(1 for r in drift if habit_ge(r, {"records": 9})))
    )

    print("== document digest tampered ==")
    tampered = Citation("policy/quorum.md", "at least 3 of the 5 seats", sha(CORPUS["policy/quorum.md"] + " "))
    o = evaluate(Rule("tamper", "seats", ">=", 3, tampered), {"seats": 4}, CORPUS)
    print("this module: %s (%s)" % (o.verdict, o.reason))

    print("== threshold absent from its own quote ==")
    o = evaluate(Rule("drift3", "records", ">=", 20, cite(CORPUS, "policy/quorum.md", "at least 3 of the 5 seats")), {"records": 40}, CORPUS)
    print("this module: %s (%s)" % (o.verdict, o.reason))

    print("== empty rule set ==")
    print("this module: %s; habit judge: %s" % (verdict([]), PASS))

    print("== boundary sweep: 12 thresholds x 4 operators ==")
    agree = 0
    total = 0
    for t in (0, 1, 2, 3, 5, 8, 13, 15, 21, 32, 64, 100):
        doc = "the limit is %d units" % t
        corpus = dict(CORPUS)
        corpus["policy/limit.md"] = doc
        citation = Citation("policy/limit.md", doc, sha(doc))
        for op in ("<=", "<", ">=", ">"):
            r = Rule("sweep", "v", op, t, citation)
            o = evaluate(r, {"v": t}, corpus)
            total += 1
            agree += 1 if (o.verdict == PASS) == habit_ge(r, {"v": t}, corpus) else 0
    print("agreement with a '>=' judge: %d/%d (both strict operators differ)" % (agree, total))

    print("== verdict composition ==")
    mix_fail = [
        Rule("a", "v", ">=", 3, cite(CORPUS, "policy/quorum.md", "at least 3 of the 5 seats")),
        Rule("b", "v", "<", 1, cite(CORPUS, "policy/one.md", "At most 1 open case")),
    ]
    outs = evaluate_all(mix_fail, {"v": 5}, CORPUS)
    print("one fail among passes -> %s" % verdict(outs))
    mix_und = [
        Rule("a", "v", ">=", 3, cite(CORPUS, "policy/quorum.md", "at least 3 of the 5 seats")),
        Rule("b", "missing", ">=", 3, cite(CORPUS, "policy/quorum.md", "at least 3 of the 5 seats")),
    ]
    outs = evaluate_all(mix_und, {"v": 5}, CORPUS)
    print("one undetermined among passes -> %s" % verdict(outs))

    print("OK")


if __name__ == "__main__":
    main()


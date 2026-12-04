"""Thresholds with provenance: a cut-off that cannot name its source is not a rule.

Muse's outstanding objection on UC30 is one line long: *no threshold rules*. The
common reply is to add numbers - 15 days, 0.5, 32 records - and call the gap
closed. That is the mistake this module names. A number in a judge is an
assertion about the world, and an assertion with no locatable source is
indistinguishable from a preference.

So a ``Rule`` here is a metric, a comparison, a value, **and a citation** that
has to resolve: the locator has to name a document we hold, the document has to
hash to the digest the rule recorded, the quote has to appear in that document
verbatim, and the threshold itself has to appear in the quote. Four checks, all
mechanical, none of them requiring us to agree with the source.

The second discipline is the third value. A rule whose citation fails, whose
metric is missing, or whose metric is not a finite number does not *pass*; it is
``UNDETERMINED``. Three-valued logic runs upward: any fail makes the whole
``FAIL``; otherwise any undetermined makes the whole ``UNDETERMINED``; only
all-pass is ``PASS``. An empty rule set is ``UNDETERMINED`` too - vacuous truth
is exactly the shape of hole this module exists to close.

Strictness is part of the rule, not of the caller. ``>=`` and ``>`` differ by
one point and that point is where audits land, so the operator is carried
explicitly rather than inferred from a habit.
"""

from __future__ import annotations

import hashlib
import math

from dataclasses import dataclass

__all__ = [
    "FAIL",
    "OPS",
    "PASS",
    "UNDETERMINED",
    "Citation",
    "Outcome",
    "Rule",
    "check_citation",
    "evaluate",
    "evaluate_all",
    "verdict",
]

PASS = "pass"
FAIL = "fail"
UNDETERMINED = "undetermined"

OPS = {
    "<=": lambda a, b: a <= b,
    "<": lambda a, b: a < b,
    ">=": lambda a, b: a >= b,
    ">": lambda a, b: a > b,
}


def _fmt(value: float) -> str:
    """Render a threshold the way a document usually writes it."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return repr(value) if isinstance(value, float) else str(value)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Citation:
    """Where a threshold came from, precise enough to be checked offline."""

    locator: str
    quote: str
    doc_sha256: str


@dataclass(frozen=True)
class Rule:
    name: str
    metric: str
    op: str
    threshold: float
    citation: Citation | None


@dataclass(frozen=True)
class Outcome:
    rule: Rule
    verdict: str
    reason: str


def check_citation(citation: Citation | None, corpus: dict[str, str]) -> tuple[bool, str]:
    """Four mechanical checks. Returns (ok, reason)."""
    if citation is None:
        return False, "no citation"
    if citation.locator not in corpus:
        return False, "locator not in corpus"
    text = corpus[citation.locator]
    if _sha256(text) != citation.doc_sha256:
        return False, "document digest mismatch"
    if citation.quote not in text:
        return False, "quote not found verbatim"
    return True, ""


def _number(value: object) -> tuple[bool, str]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False, "metric is not a number"
    if isinstance(value, float) and not math.isfinite(value):
        return False, "metric is not finite"
    return True, ""


def evaluate(rule: Rule, metrics: dict[str, object], corpus: dict[str, str]) -> Outcome:
    ok, why = check_citation(rule.citation, corpus)
    if not ok:
        return Outcome(rule, UNDETERMINED, "rule invalid: " + why)
    if rule.op not in OPS:
        return Outcome(rule, UNDETERMINED, "rule invalid: unknown operator " + rule.op)
    if not isinstance(rule.threshold, (int, float)) or isinstance(rule.threshold, bool):
        return Outcome(rule, UNDETERMINED, "rule invalid: threshold is not a number")
    if _fmt(rule.threshold) not in rule.citation.quote:
        return Outcome(rule, UNDETERMINED, "rule invalid: threshold absent from quote")
    if rule.metric not in metrics:
        return Outcome(rule, UNDETERMINED, "metric absent")
    good, why = _number(metrics[rule.metric])
    if not good:
        return Outcome(rule, UNDETERMINED, why)
    held = OPS[rule.op](metrics[rule.metric], rule.threshold)
    return Outcome(rule, PASS if held else FAIL, "")


def evaluate_all(rules, metrics, corpus) -> list[Outcome]:
    return [evaluate(rule, metrics, corpus) for rule in rules]


def verdict(outcomes) -> str:
    """Any fail fails; else any undetermined undetermines; else pass."""
    if not outcomes:
        return UNDETERMINED
    if any(o.verdict == FAIL for o in outcomes):
        return FAIL
    if any(o.verdict == UNDETERMINED for o in outcomes):
        return UNDETERMINED
    return PASS

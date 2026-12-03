"""Independent answers, counted as parties rather than as documents.

Why this module exists
----------------------
in-toto's layout says a step may carry ``THRESHOLD``: "how many pieces of link
metadata must be provided to verify this step". Two candidate solutions to the
same problem are in front of us, and only one of them is a rule about people:

* Count documents. Three copies of one attestation satisfy "3".
* Count parties. Three attestations from the same identifier are one opinion.

This module implements the second reading, because the first one is satisfied
by a copy command and therefore answers nothing. A quorum is met by distinct
``attester`` identifiers whose answers are fresh at the decision instant; a
second answer from an attester we already counted is a refresh of that
attester's opinion, not a second opinion.

``attester`` is an opaque string. This module does not verify signatures and
does not read a key directory; whoever calls it is responsible for having
established that the identifier on an answer is the party that gave it. What
is checked here is the arithmetic that no other layer in this repository
performs: how many *distinct* parties are inside the bound at A, and what the
record should say when the answer is "fewer than required".

Three outcomes, and why the middle one is not a pass
----------------------------------------------------
``PASS``          at least ``required`` distinct attesters, each with an answer
                  dated at or before A and no older than the bound.
``FAIL``          enough distinct attesters answered, but too few of them are
                  inside the bound. Something was asked and the answer aged out;
                  that is a finding about the world, not a gap in the record.
``INCONCLUSIVE``  fewer distinct attesters answered than the quorum needs. We
                  cannot say the answer aged out, because nobody gave one. This
                  is the state that must not be rounded up: a two-of-three
                  quorum with one answer is not "one third fresh", it is
                  unknown. The same state is used when an answer is dated after
                  the decision, because a clock disagreement is not freshness.

Aggregation is worst-wins, the same order as ``authority_age``: FAIL over
INCONCLUSIVE over PASS. A profile that declares a link and supplies nothing for
it is INCONCLUSIVE, never absent from the record -- the defect fixed in that
module for single answers applies here too, and a silently dropped link would
make a quorum of one look like a quorum of two.

Deliberately not here
--------------------
No signature checking, no key lookup, no clock: the callers pass ``decision_at``
and the answers. A module that read its own clock could not be tested for the
case that matters, where an answer arrives, ages, and the quorum is re-counted
at a later instant.
"""

from __future__ import annotations

from datetime import datetime, timezone

SCHEMA = "uibc-authority-quorum/1"

PASS = "PASS"
FAIL = "FAIL"
INCONCLUSIVE = "INCONCLUSIVE"

__all__ = [
    "SCHEMA",
    "PASS",
    "FAIL",
    "INCONCLUSIVE",
    "evaluate_quorum",
    "attester_ages",
]


def _instant(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("%s must be an ISO-8601 string, got %r" % (name, value))
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("%s is not ISO-8601: %s" % (name, exc)) from None
    if parsed.tzinfo is None:
        raise ValueError("%s carries no timezone; a local time is not an instant" % name)
    return parsed.astimezone(timezone.utc)


def _bound_for(bounds, link):
    value = bounds.get(link, bounds.get("*"))
    if value is None:
        raise ValueError("no bound for link %r and no '*' default" % (link,))
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError("bound for %r must be a positive number of seconds" % (link,))
    return value


def _required_for(quorum, link):
    value = quorum.get(link, quorum.get("*", 1))
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError("quorum for %r must be a positive integer" % (link,))
    return value


def attester_ages(answers, link, decision_at):
    """Newest answer per distinct attester, as (attester, iat, age) triples.

    A repeated answer from one attester replaces the earlier one rather than
    adding to the count; taking the newest is what makes a refresh count as a
    refresh. An answer with no attester is refused rather than assigned to a
    synthetic party, because merging two anonymous answers into one identity
    would overstate the quorum exactly where the record is thinnest.
    """
    decision = _instant(decision_at, "decision_at")
    newest = {}
    for answer in answers:
        if answer.get("link") != link:
            continue
        attester = answer.get("attester")
        if not isinstance(attester, str) or not attester.strip():
            raise ValueError("an answer for %r carries no attester" % (link,))
        iat = _instant(answer.get("iat"), "answer.iat")
        if attester not in newest or iat > newest[attester]:
            newest[attester] = iat
    rows = []
    for attester, iat in newest.items():
        rows.append((attester, iat, (decision - iat).total_seconds()))
    return sorted(rows)


def evaluate_quorum(profile, decision_at):
    """Judge declared links against a quorum of distinct, fresh attesters.

    ``profile`` carries ``bounds`` (seconds, with an optional ``"*"`` default),
    ``quorum`` (``required`` per link, default 1, ``"*"`` allowed) and
    ``answers`` (``link``, ``attester``, ``iat``).

    Returns a record whose ``verdict`` is the worst row state. Rows are present
    for every declared link, including links with no answer at all.
    """
    bounds = profile.get("bounds") or {}
    quorum = profile.get("quorum") or {}
    answers = profile.get("answers") or []
    if not bounds:
        raise ValueError("profile declares no bounds")
    declared = set(k for k in bounds if k != "*")
    declared |= set(quorum_keys for quorum_keys in quorum if quorum_keys != "*")
    declared |= set(a.get("link") for a in answers if a.get("link"))
    if not declared:
        raise ValueError("profile declares no links")

    rows = []
    for link in sorted(declared):
        bound = _bound_for(bounds, link)
        required = _required_for(quorum, link)
        parties = attester_ages(answers, link, decision_at)
        fresh = [p for p in parties if 0 <= p[2] <= bound]
        stale = [p for p in parties if p[2] > bound]
        skewed = [p for p in parties if p[2] < 0]
        row = {
            "link": link,
            "required": required,
            "bound_seconds": bound,
            "distinct_attesters": len(parties),
            "fresh": [p[0] for p in fresh],
            "stale": [p[0] for p in stale],
            "skewed": [p[0] for p in skewed],
            "ages_seconds": {p[0]: p[2] for p in parties},
        }
        if skewed:
            row.update({"state": INCONCLUSIVE, "reason": "clock-skew",
                        "detail": "an answer is dated after the decision; clocks disagree"})
        elif len(fresh) >= required:
            row.update({"state": PASS, "reason": "quorum-met",
                        "detail": "%d of %d required attesters are inside the bound"
                                  % (len(fresh), required)})
        elif len(fresh) + len(stale) >= required:
            row.update({"state": FAIL, "reason": "quorum-stale",
                        "detail": "enough attesters answered; %d of %d are inside the bound"
                                  % (len(fresh), required)})
        else:
            row.update({"state": INCONCLUSIVE, "reason": "quorum-short",
                        "detail": "%d distinct attesters answered; %d required"
                                  % (len(fresh) + len(stale), required)})
        rows.append(row)

    worst = PASS
    for row in rows:
        if row["state"] == FAIL:
            worst = FAIL
            break
        if row["state"] == INCONCLUSIVE:
            worst = INCONCLUSIVE
    return {
        "schema": SCHEMA,
        "decision_at": decision_at,
        "verdict": worst,
        "rows": rows,
    }

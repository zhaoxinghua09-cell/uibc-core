"""Relations that must hold whatever the input was, and a control so the check is not blind.

Taken from a sibling project's round 24: five metamorphic relations plus one control,
because a check that only compares "did anything change" goes green when the harness
itself stops looking. Their control is the sharp part - "if the control does not fire,
the whole check is blind and the station fails".

Here the judged subject is this repository's own freshness kernel,
`uibc_core.authority_age.check_link` and `evaluate_links`, whose verdicts are decided
by time arithmetic. The relations:

- `shift-uniform` - moving both the answer time and the decision time forward by the
  same amount (1, 30, 365 days, and backwards) must not move the state: the verdict is
  a function of the gap, not of where the calendar happens to be.
- `same-instant` - the same instant written differently (`Z`, `+00:00`, `+08:00`,
  fractional seconds) must produce the same state and the same age.
- `boundary` - an age exactly at the bound passes, one second past fails. Both sides
  are required, so neither "always pass" nor "always fail" survives.
- `rename-links` - renaming every link consistently across answers and bounds must not
  move the aggregate, because the kernel compares values, not literals.

And the control:

- `control:not-blind` - shifting only the decision time past the bound must produce
  FAIL. If the harness cannot see a change it was built to see, everything above is
  noise and the station fails.

`audit()` returns `ready` only when every relation held and every control fired. It
takes no tree: this is a claim about the kernel, not about files.
"""

from __future__ import annotations

import datetime

from uibc_core.authority_age import FAIL, PASS, check_link, evaluate_links
from uibc_core.release_gate import BLOCKED, FAIL as GATE_FAIL, PASS as GATE_PASS, READY, Check

__all__ = ["audit", "control_not_blind", "rename_links", "same_instant", "shift_uniform", "summary"]

BASE_ANSWERS = {"link.a": "2026-11-01T00:00:00Z", "link.b": "2026-11-20T00:00:00Z"}
BASE_DECISION = "2026-12-01T00:00:00Z"
BASE_BOUNDS = {"link.a": 30 * 86400, "link.b": 30 * 86400}


def _shift(instant: str, days: int) -> str:
    parsed = datetime.datetime.fromisoformat(instant.replace("Z", "+00:00"))
    return (parsed + datetime.timedelta(days=days)).isoformat().replace("+00:00", "Z")


def _state(answers, decision, bounds):
    report = evaluate_links(answers, decision, bounds)
    return report["state"], tuple(r["state"] for r in report["links"])


def shift_uniform() -> tuple[bool, str]:
    """Same verdict when both times move by the same amount."""
    baseline, _ = _state(BASE_ANSWERS, BASE_DECISION, BASE_BOUNDS)
    bad = []
    for days in (1, 30, 365, -365):
        answers = {k: _shift(v, days) for k, v in BASE_ANSWERS.items()}
        moved, _ = _state(answers, _shift(BASE_DECISION, days), BASE_BOUNDS)
        if moved != baseline:
            bad.append("%+d days: %s -> %s" % (days, baseline, moved))
    return (not bad), ("%d shifts, all %s" % (4, baseline) if not bad else "; ".join(bad))


def same_instant() -> tuple[bool, str]:
    """One instant, several spellings, one verdict."""
    base = check_link("2026-11-30T00:00:00Z", BASE_DECISION, BASE_BOUNDS["link.a"])
    spellings = [
        "2026-11-30T00:00:00+00:00",
        "2026-11-30T08:00:00+08:00",
        "2026-11-30T00:00:00.000Z",
    ]
    bad = []
    for text in spellings:
        row = check_link(text, BASE_DECISION, BASE_BOUNDS["link.a"])
        if row["state"] != base["state"] or row["age_seconds"] != base["age_seconds"]:
            bad.append("%s -> %s/%.0f" % (text, row["state"], row["age_seconds"]))
    return (not bad), ("%d spellings, all %s at %.0fs" % (
        len(spellings) + 1, base["state"], base["age_seconds"]) if not bad else "; ".join(bad))


def boundary() -> tuple[bool, str]:
    """Exactly at the bound passes; one second past fails."""
    bound = 30 * 86400
    at_bound = check_link("2026-11-01T00:00:00Z", BASE_DECISION, bound)
    past = check_link("2026-11-01T00:00:00Z", "2026-12-01T00:00:01Z", bound)
    ok = at_bound["state"] == PASS and past["state"] == FAIL
    return ok, "at bound %s (%.0fs), one second past %s (%.0fs)" % (
        at_bound["state"], at_bound["age_seconds"], past["state"], past["age_seconds"])


def rename_links() -> tuple[bool, str]:
    """Renaming every link consistently must not move the aggregate."""
    baseline, _ = _state(BASE_ANSWERS, BASE_DECISION, BASE_BOUNDS)
    mapping = {"link.a": "alpha", "link.b": "beta"}
    answers = {mapping[k]: v for k, v in BASE_ANSWERS.items()}
    bounds = {mapping[k]: v for k, v in BASE_BOUNDS.items()}
    renamed, states = _state(answers, BASE_DECISION, bounds)
    return renamed == baseline, "%s vs %s, states %s" % (baseline, renamed, states)


def control_not_blind() -> tuple[bool, str]:
    """Shifting only the decision time must be seen. If not, the harness is blind."""
    answers = {"link.a": "2026-11-01T00:00:00Z"}
    bounds = {"link.a": 30 * 86400}
    fresh = check_link(answers["link.a"], "2026-11-20T00:00:00Z", bounds["link.a"])
    stale = check_link(answers["link.a"], "2026-12-20T00:00:00Z", bounds["link.a"])
    ok = fresh["state"] == PASS and stale["state"] == FAIL
    return ok, "fresh %s, stale %s" % (fresh["state"], stale["state"])


RELATIONS = (
    ("shift-uniform", shift_uniform),
    ("same-instant", same_instant),
    ("boundary", boundary),
    ("rename-links", rename_links),
)
CONTROLS = (("control:not-blind", control_not_blind),)


def audit(root=None) -> tuple[str, list[Check]]:
    checks: list[Check] = []
    for name, fn in RELATIONS:
        ok, why = fn()
        checks.append(Check(name, GATE_PASS if ok else GATE_FAIL, why))
    for name, fn in CONTROLS:
        ok, why = fn()
        checks.append(Check(name, GATE_PASS if ok else GATE_FAIL, why))
    return (READY if all(c.verdict == GATE_PASS for c in checks) else BLOCKED), checks


def summary(root=None) -> str:
    held = 0
    for name, fn in RELATIONS:
        held += 1 if fn()[0] else 0
    return '{"relations": %d, "held": %d, "controls": %d}' % (len(RELATIONS), held, len(CONTROLS))

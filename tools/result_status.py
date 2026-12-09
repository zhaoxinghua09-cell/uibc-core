"""The five statuses, and the one rule that matters about them.

The order (§五) says UNKNOWN, INCOMPLETE, BLOCKED and FAILED must never be
converted into PASS by anything automatic. That sentence only has teeth if
there is exactly one place that combines statuses, and if that place has the
rule written into it rather than into the callers' good intentions.

So: combine() takes any number of statuses and returns the least favourable
one. There is no argument, no flag and no keyword that promotes. A caller that
wants to report PASS has to have collected only PASS.
"""

STATUSES = ("PASS", "UNKNOWN", "INCOMPLETE", "BLOCKED", "FAILED")

# Higher is worse. UNKNOWN sits above PASS because "not measured" is not a
# result; it sits below INCOMPLETE because an incomplete run at least ran.
SEVERITY = {"PASS": 0, "UNKNOWN": 1, "INCOMPLETE": 2, "BLOCKED": 3, "FAILED": 4}


def check(status):
    """Reject a status nobody defined, instead of quietly treating it as PASS."""
    if status not in SEVERITY:
        raise ValueError(f"{status!r} is not one of {STATUSES}")
    return status


def combine(statuses):
    """The least favourable status in the list. Empty is UNKNOWN, never PASS."""
    items = list(statuses)
    if not items:
        return "UNKNOWN"
    return max((check(s) for s in items), key=lambda s: SEVERITY[s])


def is_pass(status):
    return check(status) == "PASS"


def promotes(before, after):
    """True when a combination would turn something worse into PASS."""
    return not is_pass(before) and is_pass(after)
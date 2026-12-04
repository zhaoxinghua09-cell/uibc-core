"""Every field this repository calls a date must be a date - or say why it is not.

Taken from a sibling project's round 21: `valid_to` dates were required to be present
and compared to `as_of`, but never checked to be a date, so

```
valid_to "zzz"          -> pass   (sorts after as_of, so "not expired")
valid_to "2026-02-31"   -> pass
valid_to "99999-12-31"  -> pass   (a certificate good for 77,000 years)
```

and the same unreadable date was "expired" or "valid" depending on how its first
character sorted.

This repository's date gate (#649) scans *source code* for places that compare dates
as strings. This census asks the other half of the question: among the data the
kernels actually judge, which fields are called dates and are not ones?

`audit(root)` walks `vectors/**/*.json` - the inputs the kernels are run against -
and classifies every string value under a key whose last underscore-separated token
is one of `at`, `date`, `iat`, `exp`, `to`, `from`, `until`, `since`:

- `calendar` - a plain `YYYY-MM-DD`;
- `instant` - an ISO-8601 instant carrying a zone (`Z`, `+hh:mm`, `-00:00`);
- `naive` - an instant with no zone, which is not an instant at all: read as UTC by
  one tool and local time by another;
- `other` - anything else, including `"zzz"`, `"fixture"`, `"2026-02-31"`.

`naive` and `other` are defects **unless** they appear in
`docs/DATE-FIELD-EXCEPTIONS.json`, where each entry must carry the path, the key, the
exact value and a reason - and the value must still be in that file, so an exception
cannot outlive the thing it excused. A negative control that feeds `"2026-12-03T23:58:00"`
to show the kernel refuses it is a legitimate exception; it is not a licence for
others.

Controls: a planted `"zzz"` and a planted `"2026-02-31"` must both be classified
`other`; a real `"2026-02-31"` must not be accepted as a calendar date even by the
parser this module uses.

    gates: fields:dated (counts per class), exceptions:grounded, control:census-not-blind
"""

from __future__ import annotations

import json
import pathlib
import re

from uibc_core.cal_date import is_calendar_date
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "census", "classify", "is_dated_key", "load_exceptions", "summary"]

SCOPE = ("vectors",)
EXCEPTIONS = "docs/DATE-FIELD-EXCEPTIONS.json"
DATED_TOKENS = {"at", "date", "iat", "exp", "to", "from", "until", "since", "before", "after"}
INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$")


def is_dated_key(key: object) -> bool:
    """A key is dated when its last underscore-separated token names a time."""
    return isinstance(key, str) and key.lower().split("_")[-1] in DATED_TOKENS


def classify(value: str) -> str:
    """`calendar`, `instant`, `naive` or `other` - never a guess."""
    if is_calendar_date(value):
        return "calendar"
    if INSTANT.match(value):
        return "instant"
    if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$", value):
        return "naive"
    return "other"


def census(root: pathlib.Path) -> list[dict]:
    """Every dated string field in scope, with its file and class."""
    root = pathlib.Path(root)
    rows = []
    for sub in SCOPE:
        for path in sorted((root / sub).rglob("*.json")):
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            stack = [doc]
            while stack:
                cur = stack.pop()
                if isinstance(cur, dict):
                    for key, value in cur.items():
                        if is_dated_key(key) and isinstance(value, str):
                            rows.append({
                                "path": path.relative_to(root).as_posix(),
                                "key": key,
                                "value": value,
                                "class": classify(value),
                            })
                        if isinstance(value, (dict, list)):
                            stack.append(value)
                elif isinstance(cur, list):
                    stack.extend(x for x in cur if isinstance(x, (dict, list)))
    return rows


def load_exceptions(root: pathlib.Path) -> list[dict]:
    path = pathlib.Path(root) / EXCEPTIONS
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get("exceptions", [])


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    rows = census(root)
    if not rows:
        return BLOCKED, [Check("fields:dated", UNKNOWN, "no dated field found in scope")]

    counts = {"calendar": 0, "instant": 0, "naive": 0, "other": 0}
    for row in rows:
        counts[row["class"]] += 1

    exceptions = load_exceptions(root)
    keys = {(e.get("path"), e.get("key"), e.get("value")) for e in exceptions}

    unexcused = [r for r in rows if r["class"] in ("naive", "other")
                 and (r["path"], r["key"], r["value"]) not in keys]
    checks = [Check("fields:dated", PASS if not unexcused else FAIL,
                    "%d dated fields: %d calendar, %d instant, %d naive, %d other%s" % (
                        len(rows), counts["calendar"], counts["instant"], counts["naive"], counts["other"],
                        "" if not unexcused else "; unexcused: " + ", ".join(
                            "%s %s=%r (%s)" % (r["path"], r["key"], r["value"], r["class"])
                            for r in unexcused[:4])))]

    grounded, problems = 0, []
    for e in exceptions:
        path = root / str(e.get("path", ""))
        if not path.is_file():
            problems.append("%s: no such file" % e.get("path"))
            continue
        text = path.read_text(encoding="utf-8")
        if str(e.get("value", "")) not in text:
            problems.append("%s %s: value %r no longer there" % (e.get("path"), e.get("key"), e.get("value")))
            continue
        if not str(e.get("reason", "")).strip():
            problems.append("%s %s: no reason" % (e.get("path"), e.get("key")))
            continue
        grounded += 1
    checks.append(Check("exceptions:grounded", PASS if not problems else FAIL,
                        "%d exception(s) grounded%s" % (
                            grounded, "" if not problems else ": " + "; ".join(problems[:4]))))

    planted = ["zzz", "2026-02-31", "99999-12-31"]
    classes = [classify(v) for v in planted]
    blind = [v for v, c in zip(planted, classes) if c != "other"]
    checks.append(Check("control:census-not-blind", PASS if not blind else FAIL,
                        "planted %s classified %s" % (planted, classes)))

    return (READY if all(c.verdict == PASS for c in checks) else BLOCKED), checks


def summary(root: pathlib.Path) -> str:
    counts = {"calendar": 0, "instant": 0, "naive": 0, "other": 0}
    for row in census(root):
        counts[row["class"]] += 1
    return json.dumps({"dated": sum(counts.values()), "of_which_device": {
        k: counts[k] for k in ("naive", "other")}, "exceptions": len(load_exceptions(root))},
        sort_keys=True)

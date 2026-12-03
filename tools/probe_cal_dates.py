"""The #293 date family, measured: what string ordering and swallowed errors accept."""

from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from uibc_core.cal_date import days_between, is_calendar_date, probe_string_order_sites

TRUE = ["2026-01-01", "2026-01-02", "2026-12-31",
        "1970-01-01", "2000-02-29", "2024-02-29"]
# Muse's six holes, plus the shapes our gate has to keep refusing.
FALSE = ["aaa", "bbb", "ccc", "ddd", "jan", "month", "2026-04-04x", "2026-02-31",
         "99999-04-04", "2026-3-4", "2026-13-01", "2026-00-10", "", None, 20260101,
         "\uff12\uff10\uff12\uff16-\uff10\uff14-\uff10\uff14", " 2026-04-04", "2026-04-04 "]


def string_order_judge(pairs):
    """The judge Muse replaced: chronological order as string order."""
    return [{"pair": p, "pass": p[0] <= p[1] <= p[2] <= p[3]} for p in pairs]


def cal_date_judge(pairs):
    out = []
    for p in pairs:
        bad = [v for v in p if not is_calendar_date(v)]
        out.append({"pair": p, "pass": not bad and all(
            days_between(a, b) >= 0 for a, b in zip(p, p[1:])), "bad": bad})
    return out


def lenient_gap(a, b):
    """The swallowed-exception version: an unreadable date is an on-time one."""
    try:
        return days_between(a, b)
    except ValueError:
        return 0


def main():
    work = pathlib.Path(__file__).resolve().parents[1]
    (work / "tools/out").mkdir(parents=True, exist_ok=True)
    lettered = [("aaa", "bbb", "ccc", "ddd"), ("2026-01-01", "2026-02-31", "2026-03-01", "2026-04-01"),
                ("2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"),
                ("jan", "feb", "mar", "apr"), ("2026-04-04x", "2026-04-05", "2026-04-06", "2026-04-07")]
    s_order = string_order_judge(lettered)
    s_cal = cal_date_judge(lettered)
    wrong_order = sum(1 for r in s_order if r["pass"])
    caught = sum(1 for r in s_cal if not r["pass"])
    print("judge string-order accepts %d/%d chronologies, cal-date accepts %d"
          % (wrong_order, len(lettered), len(s_cal) - caught))

    gaps = [("zzz", "2026-04-10"), ("2026-02-31", "2026-03-10"),
            ("2026-04-01", "2026-04-05"), ("2026-04-01", "2026-04-20")]
    lenient_ok = sum(1 for a, b in gaps if lenient_gap(a, b) <= 15)
    strict = []
    for a, b in gaps:
        try:
            strict.append(days_between(a, b) <= 15)
        except ValueError:
            strict.append(None)
    print("deadline lenient reads %d/%d as on-time; strict decides %d, refuses %d"
          % (lenient_ok, len(gaps), sum(1 for s in strict if s is True),
             sum(1 for s in strict if s is None)))

    srcs = []
    for p in sorted((work / "uibc_core").glob("*.py")):
        srcs.append((p.name, p.read_text(encoding="utf-8")))
    hits = probe_string_order_sites(srcs)
    gated = []
    for h in hits:
        text = dict(srcs)[h["file"]]
        h["gate"] = ("strict reader in module"
                     if ("strptime" in text or "is_calendar_date" in text or "_read_time" in text)
                     else "no reader found")
        gated.append(h)
    justified = sum(1 for h in gated if h["gate"] == "strict reader in module")
    print("probe scanned %d modules, named %d string-ordered date sites, %d behind a strict reader"
          % (len(srcs), len(hits), justified))
    for h in gated:
        print("  %(file)s:%(line)d %(op)s [%(gate)s]  %(code)s" % h)
    json.dump({"accepted_by_string_order": wrong_order,
               "refused_by_cal_date": caught,
               "sites": gated,
               "justified": justified},
              open(work / "tools/out/cal_date_probe.json", "w"), indent=1)


if __name__ != "__main__":
    raise ImportError("run as a script")
main()
print("OK")

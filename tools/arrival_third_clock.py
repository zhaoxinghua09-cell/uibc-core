"""A clock the person writing the arrival cannot set.

`docs/independent-runs/ARRIVALS.json` is our word for when a file landed. Nothing stops
whoever writes it from writing any time at all, including a time that makes a stale
receipt look fresh. The pull request that carried the file has timestamps GitHub
assigned, not us: it was opened at some instant and closed at another. Any arrival
recorded as having come in through that pull request has to fall inside that bracket.

    python tools/arrival_third_clock.py --fetch 636        # record what GitHub says
    python tools/arrival_third_clock.py --write | --check

The bracket is a bound, not a proof: a receipt that arrived by mail has no pull request
and is reported as unbracketed instead of being passed. Someone who edits both
`ARRIVALS.json` and `PROVIDER-EVENTS.json` can still lie - what they cannot do is edit
what the API returns, so the record here is re-fetchable by anyone with the number.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402
import record_arrival  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVENTS = ROOT / "docs" / "independent-runs" / "PROVIDER-EVENTS.json"
READING = ROOT / "docs" / "arrival-third-clock.json"
PAGE = ROOT / "docs" / "ARRIVAL-THIRD-CLOCK.md"
SCHEMA = "uibc-provider-events/1"
API = "https://api.github.com/repos/zhaoxinghua09-cell/uibc-core"


def load_events() -> dict:
    if not EVENTS.is_file():
        return {"schema": SCHEMA, "source": API, "pull_requests": {}}
    return json.loads(EVENTS.read_text(encoding="utf-8"))


def fetch(number: int) -> dict:
    req = urllib.request.Request("%s/pulls/%d" % (API, number),
                                 headers={"User-Agent": "uibc-arrival-clock"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        doc = json.loads(resp.read().decode("utf-8"))
    return {
        "title": doc.get("title"),
        "state": doc.get("state"),
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at"),
        "merged_at": doc.get("merged_at"),
        "head_sha": (doc.get("head") or {}).get("sha"),
    }


def _bracket(pr: dict) -> tuple[str, str]:
    return pr["created_at"], pr.get("merged_at") or pr["updated_at"]


def judge(arrivals: dict, events: dict, key: str) -> dict:
    """Where does this recorded arrival sit relative to the pull request that carried it?"""
    row = arrivals.get(key) or {}
    pr_no = row.get("pr")
    if not pr_no:
        return {"file": key, "status": "unbracketed", "arrived_utc": row.get("arrived_utc"),
                "why": "no pull request recorded, so nothing outside this repository bounds it"}
    pr = (events.get("pull_requests") or {}).get(str(pr_no))
    if not pr:
        return {"file": key, "status": "unbracketed", "arrived_utc": row.get("arrived_utc"),
                "why": "pull request %s is not in the provider log - fetch it before trusting this row"
                       % pr_no}
    lo, hi = _bracket(pr)
    got = row.get("arrived_utc") or ""
    if got < lo:
        return {"file": key, "status": "before_the_pull_request", "arrived_utc": got,
                "bracket": [lo, hi],
                "why": "the arrival is dated before PR #%s was opened, so it cannot have come in "
                       "through it" % pr_no}
    if got > hi:
        return {"file": key, "status": "after_the_pull_request_closed", "arrived_utc": got,
                "bracket": [lo, hi],
                "why": "the arrival is dated after PR #%s closed, so the merge could not have "
                       "recorded it then" % pr_no}
    return {"file": key, "status": "inside", "arrived_utc": got, "bracket": [lo, hi],
            "why": "the arrival falls inside the window the provider assigned to PR #%s" % pr_no}


def build() -> dict:
    log = record_arrival.build()
    events = load_events()
    rows = [judge(log["arrivals"], events, key) for key in sorted(log["arrivals"])]
    # what the checker does with four records it did not choose
    probe_pr = {"created_at": "2026-12-04T10:00:00Z", "updated_at": "2026-12-06T10:00:00Z",
                "merged_at": None}
    probe_events = {"pull_requests": {"9001": probe_pr}}
    probes = []
    for label, arrived in (
        ("inside_the_window", "2026-12-05T00:00:00Z"),
        ("before_it_was_opened", "2026-12-01T00:00:00Z"),
        ("after_it_closed", "2026-12-09T00:00:00Z"),
    ):
        v = judge({"probe.json": {"arrived_utc": arrived, "pr": 9001}}, probe_events, "probe.json")
        probes.append({"attempted": "%s (%s)" % (label.replace("_", " "), arrived),
                       "status": v["status"], "why": v["why"].replace("#9001", "#9001")})
    unbracketed = judge({"mail.json": {"arrived_utc": "2026-12-05T00:00:00Z"}}, probe_events,
                        "mail.json")
    probes.append({"attempted": "a receipt that arrived by mail, with no pull request",
                   "status": unbracketed["status"], "why": unbracketed["why"]})
    return {
        "schema": "uibc-arrival-third-clock/1",
        "events": events,
        "arrivals_checked": len(rows),
        "rows": rows,
        "counts": {
            "inside": sum(r["status"] == "inside" for r in rows),
            "before_the_pull_request": sum(r["status"] == "before_the_pull_request" for r in rows),
            "after_the_pull_request_closed": sum(
                r["status"] == "after_the_pull_request_closed" for r in rows),
            "unbracketed": sum(r["status"] == "unbracketed" for r in rows),
        },
        "probes": probes,
        "rule": ("An arrival recorded as having come in through a pull request must fall between "
                 "that pull request's opened and closed times, both assigned by the provider"),
        "limit": ("This bounds the merger's clock, it does not replace it: a mail-borne receipt has "
                  "no bracket, and the provider log is only as good as the last fetch"),
    }


def render_md(doc: dict) -> str:
    out = ["# The third clock: what GitHub says a pull request's window was", ""]
    out.append("`ARRIVALS.json` says when a file landed. That sentence is ours. A pull request has "
               "two times we did not choose - when it opened and when it closed - and an arrival "
               "recorded as having come in through it has to sit between them.")
    out.append("")
    ev = doc["events"]
    if ev.get("captured_at"):
        out.append("This log was captured at **%s** via <%s>; re-run `--fetch` to diff against "
                   "what the provider says now." % (ev["captured_at"], ev["captured_via"]))
        out.append("")
    prs = (ev.get("pull_requests") or {})
    if prs:
        out.append("| pull request | opened | closed | state | head |")
        out.append("|---|---|---|---|---|")
        for number, pr in sorted(prs.items()):
            out.append("| #%s | %s | %s | %s | `%s` |" % (
                number, pr.get("created_at"), pr.get("merged_at") or pr.get("updated_at"),
                pr.get("state"), (pr.get("head_sha") or "-")[:12]))
        out.append("")
    else:
        out.append("**No pull request has been fetched into this log yet.** Empty is the honest state.")
        out.append("")
    counts = doc["counts"]
    out.append("Arrivals checked: **%d** - inside %d, before the pull request %d, after it closed %d, "
               "unbracketed %d." % (doc["arrivals_checked"], counts["inside"],
                                    counts["before_the_pull_request"],
                                    counts["after_the_pull_request_closed"], counts["unbracketed"]))
    out.append("")
    if doc["rows"]:
        out.append("| file | arrived | window | verdict |")
        out.append("|---|---|---|---|")
        for row in doc["rows"]:
            window = " / ".join(row.get("bracket") or ["-", "-"])
            out.append("| `%s` | %s | %s | %s |" % (row["file"], row["arrived_utc"], window,
                                                    row["status"]))
        out.append("")
    out.append("## Four records the checker did not choose")
    out.append("")
    for probe in doc["probes"]:
        out.append("- %s -> **%s**. %s." % (probe["attempted"], probe["status"], probe["why"]))
    out.append("")
    out.append("## What this is and is not")
    out.append("")
    out.append(doc["rule"] + ".")
    out.append("")
    out.append(doc["limit"] + ".")
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", type=int)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.fetch:
        events = load_events()
        events.setdefault("pull_requests", {})[str(args.fetch)] = fetch(args.fetch)
        write_lf(EVENTS, json.dumps(events, indent=2, sort_keys=True) + "\n")
        print("fetched: PR #%d -> docs/independent-runs/PROVIDER-EVENTS.json" % args.fetch)
        return 0
    doc = build()
    if args.write:
        write_lf(READING, json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        write_lf(PAGE, render_md(doc))
        print("written: arrival-third-clock.json, ARRIVAL-THIRD-CLOCK.md (%d arrivals)"
              % doc["arrivals_checked"])
        return 0
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ok = READING.is_file() and READING.read_text(encoding="utf-8") == fresh
        ok = ok and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc)
        ok = ok and doc["counts"]["before_the_pull_request"] == 0 \
            and doc["counts"]["after_the_pull_request_closed"] == 0
        print("THIRD CLOCK %s (%d arrivals, %d unbracketed)"
              % ("OK" if ok else "FAIL", doc["arrivals_checked"], doc["counts"]["unbracketed"]))
        return 0 if ok else 1
    print("THIRD CLOCK %d arrival(s) checked" % doc["arrivals_checked"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

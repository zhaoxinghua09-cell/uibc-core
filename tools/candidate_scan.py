"""Search the package registries, not just GitHub, and make every hit account for itself.

Why this exists: rounds 69-79 searched `GET /search/repositories` and nothing else. A
registry package whose repository is unstarred, private, or hosted somewhere other than
GitHub never appears in that index, so the competitor list was built on one shelf of the
library and nothing in the repo said which shelves had not been read.

Two rules this file enforces:

1. every hit that a query returns gets a disposition - `in_space`, `out_of_space` (with a
   reason), or `known` (already on record). A query that returns eight packages and has
   two quoted and six silently dropped is the failure this is written against;
2. a registry that could not be read is recorded as unreadable, not as empty. PyPI answers
   200 with a bot-challenge page; that is a 200 with no results in it and it is not
   evidence that nothing exists there.

`--check` is offline and is what CI runs: it validates the recorded JSON, never the network.
"""
import argparse
import datetime
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "docs" / "candidate-scan-20261202.json"
DEFAULT_DISPOSITIONS = ROOT / "docs" / "candidate-dispositions-20261202.json"
DEFAULT_QUEUE = ROOT / "docs" / "candidate-queue.json"

NPM = "https://registry.npmjs.org/-/v1/search?text={q}&size={n}"
PYPI = "https://pypi.org/search/?q={q}"

QUERIES = [
    "attestation receipt",
    "model provenance",
    "inference attestation",
    "agent receipt",
    "proof of execution",
]
SIZE = 6
TIMEOUT = 25
VERDICTS = ("in_space", "out_of_space", "known")
# a search that keeps returning nothing but the same eight packages is not a wider search
MAX_IDENTICAL_RUNS = 2


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "uibc-candidate-scan/1"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.status, r.read().decode("utf-8", "replace")


def _get_retry(url, tries=3):
    """A query that times out is recorded as a failure, never as an empty shelf."""
    last = ""
    for i in range(tries):
        try:
            return _get(url)
        except Exception as exc:  # noqa: BLE001 - the message is the evidence
            last = "%s: %s" % (type(exc).__name__, exc)
            time.sleep(2 + 2 * i)
    return None, last


def _repo_url(raw):
    """Registries hand back `git+https://host/o/r.git` or `git://host/o/r`; keep one shape."""
    s = (raw or "").strip()
    for pre in ("git+", "git://"):
        if s.startswith(pre):
            s = s[len(pre):]
    if s.startswith("ssh://git@"):
        s = "https://" + s[len("ssh://git@"):].replace(":", "/", 1)
    if s.endswith(".git"):
        s = s[:-4]
    return s


def _npm(q):
    status, body = _get_retry(NPM.format(q=urllib.parse.quote(q), n=SIZE))
    if status is None:
        return {"registry": "npm", "text": q, "http_status": None, "readable": False,
                "hits_shown": 0, "hits": [], "error": body,
                "note": "the request failed; this query read nothing and proves nothing"}
    doc = json.loads(body)
    out = []
    for o in doc.get("objects", []):
        p = o["package"]
        out.append({
            "name": p["name"],
            "version": p.get("version"),
            "published": (p.get("date") or "")[:10],
            "description": re.sub(r"\s+", " ", p.get("description") or "").strip()[:200],
            "address": _repo_url((p.get("links") or {}).get("repository") or ""),
        })
    return {"registry": "npm", "text": q, "http_status": status, "readable": True,
            "hits_shown": SIZE, "hits": out}


def _pypi(q):
    """PyPI's search page is behind a client challenge. Detect it instead of reading 0 hits."""
    status, body = _get_retry(PYPI.format(q=urllib.parse.quote(q)))
    if status is None:
        return {"registry": "pypi", "text": q, "http_status": None, "readable": False,
                "hits_shown": 0, "hits": [], "error": body,
                "note": "the request failed; this query read nothing and proves nothing"}
    challenged = "Client Challenge" in body or "package-snippet__name" not in body
    return {
        "registry": "pypi", "text": q, "http_status": status,
        "readable": not challenged,
        "body_bytes": len(body),
        "hits_shown": 0 if challenged else None,
        "hits": [],
        "note": ("answered %d with a bot-challenge page and no result list; recorded as "
                 "unreadable, which is not the same as 'no package matches'" % status)
        if challenged else "",
    }


def build(dispositions):
    queries = []
    for q in QUERIES:
        queries.append(_npm(q))
        queries.append(_pypi(q))
    hits = {}
    for q in queries:
        for h in q["hits"]:
            hits.setdefault(h["name"], h)
    rows = []
    for name, h in sorted(hits.items()):
        d = dispositions.get(name)
        rows.append({
            "name": name, "version": h["version"], "published": h["published"],
            "address": h["address"], "found_by": [
                q["text"] for q in queries if any(x["name"] == name for x in q["hits"])],
            "description": h["description"],
            "verdict": d["verdict"] if d else "unreviewed",
            "reason": d.get("reason", "") if d else "",
        })
    return {
        "kind": "candidate_scan",
        "scanned_at": "2026-12-02",
        "why": (
            "Competitor searches up to round 80 queried GitHub repositories only. This scans "
            "the npm registry instead, so a package whose repository is unstarred, private "
            "or hosted elsewhere can still be seen - and so that every result is either "
            "quoted or dismissed on the record, not dropped."),
        "query_surface": {
            "before": "GET /search/repositories (GitHub), rounds 69-80",
            "now": ["npm registry search", "PyPI search page (attempted)"],
            "still_unread": [
                "PyPI (client challenge on the search page; no API)",
                "crates.io, Maven Central, NuGet, RubyGems (not queried at all)",
                "GitLab, Codeberg, Gitee project search (not queried at all)",
                "anything not published to a package registry: papers, RFCs, company docs"],
        },
        "queries": queries,
        "candidates": rows,
        "counts": {
            "queries_run": len(QUERIES),
            "registries_read": 1,
            "registries_unreadable": 1,
            "distinct_hits": len(rows),
            "in_space": sum(1 for r in rows if r["verdict"] == "in_space"),
            "out_of_space": sum(1 for r in rows if r["verdict"] == "out_of_space"),
            "known": sum(1 for r in rows if r["verdict"] == "known"),
            "unreviewed": sum(1 for r in rows if r["verdict"] == "unreviewed"),
        },
        "limit": (
            "One registry, five phrases, six results each, one day. A package that names itself "
            "differently than these five phrases will not appear, and the two registries that "
            "return nothing readable are not evidence of absence. This widens the shelf that "
            "was read; it does not close the search."),
    }


def build_queue(doc):
    """Everything kept as in_space becomes a queue entry, grouped by repository.

    The point of a queue rather than a paragraph: an object that is found but not measured is
    a known hole with a date on it, not a sentence in a report that nobody re-reads.
    """
    by_addr = {}
    for r in doc["candidates"]:
        if r["verdict"] != "in_space":
            continue
        key = r["address"]
        e = by_addr.setdefault(key, {"address": key, "packages": [], "found_by": [],
                                    "first_seen": doc["scanned_at"], "status": "pending",
                                    "why_pending": "found by the registry scan; not cloneable "
                                                   "into the axis snapshot yet"})
        e["packages"].append(r["name"])
        for q in r["found_by"]:
            if q not in e["found_by"]:
                e["found_by"].append(q)
    entries = sorted(by_addr.values(), key=lambda e: e["address"])
    return {
        "kind": "candidate_queue",
        "why": ("Objects found in space and not yet measured. Without a list, 'we compared "
                "against the field' means 'we compared against the names that happened to be "
                "written down'."),
        "ttl_days": 30,
        "rule": ("an entry is either pending or measured; pending carries the date it was "
                 "found, and a pending entry older than ttl_days fails the check - it has to be "
                 "measured or dismissed on the record, not parked"),
        "entries": entries,
        "counts": {"in_space_objects": len(entries),
                   "pending": sum(1 for e in entries if e["status"] == "pending"),
                   "measured": sum(1 for e in entries if e["status"] == "measured")},
        "limit": ("Found by five npm queries on one day. Being on this list is not a claim that "
                  "the object is good or that it is comparable - it means nobody has measured it "
                  "and that is now recorded instead of forgotten."),
    }


def check_queue(path, scan_path):
    q = json.loads(Path(path).read_text(encoding="utf-8"))
    problems = []
    if q.get("kind") != "candidate_queue":
        problems.append("not a candidate_queue file")
    if not isinstance(q.get("ttl_days"), int) or q["ttl_days"] <= 0:
        problems.append("ttl_days missing or not a positive integer")
    entries = q.get("entries") or []
    if not entries:
        problems.append("queue empty - a scan that kept nothing still says so explicitly")
    seen = set()
    for e in entries:
        a = e.get("address") or ""
        if a in seen:
            problems.append("%s: in the queue twice" % a)
        seen.add(a)
        if not a.startswith(("https://github.com/", "https://gitlab.com/")):
            problems.append("%s: not a repository address this project can clone" % a)
        if e.get("status") not in ("pending", "measured"):
            problems.append("%s: status %r is not pending or measured" % (a, e.get("status")))
        if not (e.get("why_pending") or "").strip():
            problems.append("%s: no reason recorded for it still being unmeasured" % a)
        days = _age_days(e.get("first_seen") or "")
        if days is None:
            problems.append("%s: first_seen is not an ISO date" % a)
        elif e.get("status") == "pending" and days > q["ttl_days"]:
            problems.append("%s: pending for %d days, over the %d-day limit - measure it or "
                            "dismiss it on the record" % (a, days, q["ttl_days"]))
    if scan_path:
        scan = json.loads(Path(scan_path).read_text(encoding="utf-8"))
        kept = {r["address"] for r in scan["candidates"] if r["verdict"] == "in_space"}
        missing = kept - seen
        extra = seen - kept
        for a in sorted(missing):
            problems.append("%s: kept as in_space but is not in the queue" % a)
        for a in sorted(extra):
            problems.append("%s: in the queue but no scan row keeps it" % a)
        if (q.get("counts") or {}).get("in_space_objects") != len(kept):
            problems.append("counts.in_space_objects does not match the scan")
    return problems


def _age_days(s):
    """Age against today's date on purpose: a parked entry has to age out and go red."""
    try:
        return (datetime.date.today() - datetime.date.fromisoformat(s)).days
    except ValueError:
        return None


def check(path):
    """Offline: the recorded file must account for every hit and must not fake a clean shelf."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    problems = []
    if d.get("kind") != "candidate_scan":
        problems.append("not a candidate_scan file")
    c = d.get("candidates") or []
    if not c:
        problems.append("no candidates recorded - a scan that found nothing still records that")
    seen = set()
    for r in c:
        name = r.get("name")
        if name in seen:
            problems.append("%s: listed twice" % name)
        seen.add(name)
        if r.get("verdict") not in VERDICTS:
            problems.append("%s: verdict %r is not one of %s" % (name, r.get("verdict"), VERDICTS))
        if r.get("verdict") == "out_of_space" and not (r.get("reason") or "").strip():
            problems.append("%s: dismissed with no reason" % name)
        if r.get("verdict") != "out_of_space" and not (r.get("address") or "").strip():
            problems.append("%s: kept as %s but has no address to look up" % (name, r.get("verdict")))
        if not r.get("found_by"):
            problems.append("%s: no query is credited with finding it" % name)
    counted = d.get("counts") or {}
    for k in ("distinct_hits", "in_space", "out_of_space", "known", "unreviewed"):
        if counted.get(k) is None:
            problems.append("counts.%s missing" % k)
    if counted.get("unreviewed"):
        problems.append("%d hits carry no verdict" % counted["unreviewed"])
    for q in d.get("queries") or []:
        if q.get("readable") is None:
            problems.append("query %r on %s does not say whether it was readable"
                            % (q.get("text"), q.get("registry")))
            continue
        if q["readable"] is False:
            if not (q.get("note") or "").strip():
                problems.append("query %r on %s read nothing and does not say why"
                                % (q.get("text"), q.get("registry")))
            if q.get("hits"):
                problems.append("query %r on %s is marked unreadable yet has %d hits"
                                % (q.get("text"), q.get("registry"), len(q["hits"])))
    if (d.get("query_surface") or {}).get("still_unread") is None:
        problems.append("query_surface.still_unread missing - an unread shelf must be named")
    else:
        if not d["query_surface"]["still_unread"]:
            problems.append("query_surface.still_unread is empty - the search is not total")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--queue-out", default=str(DEFAULT_QUEUE))
    ap.add_argument("--dispositions", default=str(DEFAULT_DISPOSITIONS))
    ap.add_argument("--check", metavar="PATH")
    ap.add_argument("--check-queue", metavar="PATH")
    a = ap.parse_args(argv)
    if a.check or a.check_queue:
        problems = []
        if a.check:
            problems += check(a.check)
        if a.check_queue:
            problems += check_queue(a.check_queue, a.check)
        for p in problems:
            print("PROBLEM: " + p)
        print("candidate scan: %s" % ("FAIL" if problems else "PASS"))
        return 1 if problems else 0
    disp = {}
    dp = Path(a.dispositions)
    if dp.exists():
        disp = json.loads(dp.read_text(encoding="utf-8")).get("by_name", {})
    doc = build(disp)
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    c = doc["counts"]
    print("wrote %s: %d hits (%d in space, %d out, %d known, %d unreviewed)"
          % (a.out, c["distinct_hits"], c["in_space"], c["out_of_space"],
             c["known"], c["unreviewed"]))
    if a.queue_out:
        q = build_queue(doc)
        Path(a.queue_out).write_text(json.dumps(q, ensure_ascii=False, indent=1) + "\n",
                                     encoding="utf-8")
        print("wrote %s: %d objects in space, %d pending"
              % (a.queue_out, q["counts"]["in_space_objects"], q["counts"]["pending"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

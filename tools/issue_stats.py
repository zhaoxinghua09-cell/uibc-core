"""Take a dated snapshot of how issues are answered, and store it in the tree.

Why a snapshot and not a live number: the gate that reads this file runs in CI on a
shallow clone with no reason to hold a token, and every other number on these pages
is a committed artifact. A live API call would make the report change without any
commit - the opposite of what this repository claims about its evidence.

What is measured: for issues (pull requests excluded, because a PR's "first
response" is usually a bot comment), the hours between opening and the first
comment written by someone other than the author. A comment by the author is not
a response.

What is not measured: whether the answer was any good, and whether the issue is
still open because nobody looked or because nobody cares. Those need a human read.

Usage:
    python tools/issue_stats.py --fetch --write [--repo UIBC/uibc-core]
"""
import datetime
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "governance", "econ", "issues.json")

# A snapshot that is not refreshed stops being evidence. The gate reads this and
# reports UNKNOWN past the limit rather than a number from a year ago.
MAX_AGE_DAYS = 180


def _get(url, token):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "User-Agent": "uibc-issue-stats",
    })
    with urllib.request.urlopen(req, timeout=60) as fh:
        return json.load(fh)


def _hours(a, b):
    da = datetime.datetime.strptime(a, "%Y-%m-%dT%H:%M:%SZ")
    db = datetime.datetime.strptime(b, "%Y-%m-%dT%H:%M:%SZ")
    return (db - da).total_seconds() / 3600.0


def fetch(repo, token):
    items, page = [], 1
    while page <= 20:
        batch = _get("https://api.github.com/repos/%s/issues"
                     "?state=all&per_page=100&page=%d" % (repo, page), token)
        if not batch:
            break
        items.extend(batch)
        page += 1

    issues = [i for i in items if "pull_request" not in i]
    prs = len(items) - len(issues)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    responses = []
    for issue in issues:
        if issue.get("comments", 0) == 0:
            continue
        comments = _get("https://api.github.com/repos/%s/issues/%d/comments"
                        "?per_page=100" % (repo, issue["number"]), token)
        author = issue["user"]["login"]
        first = next((c for c in comments if c["user"]["login"] != author), None)
        if first is None:
            continue
        responses.append(_hours(issue["created_at"], first["created_at"]))

    responses.sort()

    def median(values):
        if not values:
            return None
        mid = len(values) // 2
        if len(values) % 2:
            return round(values[mid], 2)
        return round((values[mid - 1] + values[mid]) / 2.0, 2)

    open_issues = [i for i in issues if i["state"] == "open"]
    oldest = max((_hours(i["created_at"], now) / 24.0 for i in open_issues),
                 default=0.0)

    return {
        "as_of": now[:10],
        "measured_at": now,
        "source": "GitHub REST: /repos/%s/issues?state=all (all pages), then "
                  "/issues/<n>/comments" % repo,
        "method": "pull requests excluded; a comment by the author is not a "
                  "response; median over issues that have any response",
        "issues_total": len(issues),
        "issues_open": len(open_issues),
        "issues_closed": len(issues) - len(open_issues),
        "pull_requests": prs,
        "issues_with_a_response": len(responses),
        "first_response_hours_median": median(responses),
        "first_response_hours_max": round(responses[-1], 2) if responses else None,
        "oldest_open_issue_days": round(oldest, 1),
    }


def main(argv):
    if "--fetch" not in argv:
        print(__doc__.strip().splitlines()[0])
        return 0
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        print("no GH_TOKEN in the environment; the snapshot is taken from the API, "
              "not from git history")
        return 2
    repo = "UIBC/uibc-core"
    if "--repo" in argv:
        repo = argv[argv.index("--repo") + 1]
    data = fetch(repo, token)
    text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if "--write" in argv:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("written: %s (as of %s)" % (OUT, data["as_of"]))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
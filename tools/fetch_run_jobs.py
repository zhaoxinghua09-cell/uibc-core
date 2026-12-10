"""Fetch a run's jobs answer as a file, or fail with a reason you can read.

Rounds 78, 79 and 80 each began with the same hand-run incantation: pick the run id in a
browser, open the API URL, save the answer to disk somewhere, upload it, download it into
the VM, and hope nobody mistyped a digit. Three rounds of that is three chances to save the
wrong run under the right name, and nothing in the repository would notice - the sidecar
checks bytes and sha256, but it cannot check that the bytes are the run you meant.

So the action becomes a tool. It knows the two endpoints, it reads a token from the
environment if there is one, it writes the file only after a successful answer, and it
names the failure instead of leaving an empty file behind.

Two endpoints, deliberately separate, because they answer different questions:

  jobs  /repos/<repo>/actions/runs/<id>/jobs   the job table - what `job_verdicts.py` reads
  run   /repos/<repo>/actions/runs/<id>        the run itself, including `conclusion`

The `run` endpoint is the one rounds 79-81 kept wishing for: it is where the colour lives.
It has never been read from this repository's machine, because the anonymous API answers
403 from a shared egress address. The tool prints which token it used, so a later reader
can tell "read by a machine with a token" from "read by nobody".

Exit codes follow the repository's habit: 0 the file is on disk, 3 the answer never came
(with GitHub's own sentence in the message), 2 usage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
DEFAULT_REPO = "UIBC/uibc-core"
ENDPOINTS = ("jobs", "run")
# GitHub answers 403 for a used-up anonymous quota and 401 for a bad token; both are
# "your credential is the problem", and both are worth quoting rather than paraphrasing.
CREDENTIAL_STATUSES = (401, 403)


class FetchError(Exception):
    """The answer never came. Carries what GitHub said, not a guess about it."""

    def __init__(self, status, message):
        super().__init__("%s: %s" % (status, message))
        self.status = status
        self.message = message


def url_for(repo, run_id, endpoint):
    """The URL for one endpoint, so that no round has to retype it."""
    if endpoint not in ENDPOINTS:
        raise ValueError("endpoint must be one of %s, not %r" % (ENDPOINTS, endpoint))
    base = "%s/repos/%s/actions/runs/%s" % (API, repo, run_id)
    return base if endpoint == "run" else base + "/jobs?per_page=40"


def token_from_env(environ=None):
    """GITHUB_TOKEN, then GH_TOKEN, then nothing. An empty string is nothing."""
    environ = os.environ if environ is None else environ
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = environ.get(name)
        if value and value.strip():
            return value.strip()
    return None


def _opener_default(url, headers):
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise FetchError(0, "no route to api.github.com: %s" % exc.reason)


def fetch(url, token=None, opener=None):
    """Return the answer's bytes, or raise `FetchError` with GitHub's own words."""
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": "uibc-core-fetch-run-jobs"}
    if token:
        headers["Authorization"] = "Bearer %s" % token
    status, body = (opener or _opener_default)(url, headers)
    if status != 200:
        text = body.decode("utf-8", "replace") if body else ""
        try:
            message = json.loads(text).get("message", text)
        except ValueError:
            message = text.strip() or "no body"
        if status in CREDENTIAL_STATUSES:
            message += " (this request carried %s)" % (
                "a token" if token else "no token at all")
        raise FetchError(status, message)
    return body


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="fetch_run_jobs.py",
        description="Save one GitHub Actions answer to disk, or say why it did not arrive.")
    parser.add_argument("run_id", help="the numeric run id, e.g. 48442137080")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--endpoint", default="jobs", choices=ENDPOINTS)
    parser.add_argument("--out", help="where to write; default stdout-free ./<id>.json naming")
    parser.add_argument("--json", action="store_true", help="print a machine-readable summary")
    args = parser.parse_args(argv)
    if not str(args.run_id).isdigit():
        print("run id must be numeric, not %r" % args.run_id, file=sys.stderr)
        return 2

    url = url_for(args.repo, args.run_id, args.endpoint)
    token = token_from_env()
    try:
        body = fetch(url, token)
    except FetchError as exc:
        # No file is written on this path, on purpose: an empty file looks like an answer.
        print("FETCH FAILED: %s" % exc, file=sys.stderr)
        if exc.status in CREDENTIAL_STATUSES and not token:
            print("No token was set. GITHUB_TOKEN / GH_TOKEN were both empty; the anonymous "
                  "quota is shared per egress address, so this can be somebody else's 403.",
                  file=sys.stderr)
        return 3

    out = Path(args.out or "%s-%s.json" % (args.endpoint, args.run_id))
    out.write_bytes(body)
    summary = {
        "endpoint": args.endpoint,
        "url": url,
        "file": str(out),
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "token": "none (anonymous)" if not token else "GITHUB_TOKEN/GH_TOKEN",
    }
    print(json.dumps(summary, indent=2, sort_keys=True) if args.json
          else "FETCH OK: %s -> %s (%d B, sha256 %s), read with %s"
          % (args.endpoint, out, len(body), summary["sha256"][:16], summary["token"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

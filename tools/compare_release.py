#!/usr/bin/env python3
"""Compare what a release page serves against what the repository pins.

Measured 2026-12-08: the one conformance archive anyone can download without an account
(`releases/download/uibc-conformance-0.5.4/...zip`, HTTP 200, 359,714 bytes, sha256
`285919ff…`) is not the file the repository pins for 0.5.4 (359,697 bytes, `f0cb9293…`).
Same 461 members, same 456 case files, one member different: `uibc_core.pyz`, 166,309 vs
166,293 bytes. Two public files both called 0.5.4.

This tool does the comparison instead of a paragraph. It needs the network, so it is not in
CI; it is here to be run when a release is made, and to be run by anyone who doubts the page.
"""
from __future__ import annotations

import hashlib
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
BASE = "https://github.com/{owner}/uibc-core/releases/download/uibc-conformance-{v}/uibc-conformance-{v}.zip"
PIN = os.path.join("anchors", "pins", "uibc-conformance-%s.sha256")


def _pin_digest(version):
    path = os.path.join(REPO, PIN % version)
    if not os.path.isfile(path):
        return None
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and len(line.split()) >= 2:
            return line.split()[0]
    return None


def fetch(version, owner="UIBC"):
    url = BASE.format(owner=owner, v=version)
    try:
        with urllib.request.urlopen(url, timeout=60) as fh:
            body = fh.read()
        return url, body, None
    except urllib.error.HTTPError as exc:
        return url, None, "HTTP %d" % exc.code
    except Exception as exc:  # network is a fact to report, not a crash
        return url, None, type(exc).__name__


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__.strip())
        return 0
    rc = 0
    for version in argv:
        pinned = _pin_digest(version)
        url, body, err = fetch(version)
        if err:
            print("%-8s no published asset (%s) - nothing to disagree with" % (version, err))
            continue
        got = hashlib.sha256(body).hexdigest()
        same = got == pinned
        print("%-8s release: %d bytes %s" % (version, len(body), got[:16]))
        print("%-8s pin    : %s %s" % (version, "present" if pinned else "absent",
                                       (pinned or "-")[:16]))
        if pinned is None:
            print("%-8s UNPINNED: a release exists with no pin, so nobody can say what it is"
                  % version)
            rc = 1
        elif same:
            print("%-8s AGREES" % version)
        else:
            print("%-8s DIFFERS: the page and the repository disagree about the bytes of %s"
                  % (version, version))
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Refuse to publish bytes that are not the bytes the repository pins.

Measured 2026-12-08: `releases/download/uibc-conformance-0.5.4/…zip` serves 359,714 bytes
(`285919ff…`); `anchors/pins/uibc-conformance-0.5.4.sha256` holds 359,697 (`f0cb9293…`).
The same 461 members, one member different: `uibc_core.pyz`, 166,309 vs 166,293.

`release-lab-bundle.yml` already compared the page against the file *this run built*. That
check cannot catch this: if CI builds a different `uibc_core.pyz` than the one pinned, the
run agrees with itself and the pin quietly describes something else. Two checks were needed
and only one existed - page versus run, and run versus pin.

This is the second one. It runs before the upload, so a mismatch stops the publish instead of
being discovered a year later.
"""
from __future__ import annotations

import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
PIN = os.path.join("anchors", "pins")


def pin_digest(version, repo=None):
    path = os.path.join(repo or REPO, PIN, "uibc-conformance-%s.sha256" % version)
    if not os.path.isfile(path):
        return None
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and len(line.split()) >= 2:
            return line.split()[0]
    return None


def digest_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--version" not in argv or "--archive" not in argv:
        print("usage: pin_gate.py --version V --archive PATH [--accept-new]")
        return 2
    version = argv[argv.index("--version") + 1]
    archive = argv[argv.index("--archive") + 1]
    if not os.path.isfile(archive):
        print("refused: %s does not exist, so there is nothing to compare" % archive)
        return 2
    pinned = pin_digest(version)
    got = digest_of(archive)
    if pinned is None:
        if "--accept-new" in argv:
            print("UNPINNED: %s has no pin; accepted under --accept-new (the run is the record)"
                  % version)
            return 0
        print("refused: %s carries no pin, so nobody can say what these bytes are" % version)
        return 1
    if pinned == got:
        print("AGREES: %s is the file anchors/pins/ pins (%s)" % (version, got[:16]))
        return 0
    print("DIFFERS: this run built %d bytes %s, the repository pins %s"
          % (os.path.getsize(archive), got[:16], pinned[:16]))
    print("the published page would describe a different file from the pin; not uploading")
    return 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Everything a publish must be able to name, checked in one place.

Two guards had a gap between them. `pin_gate.py` compares the archive to the pin, which is
only meaningful if the pin names a tree; the ten legacy pins do not. So publishing could
pass the byte comparison and still leave a version that nobody can rebuild.

Measured 2026-12-08: `uibc-conformance-0.5.4.sha256` (359,697, `f0cb9293…`) and
`uibc-release-uibc-conformance-0.5.4.json` (359,714, `285919ff…`) sat in one directory for
seven days without being compared. That is what a pin that names no tree buys you.

The workflow calls this, and so can a person. Nothing here needs the network.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def check(version, archive=None, repo=None, accept_new=False):
    """Return (rc, [lines]). rc 0 means the publish may proceed."""
    import pin_gate

    repo = repo or pin_gate.REPO
    pins = os.path.join(repo, "anchors", "pins")
    lines = []
    rc = 0

    pin = os.path.join(pins, "uibc-conformance-%s.sha256" % version)
    side = os.path.join(pins, "uibc-conformance-%s.BUILT-FROM" % version)
    has_pin, has_side = os.path.isfile(pin), os.path.isfile(side)

    if not has_pin:
        if accept_new:
            lines.append("no pin for %s: accepted under --accept-new, the run is the record" % version)
        else:
            lines.append("no pin for %s: a publish with no pin cannot be compared to anything" % version)
            return 1, lines
    else:
        lines.append("pin: anchors/pins/uibc-conformance-%s.sha256" % version)

    if has_pin and not has_side:
        lines.append("no BUILT-FROM for %s: the pin is a digest of nothing, and a version "
                     "published this way joins the ten that cannot be rebuilt" % version)
        rc = 1
    elif has_side:
        text = open(side, encoding="utf-8").read().strip()
        m = re.search(r"[0-9a-f]{40}", text)
        if not m:
            lines.append("BUILT-FROM for %s names no commit: %r" % (version, text[:60]))
            rc = 1
        else:
            lines.append("built from: %s" % m.group(0)[:12])

    if archive:
        pin_gate.REPO = repo  # the guard reads the repository it was pointed at, not this one
        sub = pin_gate.main(["--version", version, "--archive", archive] +
                            (["--accept-new"] if accept_new and not has_pin else []))
        if sub != 0:
            rc = 1
    elif has_pin:
        lines.append("no archive given: the byte comparison was not made here")

    return rc, lines


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--version" not in argv:
        print(__doc__.strip())
        return 2
    version = argv[argv.index("--version") + 1]
    archive = argv[argv.index("--archive") + 1] if "--archive" in argv else None
    rc, lines = check(version, archive, accept_new="--accept-new" in argv)
    for line in lines:
        print(line)
    print("RELEASE PRECONDITIONS: %s" % ("OK" if rc == 0 else "REFUSED"))
    return rc


if __name__ == "__main__":
    sys.exit(main())

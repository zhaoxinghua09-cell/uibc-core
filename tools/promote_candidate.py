#!/usr/bin/env python3
"""The only legal way to turn a candidate into a pin.

Until now two things could each write a pin: a person with a digest in hand
(`anchors/pins/*.sha256`, ten of them, none naming a tree), and
`build_conformance_bundle.py --from-commit` (which writes the pin and the sidecar together).
The candidate file added on 2026-12-08 was a third thing - a claim with no bytes - and nothing
said whether it could become a pin, or under what conditions.

This says: a pin may only be promoted from a candidate that has just been re-derived. Not a
digest typed from memory, not a file copied out of a working directory, but a claim that
`pin_recompute.py --candidates` reproduces right now, on this machine, from the commit the
claim names. `--dry-run` says whether that would work without writing anything, because
writing a pin is a release decision and this tool is not allowed to make it.
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def candidate_path(version, repo):
    return os.path.join(repo, "anchors", "candidates", "uibc-conformance-%s.candidate.json" % version)


def pin_paths(version, repo):
    base = os.path.join(repo, "anchors", "pins", "uibc-conformance-%s" % version)
    return base + ".sha256", base + ".BUILT-FROM"


def promote(version, repo, dry_run=False, verify=None):
    """Return (rc, lines). rc 0 means the version is now pinned, or would be under --dry-run."""
    import build_candidate

    lines = []
    cp = candidate_path(version, repo)
    if not os.path.isfile(cp):
        return 1, ["no candidate for %s: a pin may only come from a claim that was measured" % version]
    doc = json.load(open(cp, encoding="utf-8"))
    if "not a release" not in doc.get("label", ""):
        return 1, ["%s is not labelled as a candidate; refusing to promote it" % cp]

    pin, side = pin_paths(version, repo)
    if os.path.isfile(pin):
        text = open(pin, encoding="utf-8").read()
        if doc["sha256"] in text:
            return 0, ["%s is already pinned with the same digest; nothing to do" % version]
        return 1, ["%s is already pinned with a different digest; that is a repair, not a promotion"
                   % version]

    verify = verify or (lambda c, v: build_candidate.build_at(c, v))
    digest, size, cases = verify(doc["commit"], version)
    if digest != doc["sha256"]:
        return 1, ["the candidate claims %s but this build gives %s: a claim that does not "
                   "reproduce is not a pin" % (doc["sha256"][:16], digest[:16])]
    lines.append("candidate %s re-derived: %d bytes, %d cases, %s" % (version, size, cases, digest[:16]))

    if dry_run:
        lines.append("dry run: %s and %s would be written, naming %s"
                     % (os.path.basename(pin), os.path.basename(side), doc["commit"][:12]))
        return 0, lines

    os.makedirs(os.path.dirname(pin), exist_ok=True)
    with open(pin, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# uibc-conformance %s - promoted from %s\n" % (version, os.path.basename(cp)))
        fh.write("# rebuilt from %s\n\n" % doc["commit"])
        fh.write("%s  conformance/uibc-conformance-%s.zip\n" % (digest, version))
        fh.write("# %d bytes, %d cases\n" % (size, cases))
    with open(side, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("%s\n" % doc["commit"])
    lines.append("wrote %s and %s" % (os.path.basename(pin), os.path.basename(side)))
    return 0, lines


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--version" not in argv:
        print(__doc__.strip())
        return 2
    version = argv[argv.index("--version") + 1]
    rc, lines = promote(version, os.path.abspath(os.path.join(HERE, "..")),
                        dry_run="--dry-run" in argv)
    for line in lines:
        print(line)
    print("PROMOTE: %s" % ("OK" if rc == 0 else "REFUSED"))
    return rc


if __name__ == "__main__":
    sys.exit(main())

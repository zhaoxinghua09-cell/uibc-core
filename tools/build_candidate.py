#!/usr/bin/env python3
"""Build a candidate archive from a commit and record only the claim, not the bytes.

Measured 2026-12-08: ten pins, zero rebuildable (`docs/PIN-REPRO.md`), because every archive
was packed in a working directory and carried forward. The channel that fixes it
(`build_conformance_bundle.py --from-commit`) existed, but it could only be exercised by
publishing a new version - which is a decision, not a test.

This is the piece in between: it builds from a commit, keeps the bytes out of the tree, and
writes one small file that says *this commit rebuilds to this digest, by this command*. A
candidate is deliberately not a pin:

  - no archive is added to `conformance/`
  - no `anchors/pins/*.sha256` is written
  - the file says so itself, in a field a reader can grep

`pin_recompute.py --candidates` re-derives every claim. So the first rebuildable record in
this repository does not require anyone to agree to a release.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
CAND = os.path.join("anchors", "candidates")
PIN = os.path.join("anchors", "pins")
LABEL = "candidate, not a release: no archive is published under this version"


def _git(*args):
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)


def _resolve(commit):
    r = _git("rev-parse", "--verify", "%s^{commit}" % commit)
    if r.returncode != 0:
        raise SystemExit("not a commit in this history: %s" % commit)
    return r.stdout.strip()


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_at(commit, version):
    """Materialise the commit, pack the archive there, return (digest, bytes, cases)."""
    tmp = tempfile.mkdtemp(prefix="uibc-cand-")
    try:
        tar = subprocess.run(["git", "archive", "--format=tar", commit], cwd=REPO, capture_output=True)
        if tar.returncode != 0:
            raise SystemExit("git archive failed: %s" % tar.stderr.decode("utf-8", "replace"))
        ex = subprocess.run(["tar", "-x", "-f", "-", "-C", tmp], input=tar.stdout,
                             capture_output=True)
        if ex.returncode != 0:
            raise SystemExit("tar failed: %s" % ex.stderr.decode("utf-8", "replace"))
        r = subprocess.run([sys.executable, "tools/build_conformance_bundle.py", version],
                           cwd=tmp, capture_output=True, text=True,
                           env=dict(os.environ, SOURCE_DATE_EPOCH="0"))
        if r.returncode != 0:
            raise SystemExit("the build refused (rc=%d):\n%s" % (r.returncode, r.stdout[-400:]))
        arch = os.path.join(tmp, "conformance", "uibc-conformance-%s.zip" % version)
        if not os.path.isfile(arch):
            raise SystemExit("the build wrote no archive")
        cases = 0
        for line in r.stdout.splitlines():
            if line.startswith("cases:"):
                cases = int(line.split(":")[1].split()[0])
        return _sha256(arch), os.path.getsize(arch), cases
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    version = argv[0]
    if "--from-commit" not in argv:
        print("--from-commit <sha> is required: a candidate without a tree is a rumour")
        return 2
    commit = _resolve(argv[argv.index("--from-commit") + 1])
    if os.path.isfile(os.path.join(REPO, PIN, "uibc-conformance-%s.sha256" % version)):
        print("refused: %s is pinned, so it is a release; build it with "
              "build_conformance_bundle.py --from-commit instead" % version)
        return 3
    digest, size, cases = build_at(commit, version)
    os.makedirs(os.path.join(REPO, CAND), exist_ok=True)
    path = os.path.join(REPO, CAND, "uibc-conformance-%s.candidate.json" % version)
    doc = {
        "version": version,
        "label": LABEL,
        "commit": commit,
        "sha256": digest,
        "bytes": size,
        "cases": cases,
        "build": "git archive %s | tar -x -C DIR && (cd DIR && "
                 "SOURCE_DATE_EPOCH=0 python tools/build_conformance_bundle.py %s)" % (commit[:12], version),
        "verify": "python tools/pin_recompute.py --candidates",
    }
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
        if old.get("sha256") != digest and "--replace" not in argv:
            print("refused: %s already claims %s, this build gives %s (pass --replace)"
                  % (path, old.get("sha256")[:16], digest[:16]))
            return 3
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=1)
        fh.write("\n")
    print("candidate %s from %s: %d bytes, %d cases, sha256 %s"
          % (version, commit[:8], size, cases, digest[:16]))
    print("wrote %s (no archive, no pin)" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

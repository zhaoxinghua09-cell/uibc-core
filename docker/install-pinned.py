#!/usr/bin/env python3
"""Install the pinned Node tarball and the pinned shared libraries, stdlib only.

Two kinds of download, one rule: the sha256 of the bytes is checked before anything
is used, and a mismatch stops the build instead of producing an image that is
*almost* the pinned environment.

  --node DIR        unpack the Node tarball named by NODE_TARBALL / NODE_SHA256
                    into DIR, then link node/npm/npx into /usr/local/bin
  --support FILE    for each `<url> <sha256>` line in FILE, fetch the .deb, check
                    the digest, and hand it to dpkg

No apt: `apt-get install libatomic1` would mean an unpinned Debian package, which
is exactly what docker/base-image.pin exists to prevent. dpkg unpacks what already
matched its digest; it does not resolve dependencies, and none are needed - these
are leaf libraries.
"""

import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

LINKS = ("node", "npm", "npx")


def fetch(url, want, label):
    print(f"{label}: fetching {url}")
    with urllib.request.urlopen(url, timeout=300) as r:
        data = r.read()
    got = hashlib.sha256(data).hexdigest()
    print(f"{label}: {len(data)} bytes, sha256 {got}")
    if got != want:
        sys.exit(f"{label}: sha256 mismatch, refusing to use these bytes\n"
                 f"  pinned {want}\n  got    {got}")
    return data


def check_sha(want, label):
    if len(want) != 64 or any(c not in "0123456789abcdef" for c in want):
        sys.exit(f"{label}: not a 64-hex sha256: {want!r}")


def install_node(dest):
    url = os.environ["NODE_TARBALL"]
    data = fetch(url, os.environ["NODE_SHA256"], "node")

    with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as tf:
        members = tf.getmembers()
        tops = {m.name.split("/")[0] for m in members}
        if len(tops) != 1:
            sys.exit(f"node: tarball has {len(tops)} top-level entries, expected one")
        top = tops.pop()
        if not top.startswith("node-v"):
            sys.exit(f"node: unexpected top-level directory {top!r}")
        shutil.rmtree(dest, ignore_errors=True)
        os.makedirs(dest, exist_ok=True)
        # filter="data" is the 3.14 default anyway; naming it keeps the build free of
        # the DeprecationWarning the first run printed, and keeps metadata sane.
        tf.extractall(dest, filter="data")

    root = os.path.join(dest, top)
    for name in LINKS:
        src = os.path.join(root, "bin", name)
        dst = os.path.join("/usr/local/bin", name)
        if os.path.exists(src):
            if os.path.lexists(dst):
                os.unlink(dst)
            os.symlink(src, dst)
    print(f"node: installed {os.path.join(root, 'bin', 'node')}")


def install_support(path):
    lines = [l.strip() for l in open(path, encoding="utf-8") if l.strip()]
    refs = [l for l in lines if not l.startswith("#")]
    if not refs:
        sys.exit(f"{path}: no pinned downloads")
    for line in refs:
        parts = line.split()
        if len(parts) != 2:
            sys.exit(f"{path}: line {line!r} is not `<url> <sha256>`")
        url, sha = parts
        check_sha(sha, url)
        data = fetch(url, sha, url.rsplit("/", 1)[-1])
        fd, tmp = tempfile.mkstemp(suffix=".deb")
        os.close(fd)
        with open(tmp, "wb") as fh:
            fh.write(data)
        p = subprocess.run(["dpkg", "-i", tmp], capture_output=True, text=True)
        os.unlink(tmp)
        if p.returncode != 0:
            sys.exit(f"dpkg -i failed for {url}\n{p.stdout}{p.stderr}")
        print(f"installed {url.rsplit('/', 1)[-1]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--node", metavar="DIR", help="unpack the pinned Node tarball here")
    ap.add_argument("--support", metavar="FILE", help="install the pinned .debs listed here")
    args = ap.parse_args()
    if not args.node and not args.support:
        ap.error("nothing to do")
    if args.node:
        install_node(args.node)
    if args.support:
        install_support(args.support)


if __name__ == "__main__":
    main()

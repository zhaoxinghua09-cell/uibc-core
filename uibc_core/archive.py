"""Leaving without git: one archive a person can open with no tooling, no clone,
and nobody's permission.

Execution order 22 asks whether leaving requires anyone's permission. The answer
used to be "the formats are JSON and the files are in a public repository" - which
is true, and assumes the customer can run git. That assumption is the lock-in.
This module removes it: build a single `.zip` that carries the package, a plain
`README.txt` that says what it is and how to check it, and a `SHA256SUMS` listing
every byte, so the archive can be checked with tools that ship with an operating
system.

Two choices worth stating.

* **Deterministic bytes.** Entries are sorted, timestamps are fixed at 1980-01-01,
  permissions are fixed at 0644, and the same tree produces the same archive. A
  digest that changes between two identical runs is not evidence of anything.
* **The README is plain text, not markdown.** The person opening this archive may
  not have a renderer, and the instructions are five lines long; a `.md` file would
  be a small, silly dependency.

What this does not do: it does not sign the archive. The seal inside the package
already binds the evidence to a key, and `uibc verify` checks it; a signature on
the container would add a second thing to trust without adding a check.
"""

import hashlib
import os
import zipfile

FIXED_TIME = (1980, 1, 1, 0, 0, 0)

README = """UIBC package archive
====================

This file and the directory next to it were produced by:

    uibc archive <package-dir> -o <archive>.zip

It needs no account, no network, no clone and no permission from us.

What is inside
--------------
{root}/             the package: manifest, seal, identity, lifecycle, evidence
SHA256SUMS          the sha256 of every file above, one per line
README.txt          this file

Check it without installing anything
------------------------------------
    sha256sum -c SHA256SUMS          (macOS: shasum -a 256 -c SHA256SUMS)

Then, if you have Python 3.9 or later:

    python -m uibc_core.cli verify {root}

Exit code 0 means PASS, 1 means FAIL, 3 means INCONCLUSIVE. A verdict of
INCONCLUSIVE is not a pass: it means a check could not run, and the report says
which one.

What this archive does not prove
--------------------------------
It does not prove the archive itself was not altered in transit. The seal inside
{root} binds the evidence to a key; check that key against whoever you expect to
hold it. If the numbers in SHA256SUMS disagree with the files, stop.
"""


def _files(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            out.append((rel, full))
    out.sort()
    return out


def _add(zf, name, data):
    info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, data)


def build(package_dir, out_path, root_name=None):
    """Write the archive. Deterministic: same tree, same bytes."""
    root_name = root_name or os.path.basename(os.path.abspath(package_dir))
    files = _files(package_dir)
    if not files:
        raise ValueError("nothing to archive in %s" % package_dir)
    sums, blobs = [], []
    for rel, full in files:
        with open(full, "rb") as fh:
            data = fh.read()
        sums.append("%s  %s/%s" % (hashlib.sha256(data).hexdigest(), root_name, rel))
        blobs.append(("%s/%s" % (root_name, rel), data))
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in blobs:
            _add(zf, name, data)
        _add(zf, "SHA256SUMS", ("\n".join(sums) + "\n").encode("utf-8"))
        _add(zf, "README.txt", README.format(root=root_name).encode("utf-8"))
    with open(out_path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    return {"entries": len(blobs) + 2, "files": len(blobs),
            "bytes": os.path.getsize(out_path), "digest": digest,
            "root": root_name}


def verify(out_path):
    """Every file listed, every digest matching, nothing unlisted."""
    problems = []
    try:
        zf = zipfile.ZipFile(out_path)
    except (OSError, zipfile.BadZipFile) as exc:
        return ["cannot open the archive: %s" % exc]
    with zf:
        names = set(zf.namelist())
        if "README.txt" not in names:
            problems.append("no README.txt: the archive does not say what it is")
        if "SHA256SUMS" not in names:
            problems.append("no SHA256SUMS: nothing to check the files against")
            return problems
        listed = set()
        for line in zf.read("SHA256SUMS").decode("utf-8").splitlines():
            digest, _, rel = line.partition("  ")
            listed.add(rel)
            if rel not in names:
                problems.append("listed but missing: %s" % rel)
                continue
            if hashlib.sha256(zf.read(rel)).hexdigest() != digest:
                problems.append("digest does not match: %s" % rel)
        extra = names - listed - {"SHA256SUMS", "README.txt"}
        for rel in sorted(extra):
            problems.append("present but not listed: %s" % rel)
    return problems


def extract(out_path, dest):
    with zipfile.ZipFile(out_path) as zf:
        zf.extractall(dest)
    return dest
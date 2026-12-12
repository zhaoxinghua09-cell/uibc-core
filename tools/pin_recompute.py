#!/usr/bin/env python3
"""Ask a pinned archive: can anyone rebuild you from the commit that published you?

`build_conformance_bundle.py` is deterministic by construction (fixed timestamps, sorted
entries), and that has been asserted in words since it was written. Measured 2026-12-08:
nobody had ever run it *from the tree the pin describes*. Running it against today's
tree refuses (exit 3, `this build has different bytes`) - correctly, because the kit
sources have moved - and that refusal cannot tell a reader whether the pin is
recomputable or whether the builder drifted.

This tool answers the question the pin cannot: find the commit whose archive blob is
byte-for-byte the pinned one, materialise that tree, rebuild the archive there, and
compare. Two verdicts, and nothing in between:

  RECOMPUTED  the rebuild in that tree hashes to the pin - anyone with the commit can
              reproduce the published bytes
  DIFFERS     it does not; the pin names bytes that the tree it points at cannot produce,
              which means the archive was built from something not in that commit

It also answers the other question - does *today's* tree still rebuild it - because
"a pin proves one file" and "a pin proves a recipe" are different promises.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import re
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
CONF = "conformance"
PINS = os.path.join("anchors", "pins")


def _git(*args, cwd=None):
    return subprocess.run(["git"] + list(args), cwd=cwd or REPO,
                          capture_output=True, text=True)


def _sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def archive_name(version):
    return "%s/uibc-conformance-%s.zip" % (CONF, version)


def pin_file(version):
    return os.path.join(PINS, "uibc-conformance-%s.sha256" % version)


def read_pin(version):
    path = os.path.join(REPO, pin_file(version))
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        for line in fh.read().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            return line.split()[0]
    return None


def commits_touching(version):
    r = _git("rev-list", "--all", "--", archive_name(version))
    if r.returncode != 0:
        raise SystemExit("git rev-list failed: %s" % r.stderr.strip())
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def blob_digest_at(commit, version):
    """sha256 of the archive as that commit holds it, or None when it has none.

    Bytes, not text: the archive is a zip, and the first version of this read it
    through `git show` with text=True and died on a latin-1 byte (0xc4) inside a
    compressed stream. A digest function that decodes is a digest function that
    answers a different question.
    """
    r = subprocess.run(["git", "show", "%s:%s" % (commit, archive_name(version))],
                       cwd=REPO, capture_output=True)
    if r.returncode != 0:
        return None
    return hashlib.sha256(r.stdout).hexdigest()


def find_source_commit(version, pin):
    """The newest commit whose archive blob hashes to the pin."""
    for commit in commits_touching(version):
        if blob_digest_at(commit, version) == pin:
            return commit
    return None


def materialise(commit, dest):
    """One commit's tree on disk, without its .git - the way a reader would get it."""
    tar = subprocess.run(["git", "archive", "--format=tar", commit],
                         cwd=REPO, capture_output=True)
    if tar.returncode != 0:
        raise SystemExit("git archive failed for %s: %s"
                         % (commit, tar.stderr.decode("utf-8", "replace").strip()))
    proc = subprocess.run(["tar", "-x", "-f", "-", "-C", dest], input=tar.stdout,
                          capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("tar failed: %s" % proc.stderr.decode("utf-8", "replace"))


def rebuild_in(tree, version, env_extra=None):
    """Delete the shipped copy, run the builder, and hash what it actually produced.

    The first version of this compared the *existing* file to the pin and printed
    RECOMPUTED while the builder had exited 3 without writing anything - the verdict
    was the archive agreeing with itself. A rebuild means the bytes were made here,
    so the copy that arrived with the tree is removed first and its digest recorded
    separately.
    """
    env = dict(os.environ)
    # The builder is deterministic without this, but a caller that wants the same
    # bytes must not have the clock to blame; it is set anyway so the rebuild cannot
    # accidentally depend on the wall.
    env["SOURCE_DATE_EPOCH"] = "0"
    env.update(env_extra or {})
    out = os.path.join(tree, archive_name(version))
    shipped = _sha256(out) if os.path.isfile(out) else None
    if shipped is not None:
        os.unlink(out)
    proc = subprocess.run([sys.executable, os.path.join("tools", "build_conformance_bundle.py"),
                           version], cwd=tree, capture_output=True, text=True, env=env)
    built = _sha256(out) if os.path.isfile(out) else None
    return {"rc": proc.returncode, "shipped": shipped, "built": built,
            "out": (proc.stdout + proc.stderr).strip()}


def pinned_versions():
    pins = os.path.join(REPO, PINS)
    if not os.path.isdir(pins):
        return []
    out = []
    for name in sorted(os.listdir(pins)):
        m = re.match(r"uibc-conformance-(\d+\.\d+\.\d+)\.sha256$", name)
        if m:
            out.append(m.group(1))
    return out


def sweep(as_json=False):
    """Every pinned conformance archive, one line each - the table on docs/PIN-REPRO.md."""
    rows = []
    for version in pinned_versions():
        pin = read_pin(version)
        commit = find_source_commit(version, pin) if pin else None
        size_pub = os.path.getsize(os.path.join(REPO, archive_name(version))) \
            if os.path.isfile(os.path.join(REPO, archive_name(version))) else None
        if not pin or commit is None:
            rows.append({"version": version, "verdict": "NO SOURCE COMMIT",
                         "published": size_pub, "rebuild": None})
            continue
        tmp = tempfile.mkdtemp(prefix="uibc-all-")
        try:
            materialise(commit, tmp)
            r = rebuild_in(tmp, version)
            # Measured here, before the tree is deleted. Until 2026-12-08 this line read
            # `os.path.getsize(...) if False else None`: a reading that could never be taken,
            # written after the `finally` had already removed the directory. The sweep printed
            # "-" in the rebuild column for ten rows and nobody asked why.
            built_path = os.path.join(tmp, archive_name(version))
            rebuild_bytes = os.path.getsize(built_path) if os.path.isfile(built_path) else None
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        verdict = "RECOMPUTED" if r["built"] == pin else ("NO BYTES" if r["built"] is None else "DIFFERS")
        rows.append({"version": version, "verdict": verdict, "published": size_pub,
                     "rebuild": rebuild_bytes, "rebuild_sha": r["built"]})
    if as_json:
        print(json.dumps({"pins": rows}, indent=1))
        return 0 if all(r["verdict"] == "RECOMPUTED" for r in rows) else 1
    print("%-8s %-18s %-11s %-11s %s" % ("archive", "verdict", "published", "rebuild", "sha256"))
    for r in rows:
        print("%-8s %-18s %-11s %-11s %s" % (r["version"], r["verdict"],
                                             r["published"] if r["published"] is not None else "-",
                                             r["rebuild"] if r["rebuild"] is not None else "-",
                                             (r["rebuild_sha"] or "-")[:16]))
    ok = sum(1 for r in rows if r["verdict"] == "RECOMPUTED")
    print("%d of %d pinned archive(s) rebuild from the commit that publishes them." % (ok, len(rows)))
    return 0 if ok == len(rows) else 1


DEBT_PAGE = os.path.join("docs", "PIN-DEBT.md")


def claimed_in_debt():
    """Versions the debt page owns, i.e. the ones with a written reason for being unrepairable."""
    path = os.path.join(REPO, DEBT_PAGE)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        body = fh.read()
    return sorted(m.group(1) for m in
                  re.finditer(r"^\| (\d+\.\d+\.\d+) \| [^|]+ \| (\S.*) \|$", body, re.M)
                  if len(m.group(2).strip()) >= 40)


def debt(as_json=False):
    """The same 0, split three ways - because "0 of 10" hides whose fault it is.

    rebuildable   the pin's own commit reproduces the bytes
    claimed       unrepairable, with a written reason (`docs/PIN-DEBT.md`)
    unclaimed     unrepairable and nobody has owned it - the number to act on, must be 0

    This does not re-measure (that is `--all`); it reads what is already on record, so it
    costs nothing and can be printed next to the measurement.
    """
    pins = pinned_versions()
    claimed = claimed_in_debt() or []
    sidecars = [v for v in pins
                if os.path.isfile(os.path.join(REPO, PINS, "uibc-conformance-%s.BUILT-FROM" % v))]
    unclaimed = [v for v in pins if v not in claimed and v not in sidecars]
    doc = {"pins": len(pins), "with_built_from": sidecars, "claimed_debt": claimed,
           "unclaimed": unclaimed}
    if as_json:
        print(json.dumps(doc, indent=1))
    else:
        print("%d pin(s): %d carry BUILT-FROM, %d claimed in %s, %d unclaimed"
              % (len(pins), len(sidecars), len(claimed), DEBT_PAGE, len(unclaimed)))
        for v in unclaimed:
            print("  unclaimed  %s" % v)
        print("an unclaimed pin is a debt nobody owns; `tests/test_pin_debt.py` fails on one")
    return 0 if not unclaimed else 1


CAND = os.path.join("anchors", "candidates")


def candidates(as_json=False):
    """Re-derive every claim in `anchors/candidates/`, one commit and one build each.

    A candidate is a claim without bytes: "commit X rebuilds to digest D". Nobody agreed to
    release anything to write one, so this is the first rebuildable record in this repository
    that did not require a publication decision. Verifying it costs a build per candidate.
    """
    import json as _json
    base = os.path.join(REPO, CAND)
    if not os.path.isdir(base):
        print("no candidates: nothing claimed, nothing to verify")
        return 2
    rows = []
    for name in sorted(os.listdir(base)):
        if not name.endswith(".candidate.json"):
            continue
        with open(os.path.join(base, name), encoding="utf-8") as fh:
            doc = _json.load(fh)
        if "not a release" not in doc.get("label", ""):
            rows.append({"file": name, "verdict": "UNLABELLED"})
            continue
        tmp = tempfile.mkdtemp(prefix="uibc-cand-")
        try:
            materialise(doc["commit"], tmp)
            r = rebuild_in(tmp, doc["version"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        verdict = "RECOMPUTED" if r["built"] == doc["sha256"] else (
            "NO BYTES" if r["built"] is None else "DIFFERS")
        rows.append({"file": name, "version": doc["version"], "commit": doc["commit"],
                     "claimed": doc["sha256"], "rebuild": r["built"], "verdict": verdict})
    if as_json:
        print(_json.dumps({"candidates": rows}, indent=1))
    else:
        print("%-10s %-18s %-10s %s" % ("version", "verdict", "claimed", "rebuild"))
        for r in rows:
            print("%-10s %-18s %-10s %s" % (r.get("version", "-"), r["verdict"],
                                            (r.get("claimed") or "-")[:16],
                                            (r.get("rebuild") or "-")[:16]))
        ok = sum(1 for r in rows if r["verdict"] == "RECOMPUTED")
        print("%d of %d candidate(s) rebuild from the commit they name." % (ok, len(rows)))
    return 0 if rows and all(r["verdict"] == "RECOMPUTED" for r in rows) else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    global REPO
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if "--repo" in argv:
        REPO = os.path.abspath(argv[argv.index("--repo") + 1])
        argv = [a for a in argv if a not in ("--repo", os.path.abspath(argv[argv.index("--repo") + 1]))]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    version = argv[0]
    if version == "--all":
        return sweep(as_json)
    if version == "--debt":
        return debt(as_json)
    if version == "--candidates":
        return candidates(as_json)
    pin = read_pin(version)
    if pin is None:
        print("no pin for %s (%s) - nothing to recompute" % (version, pin_file(version)))
        return 2
    commit = find_source_commit(version, pin)
    doc = {"version": version, "pin": pin, "source_commit": commit}
    print("pin %s  %s" % (pin[:16], pin_file(version)))
    if commit is None:
        doc["verdict"] = "NO SOURCE COMMIT"
        print("NO SOURCE COMMIT: no commit in this history holds an archive hashing to the pin.")
        print("  (a pin whose bytes are in no commit was published from outside this repository)")
        if as_json:
            print(json.dumps(doc, indent=1))
        return 1
    print("source commit %s %s" % (commit[:8], _git("log", "-1", "--format=%s", commit).stdout.strip()))
    tmp = tempfile.mkdtemp(prefix="uibc-pin-")
    try:
        materialise(commit, tmp)
        r = rebuild_in(tmp, version)
        doc["rebuild_rc"] = r["rc"]
        doc["shipped_digest"] = r["shipped"]
        doc["rebuild_digest"] = r["built"]
        doc["rebuild_tail"] = r["out"].splitlines()[-1] if r["out"] else ""
        if r["built"] == pin:
            doc["verdict"] = "RECOMPUTED"
        elif r["built"] is None:
            doc["verdict"] = "NO BYTES"
        else:
            doc["verdict"] = "DIFFERS"
        print("rebuild rc=%d  %s" % (r["rc"], doc["rebuild_tail"]))
        if doc["verdict"] == "RECOMPUTED":
            print("RECOMPUTED: rebuilding in this commit produces the pin, byte for byte.")
            print("  anyone holding %s can check that, without trusting us." % commit[:8])
        elif doc["verdict"] == "NO BYTES":
            print("NO BYTES: the builder wrote nothing at this commit (rc=%d)." % r["rc"])
            print("  the pin names bytes this tree cannot produce, and cannot be rebuilt here.")
        else:
            print("DIFFERS: this commit cannot rebuild the bytes it published.")
            print("  pin      %s" % pin)
            print("  rebuild  %s" % r["built"])
        # The second question: does the tree at HEAD still rebuild it?
        today = tempfile.mkdtemp(prefix="uibc-today-")
        try:
            materialise("HEAD", today)
            t = rebuild_in(today, version)
        finally:
            shutil.rmtree(today, ignore_errors=True)
        doc["today_rc"] = t["rc"]
        doc["today_digest"] = t["built"]
        doc["today_same_as_pin"] = t["built"] == pin
        print("HEAD's tree: rc=%s %s" % (t["rc"], (t["out"] or "").splitlines()[-1] if t["out"] else ""))
        if doc["today_same_as_pin"]:
            print("  and HEAD's tree rebuilds it too - the recipe has not drifted.")
        else:
            print("  HEAD's tree does not. Expected once the kit sources move; this is exactly")
            print("  the question a pin cannot answer, and why the commit is part of the claim.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if as_json:
        print(json.dumps(doc, indent=1))
    return 0 if doc.get("verdict") == "RECOMPUTED" else 1


def _in_repo():
    return os.path.isdir(os.path.join(REPO, ".git"))


if __name__ == "__main__":
    sys.exit(main())

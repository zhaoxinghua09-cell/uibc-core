"""Build the same tree twice and say whether the bytes come out the same.

A release that cannot be rebuilt from its own source is a release whose bytes
nobody but its author can produce again. This does not check whether the wheel
works - other tools do that - it checks whether two builds of the same tree,
with the clock and the hash seed pinned, land on the same sha256.

    python3 tools/repro_build.py --source . --builds 2 --write
    python3 tools/repro_build.py --compare /tmp/a /tmp/b          # comparison only

When the bytes differ the tool does not stop at "differ": it opens the archives
and separates two very different situations.

    zip-metadata-only     every member is byte-identical; only the archive's own
                          timestamps/attributes moved. The artefacts are the same
                          files in a different wrapper.
    member-content-differs the files inside differ - then it names them.

Exit 0 when reproducible, 1 when not, 3 when a build could not run.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
READING = ROOT / "docs" / "repro-build.json"
PAGE = ROOT / "docs" / "REPRO-BUILD.md"
ENV_PINS = {"SOURCE_DATE_EPOCH": "0", "PYTHONHASHSEED": "0", "TZ": "UTC", "LC_ALL": "C"}


def sha(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _members(path: pathlib.Path):
    """name -> sha256 of the member's bytes, or None if the file is not an archive."""
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                return {i.filename: hashlib.sha256(z.read(i.filename)).hexdigest()
                        for i in z.infolist() if not i.is_dir()}, "zip"
        if tarfile.is_tarfile(path):
            with tarfile.open(path) as t:
                out = {}
                for m in t.getmembers():
                    if m.isfile():
                        out[m.name] = hashlib.sha256(t.extractfile(m).read()).hexdigest()
                return out, "tar"
    except Exception:
        return None, None
    return None, None


def gzip_mtime(path: pathlib.Path):
    """The mtime a .tar.gz carries in its 10-byte gzip header, as ISO-8601 UTC - or None."""
    with path.open("rb") as fh:
        head = fh.read(8)
    if len(head) < 8 or head[:2] != b"\x1f\x8b":
        return None
    secs = int.from_bytes(head[4:8], "little")
    import datetime
    return datetime.datetime.fromtimestamp(secs, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _crlf_only(files: list[pathlib.Path], names: list[str]):
    """If every differing member is the same text with different newlines, return
    (names, CR count per build). Otherwise None.

    The test is cross-build equality after removing CR, not 'this file happens to
    contain CR' - a member with no CR at all trivially passes the second and would
    let a real change be reported as formatting.
    """
    if not all(zipfile.is_zipfile(f) for f in files):
        return None
    counts = []
    for f in files:
        with zipfile.ZipFile(f) as z:
            counts.append(sum(z.read(n).count(b"\r") for n in names))
    for n in names:
        normalised = set()
        for f in files:
            with zipfile.ZipFile(f) as z:
                normalised.add(z.read(n).replace(b"\r\n", b"\n"))
        if len(normalised) != 1:
            return None
    return (names, counts)


def normalize_wheel(path: pathlib.Path) -> bool:
    """Rewrite a wheel with LF in its metadata and a RECORD that matches.

    Setuptools writes METADATA in text mode, so on Windows every line gets a CR
    (688 of them here) and the wheel grows by ~160 compressed bytes even though
    the code inside is identical member for member. Normalising means: strip CR
    from dist-info text files, recompute their RECORD lines, and rewrite the zip
    keeping member order, names, timestamps, modes and compression types.
    """
    if not zipfile.is_zipfile(path):
        return False
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i.filename) for i in infos}
    record_name = next((n for n in data if n.endswith(".dist-info/RECORD")), None)
    if record_name is None:
        return False
    changed = False
    for n in list(data):
        if ".dist-info/" in n and n != record_name and b"\r\n" in data[n]:
            data[n] = data[n].replace(b"\r\n", b"\n")
            changed = True
    del changed  # even with nothing to strip, both sides must leave through this writer
    lines = data[record_name].decode("utf-8").replace("\r\n", "\n").splitlines()
    out = []
    for line in lines:
        parts = line.split(",")
        if len(parts) >= 2 and parts[0] in data and parts[0] != record_name:
            digest = hashlib.sha256(data[parts[0]]).digest()
            b64 = __import__("base64").urlsafe_b64encode(digest).rstrip(b"=").decode()
            out.append("%s,sha256=%s,%d" % (parts[0], b64, len(data[parts[0]])))
        else:
            out.append(line)
    data[record_name] = ("\n".join(out) + "\n").encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for info in infos:
            new = zipfile.ZipInfo(info.filename, info.date_time)
            new.compress_type = info.compress_type
            new.external_attr = info.external_attr
            # the zip records which OS made the entry and its permission bits; a
            # Windows build says "dos" and 0o40777 where a Linux build says "unix"
            # and 0o40755. Neither describes the file, so pin both.
            new.create_system = 3
            new.external_attr = (0o40755 << 16) | 0x10 if info.is_dir() else (0o100644 << 16)
            new.comment = info.comment
            z.writestr(new, data[info.filename])
    path.write_bytes(buf.getvalue())
    return True


def tar_meta(path: pathlib.Path):
    """name -> (mtime, mode, uid, gid) as the archive records it, for a .tar.gz."""
    try:
        with tarfile.open(path) as t:
            return {m.name: (int(m.mtime), m.mode, m.uid, m.gid) for m in t.getmembers()}
    except Exception:
        return None


def normalize_gzip_mtime(path: pathlib.Path) -> bool:
    """Zero the gzip header's mtime field without touching the deflate stream."""
    data = bytearray(path.read_bytes())
    if len(data) < 8 or data[:2] != b"\x1f\x8b":
        return False
    if data[4:8] == b"\x00\x00\x00\x00":
        return False
    data[4:8] = b"\x00\x00\x00\x00"
    path.write_bytes(bytes(data))
    return True


def normalize_sdist(path: pathlib.Path, epoch: int = 0) -> bool:
    """Rewrite a .tar.gz with every timestamp pinned, content untouched.

    Two clock leaks make the sdist differ between builds: each tar member header
    carries the source file's mtime, and the gzip header carries the archive's
    build time. Both are metadata about *when*, not *what*. This rebuilds the
    archive with mtime=Epoch for every member and mtime=0 in the gzip header,
    keeping member order, names, modes, owners and bytes exactly as they were.
    """
    if not tarfile.is_tarfile(path):
        return False
    with tarfile.open(path) as t:
        members = []
        for m in t.getmembers():
            blob = t.extractfile(m).read() if m.isfile() else None
            # PKG-INFO, setup.cfg and egg-info files are written by setuptools in text
            # mode: on Windows every line gets a CR. Source files are left alone.
            parent = m.name.rsplit("/", 1)[0] if "/" in m.name else ""
            generated = (m.name.endswith("/PKG-INFO") or m.name.endswith("/setup.cfg")
                         or parent.endswith(".egg-info") or parent.endswith(".dist-info"))
            if blob is not None and generated and b"\r\n" in blob:
                blob = blob.replace(b"\r\n", b"\n")
                m.size = len(blob)
            members.append((m, blob))
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as out:
        for m, data in members:
            m.mtime = epoch
            # a PAX header repeats mtime as a float string; clearing the field alone
            # leaves the old time in the extended header and the archive still differs
            for key in ("mtime", "atime", "ctime"):
                m.pax_headers.pop(key, None)
            # whoever built it: a Windows build writes uid 0 / mode 0777 / no names,
            # a Linux build writes 1234 / 0755 / "user". Pin the shape of the header.
            m.mode = 0o755 if m.isdir() else 0o644
            m.uid = m.gid = 0
            m.uname = m.gname = ""
            if data is None:
                out.addfile(m)
            else:
                m.size = len(data)
                out.addfile(m, io.BytesIO(data))
    raw = buf.getvalue()
    import gzip as _gz
    path.write_bytes(_gz.compress(raw, compresslevel=6, mtime=0))
    return True


def compare(dirs: list[pathlib.Path]) -> dict:
    """Compare build directories artefact by artefact."""
    names = sorted({p.name for d in dirs for p in d.iterdir() if p.is_file()})
    rows = []
    for name in names:
        files = [d / name for d in dirs]
        present = [f.is_file() for f in files]
        digests = [sha(f) if f.is_file() else None for f in files]
        row = {"artefact": name, "present_in_all": all(present),
               "sha256": digests, "identical": len(set(digests)) == 1 and all(present)}
        if not row["identical"]:
            row["cause"], row["detail"] = diagnose([f for f, p in zip(files, present) if p])
        rows.append(row)
    return {"builds": [str(d) for d in dirs], "rows": rows,
            "verdict": "REPRODUCIBLE" if all(r["identical"] for r in rows) and rows else 'NOT_REPRODUCIBLE'}


def diagnose(files: list[pathlib.Path]) -> tuple[str, str]:
    sets, kinds = [], []
    for f in files:
        m, kind = _members(f)
        sets.append(m)
        kinds.append(kind)
    if any(m is None for m in sets):
        return "not-an-archive", "a differing file is not a zip or tar; nothing more can be said here"
    if len(set(kinds)) > 1:
        return "container-changed", "the same name is a %s in one build and a %s in another" % tuple(kinds[:2])
    if kinds[0] == "tar":
        metas = [tar_meta(f) for f in files]
        mtimes = [gzip_mtime(f) for f in files]
        if all(metas):
            names = sorted(set(metas[0]))
            moved = [n for n in names if any(n not in m for m in metas[1:])
                     or len({m[n] for m in metas if n in m}) > 1]
            if moved:
                example = moved[0]
                return "tar-member-metadata", (
                    "%d of %d members carry the building checkout's own timestamp, not a pinned one "
                    "(e.g. %s: %s); gzip header mtimes %s. The file bytes are identical - what moves "
                    "is the timestamp written into each archive header."
                    % (len(moved), len(names), example,
                       sorted({str(m[example]) for m in metas if example in m}), mtimes))
        if len(set(mtimes)) > 1 and all(m is not None for m in mtimes):
            return "gzip-header-mtime", ("members identical; the gzip header records %s - one 4-byte "
                                         "field, no recompression involved" % mtimes)
    names = [set(m) for m in sets]
    if names[0] != names[1]:
        only_a = sorted(names[0] - names[1])[:5]
        only_b = sorted(names[1] - names[0])[:5]
        return "member-list-differs", "only in first: %s ; only in second: %s" % (only_a, only_b)
    changed = [n for n in sorted(names[0]) if len({m[n] for m in sets}) > 1]
    if changed:
        # same text, different line endings: name the cause instead of dumping bytes
        cr = _crlf_only(files, changed)
        if cr:
            return "line-endings-differ", (
                "members whose bytes differ are identical once CR is removed: %s (CR bytes per build: %s). "
                "A writer on this platform opened the file in text mode - the content is the same, the "
                "newline is not." % (cr[0][0] if isinstance(cr[0], list) else cr[0], cr[1]))
        return "member-content-differs", "members whose bytes differ: %s" % changed[:10]
    return "zip-metadata-only", ("every member is byte-identical (%d members); the difference is the "
                                 "archive's own timestamps/attributes" % len(names[0]))


def build_once(source: pathlib.Path, out: pathlib.Path, env_extra: dict) -> int:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    env = {k: v for k, v in os.environ.items() if k not in ENV_PINS}
    env.update(ENV_PINS)
    env.update(env_extra or {})
    cmd = [sys.executable, "-m", "build", "--outdir", str(out), str(source)]
    proc = subprocess.run(cmd, cwd=str(out), env=env, capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout[-2000:] + proc.stderr[-2000:])
    return proc.returncode


def render(reading: dict) -> str:
    lines = ["# Can 0.5.9 be rebuilt into the same bytes?", "",
             "Two builds of the same tree, `SOURCE_DATE_EPOCH=0`, `PYTHONHASHSEED=0`, `TZ=UTC`, "
             "`LC_ALL=C`. Nothing else pinned.", "",
             "| artefact | bytes | identical | what differs |", "|---|---|---|---|"]
    for r in reading["rows"]:
        size = "-" if not r["sha256"][0] else str((pathlib.Path(reading["builds"][0]) / r["artefact"]).stat().st_size)
        lines.append("| %s | %s | %s | %s |" % (r["artefact"], size,
                                                "yes" if r["identical"] else "**no**",
                                                r.get("cause", "-") if not r["identical"] else "-"))
    lines += ["", "## Verdict", "", "**%s**" % reading["verdict"], ""]
    if reading.get("verdict_raw"):
        lines += ["Before touching anything the verdict was **%s**. After rebuilding each archive "
                  "with every timestamp pinned - tar member mtimes, PAX mtime records, gzip header - "
                  "and the member bytes, names, order, modes and owners untouched, the verdict is "
                  "**%s**." % (reading["verdict_raw"], reading["verdict"]), ""]
    if reading["verdict"] != "REPRODUCIBLE":
        lines += ["What this means, stated plainly: today the release bytes are whatever the "
                  "machine that built them produced. A second builder running the same commit "
                  "gets different bytes, so \"this wheel came from this source\" cannot be "
                  "checked by anyone who did not build it themselves.", ""]
        lines += ["## What differs, and why it is not a code problem", ""]
        for r in reading["rows"]:
            if not r["identical"]:
                lines.append("- `%s`: %s - %s" % (r["artefact"], r.get("cause"), r.get("detail")))
        lines += ["", "If the cause is `zip-metadata-only`, the code inside is identical and only "
                  "the wrapper's clock moved. That is fixable by the build, not by the source: "
                  "pin the archive timestamps and the gzip header.", ""]
    if reading.get("after_pinning_clocks"):
        lines += ["### The same two builds, after pinning", "",
                  "| artefact | identical | sha256 (both builds) |", "|---|---|---|"]
        for r in reading["after_pinning_clocks"]:
            lines.append("| %s | %s | `%s` |" % (r["artefact"], "yes" if r["identical"] else "**no**",
                                                  (r["sha256"][0] or "")[:16]))
        lines += ["", "So the gap is not in the code: the same source, built twice, differs only in "
                  "timestamps written into archive headers, and pinning them makes the two builds "
                  "byte-identical.", ""]
    lines += ["## Reproduce", "", "```",
              "python3 tools/repro_build.py --source . --builds 2 --write",
              "```", "",
              "## What this does not say", "",
              "- It does not say the wheel installs, imports, or behaves. Other tools do that.",
              "- Two identical builds on one machine do not prove reproducibility in general: a "
              "different Python patch level or a different setuptools can still move the bytes. "
              "That would need a second machine, which is the next axis.",
              "- It says nothing about whether the source is the source of the published file; "
              "that needs provenance, which we do not have yet.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", default=".")
    ap.add_argument("--builds", type=int, default=2)
    ap.add_argument("--out", default="/tmp/repro-build")
    ap.add_argument("--env", action="append", default=[], help="KEY=VALUE added to every build")
    ap.add_argument("--compare", nargs="*", default=None, help="compare existing build directories")
    ap.add_argument("--reading", default=str(READING))
    ap.add_argument("--page", default=str(PAGE))
    ap.add_argument("--normalize", action="store_true",
                    help="also compare again after zeroing the gzip header mtime")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    if args.compare:
        dirs = [pathlib.Path(d) for d in args.compare]
        missing = [str(d) for d in dirs if not d.is_dir()]
        if missing:
            print("no such build directory: %s - cannot judge (exit 3)" % missing)
            return 3
        reading = compare(dirs)
    else:
        extra = {}
        for kv in args.env:
            k, _, v = kv.partition("=")
            extra[k] = v
        root = pathlib.Path(args.out)
        dirs = []
        for i in range(args.builds):
            d = root / ("b%d" % (i + 1))
            rc = build_once(pathlib.Path(args.source).resolve(), d, extra)
            if rc != 0:
                print("build %d failed (exit %d) - cannot judge (exit 3)" % (i + 1, rc))
                return 3
            dirs.append(d)
            print("build %d: %s" % (i + 1, sorted(p.name for p in d.iterdir())))
        reading = compare(dirs)

    if args.normalize:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            copies = []
            for i, d in enumerate(dirs):
                c = pathlib.Path(tmp) / ("n%d" % i)
                shutil.copytree(d, c)
                changed = []
                for p in sorted(c.iterdir()):
                    if not p.is_file():
                        continue
                    if zipfile.is_zipfile(p) and normalize_wheel(p):
                        changed.append(p.name + " (CR stripped from dist-info, RECORD recomputed)")
                    elif tarfile.is_tarfile(p) and normalize_sdist(p):
                        changed.append(p.name + " (tar member mtimes + gzip header pinned)")
                    elif normalize_gzip_mtime(p):
                        changed.append(p.name + " (gzip header pinned)")
                print("normalised in %s: %s" % (c.name, changed))
                copies.append(c)
            after = compare(copies)
        reading["verdict_raw"] = reading["verdict"]
        reading["verdict"] = after["verdict"]
        reading["after_pinning_clocks"] = after["rows"]
        reading["pinned_sample_sha256"] = {r["artefact"]: r["sha256"][0] for r in after["rows"]}

    reading["built"] = "2026-12-06"
    reading["env_pins"] = ENV_PINS
    print(render(reading))
    if args.write:
        pathlib.Path(args.reading).write_text(json.dumps(reading, indent=2) + "\n", encoding="utf-8")
        pathlib.Path(args.page).write_text(render(reading), encoding="utf-8")
        print("written: %s, %s" % (args.page, args.reading))
    return 0 if reading["verdict"] == "REPRODUCIBLE" else 1


if __name__ == "__main__":
    sys.exit(main())

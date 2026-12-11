"""Build the sdist twice and record whether the bytes match (order 18 section 3.4-3.6).

Two builds, two digests, one honest verdict. If they differ, the report says
where: member names, per-member digests, and the gzip header. A difference is
not a failure of the run -- it is the result -- but it must be written down
where a reader can check it.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import platform
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVIDENCE = os.path.join(HERE, "governance", "build-evidence.json")
REPORT = os.path.join(HERE, "docs", "BUILD-REPRO-DIFF.md")
EXCERPT = os.path.join(HERE, "docs", "BUILD-REPRO-LOG.txt")


def _build(outdir: str) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-m", "build", "--sdist", "--no-isolation",
         "--outdir", outdir],
        cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _artifact(directory: str) -> str | None:
    names = [n for n in os.listdir(directory) if n.endswith(".tar.gz")]
    return os.path.join(directory, names[0]) if names else None


def _digest(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _members(path: str) -> dict[str, str]:
    out = {}
    with gzip.open(path, "rb") as gz:
        raw = gz.read()
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            data = tar.extractfile(member).read()
            out[member.name] = hashlib.sha256(data).hexdigest()
    return out


def _header(path: str) -> dict:
    with open(path, "rb") as handle:
        head = handle.read(10)
    return {"mtime": int.from_bytes(head[4:8], "little"),
            "xfl": head[8], "os_byte": head[9]}


def _setuptools_version() -> str:
    try:
        from importlib.metadata import version
        return version("setuptools")
    except Exception:  # pragma: no cover - metadata always present when building
        return "unknown"


def main() -> int:
    first = tempfile.mkdtemp(prefix="uibc-build-a-")
    second = tempfile.mkdtemp(prefix="uibc-build-b-")
    rc_a, log_a = _build(first)
    rc_b, log_b = _build(second)
    artefact_a, artefact_b = _artifact(first), _artifact(second)

    record = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "backend": "setuptools.build_meta",
            "backend_version": _setuptools_version(),
            "source_date_epoch": os.environ.get("SOURCE_DATE_EPOCH", ""),
        },
        "workflow": ".github/workflows/release-integrity.yml",
        "sbom": "sbom.spdx.json",
        # The full log is gitignored (*.log); an outsider who clones the repo can
        # only open the excerpt, so the record points at the file they can reach.
        "log": "docs/BUILD-REPRO-LOG.txt",
        "log_full": "logs/build-repro.log",
    }

    if rc_a != 0 or rc_b != 0 or not artefact_a or not artefact_b:
        record["reproducibility"] = {
            "state": "UNATTEMPTED",
            "cause": "a build failed; see logs/build-repro.log",
        }
        record["artifact_sha256"] = "0" * 64
        _write_record(record)
        _write_log(log_a + log_b)
        print("BUILD REPRO: build failed (rc=%d/%d)" % (rc_a, rc_b))
        return 1

    digest_a, digest_b = _digest(artefact_a), _digest(artefact_b)
    record["artifact_sha256"] = digest_a
    members_a, members_b = _members(artefact_a), _members(artefact_b)
    differing = sorted(name for name in set(members_a) | set(members_b)
                       if members_a.get(name) != members_b.get(name))

    if digest_a == digest_b:
        record["reproducibility"] = {"state": "REPRODUCED",
                                     "digests": [digest_a, digest_b],
                                     "members": len(members_a)}
    else:
        record["reproducibility"] = {
            "state": "DIFFERS",
            "digests": [digest_a, digest_b],
            "report": "docs/BUILD-REPRO-DIFF.md",
            "cause": ("gzip header carries a wall-clock mtime and tar members carry "
                      "build-time mtimes; SOURCE_DATE_EPOCH is not set, so the two "
                      "archives differ byte-for-byte while their contents match"
                      if not differing else
                      "member contents differ, not only timestamps"),
            "differing_members": differing,
        }
        _write_report(digest_a, digest_b, differing, members_a, members_b,
                      _header(artefact_a), _header(artefact_b))
    _write_log(log_a + log_b)
    _write_record(record)
    state = record["reproducibility"]["state"]
    print("BUILD REPRO: %s  a=%s b=%s  differing members=%d"
          % (state, digest_a[:12], digest_b[:12], len(differing)))
    return 0


def _write_log(text: str) -> None:
    path = os.path.join(HERE, "logs")
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, "build-repro.log"), "w",
              encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    _write_log_excerpt(text)


def _write_log_excerpt(text: str) -> None:
    """Write a committed, openable excerpt: the head and the tail of the log.

    *.log is gitignored, so the raw log never leaves this machine. A committed
    excerpt keeps the record checkable against a clone while staying small.
    """
    lines = text.splitlines()
    head, tail = lines[:120], lines[-400:]
    omitted = len(lines) - len(head) - len(tail)
    parts = [
        "# Build-reproducibility log (excerpt)",
        "",
        "Full log: `logs/build-repro.log` (gitignored, exists only on the build machine).",
        "Source: `python tools/build_repro.py`.",
        "",
        "First %d lines:" % len(head),
        "",
        "```",
        *head,
        "```",
        "",
        "… %d line(s) omitted …" % max(omitted, 0),
        "",
        "Last %d lines:" % len(tail),
        "",
        "```",
        *tail,
        "```",
        "",
    ]
    with open(EXCERPT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(parts))


def _write_record(record: dict) -> None:
    record["note"] = ("由 tools/build_repro.py 实跑生成：同一台机器、同一 venv 连建两次。"
                      "跨机器复现需要第二台机器，本轮没有。")
    with open(EVIDENCE, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _write_report(digest_a, digest_b, differing, members_a, members_b,
                  header_a, header_b) -> None:
    lines = [
        "# Why the two builds differ",
        "",
        "Generated by `tools/build_repro.py`. Two sdist builds, same machine, same",
        "virtualenv, one after the other.",
        "",
        "| | build A | build B |",
        "|---|---|---|",
        "| sha256 | `%s` | `%s` |" % (digest_a, digest_b),
        "| gzip mtime | %s | %s |" % (header_a["mtime"], header_b["mtime"]),
        "",
        "## Member contents",
        "",
    ]
    if differing:
        lines += ["%d member(s) differ:" % len(differing), ""]
        for name in differing:
            lines.append("- `%s`: A `%s` B `%s`"
                         % (name, (members_a.get(name) or "-")[:12],
                            (members_b.get(name) or "-")[:12]))
    else:
        lines += ["None. Every member digest is identical; only the gzip header and "
                  "the tar member headers differ.", ""]
    lines += [
        "",
        "## What this means",
        "",
        "The contents are reproducible; the archive is not yet bit-identical. Two",
        "causes, both removable: gzip writes the build time into its header, and tar",
        "writes each member's mtime. Setting `SOURCE_DATE_EPOCH` and building with a",
        "normalising wrapper is the standard fix; until that is in place this record",
        "stays `DIFFERS` and criterion 6 of the order stays `NOT_MET`.",
        "",
        "Cross-machine reproduction is a separate, stronger claim and has not been",
        "attempted.",
    ]
    with open(REPORT, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
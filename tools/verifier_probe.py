"""Re-run the published quick start in a clean export of this tree (order 19).

What this is: ``git archive`` of HEAD into a temp directory, then the published
five-minute check executed there with the same interpreter. What this is *not*:
an independent verification. Same operator, same machine, same interpreter. The
record says ``independence: NOT_INDEPENDENT`` and ``dry_run: true`` for exactly
that reason, and the gate refuses a dry run that calls itself independent.

The point of running it at all is weaker but still real: it proves the quick
start works from files alone -- no build caches, no ``.git``, no editor state.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "governance", "verifier-probe.json")
LOG = os.path.join(HERE, "logs", "verifier-probe.log")


def _archive(dest: str) -> int:
    proc = subprocess.run(["git", "archive", "--format=tar", "HEAD"],
                          cwd=HERE, capture_output=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode("utf-8", "replace"))
        return proc.returncode
    tar_path = os.path.join(dest, "tree.tar")
    with open(tar_path, "wb") as handle:
        handle.write(proc.stdout)
    with tarfile.open(tar_path) as tar:
        try:
            tar.extractall(dest, filter="data")
        except TypeError:  # Python < 3.12 has no filter argument
            tar.extractall(dest)
    os.remove(tar_path)
    return 0


def _digest_tree(root: str) -> tuple:
    digest = hashlib.sha256()
    count = 0
    for base, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            digest.update(rel.encode("utf-8"))
            with open(path, "rb") as handle:
                for chunk in iter(lambda: handle.read(1 << 16), b""):
                    digest.update(chunk)
            count += 1
    return digest.hexdigest(), count


def _write_excerpt(stdout: str, stderr: str) -> None:
    """Committed excerpt: *.log is gitignored, the excerpt is what a clone can open."""
    lines = (stdout or "").splitlines()
    head, tail = lines[:60], lines[-120:]
    omitted = max(len(lines) - len(head) - len(tail), 0)
    body = [
        "# Verifier probe log (excerpt)",
        "",
        "Full log: `logs/verifier-probe.log` (gitignored, exists only on the machine that ran it).",
        "Command: `python tools/verifier_probe.py`.",
        "",
        "```",
        *head,
        "```",
        "",
        "… %d line(s) omitted …" % omitted,
        "",
        "```",
        *tail,
        "```",
    ]
    if stderr.strip():
        body += ["", "## stderr", "", "```", stderr.strip()[-2000:], "```"]
    body.append("")
    path = os.path.join(HERE, "docs", "VERIFIER-PROBE-LOG.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(body))


def main() -> int:
    work = tempfile.mkdtemp(prefix="uibc-probe-")
    try:
        rc = _archive(work)
        if rc != 0:
            print("PROBE FAIL: git archive failed")
            return 1
        tree_sha, files = _digest_tree(work)
        script = os.path.join(work, "tools", "five_minute_check.py")
        if not os.path.exists(script):
            print("PROBE FAIL: tools/five_minute_check.py not in the export")
            return 1
        proc = subprocess.run([sys.executable, os.path.join("tools", "five_minute_check.py")],
                              cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(proc.stdout or "")
            handle.write("\n--- stderr ---\n")
            handle.write(proc.stderr or "")
        _write_excerpt(proc.stdout or "", proc.stderr or "")
        out = {
            "id": "PROBE-001",
            "what": "git archive of HEAD, then tools/five_minute_check.py in the export",
            "commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE,
                                     capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip(),
            "export_sha256": tree_sha,
            "export_files": files,
            "returncode": proc.returncode,
            "stdout_tail": (proc.stdout or "").strip().splitlines()[-6:],
            # logs/*.log is gitignored, so the record points at the committed
            # excerpt an outsider can actually open.
            "log": "docs/VERIFIER-PROBE-LOG.txt",
            "log_full": "logs/verifier-probe.log",
            "operator": "audit-20261208 (same operator as the authors)",
            "independence": "NOT_INDEPENDENT",
            "dry_run": True,
            "note": ("同操作者、同机器、同解释器的干跑。它证明「只靠文件就能跑通快速开始」，"
                     "不证明任何外部组织跑过。"),
        }
        with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(out, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print("PROBE %s: rc=%d files=%d export=%s"
              % ("OK" if proc.returncode == 0 else "FAIL", proc.returncode, files,
                 tree_sha[:12]))
        return 0 if proc.returncode == 0 else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
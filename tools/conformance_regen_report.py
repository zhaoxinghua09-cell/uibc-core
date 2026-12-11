"""Say, with numbers, how far the committed conformance cases are from what the generator writes.

CI runs `export_conformance.py` (round 64 measured it: the only one of the seventeen
commands that writes) and nothing compares its output to what is committed. So the step
can rewrite the fixtures on a runner and still be green.

This tool makes the gap a report instead of a red CI step, on purpose: regenerating is
not one command. The shipped archive and its digests are built from the tree, so a
tree-only regeneration leaves the package inconsistent - measured today, the four
package tests that pass on a clean tree (`test_archive_matches_manifest_digests`,
`test_manifest_matches_tree`) break once the tree is regenerated.

Two measurements shaped the method:

* a copy without `.git` measures a smaller generator: it wrote 8 files instead of 170,
  because it walks what git tracks. The copy keeps `.git`, and the changed set is read
  with `git status` inside that copy - the same view CI has.
* two runs in two copies are byte-identical, so the generator is deterministic; the gap
  is staleness, not noise.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = "tools/export_conformance.py"
IGNORE = ("__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache")
BUILD_INDEX_OUTPUTS = ("docs/EVIDENCE-INDEX.md",)


def _ruler_sha():
    """Hash of this file, so a reading can say which paper it was measured on.

    Round 61 bound a reading to the snapshot that produced it and round 63 froze the
    axis patterns; this is the same problem one level down. A number from a previous
    version of this tool is not comparable to a number from this one, and without the
    hash nobody can tell which is which.
    """
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _copy(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*IGNORE))


def _changed(repo):
    cp = subprocess.run(["git", "status", "--porcelain", "-uno"], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return sorted({line[3:].strip() for line in cp.stdout.splitlines() if line.strip()})


def _only_newlines(a, b):
    """True when the two files differ only in CRLF vs LF - a platform artefact, not staleness.

    Measured 2026-12-2: the committed fixtures carry CRLF (they were cut on Windows),
    while Python's text mode on Linux writes LF. So the same generator rewrites 170
    files on a Linux runner and 6 on a Windows one. Without this split, the two numbers
    look like a contradiction instead of one artefact plus six real differences.
    """
    try:
        return b"\r\n" in a.read_bytes() and a.read_bytes().replace(b"\r\n", b"\n") == b.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        return False


def _run(repo):
    subprocess.run([sys.executable, GENERATOR], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")


def _fields(before, after):
    try:
        a = json.loads(Path(before).read_text(encoding="utf-8"))
        b = json.loads(Path(after).read_text(encoding="utf-8"))
    except (ValueError, OSError, UnicodeDecodeError):
        return None
    if not isinstance(a, dict) or not isinstance(b, dict):
        return None
    return sorted(k for k in set(a) | set(b)
                  if a.get(k) != b.get(k) and not isinstance(a.get(k), (dict, list)))


def measure(repo, twice=False):
    tmp = Path(tempfile.mkdtemp(prefix="regen-"))
    try:
        one = tmp / "one"
        _copy(repo, one)
        # The copy carries whatever was dirty in the working tree, and git status inside
        # it reports that as a modification - my own uncommitted edit looked like
        # generator drift until this baseline was taken before the run.
        baseline = set(_changed(one))
        _run(one)
        # docs/EVIDENCE-INDEX.md is build_evidence_index.py's output - it moves when the
        # test count moves, and `build_evidence_index.py --check` already owns that.
        changed = [rel for rel in _changed(one)
                   if rel not in baseline and rel not in BUILD_INDEX_OUTPUTS]
        newline_only = [rel for rel in changed if _only_newlines(repo / rel, one / rel)]
        fields = {}
        for rel in changed:
            keys = _fields(repo / rel, one / rel)
            if keys is None:
                fields.setdefault("(non-json)", []).append(rel)
            else:
                for k in keys:
                    fields.setdefault(k, []).append(rel)
        deterministic = None
        if twice:
            two = tmp / "two"
            _copy(repo, two)
            baseline2 = set(_changed(two))
            _run(two)
            two_changed = [rel for rel in _changed(two)
                           if rel not in baseline2 and rel not in BUILD_INDEX_OUTPUTS]
            deterministic = two_changed == changed and all(
                (one / rel).read_bytes() == (two / rel).read_bytes()
                for rel in changed if (two / rel).is_file()
            )
        return {
            "generator": GENERATOR,
            "ruler": {"tool": "tools/conformance_regen_report.py", "sha256": _ruler_sha()},
            "platform": sys.platform,
            "repo_head": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo,
                                        capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip(),
            "changed_files": len(changed),
            "newline_only_files": len(newline_only),
            "content_files": len(changed) - len(newline_only),
            "newline_only_paths": newline_only,
            "changed_paths": changed,
            "changed_fields": {k: {"count": len(v), "example": v[0]} for k, v in sorted(fields.items())},
            "deterministic_two_runs": deterministic,
            "limit": "tree-only regeneration; the shipped archive and its digests are built "
                     "separately, so this report cannot say whether a re-cut would pass",
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=str(ROOT))
    ap.add_argument("--out", default=str(ROOT / "docs" / "conformance-regen-report.json"))
    ap.add_argument("--twice", action="store_true", help="run the generator in a second copy and compare")
    a = ap.parse_args()

    report = measure(Path(a.repo), twice=a.twice)
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"generator: {report['generator']}")
    print(f"head:      {report['repo_head']}")
    print(f"changed:   {report['changed_files']} file(s) differ from what is committed")
    for k, v in report["changed_fields"].items():
        print(f"  field {k}: {v['count']} file(s), e.g. {v['example']}")
    if report["deterministic_two_runs"] is not None:
        print(f"two runs:  {'identical' if report['deterministic_two_runs'] else 'DIFFER'}")


if __name__ == "__main__":
    main()

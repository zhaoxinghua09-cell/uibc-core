"""Run the suite the way the sdist job runs it, before pushing instead of after.

The `sdist-self-check` job builds an sdist, unpacks it outside the repository and runs
the tests there. That environment differs from this one in three ways that have each
cost a red CI run: no `.git`, only the files `MANIFEST.in` ships, and whatever a wheel
install brings. Round 66 paid for all three within one day - a test asserting
`platform == sys.platform` (red on Linux), a measurement reading 0 without `.git`, and
`KeyError: 'darwin'` on macOS.

So this is round 64's idea one level up: 64 ran CI's *commands* here; this runs CI's
*environment* here. It is not a CI gate - it is the thing to run before pushing, which
is where the cost was being paid.

Usage:
    python tools/prepush_sdist_sim.py            # build, unpack, run, write the report
    python tools/prepush_sdist_sim.py --keep     # leave the unpacked tree for inspection
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "prepush-sdist-report.json"
SUMMARY = re.compile(r"(\d+) (passed|failed|error|skipped)")


def build_sdist(src, outdir):
    """--no-isolation: use the setuptools already installed, so this needs no network.

    Builds from a copy, not from the working tree: `python -m build` rewrites
    uibc_core.egg-info/ in place. That directory *was* tracked until 2026-12-07, and the
    first run of this tool committed 276 lines of SOURCES.txt alongside its real payload.
    It is now untracked and ignored; the copy is kept anyway, because a build artefact
    must not be able to enter a commit through the tool that inspects it.
    """
    cp = subprocess.run([sys.executable, "-m", "build", "--sdist", "--no-isolation", "--outdir", str(outdir)],
                        cwd=src, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tarballs = sorted(outdir.glob("*.tar.gz"))
    if cp.returncode != 0 or not tarballs:
        raise SystemExit(f"sdist build failed (rc={cp.returncode}):\n{cp.stdout[-2000:]}\n{cp.stderr[-2000:]}")
    return tarballs[-1]


def unpack(tarball, dest):
    # bsdtar on Windows mangles UTF-8 names; tarfile with encoding='utf-8' does not.
    with tarfile.open(tarball, encoding="utf-8") as t:
        t.extractall(dest)
    roots = [p for p in dest.iterdir() if p.is_dir()]
    return roots[0] if len(roots) == 1 else dest


def counts(text):
    """Last pytest summary line wins: earlier lines come from nested runs."""
    found = {}
    for line in text.splitlines():
        if "passed" in line or "failed" in line or "error" in line:
            for n, kind in SUMMARY.findall(line):
                found[kind] = int(n)
    return found


def skip_reasons(text):
    """`-rs` prints 'SKIPPED [n] path:line: reason' - the reasons are the interesting part.

    A skip is honest when it names what is missing. It is a lie when it hides a broken
    test, so this report keeps every reason rather than a skip count.
    """
    reasons = {}
    for line in text.splitlines():
        if line.strip().startswith("SKIPPED"):
            m = re.search(r"SKIPPED \[(\d+)\] .*?: (.+)$", line.strip())
            if m:
                reasons[m.group(2).strip()] = int(m.group(1))
    return reasons


def measure(repo):
    tmp = Path(tempfile.mkdtemp(prefix="sdist-sim-"))
    started = time.time()
    src = tmp / "src"
    shutil.copytree(repo, src, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache", "*.egg-info", "dist", "build"))
    tarball = build_sdist(src, tmp)
    tree = unpack(tarball, tmp / "unpacked")
    has_git = (tree / ".git").exists()
    cp = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", "--no-header", "tests"],
                        cwd=tree, capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = cp.stdout + cp.stderr
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo,
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
    result = {
        "repo_head": head,
        "sdist": tarball.name,
        "sdist_bytes": tarball.stat().st_size,
        "files_in_sdist": sum(1 for p in tree.rglob("*") if p.is_file()),
        "has_git_in_sdist": has_git,
        "pytest_rc": cp.returncode,
        "counts": counts(text),
        "skip_reasons": skip_reasons(text),
        "duration_s": round(time.time() - started, 1),
        "verdict": "PASS" if cp.returncode == 0 else "FAIL",
        "log_tail": text.strip().splitlines()[-12:],
        "limit": "this reproduces the sdist job's layout on this machine; it does not "
                 "reproduce the runner's OS, so platform-specific failures still surface only in CI",
    }
    shutil.rmtree(tmp, ignore_errors=True) if not getattr(measure, "keep", False) else None
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=str(ROOT))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--keep", action="store_true", help="keep the unpacked tree")
    a = ap.parse_args()
    measure.keep = a.keep

    r = measure(Path(a.repo).resolve())
    Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"sdist:   {r['sdist']} ({r['sdist_bytes']} bytes, {r['files_in_sdist']} files, .git={r['has_git_in_sdist']})")
    print(f"counts:  {r['counts']}")
    print(f"skip:    {len(r['skip_reasons'])} distinct reason(s)")
    for reason, n in sorted(r["skip_reasons"].items(), key=lambda kv: -kv[1])[:6]:
        print(f"  {n:>4}  {reason}")
    print(f"verdict: {r['verdict']} (rc={r['pytest_rc']}, {r['duration_s']}s)")
    return 0 if r["verdict"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())

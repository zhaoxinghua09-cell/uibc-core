"""The CI gate: does this tree build to bytes a second builder would get?

Round 16 made canonicalisation a step. A step that only exists in a tool nobody
runs is still a promise. This runs it in CI, on every push and every pull
request, and it does not compare against a number typed into a file unless you
ask it to: the check is that **two builds of the same tree land on the same
canonical bytes**, which no unrelated commit can invalidate.

    python3 tools/repro_gate.py                    # two builds, compare, judge
    python3 tools/repro_gate.py --record           # also pin the hashes for this commit
    python3 tools/repro_gate.py --expect docs/release-sha256.json

Exit 0 reproducible, 1 not, 3 cannot judge (no build tool, no git, nothing built).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import canonicalise as can  # noqa: E402
import repro_build as rb  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs" / "release-sha256.json"


def pristine_tree(source: pathlib.Path, dest: pathlib.Path, rev: str = "HEAD") -> str:
    """A copy of HEAD with nothing else in it. Returns what it used, for the log."""
    git = shutil.which("git")
    if git:
        try:
            head = subprocess.run([git, "-C", str(source), "rev-parse", rev],
                                  capture_output=True, text=True, timeout=60)
            if head.returncode == 0:
                archive = subprocess.run([git, "-C", str(source), "archive", rev],
                                         capture_output=True, timeout=300)
                if archive.returncode == 0:
                    dest.mkdir(parents=True, exist_ok=True)
                    subprocess.run(["tar", "-x", "-f", "-", "-C", str(dest)], input=archive.stdout,
                                   timeout=300, check=True)
                    return "git archive %s %s" % (rev, head.stdout.strip()[:8])
        except Exception as exc:  # noqa: BLE001 - fall through to the copy, and say so
            print("git archive failed (%s); copying the working tree instead" % exc)
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns(
        ".git", "build", "dist", "*.egg-info", "__pycache__", ".ci-wheels"))
    return "working tree copy (no git archive available)"


def run(source: pathlib.Path, builds: int = 2, rev: str = "HEAD") -> dict:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="repro-gate-"))
    try:
        tree = tmp / "tree"
        how = pristine_tree(source, tree, rev)
        dirs = []
        for i in range(builds):
            out = tmp / ("b%d" % (i + 1))
            rc = rb.build_once(tree, out, {})
            if rc != 0:
                return {"verdict": "CANNOT_JUDGE", "why": "build %d exited %d" % (i + 1, rc),
                        "source": how}
            can.canonicalise(out, write=True)
            dirs.append(out)
        reading = rb.compare(dirs)
        hashes = {r["artefact"]: r["sha256"][0] for r in reading["rows"] if r["identical"]}
        return {"verdict": "REPRODUCIBLE" if reading["verdict"] == "REPRODUCIBLE" else "NOT_REPRODUCIBLE",
                "source": how, "builds": builds, "artefacts": reading["rows"],
                "sha256": hashes, "env_pins": rb.ENV_PINS}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def self_test(builds_dir: pathlib.Path) -> int:
    """Break one byte in one built artefact and confirm the comparison notices.

    A gate nobody has seen fail is decoration: this proves the comparison is
    wired to the bytes, not to a boolean someone set to True.
    """
    names = sorted(p.name for p in builds_dir.iterdir())
    if not names:
        print("::warning::nothing was built, so the self-test cannot run")
        return 3
    # Two copies, then break one: comparing a directory with itself would pass
    # whatever we did to it, which is exactly the mistake the first version made.
    keep = builds_dir.parent / (builds_dir.name + "-untouched")
    shutil.copytree(builds_dir, keep)
    target = builds_dir / names[0]
    data = bytearray(target.read_bytes())
    data[len(data) // 2] ^= 0xFF
    target.write_bytes(bytes(data))
    reading = rb.compare([keep, builds_dir])
    if reading["verdict"] == "REPRODUCIBLE":
        print("::error::the self-test broke a byte and the comparison still said reproducible")
        return 1
    print("self-test: one flipped byte made %s differ, as it should" % names[0])
    return 0


def check_expect(result: dict, path: pathlib.Path) -> int:
    """Compare a build's hashes with a pinned file. 0 matches, 1 drifts, 0 if absent."""
    if not path.is_file():
        print("::warning::no pinned file at %s; nothing to compare against" % path)
        return 0
    want = json.loads(path.read_text())["sha256"]
    bad = [n for n, h in want.items() if result["sha256"].get(n) != h]
    for n in bad:
        print("::error::%s is %s here, pinned as %s" % (n, result["sha256"].get(n), want[n]))
    if bad:
        return 1
    print("pinned hashes match: %d artefact(s)" % len(want))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", default=str(ROOT))
    ap.add_argument("--builds", type=int, default=2)
    ap.add_argument("--rev", default="HEAD",
                    help="which commit to build (use a tag or sha to check a release later)")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--expect", default=None)
    ap.add_argument("--self-test", action="store_true",
                    help="build once more, flip a byte, and confirm the comparison fails")
    args = ap.parse_args(argv)

    if args.self_test:
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="repro-selftest-"))
        try:
            tree = tmp / "tree"
            pristine_tree(pathlib.Path(args.source), tree, args.rev)
            out = tmp / "one"
            if rb.build_once(tree, out, {}) != 0:
                print("::warning::build failed, self-test cannot run")
                return 3
            can.canonicalise(out, write=True)
            before = rb.sha(sorted(out.iterdir())[0])
            rc = self_test(out)
            print("self-test input sha256 was %s" % before[:16])
            return rc
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    result = run(pathlib.Path(args.source), args.builds, args.rev)
    print(json.dumps(result, indent=2))
    if result["verdict"] == "CANNOT_JUDGE":
        print("::warning::could not build twice here: %s" % result["why"])
        return 3
    if result["verdict"] != "REPRODUCIBLE":
        for row in result["artefacts"]:
            if not row["identical"]:
                print("::error::%s differs between two builds: %s" % (row["artefact"], row.get("cause")))
        return 1

    if args.record:
        version = ""
        pyproject = pathlib.Path(args.source) / "pyproject.toml"
        if pyproject.is_file():
            import re
            m = re.search(r'^version\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.M)
            version = m.group(1) if m else ""
        RECORD.write_text(json.dumps({"schema": "uibc-release-sha256/1",
                                      "version": version,
                                      "source": result["source"],
                                      "env_pins": result["env_pins"],
                                      "sha256": result["sha256"]}, indent=2) + "\n", encoding="utf-8")
        print("recorded: %s" % RECORD.relative_to(ROOT))

    if args.expect:
        return check_expect(result, pathlib.Path(args.expect))
    return 0


if __name__ == "__main__":
    sys.exit(main())

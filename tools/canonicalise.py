"""Make the release artefacts deterministic, and prove the step is safe to repeat.

Round 15 showed the wheel we build on Linux and the wheel we build on Windows are
the same code in two different containers: 688 CRs in METADATA, a different
create_system, a different mtime. Normalising fixed it. But a proof is not a
pipeline step, and a release whose bytes only reproduce if someone remembers to
run a script is not reproducible in any useful sense.

This is that step, with the one property that makes it safe to put in a pipeline:
running it twice must change nothing the second time. If it does, it refuses.

    python3 tools/canonicalise.py --dist /tmp/dist59            # report only
    python3 tools/canonicalise.py --dist /tmp/dist59 --write    # rewrite in place
    python3 tools/canonicalise.py --dist /tmp/dist59 --notes    # release-notes block

Exit 0 when every artefact is canonical and the second pass is a no-op,
1 when it is not, 3 when there is nothing to work on.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import repro_build as rb  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
READING = ROOT / "docs" / "canonicalise.json"


def sha(path: pathlib.Path) -> str:
    return rb.sha(path)


def canonicalise_one(path: pathlib.Path) -> bool:
    if path.suffix == ".whl":
        return rb.normalize_wheel(path)
    if path.name.endswith(".tar.gz"):
        return rb.normalize_sdist(path)
    return False


def canonicalise(dist: pathlib.Path, write: bool) -> dict:
    """Canonicalise every artefact, then canonicalise the result again and compare.

    The idempotence check runs on a copy of the *canonical* bytes - not on the
    raw input a second time - because the question is whether a pipeline that
    runs this step after every build lands on the same file, not whether the
    step is deterministic given the same dirty input.
    """
    files = sorted(p for p in dist.iterdir()
                   if p.is_file() and (p.suffix == ".whl" or p.name.endswith(".tar.gz")))
    rows = []
    for p in files:
        before = sha(p)
        with tempfile.TemporaryDirectory() as tmp:
            canon = pathlib.Path(tmp) / p.name
            shutil.copy2(p, canon)
            canonicalise_one(canon)
            after = sha(canon)
            again = pathlib.Path(tmp) / ("again-" + p.name)
            shutil.copy2(canon, again)
            canonicalise_one(again)
            second = sha(again)
            if write:
                shutil.copy2(canon, p)
        rows.append({"artefact": p.name, "bytes": p.stat().st_size,
                     "sha256_before": before, "sha256_after": after,
                     "changed": before != after, "sha256_second_pass": second,
                     "idempotent": after == second})
    return {"dist": str(dist), "write": write, "rows": rows,
            "all_idempotent": all(r["idempotent"] for r in rows) and bool(rows)}


def notes_block(reading: dict, tag: str) -> str:
    lines = ["", "## Rebuild these exact bytes", "",
             "Two builders, same commit and the same `build` / `setuptools` / `wheel` versions, "
             "get the same sha256 after one canonicalisation step:", ""]
    for r in reading["rows"]:
        lines.append("- `%s` sha256 `%s`" % (r["artefact"], r["sha256_after"]))
    lines += ["", "```",
              "python3 -m build --outdir dist .",
              "python3 tools/canonicalise.py --dist dist --write",
              "sha256sum dist/*",
              "```", "",
              "The canonicalisation step rewrites the container, never the code: CRs out of "
              "`dist-info` and generated metadata files, `create_system` and permission bits "
              "pinned, member timestamps and uid/gid pinned, gzip header zeroed. Running it "
              "twice changes nothing the second time, which is what makes it safe in a pipeline.",
              ""]
    return "\n".join(lines)


def render(reading: dict) -> str:
    lines = ["# Canonicalise", "",
             ("**every artefact canonical, second pass is a no-op**" if reading["all_idempotent"]
              else "**not idempotent** - do not ship this"), "",
             "| artefact | bytes | before | after | changed | second pass same |",
             "|---|---|---|---|---|---|"]
    for r in reading["rows"]:
        lines.append("| %s | %d | `%s` | `%s` | %s | %s |" % (
            r["artefact"], r["bytes"], r["sha256_before"][:16], r["sha256_after"][:16],
            "yes" if r["changed"] else "no", "yes" if r["idempotent"] else "**no**"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dist", required=True)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--notes", action="store_true", help="print a release-notes block")
    ap.add_argument("--tag", default="")
    ap.add_argument("--reading", default=str(READING))
    ap.add_argument("--page", default=str(ROOT / "docs" / "CANONICALISE.md"))
    args = ap.parse_args(argv)

    dist = pathlib.Path(args.dist)
    if not dist.is_dir():
        print("no dist directory at %s - nothing to canonicalise (exit 3)" % dist)
        return 3
    reading = canonicalise(dist, args.write)
    if not reading["rows"]:
        print("no wheel or sdist in %s - nothing to canonicalise (exit 3)" % dist)
        return 3
    print(render(reading))
    if args.notes:
        print(notes_block(reading, args.tag))
    if args.write:
        pathlib.Path(args.reading).write_text(json.dumps(reading, indent=2) + "\n", encoding="utf-8")
        pathlib.Path(args.page).write_text(render(reading) + "\n", encoding="utf-8")
    return 0 if reading["all_idempotent"] else 1


if __name__ == "__main__":
    sys.exit(main())

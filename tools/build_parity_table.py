"""Freeze this repository's own answers over the committed corpus into a table."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.parity_table import MANIFEST, digest_of  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", default=str(ROOT / "docs" / "PARITY-TABLE.json"))
    args = ap.parse_args(argv)
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "run_conformance.py"), "--json"],
                         cwd=str(ROOT), capture_output=True, check=True)
    doc = json.loads(out.stdout.decode("utf-8"))
    rows = [{"id": r["id"], "verdict": r["verdict"],
             "reported": sorted(r.get("reported", []) or [])} for r in doc["rows"]]
    cases = [(r["id"], r["verdict"], tuple(r["reported"])) for r in rows]

    class _C:
        __slots__ = ("id", "verdict", "reported")

        def __init__(self, i, v, rr):
            self.id, self.verdict, self.reported = i, v, rr

    digest = digest_of([_C(*c) for c in cases])
    manifest_sha = hashlib.sha256((ROOT / MANIFEST).read_bytes()).hexdigest()
    table = {
        "about": ("Answers produced by this repository's own runner over the committed corpus. "
                  "A parity target, not a truth claim: if our runner is wrong, this table is "
                  "wrong the same way. Divergence is reported per case with both reason sets."),
        "produced_by": "tools/run_conformance.py --json (python %s)" % sys.version.split()[0],
        "corpus": {"manifest": MANIFEST, "manifest_sha256": manifest_sha},
        "totals": {"cases": doc["cases"], "passed": doc["passed"], "refused": doc["refused"]},
        "digest": digest,
        "cases": rows,
    }
    pathlib.Path(args.write).write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    print("wrote %s: %d cases, digest %s, corpus %s" % (args.write, len(rows), digest[:12], manifest_sha[:12]))


if __name__ == "__main__":
    raise SystemExit(main())

"""Score the two useorgx repositories with the same tool the other fifteen went through.

Round 68 found useorgx while searching the unresolved rows and explicitly did not score
it. This is that score, run outside the registry pipeline on purpose: adding a row to
docs/repro-axis-snapshot.json means a full re-measure of every object at one head, and
that is a separate decision. What this file does instead is produce the same per-row
shape from tools/repro_axis.measure - the identical function, the identical four
filename patterns - and record the ruler, so the reading is comparable rather than
decorative.

It writes docs/candidate-score-useorgx.json. Nothing here enters a snapshot or a
registry, and the report says so in its own `scope` field.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import repro_axis as ra  # noqa: E402

TARGETS = [
    {"name": "useorgx/orgx-mcp", "url": "https://github.com/useorgx/orgx-mcp"},
    {"name": "useorgx/orgx-claude-code-plugin", "url": "https://github.com/useorgx/orgx-claude-code-plugin"},
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs" / "candidate-score-useorgx.json"))
    ap.add_argument("--name", help="score one object instead of the two candidates")
    ap.add_argument("--url", help="with --name: the repository to score")
    ap.add_argument("--ref", default="main", help="with --name: the commit or branch to pin")
    ap.add_argument("--scope", default=None, help="with --name: why this row is outside the snapshot")
    a = ap.parse_args()

    if a.name:
        if not a.url:
            ap.error("--name needs --url")
        tmp = Path(tempfile.mkdtemp(prefix="cand-"))
        row = ra.measure(a.url, a.ref, tmp / "one")
        row = {"name": a.name, **row}
        doc = {
            "kind": "candidate-score",
            "date": ra.run_date(),
            "scope": a.scope or "score of one object, taken outside the snapshot pipeline",
            "rule": json.loads((ROOT / "docs" / "axis-rule-v1.json").read_text(encoding="utf-8"))["scoring"],
            "tool": {"path": "tools/repro_axis.py", "sha256": ra.tool_digest()},
            "rows": [row],
            "limit": "a row measured alone cannot be compared with a snapshot taken at another date "
                     "unless the ruler and the rule are the same; they are recorded here for that reason",
        }
        Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{row.get('status')} score={row.get('score')}  {a.name}")
        print(f"written: {a.out}")
        return 0

    tmp = Path(tempfile.mkdtemp(prefix="cand-"))
    rows = []
    for t in TARGETS:
        # ref None: the default branch, which is what a reader would open
        row = ra.measure(t["url"], "main", tmp / t["name"].replace("/", "_"))
        row = {"name": t["name"], **row}
        rows.append(row)
        print(f"{row.get('status'):<18} score={row.get('score')}  {t['name']}")

    doc = {
        "kind": "candidate-score",
        "date": ra.run_date(),
        "scope": "score of a candidate object, taken outside the snapshot pipeline: not in "
                 "docs/repro-axis-snapshot.json and not in docs/axis-registry.json",
        "rule": json.loads((ROOT / "docs" / "axis-rule-v1.json").read_text(encoding="utf-8"))["scoring"],
        "tool": {"path": "tools/repro_axis.py", "sha256": ra.tool_digest()},
        "rows": rows,
        "limit": "the four patterns are filename-level and were tuned on a Python repository "
                 "with a conformance/ tree; a JavaScript plugin scoring low says the patterns "
                 "do not fit its shape, not that it lacks evidence",
    }
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

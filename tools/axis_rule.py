"""Freeze the ruler's rule, so a silent change cannot pass as "the same ruler".

Round 61 bound the snapshot to the tool's bytes: any edit to the ruler forces a
fresh reading, and provenance goes red until it happens. That is necessary and
not sufficient - the *legitimate* path is "change a pattern, re-measure, commit
both", and after that everything is green while yesterday's numbers came from a
different rule. The provenance check cannot see this, because it only compares a
reading to the ruler that produced it.

So the rule itself is frozen in `docs/axis-rule-v1.json`. A pattern change is
still allowed, but it has to be visible: the file must be edited to a new
version, and the policy line in it says the old readings are then not comparable
and must say so. `--check` compares the live tool to the frozen text.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import repro_axis as ra  # noqa: E402

FROZEN = ROOT / "docs" / "axis-rule-v1.json"


def live_rule():
    return {
        "version": 1,
        "frozen_at": "2026-12-02",
        "scoring": "one point per axis, four axes, names only: no content, no quality",
        "axes": {
            "ci": ra.CI.pattern,
            "corpus": ra.CORPUS.pattern,
            "corpus_ext": ra.CORPUS_EXT.pattern,
            "entry": ra.ENTRY.pattern,
            "entry_excludes": ".html/.md/.txt/.json suffixes are not counted as entry scripts",
            "sums": ra.SUMS.pattern,
        },
        "change_policy": "changing any pattern starts a new version; readings taken under the old "
                         "version are then not comparable and their tables must say so",
    }


def drift(frozen, live):
    """Axis-by-axis differences, or [] when the frozen text still describes the tool."""
    bad = []
    for key, value in live["axes"].items():
        if frozen.get("axes", {}).get(key) != value:
            bad.append((key, frozen.get("axes", {}).get(key), value))
    for key in ("version", "scoring"):
        if frozen.get(key) != live[key]:
            bad.append((key, frozen.get(key), live[key]))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="write the frozen file from the live ruler")
    ap.add_argument("--check", action="store_true", help="compare the frozen file against the live ruler")
    # Both `--check` and `--check <file>` must work: the README and CI spell it with
    # the path, while a reader trying it out usually omits it.
    ap.add_argument("path", nargs="?", default=str(FROZEN))
    a = ap.parse_args()

    live = live_rule()
    if a.write:
        Path(a.path).write_text(json.dumps(live, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"written: {a.path}")

    frozen = json.loads(Path(a.path).read_text(encoding="utf-8"))
    bad = drift(frozen, live)
    for key, was, now in bad:
        print(f"DRIFT {key}\n  frozen: {was}\n  live  : {now}")
    print(f"rule: v{frozen.get('version')} frozen {frozen.get('frozen_at')} -> {'DRIFT' if bad else 'SAME'}")
    sys.exit(2 if bad else 0)


if __name__ == "__main__":
    main()

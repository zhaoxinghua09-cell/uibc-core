"""Two machines, one seal: do the numbers actually match?

Round eight of this work put the sealed package and the public key onto a second
machine and asked the product to verify it there. The interesting question is
not "did it pass" but "did it pass for the same reasons" - same evidence digest,
same sealed root, same failing checks when one byte is flipped.

    python3 tools/compare_readings.py --a linux_reading.json --b win_reading.json --write

Exit 0 when they agree field by field, 1 when they do not, 3 when a reading is
missing a field this tool needs (it will not invent a green).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "CROSS-PLATFORM-SEAL.md"
READING = ROOT / "docs" / "cross-platform-seal.json"

FIELDS = (
    ("clean.exit", ("clean", "exit")),
    ("clean.result", ("clean", "result")),
    ("clean.root_detail", ("clean", "root_detail")),
    ("clean.sha", ("clean", "sha")),
    ("tampered.exit", ("tampered", "exit")),
    ("tampered.result", ("tampered", "result")),
    ("tampered.sha", ("tampered", "sha")),
    ("tampered.failing", ("tampered", "failing")),
)


def _dig(d: dict, path: tuple[str, ...]):
    cur = d
    for k in path:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def compare(a: dict, b: dict) -> dict:
    missing = [name for name, path in FIELDS if _dig(a, path) is None or _dig(b, path) is None]
    if missing:
        return {"verdict": "cannot judge", "missing": missing, "rows": []}
    rows = []
    differs = []
    for name, path in FIELDS:
        va, vb = _dig(a, path), _dig(b, path)
        same = va == vb
        rows.append({"field": name, "a": va, "b": vb, "same": same})
        if not same:
            differs.append(name)
    # two machines that both pass a tampered artefact are not agreeing, they are broken
    reached_fail = (_dig(b, ("tampered", "exit")) != 0 and _dig(a, ("tampered", "exit")) != 0)
    verdict = "agree" if not differs and reached_fail else "disagree"
    if not reached_fail:
        differs.append("tampered run did not fail on at least one machine")
    return {"verdict": verdict, "differs": differs, "rows": rows,
            "a_platform": a.get("platform"), "b_platform": b.get("platform"),
            "a_python": a.get("python"), "b_python": b.get("python")}


def render(v: dict) -> str:
    if v["verdict"] == "cannot judge":
        return "# Two machines, one seal\n\n**cannot judge** - missing: %s.\n" % ", ".join(v["missing"])
    lines = [
        "# Two machines, one seal",
        "",
        "**%s** - %s vs %s (%s vs %s)." % (
            v["verdict"].upper(), v["a_platform"], v["b_platform"], v["a_python"], v["b_python"]),
        "",
        "| field | %s | %s | same |" % (v["a_platform"], v["b_platform"]),
        "|---|---|---|---|",
    ]
    for r in v["rows"]:
        va = r["a"] if not isinstance(r["a"], list) else ", ".join(r["a"])
        vb = r["b"] if not isinstance(r["b"], list) else ", ".join(r["b"])
        if isinstance(va, str) and len(va) > 46:
            va = va[:46] + "..."
        if isinstance(vb, str) and len(vb) > 46:
            vb = vb[:46] + "..."
        lines.append("| `%s` | %s | %s | %s |" % (r["field"], va, vb, "yes" if r["same"] else "**no**"))
    lines += ["", "## Reading it", ""]
    if v["verdict"] == "agree":
        lines += ["Same evidence digest, same sealed root, same three checks failing on the flipped "
                  "copy. The seal is not an artefact of one machine's filesystem, locale or Python "
                  "minor version.", ""]
    else:
        lines += ["The two runs do not agree: %s. Until they do, neither number describes the seal."
                  % "; ".join(v["differs"]), ""]
    lines += ["## What this still is", "",
              "Both machines are ours and both runs are ours. This is reproducibility across two "
              "machines, not third-party verification: `independent party runs` stays at zero.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    try:
        a = json.loads(pathlib.Path(args.a).read_text())
        b = json.loads(pathlib.Path(args.b).read_text())
    except Exception as exc:
        print("cannot read a reading: %s (exit 3)" % exc)
        return 3
    v = compare(a, b)
    print(render(v))
    if args.write:
        PAGE.write_text(render(v), encoding="utf-8")
        READING.write_text(json.dumps(v, indent=2) + "\n", encoding="utf-8")
        print("written: %s, %s" % (PAGE.relative_to(ROOT), READING.relative_to(ROOT)))
    return {"agree": 0, "disagree": 1}.get(v["verdict"], 3)


if __name__ == "__main__":
    sys.exit(main())

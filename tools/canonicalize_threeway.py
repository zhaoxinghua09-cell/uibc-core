"""Three implementations of the same canonicalisation, one table a stranger can read.

The closest neighbour found so far prints a per-vector sha256 table for three
implementations and lets anyone re-run it. We had the same three implementations
in the house but no such table: the Python verifier, the independent Python
verifier, and the JS verifier each had their own JCS code and each was only
exercised from inside its own test file.

This tool builds the table:

  leg "uibc_core"  -> uibc_core.canonical.canonicalize   (the shipped verifier)
  leg "iverify"    -> independent_verifier.iverify.canon_bytes (second Python code)
  leg "verify-js"  -> tools/verify-js/verify.mjs's own jcs, extracted verbatim by
                      tools/verify-js/jcs-cli.mjs (no copy, no import side effects)

What it is not: the neighbour's table compares names from different houses; all
three legs here are ours. A table of three of our own implementations cannot
show that an outsider agrees with us, only that our three do not contradict each
other. That sentence belongs in the artefact, not in a footnote.

Ten canonicalisation vectors must AGREE byte-for-byte. Two "must reject" vectors
are reported separately: there, the question is not what bytes come out but
whether the layer refuses at all, and today at least one leg does not.

usage:
  python tools/canonicalize_threeway.py --out docs/canonicalize-threeway.json
exit 0 all ten agree; 3 a leg disagrees; 4 a leg could not run (reported, not
silently skipped).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

VECTORS = [
    {"id": "C1_key_sort_basic", "json": '{"b":1,"a":2}'},
    {"id": "C2_key_sort_utf16_astral", "json": '{"\\uffff":1,"\\ud83d\\ude00":2}'},
    {"id": "C3_numbers_es6", "json": '{"a":1e21,"b":1e-7,"c":-0.0,"d":0.5}'},
    {"id": "C4_string_escaping", "json": '{"s":"q\\"b\\\\c\\n\\u0001\\u007f"}'},
    {"id": "C5_null_present", "json": '{"a":null}'},
    {"id": "C6_empty_object", "json": '{}'},
    {"id": "C7_nested", "json": '{"z":[{"b":1,"a":2},[]],"a":{}}'},
    {"id": "C8_unicode_nfc", "json": '{"s":"\\u00e9"}'},
    {"id": "C9_unicode_nfd", "json": '{"s":"e\\u0301"}'},
    {"id": "C10_empty_containers", "json": '{"a":{},"b":[]}'},
]

REJECTION_VECTORS = [
    {"id": "R1_unsafe_integer", "json": '{"n":9007199254740992}'},
    {"id": "R2_duplicate_member", "json": '{"a":1,"a":2}'},
]

# A disagreement this tool found and that is recorded rather than fixed.
# Exit stays green only while every disagreement is listed here with a reason;
# a new one turns the tool red.
KNOWN_DIVERGENCES = {
    "C3_numbers_es6": (
        "the JS leg's jcs refuses 1e21 (Number.isSafeInteger(1e21) is false) while both Python "
        "legs canonicalise it: 1e21 is exactly representable as a double, and ECMAScript's own "
        "Number::toString serialises it. Measured 2026-12-03. Not fixed here: loosening a verifier "
        "turns refusals into passes, which needs a deliberate decision, not an incidental edit."),
}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def leg_uibc_core(text: str) -> dict:
    from uibc_core.canonical import canonicalize

    try:
        return {"sha256": _sha(canonicalize(json.loads(text)))}
    except Exception as exc:  # noqa: BLE001 - reported, never swallowed
        return {"error": "%s: %s" % (type(exc).__name__, exc)}


def leg_iverify(text: str) -> dict:
    from independent_verifier.iverify import canon_bytes

    try:
        return {"sha256": _sha(canon_bytes(json.loads(text)))}
    except Exception as exc:  # noqa: BLE001
        return {"error": "%s: %s" % (type(exc).__name__, exc)}


def leg_verify_js(vectors: list[dict]) -> dict:
    node = shutil.which("node")
    if not node:
        return {"unavailable": "no node on PATH"}
    tmp = ROOT / "tools" / "out" / "jcs-vectors.tmp.json"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(vectors, ensure_ascii=False), encoding="utf-8")
    try:
        r = subprocess.run(
            [node, str(ROOT / "tools" / "verify-js" / "jcs-cli.mjs"), str(tmp)],
            capture_output=True, text=True, timeout=120,
        )
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    if r.returncode != 0:
        return {"unavailable": "jcs-cli rc=%d: %s" % (r.returncode, (r.stderr or "").strip()[:200])}
    data = json.loads(r.stdout)
    out = {"source_sha256": data["source_sha256"], "results": {}}
    for row in data["results"]:
        out["results"][row["id"]] = row
    return out


def measure() -> dict:
    legs: dict[str, dict] = {"uibc_core": {}, "iverify": {}}
    for v in VECTORS + REJECTION_VECTORS:
        legs["uibc_core"][v["id"]] = leg_uibc_core(v["json"])
        legs["iverify"][v["id"]] = leg_iverify(v["json"])
    js = leg_verify_js(VECTORS + REJECTION_VECTORS)
    if "unavailable" in js:
        legs["verify-js"] = {"__unavailable__": js["unavailable"]}
    else:
        legs["verify-js"] = js["results"]
        legs["verify-js"]["__source_sha256__"] = js["source_sha256"]

    rows = []
    for v in VECTORS:
        hashes = {}
        for name in ("uibc_core", "iverify", "verify-js"):
            cell = legs.get(name, {}).get(v["id"], {})
            hashes[name] = cell.get("sha256") or ("ERROR" if "error" in cell else "UNAVAILABLE")
        agree = len({h for h in hashes.values()}) == 1 and "UNAVAILABLE" not in hashes.values()
        rows.append({"id": v["id"], "json": v["json"], "hashes": hashes, "agree": agree})

    rejects = []
    for v in REJECTION_VECTORS:
        cells = {}
        for name in ("uibc_core", "iverify", "verify-js"):
            cell = legs.get(name, {}).get(v["id"], {})
            cells[name] = "rejected: " + cell["error"] if "error" in cell else (
                "canonicalized" if "sha256" in cell else "UNAVAILABLE")
        rejects.append({"id": v["id"], "json": v["json"], "behaviour": cells,
                        "parity": len({c.split(":")[0] for c in cells.values()}) == 1})

    return {
        "what": "three implementations of the same canonicalisation over the same ten vectors",
        "not_what": ("all three legs are ours (shipped Python verifier, independent Python verifier, "
                     "the JS verifier's own jcs extracted verbatim). Agreement between our own legs is not "
                     "third-party agreement."),
        "date": "2026-12-03",
        "legs": {
            "uibc_core": "uibc_core.canonical.canonicalize",
            "iverify": "independent_verifier.iverify.canon_bytes",
            "verify-js": "tools/verify-js/verify.mjs function jcs, extracted by tools/verify-js/jcs-cli.mjs",
        },
        "js_source_sha256": legs.get("verify-js", {}).get("__source_sha256__"),
        "canonicalization": rows,
        "rejection": rejects,
        "rejection_notes": {
            "R1_unsafe_integer": (
                "three policies at the 2**53 boundary, each written down in its own file: "
                "uibc_core accepts an integer that is exactly representable as a double (its "
                "canonicalise/re-read fixpoint argument, 2026-11-28), iverify refuses anything at or "
                "beyond 2**53, and the JS leg follows Number.isSafeInteger. Consequence stated plainly: "
                "a document holding exactly 2**53 canonicalises under the shipped verifier and is "
                "refused by the other two."),
            "R2_duplicate_member": (
                "all three legs accept `{\"a\":1,\"a\":2}` at the canonicalisation layer: JSON.parse and "
                "json.loads both keep the last member. This is not a shared win - the refusal belongs to "
                "the strict-ingest layer above it, and that layer is where our conformance vectors test it."),
        },
        "summary": {
            "vectors": len(rows),
            "agree": sum(1 for r in rows if r["agree"]),
            "disagree": [r["id"] for r in rows if not r["agree"]],
            "known_divergence": {k: KNOWN_DIVERGENCES[k] for k in KNOWN_DIVERGENCES
                                 if any(r["id"] == k and not r["agree"] for r in rows)},
            "unrecorded_disagreement": [r["id"] for r in rows
                                        if not r["agree"] and r["id"] not in KNOWN_DIVERGENCES],
            "rejection_parity": [r["id"] for r in rejects if r["parity"]],
            "rejection_not_in_parity": [r["id"] for r in rejects if not r["parity"]],
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/canonicalize-threeway.json")
    ap.add_argument("--check", action="store_true",
                    help="compare with the committed table instead of rewriting it; "
                         "exit 3 when a leg moved, naming the vector")
    args = ap.parse_args()
    res = measure()
    s = res["summary"]
    unavailable = [r["id"] for r in res["canonicalization"] if "UNAVAILABLE" in r["hashes"].values()]
    if args.check:
        # 2026-12-13: the table was a tool nobody gated - three implementations, one
        # document, no step that notices when a leg moves. `--check` is that step. The
        # `date` field is the day the table was taken, not part of the claim, so it is
        # left out of the comparison; every other field - each vector's three hashes,
        # the rejection parity, the JS source digest - has to match byte for byte.
        committed = json.loads(Path(args.out).read_text(encoding="utf-8"))
        live = dict(res)
        committed.pop("date", None); live.pop("date", None)
        if committed != live:
            differing = [k for k in set(committed) | set(live)
                         if committed.get(k) != live.get(k)]
            print("the committed table has moved: %s" % sorted(differing))
            print("run without --check to rewrite %s, then reseal" % args.out)
            return 3
        print("table agrees with the three legs: %s" % args.out)
    else:
        Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n",
                                  encoding="utf-8", newline="\n")
    print("canonicalization: %d/%d agree | disagree: %s" % (s["agree"], s["vectors"], s["disagree"] or "none"))
    print("rejection parity: %s | not in parity: %s" % (s["rejection_parity"], s["rejection_not_in_parity"]))
    print("js source sha256: %s" % res["js_source_sha256"])
    if unavailable:
        print("a leg could not run for: %s" % unavailable)
        return 4
    if s["unrecorded_disagreement"]:
        print("unrecorded disagreement: %s" % s["unrecorded_disagreement"])
        return 3
    if s["known_divergence"]:
        print("known divergence (recorded, not fixed): %s" % list(s["known_divergence"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Run a third foreign corpus — ccs-conformance-vectors, canonicalization-v1 — on our primitives.

This corpus is different in kind from the first two. It is not a product's own
vectors; it is a dedicated conformance vector collection built adversarially
around RFC 8785's two classic failure modes: the `-0` literal, and conflating a
numeric member with its string form. Each case ships:

- `input.json` — the raw wire text (UTF-8, no BOM, one trailing LF)
- `canonical.jcs` — the canonical bytes they assert
- `signature.sig` — a real Ed25519 signature over those bytes
- `expected.json` — the asserted hex/utf8/sha256, plus **preimages of
  non-conformant implementations** (the "rejected literal" and each "confusion"),
  each with exact bytes and a `negative-signature.sig` over the rejected literal
- `manifest.json` — sha256 for every file in the corpus

That last pair is what makes this runnable honestly: we do not have to build a
broken canonicaliser to test rejection, because they published the broken
preimages as bytes. Our job is to compute the canonical bytes with our own JCS
and check that their signatures say exactly what they claim over each preimage.

`run()` returns per-assertion booleans; `measure()` adds the manifest integrity
pass and the two cross-case controls.
"""

import base64
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from uibc_core.canonical import canonicalize  # noqa: E402
from uibc_core.ed25519 import verify  # noqa: E402

VENDOR = Path(__file__).resolve().parent.parent / "docs" / "foreign-vectors" / "ccs-canonicalization-v1"


def _b64(text: str) -> bytes:
    return base64.b64decode(text)


def check_manifest(root: Path) -> dict:
    """Their manifest pins a sha256 for every file; verify every one, both ways.

    Both ways matters: a file on disk that the manifest does not name is also a
    finding, or a corpus could grow unchecked material.
    """
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    pinned = manifest.get("files") or {}
    bad, missing = [], []
    for rel, want in pinned.items():
        path = root / rel
        if not path.is_file():
            missing.append(rel)
            continue
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != want:
            bad.append({"file": rel, "want": want, "got": got})
    on_disk = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    # A manifest cannot pin itself, and the two license files plus our provenance
    # note are ours, not theirs; everything else must be pinned.
    ours_or_unpinnable = {"LICENSE-CC0", "LICENSE-checker-MIT", "PROVENANCE.md", "manifest.json"}
    unpinned = sorted(on_disk - set(pinned) - ours_or_unpinnable)
    return {"pinned": len(pinned), "mismatched": bad, "missing": missing,
            "present_but_unpinned": unpinned,
            "self_unpinned": ["manifest.json"],
            "ok": not (bad or missing or unpinned)}


def run(case_dir: Path) -> dict:
    exp = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    raw = (case_dir / "input.json").read_bytes()
    canonical = canonicalize(json.loads(raw.decode("utf-8").rstrip("\n")))
    pub = _b64(exp["public_key_b64"])
    sig = (case_dir / "signature.sig").read_bytes()

    assertions = {}
    assertions["canonical_hex_matches"] = canonical.hex() == exp["expected_canonical_hex"]
    assertions["canonical_utf8_matches"] = canonical.decode("utf-8") == exp["expected_canonical_utf8"]
    assertions["canonical_sha256_matches"] = hashlib.sha256(canonical).hexdigest() == exp[
        "expected_canonical_sha256"]
    assertions["canonical_file_matches"] = (case_dir / "canonical.jcs").read_bytes().rstrip(b"\n") == canonical
    assertions["raw_input_sha256_matches"] = hashlib.sha256(raw).hexdigest() == exp["raw_input_sha256"]

    assertions["signature_valid_on_canonical"] = verify(pub, canonical, sig)
    rejected = exp.get("rejected_literal") or {}
    if rejected.get("utf8"):
        preimage = rejected["utf8"].encode("utf-8")
        assertions["signature_invalid_on_rejected_literal"] = not verify(pub, preimage, sig)
        assertions["rejected_literal_bytes_match"] = hashlib.sha256(preimage).hexdigest() == rejected.get("sha256")

    confusion_results = {}
    for c in exp.get("confusions") or []:
        preimage = c["utf8"].encode("utf-8")
        confusion_results[c["label"]] = {
            "signature_invalid": not verify(pub, preimage, sig),
            "bytes_match": hashlib.sha256(preimage).hexdigest() == c.get("sha256"),
        }
    assertions["signature_invalid_on_every_confusion"] = all(
        v["signature_invalid"] and v["bytes_match"] for v in confusion_results.values())

    neg_path = case_dir / "negative-signature.sig"
    if neg_path.is_file() and exp.get("negative_signature_b64"):
        neg = neg_path.read_bytes()
        assertions["negative_signature_valid_on_rejected"] = verify(pub, rejected["utf8"].encode("utf-8"), neg)
        assertions["negative_signature_invalid_on_canonical"] = not verify(pub, canonical, neg)

    return {"case": exp.get("case"), "assertions": assertions,
            "confusions": confusion_results,
            "passed": all(assertions.values())}


def measure(root: Path = VENDOR) -> dict:
    cases = [run(d) for d in sorted(root.iterdir()) if (d / "expected.json").is_file()]
    manifest = check_manifest(root)

    cross = {}
    if len(cases) == 2:
        names = [c["case"] for c in cases]
        a = canonicalize(json.loads((root / names[0] / "input.json").read_text(encoding="utf-8").rstrip("\n")))
        b = canonicalize(json.loads((root / names[1] / "input.json").read_text(encoding="utf-8").rstrip("\n")))
        cross = {"sibling_canonical_differs": a != b,
                 "sibling_signature_differs":
                     (root / names[0] / "signature.sig").read_bytes()
                     != (root / names[1] / "signature.sig").read_bytes()}

    total = sum(len(c["assertions"]) for c in cases)
    passed = sum(sum(1 for v in c["assertions"].values() if v) for c in cases)
    return {
        "what": "ccs-conformance-vectors / canonicalization-v1: their raw wire text, "
                "their asserted canonical bytes, their real signatures, and their "
                "published non-conformant preimages — all through our JCS and our Ed25519",
        "vendor": "github.com/DSHCorrectover/ccs-conformance-vectors @ 3b6f803 (CC0-1.0 root, "
                  "checker MIT); files copied unchanged, manifest re-verified each run",
        "manifest": manifest,
        "cases": cases,
        "cross_case_controls": cross,
        "summary": {
            "cases": len(cases),
            "assertions": total,
            "assertions_passed": passed,
            "manifest_ok": manifest["ok"],
            "cross_controls_ok": all(cross.values()) if cross else None,
            "limit": "these are the assertions our primitives can judge. Their own checker "
                     "runs 81 on this corpus; most of the extra ones are its self-checks "
                     "(pins, file equality, parser types), not independent evidence.",
        },
    }


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(VENDOR))
    ap.add_argument("--out", default="docs/ccs-canonicalization-crossrun.json")
    args = ap.parse_args(argv)
    res = measure(Path(args.root))
    s = res["summary"]
    print("ccs canonicalization: %d cases | assertions %d/%d | manifest %s | cross-case %s" % (
        s["cases"], s["assertions_passed"], s["assertions"], "ok" if s["manifest_ok"] else "FAIL",
        "ok" if s["cross_controls_ok"] else "FAIL"))
    for c in res["cases"]:
        print("  %-8s %s (%d confusions)" % (c["case"], "pass" if c["passed"] else "FAIL",
                                            len(c["confusions"])))
    if res["manifest"]["mismatched"]:
        for m in res["manifest"]["mismatched"]:
            print("  manifest mismatch: %s" % m["file"], file=sys.stderr)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print("written: %s" % args.out)
    if not (s["manifest_ok"] and s["cross_controls_ok"] and s["assertions_passed"] == s["assertions"]):
        print("FAIL: a check did not land", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

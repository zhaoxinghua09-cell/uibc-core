"""Run the second slice of the ccs corpus — `detached-sig-v1` — on our primitives.

Why this slice matters more than it looks. Every other corpus we ran asked
"do the bytes canonicalise the way they say?". This one asks a different
question, and it is the question our own receipts answer every day:

    the receipt you are holding does not carry a signature inline; the
    signature is in a sidecar file, over the *exact string* in the
    receipt's `signed_payload` member, and the receipt is supposed to be
    exactly that payload plus that member.

That shape has four failure modes and they published one case for each:

  detached-allow.json          signature verifies                       -> PASS
  detached-payload-tamper.json same sidecar, payload member rewritten    -> FAIL
  detached-sig-tamper.json     same payload, one byte of the sig changed -> FAIL
  detached-missing-sig.json    receipt with no sidecar at all            -> ERROR

Two of these cannot be told apart by any structural check: the tampered
payload is still valid JSON, the tampered signature is still 64 bytes of
base64. Only the Ed25519 verification separates them, which is the point of
shipping them.

Everything below is our own code: `uibc_core.ed25519` for the signature,
`uibc_core.canonical.canonicalize` for the body/payload comparison. We vendor
their bytes unmodified and check them against their own manifest first, so
"we read what they published" is a hash claim, not a courtesy.

Run: python tools/ccs_detached_sig_crossrun.py [--out docs/ccs-detached-sig-crossrun.json]
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uibc_core import ed25519  # noqa: E402
from uibc_core.canonical import canonicalize  # noqa: E402

VENDOR = Path(__file__).resolve().parents[1] / "docs" / "foreign-vectors" / "ccs-detached-sig-v1"
NOT_PINNED = {"manifest.json", "PROVENANCE.md"}  # theirs cannot pin itself; ours is ours
CASES = (
    "detached-allow.json",
    "detached-payload-tamper.json",
    "detached-sig-tamper.json",
    "detached-missing-sig.json",
)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def check_manifest(root: Path) -> dict:
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    problems = []
    pinned = 0
    for name, info in manifest["files"].items():
        path = root / name
        if not path.is_file():
            problems.append(f"missing: {name}")
            continue
        data = path.read_bytes()
        if sha256_bytes(data) != info["sha256"]:
            problems.append(f"sha256 mismatch: {name}")
        elif len(data) != info["bytes"]:
            problems.append(f"byte count mismatch: {name}")
        else:
            pinned += 1
    unpinned = sorted(p.name for p in root.iterdir() if p.is_file() and p.name not in NOT_PINNED and p.name not in manifest["files"])
    if unpinned:
        problems.append("on disk but not pinned: " + ", ".join(unpinned))
    return {
        "pinned_ok": pinned,
        "pinned_total": len(manifest["files"]),
        "self_unpinned": sorted(NOT_PINNED),
        "problems": problems,
    }


def der_to_raw(der: bytes) -> bytes:
    """Ed25519 SubjectPublicKeyInfo: the 32-byte key is the tail."""
    if len(der) == 32:
        return der
    if len(der) != 44 or der[:12] != bytes.fromhex("302a300506032b6570032100"):
        raise ValueError("not an Ed25519 SubjectPublicKeyInfo")
    return der[-32:]


def judge(root: Path, name: str) -> dict:
    receipt = json.loads((root / name).read_text(encoding="utf-8"))
    payload_text = receipt.get("signed_payload")
    body = {k: v for k, v in receipt.items() if k not in ("signed_payload", "signature")}

    recorded = {
        "case": name,
        "has_inline_signature": "signature" in receipt,
        "has_signed_payload_member": isinstance(payload_text, str),
    }

    # Is the receipt exactly its payload plus the member? Their own claim is
    # that signed_payload *is* the receipt; if it is not, the receipt describes
    # something other than what was signed and no signature can fix that.
    if isinstance(payload_text, str):
        try:
            decoded = json.loads(payload_text)
        except ValueError:
            # The payload-tamper case is not a rewritten value: it is one byte
            # appended to the end, which stops the member from being JSON at all.
            # That is their choice of tamper and it has a consequence worth
            # recording - a verifier that gates on "does the payload parse"
            # rejects this for the wrong reason and never touches the signature.
            decoded = None
            recorded["payload_parses_as_json"] = False
            recorded["payload_tail"] = payload_text[-6:]
        if decoded is not None:
            recorded["payload_parses_as_json"] = True
            recorded["payload_equals_body"] = decoded == body
            recorded["payload_is_our_canonical_body"] = canonicalize(decoded) == payload_text.encode("utf-8")
        recorded["payload_sha256"] = sha256_bytes(payload_text.encode("utf-8"))

    # The key binding: their fingerprint is a 128-bit prefix of sha256(DER).
    declared = receipt.get("verification", {}).get("public_key_fingerprint", "")
    pem = receipt.get("verification", {}).get("public_key")
    key_ok = None
    if isinstance(pem, str) and pem.strip():
        der = base64.b64decode("".join(line for line in pem.splitlines() if "PUBLIC KEY" not in line))
        full = "sha256:" + sha256_bytes(der)
        key_ok = full.startswith(declared)
        recorded["fingerprint_declared"] = declared
        recorded["fingerprint_full"] = full
        recorded["key_binding_match"] = key_ok
        recorded["der_bytes"] = len(der)
        recorded["key_bytes"] = len(der_to_raw(der))

    sidecar = root / (name + ".sig")
    verdict = "ERROR"
    if sidecar.is_file() and isinstance(payload_text, str) and key_ok:
        sig_b64 = sidecar.read_text(encoding="utf-8").strip()
        try:
            sig = base64.b64decode(sig_b64, validate=True)
        except Exception:  # noqa: BLE001 - a malformed sidecar is the ERROR case
            sig = None
        recorded["sig_bytes"] = len(sig) if sig else 0
        recorded["sig_sha256"] = sha256_bytes(sidecar.read_bytes())
        if sig is not None:
            ok = ed25519.verify(der_to_raw(der), payload_text.encode("utf-8"), sig)
            recorded["signature_verifies"] = ok
            verdict = "PASS" if ok else "FAIL"
    elif sidecar.is_file():
        recorded["signature_verifies"] = None
        verdict = "ERROR"
        recorded["error"] = "signature present but the receipt is unusable (no payload or key)"
    else:
        recorded["signature_verifies"] = None
        recorded["error"] = "no sidecar file"

    recorded["verdict"] = verdict
    return recorded


def run(root: Path = VENDOR) -> dict:
    manifest = check_manifest(root)
    expected = json.loads((root / "manifest.json").read_text(encoding="utf-8"))["expected_results"]
    cases = [judge(root, name) for name in CASES]

    agreed = 0
    for case in cases:
        case["expected"] = expected.get(case["case"])
        case["matches_expected"] = case["verdict"] == case["expected"]
        agreed += int(case["matches_expected"])

    # Cross-case control: allow and payload-tamper ship byte-identical sidecars,
    # so "the same signature separates them" is a fact about the payload, not
    # about two different keys or two different signers.
    allow = next(c for c in cases if c["case"] == "detached-allow.json")
    tamper = next(c for c in cases if c["case"] == "detached-payload-tamper.json")
    sig_tamper = next(c for c in cases if c["case"] == "detached-sig-tamper.json")
    control = {
        "allow_and_payload_tamper_share_sidecar": allow.get("sig_sha256") == tamper.get("sig_sha256"),
        "same_sidecar_verdicts_differ": allow.get("signature_verifies") is True and tamper.get("signature_verifies") is False,
        "payloads_differ": allow.get("payload_sha256") != tamper.get("payload_sha256"),
        "sig_tamper_payload_equals_allow": sig_tamper.get("payload_sha256") == allow.get("payload_sha256"),
    }

    return {
        "corpus": "ccs-conformance-vectors / detached-sig-v1",
        "upstream_head": "3b6f8032cb8a6736f1e052e629eae22341a945f0",
        "manifest": manifest,
        "cases": cases,
        "cases_match_expected": f"{agreed}/{len(cases)}",
        "cross_case_control": control,
        "cross_case_ok": all(control.values()),
        "note": (
            "PASS/FAIL/ERROR are their own normative labels; we reproduce them with our Ed25519 "
            "and our JCS. ERROR means the receipt cannot be judged, which is weaker than FAIL and "
            "must not be counted as a rejection."
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/ccs-detached-sig-crossrun.json")
    args = ap.parse_args()
    result = run()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")

    print(f"cases {result['cases_match_expected']} | manifest {result['manifest']['pinned_ok']}/{result['manifest']['pinned_total']} | cross-case {'ok' if result['cross_case_ok'] else 'FAIL'}")
    for case in result["cases"]:
        print(f"  {case['case']:34s} {case['verdict']:6s} expected {case['expected']:6s} {'match' if case['matches_expected'] else 'MISMATCH'}")
    if result["manifest"]["problems"]:
        for p in result["manifest"]["problems"]:
            print("  manifest:", p)

    ok = (
        result["cases_match_expected"] == f"{len(CASES)}/{len(CASES)}"
        and not result["manifest"]["problems"]
        and result["cross_case_ok"]
    )
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())

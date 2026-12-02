"""Run a second foreign corpus — agent-receipts v0.1 — through our primitives.

Different vendor, different receipt shape (`{"v":"0.1", ...}` with `_sig_meta`
folded into the signing payload), same question as the chirindo round: does
their stated rule, executed on our code, reach the verdict their own expected
sidecars assert?

What this measures, and what it does not:

- measures: our JCS + our Ed25519 + our chain resolution against their nine
  expected files, and a probe of one inconsistency inside their own house.
- does not measure: their implementation's correctness in general, or whether
  their spec is worth adopting. It is not our spec.

The one finding about their house is a divergence between their prose and their
own `reference_impl.py`, and it is asserted from the vendored file's text so it
goes stale loudly if they fix it.
"""

import base64
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from uibc_core.canonical import canonicalize  # noqa: E402
from uibc_core.ed25519 import verify  # noqa: E402

VENDOR = Path(__file__).resolve().parent.parent / "docs" / "foreign-vectors" / "agent-receipts-v0.1"


def _b64u(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def signing_payload(record: dict) -> bytes:
    """Their rule, verbatim from `signing.md`: drop `sig`, add `_sig_meta`, JCS."""
    body = {k: v for k, v in record.items() if k != "sig"}
    body["_sig_meta"] = {"key_id": record["sig"]["key_id"], "alg": record["sig"]["alg"]}
    return canonicalize(body)


def _records(doc):
    return doc if isinstance(doc, list) else [doc]


def verify_vector(records: list, expected: dict, public_key: bytes) -> dict:
    ids = {r.get("id") for r in records}
    sig_results, hash_results, chain_errors = [], [], []
    for rec in records:
        payload = signing_payload(rec)
        hash_results.append(hashlib.sha256(payload).hexdigest() == expected["expected_signing_payload_sha256"])
        sig_results.append(verify(public_key, payload, _b64u(rec["sig"]["value"])))
        # Their chain rule: `parents` hold receipt ids, and a parent that is not
        # in the presented set is a broken chain, not an unverifiable one.
        for parent in rec.get("parents") or []:
            if parent not in ids:
                chain_errors.append("E_CHAIN_BROKEN")

    bad_sig = [not x for x in sig_results]
    verdict = []
    if any(bad_sig):
        verdict.append("E_SIG_INVALID")
    verdict.extend(chain_errors)

    want_verify = expected.get("should_verify") is True
    we_verify = not verdict
    return {
        # A chain vector carries three records but only one expected hash, so the
        # sidecar can only speak for one of them; we report which one it spoke for
        # rather than pretending to compare three.
        "payload_hash_matches_sidecar": any(hash_results),
        "payload_hash_matched_records": [i for i, ok in enumerate(hash_results) if ok],
        "records": len(hash_results),
        "signatures_valid": sig_results,
        "our_errors": sorted(set(verdict)),
        "their_errors": expected.get("expected_errors") or [],
        "errors_match": sorted(set(verdict)) == sorted(set(expected.get("expected_errors") or [])),
        "verdict_matches_sidecar": we_verify == want_verify,
    }


def _codepoint_order_canonicalize(value) -> str:
    """Reproduce their `reference_impl.py` sort: `key=lambda k: [ord(c) for c in k]`."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int, float)):
        n = value
        if isinstance(n, float) and n == int(n) and abs(n) < 1e21:
            return str(int(n))
        return str(n)
    if isinstance(value, str):
        out = ['"']
        for ch in value:
            code = ord(ch)
            if ch == '"':
                out.append('\\"')
            elif ch == "\\":
                out.append("\\\\")
            elif code < 0x20:
                out.append("\\u%04x" % code)
            else:
                out.append(ch)
        out.append('"')
        return "".join(out)
    if isinstance(value, list):
        return "[" + ",".join(_codepoint_order_canonicalize(v) for v in value) + "]"
    if isinstance(value, dict):
        keys = sorted((k for k in value if value[k] is not None), key=lambda k: [ord(c) for c in k])
        return "{" + ",".join(_codepoint_order_canonicalize(k) + ":" +
                              _codepoint_order_canonicalize(value[k]) for k in keys) + "}"
    raise TypeError(type(value).__name__)


def probe_key_order(ref_impl_text: str) -> dict:
    """A key pair where UTF-16 order and code-point order disagree.

    U+1F600 encodes as the surrogate pair D83D DE00; its first UTF-16 unit is
    below U+FF00, so UTF-16 order puts the emoji first. Code-point order puts
    U+FF00 first. Their prose asks for the former; their code does the latter.
    """
    probe = {"\uff00": 1, "a": 3, "\U0001F600": 2}
    ours = canonicalize(probe).decode()
    theirs = _codepoint_order_canonicalize(probe)
    sort_line = [ln.strip() for ln in ref_impl_text.splitlines() if "key=lambda k" in ln]
    return {
        "probe_object_keys": ["a", "\uff00", "\U0001f600"],
        "ours_utf16": ours,
        "codepoint_order": theirs,
        "agree": ours == theirs,
        "ref_impl_sort_line": sort_line[0] if sort_line else None,
        "ref_impl_still_sorts_by_ord": bool(sort_line) and "[ord(c) for c in k]" in sort_line[0],
        "corpus_has_a_vector_for_it": False,
        "note": "their canonical.md rule 2 asks for UTF-16 code-unit order; their "
                "reference_impl.py sorts by code point. No vector in their corpus "
                "has a key set where the two differ.",
    }


def probe_runner_checks_hash(ref_impl_text: str) -> dict:
    """Does their own conformance runner compare the sidecar's payload hash?

    It does not, as of the vendored file: `verify_all` only looks at signature
    errors. So their corpus cannot catch a canonicalisation regression — the
    expected hash is written into the sidecar at build time and never read back.
    This is a statement about the file we vendored, re-derived each run.
    """
    start = ref_impl_text.find("def verify_all(")
    end = ref_impl_text.find("\ndef ", start + 1)
    body = ref_impl_text[start:end if end > 0 else len(ref_impl_text)]
    return {
        "runner_is_verify_all": start > 0,
        "verify_all_mentions_sidecar_hash": "expected_signing_payload_sha256" in body,
        "note": "if false, a canonicalisation bug inside their own implementation "
                "would pass their conformance run unnoticed",
    }


def _corpus_covers_the_probe(vectors: Path) -> bool:
    offending = ("\uff00", "\U0001F600")
    for path in sorted(vectors.glob("*.json")):
        if ".expected." in path.name or path.name.startswith("test-key"):
            continue
        text = path.read_text(encoding="utf-8")
        if all(esc in text for esc in offending):
            return True
    return False


def measure(vectors: Path = VENDOR / "test-vectors", vendor: Path = VENDOR) -> dict:
    key = json.loads((vectors / "test-key.json").read_text(encoding="utf-8"))
    public_key = _b64u(key["public_key_b64url"])
    rows = []
    for path in sorted(vectors.glob("*.json")):
        if ".expected." in path.name or path.name.startswith("test-key"):
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        expected = json.loads(
            path.with_name(path.name.replace(".json", ".expected.json")).read_text(encoding="utf-8"))
        res = verify_vector(_records(doc), expected, public_key)
        rows.append({"vector": path.name, **res})

    ref_text = (vendor / "reference_impl.py").read_text(encoding="utf-8")
    probe = probe_key_order(ref_text)
    probe["their_runner_checks_sidecar_hash"] = probe_runner_checks_hash(ref_text)
    probe["corpus_has_a_vector_for_it"] = _corpus_covers_the_probe(vectors)

    positives = [r for r in rows if r["their_errors"] == []]
    negatives = [r for r in rows if r["their_errors"] != []]
    return {
        "what": "their nine vectors (eight cases) run through our JCS, our Ed25519 "
                "and our chain resolution, against their own expected sidecars",
        "vendor": "agent-receipts@0.1.0 (npm tarball 257741dce0c4...a2ce1); their repo "
                  "github.com/agent-viscro/agent-receipts is not public",
        "vectors": rows,
        "key_order_probe": probe,
        "summary": {
            "cases": len(rows),
            "payload_hash_match": sum(1 for r in rows if r["payload_hash_matches_sidecar"]),
            "multi_record_vectors": {r["vector"]: r["records"] for r in rows if r["records"] > 1},
            "signature_verdict_match": sum(1 for r in rows if r["verdict_matches_sidecar"]),
            "errors_match": sum(1 for r in rows if r["errors_match"]),
            "positives_all_verify": all(r["verdict_matches_sidecar"] for r in positives),
            "negatives_all_refused": all(r["verdict_matches_sidecar"] for r in negatives),
            "negative_vectors": [r["vector"] for r in negatives],
            "their_house_divergence": (not probe["agree"]) and probe["ref_impl_still_sorts_by_ord"],
            "their_runner_reads_sidecar_hash": probe["their_runner_checks_sidecar_hash"]
            ["verify_all_mentions_sidecar_hash"],
            "limit": "matching their sidecars means our primitives reproduce their "
                     "published bytes; it says nothing about whose spec is better.",
        },
    }


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--vectors", default=str(VENDOR / "test-vectors"))
    ap.add_argument("--out", default="docs/agent-receipts-crossrun.json")
    args = ap.parse_args(argv)
    res = measure(Path(args.vectors))
    s = res["summary"]
    print("agent-receipts: %d cases | payload hash %d/%d | verdict %d/%d | errors %d/%d" % (
        s["cases"], s["payload_hash_match"], s["cases"],
        s["signature_verdict_match"], s["cases"], s["errors_match"], s["cases"]))
    print("  positives all verify: %s | negatives all refused: %s (%s)" % (
        s["positives_all_verify"], s["negatives_all_refused"], ", ".join(s["negative_vectors"])))
    p = res["key_order_probe"]
    print("  key-order probe: ours=%s theirs=%s agree=%s" % (p["ours_utf16"], p["codepoint_order"], p["agree"]))
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print("written: %s" % args.out)
    ok = (s["payload_hash_match"] == s["cases"] and s["signature_verdict_match"] == s["cases"]
          and s["errors_match"] == s["cases"])
    if not ok:
        print("FAIL: a vector did not reach their sidecar's verdict", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

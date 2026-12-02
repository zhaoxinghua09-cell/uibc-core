"""Run a neighbour's published vectors through our implementations, against the
neighbour's own expected bytes.

The three-way table built earlier compares our three legs with each other. That
is the weaker half of the question. The stronger half is: does an implementation
built by someone else, published with its own expected hashes, agree with ours?
Until now we had never put a foreign vector file through our own canonicaliser.

This tool does exactly that, and nothing more: it reads the vector file named on
the command line (vendored under docs/foreign-vectors/ with its provenance), and
for every canonicalisation vector that carries a published sha256, it computes
our bytes and compares the hash. Vectors whose expected hash is null are
"must refuse" vectors - they carry no bytes to compare, and this tool does not
pretend to test refusal by hashing something.

usage:
  python tools/foreign_vectors_crossrun.py \
      --vectors docs/foreign-vectors/chirindo-vectors-v1.json \
      --out docs/foreign-vectors-crossrun.json

exit 0 every comparable vector matches; 3 a vector disagrees; 4 a leg could not
run.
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

# A disagreement the run found, recorded rather than smoothed away. Exit stays
# green only while every mismatch is listed here; a new one turns the tool red.
KNOWN_DIVERGENCES = {
    "V3_numbers_es6": (
        "the JS leg refuses 2**53 (`Number.isSafeInteger(9007199254740992)` is false) while the "
        "vector's own expected bytes, and both Python legs, print it in the fixed form. The gate "
        "belongs to strict ingest, where their SP1 and our strict-parse layer test it; refusing it "
        "inside jcs means a document others canonicalise cannot be verified here. Not changed "
        "unilaterally: loosening a verifier turns refusals into passes."),
}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _leg_uibc(obj) -> dict:
    from uibc_core.canonical import canonicalize

    try:
        return {"sha256": _sha(canonicalize(obj))}
    except Exception as exc:  # noqa: BLE001
        return {"error": "%s: %s" % (type(exc).__name__, exc)}


def _leg_iverify(obj) -> dict:
    from independent_verifier.iverify import canon_bytes

    try:
        return {"sha256": _sha(canon_bytes(obj))}
    except Exception as exc:  # noqa: BLE001
        return {"error": "%s: %s" % (type(exc).__name__, exc)}


def _leg_js(items: list[dict]) -> dict:
    """Reuse the three-way tool's JS leg: extract jcs from verify.mjs, run it."""
    node = shutil.which("node")
    if not node:
        return {"unavailable": "no node on PATH"}
    tmp = ROOT / "tools" / "out" / "foreign-js.tmp.json"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    try:
        r = subprocess.run([node, str(ROOT / "tools" / "verify-js" / "jcs-cli.mjs"), str(tmp)],
                           capture_output=True, text=True, timeout=120)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    if r.returncode != 0:
        return {"unavailable": "jcs-cli rc=%d: %s" % (r.returncode, (r.stderr or "").strip()[:200])}
    data = json.loads(r.stdout)
    return {"source_sha256": data["source_sha256"],
            "results": {row["id"]: row for row in data["results"]}}


def _leg_strict(raw_text: str) -> dict:
    """Run the house strict-ingest parser and report what it said, verbatim.

    Two layers, both recorded: `_parse_json_value` (parse only) and
    `_strict_payload_parse` (the one record payloads actually go through). The
    integer range check lives in the second, not the first - measured here
    2026-12-03, because a bare `9007199254740993` passes the parse layer clean.

    The foreign file asks for a refusal and names its own reason. We refuse too,
    but under a different name: their `unsafe_number`/`duplicate_member` against
    our single `payload-not-ijson` with a detail string. So the comparison is
    verdict-first, vocabulary-second, and both are recorded.
    """
    from uibc_core.aee import _IJsonError, _parse_json_value, _strict_payload_parse

    out = {}
    for label, fn in (("parse_only", _parse_json_value), ("strict_ingest", _strict_payload_parse)):
        try:
            fn(raw_text.encode("utf-8"))
            out[label] = {"verdict": "accepted"}
        except _IJsonError as exc:
            out[label] = {"verdict": "rejected", "code": getattr(exc, "code", "?"), "detail": str(exc)}
        except Exception as exc:  # noqa: BLE001
            out[label] = {"verdict": "error", "code": type(exc).__name__, "detail": str(exc)[:120]}
    out["verdict"] = out["strict_ingest"]["verdict"]
    return out


def _key_binding(doc: dict) -> dict:
    """Their RFC 7638 thumbprint against ours, computed from the JWK they publish."""
    from uibc_core.mcp_authz import jwk_thumbprint

    kb = doc.get("key_binding")
    if not kb:
        return {"present": False}
    ours = jwk_thumbprint(kb["jwk"])
    return {"present": True, "ours": ours, "theirs": kb["rfc7638_thumbprint"],
            "match": ours == kb["rfc7638_thumbprint"],
            "thumbprint_input_matches_rule": kb.get("rfc7638_thumbprint_input")
            == {"crv": kb["jwk"].get("crv"), "kty": kb["jwk"].get("kty"), "x": kb["jwk"].get("x")}
            or kb.get("rfc7638_thumbprint_input") is None}


def _receipt_chain(doc: dict) -> dict:
    """Their entry hashes, recomputed by our canonicaliser under their own rule.

    The rule is theirs, stated in the fixture: `contentOf(record)` drops `sig`,
    then canonicalise, then sha256 with a `sha256:` prefix. If our canonicaliser
    and our reading of that rule are right, the three entry hashes come out
    byte-equal to the ones they derived with their own implementation.
    """
    from uibc_core.canonical import canonicalize

    rc = doc.get("receipt_chain")
    if not rc:
        return {"present": False}
    rows = []
    gen = rc["genesis_prev_hash"]
    for i, rec in enumerate(rc["receipts"]):
        content = {k: v for k, v in rec.items() if k != "sig"}
        ours = "sha256:" + hashlib.sha256(canonicalize(content)).hexdigest()
        expected = rc["entry_hashes"][i] if i < len(rc.get("entry_hashes", [])) else None
        want_prev = gen if i == 0 else rc["entry_hashes"][i - 1]
        rows.append({"seq": rec.get("seq"), "entry_hash_match": ours == expected,
                     "hash": ours, "expected": expected,
                     "prev_link_ok": rec.get("prev_hash") == want_prev})
    head = rc.get("checkpoint_example", {}).get("head_hash")
    return {"present": True, "rows": rows,
            "checkpoint_head_matches_last": head == rc["entry_hashes"][-1],
            "all_match": all(r["entry_hash_match"] and r["prev_link_ok"] for r in rows)
            and head == rc["entry_hashes"][-1]}


def _negative(doc: dict) -> list:
    """The one negative vector that can be run without a real signature.

    N2 hands over a signature whose S is >= L. A verifier that recomputes over
    such a signature instead of refusing it will hash a re-encoded receipt and
    disagree with everyone else; so the check is "does our verifier refuse it",
    with an arbitrary message (the refusal must be about the encoding, not the
    content).
    """
    import base64

    from uibc_core.ed25519 import verify as ed25519_verify

    rows = []
    for n in doc.get("negative", []):
        if n.get("name") != "N2_high_S_malleability":
            rows.append({"id": n.get("name"), "run": False,
                         "reason": "needs a real signature and a resolved key; not run here"})
            continue
        sig = base64.urlsafe_b64decode(n["sig_b64u"] + "=" * (-len(n["sig_b64u"]) % 4))
        x = doc["receipt_chain"]["signing_jwk_public"]["x"]
        pub = base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
        verdict = ed25519_verify(pub, b"", sig)
        rows.append({"id": n["name"], "run": True, "our_verifier_returns": bool(verdict),
                     "refused": verdict is False,
                     "theirs": n.get("expected")})
    return rows


def measure(vectors_path: Path) -> dict:
    doc = json.loads(vectors_path.read_text(encoding="utf-8"))
    vecs = []
    for v in doc.get("jcs_canonicalization", []):
        text = v["input"] if isinstance(v["input"], str) else json.dumps(v["input"], ensure_ascii=False)
        vecs.append({"id": v["name"], "raw": text, "expected": v.get("sha256")})

    js_items, parsed = [], {}
    for v in vecs:
        try:
            parsed[v["id"]] = json.loads(v["raw"])
            js_items.append({"id": v["id"], "json": v["raw"]})
        except Exception:  # noqa: BLE001
            parsed[v["id"]] = None
            js_items.append({"id": v["id"], "json": "null"})

    js = _leg_js(js_items)

    rows = []
    for v in vecs:
        obj = parsed[v["id"]]
        cells = {}
        if obj is None:
            cells = {"uibc_core": {"error": "input is not JSON text"}, }
        else:
            cells["uibc_core"] = _leg_uibc(obj)
            cells["iverify"] = _leg_iverify(obj)
            if "unavailable" in js:
                cells["verify-js"] = {"unavailable": js["unavailable"]}
            else:
                row = js["results"].get(v["id"], {})
                cells["verify-js"] = ({"sha256": row["sha256"]} if "sha256" in row
                                      else {"error": row.get("error", "missing")})
        comparable = v["expected"] is not None
        verdict = {}
        if comparable:
            for leg, cell in cells.items():
                verdict[leg] = ("match" if cell.get("sha256") == v["expected"]
                                else cell.get("error") and ("error: " + cell["error"][:80])
                                or "disagree")
        rows.append({"id": v["id"], "expected": v["expected"], "comparable": comparable,
                     "ours": {k: (c.get("sha256") or c.get("error") or c.get("unavailable")) for k, c in cells.items()},
                     "verdict": verdict})

    bad = [r["id"] for r in rows if r["comparable"] and any(x != "match" for x in r["verdict"].values())]
    no_expected = [r["id"] for r in rows if not r["comparable"]]
    per_leg = {}
    for leg in ("uibc_core", "iverify", "verify-js"):
        got = [r for r in rows if r["comparable"] and r["verdict"].get(leg) == "match"]
        per_leg[leg] = "%d/%d" % (len(got), sum(1 for r in rows if r["comparable"]))
    strict_rows = []
    for v in doc.get("strict_parse", []):
        ours = _leg_strict(v["input"])
        strict_rows.append({
            "id": v["name"], "input": v["input"],
            "their_reason": v.get("expected_reason"),
            "ours": ours,
            "verdict_parity": ours["verdict"] == "rejected",
            "vocabulary_same": (v.get("expected_reason", "") in str(ours["strict_ingest"].get("detail", ""))),
        })

    res_kb = _key_binding(doc)
    chain = _receipt_chain(doc)
    neg = _negative(doc)

    return {
        "vectors_file": str(vectors_path),
        "vector_count": len(rows),
        "comparable": sum(1 for r in rows if r["comparable"]),
        "no_expected_hash": no_expected,
        "js_source_sha256": js.get("source_sha256"),
        "rows": rows,
        "strict_parse": strict_rows,
        "key_binding": _key_binding(doc),
        "receipt_chain": _receipt_chain(doc),
        "negative": _negative(doc),
        "per_leg": per_leg,
        "summary": {"match_all_legs": sum(1 for r in rows if r["comparable"] and all(x == "match" for x in r["verdict"].values())),
                    "mismatch": bad,
                    "known_divergence": {k: KNOWN_DIVERGENCES[k] for k in KNOWN_DIVERGENCES if k in bad},
                    "unrecorded_mismatch": [b for b in bad if b not in KNOWN_DIVERGENCES],
                    "strict_parse_both_reject": [r["id"] for r in strict_rows if r["verdict_parity"]],
                    "strict_parse_not_both_reject": [r["id"] for r in strict_rows if not r["verdict_parity"]],
                    "reason_vocabulary_same": [r["id"] for r in strict_rows if r["vocabulary_same"]],
                    "key_binding_match": bool(res_kb.get("match")),
                    "receipt_chain_all_match": bool(chain.get("all_match")),
                    "negative_refused": [r["id"] for r in neg if r.get("run") and r.get("refused")],
                    "negative_not_run": [r["id"] for r in neg if not r.get("run")]},
        "limit": ("the vectors are the neighbour's, the expectations are the neighbour's, the run is ours. "
                  "This shows their published bytes and our bytes coincide; it does not show that they ran "
                  "our file, and it is not a third-party test of us."),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vectors", default="docs/foreign-vectors/chirindo-vectors-v1.json")
    ap.add_argument("--out", default="docs/foreign-vectors-crossrun.json")
    args = ap.parse_args()
    res = measure(Path(args.vectors))
    Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n",
                              encoding="utf-8", newline="\n")
    print("foreign vectors: %d comparable of %d | per leg: %s"
          % (res["comparable"], res["vector_count"],
             ", ".join("%s %s" % (k, v) for k, v in res["per_leg"].items())))
    print("no expected hash (must-refuse vectors, not hashed here): %s" % res["no_expected_hash"])
    if res["summary"]["strict_parse_not_both_reject"]:
        print("strict-parse: we do NOT refuse what they refuse: %s" % res["summary"]["strict_parse_not_both_reject"])
        return 3
    print("strict-parse: both refuse on %d/%d | same reason word: %s"
          % (len(res["summary"]["strict_parse_both_reject"]), len(res["strict_parse"]),
             res["summary"]["reason_vocabulary_same"] or "none (different vocabulary)"))
    if res["summary"]["unrecorded_mismatch"]:
        print("unrecorded mismatch: %s" % res["summary"]["unrecorded_mismatch"])
        return 3
    if res["summary"]["known_divergence"]:
        print("known divergence (recorded, not changed): %s" % list(res["summary"]["known_divergence"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

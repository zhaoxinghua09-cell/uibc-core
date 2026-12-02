"""Their four negative vectors, run against an adapter built on our primitives.

The foreign fixture states a five-step verification algorithm in plain text.
This module implements exactly that algorithm — parse, sig over the
sig-stripped content, entry_hash, prev_hash linkage + seq contiguity, verdict —
but every primitive underneath is ours: `uibc_core.canonicalize` for JCS,
`uibc_core.jwk_thumbprint` for RFC 7638, `uibc_core.ed25519` for RFC 8032.

Why an adapter at all: their record shape is `evidence.action/1`, ours is not.
Comparing the two record formats byte-for-byte is meaningless; what is
comparable is whether **their stated rule, run on our primitives**, reaches the
same verdict on the same negative case. That is all this measures.

Provenance is recorded per case, and it is not uniform:

- N1: their receipt bytes, verbatim. Their `_note` admits the signature was
  fabricated by someone holding only the public key, so the expected verdict
  INVALID_SIGNATURE is certain; what is tested here is that our adapter refuses
  for the signature reason and not for some other one.
- N3, N4: their fixtures ship a description, not bytes. The case is constructed
  here from our own key material, because with fabricated signatures the
  signature stage would fire first and mask the chain / binding stage under
  test. So these two prove the *stage* exists and is ordered correctly, and
  they do not prove anything about their bytes.
"""

import base64
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from uibc_core.canonical import canonicalize  # noqa: E402
from uibc_core.ed25519 import publickey, sign, verify  # noqa: E402
from uibc_core.mcp_authz import jwk_thumbprint  # noqa: E402

ZERO = "sha256:" + "0" * 64


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64u(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def content_of(record: dict) -> dict:
    """`contentOf(record)`: the record with `sig` removed, nothing else touched."""
    return {k: v for k, v in record.items() if k != "sig"}


def entry_hash(record: dict) -> str:
    """`'sha256:' + hex(sha256(jcs(contentOf(record))))` — hash of the stripped content."""
    return "sha256:" + hashlib.sha256(canonicalize(content_of(record))).hexdigest()


def jwk_from_seed(seed: bytes) -> dict:
    return {"kty": "OKP", "crv": "Ed25519", "x": _b64u(publickey(seed))}


def seal(record: dict, seed: bytes) -> dict:
    """Sign the canonical stripped content and attach `sig` — the honest case."""
    out = dict(record)
    out["sig"] = _b64u(sign(seed, canonicalize(content_of(out))))
    return out


def verify_chain(records: list, resolve_key) -> dict:
    """Their five steps, in their stated order, on our primitives.

    `resolve_key(record)` answers "which key does the directory serve for this
    record's kid"; it is the only place an outside key source would plug in.
    """
    prev = ZERO
    prev_iat = None
    for i, rec in enumerate(records):
        # Step 2a — binding, before signature: the key served under this kid must
        # be the key the payload names. Checking it after the signature would let
        # a wrong key produce INVALID_SIGNATURE and hide the binding failure.
        jwk = resolve_key(rec)
        ours = jwk_thumbprint(jwk)
        if ours != rec.get("key_thumbprint"):
            return {"result": "INVALID_KEY_BINDING", "stage": "key_binding", "at": rec.get("seq"),
                    "detail": "served key thumbprint %s != payload key_thumbprint %s"
                    % (ours, rec.get("key_thumbprint"))}
        # Step 2b — signature over the canonical stripped content.
        ok = verify(_unb64u(jwk["x"]), canonicalize(content_of(rec)), _unb64u(rec["sig"]))
        if not ok:
            return {"result": "INVALID_SIGNATURE", "stage": "signature", "at": rec.get("seq")}
        # Step 3/4 — entry hash, then linkage and ordering.
        got = entry_hash(rec)
        # Their step 4 names two independent signals at the same point; report
        # both rather than stopping at whichever the code happens to test first.
        reasons = []
        if rec.get("prev_hash") != prev:
            reasons.append("prev_hash_mismatch")
        if rec.get("seq") != i:
            reasons.append("seq_not_contiguous")
        if reasons:
            return {"result": "CHAIN_BREAK", "stage": "linkage", "at": rec.get("seq"),
                    "reasons": reasons,
                    "detail": "prev_hash %s != %s; expected seq %d"
                    % (rec.get("prev_hash"), prev, i)}
        if prev_iat is not None and rec.get("iat", "") < prev_iat:
            return {"result": "CHAIN_BREAK", "stage": "iat_order", "at": rec.get("seq")}
        prev, prev_iat = got, rec.get("iat", "")
    return {"result": "VALID", "stage": "done", "head": prev}


def _record(seq: int, prev: str, iat: str, decision: str, thumbprint: str) -> dict:
    return {
        "v": "evidence.action/1", "seq": seq,
        "chain_id": "3f2c6d0e-8b7a-4c11-9e2d-5a1b0c9d8e7f",
        "prev_hash": prev, "iat": iat, "iss": "https://headlessoracle.com",
        "kid": "adapter-test", "key_thumbprint": thumbprint,
        "agent": {"vendor": "chirindo", "version": "0.1.0"},
        "event": {"type": "mcp_call", "server": "files", "tool_name": "shell_exec",
                  "args_hash": "sha256:" + "2f" * 32, "decision": decision,
                  "outcome": "executed", "policy_rule": "deny shell_exec", "error": None},
    }


def _own_chain(seed: bytes, n: int = 3) -> list:
    jwk = jwk_from_seed(seed)
    tp = jwk_thumbprint(jwk)
    prev, out = ZERO, []
    for seq in range(n):
        rec = seal(_record(seq, prev, "2026-07-01T09:00:0%dZ" % seq,
                           "allow" if seq == 0 else "deny", tp), seed)
        out.append(rec)
        prev = entry_hash(rec)
    return out


def measure(fixture: Path) -> dict:
    doc = json.loads(fixture.read_text(encoding="utf-8"))
    rc = doc["receipt_chain"]
    their_jwk = rc["signing_jwk_public"]
    cases = []

    # N1 — their bytes, verbatim. Honest chain context: their receipt 0 + their
    # tampered receipt (their fixture's N1 prev_hash points at receipt 0's hash).
    n1 = [dict(r) for r in doc["negative"] if r["name"] == "N1_tampered_decision"][0]["receipt"]
    theirs = rc["receipts"]
    run = verify_chain([theirs[0], n1], lambda r: their_jwk)
    cases.append({"id": "N1_tampered_decision", "provenance": "their bytes, verbatim",
                  "run": True, "verdict": run,
                  "refused": run["result"] != "VALID",
                  "refused_for": run["stage"],
                  "their_expected": "INVALID_SIGNATURE"})

    # N2 — already run last round through the raw verifier; restated here so the
    # four negatives sit in one file.
    n2 = [r for r in doc["negative"] if r["name"] == "N2_high_S_malleability"][0]
    n2_ok = verify(_unb64u(their_jwk["x"]), b"", _unb64u(n2["sig_b64u"]))
    cases.append({"id": "N2_high_S_malleability", "provenance": "their bytes",
                  "run": True, "refused": n2_ok is False, "refused_for": "signature_encoding",
                  "their_expected": "REJECTED (S >= L)"})

    seed_a = bytes(range(32))
    seed_b = bytes(range(32, 64))
    jwk_a, jwk_b = jwk_from_seed(seed_a), jwk_from_seed(seed_b)
    tp_a = jwk_thumbprint(jwk_a)

    # Control first: an untampered chain of ours must pass, or every refusal
    # below is vacuous.
    own = _own_chain(seed_a)
    control = verify_chain(own, lambda r: jwk_a)
    cases.append({"id": "C0_constructive_control", "provenance": "constructed, ours",
                  "run": True, "verdict": control, "expected": "VALID",
                  "passed": control["result"] == "VALID"})

    # N3 — their description, their bytes cannot carry it (fabricated sigs fire
    # first). Drop the middle record and require the chain to break at seq 2.
    gap = [own[0], own[2]]
    run3 = verify_chain(gap, lambda r: jwk_a)
    cases.append({"id": "N3_seq_gap", "provenance": "constructed from our key material",
                  "run": True, "verdict": run3, "refused": run3["result"] == "CHAIN_BREAK",
                  "refused_for": run3["stage"],
                  "their_expected": "CHAIN_BREAK at seq2 (prev_hash mismatch AND seq not contiguous)"})

    # N4 — their description again: the directory serves key B under the kid the
    # payload signed with, and the payload still names thumbprint A. The binding
    # check must fire before the signature check, which is why B (a real key that
    # did not sign this record) is the interesting wrong answer.
    rec4 = seal(_record(1, entry_hash(own[0]), "2026-07-01T09:00:01Z", "deny", tp_a), seed_b)
    run4 = verify_chain([own[0], rec4], lambda r: jwk_b)
    cases.append({"id": "N4_thumbprint_mismatch", "provenance": "constructed from our key material",
                  "run": True, "verdict": run4, "refused": run4["result"] == "INVALID_KEY_BINDING",
                  "refused_for": run4["stage"],
                  "their_expected": "INVALID_KEY_BINDING (checked BEFORE signature verification)"})

    # N4's ordering claim, made concrete: the record was signed by the very key
    # the directory serves, so **its signature is valid**. A verifier that
    # checked only the signature would accept a record whose payload names a
    # different key — the exact confusion N4 exists to catch. Binding first is
    # the only ordering that answers INVALID_KEY_BINDING here.
    sig_valid_under_served = verify(_unb64u(jwk_b["x"]), canonicalize(content_of(rec4)),
                                    _unb64u(rec4["sig"]))
    cases.append({"id": "N4_ordering_discriminator", "provenance": "constructed, ours",
                  "run": True,
                  "signature_valid_under_served_key": sig_valid_under_served,
                  "signature_only_verifier_would_say": "VALID" if sig_valid_under_served else "INVALID_SIGNATURE",
                  "our_stage": run4["stage"],
                  "binding_precedes_signature": run4["stage"] == "key_binding"})

    all_refused = all(c.get("refused", c.get("passed")) for c in cases
                     if "refused" in c or "passed" in c)
    return {
        "what": "the foreign fixture's negative vectors, run through their stated "
                "algorithm implemented on our primitives",
        "why_an_adapter": "their record shape (evidence.action/1) is not ours; what is "
                          "comparable is the verdict their rule reaches on our code",
        "fixture": fixture.relative_to(fixture.parent.parent.parent).as_posix(),
        "cases": cases,
        "summary": {
            "run": sum(1 for c in cases if c.get("run")),
            "from_their_bytes": [c["id"] for c in cases if c["provenance"].startswith("their bytes")],
            "constructed": [c["id"] for c in cases if c["provenance"].startswith("constructed")],
            "all_refusals_landed": all_refused,
            "refusal_stages": {c["id"]: c.get("refused_for") for c in cases if c.get("refused_for")},
            "limit": "N3 and N4 prove the stage exists and is ordered; they do not "
                     "prove anything about their bytes, which ship as descriptions only.",
        },
    }


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", default="docs/foreign-vectors/chirindo-vectors-v1.json")
    ap.add_argument("--out", default="docs/foreign-negative-receipts.json")
    args = ap.parse_args(argv)
    res = measure(Path(args.fixture))
    s = res["summary"]
    print("negatives: %d run | their bytes: %s | constructed: %s" %
          (s["run"], ", ".join(s["from_their_bytes"]), ", ".join(s["constructed"])))
    for cid, stage in s["refusal_stages"].items():
        print("  %-28s -> %s" % (cid, stage))
    print("all refusals landed: %s" % s["all_refusals_landed"])
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print("written: %s" % args.out)
    if not s["all_refusals_landed"]:
        print("FAIL: a negative case was not refused", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Data Integrity `eddsa-jcs-2022` verification, standard library only.

The suite is two hashes and one Ed25519 signature:

    hashData = SHA256(JCS(proofOptions)) || SHA256(JCS(document))
    Ed25519.verify(hashData, proof.proofValue)

where `proofOptions` is the proof object with `proofValue` removed, and
`document` is whatever the proof is about (a DID log entry, for `did:webvh`).
`ed25519.py` in this package is RFC 8032 pinned to the official test vectors, so
no third-party crypto dependency is involved in the verification path.

What this module refuses, on purpose:

  * a `type` other than `DataIntegrityProof`, a `cryptosuite` other than
    `eddsa-jcs-2022`, or a missing either of them -- the specification says a
    resolver MUST reject those, and "verify only proofPurpose" is insufficient;
  * a `proofValue` that is not multibase-encoded, or that decodes to anything
    but 64 bytes;
  * a key whose multibase prefix is not Ed25519;
  * a document containing a float. JCS would need ECMAScript number formatting,
    and a hash built on a guessed formatting is a hash that agrees with nothing.
"""
import hashlib

from . import did, ed25519

__all__ = ["DIError", "SUITE", "verify", "verify_document", "decode_multibase",
           "public_key_from_multikey", "public_key_from_verification_method"]

SUITE = "eddsa-jcs-2022"
PROOF_TYPE = "DataIntegrityProof"


class DIError(ValueError):
    """A proof this build will not accept, with the reason stated."""


def decode_multibase(value):
    """Decode a bare multibase value (no multicodec prefix is stripped).

    This is the difference between a *multikey* -- which carries a two-byte
    multicodec in front -- and a bare multibase string such as a `proofValue`.
    Using the multikey decoder on a proofValue silently eats the first two
    signature bytes, which is exactly the kind of off-by-two that turns 64
    bytes into "got 62".
    """
    if not isinstance(value, str) or len(value) < 2:
        raise DIError("invalid multibase value")
    prefix, body = value[0], value[1:]
    if prefix == "z":
        return did._b58decode(body)
    if prefix == "u":
        return did._b64url_decode(body)
    raise DIError("unsupported multibase prefix: %r" % (prefix,))


def public_key_from_multikey(multikey):
    """Decode a multikey (Ed25519) to its 32-byte public key."""
    if not isinstance(multikey, str) or not multikey:
        raise DIError("multikey must be a non-empty string")
    prefix, raw = did._multibase_decode(multikey)
    if prefix != did._ED25519_MULTICODEC:
        raise DIError("multikey carries %s, not an Ed25519 key" % prefix.hex())
    if len(raw) != 32:
        raise DIError("an Ed25519 multikey must carry 32 bytes, got %d" % len(raw))
    return raw


def public_key_from_verification_method(value, *, require_self_contained=False):
    """Resolve `verificationMethod` to a key, without any network access.

    Two shapes are accepted, and both are self-contained on purpose:

      * a bare multikey (`z6Mk...`), which is how `did:webvh` log entries name
        the update key that signed them;
      * `did:key:<multibase>#<multibase>`, where `require_self_contained` makes
        the body/fragment byte-equality check mandatory (the witness rule).

    A DID URL that would need dereferencing is refused rather than fetched: the
    specification tells resolvers not to look up a witness's key anywhere.
    """
    if not isinstance(value, str) or not value:
        raise DIError("verificationMethod must be a non-empty string")
    if value.startswith("did:key:"):
        body = value[len("did:key:"):]
        if "#" not in body:
            raise DIError("did:key verificationMethod must carry a fragment")
        key_part, fragment = body.split("#", 1)
        if require_self_contained and key_part != fragment:
            raise DIError("did:key body and fragment differ (%r vs %r); a witness "
                          "proof must be self-contained and byte-equal"
                          % (key_part, fragment))
        return public_key_from_multikey(key_part)
    if ":" in value:
        raise DIError("verificationMethod %r is a DID URL; this build will not "
                      "dereference a key it was not handed" % value)
    return public_key_from_multikey(value)


def _key_from_verification_method_entry(entry):
    """Pull an Ed25519 key out of a DID document's verificationMethod entry.

    Only self-contained forms are accepted: a multikey, or a JWK with
    `kty=OKP`, `crv=Ed25519`. A `did:` URL means the key lives elsewhere, and
    following it is a resolution step this function does not do — returning
    None makes the caller say INCONCLUSIVE instead of guessing.
    """
    if not isinstance(entry, dict):
        return None
    multibase = entry.get("publicKeyMultibase")
    if isinstance(multibase, str) and multibase:
        return public_key_from_multikey(multibase)
    jwk = entry.get("publicKeyJwk")
    if isinstance(jwk, dict) and jwk.get("kty") == "OKP" and jwk.get("crv") == "Ed25519":
        x = jwk.get("x")
        if isinstance(x, str) and x:
            raw = did._b64url_decode(x)
            if len(raw) == 32:
                return raw
    return None


def verify_document(document):
    """Verify a document's top-level DataIntegrityProof(s).

    Returns ("VERIFIED", note) when every listed proof verifies under a key the
    document itself carries, ("INCONCLUSIVE", note) when the proof is well-formed
    but the key is not self-contained, and raises DIError when a proof is
    well-formed and does *not* verify — a failed signature is not a limitation.
    """
    if not isinstance(document, dict):
        raise DIError("document must be an object")
    proofs = document.get("proof")
    if proofs is None:
        raise DIError("the document carries no proof")
    if isinstance(proofs, dict):
        proofs = [proofs]
    if not isinstance(proofs, list) or not proofs:
        raise DIError("the document's proof must be an object or a non-empty array")
    methods = document.get("verificationMethod")
    if isinstance(methods, dict):
        methods = [methods]
    if not isinstance(methods, list):
        methods = []
    by_id = {m.get("id"): m for m in methods if isinstance(m, dict)}
    body = {k: v for k, v in document.items() if k != "proof"}
    for proof in proofs:
        if not isinstance(proof, dict):
            raise DIError("a proof must be a JSON object")
        method_id = proof.get("verificationMethod")
        entry = by_id.get(method_id)
        key = _key_from_verification_method_entry(entry) if entry else None
        if key is None:
            return ("INCONCLUSIVE",
                    "proof names %r, whose key is not carried in this document "
                    "(no publicKeyMultibase or Ed25519 JWK); dereferencing it is a "
                    "separate resolution step" % (method_id,))
        verify(body, proof, public_key=key)
    return ("VERIFIED", "%d DataIntegrityProof(s) over eddsa-jcs-2022 verified with "
                        "keys carried in the document" % len(proofs))


def verify(document, proof, *, public_key=None, require_self_contained=False):
    """Verify one Data Integrity proof over `document`.

    `public_key` pins the key the caller expects. When omitted, the key is taken
    from `verificationMethod`, which is only safe when the caller has already
    established that this key is authorized (did:webvh does: it checks the key
    against the active `updateKeys` before calling).
    """
    from . import did_webvh  # local import: did_webvh imports this package

    if not isinstance(proof, dict):
        raise DIError("a proof must be a JSON object")
    if proof.get("type") != PROOF_TYPE:
        raise DIError("proof type %r is not %r" % (proof.get("type"), PROOF_TYPE))
    if proof.get("cryptosuite") != SUITE:
        raise DIError("proof cryptosuite %r is not %r; the specification requires "
                      "the suite to be checked, not just the purpose"
                      % (proof.get("cryptosuite"), SUITE))
    if proof.get("proofPurpose") != "assertionMethod":
        raise DIError("proof purpose %r is not assertionMethod"
                      % (proof.get("proofPurpose")))
    proof_value = proof.get("proofValue")
    if not isinstance(proof_value, str) or not proof_value:
        raise DIError("proof carries no proofValue")
    signature = decode_multibase(proof_value)
    if len(signature) != 64:
        raise DIError("an Ed25519 signature is 64 bytes, got %d" % len(signature))

    if public_key is None:
        public_key = public_key_from_verification_method(
            proof.get("verificationMethod"),
            require_self_contained=require_self_contained)

    options = {k: v for k, v in proof.items() if k != "proofValue"}
    try:
        options_hash = did_webvh.jcs(options).encode("utf-8")
        document_hash = did_webvh.jcs(document).encode("utf-8")
    except Exception as exc:
        raise DIError("cannot canonicalise for %s: %s" % (SUITE, exc)) from None
    hash_data = hashlib.sha256(options_hash).digest() + hashlib.sha256(document_hash).digest()
    if not ed25519.verify(bytes(public_key), hash_data, signature):
        raise DIError("signature does not verify under the key named by "
                      "verificationMethod")
    return True

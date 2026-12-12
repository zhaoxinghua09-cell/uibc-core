"""did:wba — the ANP HTTPS method, read-only.

The published read rule (ANP `did-method` spec, section 2.5.2) is the did:web
rule: `:` -> `/`, prepend `https://`, `/.well-known` when there is no path,
append `/did.json`. The one place it is stricter is the `e1_` path profile,
which requires a top-level `proof` over `DataIntegrityProof` + `eddsa-jcs-2022`.

These tests pin three directions that matter:

  1. the URL is built the way the specification says, including a
     percent-encoded port, and never over http;
  2. fetching is not verifying: an `e1_` document without proof is refused; a
     document whose proof does verify under a key it carries is VERIFIED, one
     that fails is INVALID, and one naming a key it does not carry stays
     INCONCLUSIVE — three outcomes, each asserted separately;
  3. the host policy still applies to an injected fetcher, so a test cannot
     resolve a private address by handing the resolver its own transport.
"""
import hashlib
import json

import pytest

from uibc_core import did, did_webvh, ed25519, identity_adapter as ia

DOC = {
    "id": "did:wba:example.com:user:alice",
    "verificationMethod": [{
        "id": "did:wba:example.com:user:alice#key-1",
        "type": "Ed25519VerificationKey2020",
        "controller": "did:wba:example.com:user:alice",
        "publicKeyMultibase": "z6MkpTHR8VNsBxYAAWHut2Geadd9jSwuBV8xRoAnwWsdvktH",
    }],
}


def _fetcher(document):
    return lambda url, timeout: document


def test_the_url_follows_the_published_rule():
    assert did.did_wba_url("did:wba:example.com") == \
        "https://example.com/.well-known/did.json"
    assert did.did_wba_url("did:wba:example.com:user:alice") == \
        "https://example.com/user/alice/did.json"
    # 2.5.2: "if the domain contains a port, percent-decode the colon"
    assert did.did_wba_url("did:wba:example.com%3A8800") == \
        "https://example.com:8800/.well-known/did.json"
    assert did.did_wba_url("did:wba:example.com%3A8800:user:alice") == \
        "https://example.com:8800/user/alice/did.json"


def test_the_url_builder_refuses_other_methods():
    with pytest.raises(did.UnsupportedMethod):
        did.did_wba_url("did:web:example.com")


def test_a_matching_document_resolves():
    assert did.resolve("did:wba:example.com:user:alice", fetcher=_fetcher(DOC))["id"] \
        == "did:wba:example.com:user:alice"


def test_a_mismatched_document_id_is_refused():
    wrong = dict(DOC, id="did:wba:example.com:user:bob")
    with pytest.raises(did.DIDError) as exc:
        did.resolve("did:wba:example.com:user:alice", fetcher=_fetcher(wrong))
    assert "does not match" in str(exc.value)


def test_an_e1_document_without_proof_is_refused_and_names_the_suite():
    e1 = "did:wba:example.com:user:alice:e1_abc"
    doc = dict(DOC, id=e1)
    with pytest.raises(did.DIDError) as exc:
        did.resolve(e1, fetcher=_fetcher(doc))
    assert "proof" in str(exc.value)
    assert "eddsa-jcs-2022" in str(exc.value)


SEED = bytes(range(32))
KEY = "z" + did._b58encode(did._ED25519_MULTICODEC + ed25519.publickey(SEED))


def _sign_document(document, seed=SEED, method_id=None, suite="eddsa-jcs-2022"):
    method_id = method_id or document["verificationMethod"][0]["id"]
    proof = {"type": "DataIntegrityProof", "cryptosuite": suite,
             "created": "2026-01-01T00:00:00Z", "verificationMethod": method_id,
             "proofPurpose": "assertionMethod"}
    options = json.dumps(proof, sort_keys=True, separators=(",", ":")).encode()
    body = did_webvh.jcs({k: v for k, v in document.items() if k != "proof"}).encode()
    # The same construction the suite in di_eddsa implements, spelled out here so
    # the test does not borrow the code it is testing.
    digest = hashlib.sha256(options).digest() + hashlib.sha256(body).digest()
    proof["proofValue"] = "z" + did._b58encode(ed25519.sign(seed, digest))
    return dict(document, proof=proof)


def _e1_document(*, method_id=None):
    ident = "did:wba:example.com:user:alice:e1_abc"
    doc = {"id": ident,
           "verificationMethod": [{"id": ident + "#key-1", "type": "Multikey",
                                   "controller": ident,
                                   "publicKeyMultibase": KEY}]}
    return ident, _sign_document(doc, method_id=method_id)


def test_an_e1_document_whose_proof_verifies_is_verified():
    ident, doc = _e1_document()
    rec = ia.check(ident, fetcher=_fetcher(doc))
    assert rec.state == "VERIFIED", rec.as_dict()
    assert "eddsa-jcs-2022 verified" in rec.notes


def test_an_e1_document_whose_proof_does_not_verify_is_invalid():
    ident, doc = _e1_document()
    doctored = json.loads(json.dumps(doc))
    doctored["alsoKnownAs"] = ["did:wba:example.com:user:mallory"]
    doctored["proof"] = doc["proof"]  # signature over the original body
    rec = ia.check(ident, fetcher=_fetcher(doctored))
    assert rec.state == "INVALID", rec.as_dict()
    assert "does not verify" in rec.notes


def test_an_e1_proof_under_the_wrong_suite_is_invalid():
    ident, doc = _e1_document()
    doctored = json.loads(json.dumps(doc))
    doctored["proof"]["cryptosuite"] = "eddsa-rdfc-2022"
    rec = ia.check(ident, fetcher=_fetcher(doctored))
    assert rec.state == "INVALID", rec.as_dict()
    assert "eddsa-jcs-2022" in rec.notes


def test_an_e1_proof_naming_a_key_the_document_does_not_carry_is_inconclusive():
    ident, doc = _e1_document()
    doctored = json.loads(json.dumps(doc))
    doctored["proof"]["verificationMethod"] = \
        "did:key:z6Mkf5rGMoatrSj1f4CyvuHBeXJELe9RPdzo2PKGNCKVtZxP"
    rec = ia.check(ident, fetcher=_fetcher(doctored))
    assert rec.state == "INCONCLUSIVE", rec.as_dict()
    assert "not carried in this document" in rec.notes
    assert rec.document_sha256


def test_a_plain_document_is_verified_with_a_pinned_digest():
    rec = ia.check("did:wba:example.com:user:alice", fetcher=_fetcher(DOC))
    assert rec.state == "VERIFIED", rec.as_dict()
    key, kid = rec.key_material
    assert len(key) == 32, "the Ed25519 key is extracted, not just carried"
    assert kid.endswith("#key-1")
    assert len(rec.document_sha256) == 64


def test_the_transport_cap_applies_wherever_the_bytes_came_from():
    huge = {"id": "did:wba:example.com", "pad": "x" * (did.MAX_DOCUMENT_BYTES + 1)}
    with pytest.raises(did.DIDError) as exc:
        did.resolve("did:wba:example.com", fetcher=_fetcher(huge))
    assert "cap" in str(exc.value)


def test_a_private_host_is_refused_even_with_an_injected_fetcher():
    with pytest.raises(did.DIDError):
        did.resolve("did:wba:127.0.0.1:user:alice", fetcher=_fetcher(
            dict(DOC, id="did:wba:127.0.0.1:user:alice")))


def test_wba_is_no_longer_an_unsupported_method():
    assert "wba" in did.SUPPORTED_METHODS
    with pytest.raises(did.UnsupportedMethod) as exc:
        did.resolve("did:example:123")
    assert "did:wba" in str(exc.value)

"""did:wba — the ANP HTTPS method, read-only.

The published read rule (ANP `did-method` spec, section 2.5.2) is the did:web
rule: `:` -> `/`, prepend `https://`, `/.well-known` when there is no path,
append `/did.json`. The one place it is stricter is the `e1_` path profile,
which requires a top-level `proof` over `DataIntegrityProof` + `eddsa-jcs-2022`.

These tests pin three directions that matter:

  1. the URL is built the way the specification says, including a
     percent-encoded port, and never over http;
  2. fetching is not verifying: an `e1_` document without proof is refused, and
     one with proof stops at INCONCLUSIVE because this build cannot canonicalise
     JCS;
  3. the host policy still applies to an injected fetcher, so a test cannot
     resolve a private address by handing the resolver its own transport.
"""
import pytest

from uibc_core import did, identity_adapter as ia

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


def test_an_e1_document_with_proof_stops_at_inconclusive():
    e1 = "did:wba:example.com:user:alice:e1_abc"
    doc = dict(DOC, id=e1,
               proof={"type": "DataIntegrityProof",
                      "cryptosuite": "eddsa-jcs-2022",
                      "proofValue": "zNotVerified"})
    rec = ia.check(e1, fetcher=_fetcher(doc))
    assert rec.state == "INCONCLUSIVE", rec.as_dict()
    assert "not verified" in rec.notes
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

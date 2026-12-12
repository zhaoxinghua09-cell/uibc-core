"""did:webvh — the hash-chained log, verified structure by structure.

The load-bearing test here is `test_the_specifications_own_entry_hash_vector`:
the DIF v1.0 specification prints a preliminary entry and the entryHash it must
produce (`QmQ6FJ4fk2xheSSQoEjVpTgx9AQPKhJgtR9hn1nr4EeCrZ`). If this build's
RFC 8785 canonicalisation, multihash prefix or base58btc encoding were off by
anything, that vector would not reproduce — which is the difference between
"we implemented JCS" and "we implemented something that looks like JCS".

The rest pins the rules that make the log a ledger rather than a list: numbering
without gaps, one dash, strictly increasing UTC times, an SCID that hashes back
to the inception event, and pre-rotation that cannot be inherited away.

What these tests do not show: that any signature verifies. This build has no
eddsa-jcs-2022 signing path, so `verify_log()` reports `signatures_verified=False`
and the adapter stops at INCONCLUSIVE. That limit is asserted, not described.
"""
import copy
import json

import pytest

from uibc_core import did, did_webvh, identity_adapter as ia

# The vector printed in DIF did:webvh v1.0, "Entry Hash Generation".
VECTOR_ENTRY = {
    "versionId": "QmdmPkUdYzbr9txmx8gM2rsHPgr5L6m3gHjJGAf4vUFoGE",
    "versionTime": "2025-04-01T17:39:50Z",
    "parameters": {
        "witness": {"threshold": 2, "witnesses": [
            {"id": "did:key:z6Mkkc51mg2vpQzKWAbWQZupeGYhowaBjYkmvcKMTqteqHB4", "weight": 1},
            {"id": "did:key:z6MkuDdJdKLCgwZuQuEi9xG6LVgJJ9Tebr74CXPYPSumqgJs", "weight": 1},
            {"id": "did:key:z6MkoSWmQyp4fTk4ZQy4KUsss9dFX51XfEUzKKKj1J1JUsrF", "weight": 1},
        ]},
        "updateKeys": ["z6MkgzBDcBFV3sk4ypPE5YXMZHmS213A3HpYY2LmcVKV15jr"],
        "nextKeyHashes": ["QmZreDcjvWEpyRFznQeExWNCsvMLk5i59AcRJJuQC8UodJ"],
        "method": "did:webvh:0.5",
        "scid": "QmdmPkUdYzbr9txmx8gM2rsHPgr5L6m3gHjJGAf4vUFoGE",
    },
    "state": {"@context": ["https://www.w3.org/ns/did/v1"],
              "id": "did:webvh:QmdmPkUdYzbr9txmx8gM2rsHPgr5L6m3gHjJGAf4vUFoGE:domain.example"},
}


def test_the_specifications_own_entry_hash_vector():
    assert did_webvh.entry_hash(VECTOR_ENTRY, VECTOR_ENTRY["versionId"]) == \
        "QmQ6FJ4fk2xheSSQoEjVpTgx9AQPKhJgtR9hn1nr4EeCrZ"


def test_jcs_sorts_and_escapes_the_way_a_hash_depends_on():
    assert did_webvh.jcs({"b": 1, "a": [True, None, "x\ny"], "c": '"q"'}) == \
        '{"a":[true,null,"x\\ny"],"b":1,"c":"\\"q\\""}'
    with pytest.raises(did_webvh.JCSError):
        did_webvh.jcs({"n": 1.5})
    with pytest.raises(did_webvh.JCSError):
        did_webvh.jcs({1: "x"})


# --------------------------------------------------------------------------- #
# A log this repository can build without signing it
# --------------------------------------------------------------------------- #
KEY_1 = "z6MkgzBDcBFV3sk4ypPE5YXMZHmS213A3HpYY2LmcVKV15jr"
KEY_2 = "z6MkuDdJdKLCgwZuQuEi9xG6LVgJJ9Tebr74CXPYPSumqgJs"


def _inception(*, update_keys=(KEY_1,), next_key_hashes=(), time="2026-01-01T00:00:00Z"):
    entry = {
        "versionId": "{SCID}",
        "versionTime": time,
        "parameters": {
            "scid": "{SCID}",
            "updateKeys": list(update_keys),
            "nextKeyHashes": [did_webvh._hash_multikey(k) for k in next_key_hashes],
            "method": "did:webvh:1.0",
        },
        "state": {"@context": ["https://www.w3.org/ns/did/v1"],
                  "id": "did:webvh:{SCID}:example.com",
                  "verificationMethod": [{"id": "did:webvh:{SCID}:example.com#key-1",
                                          "type": "Multikey",
                                          "controller": "did:webvh:{SCID}:example.com",
                                          "publicKeyMultibase": KEY_1}]},
    }
    scid = did_webvh.scid_of(entry)
    text = json.dumps(entry).replace("{SCID}", scid)
    sealed = json.loads(text)
    sealed["versionId"] = "1-" + did_webvh.entry_hash(sealed, scid)
    return scid, sealed


def _extend(scid, previous, *, entry_number, time, update_keys=None, next=None,
            state_id=None):
    entry = {
        "versionId": "0-placeholder",
        "versionTime": time,
        "parameters": {},
        "state": {"@context": ["https://www.w3.org/ns/did/v1"],
                  "id": state_id or ("did:webvh:%s:example.com" % scid),
                  "verificationMethod": [{"id": (state_id or "did:webvh:%s:example.com" % scid) + "#key-1",
                                          "type": "Multikey",
                                          "controller": state_id or ("did:webvh:%s:example.com" % scid),
                                          "publicKeyMultibase": KEY_1}]},
    }
    if update_keys is not None:
        entry["parameters"]["updateKeys"] = list(update_keys)
    if next is not None:
        entry["parameters"]["nextKeyHashes"] = [did_webvh._hash_multikey(k) for k in next]
    entry["versionId"] = "%d-%s" % (entry_number,
                                    did_webvh.entry_hash(entry, previous["versionId"]))
    return entry


def _log(*entries):
    return "\n".join(json.dumps(e) for e in entries) + "\n"


def _valid_two_entry_log():
    scid, first = _inception()
    second = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z")
    return scid, [first, second]


def test_a_two_version_log_verifies_and_returns_the_latest_state():
    scid, entries = _valid_two_entry_log()
    result = did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid)
    assert result["versions"] == 2
    assert result["document"]["id"] == "did:webvh:%s:example.com" % scid
    assert result["latest"]["versionId"].startswith("2-")
    assert result["signatures_verified"] is False
    assert "eddsa-jcs-2022" in " ".join(result["unverified"])


def test_a_rewritten_inception_event_does_not_move_the_did():
    """A self-consistent log for a different inception is not this DID's log.

    Rewriting one field of a published entry breaks its hash, which the chain
    check catches. The harder case is an attacker who rewrites the whole log so
    every hash agrees: then only the SCID recomputation and the DID string stand
    between them and a forged history. This test is the second case.
    """
    scid_a, _ = _inception()
    scid_b, first_b = _inception(update_keys=(KEY_2,))
    assert scid_a != scid_b
    # First link: the predecessor of a first entry is the SCID, so claiming a
    # different DID breaks the hash before the SCID comparison is even reached.
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first_b), "did:webvh:%s:example.com" % scid_a)
    assert "entryHash mismatch" in str(exc.value)
    assert "chained" in str(exc.value)

    # Second link: an attacker who recomputes the hash against the claimed DID
    # still has to make the `scid` parameter agree with the identifier.
    relinked = dict(first_b)
    relinked["versionId"] = "1-" + did_webvh.entry_hash(relinked, scid_a)
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(relinked), "did:webvh:%s:example.com" % scid_a)
    # Either the `scid` parameter or every `state.id` gives the forgery away;
    # both say the same thing, and the order they fire in is an implementation
    # detail rather than a claim, so the test accepts either.
    assert ("is not the one the DID names" in str(exc.value)
            or "does not carry the SCID" in str(exc.value))


def test_a_tampered_entry_hash_is_named_as_a_chain_break():
    scid, entries = _valid_two_entry_log()
    altered = copy.deepcopy(entries)
    altered[1]["versionId"] = altered[1]["versionId"][:-1] + "2"
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(*altered), "did:webvh:%s:example.com" % scid)
    assert "entryHash mismatch" in str(exc.value)
    assert "chained" in str(exc.value)


def test_a_version_gap_terminates_resolution():
    scid, first = _inception()
    skipped = _extend(scid, first, entry_number=3, time="2026-01-02T00:00:00Z")
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, skipped), "did:webvh:%s:example.com" % scid)
    assert "consecutive" in str(exc.value)


def test_two_dashes_are_refused():
    scid, first = _inception()
    second = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z")
    second["versionId"] = second["versionId"].replace("-", "--", 1)
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, second), "did:webvh:%s:example.com" % scid)
    assert "exactly one dash" in str(exc.value)


def test_version_time_must_be_utc_strictly_increasing_and_not_future():
    scid, first = _inception()
    not_utc = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00+01:00")
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, not_utc), "did:webvh:%s:example.com" % scid)
    assert "explicit Z" in str(exc.value)

    scid, first = _inception()
    same = _extend(scid, first, entry_number=2, time="2026-01-01T00:00:00Z")
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, same), "did:webvh:%s:example.com" % scid)
    assert "strictly after" in str(exc.value)

    scid, first = _inception(time="2099-01-01T00:00:00Z")
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first), "did:webvh:%s:example.com" % scid)
    assert "future" in str(exc.value)


def test_every_entrys_state_id_is_checked_against_the_scid():
    scid, first = _inception()
    other = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z",
                    state_id="did:webvh:QmQ6FJ4fk2xheSSQoEjVpTgx9AQPKhJgtR9hn1nr4EeCrZ:example.com")
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, other), "did:webvh:%s:example.com" % scid)
    assert "does not carry the SCID" in str(exc.value)


def test_pre_rotation_cannot_be_inherited_away():
    scid, first = _inception(next_key_hashes=(KEY_2,))
    # Ending the commitment is allowed, but both properties must still be
    # written down: an empty list is a statement, an omission is a bypass.
    ending = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z",
                     update_keys=(KEY_2,), next=())
    did_webvh.verify_log(_log(first, ending), "did:webvh:%s:example.com" % scid)

    scid, first = _inception(next_key_hashes=(KEY_2,))
    omitted = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z")
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, omitted), "did:webvh:%s:example.com" % scid)
    assert "omits updateKeys" in str(exc.value)
    assert "commitment" in str(exc.value)


def test_a_new_update_key_must_hash_into_the_previous_commitment():
    scid, first = _inception(next_key_hashes=(KEY_2,))
    uncommitted = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z",
                          update_keys=(KEY_1,), next=())
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, uncommitted), "did:webvh:%s:example.com" % scid)
    assert "not in the previous entry's nextKeyHashes" in str(exc.value)

    scid, first = _inception(next_key_hashes=(KEY_2,))
    committed = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z",
                        update_keys=(KEY_2,), next=())
    did_webvh.verify_log(_log(first, committed), "did:webvh:%s:example.com" % scid)


def test_the_url_is_the_did_web_url_with_jsonl():
    assert did.did_webvh_url("did:webvh:%s:example.com" % ("Qm" + "1" * 44)) == \
        "https://example.com/.well-known/did.jsonl"
    assert did.did_webvh_url("did:webvh:%s:example.com:agents:alice" % ("Qm" + "1" * 44)) == \
        "https://example.com/agents/alice/did.jsonl"


def test_resolve_returns_the_document_through_the_did_layer():
    scid, entries = _valid_two_entry_log()
    doc = did.resolve("did:webvh:%s:example.com" % scid,
                      fetcher=lambda url, timeout: _log(*entries))
    assert doc["id"] == "did:webvh:%s:example.com" % scid


def test_a_private_host_is_refused_even_with_a_fetcher():
    scid, entries = _valid_two_entry_log()
    with pytest.raises(did.DIDError):
        did.resolve("did:webvh:%s:127.0.0.1" % scid,
                    fetcher=lambda url, timeout: _log(*entries))


def test_the_adapter_reports_inconclusive_not_verified():
    scid, entries = _valid_two_entry_log()
    rec = ia.check("did:webvh:%s:example.com" % scid,
                   fetcher=lambda url, timeout: _log(*entries))
    assert rec.state == "INCONCLUSIVE", rec.as_dict()
    assert "NOT verified" in rec.notes
    assert "eddsa-jcs-2022" in rec.notes

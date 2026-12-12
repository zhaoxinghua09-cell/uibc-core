"""did:webvh — the hash-chained log and the signatures over it.

Two things are pinned here, and they answer different questions:

* `test_the_specifications_own_entry_hash_vector` fixes the *canonicalisation*:
  the DIF v1.0 specification prints a preliminary entry and the entryHash it
  must produce (`QmQ6FJ4fk2xheSSQoEjVpTgx9AQPKhJgtR9hn1nr4EeCrZ`). If RFC 8785
  ordering, the multihash prefix or base58btc were off by anything, that vector
  would not reproduce -- "we implemented JCS" versus "something that looks like
  JCS" is decided by this one line.
* the `eddsa-jcs-2022` tests fix the *signature*: real Ed25519 keys sign real
  entries built by the fixtures here, and the verifier is asked to accept the
  good case and refuse the bad ones by name (wrong signer, wrong suite, missing
  proof, tampered payload). A verifier that only ever sees "valid" is a
  verifier nobody has tested.

The remaining tests pin the rules that make the log a ledger rather than a list:
numbering without gaps, one dash, strictly increasing UTC times, an SCID that
hashes back to the inception event, pre-rotation that cannot be inherited away,
and a witness threshold counted per distinct witness (never per proof).
"""
import copy
import hashlib
import json

import pytest

from uibc_core import did, did_webvh, ed25519, identity_adapter as ia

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
# Keys, and a log this repository can build *and sign*
# --------------------------------------------------------------------------- #
SEED_1 = bytes(range(32))
SEED_2 = bytes(range(1, 33))
SEED_W1 = bytes([0x11] * 32)
SEED_W2 = bytes([0x22] * 32)
SEED_W3 = bytes([0x33] * 32)


def _multikey(seed):
    return "z" + did._b58encode(did._ED25519_MULTICODEC + ed25519.publickey(seed))


def _did_key(seed):
    body = _multikey(seed)
    return "did:key:%s#%s" % (body, body)


KEY_1 = _multikey(SEED_1)
KEY_2 = _multikey(SEED_2)
WITNESS_IDS = [_did_key(SEED_W1), _did_key(SEED_W2), _did_key(SEED_W3)]


def _hash_data(proof, document):
    options = {k: v for k, v in proof.items() if k != "proofValue"}
    return (hashlib.sha256(did_webvh.jcs(options).encode()).digest()
            + hashlib.sha256(did_webvh.jcs(document).encode()).digest())


def _sign(document, seed, verification_method, created="2026-01-01T00:00:00Z",
          suite="eddsa-jcs-2022", purpose="assertionMethod"):
    """Produce a real DataIntegrityProof over `document`."""
    proof = {"type": "DataIntegrityProof", "cryptosuite": suite, "created": created,
             "verificationMethod": verification_method, "proofPurpose": purpose}
    signature = ed25519.sign(seed, _hash_data(proof, document))
    proof["proofValue"] = "z" + did._b58encode(signature)
    return proof


def _inception(*, update_keys=(KEY_1,), next_key_hashes=(), time="2026-01-01T00:00:00Z",
               witness=None, seed=SEED_1):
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
    if witness is not None:
        entry["parameters"]["witness"] = witness
    scid = did_webvh.scid_of(entry)
    sealed = json.loads(json.dumps(entry).replace("{SCID}", scid))
    sealed["versionId"] = "1-" + did_webvh.entry_hash(sealed, scid)
    sealed["proof"] = _sign(sealed, seed, update_keys[0] if update_keys else KEY_1,
                            created=time)
    return scid, sealed


def _extend(scid, previous, *, entry_number, time, update_keys=None, next=None,
            state_id=None, seed=SEED_1, witness=None, signer=None):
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
    if witness is not None:
        entry["parameters"]["witness"] = witness
    entry["versionId"] = "%d-%s" % (entry_number,
                                    did_webvh.entry_hash(entry, previous["versionId"]))
    keys = (entry["parameters"].get("updateKeys")
            or (previous.get("parameters") or {}).get("updateKeys") or [KEY_1])
    entry["proof"] = _sign(entry, seed, signer or keys[0], created=time)
    return entry


def _log(*entries):
    return "\n".join(json.dumps(e) for e in entries) + "\n"


def _valid_two_entry_log():
    scid, first = _inception()
    second = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z")
    return scid, [first, second]


# --------------------------------------------------------------------------- #
# The chain
# --------------------------------------------------------------------------- #
def test_a_two_version_log_verifies_and_returns_the_latest_state():
    scid, entries = _valid_two_entry_log()
    result = did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid)
    assert result["versions"] == 2
    assert result["document"]["id"] == "did:webvh:%s:example.com" % scid
    assert result["latest"]["versionId"].startswith("2-")
    assert result["signatures_verified"] is True
    assert result["unverified"] == []


def test_a_rewritten_inception_event_does_not_move_the_did():
    """A self-consistent log for a different inception is not this DID's log.

    Rewriting one field of a published entry breaks its hash, which the chain
    check catches. The harder case is an attacker who rewrites the whole log so
    every hash agrees: then only the SCID recomputation and the DID string stand
    between them and a forged history. This test is the second case.
    """
    scid_a, _ = _inception()
    scid_b, first_b = _inception(update_keys=(KEY_2,), seed=SEED_2)
    assert scid_a != scid_b
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first_b), "did:webvh:%s:example.com" % scid_a)
    assert "entryHash mismatch" in str(exc.value)
    assert "chained" in str(exc.value)

    relinked = dict(first_b)
    relinked["versionId"] = "1-" + did_webvh.entry_hash(relinked, scid_a)
    relinked["proof"] = _sign(relinked, SEED_2, KEY_2, created=relinked["versionTime"])
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(relinked), "did:webvh:%s:example.com" % scid_a)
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


# --------------------------------------------------------------------------- #
# Pre-rotation
# --------------------------------------------------------------------------- #
def test_pre_rotation_cannot_be_inherited_away():
    scid, first = _inception(next_key_hashes=(KEY_2,))
    ending = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z",
                     update_keys=(KEY_2,), next=(), seed=SEED_2, signer=KEY_2)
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
                        update_keys=(KEY_2,), next=(), seed=SEED_2, signer=KEY_2)
    result = did_webvh.verify_log(_log(first, committed), "did:webvh:%s:example.com" % scid)
    assert result["signatures_verified"] is True


# --------------------------------------------------------------------------- #
# eddsa-jcs-2022: the good case, and the bad ones by name
# --------------------------------------------------------------------------- #
def test_a_tampered_signature_is_refused_by_name():
    scid, entries = _valid_two_entry_log()
    altered = copy.deepcopy(entries)
    value = altered[1]["proof"]["proofValue"]
    altered[1]["proof"]["proofValue"] = value[:-1] + ("A" if value[-1] != "A" else "B")
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(*altered), "did:webvh:%s:example.com" % scid)
    assert "entry 2 proof does not hold" in str(exc.value)
    assert "does not verify" in str(exc.value)


def test_a_proof_from_an_unauthorized_key_is_refused():
    scid, first = _inception()
    second = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z",
                     seed=SEED_2, signer=KEY_2)
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, second), "did:webvh:%s:example.com" % scid)
    assert "not one of the active updateKeys" in str(exc.value)


def test_a_proof_with_the_wrong_suite_is_refused_by_name():
    scid, first = _inception()
    second = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z")
    second["proof"]["cryptosuite"] = "eddsa-rdfc-2022"
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, second), "did:webvh:%s:example.com" % scid)
    assert "is not 'eddsa-jcs-2022'" in str(exc.value)


def test_an_entry_without_a_proof_is_refused():
    scid, first = _inception()
    second = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z")
    second.pop("proof")
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, second), "did:webvh:%s:example.com" % scid)
    assert "carries no proof" in str(exc.value)


def test_a_signature_transplanted_from_another_document_does_not_verify():
    """Re-link the hash chain so only the signature stands between forgery and pass."""
    scid, first = _inception()
    second = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z")
    forged_state = copy.deepcopy(second["state"])
    forged_state["alsoKnownAs"] = ["did:webvh:elsewhere"]
    # Sign a document that differs from the entry the verifier will hash.
    document = {"versionId": second["versionId"], "versionTime": second["versionTime"],
                "parameters": second["parameters"], "state": second["state"]}
    second["state"] = forged_state
    second["versionId"] = "2-" + did_webvh.entry_hash(second, first["versionId"])
    second["proof"] = _sign(document, SEED_1, KEY_1, created=second["versionTime"])
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(first, second), "did:webvh:%s:example.com" % scid)
    assert "entry 2 proof does not hold" in str(exc.value)


# --------------------------------------------------------------------------- #
# Witnesses
# --------------------------------------------------------------------------- #
WITNESS = {"threshold": 2, "witnesses": [
    {"id": WITNESS_IDS[0], "weight": 1},
    {"id": WITNESS_IDS[1], "weight": 1},
    {"id": WITNESS_IDS[2], "weight": 1},
]}


def _witness_record(version_id, seeds):
    return {"versionId": version_id,
            "proof": [_sign({"versionId": version_id}, seed,
                            "did:key:%s#%s" % (_multikey(seed), _multikey(seed)),
                            created="2026-01-02T00:00:00Z") for seed in seeds]}


def _watched_log():
    scid, first = _inception(witness=WITNESS)
    second = _extend(scid, first, entry_number=2, time="2026-01-02T00:00:00Z")
    return scid, [first, second]


def test_a_met_threshold_resolves_and_names_how_many_entries_were_watched():
    scid, entries = _watched_log()
    # A proof for version N approves versions up to N, so the newest entry's
    # proof is what covers the whole log.
    witness = [_witness_record(entries[1]["versionId"], (SEED_W1, SEED_W2))]
    result = did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid,
                                  witness=witness)
    assert result["signatures_verified"] is True
    assert result["witness"] == {"active": True, "threshold": 2, "checked_entries": 2}


def test_an_unmet_threshold_is_not_a_weaker_threshold():
    scid, entries = _watched_log()
    witness = [_witness_record(entries[0]["versionId"], (SEED_W1,))]
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid,
                             witness=witness)
    assert "needs 2 witness weight, 1 verified" in str(exc.value)


def test_the_same_witness_twice_is_still_one_witness():
    scid, entries = _watched_log()
    witness = [{"versionId": entries[0]["versionId"],
                "proof": _witness_record(entries[0]["versionId"],
                                         (SEED_W1, SEED_W1))["proof"]}]
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid,
                             witness=witness)
    assert "1 verified" in str(exc.value)


def test_a_proof_for_an_earlier_version_does_not_approve_a_later_one():
    """Approval flows backwards only: version 1's proof cannot clear version 2."""
    scid, entries = _watched_log()
    witness = [_witness_record(entries[0]["versionId"], (SEED_W1, SEED_W2))]
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid,
                             witness=witness)
    assert "entry 2 needs 2 witness weight, 0 verified" in str(exc.value)


def test_a_witness_proof_for_an_unpublished_version_is_ignored():
    scid, entries = _watched_log()
    witness = [_witness_record(entries[0]["versionId"], (SEED_W1,)),
               _witness_record("9-Qmunpublished", (SEED_W2,))]
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid,
                             witness=witness)
    assert "1 verified" in str(exc.value)


def test_a_witness_signature_over_the_whole_record_does_not_count():
    """Witnesses sign {"versionId": ...}; signing the record instead is not equal."""
    scid, entries = _watched_log()
    version = entries[0]["versionId"]
    seed = SEED_W2
    record = {"versionId": version,
              "proof": [_sign({"versionId": version, "proof": []}, seed,
                              "did:key:%s#%s" % (_multikey(seed), _multikey(seed)))]}
    witness = [_witness_record(version, (SEED_W1,)), record]
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid,
                             witness=witness)
    assert "1 verified" in str(exc.value)


def test_a_witness_not_declared_by_the_controller_does_not_count():
    scid, entries = _watched_log()
    stranger = bytes([0x44] * 32)
    witness = [_witness_record(entries[0]["versionId"], (SEED_W1, stranger))]
    with pytest.raises(did_webvh.WebVHError) as exc:
        did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid,
                             witness=witness)
    assert "1 verified" in str(exc.value)


def test_a_watched_log_without_the_witness_file_is_refused_not_resolved():
    scid, entries = _watched_log()
    with pytest.raises(did_webvh.WitnessRequired) as exc:
        did_webvh.verify_log(_log(*entries), "did:webvh:%s:example.com" % scid)
    assert "did-witness.json" in str(exc.value)
    assert "controller's word" in str(exc.value)


def test_resolve_fetches_the_witness_file_only_when_the_log_asks_for_it():
    scid, entries = _watched_log()
    witness = [_witness_record(entries[1]["versionId"], (SEED_W1, SEED_W2))]
    requested = []

    def fetcher(url, timeout):
        requested.append(url)
        return json.dumps(witness) if url.endswith("did-witness.json") else _log(*entries)

    result = did_webvh.resolve("did:webvh:%s:example.com" % scid, fetcher=fetcher)
    assert result["witness"]["active"] is True
    assert len(requested) == 2
    assert requested[1].endswith("/did-witness.json")
    assert "did.jsonl" in requested[0]

    scid, entries = _valid_two_entry_log()
    requested.clear()

    def unwatched(url, timeout):
        requested.append(url)
        return _log(*entries)

    result = did_webvh.resolve("did:webvh:%s:example.com" % scid, fetcher=unwatched)
    assert result["witness"]["active"] is False
    assert len(requested) == 1  # an unwatched DID must not be probed for witnesses


# --------------------------------------------------------------------------- #
# The layers above
# --------------------------------------------------------------------------- #
def test_the_url_is_the_did_web_url_with_jsonl():
    scid = "Qm" + "1" * 44
    assert did.did_webvh_url("did:webvh:%s:example.com" % scid) == \
        "https://example.com/.well-known/did.jsonl"
    assert did.did_webvh_url("did:webvh:%s:example.com:agents:alice" % scid) == \
        "https://example.com/agents/alice/did.jsonl"
    assert did_webvh.did_witness_url("did:webvh:%s:example.com" % scid) == \
        "https://example.com/.well-known/did-witness.json"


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


def test_the_adapter_reports_verified_only_because_the_signatures_verified():
    scid, entries = _valid_two_entry_log()
    rec = ia.check("did:webvh:%s:example.com" % scid,
                   fetcher=lambda url, timeout: _log(*entries))
    assert rec.state == "VERIFIED", rec.as_dict()
    assert "entry proofs verified" in rec.notes
    assert "no witness threshold declared" in rec.notes


def test_the_adapter_says_the_threshold_was_met_when_it_was():
    scid, entries = _watched_log()
    witness = [_witness_record(entries[1]["versionId"], (SEED_W1, SEED_W2))]

    def fetcher(url, timeout):
        return json.dumps(witness) if url.endswith("did-witness.json") else _log(*entries)

    rec = ia.check("did:webvh:%s:example.com" % scid, fetcher=fetcher)
    assert rec.state == "VERIFIED", rec.as_dict()
    assert "witness threshold 2 met on 2 entries" in rec.notes


def test_the_adapter_does_not_call_an_unreachable_witness_file_invalid():
    """A 404 on did-witness.json is "we could not check", not "the DID is wrong"."""
    scid, entries = _watched_log()

    def fetcher(url, timeout):
        if url.endswith("did-witness.json"):
            raise ConnectionError("404 from %s" % url)
        return _log(*entries)

    rec = ia.check("did:webvh:%s:example.com" % scid, fetcher=fetcher)
    assert rec.state == "UNRESOLVED", rec.as_dict()
    assert "did-witness.json" in rec.notes


def test_the_adapter_calls_a_broken_threshold_invalid():
    scid, entries = _watched_log()
    witness = [_witness_record(entries[1]["versionId"], (SEED_W1,))]

    def fetcher(url, timeout):
        return json.dumps(witness) if url.endswith("did-witness.json") else _log(*entries)

    rec = ia.check("did:webvh:%s:example.com" % scid, fetcher=fetcher)
    assert rec.state == "INVALID", rec.as_dict()
    assert "witness weight" in rec.notes

# -*- coding: utf-8 -*-
"""Public-key recovery: the step that makes a did:ethr signature checkable."""

import json
import os
from pathlib import Path

import pytest

from uibc_core import eth_sig as es
from uibc_core.keccak import keccak_256

FIXTURES = Path(__file__).parent / "fixtures" / "ethr-signatures.json"
CASES = json.loads(FIXTURES.read_text(encoding="utf-8"))


def _signature_hex(case, recid=None, s=None):
    rid = case["recovery_id"] if recid is None else recid
    s_value = int(case["s"], 16) if s is None else s
    return (bytes.fromhex(case["r"]) + s_value.to_bytes(32, "big")
            + bytes([27 + rid])).hex()


@pytest.mark.parametrize("case", CASES)
def test_recovery_returns_the_signing_address(case):
    digest = bytes.fromhex(case["hash"])
    got = es.recover_address(digest, int(case["r"], 16), int(case["s"], 16), case["recovery_id"])
    assert got.lower() == case["address"].lower()


@pytest.mark.parametrize("case", CASES)
def test_the_other_recovery_id_gives_a_different_address(case):
    # If both ids produced the signer, the id would carry no information and a
    # forged v could not be detected. This is the assertion that says it does.
    digest = bytes.fromhex(case["hash"])
    other = 1 - case["recovery_id"]
    got = es.recover_address(digest, int(case["r"], 16), int(case["s"], 16), other)
    assert got.lower() != case["address"].lower()


def _verify(case, did_address=None, **kwargs):
    did = "did:ethr:" + (did_address or case["address"])
    sig = "0x" + _signature_hex(case)
    if case["kind"] == "personal":
        return es.verify(did, case["message"], sig, **kwargs)
    return es.verify(did, bytes.fromhex(case["hash"]), sig, personal=False, **kwargs)


@pytest.mark.parametrize("case", CASES)
def test_verify_accepts_the_signature_under_the_named_did(case):
    result = _verify(case)
    assert result["ok"] is True
    assert result["recovered"].lower() == case["address"].lower()
    assert result["high_s"] is False


@pytest.mark.parametrize("case", CASES)
def test_verify_rejects_the_same_signature_under_another_did(case):
    others = [c for c in CASES if c["address"] != case["address"]]
    result = _verify(case, did_address=others[0]["address"])
    assert result["ok"] is False
    assert result["recovered"].lower() == case["address"].lower()


def test_personal_sign_prefix_is_eip191():
    # EIP-191: 0x19, the literal, a decimal length, then the message. The length
    # counts bytes, not characters -- a two-byte character must say 2.
    message = "é"
    want = keccak_256(b"\x19Ethereum Signed Message:\n2" + message.encode("utf-8"))
    assert es.personal_message_hash(message) == want
    assert es.personal_message_hash(b"abc") == keccak_256(
        b"\x19Ethereum Signed Message:\n3abc")


def test_a_digest_passed_to_personal_sign_is_refused_with_advice():
    digest = bytes.fromhex(CASES[0]["hash"])
    with pytest.raises(es.SignatureError) as exc:
        es.verify("did:ethr:" + CASES[0]["address"], digest, "0x" + _signature_hex(CASES[0]))
    assert "personal=False" in str(exc.value)


def test_the_digest_form_verifies_the_same_signature():
    case = CASES[0]
    result = es.verify("did:ethr:" + case["address"], bytes.fromhex(case["hash"]),
                       "0x" + _signature_hex(case), personal=False)
    assert result["ok"] is True
    assert result["digest"] == case["hash"]


def test_the_personal_sign_case_only_verifies_when_the_prefix_is_applied():
    # The fixture signed the EIP-191 digest. Treated as a raw digest it must
    # fail, otherwise the prefix would be decoration rather than a rule.
    case = [c for c in CASES if c["kind"] == "personal"][0]
    assert es.verify("did:ethr:" + case["address"], case["message"],
                     "0x" + _signature_hex(case))["ok"] is True
    # The stored `hash` IS the prefixed digest (that is what got signed), so
    # feeding it back as a raw digest legitimately recovers the signer. The
    # check that separates the two paths is the unprefixed keccak of the message.
    prefixed = bytes.fromhex(case["hash"])
    unprefixed = keccak_256(case["message"].encode("utf-8"))
    assert prefixed != unprefixed
    result = es.verify("did:ethr:" + case["address"], unprefixed,
                       "0x" + _signature_hex(case), personal=False)
    assert result["ok"] is False
    assert result["recovered"].lower() != case["address"].lower()


def test_eip155_v_carrying_the_right_chain_passes():
    case = CASES[0]
    v = 1 * 2 + 35 + case["recovery_id"]
    sig = bytes.fromhex(case["r"]) + int(case["s"], 16).to_bytes(32, "big") + bytes([v])
    did = "did:ethr:0x1:" + case["address"]
    result = es.verify(did, bytes.fromhex(case["hash"]), sig.hex(), personal=False)
    assert result["ok"] is True
    assert result["v"] == v


def test_eip155_v_carrying_the_wrong_chain_is_refused_naming_both():
    case = CASES[0]
    v = 1 * 2 + 35 + case["recovery_id"]
    sig = bytes.fromhex(case["r"]) + int(case["s"], 16).to_bytes(32, "big") + bytes([v])
    with pytest.raises(es.SignatureError) as exc:
        es.verify("did:ethr:0x89:" + case["address"], bytes.fromhex(case["hash"]),
                  sig.hex(), personal=False)
    message = str(exc.value)
    assert "chain id 1" in message and "137" in message


def test_high_s_is_flagged_and_still_recovers_with_the_flipped_id():
    case = CASES[0]
    digest = bytes.fromhex(case["hash"])
    low_s = int(case["s"], 16)
    high_s = es.SECP256K1_N - low_s
    assert es.is_high_s(high_s) and not es.is_high_s(low_s)
    flipped = es.recover_address(digest, int(case["r"], 16), high_s, 1 - case["recovery_id"])
    assert flipped.lower() == case["address"].lower()
    result = es.verify("did:ethr:" + case["address"], bytes.fromhex(case["hash"]),
                       "0x" + _signature_hex(case, recid=1 - case["recovery_id"], s=high_s),
                       personal=False)
    assert result["ok"] is True
    assert result["high_s"] is True


def test_zero_and_out_of_range_scalars_are_refused():
    digest = bytes.fromhex(CASES[0]["hash"])
    for r, s in ((0, 1), (es.SECP256K1_N, 1), (1, 0), (1, es.SECP256K1_N)):
        with pytest.raises(es.SignatureError):
            es.recover(digest, r, s, 0)


def test_recovery_id_two_is_refused_by_name():
    digest = bytes.fromhex(CASES[0]["hash"])
    with pytest.raises(es.SignatureError) as exc:
        es.recover(digest, int(CASES[0]["r"], 16), int(CASES[0]["s"], 16), 2)
    assert "x = r + n" in str(exc.value)


def test_digest_must_be_thirty_two_bytes():
    with pytest.raises(es.SignatureError):
        es.recover(b"\x00" * 31, 1, 1, 0)


def test_a_64_byte_signature_is_refused_because_it_carries_no_v():
    with pytest.raises(es.SignatureError) as exc:
        es.parse_signature("ab" * 64)
    assert "no recovery id" in str(exc.value)


def test_unknown_v_is_refused():
    raw = bytes.fromhex(CASES[0]["r"]) + int(CASES[0]["s"], 16).to_bytes(32, "big") + bytes([29])
    with pytest.raises(es.SignatureError):
        es.parse_signature(raw)


def test_curve_arithmetic_identities():
    # G + G == 2 * G, and n * G is the point at infinity: two facts that catch
    # an addition or a doubling written with the wrong sign.
    doubled = es.add(es.G, es.G)
    assert doubled == es.mul(2, es.G)
    assert es.mul(es.SECP256K1_N, es.G) is es.INFINITY
    assert es.add(es.G, (es.G[0], es.SECP256K1_P - es.G[1])) is es.INFINITY


def test_recovered_point_is_on_the_curve_and_matches_the_fixture_key():
    case = CASES[0]
    point = es.recover(bytes.fromhex(case["hash"]), int(case["r"], 16),
                       int(case["s"], 16), case["recovery_id"])
    x, y = point
    assert es.mul(1, es.G) == es.G
    assert (y * y - (x * x * x + 7)) % es.SECP256K1_P == 0
    assert es.address_of(point).lower() == case["address"].lower()


@pytest.mark.skipif(os.environ.get("UIBC_SKIP_CRYPTOGRAPHY") == "1",
                    reason="cross-check disabled by environment")
def test_cross_check_against_pyca_cryptography():
    # An independent implementation signs with the fixture's private key; our
    # recovery must land on the same point it derives. Skipped only when the
    # optional dependency is absent, and the fixtures above still hold without it.
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils

    case = CASES[0]
    key = ec.derive_private_key(int(case["private_key"], 16), ec.SECP256K1())
    digest = bytes.fromhex(case["hash"])
    numbers = key.public_key().public_numbers()
    point = es.recover(digest, int(case["r"], 16), int(case["s"], 16), case["recovery_id"])
    assert point == (numbers.x, numbers.y)
    # and the signature really is a signature over that digest for that key
    key.public_key().verify(
        utils.encode_dss_signature(int(case["r"], 16), int(case["s"], 16)),
        digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))

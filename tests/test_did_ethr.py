# -*- coding: utf-8 -*-
"""did:ethr identifier parsing, EIP-55, and address derivation — all offline."""

import pytest

from uibc_core import did_ethr as ethr

# The four addresses EIP-55 itself lists as test cases, in their checksum
# spelling. Lowercasing each must reproduce exactly these, character for
# character; that is what "checksum" means here.
EIP55_VECTORS = [
    "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed",
    "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359",
    "0xdbF03B407c01E7cD3CBea99509d93f8DDDC8C6FB",
    "0xD1220A0cf47c7B9Be7A2E6BA89F429762e7b9aDb",
]

SPEC_ADDRESS = "0xb9c5714089478a327f09197987f16f9e5d936e8a"
SPEC_PUBLIC_KEY = "0x0279be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798"


def test_eip55_vectors_reproduce_exactly():
    for text in EIP55_VECTORS:
        assert ethr.checksum_address(text) == text


def test_eip55_of_lowercase_equals_the_published_spelling():
    for text in EIP55_VECTORS:
        assert ethr.checksum_address(text.lower()) == text


def test_checksum_is_valid_only_for_the_checksummed_spelling():
    text = EIP55_VECTORS[0]
    assert ethr.checksum_is_valid(text)
    # flip one letter's case: same 40 hex characters, different string
    broken = text.replace("aAeb", "aaeb")
    assert broken != text
    assert not ethr.checksum_is_valid(broken)


def test_wrong_mixed_case_is_refused_with_the_expected_spelling():
    broken = EIP55_VECTORS[0].replace("aAeb", "aaeb")
    with pytest.raises(ethr.EthrError) as exc:
        ethr.parse_address(broken)
    message = str(exc.value)
    assert "EIP-55" in message
    assert EIP55_VECTORS[0] in message


def test_all_lower_and_all_upper_are_accepted():
    lower = SPEC_ADDRESS
    upper = "0x" + lower[2:].upper()
    for text in (lower, upper):
        low, canonical = ethr.parse_address(text)
        assert low == lower[2:]
        assert canonical == ethr.checksum_address(lower)


def test_spec_address_and_network_forms_agree():
    # The specification says these three resolve to equivalent documents.
    three = [
        "did:ethr:mainnet:" + SPEC_ADDRESS,
        "did:ethr:0x1:" + SPEC_ADDRESS,
        "did:ethr:" + SPEC_ADDRESS,
    ]
    infos = [ethr.parse(d) for d in three]
    assert {i["chain_id"] for i in infos} == {1}
    assert len({i["address_lower"] for i in infos}) == 1
    assert len({i["blockchain_account_id"] for i in infos}) == 1


def test_named_network_goerli_is_chain_5():
    info = ethr.parse("did:ethr:goerli:" + SPEC_ADDRESS)
    assert info["chain_id"] == 5
    assert info["network"] == "goerli"
    assert info["blockchain_account_id"].startswith("eip155:5:")


def test_custom_chain_id_is_hex_to_decimal():
    # 0x89 is Polygon's 137: the identifier is hex, CAIP-10 is decimal.
    info = ethr.parse("did:ethr:0x89:" + SPEC_ADDRESS)
    assert info["chain_id"] == 137
    assert info["blockchain_account_id"] == "eip155:137:" + SPEC_ADDRESS


def test_network_0x_without_digits_is_refused():
    # "network-chain-id = 0x *HEXDIG" allows zero digits, which names no chain.
    with pytest.raises(ethr.EthrError) as exc:
        ethr.parse("did:ethr:0x:" + SPEC_ADDRESS)
    assert "no chain id" in str(exc.value)


def test_chain_id_zero_is_refused():
    with pytest.raises(ethr.EthrError) as exc:
        ethr.parse("did:ethr:0x0:" + SPEC_ADDRESS)
    assert "not an EIP-155 chain id" in str(exc.value)


def test_unknown_named_network_is_refused():
    with pytest.raises(ethr.EthrError) as exc:
        ethr.parse("did:ethr:sepolia:0xb9c5714089478a327f09197987f16f9e5d936e8a")
    assert "neither a named network" in str(exc.value)


def test_address_length_and_hex_are_enforced():
    for bad in ("did:ethr:0xb9c5", "did:ethr:0x" + "z" * 40, "did:ethr:" + SPEC_ADDRESS[2:]):
        with pytest.raises(ethr.EthrError):
            ethr.parse(bad)


def test_public_key_must_be_compressed():
    uncompressed = "0x" + "04" + "11" * 64
    with pytest.raises(ethr.EthrError) as exc:
        ethr.parse("did:ethr:" + uncompressed)
    assert "compressed" in str(exc.value)


def test_off_curve_public_key_is_refused():
    # x = 5 has no square root for x^3+7, so the key is not a point at all.
    # (x = 1 is on the curve: 8 is a quadratic residue. An earlier version of
    # this test asserted otherwise and was wrong about the curve, not about the
    # code -- the refusal fired for a different reason, which is why it passed
    # a spot check and would have hidden a real gap.)
    with pytest.raises(ethr.EthrError) as exc:
        ethr.parse("did:ethr:0x02" + (5).to_bytes(32, "big").hex())
    assert "not on the curve" in str(exc.value)


def test_generator_key_derives_the_well_known_privkey_one_address():
    # The compressed generator is the public key of the private key 1; its
    # address is a widely published constant. If keccak or decompression is
    # wrong, this is wrong.
    assert ethr.address_from_public_key(SPEC_PUBLIC_KEY) == (
        "0x7E5F4552091A69125d5DfCb7b8C2659029395Bdf")


def test_public_key_form_documents_derive_the_address():
    info = ethr.parse("did:ethr:" + SPEC_PUBLIC_KEY)
    assert info["kind"] == "publicKey"
    assert info["address"] == "0x7E5F4552091A69125d5DfCb7b8C2659029395Bdf"
    assert info["blockchain_account_id"] == (
        "eip155:1:0x7e5f4552091a69125d5dfcb7b8c2659029395bdf")


def test_address_document_is_the_minimal_spec_shape():
    did = "did:ethr:" + SPEC_ADDRESS
    doc = ethr.document(did)
    assert doc["id"] == did
    assert len(doc["verificationMethod"]) == 1
    method = doc["verificationMethod"][0]
    assert method["id"] == did + "#controller"
    assert method["type"] == "EcdsaSecp256k1RecoveryMethod2020"
    assert method["blockchainAccountId"] == "eip155:1:" + SPEC_ADDRESS
    assert doc["authentication"] == [did + "#controller"]
    assert doc["assertionMethod"] == [did + "#controller"]
    assert "controllerKey" not in str(doc["verificationMethod"])


def test_public_key_document_adds_controller_key_with_jwk():
    did = "did:ethr:" + SPEC_PUBLIC_KEY
    doc = ethr.document(did)
    ids = [m["id"] for m in doc["verificationMethod"]]
    assert ids == [did + "#controller", did + "#controllerKey"]
    jwk = doc["verificationMethod"][1]["publicKeyJwk"]
    assert jwk["kty"] == "EC" and jwk["crv"] == "secp256k1"
    # generator coordinates, base64url without padding
    assert jwk["x"] == "eb5mfvncu6xVoGKVzocLBwKb_NstzijZWfKBWxb4F5g"
    assert jwk["y"] == "SDradyajxGVdpPv8DhEIqP0XtEimhVQZnEfQj_sQ1Lg"
    assert "=" not in jwk["x"] and "=" not in jwk["y"]


def test_verdict_is_inconclusive_and_says_why():
    status, reason = ethr.verdict("did:ethr:" + SPEC_ADDRESS)
    assert status == "INCONCLUSIVE"
    assert "ERC-1056" in reason
    assert "none was made" in reason


def test_verdict_refuses_an_invalid_identifier_instead_of_returning_a_status():
    with pytest.raises(ethr.EthrError):
        ethr.verdict("did:ethr:0x" + "0" * 39)


def test_fragment_and_query_are_refused():
    for tail in ("#controller", "?service=agent"):
        with pytest.raises(ethr.EthrError) as exc:
            ethr.parse("did:ethr:" + SPEC_ADDRESS + tail)
        assert "DID URL" in str(exc.value)


def test_too_many_colon_parts_are_refused():
    with pytest.raises(ethr.EthrError):
        ethr.parse("did:ethr:0x1:0x2:" + SPEC_ADDRESS)


def test_spec_table_records_what_is_not_checked():
    assert "ERC-1056" in " ".join(ethr.SPEC["not_checked"])
    # The "no ecrecover" line was true in round 65 and is not any more: recovery
    # is landed now, and a table that keeps listing it as missing is the same
    # stale negative the rounds before this one kept finding.
    assert not any("ecrecover" in item for item in ethr.SPEC["not_checked"])
    assert any("transaction payload" in item for item in ethr.SPEC["not_checked"])


def test_adapter_calls_a_bad_checksum_invalid_not_unsupported():
    # Left to resolve(), did:ethr raised UnsupportedMethod and the adapter said
    # UNSUPPORTED -- "this build does not do did:ethr" -- for an identifier whose
    # checksum it had in fact just failed. Three states, and the wrong one is
    # the one that hides the finding.
    from uibc_core import identity_adapter as ia
    broken = "did:ethr:" + EIP55_VECTORS[0].replace("aAeb", "aaeb")
    record = ia.check(broken)
    assert record.state == "INVALID"
    assert "EIP-55" in record.notes


def test_adapter_reports_inconclusive_for_a_valid_ethr():
    from uibc_core import identity_adapter as ia
    record = ia.check("did:ethr:0xb9c5714089478a327f09197987f16f9e5d936e8a")
    assert record.state == "INCONCLUSIVE"
    assert "did:ethr identifier" in record.notes


def test_adapter_and_module_agree_on_every_case():
    from uibc_core import identity_adapter as ia
    cases = [
        "did:ethr:0xb9c5714089478a327f09197987f16f9e5d936e8a",
        "did:ethr:mainnet:" + SPEC_ADDRESS,
        "did:ethr:0x89:" + SPEC_ADDRESS,
        "did:ethr:" + SPEC_PUBLIC_KEY,
    ]
    for case in cases:
        assert ia.check(case).state == ethr.verdict(case)[0]

"""did:pkh — the identifier is the account, the document is derived from it.

The tests are of two kinds and they answer different questions:

* **the shipped vectors** (ten files under ``tests/fixtures/did-pkh/``, taken
  from the specification repository and pinned by ``SHA256SUMS``) answer "does
  this build produce the same document anyone else produces?" A single added or
  missing relationship, a different context URL, a different suffix on the
  verification method id, all show up here;
* **the refusals** answer "does it decline the identifiers that are not valid
  for their namespace?" An address that decodes to 23 bytes is not a Tezos
  tz-address no matter how plausible it looks, and a Dogecoin address under a
  Bitcoin genesis hash names the wrong chain.

One honest boundary is pinned too: Solana's account id *is* the Ed25519 key, so
a signature can be checked; eip155 and the rest publish only a hash, so a
signature there raises instead of returning ``False``.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import sys
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from uibc_core import did, did_pkh, ed25519, identity_adapter  # noqa: E402

_FIXTURES = os.path.join(_REPO, "tests", "fixtures", "did-pkh")

# The upstream vector files are named after the identifiers they describe, and a
# did:pkh identifier contains colons. Colons are legal in a git path but illegal
# in a Windows path, and a Windows checkout of this repository died on them
# (windows-probes and windows-clone-bytes both failed with "invalid path
# tests/fixtures/did-pkh/did:pkh:arweave:...jsonld"). The fixture bytes are kept
# verbatim; only the on-disk name is folded to something every filesystem accepts.
_PORTABLE = str.maketrans({":": "_", "|": "_", "*": "_", "?": "_", "<": "_", ">": "_", '"': "_"})


def _local_name(upstream_name):
    return upstream_name.translate(_PORTABLE)


def _vectors():
    out = []
    for path in sorted(glob.glob(os.path.join(_FIXTURES, "*.jsonld"))):
        with open(path, encoding="utf-8") as f:
            out.append((path, json.load(f)))
    return out


class TestTheShippedVectors(unittest.TestCase):
    def test_the_fixtures_are_the_ones_pinned(self):
        sums = os.path.join(_FIXTURES, "SHA256SUMS")
        with open(sums, encoding="utf-8") as f:
            lines = [ln.split("  ") for ln in f.read().strip().splitlines()]
        self.assertGreaterEqual(len(lines), 10)
        for digest, name in lines:
            path = os.path.join(_FIXTURES, _local_name(name))
            with open(path, "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), digest,
                                 "fixture %s does not match SHA256SUMS" % name)

    def test_no_fixture_name_breaks_a_checkout(self):
        # A fixture that only opens on the filesystem this repository was written
        # on is not a fixture: the same tree has to clone on Windows, macOS and
        # Linux. This is the regression guard for the colons above.
        forbidden = set(':<>"|?*\\')
        for name in os.listdir(_FIXTURES):
            self.assertFalse(forbidden & set(name), "%s has a character Windows rejects" % name)
            self.assertFalse(name.endswith(".") or name.endswith(" "),
                             "%s ends with a character Windows truncates" % name)

    def test_every_vector_is_reproduced_byte_for_byte(self):
        vectors = _vectors()
        self.assertGreaterEqual(len(vectors), 10)
        for path, want in vectors:
            got = did_pkh.document(want["id"])
            self.assertEqual(got, want, "document differs from %s" % os.path.basename(path))

    def test_resolution_goes_through_the_shared_entry_point(self):
        for _path, want in _vectors():
            self.assertEqual(did.resolve(want["id"]), want)

    def test_a_document_is_json_serialisable(self):
        # A DID document that cannot be written out is not usable by any caller
        # that stores resolution results.
        for _path, want in _vectors():
            json.dumps(did_pkh.document(want["id"]), sort_keys=True)


class TestOnlyValidAddressesGetDocuments(unittest.TestCase):
    def _rejects(self, identifier):
        with self.assertRaises(did_pkh.PKHError):
            did_pkh.document(identifier)

    def test_eip155_address_must_be_20_bytes_of_hex(self):
        self._rejects("did:pkh:eip155:1:0xb9c5714089478a327f09197987f16f9e5de")
        self._rejects("did:pkh:eip155:1:b9c5714089478a327f09197987f16f9e5d936e8a")
        self._rejects("did:pkh:eip155:1:0xzzzz714089478a327f09197987f16f9e5d936e8a")

    def test_bip122_version_byte_must_match_the_chain(self):
        # The Dogecoin address under the Bitcoin genesis hash: a checksum-valid
        # base58 string that names the wrong chain.
        self._rejects("did:pkh:bip122:000000000019d6689c085ae165831e93:"
                      "DH5yaieqoZN36fDVciNyRueRGvGLR3mr7L")

    def test_bip122_checksum_is_checked(self):
        self._rejects("did:pkh:bip122:000000000019d6689c085ae165831e93:"
                      "128Lkh3S7CkDTBZ8W7BbpsN3YYizJMp8p7")

    def test_tezos_version_prefix_must_match_the_tz_string(self):
        # tz2BFTy… renamed to tz1… keeps 36 characters and a valid checksum, but
        # the decoded prefix is the secp256k1 one, not ed25519.
        self._rejects("did:pkh:tezos:NetXdQprcVkpaWU:tz1BFTyPeYRzxd5aiBchbXN3WCZhx7BqbMBq")

    def test_solana_must_be_32_bytes(self):
        # Base58 is variable-length: dropping a character from a 32-byte key can
        # still decode to 32 bytes, so this uses an address encoded from 31.
        self._rejects("did:pkh:solana:4sGjMW1sUnHzSxGspuhpqLDx6wiyjNtZ:"
                      "thX6LZfHDZZKUs92febYZhYRcXddmzfzF2NvTkPNE")

    def test_arweave_is_base64url_not_base58(self):
        # 'I' and 'l' are not in the base58 alphabet, so a base58-only check
        # would reject the real address; a base58 address would pass it.
        self._rejects("did:pkh:arweave:7wIU:kY9RAgTJEImkBpiKgVeXrsGV02TD4dI3ZvSpnn7HSk")

    def test_structure_errors_are_named(self):
        for bad in ("did:pkh:", "did:pkh:eip155", "did:pkh:eip155:1:",
                    "did:key:z6Mk", "did:pkh:eip155::0xb9c5714089478a327f09197987f16f9e5d936e8a"):
            self._rejects(bad)

    def test_an_unimplemented_namespace_is_not_a_malformed_identifier(self):
        with self.assertRaises(did_pkh.UnsupportedNamespace) as ctx:
            did_pkh.document("did:pkh:cosmos:cosmoshub-4:cosmos1abc")
        self.assertIn("cosmos", str(ctx.exception))
        self.assertIn("not implemented", str(ctx.exception))


class TestSignaturesWhereAKeySurvives(unittest.TestCase):
    TOKEN = "4sGjMW1sUnHzSxGspuhpqLDx6wiyjNtZ"

    def _account(self):
        seed = bytes(range(32))
        pub = ed25519.publickey(seed)
        identifier = "did:pkh:solana:%s:%s" % (self.TOKEN, did._b58encode(pub))
        return identifier, seed, pub

    def test_solana_account_id_is_an_ed25519_key(self):
        identifier, _seed, pub = self._account()
        self.assertEqual(did_pkh.signature_key(identifier), pub)
        doc = did_pkh.document(identifier)
        self.assertEqual(doc["verificationMethod"][0]["publicKeyJwk"]["x"],
                         __import__("base64").urlsafe_b64encode(pub).rstrip(b"=").decode())

    def test_a_real_signature_verifies_and_a_changed_message_does_not(self):
        identifier, seed, _pub = self._account()
        message = b"i control this account"
        signature = ed25519.sign(seed, message)
        state, note = did_pkh.verify_signature(identifier, message, signature)
        self.assertEqual(state, "VERIFIED", note)
        state, note = did_pkh.verify_signature(identifier, message + b"!", signature)
        self.assertEqual(state, "INVALID", note)

    def test_a_malformed_signature_is_a_verdict_not_a_crash(self):
        identifier, _seed, _pub = self._account()
        state, _note = did_pkh.verify_signature(identifier, b"m", b"short")
        self.assertEqual(state, "INVALID")

    def test_other_namespaces_refuse_to_answer_instead_of_saying_no(self):
        # A key hash cannot be used to verify a signature, and "False" would be
        # read as "the signature is wrong" rather than "nothing was checked".
        for identifier in (
            "did:pkh:eip155:1:0xb9c5714089478a327f09197987f16f9e5d936e8a",
            "did:pkh:tezos:NetXdQprcVkpaWU:tz1TzrmTBSuiVHV2VfMnGRMYvTEPCP42oSM8",
        ):
            with self.assertRaises(did_pkh.PKHError) as ctx:
                did_pkh.verify_signature(identifier, b"m", b"0" * 64)
            self.assertIn("secp256k1", str(ctx.exception))

    def test_the_adapter_reports_what_it_actually_knows(self):
        identifier, _seed, _pub = self._account()
        record = identity_adapter.check(identifier)
        self.assertEqual(record.state, "VERIFIED")
        self.assertIn("not queried on chain", record.notes)
        self.assertEqual(record.key_material.get("type"), "Ed25519")
        eth = identity_adapter.check(
            "did:pkh:eip155:1:0xb9c5714089478a327f09197987f16f9e5d936e8a")
        self.assertEqual(eth.state, "VERIFIED")
        self.assertIn("would need secp256k1 recovery", eth.notes)
        self.assertEqual(eth.key_material, {})
        unknown = identity_adapter.check("did:pkh:cosmos:cosmoshub-4:cosmos1abc")
        self.assertEqual(unknown.state, "UNSUPPORTED")
        bad = identity_adapter.check("did:pkh:eip155:1:0xdeadbeef")
        self.assertEqual(bad.state, "INVALID")


if __name__ == "__main__":
    unittest.main()

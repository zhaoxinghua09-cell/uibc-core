"""did:plc: the identifier is a digest, the operation is signed, and both reproduce.

The fixture `tests/fixtures/plc_log.json` carries four published operations of a
public atproto identity, fetched from the directory server on 2026-12-12 and kept
verbatim. They are used for one purpose: the CIDs in the fixture were produced by
somebody else's encoder, so if this module's DAG-CBOR ordering, integer form,
multibase base32 or signature interpretation were wrong, those strings would not
come out. No claim is made about the entity behind them.

Two things a stranger can check offline are asserted separately: the identifier
equals the first 24 characters of the genesis operation's digest (binding a DID to
its creation), and the signature verifies under a rotation key the operation itself
names (binding the operation to its signer). What neither proves is that the
directory ever accepted the log — that is the registry's word, and the tests keep
it out of the verdict.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from uibc_core import did_plc as plc  # noqa: E402

FIXTURE = os.path.join(_REPO, "tests", "fixtures", "plc_log.json")
SAMPLE = "did:plc:yk4dd2qkboz2yv6tpubpc6co"


def fixture():
    with open(FIXTURE, encoding="utf-8") as handle:
        return json.load(handle)


def entries():
    return fixture()["entries"]


class TestTheSyntax(unittest.TestCase):
    def test_the_specification_example_is_valid(self):
        self.assertTrue(plc.is_identifier(SAMPLE[len(plc.PREFIX):]))
        self.assertEqual(plc.describe(SAMPLE)["state"], "INCONCLUSIVE")

    def test_lower_case_is_required_not_normalised(self):
        upper = SAMPLE.upper().replace("DID:PLC:", "did:plc:")
        self.assertEqual(plc.describe(upper)["state"], "INVALID")
        self.assertIn("lower case", plc.describe(upper)["detail"])

    def test_the_length_is_32_characters_overall_and_24_in_the_segment(self):
        self.assertEqual(plc.DID_LENGTH, 32)
        self.assertEqual(len(SAMPLE), 32)
        for short in (SAMPLE[:-1], SAMPLE + "a"):
            self.assertEqual(plc.describe(short)["state"], "INVALID")

    def test_digits_outside_base32_are_refused(self):
        body = SAMPLE[len(plc.PREFIX):]
        for digit in "0189":
            broken = "did:plc:" + digit + body[1:]
            self.assertEqual(plc.describe(broken)["state"], "INVALID", digit)
        for digit in "27":
            self.assertEqual(plc.describe("did:plc:" + digit + body[1:])["state"],
                             "INCONCLUSIVE", digit)

    def test_another_method_prefix_and_non_strings(self):
        self.assertEqual(plc.describe("did:web:" + SAMPLE[len(plc.PREFIX):])["state"],
                         "INVALID")
        self.assertEqual(plc.describe(None)["state"], "INVALID")


class TestTheCanonicalEncoding(unittest.TestCase):
    def test_base32_is_the_lowercase_unpadded_alphabet(self):
        self.assertEqual(plc.base32_encode(b""), "")
        self.assertEqual(plc.base32_encode(b"\x00"), "aa")
        # the CIDv1 + dag-cbor + sha256 prefix renders as afyrei..., which is the
        # four-byte header every CID below starts with
        self.assertEqual(plc.base32_encode(b"\x01\x71\x12\x20")[:6], "afyrei")

    def test_map_keys_are_ordered_length_first_then_bytewise(self):
        # a < ab < bb < cccc: shorter first, then bytewise, which is what DAG-CBOR
        # fixes and what the published CIDs below confirm
        self.assertEqual(plc.encode_dag_cbor({"cccc": 1, "bb": 2, "a": 3, "ab": 4}),
                         b"\xa4aa\x03bab\x04bbb\x02dcccc\x01")

    def test_integers_use_the_shortest_form(self):
        self.assertEqual(plc.encode_dag_cbor(23), b"\x17")
        self.assertEqual(plc.encode_dag_cbor(24), b"\x18\x18")
        self.assertEqual(plc.encode_dag_cbor(-1), b"\x20")
        self.assertEqual(plc.encode_dag_cbor(-25), b"\x38\x18")

    def test_unsupported_types_are_named_rather_than_guessed(self):
        with self.assertRaises(plc.PlcError):
            plc.encode_dag_cbor({"a", "b"})


class TestTheDigests(unittest.TestCase):
    def test_every_published_cid_is_reproduced(self):
        for entry in entries():
            self.assertEqual(plc.operation_cid(entry["operation"]), entry["cid"])

    def test_the_identifier_is_the_genesis_digest(self):
        data = fixture()
        self.assertEqual(plc.identifier_from_operation(entries()[0]["operation"]), data["did"])
        self.assertNotEqual(plc.identifier_from_operation(entries()[1]["operation"]),
                            data["did"])

    def test_the_whole_log_checks_out(self):
        verdict = plc.log_is_a_chain([e["operation"] for e in entries()], fixture()["did"])
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertEqual(len(verdict["verdicts"]), len(entries()))
        for produced, entry in zip(verdict["verdicts"], entries()):
            self.assertEqual(produced["cid"], entry["cid"])

    def test_prev_is_inside_the_signed_bytes_so_a_rewrite_fails_the_signature(self):
        """Rewriting history is the whole attack did:plc is built to make expensive:
        `prev` is signed, so a shifted link cannot keep a valid signature."""
        ops = [e["operation"] for e in entries()]
        ops[2] = dict(ops[2], prev=entries()[0]["cid"])
        verdict = plc.log_is_a_chain(ops)
        self.assertEqual(verdict["state"], "INVALID")
        self.assertEqual(verdict["position"], 2)
        self.assertIn("signature verifies under none", verdict["detail"])
        self.assertEqual(plc.operation_cid(ops[0]), entries()[0]["cid"])


class TestTheSignature(unittest.TestCase):
    def test_the_genesis_operation_is_signed_by_a_rotation_key_it_names(self):
        entry = entries()[0]
        verdict = plc.verify_operation(fixture()["did"], entry["operation"], entry["cid"])
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertIn(verdict["signer"], entry["operation"]["rotationKeys"])
        self.assertEqual(len(verdict["proven"]), 3)

    def test_an_update_is_checked_without_binding_the_identifier(self):
        entry = entries()[1]
        verdict = plc.verify_operation(None, entry["operation"], entry["cid"], genesis=False)
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertNotIn("identifier is the first 24", " ".join(verdict["proven"]))

    def test_a_genesis_operation_that_is_not_the_genesis_is_named_as_such(self):
        verdict = plc.verify_operation(fixture()["did"], entries()[1]["operation"])
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("not the one that created this identifier", verdict["detail"])

    def test_high_s_is_refused_even_though_the_curve_would_accept_it(self):
        entry = entries()[0]
        signature = plc._decode_signature(entry["operation"]["sig"])
        order = plc._ORDERS["secp256k1"]
        s = int.from_bytes(signature[32:], "big")
        flipped = signature[:32] + (order - s).to_bytes(32, "big")
        text = base64.urlsafe_b64encode(flipped).decode("ascii").rstrip("=")
        with self.assertRaises(plc.PlcError) as caught:
            plc._verify_with(entry["operation"]["rotationKeys"][1], flipped,
                             plc.unsigned_digest(entry["operation"]))
        self.assertIn("low-S", str(caught.exception))
        self.assertTrue(text)

    def test_a_truncated_or_non_canonical_signature_is_refused(self):
        entry = entries()[0]
        flipped = ("A" if entry["operation"]["sig"][0] != "A" else "B") + entry["operation"]["sig"][1:]
        for bad in (entry["operation"]["sig"][:-4], entry["operation"]["sig"] + "=", flipped):
            operation = dict(entry["operation"], sig=bad)
            verdict = plc.verify_operation(fixture()["did"], operation)
            self.assertEqual(verdict["state"], "INVALID", bad)

    def test_a_tampered_field_breaks_both_the_cid_and_the_identifier(self):
        entry = entries()[0]
        operation = json.loads(json.dumps(entry["operation"]))
        operation["alsoKnownAs"] = ["at://somebody-else.example"]
        verdict = plc.verify_operation(fixture()["did"], operation)
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("not the one that created this identifier", verdict["detail"])
        self.assertNotEqual(plc.operation_cid(operation), entry["cid"])


class TestWhatIsNotClaimed(unittest.TestCase):
    def test_shape_alone_stops_at_inconclusive(self):
        self.assertEqual(plc.describe(SAMPLE)["state"], "INCONCLUSIVE")
        self.assertIn("no operation was supplied", plc.describe(SAMPLE)["detail"])

    def test_the_three_registry_facts_are_named_as_unchecked(self):
        self.assertEqual(len(plc.SPEC["not_checked"]), 3)
        joined = " ".join(plc.SPEC["not_checked"])
        self.assertIn("directory", joined)
        self.assertIn("authority", joined)
        self.assertIn("handle", joined)

    def test_a_verified_verdict_still_carries_the_unproven_list(self):
        entry = entries()[0]
        verdict = plc.verify_operation(fixture()["did"], entry["operation"], entry["cid"])
        self.assertEqual(verdict["state"], "VERIFIED")
        self.assertEqual(len(verdict["not_proven"]), 3)
        self.assertIn("remain unchecked", verdict["detail"])

    def test_rotation_keys_must_be_did_key_strings(self):
        with self.assertRaises(plc.PlcError):
            plc.rotation_key_authority({"rotationKeys": ["did:web:example.com"]})


if __name__ == "__main__":
    unittest.main()


def test_adapter_no_longer_calls_a_valid_plc_unsupported():
    # The module landed in round 63; the adapter kept answering UNSUPPORTED
    # ("this build does not do did:plc") because resolve() has no branch for it.
    # A stale negative inside the code path, not just in a document.
    from uibc_core import identity_adapter as ia
    record = ia.check("did:plc:ewvi7nxzyoun6zhxrhs64oiz")
    assert record.state == "INCONCLUSIVE"
    assert "operation log was not fetched" in record.notes


def test_adapter_rejects_a_bad_plc_segment_as_invalid():
    from uibc_core import identity_adapter as ia
    for bad in ("did:plc:EWVI7NXZYOUN6ZHXRHS64OIZ", "did:plc:abc", "did:plc:"):
        assert ia.check(bad).state == "INVALID"

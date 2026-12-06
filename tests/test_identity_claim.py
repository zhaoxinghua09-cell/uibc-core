import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import identity_claim as ic  # noqa: E402


def make_pkg(tmp: pathlib.Path, *, owner="self", owner_mismatch=False):
    pkg = tmp / "pkg"
    (pkg / "signatures").mkdir(parents=True)
    (pkg / "identity.json").write_text(json.dumps({
        "agent_id": "uibc-release", "agent_type": "SERVICE", "owner": owner}))
    (pkg / "signatures" / "seal.json").write_text(json.dumps({
        "key_id": "ee292bbb76a1f5d9", "public_key": "-----BEGIN PUBLIC KEY-----\nAAA\n"}))
    return pkg


class Levels(unittest.TestCase):
    def test_declared_fields_never_become_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = ic.claim(make_pkg(pathlib.Path(tmp)))
            self.assertFalse(c["publisher_verified"])
            self.assertEqual(c["witnessed_fields"], [])
            self.assertEqual(c["fields"]["owner"]["level"], "declared")
            self.assertIn("Nothing in this package says who holds that key",
                          c["allowed_sentence"])

    def test_the_fingerprint_is_computed_not_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = ic.claim(make_pkg(pathlib.Path(tmp)))
            self.assertEqual(c["fields"]["key_fingerprint"]["value"],
                             ic.fingerprint("-----BEGIN PUBLIC KEY-----\nAAA\n"))


class Overclaiming(unittest.TestCase):
    def test_verified_publisher_is_refused_when_nothing_witnesses_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = ic.claim(make_pkg(pathlib.Path(tmp)))
            self.assertEqual(ic.overclaims("This build is a verified publisher release.", c),
                             ["verified publisher"])
            self.assertEqual(ic.overclaims("Signed by key ee292bbb; holder unknown.", c), [])

    def test_a_witness_lifts_the_ceiling(self):
        c = {"publisher_verified": True, "forbidden": ["verified publisher"]}
        self.assertEqual(ic.overclaims("a verified publisher release", c), [])


class OwnerMismatch(unittest.TestCase):
    def test_expected_owner_is_compared_and_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = ic.claim(make_pkg(pathlib.Path(tmp)), expected_owner="UIBC")
            self.assertEqual(c["fields"]["owner"]["mismatch"],
                             {"expected": "UIBC", "found": "self"})

    def test_matching_owner_leaves_no_mismatch_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = ic.claim(make_pkg(pathlib.Path(tmp)), expected_owner="self")
            self.assertNotIn("mismatch", c["fields"]["owner"])


class Missing(unittest.TestCase):
    def test_no_package_is_cannot_judge_not_an_empty_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc = ic.main(["--package", str(pathlib.Path(tmp) / "nothing")])
            self.assertEqual(rc, 3)


if __name__ == "__main__":
    unittest.main()

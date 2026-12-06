"""The second chance a host check gets: what the name *resolves to*.

`assert_public_host` judges `evil.example` as a name and passes it; only the
resolution says it points at 127.0.0.1. These tests are offline: the resolver is
replaced, so nothing here depends on a real DNS answer or on a network.
"""

import ipaddress
import socket
import unittest
from unittest import mock

from uibc_core import did


def _infos(*addresses):
    family = socket.AF_INET6 if ":" in addresses[0] else socket.AF_INET
    return [(family, socket.SOCK_STREAM, 6, "", (a, 443, 0, 0) if family == socket.AF_INET6
             else (a, 443)) for a in addresses]


class ResolutionIsCheckedTests(unittest.TestCase):
    def test_a_public_name_resolving_into_a_private_range_is_refused(self):
        with mock.patch.object(did.socket, "getaddrinfo", return_value=_infos("127.0.0.1")):
            with self.assertRaises(did.DIDError) as caught:
                did._refuse_if_not_global("evil.example")
        self.assertIn("non-public", str(caught.exception))

    def test_the_cloud_metadata_address_is_refused_when_resolved(self):
        with mock.patch.object(did.socket, "getaddrinfo",
                               return_value=_infos("169.254.169.254")):
            with self.assertRaises(did.DIDError):
                did._refuse_if_not_global("metadata.example")

    def test_one_bad_answer_among_good_ones_is_enough_to_refuse(self):
        # A resolver is free to return both; taking the first would be a
        # coin toss, so every answer must be public.
        with mock.patch.object(did.socket, "getaddrinfo",
                               return_value=_infos("93.184.216.34", "10.0.0.7")):
            with self.assertRaises(did.DIDError):
                did._refuse_if_not_global("mixed.example")

    def test_an_ipv6_loopback_answer_is_refused(self):
        with mock.patch.object(did.socket, "getaddrinfo",
                               return_value=_infos("::1")):
            with self.assertRaises(did.DIDError):
                did._refuse_if_not_global("v6.example")

    def test_a_link_local_answer_with_a_zone_is_refused(self):
        with mock.patch.object(did.socket, "getaddrinfo",
                               return_value=_infos("fe80::1%eth0")):
            with self.assertRaises(did.DIDError):
                did._refuse_if_not_global("zoned.example")

    def test_a_public_answer_is_accepted(self):
        with mock.patch.object(did.socket, "getaddrinfo",
                               return_value=_infos("93.184.216.34")):
            did._refuse_if_not_global("example.com")

    def test_an_unresolvable_name_is_refused_not_allowed_through(self):
        with mock.patch.object(did.socket, "getaddrinfo",
                               side_effect=socket.gaierror("no such host")):
            with self.assertRaises(did.DIDError) as caught:
                did._refuse_if_not_global("nope.invalid")
        self.assertIn("does not resolve", str(caught.exception))

    def test_an_empty_answer_is_refused(self):
        with mock.patch.object(did.socket, "getaddrinfo", return_value=[]):
            with self.assertRaises(did.DIDError):
                did._refuse_if_not_global("empty.example")


class FetchPathUsesTheResolutionTests(unittest.TestCase):
    def test_fetch_refuses_a_name_that_resolves_private(self):
        with mock.patch.object(did.socket, "getaddrinfo", return_value=_infos("127.0.0.1")):
            with self.assertRaises(did.DIDError):
                did._fetch_json("https://evil.example/.well-known/did.json", 1)

    def test_a_redirect_hop_is_resolved_too(self):
        with mock.patch.object(did.socket, "getaddrinfo", return_value=_infos("127.0.0.1")):
            with self.assertRaises(did.DIDError):
                did._NoDowngradeRedirect().redirect_request(
                    None, None, 302, "Found", {},
                    "https://evil.example/did.json")

    def test_no_socket_is_opened_for_a_plaintext_url(self):
        with mock.patch.object(did.socket, "getaddrinfo",
                               side_effect=AssertionError("resolver consulted")):
            with self.assertRaises(did.DIDError):
                did._fetch_json("http://example.com/did.json", 1)

    def test_a_refused_host_is_not_an_address_claim(self):
        # The refusal must be a policy error of this module, not a ValueError
        # leaking out of ipaddress -- a caller catches DIDError.
        with mock.patch.object(did.socket, "getaddrinfo", return_value=_infos("0.0.0.0")):
            with self.assertRaises(did.DIDError):
                did._refuse_if_not_global("zero.example")
        self.assertTrue(issubclass(did.DIDError, Exception))
        self.assertEqual(str(ipaddress.ip_address("0.0.0.0")), "0.0.0.0")


if __name__ == "__main__":
    unittest.main()

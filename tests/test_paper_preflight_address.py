"""Regression tests for the paper_test preflight server-address check (no database, no connection).

PostgreSQL reports inet addresses with a netmask in some forms (127.0.0.1/32). The check must accept exactly
127.0.0.1 in either form and refuse every other address.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from paper_test_preflight import server_address_is_expected  # noqa: E402


class ExpectedLoopbackAddressTests(unittest.TestCase):
    def test_host_length_cidr_for_loopback_is_accepted(self):
        # Regression: PostgreSQL's inet text form returned "127.0.0.1/32", which the old exact compare refused.
        self.assertTrue(server_address_is_expected("127.0.0.1/32"))

    def test_bare_loopback_address_is_accepted(self):
        self.assertTrue(server_address_is_expected("127.0.0.1"))

    def test_surrounding_whitespace_is_tolerated_but_not_other_addresses(self):
        self.assertTrue(server_address_is_expected(" 127.0.0.1/32 "))


class RefusedAddressTests(unittest.TestCase):
    def test_different_ipv4_loopback_neighbour_is_refused(self):
        self.assertFalse(server_address_is_expected("127.0.0.2/32"))
        self.assertFalse(server_address_is_expected("127.0.0.2"))

    def test_other_private_and_public_addresses_are_refused(self):
        for value in ("10.0.0.1/32", "192.168.1.5", "8.8.8.8/32", "0.0.0.0"):
            with self.subTest(value=value):
                self.assertFalse(server_address_is_expected(value))

    def test_ipv6_loopback_is_refused(self):
        self.assertFalse(server_address_is_expected("::1/128"))
        self.assertFalse(server_address_is_expected("::1"))

    def test_wider_network_prefix_is_refused_even_if_it_starts_with_loopback(self):
        self.assertFalse(server_address_is_expected("127.0.0.1/24"))
        self.assertFalse(server_address_is_expected("127.0.0.0/8"))

    def test_hostnames_and_empty_values_are_refused(self):
        for value in ("localhost", "", "   ", None, 12700000001):
            with self.subTest(value=value):
                self.assertFalse(server_address_is_expected(value))

    def test_malformed_address_text_is_refused(self):
        for value in ("127.0.0.1.5", "127.0.0", "127.0.0.1/32/32", "not-an-ip"):
            with self.subTest(value=value):
                self.assertFalse(server_address_is_expected(value))


if __name__ == "__main__":
    unittest.main()

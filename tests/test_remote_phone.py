"""Pairing from anywhere: the Tailscale address is offered and the certificate stays the same."""
import socket
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from assistant import server, tls


def nets(**by_name):
    return {n: [types.SimpleNamespace(family=socket.AF_INET, address=ip)] for n, ip in by_name.items()}


class RemotePhoneTests(unittest.TestCase):
    def test_only_the_tailscale_adapter_counts(self):
        with mock.patch.object(server.psutil, "net_if_addrs",
                               return_value=nets(Tailscale="100.101.1.2", Ethernet="192.168.0.5", ISP="100.70.0.1")):
            self.assertEqual(server.remote_ips(), ["100.101.1.2"])
            self.assertEqual(server.lan_ips(), ["192.168.0.5"])

    def test_new_wifi_address_keeps_the_certificate_only_with_tailscale(self):
        for remote, same in ((["100.101.1.2"], True), ([], False)):
            with tempfile.TemporaryDirectory() as d, mock.patch.object(tls, "TLS_DIR", Path(d)), \
                    mock.patch.object(server, "remote_ips", return_value=remote), \
                    mock.patch.object(server, "lan_ips", side_effect=[["192.168.0.5"], ["192.168.0.9"]]):
                a, b = server.server_cert(), server.server_cert()
                self.assertEqual(a.fingerprint == b.fingerprint, same)
                self.assertIn((remote or ["192.168.0.5"])[0], a.sans)


if __name__ == "__main__":
    unittest.main()

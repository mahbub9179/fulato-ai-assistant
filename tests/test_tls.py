"""Unit and live integration tests for Wi-Fi TLS certificates, pinning, and dual-listener ServerControl."""
from __future__ import annotations

import datetime
import http.client
import json
import socket
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from assistant import accounts, devices, safety, secure, server, tls


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_port(host: str, port: int, timeout: float = 8.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.3):
                return
        except OSError:
            time.sleep(0.05)
    raise AssertionError(f"Port {host}:{port} did not open within {timeout}s")


class DummyAssistant:
    def __init__(self, port: int, tls_port: int, lan: bool = False):
        self.cfg = {
            "name": "FULATO",
            "lan": lan,
            "server": {"host": "127.0.0.1", "port": port, "tls_port": tls_port},
            "mode": "auto",
            "pc_access": False,
            "pc_access_locked": False,
            "mic_on": True,
            "llm": {"main": "test"},
        }
        self.ready = threading.Event()
        self.ready.set()
        self.error = None
        self.use_mic = False
        self.on_lan_change = None

    def online(self) -> bool:
        return False

    def mic_live(self) -> bool:
        return False


class TlsCertTests(unittest.TestCase):
    def test_fingerprint_normalize_and_format(self):
        raw_hex = "ab" * 32
        colon = ":".join(["AB"] * 32)
        self.assertEqual(tls.normalize_fingerprint(f"SHA256: {colon}"), raw_hex)
        self.assertEqual(tls.normalize_fingerprint("ab-ab-" + "ab" * 30), raw_hex)
        self.assertEqual(tls.format_fingerprint(raw_hex), colon)
        for bad in ("", "1234", "zz" * 32, "ab" * 31):
            with self.assertRaises(ValueError):
                tls.normalize_fingerprint(bad)

    def test_ensure_cert_generates_reuses_and_rotates(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            info1 = tls.ensure_cert(ips=["192.168.1.25"], tls_dir=d)
            self.assertTrue(info1.cert_path.is_file())
            self.assertTrue(info1.key_path.is_file())
            self.assertEqual(len(info1.fingerprint_hex), 64)
            self.assertEqual(info1.fingerprint, tls.format_fingerprint(info1.fingerprint_hex))
            self.assertIn("127.0.0.1", info1.sans)
            self.assertIn("::1", info1.sans)
            self.assertIn("localhost", info1.sans)
            self.assertIn("192.168.1.25", info1.sans)

            cert = x509.load_pem_x509_certificate(info1.cert_path.read_bytes())
            self.assertIsInstance(cert.public_key(), ec.EllipticCurvePublicKey)
            self.assertEqual(cert.public_key().curve.name, "secp256r1")
            fmt, hex64 = tls.cert_fingerprint(info1.cert_path.read_bytes())
            self.assertEqual(fmt, info1.fingerprint)
            self.assertEqual(hex64, info1.fingerprint_hex)

            # Reuse when unchanged
            info2 = tls.ensure_cert(ips=["192.168.1.25"], tls_dir=d)
            self.assertEqual(info2.fingerprint_hex, info1.fingerprint_hex)

            # Regenerate when a new LAN IP appears
            info3 = tls.ensure_cert(ips=["192.168.1.25", "10.0.0.5"], tls_dir=d)
            self.assertNotEqual(info3.fingerprint_hex, info1.fingerprint_hex)
            self.assertIn("10.0.0.5", info3.sans)

            # Regenerate on force=True
            info4 = tls.ensure_cert(ips=["192.168.1.25", "10.0.0.5"], force=True, tls_dir=d)
            self.assertNotEqual(info4.fingerprint_hex, info3.fingerprint_hex)

            # Regenerate on mismatched private key
            other_key = ec.generate_private_key(ec.SECP256R1())
            info4.key_path.write_bytes(
                other_key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
            info5 = tls.ensure_cert(ips=["192.168.1.25", "10.0.0.5"], tls_dir=d)
            self.assertNotEqual(info5.fingerprint_hex, info4.fingerprint_hex)

            # Regenerate on near-expiry (< 30 days)
            now = datetime.datetime.now(datetime.timezone.utc)
            short_key = ec.generate_private_key(ec.SECP256R1())
            subj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "short")])
            short_cert = (
                x509.CertificateBuilder()
                .subject_name(subj)
                .issuer_name(subj)
                .public_key(short_key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=5))
                .sign(short_key, hashes.SHA256())
            )
            info5.key_path.write_bytes(
                short_key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
            info5.cert_path.write_bytes(short_cert.public_bytes(serialization.Encoding.PEM))
            info6 = tls.ensure_cert(ips=["192.168.1.25", "10.0.0.5"], tls_dir=d)
            self.assertNotEqual(info6.fingerprint_hex, tls.cert_fingerprint(short_cert.public_bytes(serialization.Encoding.PEM))[1])


class ServerTlsIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data_dir = Path(self.tmp.name) / "data"
        self.data_dir.mkdir()
        self.tls_dir = self.data_dir / "tls"

        self.patches = [
            mock.patch.object(tls, "TLS_DIR", self.tls_dir),
            mock.patch.object(server, "DATA", self.data_dir),
            mock.patch.object(server, "lan_ips", return_value=["127.0.0.1"]),
            mock.patch.object(accounts, "ensure_admin"),
            mock.patch.object(accounts, "seal_admin_note"),
            mock.patch.object(safety, "attach"),
            mock.patch.object(secure, "lock_down"),
            mock.patch.object(secure, "migrate"),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def _start_server(self, lan: bool) -> tuple[server.ServerControl, DummyAssistant]:
        port = _free_port()
        tls_port = _free_port()
        while tls_port == port:
            tls_port = _free_port()
        hub = server.Hub("FULATO")
        asst = DummyAssistant(port, tls_port, lan=lan)
        srv = server.ServerControl(hub, asst, port, tls_port)
        srv.start(lan)
        self.addCleanup(srv.stop)
        _wait_port("127.0.0.1", port)
        if lan:
            _wait_port("127.0.0.1", tls_port)
        return srv, asst

    def test_lan_off_runs_only_loopback_http(self):
        srv, asst = self._start_server(lan=False)
        self.assertIsNone(srv.tls_server)
        conn = http.client.HTTPConnection("127.0.0.1", asst.cfg["server"]["port"], timeout=5)
        try:
            conn.request("GET", "/api/ping")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(body["app"], "offline-assistant")
        finally:
            conn.close()

    def test_lan_on_runs_http_and_tls_with_matching_fingerprint(self):
        srv, asst = self._start_server(lan=True)
        self.assertIsNotNone(srv.tls_server)
        self.assertIsNotNone(srv.tls_info)
        http_port = asst.cfg["server"]["port"]
        tls_port = asst.cfg["server"]["tls_port"]

        # Loopback HTTP still works
        c_http = http.client.HTTPConnection("127.0.0.1", http_port, timeout=5)
        try:
            c_http.request("GET", "/api/ping")
            self.assertEqual(c_http.getresponse().status, 200)
        finally:
            c_http.close()

        # TLS handshake completes with TLS 1.2+ and presents the pinned certificate
        ctx = ssl.create_default_context(cafile=str(srv.tls_info.cert_path))
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        with socket.create_connection(("127.0.0.1", tls_port), timeout=5) as raw:
            with ctx.wrap_socket(raw, server_hostname="localhost") as ssock:
                self.assertIn(ssock.version(), ("TLSv1.2", "TLSv1.3"))
                der = ssock.getpeercert(binary_form=True)
                _, presented_hex = tls.cert_fingerprint(der)
                self.assertEqual(presented_hex, srv.tls_info.fingerprint_hex)

        # HTTPS request succeeds
        c_https = http.client.HTTPSConnection("127.0.0.1", tls_port, context=ctx, timeout=5)
        try:
            c_https.request("GET", "/api/ping")
            resp = c_https.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertEqual(json.loads(resp.read().decode("utf-8"))["name"], "FULATO")
        finally:
            c_https.close()

        # Plain HTTP on the TLS port is rejected
        c_plain = http.client.HTTPConnection("127.0.0.1", tls_port, timeout=5)
        try:
            with self.assertRaises((http.client.HTTPException, OSError)):
                c_plain.request("GET", "/api/ping")
                c_plain.getresponse()
        finally:
            c_plain.close()

    def test_pair_and_tls_routes_access_control(self):
        srv, asst = self._start_server(lan=True)
        port = asst.cfg["server"]["port"]
        admin = {"id": "adm1", "role": "admin", "first": "Admin"}
        member = {"id": "mem1", "role": "user", "first": "Member"}

        def req(method: str, path: str, headers: dict[str, str] | None = None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                c.request(method, path, headers=headers or {})
                r = c.getresponse()
                return r.status, r.read()
            finally:
                c.close()

        # Local admin can read /api/pair, download cert, and rotate cert
        with mock.patch.object(accounts, "session_user", return_value=admin):
            st, body = req("GET", "/api/pair", {"X-Session": "s-adm"})
            self.assertEqual(st, 200)
            data = json.loads(body.decode("utf-8"))
            self.assertTrue(data["tls"])
            self.assertEqual(data["port"], asst.cfg["server"]["tls_port"])
            self.assertEqual(data["fingerprint_hex"], srv.tls_info.fingerprint_hex)
            self.assertEqual(data["fingerprint"], srv.tls_info.fingerprint)

            st_cert, cert_pem = req("GET", "/api/tls/cert", {"X-Session": "s-adm"})
            self.assertEqual(st_cert, 200)
            self.assertEqual(tls.cert_fingerprint(cert_pem)[1], data["fingerprint_hex"])

            st_rot, rot_body = req("POST", "/api/tls/rotate", {"X-Session": "s-adm"})
            self.assertEqual(st_rot, 200)
            rot = json.loads(rot_body.decode("utf-8"))
            self.assertNotEqual(rot["fingerprint_hex"], data["fingerprint_hex"])

        # Non-admin member is denied with 403
        with mock.patch.object(accounts, "session_user", return_value=member):
            for method, path in (("GET", "/api/pair"), ("GET", "/api/tls/cert"), ("POST", "/api/tls/rotate")):
                st, _ = req(method, path, {"X-Session": "s-mem"})
                self.assertEqual(st, 403, f"{method} {path}")

        # Remote (proxied/foreign host) caller is denied even with admin session and valid device token
        with mock.patch.object(devices, "check", return_value={"id": "d1"}), \
                mock.patch.object(accounts, "session_user", return_value=admin):
            for method, path in (("GET", "/api/pair"), ("GET", "/api/tls/cert"), ("POST", "/api/tls/rotate")):
                st, _ = req(
                    method,
                    path,
                    {"Host": "192.168.1.5:8766", "X-Token": "dev_tok", "X-Session": "s-adm"},
                )
                self.assertEqual(st, 403, f"remote {method} {path}")


if __name__ == "__main__":
    unittest.main()

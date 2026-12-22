"""Secrets on Mac and Linux: encrypted with a key from the keychain, and never lost when the keychain is missing or locked.
A pretend keychain stands in for the real one, so this runs on every system."""
import sys
import types
import unittest
from unittest import mock

from cryptography.fernet import Fernet

from assistant import secure

Fernet(Fernet.generate_key()).encrypt(b"x")  # its own start-up looks at sys.platform, so let that happen before the tests change it


class Chain(types.ModuleType):
    def __init__(self):
        super().__init__("keyring")
        self.store, self.locked = {}, False

    def get_password(self, a, b):
        if self.locked:
            raise RuntimeError("locked")
        return self.store.get((a, b))

    def set_password(self, a, b, v):
        if self.locked:
            raise RuntimeError("locked")
        self.store[a, b] = v


class Keychain(unittest.TestCase):
    def setUp(self):
        self.chain = Chain()
        for p in (mock.patch.object(secure.sys, "platform", "linux"), mock.patch.dict(sys.modules, {"keyring": self.chain}),
                  mock.patch.object(secure, "_ring_key", None)):
            p.start()
            self.addCleanup(p.stop)

    def test_sealed_and_opened(self):
        s = secure.seal("my-value")
        self.assertTrue(s.startswith("keyring:"))
        self.assertNotIn("my-value", s)
        self.assertEqual(secure.seal(s), s)
        secure._ring_key = None  # a new start
        self.assertEqual(secure.unseal(s), "my-value")
        self.assertEqual(len(self.chain.store), 1)
        self.assertEqual(secure.unseal("old plain value"), "old plain value")

    def test_a_locked_keychain_loses_nothing(self):
        s = secure.seal("my-value")
        kept = dict(self.chain.store)
        secure._ring_key, self.chain.locked = None, True
        with self.assertRaises(OSError):
            secure.unseal(s)
        self.assertEqual(secure.seal("new"), "new")  # kept as it is
        self.assertEqual(self.chain.store, kept)  # no second key
        self.chain.locked = False
        self.assertEqual(secure.unseal(s), "my-value")
        self.assertEqual(secure.unseal(secure.seal("new")), "new")  # sealed the next time it is saved

    def test_without_the_package(self):
        with mock.patch.dict(sys.modules, {"keyring": None}), self.assertLogs("secure"):
            self.assertEqual(secure.seal("v"), "v")

    def test_a_windows_value_elsewhere(self):
        with self.assertRaises(OSError):
            secure.unseal("dpapi:AAAA")


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class Windows(unittest.TestCase):
    def test_still_dpapi(self):
        s = secure.seal("my-value")
        self.assertTrue(s.startswith("dpapi:"))
        self.assertEqual(secure.unseal(s), "my-value")

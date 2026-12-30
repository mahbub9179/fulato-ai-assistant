"""Unit tests for Task T7: E2EE Phone-to-PC remote command relay."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import config, remote_relay, secure


class RemoteRelayTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.p_cfg = patch.object(config, "DATA", self.data_dir)
        self.p_seal = patch.object(secure, "seal", side_effect=lambda v: "SEALED:" + v)
        self.p_unseal = patch.object(secure, "unseal", side_effect=lambda v: v.removeprefix("SEALED:"))
        self.p_cfg.start()
        self.p_seal.start()
        self.p_unseal.start()
        remote_relay._seen_ids.clear()
        remote_relay._seen_set.clear()

    def tearDown(self):
        self.p_unseal.stop()
        self.p_seal.stop()
        self.p_cfg.stop()
        self._tmp.cleanup()

    def test_pair_encrypt_dispatch_and_secret_hidden(self):
        paired = remote_relay.create_device("My Android Phone")
        did, secret = paired["device_id"], paired["secret_b64"]
        listed = remote_relay.list_devices()
        self.assertEqual(len(listed), 1)
        self.assertNotIn("secret_b64", listed[0])
        self.assertNotIn("secret_sealed", listed[0])

        env = remote_relay.encrypt_command(did, secret, "pc_status", {})
        resp_env = remote_relay.dispatch_encrypted(env)
        dec = remote_relay.decrypt_response(secret, resp_env)
        self.assertTrue(dec["result"]["ok"])
        self.assertIn("cpu", dec["result"]["stats"])

        # pilot_status reads screen_pilot.pilot.status()
        env_ps = remote_relay.encrypt_command(did, secret, "pilot_status", {})
        dec_ps = remote_relay.decrypt_response(secret, remote_relay.dispatch_encrypted(env_ps))
        self.assertTrue(dec_ps["result"]["ok"])
        self.assertIsInstance(dec_ps["result"]["running"], bool)

        # safe_action delegates to screen_pilot._run_system_control
        from assistant import screen_pilot
        with patch.object(screen_pilot, "_run_system_control", return_value="Volume increased.") as mock_ctrl:
            env_vol = remote_relay.encrypt_command(did, secret, "safe_action", {"action": "volume_up"})
            dec_vol = remote_relay.decrypt_response(secret, remote_relay.dispatch_encrypted(env_vol))
        self.assertTrue(dec_vol["result"]["ok"])
        mock_ctrl.assert_called_once_with("volume_up")

        # file_preview allows safe text files and blocks .env / traversal; list_files hides .env
        desk = self.data_dir / "Desktop"
        desk.mkdir(exist_ok=True)
        (desk / "notes.txt").write_text("hello remote preview", encoding="utf-8")
        (desk / ".env").write_text("SECRET=1", encoding="utf-8")
        with patch.object(remote_relay, "_allowed_folder", return_value=desk.resolve()):
            env_ls = remote_relay.encrypt_command(did, secret, "list_files", {"folder": "desktop"})
            dec_ls = remote_relay.decrypt_response(secret, remote_relay.dispatch_encrypted(env_ls))
            names = [e["name"] for e in dec_ls["result"]["entries"]]
            self.assertIn("notes.txt", names)
            self.assertNotIn(".env", names)

            env_ok = remote_relay.encrypt_command(did, secret, "file_preview", {"folder": "desktop", "subpath": "notes.txt"})
            dec_ok = remote_relay.decrypt_response(secret, remote_relay.dispatch_encrypted(env_ok))
            self.assertTrue(dec_ok["result"]["ok"])
            self.assertEqual(dec_ok["result"]["text"], "hello remote preview")

            env_sec = remote_relay.encrypt_command(did, secret, "file_preview", {"folder": "desktop", "subpath": ".env"})
            dec_sec = remote_relay.decrypt_response(secret, remote_relay.dispatch_encrypted(env_sec))
            self.assertFalse(dec_sec["result"]["ok"])

    def test_replay_expired_tampered_and_disallowed_blocked(self):
        paired = remote_relay.create_device("Phone 2")
        did, secret = paired["device_id"], paired["secret_b64"]

        # Replay rejected
        env = remote_relay.encrypt_command(did, secret, "pc_status", {}, req_id="req-once-1")
        remote_relay.dispatch_encrypted(env)
        with self.assertRaises(ValueError):
            remote_relay.dispatch_encrypted(env)

        # Expired timestamp rejected
        stale = remote_relay.encrypt_command(did, secret, "pc_status", {}, ts=time.time() - 120)
        with self.assertRaises(ValueError):
            remote_relay.dispatch_encrypted(stale)

        # Tampered ciphertext rejected
        bad = dict(remote_relay.encrypt_command(did, secret, "pc_status", {}))
        bad["ciphertext_b64"] = "AA" + bad["ciphertext_b64"][2:]
        with self.assertRaises(ValueError):
            remote_relay.dispatch_encrypted(bad)

        # Path traversal blocked
        trav = remote_relay.encrypt_command(did, secret, "list_files", {"folder": "desktop", "subpath": "../../Windows"})
        resp = remote_relay.decrypt_response(secret, remote_relay.dispatch_encrypted(trav))
        self.assertFalse(resp["result"]["ok"])

        # Disallowed command blocked
        shell = remote_relay.encrypt_command(did, secret, "run_shell", {"cmd": "whoami"})
        resp2 = remote_relay.decrypt_response(secret, remote_relay.dispatch_encrypted(shell))
        self.assertFalse(resp2["result"]["ok"])

        # Revocation blocks immediately
        self.assertTrue(remote_relay.revoke_device(did))
        after = remote_relay.encrypt_command(did, secret, "pc_status", {})
        with self.assertRaises(ValueError):
            remote_relay.dispatch_encrypted(after)


if __name__ == "__main__":
    unittest.main()

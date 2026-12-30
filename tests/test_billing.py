"""Unit tests for Task T10: Cloud starter credits, Pro billing & BYOK."""
import hashlib
import hmac
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import billing, config


class BillingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.p_cfg = patch.object(config, "DATA", self.data_dir)
        self.p_cfg.start()

    def tearDown(self):
        self.p_cfg.stop()
        self._tmp.cleanup()

    def test_free_forever_mode_is_default_and_unlimited(self):
        uid = "u-free"
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FULATO_BILLING_ENABLED", None)
            self.assertFalse(billing.is_billing_enabled())
            st = billing.get_entitlement(uid)
            self.assertFalse(st["billing_enabled"])
            self.assertTrue(st["free_forever"])
            self.assertEqual(st["tier_name"], "100% Free · Unlimited")
            self.assertEqual(st["price_label"], "$0 Forever")
            # Unlimited in free mode: never blocks or deducts
            after = billing.consume_credit(uid, amount=5000, uses_byok=False)
            self.assertEqual(after["credits_used"], 0)
            self.assertTrue(after["free_forever"])

    def test_credits_byok_bypass_rollover_and_transitions(self):
        uid = "u-100"
        with patch.dict(os.environ, {"FULATO_BILLING_ENABLED": "1"}):
            self.assertTrue(billing.is_billing_enabled())
            st = billing.get_entitlement(uid)
            self.assertTrue(st["billing_enabled"])
            self.assertFalse(st["free_forever"])
            self.assertEqual(st["tier"], "free")
            self.assertEqual(st["tier_name"], "Free Starter")
            self.assertEqual(st["credits_limit"], 50)

            # BYOK never consumes credits
            st2 = billing.consume_credit(uid, amount=50, uses_byok=True)
            self.assertEqual(st2["credits_used"], 0)

            # Free Starter cap enforced when billing is enabled
            billing.consume_credit(uid, amount=50, uses_byok=False)
            with self.assertRaises(ValueError):
                billing.consume_credit(uid, amount=1, uses_byok=False)

            # Upgrade unlocks Pro quota; cancel reverts to Free Starter
            pro = billing.apply_subscription_event(uid, "pro", "active")
            self.assertEqual(pro["tier"], "pro")
            self.assertEqual(pro["credits_limit"], 2000)
            billing.consume_credit(uid, amount=1, uses_byok=False)

            canceled = billing.apply_subscription_event(uid, "pro", "canceled")
            self.assertEqual(canceled["tier"], "free")

            # Monthly rollover resets usage
            with patch.object(billing, "_current_month", return_value="2099-01"):
                rolled = billing.get_entitlement(uid)
                self.assertEqual(rolled["credits_used"], 0)

    def test_webhook_hmac_verification(self):
        body = b'{"uid":"u-1","tier":"pro","status":"active"}'
        secret = "whsec_test_secret_123"
        sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        self.assertTrue(billing.verify_webhook_signature(body, sig, secret))
        self.assertTrue(billing.verify_webhook_signature(body, "sha256=" + sig, secret))
        self.assertFalse(billing.verify_webhook_signature(body, sig, "wrong"))
        self.assertFalse(billing.verify_webhook_signature(b"{}", sig, secret))
        self.assertFalse(billing.verify_webhook_signature(body, "", secret))


if __name__ == "__main__":
    unittest.main()

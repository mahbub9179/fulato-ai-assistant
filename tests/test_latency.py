"""Unit tests for voice latency optimizations (TTS timeout/cooldown, streaming, LLM KV-cache, STT fast path)."""
from __future__ import annotations

import asyncio
import sys
import threading
import time
import types
import unittest
from types import SimpleNamespace
from unittest import mock

try:
    import numpy  # noqa: F401
    from assistant import brain, tools, voice_in, voice_out
except ImportError:
    with mock.patch.dict(sys.modules, {"numpy": types.ModuleType("numpy")}):
        from assistant import brain, tools, voice_in, voice_out


def _speaker_cfg(online_voices: bool = True) -> dict:
    return {
        "name": "FULATO",
        "tts": {"en": {"voice": "bm_george", "model": "models/tts/kokoro"}, "bn": {"model": "models/tts/chatterbox-bangla"}},
        "online": {"voices": online_voices, "bn_voice": "bn-BD-PradeepNeural", "en_voice": "en-GB-RyanNeural"},
        "voice_rate": 8,
        "voice_gain": 100,
    }


class SpeakerLatencyTests(unittest.TestCase):
    def _make_speaker(self, online_voices: bool = True) -> voice_out.Speaker:
        with mock.patch.object(voice_out.Speaker, "_load_bn"), \
                mock.patch.object(voice_out.Speaker, "_preload_kokoro"):
            sp = voice_out.Speaker(_speaker_cfg(online_voices))
        sp.bn_ready.set()
        sp.bn = object()
        return sp

    def test_online_tts_failure_triggers_cooldown_for_offline_languages(self):
        sp = self._make_speaker()
        with mock.patch.object(sp, "_synth_online", side_effect=RuntimeError("ws 1006")) as online_m, \
                mock.patch.object(sp, "_synth_bn", return_value=("bn-wav", 24000)) as bn_m, \
                mock.patch.object(sp, "_edge_voice", return_value="ar-SA-ZariyahNeural"):
            # First call tries online, fails, falls back to offline, and arms cooldown
            self.assertEqual(sp._synth_raw("হ্যালো", online=True), ("bn-wav", 24000))
            self.assertEqual(online_m.call_count, 1)
            self.assertEqual(bn_m.call_count, 1)
            self.assertGreater(sp._online_down_until, time.monotonic())

            # Subsequent calls within cooldown skip online TTS immediately
            self.assertEqual(sp._synth_raw("কেমন আছেন?", online=True), ("bn-wav", 24000))
            self.assertEqual(online_m.call_count, 1)
            self.assertEqual(bn_m.call_count, 2)

            # Language without an offline voice (Arabic) still attempts online TTS
            online_m.side_effect = None
            online_m.return_value = ("ar-wav", 24000)
            self.assertEqual(sp._synth_raw("مرحبا", online=True), ("ar-wav", 24000))
            self.assertEqual(online_m.call_count, 2)

    def test_synth_online_enforces_timeout_and_falls_back(self):
        sp = self._make_speaker()

        class SlowCommunicate:
            def __init__(self, *a, **kw):
                pass

            async def stream(self):
                await asyncio.sleep(1.0)
                if False:
                    yield {}

        fake_edge = types.SimpleNamespace(Communicate=SlowCommunicate)
        fake_sf = types.SimpleNamespace(read=lambda *a, **kw: ("wav", 24000))

        with mock.patch.dict(sys.modules, {"edge_tts": fake_edge, "soundfile": fake_sf}), \
                mock.patch.object(voice_out, "ONLINE_TTS_TIMEOUT", 0.05), \
                mock.patch.object(sp, "_synth_en", return_value=("kokoro-wav", 24000)) as en_m:
            t0 = time.monotonic()
            out = sp._synth_raw("Hello world", online=True)
            elapsed = time.monotonic() - t0
            self.assertEqual(out, ("kokoro-wav", 24000))
            self.assertEqual(en_m.call_count, 1)
            self.assertLess(elapsed, 0.5)
            self.assertGreater(sp._online_down_until, time.monotonic())

    def test_say_stream_flushes_immediately_on_dari_and_long_first_clause(self):
        sp = self._make_speaker()
        import queue
        q: queue.Queue = queue.Queue()
        got: list[str] = []
        first_ready = threading.Event()

        def fake_speak(parts, online, on_start=None):
            for p in parts:
                got.append(p)
                first_ready.set()

        with mock.patch.object(sp, "_speak", side_effect=fake_speak):
            th = threading.Thread(target=sp.say_stream, args=(q, False), daemon=True)
            th.start()
            # Bangla dari without trailing whitespace triggers speech immediately
            q.put("হ্যালো বন্ধু।")
            self.assertTrue(first_ready.wait(timeout=1.0))
            self.assertEqual(got[0], "হ্যালো বন্ধু।")
            q.put(None)
            th.join(timeout=1.0)

        # Long first clause breaks at comma after 55 chars even without sentence end
        sp2 = self._make_speaker()
        q2: queue.Queue = queue.Queue()
        got2: list[str] = []
        clause_ready = threading.Event()

        def fake_speak2(parts, online, on_start=None):
            for p in parts:
                got2.append(p)
                clause_ready.set()

        with mock.patch.object(sp2, "_speak", side_effect=fake_speak2):
            th2 = threading.Thread(target=sp2.say_stream, args=(q2, False), daemon=True)
            th2.start()
            q2.put("এটি একটি বেশ দীর্ঘ প্রথম বাক্যাংশ, যা এখনই বলা শুরু হবে এবং পরের অংশ")
            self.assertTrue(clause_ready.wait(timeout=1.0))
            self.assertEqual(got2[0], "এটি একটি বেশ দীর্ঘ প্রথম বাক্যাংশ,")
            q2.put(None)
            th2.join(timeout=1.0)


class BrainLatencyTests(unittest.TestCase):
    def _make_brain(self) -> brain.Brain:
        b = brain.Brain.__new__(brain.Brain)
        b.cfg = {
            "name": "FULATO",
            "name_bn": "",
            "owner_name": "Mahbub",
            "user_title": "",
            "languages": ["bn", "en"],
            "pc_access": False,
            "allow_commands": False,
            "mode": "offline",
            "online": {},
        }
        b.model = "qwen3.5:9b"
        b.history = []
        b._members = {}
        b.skills = None
        b.last_model = ""
        b.client = mock.MagicMock()
        return b

    def test_system_prompt_prefix_stable_and_num_ctx_consistent(self):
        b = self._make_brain()
        tok = tools.set_who({"id": "own1", "role": "admin", "first": "Mahbub"}, remote=False)
        try:
            sys_prompt = b.system_prompt(online=False)
            self.assertNotIn("Now:", sys_prompt)

            b.warm_up()
            warm_kw = b.client.chat.call_args.kwargs
            self.assertEqual(warm_kw["options"]["num_ctx"], brain.CHAT_CTX)
            self.assertEqual(warm_kw["messages"][0]["content"], sys_prompt)
            self.assertEqual(warm_kw["tools"], b._tools(False))

            b.client.chat.reset_mock()
            b.client.chat.return_value = SimpleNamespace(
                message=SimpleNamespace(content="হ্যালো!", tool_calls=None)
            )
            with mock.patch.object(b, "_owner_uid", return_value="own1"):
                reply = b._ask("hi", False, None, "bn", None)
            self.assertEqual(reply, "হ্যালো!")

            chat_kw = b.client.chat.call_args.kwargs
            self.assertEqual(chat_kw["options"]["num_ctx"], brain.CHAT_CTX)
            sent_msgs = chat_kw["messages"]
            self.assertEqual(sent_msgs[0]["content"], sys_prompt)
            self.assertTrue(sent_msgs[-3]["content"].startswith("Now: "))
            self.assertEqual(sent_msgs[-2]["content"], "hi")
        finally:
            tools._WHO.reset(tok)


class ListenerLatencyTests(unittest.TestCase):
    def _make_listener(self) -> voice_in.Listener:
        ln = voice_in.Listener.__new__(voice_in.Listener)
        ln.cfg = {"languages": ["bn", "en"]}
        ln.langs = ["bn", "en"]
        ln.main = "MAIN"
        ln.bangla = "BN"
        ln._last_lang = "en"
        ln._last_prob = 0.0
        return ln

    def test_quick_listen_uses_single_pass_for_confident_non_bangla(self):
        ln = self._make_listener()
        calls: list[tuple] = []

        def fake_run(model, audio, lang):
            calls.append((model, lang))
            ln._last_lang = "en"
            ln._last_prob = 0.92
            return "open notepad", -0.2, 0.05

        with mock.patch.object(ln, "_run", side_effect=fake_run):
            text, lang = ln.quick_listen(b"audio")
        self.assertEqual((text, lang), ("open notepad", "en"))
        self.assertEqual(calls, [("MAIN", None)])

    def test_quick_listen_checks_bangla_model_when_auto_is_bn_or_uncertain(self):
        ln = self._make_listener()
        calls: list[tuple] = []

        def fake_run(model, audio, lang):
            calls.append((model, lang))
            if lang is None:
                ln._last_lang = "bn"
                ln._last_prob = 0.45
                return "হ্যালো", -0.6, 0.05
            if model == "BN":
                return "হ্যালো কেমন আছো", -0.2, 0.05
            return "hello", -0.8, 0.05

        with mock.patch.object(ln, "_run", side_effect=fake_run):
            text, lang = ln.quick_listen(b"audio")
        self.assertEqual((text, lang), ("হ্যালো কেমন আছো", "bn"))
        # Auto pass + Bangla model pass + English pass (3 total; skips redundant main/bn)
        self.assertEqual(calls, [("MAIN", None), ("BN", "bn"), ("MAIN", "en")])

    def test_quick_listen_skips_english_pass_for_confident_bangla(self):
        ln = self._make_listener()
        calls: list[tuple] = []

        def fake_run(model, audio, lang):
            calls.append((model, lang))
            if lang is None:
                ln._last_lang = "bn"
                ln._last_prob = 0.95
                return "হ্যালো", -0.4, 0.05
            return "হ্যালো বন্ধু", -0.2, 0.05

        with mock.patch.object(ln, "_run", side_effect=fake_run):
            text, lang = ln.quick_listen(b"audio")
        self.assertEqual((text, lang), ("হ্যালো বন্ধু", "bn"))
        self.assertEqual(calls, [("MAIN", None), ("BN", "bn")])


if __name__ == "__main__":
    unittest.main()

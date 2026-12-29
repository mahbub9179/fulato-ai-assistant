"""Tests verifying API-first ultra-light resource mode (lazy Ollama, lazy TTS/STT, zero VRAM eviction)."""
from __future__ import annotations

import threading
import unittest
from unittest.mock import MagicMock, patch

from assistant import brain, core, voice_out


class TestLightweightApiFirstMode(unittest.TestCase):
    def test_brain_init_does_not_start_ollama(self):
        cfg = {"name": "FULATO", "mode": "auto", "llm": {"main": "gemma4:12b"}, "online": {}}
        with patch.object(brain, "ensure_ollama") as mock_ensure:
            b = brain.Brain(cfg, skills=None)
        mock_ensure.assert_not_called()
        self.assertIsNone(b.client)

    def test_brain_warm_up_skips_ollama_and_unloads_in_api_first_mode(self):
        cfg = {"name": "FULATO", "mode": "auto", "llm": {"main": "gemma4:12b"}, "online": {}}
        b = brain.Brain(cfg, skills=None)
        with (
            patch.object(brain.providers, "all_models", return_value=[{"value": "api:1/gemini-3-flash-preview"}]),
            patch.object(b, "unload_local_models", return_value=1) as mock_unload,
            patch.object(b, "_ensure_ollama_client") as mock_client,
        ):
            b.warm_up(online=True)
        mock_unload.assert_called_once()
        mock_client.assert_not_called()

    def test_brain_warm_up_runs_in_offline_mode(self):
        cfg = {"name": "FULATO", "mode": "offline", "llm": {"main": "gemma4:12b"}, "online": {}}
        b = brain.Brain(cfg, skills=None)
        fake_client = MagicMock()
        b.client = fake_client
        with (
            patch("assistant.router.fitted", return_value="gemma4:12b"),
            patch.object(b, "system_prompt", return_value="sys"),
            patch.object(b, "_tools", return_value=[]),
        ):
            b.warm_up(online=False)
        fake_client.chat.assert_called_once()

    def test_unload_local_models_evicts_loaded_models_and_handles_offline(self):
        cfg = {"name": "FULATO", "mode": "auto", "llm": {"main": "gemma4:12b"}, "online": {}}
        b = brain.Brain(cfg, skills=None)

        fake_get_resp = MagicMock(ok=True)
        fake_get_resp.json.return_value = {"models": [{"name": "gemma4:12b"}]}
        with (
            patch.object(brain.requests, "get", return_value=fake_get_resp),
            patch.object(brain.requests, "post") as mock_post,
        ):
            count = b.unload_local_models()
        self.assertEqual(count, 1)
        mock_post.assert_called_once()
        self.assertEqual(mock_post.call_args.kwargs["json"]["keep_alive"], 0)

        with patch.object(brain.requests, "get", side_effect=OSError("connection refused")):
            self.assertEqual(b.unload_local_models(), 0)

    def test_speaker_lazy_loads_offline_voices_in_api_mode(self):
        cfg = {
            "name": "FULATO",
            "mode": "auto",
            "tts": {"en": {"voice": "bm_george", "model": "models/tts/kokoro"}, "bn": {"model": "models/tts/cbx"}},
            "online": {"voices": True},
        }
        with (
            patch.object(voice_out.Speaker, "_load_bn") as mock_bn,
            patch.object(voice_out.Speaker, "_preload_kokoro") as mock_ko,
        ):
            sp = voice_out.Speaker(cfg)
            mock_bn.assert_not_called()
            mock_ko.assert_not_called()
            # Trigger on-demand Bengali load
            sp._ensure_bn_loaded()
            mock_bn.assert_called_once()

    def test_assistant_load_skips_eager_listener_and_picture_warm(self):
        cfg = {
            "name": "FULATO",
            "mode": "auto",
            "llm": {"main": "gemma4:12b"},
            "online": {"voices": True},
            "tts": {"en": {"voice": "bm_george", "model": "models/tts/kokoro"}, "bn": {"model": "models/tts/cbx"}},
            "catalog_core": False,
        }
        hub = MagicMock()
        asst = core.Assistant(cfg, hub, use_mic=True, use_voice=True)

        fake_brain = MagicMock()
        fake_brain.is_api_first.return_value = True
        with (
            patch("assistant.studio.start"),
            patch("assistant.brain.Brain", return_value=fake_brain),
            patch("assistant.voice_out.Speaker", return_value=MagicMock()),
            patch("assistant.voice_in.Listener") as mock_listener,
            patch("assistant.picture_ask.warm") as mock_pic_warm,
            patch("assistant.planner.Planner"),
            patch("assistant.tasks.Engine"),
            patch("assistant.video.start"),
            patch.object(asst, "online", return_value=True),
            patch.object(threading.Thread, "start"),
        ):
            asst.load()
        mock_listener.assert_not_called()
        mock_pic_warm.assert_not_called()
        self.assertIsNone(asst.listener)
        self.assertFalse(asst.cfg["mic_on"])
        self.assertTrue(asst.ready.is_set())


if __name__ == "__main__":
    unittest.main()

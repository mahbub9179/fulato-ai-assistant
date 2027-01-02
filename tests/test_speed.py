"""Quick answers: kept connections, streamed Claude answers, and models that rest after they failed."""
import json
import unittest
from unittest import mock

from assistant import providers, screen_pilot


class Reply:
    def __init__(self, code=200, body=None, events=None):
        self.status_code, self.ok, self._body = code, code < 400, body
        self.text = json.dumps(body)
        self.headers = {"content-type": "text/event-stream" if events else "application/json"}
        self._lines = [("data: " + json.dumps(e, ensure_ascii=False)).encode() for e in events or []]

    def json(self):
        return self._body

    def iter_lines(self, decode_unicode=False):
        return iter(self._lines)


CLAUDE = {"id": "a", "kind": "anthropic", "name": "Claude", "base_url": "https://x", "api_key": "k"}


class SpeedTests(unittest.TestCase):
    def test_claude_is_streamed_and_asked_again_without_unknown_fields(self):
        events = [
            {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "s"}},
            {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Olá "}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "there"}},
            {"type": "content_block_start", "index": 2, "content_block": {"type": "tool_use", "id": "t1", "name": "f", "input": {}}},
            {"type": "content_block_delta", "index": 2, "delta": {"type": "input_json_delta", "partial_json": '{"a":'}},
            {"type": "content_block_delta", "index": 2, "delta": {"type": "input_json_delta", "partial_json": "1}"}},
        ]
        sent, words = [], []
        replies = [Reply(400, {"error": "output_config: Extra inputs are not permitted"}), Reply(events=events)]

        def post(url, **kw):
            sent.append(json.loads(json.dumps(kw["json"])))
            return replies.pop(0)

        with mock.patch.object(providers, "_get", return_value=CLAUDE), mock.patch.object(providers.requests, "post", post):
            r = providers.chat("api:a/claude-haiku-5-5", [{"role": "user", "content": "hi"}], [], on_text=words.append)
        self.assertEqual(words, ["Olá ", "there"])
        self.assertEqual(r.message.tool_calls[0].function.arguments, {"a": 1})
        self.assertIn("output_config", sent[0])
        self.assertNotIn("output_config", sent[1])
        self.assertNotIn("temperature", sent[1])
        # what it thought goes back with the result of the tool
        _, msgs = providers._to_anthropic([{"role": "user", "content": "hi"}, r.message.raw,
                                           {"role": "tool", "tool_call_id": "t1", "content": "ok"}])
        self.assertEqual([b["type"] for b in msgs[1]["content"]], ["thinking", "text", "tool_use"])

    def test_a_gemini_model_that_failed_is_not_first_next_time(self):
        asked = []

        def post(url, **kw):
            model, think = url.split("/models/")[1].split(":")[0], kw["json"]["generationConfig"].get("thinkingConfig")
            asked.append((model, bool(think)))
            if model == "gemini-3.5-flash-lite":
                return Reply(404, {})
            return Reply(400, {}) if think else Reply(200, {"candidates": [{"content": {"parts": [
                {"text": "secret", "thought": True}, {"text": "ok"}]}}]})

        gem = {"api_key": "k", "models": ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash-lite-tts"]}
        with mock.patch.dict(screen_pilot._gemini_rest, clear=True), mock.patch.object(providers.requests, "post", post):
            self.assertEqual(screen_pilot._ask_gemini(gem, {"generationConfig": {}}, "t"), ("ok", "gemini-3.1-flash-lite"))
            self.assertEqual(asked[0], ("gemini-3.5-flash-lite", True))
            asked.clear()
            screen_pilot._ask_gemini(gem, {"generationConfig": {}}, "t")
            self.assertEqual([m for m, _ in asked], ["gemini-3.1-flash-lite"] * 2)

    def test_pilot_takes_the_quickest_model_of_each_key(self):
        keys = {"providers": [{"id": "g", "kind": "gemini"}, {"id": "o", "kind": "openai"}, {"id": "q", "kind": "groq"}]}
        names = ["o/gpt-6.2-sol", "o/gpt-6-luna", "q/openai/gpt-oss-20b", "g/gemini-3.8-flash", "g/gemini-3.5-flash-lite"]
        models = [{"value": "api:" + n, "vision": providers._is_vision_model(n)} for n in names]
        with mock.patch.object(providers, "_load", return_value=keys):
            self.assertEqual(providers.quickest(models), ["api:g/gemini-3.5-flash-lite", "api:o/gpt-6-luna", "api:g/gemini-3.8-flash",
                                                          "api:o/gpt-6.2-sol", "api:q/openai/gpt-oss-20b"])


if __name__ == "__main__":
    unittest.main()

"""Ears: microphone, voice activity detection, wake name and speech-to-text (all offline, on the GPU)."""
from __future__ import annotations

import collections
import logging
import queue
import re
import threading

import numpy as np

from .config import path

log = logging.getLogger("assistant.ears")
SR = 16000
BN_CHARS = re.compile(r"[ঀ-৿]")
FRAME = 512  # 32 ms, the size Silero VAD expects at 16 kHz

# Phrases Whisper tends to invent from silence or noise.
HALLUCINATIONS = {
    "", ".", "you", "thank you.", "thank you", "thanks for watching!", "thanks for watching.",
    "bye.", "subscribe", "সাবস্ক্রাইব করুন", "ধন্যবাদ।",
}



# said over an answer to make it stop
STOP_WORDS = {"stop", "wait", "quiet", "enough", "থামো", "থাম", "থামুন", "চুপ", "দাঁড়াও", "দাঁড়ান", "বন্ধ", "রুকো", "रुको", "बस", "चुप"}


def wake_list(cfg: dict) -> list[str]:
    """The locked name, the admin's wake words, and any extra names the user calls it by."""
    words = [cfg["name"], cfg.get("name_bn", ""), *cfg.get("wake_words", []), *cfg.get("call_names", [])]
    return list(dict.fromkeys(w.lower().strip() for w in words if str(w).strip()))


class Listener:
    def __init__(self, cfg: dict):
        import torch  # noqa: F401  (loads the CUDA libraries before CTranslate2)
        from faster_whisper import WhisperModel
        from silero_vad import load_silero_vad

        self.cfg = cfg
        self.langs = cfg.get("languages") or ["bn", "en"]
        self.wake_words = wake_list(cfg)
        st = cfg["stt"]
        log.info("loading speech models")
        self.vad = load_silero_vad()
        self.main = WhisperModel(str(path(st["main"])), device="cuda", compute_type="int8_float16")
        bn = path(st.get("bangla", ""))
        self.bangla = (WhisperModel(str(bn), device="cuda", compute_type="float16")
                       if (bn / "model.bin").exists() else None)
        self._q: queue.Queue = queue.Queue()
        self._muted = threading.Event()
        self._epoch = 0
        self._gq: queue.Queue | None = None  # what the microphone hears while FULATO talks
        self._carry: list = []
        self._guard_vad = None
        self._off = threading.Event()       # the user turned the microphone off: the device is closed
        self._on_again = threading.Event()
        if cfg.get("mic_on") is False:
            self._off.set()

    def set_on(self, on: bool) -> None:
        if on:
            self._off.clear()
            self._on_again.set()
        else:
            self._on_again.clear()
            self._off.set()
            self._epoch += 1

    @property
    def is_on(self) -> bool:
        return not self._off.is_set()

    # ── microphone ──────────────────────────────────────────────────────────
    def mute(self, guard=None):
        """guard: (what is being said, call this) while FULATO talks: nothing is taken as a command, but when a
        person starts to talk over it, the call stops the voice and their words are kept as the next phrase."""
        self._muted.set()
        self._epoch += 1
        self._carry = []
        if guard and self.is_on:
            self._gq = queue.Queue()
            threading.Thread(target=self._guard, args=(self._gq, *guard), daemon=True, name="interrupt").start()

    def unmute(self):
        gq, self._gq = self._gq, None
        if gq:
            gq.put(None)
        while not self._q.empty():
            self._q.get_nowait()
        self._epoch += 1
        if self._carry:  # the person is still talking: go on with what they already said
            for f in self._carry:
                self._q.put(f)
            while gq and not gq.empty():
                f = gq.get_nowait()
                if f is not None:
                    self._q.put(f)
        self._carry = []
        self._muted.clear()

    def _callback(self, indata, frames, t, status):
        if not self._muted.is_set():
            self._q.put(indata[:, 0].copy())
        elif (gq := self._gq) is not None:
            gq.put(indata[:, 0].copy())

    def _guard(self, gq: queue.Queue, said, stop) -> None:
        """Listens while FULATO talks. The microphone also hears FULATO itself, so a phrase only counts when its
        words are not the ones being spoken."""
        try:
            import torch
            if self._guard_vad is None:
                from silero_vad import load_silero_vad
                self._guard_vad = load_silero_vad()
            vad = self._guard_vad
            vad.reset_states()
            buf, voiced, silence, tried, seen = [], 0, 0, 0, 0
            pre: collections.deque = collections.deque(maxlen=10)
            while (frame := gq.get()) is not None:
                if len(frame) != FRAME:
                    continue
                if vad(torch.from_numpy(frame), SR).item() >= max(0.6, self.cfg["listen"]["vad_threshold"]):
                    buf = buf or list(pre)
                    voiced, silence = voiced + 1, 0
                elif buf:
                    silence += 1
                pre.append(frame)
                if not buf:
                    continue
                buf.append(frame)
                ended = silence * FRAME >= 0.5 * SR
                if voiced * FRAME >= 0.3 * SR and (ended or voiced - tried >= int(0.8 * SR / FRAME)):
                    tried = voiced
                    words = said()
                    last = np.concatenate(buf[-int(6 * SR / FRAME):])
                    # the last moment on its own too: a short "stop" gets lost in a long stretch of FULATO's own voice
                    heard = self._overheard(last, words)
                    unsure = self.is_person(heard, words) and not self._says_stop(heard, words)
                    seen = seen + 1 if unsure else 0  # a cut-off word is easily misheard: other words must come twice
                    if seen >= 2 or (unsure and ended and voiced * FRAME > SR) or \
                            self._says_stop(heard, words) or (
                            len(last) > 2 * SR and self._says_stop(self._overheard(last[-int(1.4 * SR):], words), words)):
                        if gq is self._gq:
                            self._carry = buf
                            stop()
                        return
                if ended:
                    buf, voiced, silence, tried, seen = [], 0, 0, 0, 0
        except Exception:
            log.exception("listening while talking failed")

    def _overheard(self, audio, said: str) -> str:
        def run(model, lang):
            segs, info = model.transcribe(audio, language=lang, beam_size=1, condition_on_previous_text=False)
            segs = [s for s in segs if s.no_speech_prob < 0.6 and s.avg_logprob > -1.0]
            return " ".join(s.text for s in segs).strip(), info.language
        if self.bangla and BN_CHARS.search(said):  # its own Bangla, cut short, is easily taken for another language
            return run(self.bangla, "bn")[0]
        text, lang = run(self.main, None)
        return run(self.bangla, "bn")[0] if lang == "bn" and self.bangla else text

    def is_person(self, heard: str, said: str) -> bool:
        from rapidfuzz import fuzz
        words = self._words(heard)
        if not words or heard.lower().strip() in HALLUCINATIONS:
            return False
        own = self._words(said)
        new = [not any(fuzz.ratio(w, o) >= 74 for o in own) for w in words]
        fresh = [w for w, n in zip(words, new) if n]
        if self._says_stop(heard, said) or (fresh and self.heard_name(" ".join(fresh))):
            return True
        run = max((len(r) for r in "".join("x" if n else " " for n in new).split()), default=0)
        return run >= 3 or (len(fresh) >= 2 and len(fresh) >= 0.6 * len(words))

    def _says_stop(self, heard: str, said: str) -> bool:
        return bool(STOP_WORDS & set(self._words(heard)) - set(self._words(said)))

    def only_stop(self, text: str) -> bool:
        """"Stop", "থামো": the voice is already silent, there is nothing more to do."""
        words = self._words(self.strip_name(text))
        return bool(words) and len(words) <= 3 and all(w in STOP_WORDS or w in ("please", "now", "এখন", "a", "it") for w in words)

    def utterances(self):
        """Yield one float32 array per spoken phrase, cut by voice activity detection."""
        import sounddevice as sd
        import torch

        L = self.cfg["listen"]
        th, silence_limit = L["vad_threshold"], int(L["silence_ms"] / 1000 * SR)
        max_len = int(L["max_seconds"] * SR)
        pre = collections.deque(maxlen=10)  # 320 ms kept before speech starts
        while True:
            if self._off.is_set():  # microphone turned off by the user: keep the device closed
                log.info("microphone off")
                self._on_again.wait()
            yield from self._open_stream(sd, torch, th, silence_limit, max_len, pre)

    def _open_stream(self, sd, torch, th, silence_limit, max_len, pre):
        buf, speaking, silence, epoch = [], False, 0, self._epoch
        while not self._q.empty():
            self._q.get_nowait()
        with sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=FRAME,
                            callback=self._callback):
            log.info("microphone open")
            while not self._off.is_set():
                try:
                    frame = self._q.get(timeout=0.5)
                except queue.Empty:
                    continue
                if epoch != self._epoch:  # we were muted while speaking: start clean
                    buf, speaking, silence, epoch = [], False, 0, self._epoch
                    pre.clear()
                    self.vad.reset_states()
                if len(frame) != FRAME:
                    continue
                p = self.vad(torch.from_numpy(frame), SR).item()
                if p >= th:
                    if not speaking:
                        speaking, buf = True, list(pre)
                    buf.append(frame)
                    silence = 0
                elif speaking:
                    buf.append(frame)
                    silence += FRAME
                else:
                    pre.append(frame)
                if speaking and (silence >= silence_limit or len(buf) * FRAME >= max_len):
                    audio = np.concatenate(buf)
                    buf, speaking, silence = [], False, 0
                    self.vad.reset_states()
                    if len(audio) >= int(0.35 * SR):
                        yield audio

    # ── speech to text ──────────────────────────────────────────────────────
    def _run(self, model, audio, lang):
        segs, info = model.transcribe(audio, language=lang, beam_size=1, temperature=(0.0, 0.4), condition_on_previous_text=False)
        segs = list(segs)
        self._last_lang = info.language
        self._last_prob = float(getattr(info, "language_probability", 0) or 0)
        if not segs:
            return "", -9.0, 1.0
        return (" ".join(s.text for s in segs).strip(), float(np.mean([s.avg_logprob for s in segs])),
                float(np.mean([s.no_speech_prob for s in segs])))

    def quick_listen(self, audio) -> tuple[str, str]:
        """Rough transcript plus the spoken language.

        Runs auto-detection first for a 1-pass fast path on confident non-Bangla speech, and compares
        configured languages (using the Bangla model when available) for Bangla or uncertain speech."""
        auto_text, auto_lp, auto_nsp = self._run(self.main, audio, None)
        auto, sure = getattr(self, "_last_lang", "en"), getattr(self, "_last_prob", 0.0)
        if auto != "bn" and sure >= 0.75 and auto_lp > -0.7 and auto_text:
            log.info("heard lang=%s (whisper guess %s %.2f), %d letters", auto, auto, sure, len(auto_text))
            return ("" if auto_nsp > 0.7 else auto_text), auto
        if auto == "bn" and sure >= 0.75:
            if self.bangla:
                bn_text, bn_lp, bn_nsp = self._run(self.bangla, audio, "bn")
                if bn_text and BN_CHARS.search(bn_text) and bn_lp >= auto_lp - 0.35:
                    log.info("heard lang=bn (whisper guess %s %.2f), %d letters", auto, sure, len(bn_text))
                    return ("" if bn_nsp > 0.7 else bn_text), "bn"
            log.info("heard lang=bn (whisper guess %s %.2f), %d letters", auto, sure, len(auto_text))
            return ("" if auto_nsp > 0.7 else auto_text), "bn"

        best = None
        tried = {}
        for lang in self.langs:
            if lang == auto and not (lang == "bn" and self.bangla):
                text, lp, nsp = auto_text, auto_lp, auto_nsp
            else:
                model = self.bangla if (lang == "bn" and self.bangla) else self.main
                text, lp, nsp = self._run(model, audio, lang)
            if lang == "bn" and not BN_CHARS.search(text):
                lp -= 0.3  # the Bangla model wrote Latin letters: it was English
            tried[lang] = (lang, text, lp, nsp)
            if best is None or lp > best[2]:
                best = (lang, text, lp, nsp)
        if best is None or (auto not in self.langs and auto_lp > best[2] + 0.15):
            best = (auto, auto_text, auto_lp, auto_nsp)
        elif best[0] == "bn" and auto != "bn" and sure >= 0.8:
            # The Bangla model also writes English (or Hindi...) speech in Bangla letters, quite confidently.
            # When Whisper itself is sure it heard another language, trust that.
            alt = tried.get(auto) or (auto, auto_text, auto_lp, auto_nsp)
            if alt[1] and alt[2] > best[2] - 0.7:
                best = alt
        log.info("heard lang=%s (whisper guess %s %.2f), %d letters", best[0], auto, sure, len(best[1]))
        lang, text, _, nsp = best
        return ("" if nsp > 0.7 else text), lang

    def name_called(self, audio) -> bool:
        """Is the wake name in this phrase? Runs for everything said near the microphone, so it must stay light: one
        short try per language, and none of Whisper's repeated tries, which can take many seconds on music or noise."""
        most = min(200, 30 + int(len(audio) / SR * 12))  # nobody says more words than this in that time
        for lang in sorted(self.langs, key=lambda x: x == "bn" and bool(self.bangla)):
            model = self.bangla if lang == "bn" and self.bangla else self.main
            segs, _ = model.transcribe(audio, language=lang, beam_size=1, temperature=0.0, max_new_tokens=most,
                                       without_timestamps=True, condition_on_previous_text=False)
            if self.heard_name(" ".join(s.text for s in segs)):
                return True
        return False

    def transcribe(self, audio, lang: str) -> str:
        model = self.bangla if (lang == "bn" and self.bangla) else self.main
        segs, _ = model.transcribe(audio, language=lang, beam_size=2, condition_on_previous_text=False)
        text = " ".join(s.text for s in segs).strip()
        return "" if text.lower() in HALLUCINATIONS else text

    # ── wake name ───────────────────────────────────────────────────────────
    def _words(self, text):
        return re.findall(r"[\wঀ-৿]+", text.lower())

    def heard_name(self, text: str) -> bool:
        from rapidfuzz import fuzz
        words = self._words(text)
        for ww in self.wake_words:
            if " " in ww:
                if fuzz.partial_ratio(ww, text.lower()) >= 85:
                    return True
            elif any(fuzz.ratio(w, ww) >= 78 for w in words):
                return True
        return False

    def strip_name(self, text: str) -> str:
        """Remove the wake name (and a leading hey/ok) from a command."""
        from rapidfuzz import fuzz
        out = text
        for token in re.findall(r"[\wঀ-৿]+", text):
            if any(fuzz.ratio(token.lower(), ww) >= 78 for ww in self.wake_words if " " not in ww):
                out = out.replace(token, "", 1)
        for ww in self.wake_words:
            if " " in ww:
                out = re.sub(re.escape(ww), "", out, flags=re.I)
        out = re.sub(r"^\W*(hey|hi|ok|okay|হেই|হে|এই)\b\W*", "", out.strip(), flags=re.I)
        return out.strip(" ,.!?।")

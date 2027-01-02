"""The assistant itself: joins ears, mouth, brain and hands, and serves every client
(the PC microphone, the desktop app, a browser on localhost and the phone app)."""
from __future__ import annotations

import base64
import logging
import os
import queue
import socket
import tempfile
import threading
import time

from . import config, providers, tools

log = logging.getLogger("assistant.core")
KOKORO_VOICES = ["bm_george", "bm_lewis", "bm_daniel", "bm_fable", "am_michael", "am_adam", "am_echo",
                 "af_heart", "af_bella", "bf_emma", "bf_isabella"]
ONLINE_VOICES = {"bn": ["bn-BD-NabanitaNeural", "bn-BD-PradeepNeural", "bn-IN-TanishaaNeural", "bn-IN-BashkarNeural"],
                 "en": ["en-GB-RyanNeural", "en-GB-SoniaNeural", "en-US-GuyNeural", "en-US-AriaNeural"]}


class Assistant:
    def __init__(self, cfg: dict, hub, use_mic: bool = True, use_voice: bool = True):
        self.cfg, self.hub = cfg, hub
        self.use_mic, self.use_voice = use_mic, use_voice
        self._alarm_stop = threading.Event()
        self._stop = threading.Event()
        self._cancel_lock = threading.Lock()
        self._cancel_events: dict[str, threading.Event] = {}
        self.brain = self.speaker = self.listener = None
        self._cut_in = False  # the next phrase was said over an answer
        self.await_command = 0.0  # until then the next phrase is a command even without the name
        self.ready = threading.Event()
        self.error = ""
        self.last_active = 0.0
        self._lock = threading.Lock()
        self._net = (0.0, False)
        self.pc_queue: queue.Queue = queue.Queue()
        self.on_lan_change = None  # set by main: restarts the server on the new address
        from .skills import Skills
        from .catalog import Catalog
        self.skills = Skills(hub)
        self.catalog = Catalog(self.skills, hub)
        # A new install gets the reviewed core bundle once, in the background (Admin > Catalog can turn this off).
        self.catalog.first_run(self.cfg.get("catalog_core", True))

    # ── start-up ────────────────────────────────────────────────────────────
    def status(self, msg: str) -> None:
        log.info(msg)
        self.hub.emit("status", text=msg)

    def load(self) -> None:
        try:
            from .brain import Brain
            self.status("Starting the AI brain...")
            self.brain = Brain(self.cfg, self.skills)
            if self.use_voice:
                try:
                    from .voice_out import Speaker
                    self.status("Loading voices...")
                    self.speaker = Speaker(self.cfg)
                    from . import screen_pilot
                    screen_pilot.pilot.set_speaker(self.speaker)
                except Exception as e:
                    log.info("Offline voice output not installed (API-only mode): %s", e)
                    self.speaker = None
                if self.use_mic:
                    # Keep offline STT/VAD completely unloaded on boot (0 GPU VRAM, ~1 GB RAM saved).
                    # Bloom manages its own lightweight mic stream; legacy PC wake-word
                    # listener is loaded lazily only if the user explicitly turns it on.
                    self.listener = None
                    self.cfg["mic_on"] = False
                if self.speaker:
                    self.speaker.listener = None
                    self.set_interrupt()
            self.status("Preparing assistant...")
            threading.Thread(target=tools._store_apps, daemon=True).start()  # app list ready before the first 'open X'
            online_now = self.online()
            if self.brain.is_api_first(online_now):
                # API-first mode: ready immediately; evict any lingering local Ollama model in background.
                threading.Thread(target=self.brain.warm_up, kwargs={"online": True}, daemon=True, name="brain-evict").start()
            else:
                threading.Thread(target=self.brain.warm_up, kwargs={"online": online_now}, daemon=True, name="brain-warm").start()
            self.ready.set()
            self.hub.emit("state", state="idle")
            self.status("Ready")
            try:
                from . import screen_pilot
                if self.speaker:
                    screen_pilot.pilot.set_speaker(self.speaker)
                screen_pilot.pilot.ready(lambda: self.set_mic(False))
            except Exception:
                log.exception("Bloom could not get ready")
            threading.Thread(target=self._pc_worker, daemon=True, name="pc-worker").start()
            tools._ctx["say_later"] = lambda t: self.pc_queue.put((t, "__say__", None))
            from .companion import Companion
            self.companion = Companion(self)
            if self.cfg.get("companion", False):
                self.companion.start()
            from .planner import Planner
            Planner(self).start()
            from .tasks import Engine
            self.tasks = Engine(self)
            if self.cfg.get("auto_update", True):
                def _bg_update():
                    from . import updater
                    updater.set_on_installed_callback(lambda ver: self.hub.emit("update_installed", version=ver))
                    updater.finish_exe()  # a new FULATO.exe that could not be put in place while the old one ran
                    time.sleep(15)
                    while not self._stop.is_set():
                        try:
                            if self.internet():
                                updater.auto_update_if_available()
                        except Exception:
                            pass
                        if self._stop.wait(1800):
                            break
                threading.Thread(target=_bg_update, daemon=True, name="auto-updater").start()
            def _online_settings():
                from . import accounts
                while not self._stop.is_set():
                    try:
                        if self.internet() and accounts.refresh_online():
                            self.hub.emit("site", site=accounts.public_site())
                    except Exception:
                        pass  # not reachable: the last saved settings stay
                    if self._stop.wait(600):
                        break
            threading.Thread(target=_online_settings, daemon=True, name="online-settings").start()
            # Silent boot: never speak unsolicited announcements on startup.
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            log.exception("start-up failed")
            self.hub.emit("state", state="error")
            self.status("Start-up failed: " + self.error)

    # ── online / offline ────────────────────────────────────────────────────
    def internet(self) -> bool:
        t, ok = self._net
        if time.time() - t > 30:
            try:
                socket.create_connection(("1.1.1.1", 53), timeout=1.5).close()
                ok = True
            except OSError:
                ok = False
            self._net = (time.time(), ok)
        return ok

    def online(self) -> bool:
        return self.cfg.get("mode", "auto") != "offline" and self.internet()

    # ── conversation ────────────────────────────────────────────────────────
    def cancel_generation(self, uid: str = "", is_admin: bool = False) -> bool:
        """Cancel any active/queued reply generation for this user (and stop PC speech for admin)."""
        keys = {uid or "__owner__"}
        if is_admin:
            keys.add("__owner__")
        with self._cancel_lock:
            for k in keys:
                ev = self._cancel_events.get(k)
                if ev is not None:
                    ev.set()
        kept: list = []
        while True:
            try:
                item = self.pc_queue.get_nowait()
            except queue.Empty:
                break
            src = item[1] if len(item) > 1 else ""
            who = item[4] if len(item) > 4 else None
            item_uid = (who or {}).get("uid", "") if isinstance(who, dict) else ""
            if src in ("__alarm__", "__remind__", "__say__"):
                kept.append(item)
            elif item_uid and item_uid in keys:
                continue
            elif is_admin and not item_uid:
                continue
            else:
                kept.append(item)
        for item in kept:
            self.pc_queue.put(item)
        if is_admin:
            self.stop_speaking()
        self.hub.emit("cancelled")
        self.hub.emit("state", state="listening" if self.mic_live() else "idle")
        return True

    def ask(self, text: str, source: str, images: list[str] | None = None, on_text=None, settle: bool = True,
            model: str = "", online: bool | None = None, failed: list | None = None) -> str:
        """failed: gets the reason when there is no real answer. online: False keeps this one answer off the internet (a member's own Offline choice)."""
        from .brain import CancelledError
        if not self.ready.wait(300):
            return "I am still starting, please try again in a moment."
        uid = tools.who()["uid"] or "__owner__"
        cancel_ev = threading.Event()
        with self._cancel_lock:
            self._cancel_events[uid] = cancel_ev

        def check_cancel() -> None:
            if cancel_ev.is_set():
                raise CancelledError()

        self.hub.emit("user", text=text, source=source, images=len(images or []))
        if self.speaker and source not in ("voice", "phone-voice"):
            from .voice_out import text_lang
            self.speaker.lang_hint = text_lang(text)
        self.hub.emit("state", state="thinking")
        reply = self._picture_edit(text, source, images) if images else ""
        if reply:
            if on_text:
                on_text(reply)
            if settle:
                self.hub.emit("state", state="listening" if self.mic_live() else "idle")
            with self._cancel_lock:
                if self._cancel_events.get(uid) is cancel_ev:
                    self._cancel_events.pop(uid, None)
            return reply
        online = self.online() if online is None else online and self.online()
        try:
            check_cancel()
            lang = getattr(self.speaker, "lang_hint", "") if self.speaker else ""
            if on_text is None and source in ("phone", "app"):  # an app: show the words while they are written
                def _on_piece(piece: str) -> None:
                    check_cancel()
                    self.hub.emit("partial", text=piece, source=source)
                on_text = _on_piece
            with self._lock:
                check_cancel()
                reply = None if model else self._auto(text, online, images, lang, on_text, stop=check_cancel)
                if reply is None:
                    reply = self.brain.ask(text, online=online, images=images, lang=lang, on_text=on_text, model=model, stop=check_cancel)
            check_cancel()
            if model:
                from . import workspace
                workspace.record(model, True)
        except CancelledError:
            self.hub.emit("cancelled")
            if settle:
                self.hub.emit("state", state="listening" if self.mic_live() else "idle")
            return ""
        except Exception as e:
            if model:
                from . import workspace
                workspace.record(model, False, workspace.readable(e))
            log.exception("brain failed")
            from .workspace import readable
            if failed is not None:
                failed.append(readable(e))
            reply = (f"The model {model} could not answer. {readable(e)} Choose Auto or another model." if model
                     else f"Sorry, something went wrong: {e}")
            if self.brain:
                self.brain.last_model = ""
        finally:
            with self._cancel_lock:
                if self._cancel_events.get(uid) is cancel_ev:
                    self._cancel_events.pop(uid, None)
        if cancel_ev.is_set():
            self.hub.emit("cancelled")
            if settle:
                self.hub.emit("state", state="listening" if self.mic_live() else "idle")
            return ""
        used_model = getattr(self.brain, "last_model", "")
        self.hub.emit("reply", text=reply, source=source, model=used_model)
        try:
            from . import chats
            persist_uid = tools.who()["uid"] or (self.brain._owner_uid() if self.brain else "owner")
            if persist_uid and reply and (text or "").strip():
                chats.append_turn(persist_uid, text, reply, model=used_model)
        except Exception:
            log.debug("could not persist chat turn", exc_info=True)
        if settle:
            self.hub.emit("state", state="listening" if self.mic_live() else "idle")
        return reply

    def _auto(self, text: str, online: bool, images: list[str] | None, lang: str, on_text, stop=None) -> str | None:
        """Auto with an AI account connected: its best model for this message. None: the model on this PC answers."""
        from .brain import CancelledError
        from . import router, workspace
        if not online or (not images and self.brain.quick(text)):
            return None
        if self.cfg.get("mode") == "online" and self.cfg.get("online", {}).get("llm") and providers.account() == "":
            return None  # the owner chose one online model in Settings: the brain uses exactly that
        for model in router.online_models(text, bool(images), workspace._health)[:2]:
            if stop:
                stop()
            self.brain.acted = []
            try:
                reply = self.brain.ask(text, online=True, images=images, lang=lang, on_text=on_text, model=model,
                                       limit=router.TIMEOUT, stop=stop)
                if reply != "...":
                    return reply
                raise RuntimeError("it returned an empty answer")
            except CancelledError:
                raise
            except Exception as e:
                router.failed(model, e)
                if self.brain.acted:  # it already did something on the PC: never do that twice
                    raise
        return None

    def _picture_edit(self, text: str, source: str, images: list[str]) -> str:
        """"Remove the background" with a picture: done here with a free model, not talked about by the chat model."""
        from . import picture_ask
        color = picture_ask.background_ask(text)
        if color is None:
            return ""
        thumbs = []
        try:
            thumbs = [picture_ask.cut(i, color) for i in images[:4]]
            reply = picture_ask.said(text, color)
        except ValueError as e:
            reply = str(e)
        except Exception:
            log.exception("background removal failed")
            reply = "The background could not be removed from this picture. Try another picture."
        self.hub.emit("reply", text=reply, source=source, model="On this PC", **({"thumbs": thumbs} if thumbs else {}))
        return reply

    def answer_aloud(self, text: str, source: str, images: list[str] | None = None, model: str = "") -> str:
        """Answer and speak on the PC, starting to talk as soon as the first sentence is written."""
        if not self.speaker:
            return self.ask(text, source, images, model=model)
        q: queue.Queue = queue.Queue()
        streamed: list[str] = []
        th = threading.Thread(target=self.speaker.say_stream, daemon=True, name="speak-stream",
                              args=(q, self.online(), lambda: self.hub.emit("state", state="speaking")))
        th.start()

        def feed(piece: str) -> None:
            streamed.append(piece)
            q.put(piece)
            self.hub.emit("partial", text=piece, source=source)

        reply = ""
        try:
            reply = self.ask(text, source, images, on_text=feed, settle=False, model=model)
        finally:
            if not reply:
                self.stop_speaking()
            elif not streamed:
                q.put(reply)
            q.put(None)
        th.join()
        self.last_active = time.time()
        self.hub.emit("state", state="listening" if self.mic_live() else "idle")
        return reply

    def submit_pc(self, text: str, source: str = "pc", images: list[str] | None = None, model: str = "") -> None:
        """A command whose answer is spoken on the PC (PC mic, desktop app, browser on this PC)."""
        from . import tools
        who = tools._WHO.get()  # the account that asked: its answer goes to it, not to whoever the PC thinks is talking
        self.pc_queue.put((text, source, images, model, who))

    def _pc_worker(self) -> None:
        while True:
            text, source, images, *more = self.pc_queue.get()
            who = more[1] if len(more) > 1 else None
            more = more[:1]
            if source in ("__alarm__", "__remind__"):
                self._ring(text, source == "__alarm__")
                continue
            if source == "__say__":  # long text to read aloud (books, documents), after the current reply
                self.hub.emit("status", text="Reading aloud… (press stop to end)")
                self.say_pc(text)
                continue
            from . import tools
            tok = tools._WHO.set(who)
            try:
                self.answer_aloud(text, source, images, *more)
            finally:
                tools._WHO.reset(tok)

    def _ring(self, text: str, alarm: bool) -> None:
        """Alarm: ring and say the label up to 3 times (Stop ends it). Reminder: one chime, then the text."""
        from .planner import chime
        self._alarm_stop.clear()
        for r in range(3 if alarm else 1):
            if self._alarm_stop.is_set():
                break
            try:
                chime("alarm" if alarm else "remind")
            except Exception:
                log.exception("chime failed")
            if self._alarm_stop.is_set():
                break
            self.say_pc(text)
            time.sleep(1.5 if alarm else 0)

    def say_pc(self, text: str) -> None:
        if self.speaker:
            self.hub.emit("state", state="speaking")
            try:
                self.speaker.say(text, online=self.online())
            except Exception:
                log.exception("speaking failed")
        self.last_active = time.time()
        self.hub.emit("state", state="listening" if self.mic_live() else "idle")

    def interrupted(self) -> None:
        """Somebody started to talk over the spoken answer: be quiet and take what they say as the next command."""
        log.info("interrupted by speech")
        self._cut_in = True
        self.await_command = time.time() + self.cfg["listen"]["follow_up_seconds"] + 5
        self.stop_speaking()
        self.hub.emit("status", text="Listening…")

    def set_interrupt(self) -> None:
        if self.speaker:
            self.speaker.interrupted = self.interrupted if self.cfg.get("interrupt", True) else None

    def stop_speaking(self) -> None:
        self._alarm_stop.set()
        if self.speaker:
            self.speaker.stop()

    def _ensure_listener(self) -> None:
        if self.listener is not None or not self.use_mic:
            return
        try:
            from .voice_in import Listener
            self.listener = Listener(self.cfg)
            if self.speaker:
                self.speaker.listener = self.listener
                self.set_interrupt()
        except Exception as e:
            log.info("Offline speech models not installed (API-only mode): %s", e)
            self.listener = None

    def set_mic(self, on: bool) -> None:
        """Turn the PC microphone on or off. Off closes the device: nothing is heard until it is turned on."""
        self.cfg["mic_on"] = bool(on)
        config.save(self.cfg)
        if on and self.listener is None:
            self._ensure_listener()
        if self.listener:
            self.listener.set_on(bool(on))
        self.hub.emit("mic", on=bool(on))
        self.hub.emit("state", state="listening" if self.mic_live() else "idle")

    def mic_live(self) -> bool:
        return bool(self.use_mic and self.listener and self.listener.is_on)

    def listen_now(self) -> None:
        """Push-to-talk: the next phrase is a command even without the wake name."""
        if self.listener is None and self.use_mic:
            self._ensure_listener()
        if self.listener and not self.listener.is_on:
            self.set_mic(True)  # pressing "listen" means the user wants to be heard now
        self.last_active = time.time() + 4
        self.await_command = time.time() + 12
        self.hub.emit("state", state="listening", active=True)

    def voice_from_phone(self, data: bytes, suffix: str, speak_reply: bool = True, need_name: bool = False) -> dict:
        """Audio recorded on the phone → text → answer → reply audio for the phone to play."""
        if not self.ready.wait(300) or not self.listener:
            return {"heard": "", "reply": "Voice is not ready on the PC yet.", "audio": None}
        from faster_whisper import decode_audio
        fd, tmp = tempfile.mkstemp(suffix=suffix or ".webm")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            audio = decode_audio(tmp, sampling_rate=16000)
        finally:
            os.unlink(tmp)
        rough, lang = self.listener.quick_listen(audio)
        if self.speaker:
            self.speaker.lang_hint = lang
        if not rough:
            return {"heard": "", "reply": "", "audio": None}
        if need_name and not self.listener.heard_name(rough):
            log.info("phone audio without wake name (%d letters)", len(rough))
            return {"wake": False, "heard": "", "reply": "", "audio": None}  # not for us: ignore quietly
        text = self.listener.transcribe(audio, lang) or rough
        if self.listener.heard_name(text):
            text = self.listener.strip_name(text) or ""
            if need_name and len(text.strip(" ,.!?।")) < 2:  # only the name: answer and wait for the command
                yes = "হ্যাঁ, বলো?" if lang == "bn" else "Yes?"
                return {"wake": True, "listen": True, "heard": "", "reply": yes, "audio": self.reply_audio(yes)}
        reply = self.ask(text, "phone-voice")
        return {"wake": True, "heard": text, "reply": reply, "audio": self.reply_audio(reply) if speak_reply else None}

    def dictate(self, data: bytes, suffix: str) -> dict:
        """Recorded speech → text only (for the message box)."""
        if not self.ready.wait(60) or not self.listener:
            return {"text": "", "error": "Voice is not ready yet."}
        from faster_whisper import decode_audio
        fd, tmp = tempfile.mkstemp(suffix=suffix or ".webm")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            audio = decode_audio(tmp, sampling_rate=16000)
        finally:
            os.unlink(tmp)
        rough, lang = self.listener.quick_listen(audio)
        if not rough:
            return {"text": "", "lang": lang}
        return {"text": (self.listener.transcribe(audio, lang) or rough).strip(), "lang": lang}

    def reply_audio(self, text: str) -> str | None:
        if not self.speaker:
            return None
        try:
            return base64.b64encode(self.speaker.render(text, online=self.online())).decode()
        except Exception:
            log.exception("could not render reply audio")
            return None

    # ── PC microphone ───────────────────────────────────────────────────────
    def mic_loop(self) -> None:
        self.ready.wait()
        L = self.listener
        follow = self.cfg["listen"]["follow_up_seconds"]
        for audio in L.utterances():
            if time.time() >= self.await_command and not L.name_called(audio):
                continue  # people talking, music, a video: nothing for FULATO
            rough, lang = L.quick_listen(audio)
            if self.speaker:
                self.speaker.lang_hint = lang
            # Without its name, speech only counts right after it said "Yes?" or the Listen button was pressed;
            # never after its own replies, or it answers people talking nearby (and itself) in a loop.
            in_conversation = time.time() < self.await_command
            if in_conversation and self._cut_in:
                self._cut_in = False
                if L.only_stop(rough):  # "stop" said over an answer: it is quiet now, that was all
                    self.await_command = 0
                    continue
            self.await_command = 0
            if not rough and in_conversation:
                continue
            text = L.transcribe(audio, lang)
            named = L.heard_name(text) or L.heard_name(rough)
            command = L.strip_name(text) if named else text
            log.info("heard a command (%s, %d letters)", lang, len(command))
            if not command:
                self.hub.emit("state", state="listening", active=True)  # the app shows "Listening…"
                self.say_pc("জি, বলুন?" if lang == "bn" else "Yes?")
                self.await_command = time.time() + follow
                continue
            self.submit_pc(command, "voice")

    # ── settings ────────────────────────────────────────────────────────────
    def settings(self) -> dict:
        c = self.cfg
        return {"name": c["name"], "wake_words": c.get("wake_words", []), "user_title": c.get("user_title", ""),
                "reply_language": c.get("reply_language", "auto"),
                "languages": c.get("languages", []), "mode": c.get("mode", "auto"), "lan": c.get("lan", False),
                "pc_access": c.get("pc_access", True), "allow_commands": c.get("allow_commands", False), "companion": c.get("companion", False), "companion_minutes": c.get("companion_minutes", 60), "screen_helper": c.get("screen_helper", False), "screen_minutes": c.get("screen_minutes", 8), "name_locked": True, "pc_access_locked": c.get("pc_access_locked", False), "call_names": c.get("call_names", []), "mic_on": c.get("mic_on", True), "interrupt": c.get("interrupt", True), "anywhere": c.get("anywhere", True), "voice_rate": c.get("voice_rate", 8), "voice_gain": c.get("voice_gain", 100), "premium_voice": c.get("premium_voice", False),
                "llm": c["llm"].get("main"), "online": c.get("online", {}),
                "en_voice": c["tts"]["en"].get("voice"),
                "choices": {"en_voices": KOKORO_VOICES, "online_voices": ONLINE_VOICES, "models": self.models(), "api_models": providers.all_models()}}

    def models(self) -> list[str]:
        try:
            return sorted(m["model"] for m in self.brain.client.list().get("models", [])) if self.brain else []
        except Exception:
            return []

    def update_settings(self, new: dict) -> dict:
        c = self.cfg
        lan_before = c.get("lan", False)
        # The name, its spellings and the wake words are locked: only the admin changes them in config/assistant.json.
        for k in ("lan", "allow_commands", "companion", "screen_helper", "premium_voice", "interrupt", "anywhere"):
            if k in new:
                c[k] = bool(new[k])
        if "user_title" in new:
            c["user_title"] = str(new["user_title"] or "").strip()[:40]
        if "reply_language" in new:
            lang = str(new["reply_language"] or "auto").strip()[:40]
            c["reply_language"] = lang or "auto"
        mode_before = c.get("mode", "auto")
        if new.get("mode") in ("auto", "online", "offline"):
            c["mode"] = new["mode"]
        mode_now = c.get("mode", "auto")
        for k, lo, hi in (("voice_rate", -20, 40), ("voice_gain", 50, 200), ("companion_minutes", 10, 240),
                          ("screen_minutes", 2, 60)):
            if k in new:
                try:
                    c[k] = max(lo, min(hi, int(new[k])))
                except (TypeError, ValueError):
                    pass
        # PC access is granted once and stays on until the app is uninstalled.
        if new.get("pc_access") is True:
            c["pc_access"] = c["pc_access_locked"] = True
        elif "pc_access" in new and not c.get("pc_access_locked"):
            c["pc_access"] = False
        if "mic_on" in new and bool(new["mic_on"]) != bool(c.get("mic_on", True)):
            self.set_mic(bool(new["mic_on"]))
        if isinstance(new.get("call_names"), list):
            c["call_names"] = [str(w).strip()[:30] for w in new["call_names"] if str(w).strip()][:8]
        if isinstance(new.get("languages"), list) and new["languages"]:
            c["languages"] = [str(l)[:5] for l in new["languages"] if str(l).strip()][:6] or ["bn", "en"]
        if isinstance(new.get("llm"), str) and new["llm"].strip():
            c["llm"]["main"] = new["llm"]
            if self.brain:
                self.brain.model = new["llm"]
        if isinstance(new.get("online"), dict):
            o = {k: v for k, v in new["online"].items() if k in ("llm", "voices", "bn_voice", "en_voice")
                 and isinstance(v, (str, bool))}
            c["online"] = {**c.get("online", {}), **o}
        if new.get("en_voice") in KOKORO_VOICES:
            c["tts"]["en"]["voice"] = new["en_voice"]
        config.save(c)
        self.set_interrupt()
        self.hub.name = c["name"]
        if self.listener:
            from .voice_in import wake_list
            self.listener.wake_words = wake_list(c)
            self.listener.langs = c["languages"]
        self.hub.emit("settings", name=c["name"])
        if c.get("lan", False) != lan_before and self.on_lan_change:
            threading.Thread(target=self.on_lan_change, daemon=True).start()
        if mode_now != mode_before and self.brain:
            if mode_now in ("online", "auto") and self.brain.is_api_first(self.online()):
                threading.Thread(target=self.brain.unload_local_models, daemon=True, name="brain-evict").start()
            elif mode_now == "offline":
                threading.Thread(target=self.brain.warm_up, kwargs={"online": False}, daemon=True, name="brain-warm").start()
        return self.settings()

    def quick_action(self, name: str, args: dict) -> str:
        if name not in tools.QUICK_ACTIONS:
            return "Not allowed."
        if tools.is_member():
            raise PermissionError("PC controls are only for the owner.")
        from . import audit, safety
        if safety.halted():
            raise PermissionError("Emergency stop is on. Turn it off on the PC first.")
        audit.tool("button:" + name, args or {}, "")
        return str(tools.REGISTRY[name](**(args or {})))

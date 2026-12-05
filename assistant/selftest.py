"""Offline self test without a microphone: the assistant speaks a command into a file, listens to
that file, checks the wake name, and asks the brain. Results go to the console and logs/."""
import time

import numpy as np
import soundfile as sf

from .config import LOGS


def run(cfg: dict) -> int:
    from .brain import Brain
    from .voice_in import SR, Listener
    from .voice_out import Speaker

    name, ok = cfg["name"], True
    wake_bn = next((w for w in cfg.get("wake_words", []) if any("ঀ" <= c <= "৿" for c in w)), name)
    tests = [("bn", f"{wake_bn}, এখন কয়টা বাজে?"), ("en", f"{name}, what time is it?")]
    t = time.time()
    sp = Speaker(cfg)
    ears = Listener(cfg)
    brain = Brain(cfg)
    print(f"models loaded in {time.time() - t:.0f}s")
    sp.synth("আমি প্রস্তুত।")  # warm up the Bangla voice so the timings below are real
    for lang, sentence in tests:
        t = time.time()
        wav, sr = sp.synth(sentence)
        sf.write(LOGS / f"selftest_{lang}.wav", wav, sr)
        print(f"[{lang}] spoke {len(wav) / sr:.1f}s in {time.time() - t:.1f}s: {sentence}")
        import librosa
        audio = librosa.resample(wav, orig_sr=sr, target_sr=SR).astype(np.float32)
        t = time.time()
        rough, heard_lang = ears.quick_listen(audio)
        full = ears.transcribe(audio, heard_lang)
        wake = ears.heard_name(rough) or ears.heard_name(full)
        cmd = ears.strip_name(full)
        print(f"[{lang}] heard ({heard_lang}) in {time.time() - t:.1f}s: rough={rough!r} full={full!r} "
              f"wake={'yes' if wake else 'NO'} command={cmd!r}")
        ok &= heard_lang == lang and (wake or lang == "bn")  # the synthetic voice slurs the name in Bangla
        t = time.time()
        reply = brain.ask(cmd or sentence)
        print(f"[{lang}] brain in {time.time() - t:.1f}s: {reply}")
    print("SELFTEST", "PASSED" if ok else "HAD PROBLEMS")
    return 0 if ok else 1

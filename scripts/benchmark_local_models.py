"""Local hardware-agnostic Ollama benchmark for FULATO (speed, VRAM/RAM, and multilingual quality)."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from assistant import offline_models  # noqa: E402

OLLAMA_URL = "http://127.0.0.1:11434"
OUT_FILE = ROOT / "data" / "benchmarks" / "pc_local_benchmark.json"

PROMPTS: list[dict] = [
    {
        "id": "bn_gk",
        "category": "Bengali General Knowledge",
        "prompt": "বাংলাদেশের জাতীয় ফুল, জাতীয় পাখি এবং প্রধান নদীর নাম সংক্ষেপে বাংলায় লিখুন।",
        "check": "bengali",
    },
    {
        "id": "bn_reasoning",
        "category": "Bengali Reasoning",
        "prompt": "একজন দোকানদার প্রতিটি কলম ১২ টাকায় কিনে ১৫ টাকায় বিক্রি করেন। ১০টি কলম বিক্রি করলে তার মোট কত টাকা লাভ হবে? ধাপে ধাপে বাংলায় উত্তর দিন।",
        "check": "bengali_math_30",
    },
    {
        "id": "bn_writing",
        "category": "Bengali Writing",
        "prompt": "বৃষ্টির দিনে শহরের একটি বিকেল নিয়ে ২–৩ বাক্যের একটি সুন্দর ও সাবলীল বাংলা অনুচ্ছেদ লিখুন।",
        "check": "bengali",
    },
    {
        "id": "en_conv",
        "category": "English Conversation",
        "prompt": "Explain in two short paragraphs why running an AI assistant locally improves user privacy.",
        "check": "nonempty",
    },
    {
        "id": "bn_en_mixed",
        "category": "Bengali-English Mixed",
        "prompt": "আমার Android phone-এ battery backup কম পাচ্ছি, আর PC-তে app slow হয়ে যাচ্ছে—দুটোর জন্য ২টি করে practical tip বাংলা-ইংরেজি মিশিয়ে বলুন।",
        "check": "bengali",
    },
    {
        "id": "hi_understand",
        "category": "Hindi Understanding",
        "prompt": "दैनिक जीवन में समय प्रबंधन क्यों महत्वपूर्ण है? हिंदी में दो संक्षिप्त बिंदु लिखिए।",
        "check": "devanagari",
    },
    {
        "id": "translation",
        "category": "Translation (EN <-> BN)",
        "prompt": "Translate to Bengali: 'Knowledge grows when it is shared.' And translate to English: 'সততাই সর্বোৎকৃষ্ট পন্থা।'",
        "check": "bengali",
    },
    {
        "id": "summarization",
        "category": "Bengali Summarization",
        "prompt": "নিচের অনুচ্ছেদটি এক বাক্যে বাংলায় সারসংক্ষেপ করুন: 'নবায়নযোগ্য জ্বালানি যেমন সৌরবিদ্যুৎ ও বায়ুশক্তি পরিবেশ দূষণ কমাতে সাহায্য করে। জীবাশ্ম জ্বালানির ব্যবহার কমিয়ে আমরা ভবিষ্যৎ প্রজন্মের জন্য একটি পরিচ্ছন্ন পৃথিবী রেখে যেতে পারি।'",
        "check": "bengali",
    },
    {
        "id": "coding",
        "category": "Coding (Python)",
        "prompt": "Write a concise Python function `is_palindrome(text: str) -> bool` that ignores spaces and case, with one example.",
        "check": "python_def",
    },
    {
        "id": "instruction",
        "category": "Instruction Following",
        "prompt": "Reply with ONLY a numbered list of 3 offline productivity tips (1., 2., 3.). No intro or outro text.",
        "check": "numbered_3",
    },
]


def _gpu_used_mb() -> int:
    if not shutil.which("nvidia-smi"):
        return 0
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3,
        ).stdout.strip()
        vals = [int(x.strip()) for x in out.splitlines() if x.strip().isdigit()]
        return max(vals, default=0)
    except Exception:
        return 0


def _unload_all() -> None:
    try:
        ps = requests.get(f"{OLLAMA_URL}/api/ps", timeout=3).json().get("models", [])
        for m in ps:
            name = m.get("name")
            if name:
                requests.post(
                    f"{OLLAMA_URL}/api/generate",
                    json={"model": name, "keep_alive": 0, "prompt": "", "stream": False},
                    timeout=15,
                )
        time.sleep(1.0)
    except Exception:
        pass


def _check_output(kind: str, text: str) -> bool:
    t = text.strip()
    if not t:
        return False
    if kind == "bengali":
        return bool(re.search(r"[\u0980-\u09FF]{4,}", t))
    if kind == "bengali_math_30":
        return bool(re.search(r"[\u0980-\u09FF]{4,}", t)) and ("30" in t or "৩০" in t)
    if kind == "devanagari":
        return bool(re.search(r"[\u0900-\u097F]{4,}", t))
    if kind == "python_def":
        return "def is_palindrome" in t
    if kind == "numbered_3":
        lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
        return len(lines) == 3 and all(re.match(r"^[123][.)]\s+", ln) for ln in lines)
    return len(t) >= 20


def run_model_benchmark(model: str, num_ctx: int = 8192) -> dict:
    _unload_all()
    baseline_vram = _gpu_used_mb()
    peak_vram = baseline_vram
    results = []
    load_time_s = 0.0
    ttft_values: list[float] = []
    tps_values: list[float] = []
    ollama_vram_mb = 0

    for idx, item in enumerate(PROMPTS):
        t0 = time.perf_counter()
        resp = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": model,
                "messages": [{"role": "user", "content": item["prompt"]}],
                "stream": False,
                "think": False,
                "options": {"num_ctx": num_ctx},
            },
            timeout=180,
        )
        wall_s = time.perf_counter() - t0
        resp.raise_for_status()
        data = resp.json()
        text = str((data.get("message") or {}).get("content") or "").strip()

        load_ns = float(data.get("load_duration") or 0)
        prompt_ns = float(data.get("prompt_eval_duration") or 0)
        eval_ns = float(data.get("eval_duration") or 0)
        eval_cnt = int(data.get("eval_count") or 0)

        if idx == 0 and load_ns > 0:
            load_time_s = round(load_ns / 1e9, 3)
        ttft_s = round(prompt_ns / 1e9, 3) if prompt_ns > 0 else round(wall_s, 3)
        tps = round(eval_cnt / (eval_ns / 1e9), 2) if eval_ns > 0 and eval_cnt > 0 else 0.0
        ttft_values.append(ttft_s)
        if tps > 0:
            tps_values.append(tps)

        peak_vram = max(peak_vram, _gpu_used_mb())
        if idx == 0:
            try:
                for ps_m in requests.get(f"{OLLAMA_URL}/api/ps", timeout=3).json().get("models", []):
                    if ps_m.get("name") == model:
                        ollama_vram_mb = round(int(ps_m.get("size_vram") or 0) / (1024 ** 2))
            except Exception:
                pass

        passed = _check_output(item["check"], text)
        results.append({
            "id": item["id"],
            "category": item["category"],
            "passed": passed,
            "eval_tokens": eval_cnt,
            "ttft_s": ttft_s,
            "tokens_per_sec": tps,
            "wall_s": round(wall_s, 2),
            "response_preview": text[:280],
        })

    _unload_all()
    passed_count = sum(1 for r in results if r["passed"])
    return {
        "model": model,
        "num_ctx": num_ctx,
        "load_time_s": load_time_s,
        "ttft_s": round(sum(ttft_values) / len(ttft_values), 3) if ttft_values else 0.0,
        "tokens_per_sec": round(sum(tps_values) / len(tps_values), 2) if tps_values else 0.0,
        "baseline_vram_mb": baseline_vram,
        "peak_vram_mb": peak_vram,
        "ollama_size_vram_mb": ollama_vram_mb,
        "passed_prompts": passed_count,
        "total_prompts": len(PROMPTS),
        "prompts": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark local Ollama models for FULATO.")
    parser.add_argument("--models", nargs="+", default=["qwen3.8:27b", "qwen3.5:9b"])
    parser.add_argument("--num-ctx", type=int, default=8192)
    args = parser.parse_args()

    hw = offline_models.pc_hardware_info()
    if not hw.get("ollama_online"):
        print("ERROR: Ollama is not running on http://127.0.0.1:11434", file=sys.stderr)
        return 1

    _, installed = offline_models._ollama_installed_map()
    report = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "gpu": hw.get("gpu_name"),
        "acceleration": hw.get("acceleration"),
        "vram_total_gb": hw.get("vram_total_gb"),
        "ram_total_gb": hw.get("ram_total_gb"),
        "models": {},
    }

    for model in args.models:
        if model not in installed:
            print(f"SKIP: {model} is not installed in local Ollama.")
            continue
        print(f"\n=== Benchmarking {model} (num_ctx={args.num_ctx}) ===")
        res = run_model_benchmark(model, num_ctx=args.num_ctx)
        report["models"][model] = res
        print(
            f"Load={res['load_time_s']}s | Avg TTFT={res['ttft_s']}s | "
            f"Avg Speed={res['tokens_per_sec']} tok/s | Peak VRAM={res['peak_vram_mb']} MiB "
            f"(Model VRAM={res['ollama_size_vram_mb']} MiB) | Prompts={res['passed_prompts']}/{res['total_prompts']}"
        )
        for p in res["prompts"]:
            print(f"  [{('PASS' if p['passed'] else 'FAIL')}] {p['category']}: {p['tokens_per_sec']} tok/s | {p['response_preview'].replace(chr(10), ' ')[:120]}")

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved benchmark report to {OUT_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

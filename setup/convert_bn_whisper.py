"""Convert the Bangla Whisper model to the fast CTranslate2 GPU format (offline)."""
import os, shutil, sys
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "models" / "stt" / "whisper-turbo-bn-hf"
DST = ROOT / "models" / "stt" / "whisper-turbo-bn-ct2"
if (DST / "model.bin").exists():
    print("already converted"); sys.exit(0)

import torch  # noqa: F401  (loads the CUDA DLLs first)
from ctranslate2.converters import TransformersConverter
from transformers import PreTrainedModel, WhisperTokenizerFast

# ctranslate2 4.9 passes `dtype=`, but transformers 4.46 (pinned for the Bangla voice) wants `torch_dtype=`.
_orig_fp = PreTrainedModel.from_pretrained.__func__


def _from_pretrained(cls, *a, **k):
    if "dtype" in k:
        k["torch_dtype"] = k.pop("dtype")
    return _orig_fp(cls, *a, **k)


PreTrainedModel.from_pretrained = classmethod(_from_pretrained)

tmp = DST.with_name(DST.name + ".tmp")
shutil.rmtree(tmp, ignore_errors=True)
keep = [f for f in ("preprocessor_config.json", "tokenizer_config.json", "special_tokens_map.json",
                    "added_tokens.json", "normalizer.json", "vocab.json", "merges.txt",
                    "generation_config.json") if (SRC / f).exists()]
TransformersConverter(str(SRC), copy_files=keep).convert(str(tmp), quantization="float16")
WhisperTokenizerFast.from_pretrained(str(SRC)).backend_tokenizer.save(str(tmp / "tokenizer.json"))
shutil.rmtree(DST, ignore_errors=True)
os.replace(tmp, DST)
print("converted to", DST)

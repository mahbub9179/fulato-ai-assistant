# Third-party notices

## claude-code-templates
FULATO's optional component catalog is built from https://github.com/davila7/claude-code-templates
(MIT License, Copyright (c) Daniel Avila). Components are not bundled in this repository; they are downloaded
on demand to the user's machine from a pinned commit (`config/catalog.lock.json`).

Many components come from other original projects and keep their own licenses and authors. Each installed
component carries an `ATTRIBUTION.json` (upstream, commit, path, author, license). Components whose license does
not allow copying or adaptation are not installed. Imported components are third-party work, not original FULATO work.

## Python libraries (installed by the installer, not bundled)
Office and PDF files: [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) (MIT),
[python-pptx](https://github.com/scanny/python-pptx) (MIT), [pypdf](https://github.com/py-pdf/pypdf) (BSD-3-Clause),
[Playwright](https://github.com/microsoft/playwright-python) (Apache-2.0).
Tool servers: [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) (MIT).
Server: [FastAPI](https://github.com/fastapi/fastapi) (MIT), [ollama-python](https://github.com/ollama/ollama-python) (MIT).
Video Studio AI: [onnx2torch](https://github.com/ENOT-AutoDL/onnx2torch) (Apache-2.0) runs the AI remove model on the GPU.

## Phone app library
[mediabunny](https://github.com/Vanilagy/mediabunny) (MPL-2.0, unmodified) reads and writes the videos that Video Studio edits on the phone.

## AI models (downloaded on request into data/models, not bundled)
AI remove: [LaMa](https://github.com/advimman/lama) by Samsung AI Center (Apache-2.0), ONNX export
[Carve/LaMa-ONNX](https://huggingface.co/Carve/LaMa-ONNX); pinned and SHA-256 checked before use.
AI expand: [Stable Diffusion XL inpainting 0.1](https://huggingface.co/diffusers/stable-diffusion-xl-1.0-inpainting-0.1)
(CreativeML Open RAIL++-M), pinned to one commit and checked file by file.
Face and body retouch: [MediaPipe](https://github.com/google-ai-edge/mediapipe) 1.5.0 (Apache-2.0) with its face landmarker and multiclass selfie segmenter models (Apache-2.0).
Smooth slow motion: optical flow by RAFT (Teed and Deng, 2020) through torchvision (BSD-3-Clause), weights raft_large_C_T_SKHT_V2 from download.pytorch.org (BSD-3-Clause), checked by SHA-256 before use.
AI video: [Wan2.1 T2V 1.3B](https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B-Diffusers) (Apache-2.0), pinned and checked file by file;
it runs in its own process with [diffusers](https://github.com/huggingface/diffusers) 0.35.2 and
[accelerate](https://github.com/huggingface/accelerate) (Apache-2.0), [ftfy](https://github.com/rspeer/python-ftfy) (Apache-2.0) and
[wcwidth](https://github.com/jquast/wcwidth) (MIT), installed with pinned hashes into data/runtime/wan.
Voice and music apart: [Demucs](https://github.com/facebookresearch/demucs) (MIT). Upscale:
[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (BSD-3-Clause).

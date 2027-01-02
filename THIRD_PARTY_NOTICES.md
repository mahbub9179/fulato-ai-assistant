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

## On the phone
Private AI models on Android run with [MediaPipe LLM Inference](https://github.com/google-ai-edge/mediapipe) (Apache-2.0).

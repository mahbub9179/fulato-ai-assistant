---
name: build-your-own-x
description: Complete from-scratch engineering knowledge base and architecture blueprints covering 31 systems and 383 curated tutorials across 42 languages: 3D renderer, ray tracer, AI model, LLM, reasoning model, RAG, diffusion, coding agent, augmented reality, BitTorrent client, blockchain, cryptocurrency, bot, CLI tool, database, SQL, B-tree, key-value store, distributed systems, Docker, containers, emulator, VM, frontend framework, virtual DOM, game, game engine, Git, memory allocator, malloc, network stack, TCP/IP, neural network, operating system, kernel, bootloader, physics engine, processor, CPU, programming language, compiler, interpreter, regex engine, search engine, shell, template engine, text editor, visual recognition, OCR, voxel engine, web browser, web server, HTTP, DNS, compression, spreadsheet, and package manager. Use whenever the user asks to build, design, learn, or debug any system from scratch or wants curated build-your-own-x tutorials.
---

# Build Your Own X — Engineering Blueprints & 383 Tutorials

This built-in skill bundles the complete CC0 1.0 `build-your-own-x` dataset (`31` categories, `383` curated step-by-step guides across `42` language labels) together with structured implementation blueprints for every category.

## Embedded Data Files
- `references/catalog.json` — structured index of all 31 categories and 383 guides (`id`, `language`, `title`, `url`, `tags`).
- `references/README.md` — verbatim lossless source markdown from the repository (all 531 lines).

## How to Use (Assistant & Screen Pilot)

1. **Get a complete engineering blueprint + matching guides:**
   - Assistant tool: `get_build_blueprint(topic, language="")`
   - Screen Pilot / Live tool: `build_blueprint(topic="...", language="", mode="blueprint")`
   - Example topics: `database`, `llm`, `programming language`, `compiler`, `git`, `docker`, `web server`, `browser`, `regex`, `search engine`, `shell`, `text editor`, `3d renderer`, `neural network`, `operating system`, `emulator`, `blockchain`, `network stack`, `memory allocator`, `physics engine`, `voxel engine`, `template engine`, `processor`, `bot`, `game`, `cli`, `distributed systems`, `bittorrent`, `augmented reality`, `visual recognition`, `uncategorized`.

2. **Search all 383 guides by keyword, language, or category:**
   - Assistant tool: `search_build_guides(query="", language="", category="")`
   - Call with empty `query` and `category` to list all 31 categories with entry counts and languages.
   - Screen Pilot / Live tool: `build_blueprint(query="dns", language="Rust", mode="search")` or `build_blueprint(mode="categories")`.

3. **Read raw source markdown (optional):**
   - Call `read_skill_file("build-your-own-x", "references/README.md")` when exact original markdown formatting is needed.

## From-Scratch Build & Verify Workflow
Whenever the user asks to **build** one of these systems:
1. Fetch the blueprint (`get_build_blueprint` / `build_blueprint`) matching the requested system and language.
2. Break the implementation into clean, testable modules following the blueprint's **core components** and **milestones** (Stage 1 minimal working core -> Stage 2 parser/engine/storage -> Stage 3 protocol/UI/features -> Stage 4 hardening & performance).
3. Write complete, runnable code with zero placeholders or `TODO` stubs.
4. Execute the blueprint's **verification** checks (unit tests, round-trip checks, edge cases, benchmarks) and fix every failure before reporting completion.
5. Share a concise summary of what was built, how to run it, and the relevant reference guides used.

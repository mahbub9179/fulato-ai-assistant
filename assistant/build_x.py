"""Complete `build-your-own-x` catalog search and from-scratch engineering blueprints.

Bundles all 31 categories and 383 curated tutorials (CC0 1.0) from
`skills/build-your-own-x/references/catalog.json` alongside structured
architecture blueprints, milestones, and verification steps for every category.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

from .config import ROOT

CATALOG_PATH = ROOT / "skills" / "build-your-own-x" / "references" / "catalog.json"
README_PATH = ROOT / "skills" / "build-your-own-x" / "references" / "README.md"

_LOCK = threading.Lock()
_CATALOG: dict[str, Any] | None = None
_FLAT_ENTRIES: list[dict[str, Any]] | None = None
_CAT_BY_SLUG: dict[str, dict[str, Any]] | None = None

BLUEPRINTS: dict[str, dict[str, Any]] = {
    "3d-renderer": {
        "summary": "Build a software 3D graphics pipeline (rasterizer or ray tracer) from math primitives to lit pixels on screen.",
        "core_components": [
            "Vec2/Vec3/Vec4 & Mat4 linear algebra (translation, rotation, scale, look-at, perspective projection)",
            "Scene representation (meshes/OBJ loader or ray-traceable spheres/triangles + camera)",
            "Rasterizer pipeline (triangle clipping, barycentric coords, z-buffer) or ray-intersection loop",
            "Shading & lighting (diffuse/specular/Phong, surface normals, shadows, UV texture sampling)",
            "Framebuffer & image/window output (PPM/PNG export or live canvas/SDL/WebGL loop)",
        ],
        "milestones": [
            "Stage 1: Implement vector/matrix math and write a solid/gradient PPM or PNG framebuffer.",
            "Stage 2: Render wireframe/triangles or spheres with a pinhole perspective camera.",
            "Stage 3: Add z-buffer occlusion (rasterizer) or recursive reflection/refraction (ray tracer).",
            "Stage 4: Add normals, lighting, textures/materials, and OBJ mesh loading.",
        ],
        "verification": [
            "Unit-test dot/cross products, matrix multiplication, inverse, and ray-sphere/triangle intersections.",
            "Render a deterministic test scene (cube/teapot/Cornel-like spheres) and confirm non-blank PNG/PPM output.",
            "Verify depth occlusion (near object hides far object) and zero NaN color values.",
        ],
        "aliases": [
            "3d renderer", "rasterizer", "ray tracer", "raytracer", "raytracing",
            "opengl", "vulkan", "computer graphics", "3d engine", "shader", "barycentric",
            "3d modeller", "obj loader", "graphics pipeline",
        ],
    },
    "ai-model": {
        "summary": "Build modern AI systems from scratch: LLMs, reasoning models, diffusion generators, RAG pipelines, evaluation harnesses, or coding agents.",
        "core_components": [
            "Data preparation & tokenization (BPE/wordpiece, document chunking, or image noise schedules)",
            "Core model architecture (transformer blocks, causal self-attention, RoPE/LayerNorm/MLP, or UNet)",
            "Training/inference loop (cross-entropy loss, AdamW, KV cache, temperature/top-k sampling, GRPO)",
            "Retrieval or agent loop (embeddings + BM25 hybrid RAG, tool-call parser, or eval rubric runner)",
            "Evaluation harness (deterministic test cases, rule-based graders, latency/quality metrics)",
        ],
        "milestones": [
            "Stage 1: Build the minimal tokenizer/data pipeline and verify tensor shapes end-to-end.",
            "Stage 2: Implement core forward pass (self-attention/decoder block, retrieval index, or denoiser).",
            "Stage 3: Add training/fine-tuning loop or sampling/tool-execution loop with checkpoint save/load.",
            "Stage 4: Add evaluation suite, KV cache or batching, and CLI/notebook demo.",
        ],
        "verification": [
            "Test forward/backward pass shapes and verify loss decreases on a tiny synthetic dataset.",
            "Check causal mask prevents attending to future tokens.",
            "Verify RAG returns relevant top-k chunks and eval harness scores known pass/fail fixtures.",
        ],
        "aliases": [
            "ai model", "llm", "large language model", "gpt", "transformer", "reasoning model",
            "diffusion", "rag", "coding agent", "eval harness", "llm evaluation", "sparse autoencoder",
            "grpo", "distillation", "bpe", "tokenizer", "attention", "kv cache",
        ],
    },
    "augmented-reality": {
        "summary": "Build marker-based or SLAM-style augmented reality by tracking camera pose and compositing 3D overlays onto live video.",
        "core_components": [
            "Camera capture & calibration (intrinsic matrix, focal length, distortion coefficients)",
            "Feature/marker detection (homography, ArUco/ORB keypoints, planar tracking)",
            "Pose estimation (solvePnP / rotation + translation matrix extraction)",
            "3D overlay projection & depth-aware compositing onto video frames",
        ],
        "milestones": [
            "Stage 1: Capture frames from webcam or sample image/video and detect target marker/features.",
            "Stage 2: Estimate homography and 3D camera pose relative to the planar target.",
            "Stage 3: Project a 3D cube/model into image space using the computed projection matrix.",
            "Stage 4: Smooth jitter with temporal filtering and handle tracking loss gracefully.",
        ],
        "verification": [
            "Verify reprojection error of known 3D marker corners is under a few pixels.",
            "Confirm overlay remains anchored across synthetic perspective warps and rotations.",
        ],
        "aliases": [
            "augmented reality", "ar", "arcore", "arkit", "vuforia", "homography", "pose estimation",
            "marker tracking", "ar portal", "mixed reality",
        ],
    },
    "bittorrent-client": {
        "summary": "Build a peer-to-peer BitTorrent downloader implementing Bencode, tracker announces, peer wire protocol, and piece verification.",
        "core_components": [
            "Bencode encoder/decoder (int, byte string, list, dict) & `.torrent` metainfo parser",
            "Tracker client (HTTP/UDP announce, info_hash SHA-1, compact peer list decoding)",
            "Peer wire protocol TCP state machine (handshake, bitfield, choke/unchoke, interested, request, piece)",
            "Piece manager (block pipelining, SHA-1 hash verification, rarest-first selection, disk writer)",
        ],
        "milestones": [
            "Stage 1: Implement and unit-test Bencode decode/encode + `.torrent` parser + info_hash.",
            "Stage 2: Query tracker and parse compact IPv4/IPv6 peer addresses.",
            "Stage 3: Complete TCP peer handshake and download/verify a single piece.",
            "Stage 4: Orchestrate concurrent peers, resume state, and full multi-file disk assembly.",
        ],
        "verification": [
            "Round-trip test Bencode on nested dicts/lists/ints/binary strings.",
            "Verify computed SHA-1 info_hash matches standard `.torrent` test vectors and piece hashes match.",
        ],
        "aliases": [
            "bittorrent", "torrent", "bencode", "p2p", "peer to peer", "magnet link", "tracker",
        ],
    },
    "blockchain-cryptocurrency": {
        "summary": "Build a minimal blockchain/cryptocurrency with cryptographic blocks, transactions, wallet signatures, consensus, and P2P sync.",
        "core_components": [
            "Block structure & Merkle/SHA-256 chain linking (previous_hash, timestamp, nonce, hash)",
            "Proof-of-Work mining or Proof-of-Stake validator selection with difficulty adjustment",
            "Transaction model (UTXO or account-balance), ECDSA/Ed25519 wallets, and signature verification",
            "Chain validation, longest-chain fork resolution, and persistent ledger storage",
            "P2P gossip/HTTP node API for broadcasting blocks and transactions",
        ],
        "milestones": [
            "Stage 1: Define Block/Chain with genesis block, SHA-256 hashing, and tamper detection.",
            "Stage 2: Add Proof-of-Work (or PoS) mining and difficulty target verification.",
            "Stage 3: Implement wallet keypairs, signed transactions, mempool, and balance calculation.",
            "Stage 4: Expose node API and multi-node P2P sync with conflict/fork resolution.",
        ],
        "verification": [
            "Verify tampering with any past block invalidates the chain check.",
            "Verify double-spends and invalid transaction signatures are rejected.",
            "Test multi-node sync converges to the valid longest chain.",
        ],
        "aliases": [
            "blockchain", "cryptocurrency", "crypto", "bitcoin", "ledger", "proof of work", "pow",
            "proof of stake", "pos", "utxo", "merkle tree", "smart contract", "coin", "substrate",
        ],
    },
    "bot": {
        "summary": "Build reliable chat, messaging, trading, or automation bots with clean command routing, state persistence, and rate limiting.",
        "core_components": [
            "Platform adapter (webhooks, polling, WebSocket events for Discord/Slack/Telegram/IRC/Twitter)",
            "Command parser & middleware router (prefixes, slash commands, permissions, cooldowns)",
            "Async job/state manager (SQLite/JSON persistence, retries, backoff, graceful shutdown)",
            "Safety & config layer (environment secrets, input sanitization, rate limits, structured logging)",
        ],
        "milestones": [
            "Stage 1: Connect event listener and echo/ping command using env-based secrets.",
            "Stage 2: Add modular command router, argument validation, and help generation.",
            "Stage 3: Persist user/channel state and add scheduled tasks or external API integrations.",
            "Stage 4: Add error handling, retry/backoff, unit tests with mocked events, and deployment config.",
        ],
        "verification": [
            "Unit-test command parsing, permission checks, and malformed payloads without hitting live APIs.",
            "Verify secrets come strictly from environment variables and rate limits trigger correctly.",
        ],
        "aliases": [
            "bot", "chatbot", "discord bot", "slack bot", "telegram bot", "reddit bot",
            "twitter bot", "irc bot", "webhook bot", "trading bot", "automation bot",
        ],
    },
    "command-line-tool": {
        "summary": "Build a fast, ergonomic CLI utility with subcommands, stdin/stdout streaming, structured exit codes, and clean formatting.",
        "core_components": [
            "Argument/flag/subcommand parser with auto-generated `--help` and `--version`",
            "Core domain engine supporting stdin/stdout pipes, glob/file traversal, and streaming I/O",
            "Output formatter (human ANSI tables/colors + `--json` machine-readable mode + NO_COLOR support)",
            "Error handling with actionable stderr messages and consistent POSIX exit codes",
        ],
        "milestones": [
            "Stage 1: Define CLI spec (commands, flags, exit codes) and wire argument parsing.",
            "Stage 2: Implement core transformation/query logic decoupled from terminal I/O.",
            "Stage 3: Add streaming support, color/JSON formatters, and config file/env overrides.",
            "Stage 4: Package as an installable binary/entrypoint with shell completion and tests.",
        ],
        "verification": [
            "Test `--help`, invalid flags (non-zero exit code), empty stdin, and `--json` output validity.",
            "Run end-to-end subprocess tests across sample files and piped inputs.",
        ],
        "aliases": [
            "command-line", "cli", "cli tool", "terminal app", "tui", "arg parser", "subcommand",
            "console app", "command line",
        ],
    },
    "database": {
        "summary": "Build a persistent database engine from scratch (key-value store, B-tree/LSM storage, WAL crash recovery, or SQL query engine).",
        "core_components": [
            "Storage engine (append-only log, paged file manager, B-tree / B+tree, or LSM-tree + SSTable)",
            "Write-Ahead Log (WAL) & crash recovery with checksums and fsync durability",
            "Indexing & compaction (hash index, B-tree index, or SSTable merge/bloom filter)",
            "Query layer (GET/PUT/DELETE or SQL lexer, parser, AST, planner, and volcano/tuple executor)",
            "Concurrency & transactions (reader/writer locks, MVCC snapshots, ACID commit/rollback)",
        ],
        "milestones": [
            "Stage 1: Implement durable append-only record store with length-prefixed framing and CRC checksums.",
            "Stage 2: Add in-memory index (hash/B-tree) rebuilt cleanly on restart from disk log.",
            "Stage 3: Implement compaction/page splitting and crash-safe WAL recovery.",
            "Stage 4: Layer SQL/query parser + executor, range scans, and transactional rollback/isolation.",
        ],
        "verification": [
            "Test CRUD, persistence across close/reopen, overwrite/delete tombstones, and range queries.",
            "Simulate truncated/corrupted WAL tail records and confirm safe recovery.",
            "Benchmark read/write throughput (ops/sec) and verify memory stays bounded.",
        ],
        "aliases": [
            "database", "db", "sql", "sqlite", "btree", "b-tree", "b+tree", "lsm", "sstable",
            "wal", "key-value", "kv store", "redis", "storage engine", "nosql", "acid", "mvcc",
            "relational database", "query engine",
        ],
    },
    "distributed-systems": {
        "summary": "Build fault-tolerant distributed services using replication, consensus (Raft/Paxos), leader election, and failure handling.",
        "core_components": [
            "RPC/transport layer with timeouts, retries, idempotency keys, and message serialization",
            "State machine replication & log entries (term, index, command, commit_index)",
            "Consensus protocol (leader election, heartbeats, RequestVote, AppendEntries, quorum checks)",
            "Fault tolerance (network partition handling, snapshotting, crash recovery, linearizable reads)",
        ],
        "milestones": [
            "Stage 1: Implement deterministic cluster simulator / RPC transport with node addressing.",
            "Stage 2: Build leader election with randomized timeouts and heartbeat renewal.",
            "Stage 3: Replicate log entries to a majority quorum and apply committed commands.",
            "Stage 4: Add log compaction/snapshots and survive dropped/reordered/partitioned messages.",
        ],
        "verification": [
            "Verify safety invariant: at most one leader per term and identical committed logs across nodes.",
            "Kill the leader mid-workload and confirm a new leader elects and preserves committed writes.",
        ],
        "aliases": [
            "distributed systems", "distributed", "raft", "paxos", "consensus", "leader election",
            "replication", "cluster", "rpc", "mapreduce", "sharding", "quorum",
        ],
    },
    "docker": {
        "summary": "Build a lightweight Linux container runtime using namespaces, cgroups, chroot/pivot_root, and overlay filesystems.",
        "core_components": [
            "CLI entrypoint (`run`, `ps`, `exec`, `images`) managing container lifecycle metadata",
            "Linux namespace isolation (`CLONE_NEWUTS`, `NEWPID`, `NEWNS`, `NEWNET`, `NEWIPC`, `NEWUSER`)",
            "Root filesystem isolation (`chroot`/`pivot_root`, `/proc` mount, optional overlayfs layers)",
            "Resource limits via cgroups v1/v2 (memory, CPU quota, pids max) and basic veth networking",
        ],
        "milestones": [
            "Stage 1: Fork/exec child command with isolated hostname (UTS) and PID namespace.",
            "Stage 2: Mount minimal rootfs via `pivot_root`/`chroot` and mount private `/proc`.",
            "Stage 3: Apply cgroup memory/CPU/PID limits and clean up on container exit.",
            "Stage 4: Add overlayfs read-write layer, virtual ethernet bridge networking, and OCI image pull.",
        ],
        "verification": [
            "Note: Linux kernel primitives (namespaces/cgroups) require Linux or WSL2; validate CLI/config logic cross-platform.",
            "Inside Linux/WSL2, verify PID 1 isolation, separate hostname, and cgroup limit enforcement.",
        ],
        "aliases": [
            "docker", "container", "containers", "cgroups", "namespaces", "chroot", "pivot_root",
            "overlayfs", "oci", "runtime", "container runtime",
        ],
    },
    "emulator-virtual-machine": {
        "summary": "Build a CPU emulator or virtual machine (CHIP-8, Game Boy, NES, LC-3, or custom bytecode VM) with fetch-decode-execute cycle.",
        "core_components": [
            "Memory map & registers (PC, SP, general-purpose regs, flags, ROM/RAM/VRAM segments)",
            "Instruction decoder & ALU (opcode dispatch, addressing modes, bitwise/arithmetic/branch ops)",
            "Timing, interrupts & timers (clock cycles, delay/sound timers, hardware interrupt vectors)",
            "Peripherals (framebuffer graphics, keypad/controller input, audio buzzer/APU, syscalls/I/O)",
        ],
        "milestones": [
            "Stage 1: Define CPU state struct, memory array, ROM loader, and register dump helper.",
            "Stage 2: Implement core fetch-decode-execute loop with arithmetic, load/store, and jumps.",
            "Stage 3: Wire stack/subroutines, flags, timers, and interrupt handling.",
            "Stage 4: Attach framebuffer display, keyboard input, and test ROM runner.",
        ],
        "verification": [
            "Unit-test every opcode family (ALU, carry/zero flags, branches, stack push/pop).",
            "Execute standard test ROMs (or custom bytecode programs) and assert exact register/memory outcomes.",
        ],
        "aliases": [
            "emulator", "virtual machine", "vm", "chip-8", "chip8", "nes", "gameboy", "game boy",
            "lc-3", "lc3", "6502", "z80", "bytecode vm", "riscv", "risc-v", "simulator", "jvm",
        ],
    },
    "front-end-framework-library": {
        "summary": "Build a declarative UI framework like React/Vue with virtual DOM or fine-grained signals, reconciliation, hooks, and routing.",
        "core_components": [
            "VNode/JSX factory (`createElement` / `h`) or reactive signal graph (`signal`/`effect`/`computed`)",
            "Initial DOM renderer (element creation, attribute/prop diffing, event listeners, text nodes)",
            "Reconciliation/diffing engine (keyed children, patches, fibers/work-loop scheduling)",
            "Component state & lifecycle hooks (`useState`, `useEffect`, mount/unmount cleanup) + optional router",
        ],
        "milestones": [
            "Stage 1: Implement `h(type, props, ...children)` and render static VNode trees to DOM.",
            "Stage 2: Add diff/patch updater handling props, events, text updates, and child add/remove.",
            "Stage 3: Add stateful components + hooks (or fine-grained reactive signals) with batched updates.",
            "Stage 4: Add keyed list reconciliation, cleanup hooks, and client-side hash/history router.",
        ],
        "verification": [
            "Test counter, todo CRUD, conditional rendering, keyed list reorder, and event handler updates.",
            "Verify unchanged DOM nodes are reused rather than recreated during state updates.",
        ],
        "aliases": [
            "front-end", "frontend framework", "react", "vue", "preact", "redux", "virtual dom",
            "vdom", "reconciliation", "fiber", "jsx", "hooks", "signals", "reactive", "state management",
            "router", "spa", "svelte",
        ],
    },
    "game": {
        "summary": "Build a complete 2D/3D game with a fixed-timestep game loop, entity management, collision, rendering, audio, and game states.",
        "core_components": [
            "Fixed-timestep game loop (`update(dt)` / `render()`) with pause, restart, and state machine",
            "Input handler (keyboard/mouse/touch buffering, debounce, responsive controls)",
            "World & entities (physics/movement, tilemaps, AABB/circle collision, AI/enemy behaviors)",
            "Rendering & feel (sprites/canvas/SVG/terminal, camera, particles, score HUD, sound effects)",
        ],
        "milestones": [
            "Stage 1: Create playable loop with blank canvas/window, player entity, and movement input.",
            "Stage 2: Add core mechanics (boundaries, collision detection, scoring, win/lose rules).",
            "Stage 3: Add levels/waves, enemy AI, restart flow, and persistent high score.",
            "Stage 4: Polish visuals, HUD, animations, audio cues, and responsive sizing.",
        ],
        "verification": [
            "Unit-test pure simulation logic (collisions, scoring, boundary clamping, state transitions).",
            "Confirm game starts, responds to controls, detects win/game-over, and resets cleanly.",
        ],
        "aliases": [
            "game", "2d game", "3d game", "game engine", "tetris", "snake", "chess", "pong",
            "platformer", "rpg", "roguelike", "flappy", "breakout", "raycaster", "doom", "mario",
        ],
    },
    "git": {
        "summary": "Build a Git-compatible version control tool covering content-addressable objects, staging index, commits, branches, and diffing.",
        "core_components": [
            "Object store (`.git/objects` SHA-1 hashing, zlib compression for blob/tree/commit/tag)",
            "Repository layout & refs (`init`, `HEAD`, `refs/heads/*`, branch resolution)",
            "Index/staging area (`add`, binary/structured index, `status`, working-tree diff)",
            "History & branching (`commit`, `log`, `checkout`, `branch`, Myers diff, optional merge/clone)",
        ],
        "milestones": [
            "Stage 1: Implement `init`, `hash-object`, and `cat-file` with exact Git SHA-1 + zlib framing.",
            "Stage 2: Build tree object writing/reading and `ls-tree` / `write-tree`.",
            "Stage 3: Implement staging index (`add`), `commit`, `log`, and `status`.",
            "Stage 4: Add `branch`, `checkout`, `diff` (Myers algorithm), and pack/HTTP protocol basics.",
        ],
        "verification": [
            "Verify SHA-1 hash of a blob matches real `git hash-object` output byte-for-byte.",
            "Test `init -> add -> commit -> branch -> modify -> diff -> log` round-trip in a temp repo.",
        ],
        "aliases": [
            "git", "vcs", "version control", "commit", "blob", "tree object", "sha-1", "myers diff",
            "staging area", "git clone", "git plugin",
        ],
    },
    "memory-allocator": {
        "summary": "Build a custom dynamic memory allocator (`malloc`, `calloc`, `realloc`, `free`) over a raw heap arena with splitting and coalescing.",
        "core_components": [
            "Heap arena acquisition (`sbrk`/`mmap`/VirtualAlloc or simulated byte buffer for portable tests)",
            "Block header/footer metadata (size, allocated flag, alignment padding, free-list pointers)",
            "Allocation strategies (first-fit, next-fit, best-fit, or segregated size-class free lists)",
            "Deallocation with adjacent free-block coalescing, splitting, and `realloc` growth/copy",
        ],
        "milestones": [
            "Stage 1: Implement bump/arena allocator with strict 8/16-byte alignment guarantees.",
            "Stage 2: Add block headers and explicit/implicit free list supporting `free` reuse.",
            "Stage 3: Implement block splitting on oversize hits and bidirectional coalescing on `free`.",
            "Stage 4: Add `calloc`, `realloc`, corruption guards/canaries, and fragmentation benchmarks.",
        ],
        "verification": [
            "Verify zero overlapping allocations across randomized malloc/free/realloc stress sequences.",
            "Verify returned pointers satisfy alignment and total free memory recovers after freeing all blocks.",
        ],
        "aliases": [
            "memory allocator", "malloc", "calloc", "realloc", "free", "heap", "arena allocator",
            "free list", "slab allocator", "coalescing", "garbage collector", "gc",
        ],
    },
    "network-stack": {
        "summary": "Build low-level networking layers (Ethernet, ARP, IPv4, ICMP, UDP, TCP) with framing, checksums, and stateful connections.",
        "core_components": [
            "Raw packet/TUN/TAP interface abstraction (or loopback frame simulator for tests)",
            "Link & address resolution (Ethernet II frames, ARP table cache/request/reply)",
            "Network layer (IPv4 header parse/serialize, Internet checksum, ICMP echo ping)",
            "Transport layer (UDP datagrams, TCP 3-way handshake, sequence/ACK, sliding window, teardown)",
        ],
        "milestones": [
            "Stage 1: Parse/serialize Ethernet, ARP, and IPv4 headers with exact RFC 1071 checksums.",
            "Stage 2: Implement ARP resolution and ICMP echo reply (`ping`).",
            "Stage 3: Implement UDP sockets/muxing by port.",
            "Stage 4: Implement TCP state machine (SYN/SYN-ACK/ACK, data retransmission, FIN teardown).",
        ],
        "verification": [
            "Unit-test packet encoders/decoders against captured hex byte fixtures and checksum vectors.",
            "Simulate TCP handshake, out-of-order segment reassembly, and graceful FIN close.",
        ],
        "aliases": [
            "network stack", "tcp", "tcp/ip", "udp", "ip", "ipv4", "icmp", "arp", "ethernet",
            "tun/tap", "packet parser", "socket", "tls", "ssl", "vpn",
        ],
    },
    "neural-network": {
        "summary": "Build neural networks and autograd engines from scratch using scalar/matrix math, backpropagation, optimizers, and layers.",
        "core_components": [
            "Tensor/Scalar computation graph with reverse-mode automatic differentiation (`backward()`)",
            "Layers & activations (Linear/Dense, Conv2D, ReLU/GELU/Tanh/Sigmoid, Softmax, Dropout)",
            "Loss functions (MSE, Binary/Categorical Cross-Entropy) & L2 regularization",
            "Optimizers (SGD, Momentum, Adam/AdamW), mini-batching, learning-rate schedules, save/load",
        ],
        "milestones": [
            "Stage 1: Implement scalar or matrix autograd engine and verify gradients numerically.",
            "Stage 2: Build Dense layer, activations, MSE/cross-entropy loss, and SGD loop.",
            "Stage 3: Train on XOR/spirals/MNIST and add mini-batching + Adam optimizer.",
            "Stage 4: Add CNN/RNN/attention layer option, model serialization, and evaluation metrics.",
        ],
        "verification": [
            "Gradient check every op against finite differences (`|analytic - numeric| < 1e-5`).",
            "Confirm training solves XOR (100% accuracy) or reduces loss monotonically on benchmark data.",
        ],
        "aliases": [
            "neural network", "autograd", "backprop", "backpropagation", "micrograd", "mlp",
            "cnn", "rnn", "lstm", "gan", "deep learning", "perceptron", "mnist", "decision tree",
            "gradient descent", "machine learning",
        ],
    },
    "operating-system": {
        "summary": "Build an OS kernel from bootloader entry through protected/long mode, interrupts, paging, scheduling, and basic syscalls.",
        "core_components": [
            "Bootloader / Multiboot entry (real->protected/long mode, stack setup, GDT/IDT tables)",
            "Console & early drivers (VGA text / serial UART output, keyboard PS/2 IRQ, PIT timer)",
            "Memory management (physical frame allocator, paging/virtual memory, kernel heap)",
            "Multitasking & user space (round-robin scheduler, context switch, TSS, basic syscall/VFS)",
        ],
        "milestones": [
            "Stage 1: Boot minimal kernel in QEMU and print text via VGA or serial COM1.",
            "Stage 2: Install GDT, IDT, PIC remap, and handle timer + keyboard interrupts.",
            "Stage 3: Enable physical page frame allocator, paging, and kernel `kmalloc`.",
            "Stage 4: Add preemptive task switching, simple initrd/FS, and interactive kernel shell.",
        ],
        "verification": [
            "Cross-compile cleanly with freestanding flags and verify multiboot/ELF header validity.",
            "Boot inside QEMU (when available) and assert expected serial log banner with zero triple faults.",
        ],
        "aliases": [
            "operating system", "os", "kernel", "bootloader", "xv6", "x86", "gdt", "idt",
            "paging", "scheduler", "syscall", "vfs", "bare metal", "osdev",
        ],
    },
    "physics-engine": {
        "summary": "Build a 2D/3D rigid-body physics engine with integration, broad-phase/narrow-phase collision detection, and impulse resolution.",
        "core_components": [
            "Body state & math (position, velocity, angle, angular velocity, mass/inertia, forces/torques)",
            "Fixed-timestep integrator (semi-implicit Euler or Verlet integration, damping, gravity)",
            "Collision detection (broad-phase AABB/spatial grid + narrow-phase circle/SAT/GJK contact manifolds)",
            "Impulse solver (restitution, friction, positional correction, joints/constraints, stacking stability)",
        ],
        "milestones": [
            "Stage 1: Integrate particles/circles under gravity with floor bounce and fixed `dt`.",
            "Stage 2: Add circle-circle and AABB-AABB detection plus elastic/inelastic impulse response.",
            "Stage 3: Support rotated polygons/boxes (SAT), angular impulse, and friction.",
            "Stage 4: Add broad-phase grid, iterative solver for stable stacks, and visual debug overlay.",
        ],
        "verification": [
            "Verify energy conservation in elastic collisions and exact resting contact on a floor.",
            "Confirm stacked boxes settle without exploding or tunneling across 1,000 fixed steps.",
        ],
        "aliases": [
            "physics engine", "rigid body", "collision detection", "sat", "gjk", "verlet",
            "impulse", "particle simulation", "box2d", "cloth simulation", "gravity sim",
        ],
    },
    "processor": {
        "summary": "Build a digital processor from logic gates/HDL (NAND -> ALU -> registers -> control unit -> instruction execution).",
        "core_components": [
            "Combinational gates & arithmetic (NAND/AND/OR/XOR, half/full adder, ripple/CLA ALU)",
            "Sequential state (flip-flops, registers, program counter, register file, RAM/ROM)",
            "Control unit & ISA decoder (opcode -> mux selects, write enables, branch control signals)",
            "Datapath & assembler (single-cycle or pipelined fetch/decode/execute + tiny program loader)",
        ],
        "milestones": [
            "Stage 1: Build logic gates, adders, and an ALU supporting add/sub/bitwise/flags.",
            "Stage 2: Add clocked registers, register file, and instruction/data memory.",
            "Stage 3: Wire control unit and execute a minimal ISA (LOAD/STORE/ADD/SUB/JMP/JZ).",
            "Stage 4: Write a tiny assembler and run loop/Fibonacci programs on the simulated CPU.",
        ],
        "verification": [
            "Verify ALU truth table and flag outputs (zero, carry, negative, overflow).",
            "Run assembled test programs (counter, Fibonacci, memory copy) and assert exact final register/RAM state.",
        ],
        "aliases": [
            "processor", "cpu", "alu", "hdl", "verilog", "nand2tetris", "logic gates",
            "instruction set", "isa", "assembler", "datapath", "pipeline", "computer architecture",
        ],
    },
    "programming-language": {
        "summary": "Build a programming language (interpreter, bytecode VM, or compiler) from lexing and parsing to AST/IR execution.",
        "core_components": [
            "Lexer / tokenizer (keywords, identifiers, literals, operators, comments, line/col spans)",
            "Parser (recursive descent / Pratt expression parser) producing typed AST with clear errors",
            "Semantic checks / scoping (lexical environments, closures, optional type checker)",
            "Backend (tree-walking evaluator, bytecode compiler + stack VM, or native/LLVM/WASM codegen)",
            "REPL, script runner, stdlib builtins, and syntax/runtime diagnostic formatter",
        ],
        "milestones": [
            "Stage 1: Implement lexer + Pratt/recursive-descent parser with AST pretty-printer.",
            "Stage 2: Build evaluator/VM for expressions, variables, conditionals, and loops.",
            "Stage 3: Add functions, recursion, closures, arrays/maps, and error stack traces.",
            "Stage 4: Add REPL, file execution, module imports, and optional compiler optimization/types.",
        ],
        "verification": [
            "Test operator precedence, closures, recursion (Fibonacci/factorial), scoping, and error line numbers.",
            "Verify invalid syntax produces clean error messages instead of crashing.",
        ],
        "aliases": [
            "programming language", "compiler", "interpreter", "lexer", "tokenizer", "parser",
            "ast", "pratt parser", "recursive descent", "lisp", "scheme", "monkey", "lox",
            "transpiler", "type checker", "llvm", "wasm", "bytecode", "repl", "dsl", "json parser",
        ],
    },
    "regex-engine": {
        "summary": "Build a regular expression engine supporting literals, wildcards, character classes, quantifiers, grouping, and NFA/DFA matching.",
        "core_components": [
            "Regex parser (literals, `.`, `^`, `$`, `[]` classes, `|`, `()`, `*`, `+`, `?`, `{m,n}`, escapes)",
            "Postfix/AST builder handling explicit concatenation and operator precedence",
            "Matcher engine (Thompson NFA construction + simulation, optional subset-construction DFA, or backtracking)",
            "Public API (`match`, `search`, `find_all`, `replace`, capture groups)",
        ],
        "milestones": [
            "Stage 1: Support literals, `.`, `^`, `$`, and basic backtracking match/search.",
            "Stage 2: Add `*`, `+`, `?`, character classes `[a-z]`, negated `[^...]`, and escapes.",
            "Stage 3: Switch to Thompson NFA simulation to guarantee linear-time matching (no ReDoS).",
            "Stage 4: Add alternation `|`, grouping `()`, bounded `{m,n}`, and `find_all` / `replace`.",
        ],
        "verification": [
            "Run matrix of match/non-match fixtures across anchors, classes, escapes, alternation, and quantifiers.",
            "Test pathological input (`a?`×25 + `a`×25) to confirm NFA executes in milliseconds (no catastrophic backtracking).",
        ],
        "aliases": [
            "regex", "regex engine", "regular expression", "nfa", "dfa", "thompson",
            "pattern matching", "finite automaton", "redos",
        ],
    },
    "search-engine": {
        "summary": "Build a full-text search engine with crawling/ingestion, tokenization, inverted index, TF-IDF/BM25 ranking, and snippet generation.",
        "core_components": [
            "Document ingestion & tokenizer (normalization, case-folding, stopwords, optional stemming)",
            "Inverted index (term -> posting list of doc IDs, term frequencies, and optional positions)",
            "Scoring & ranking (Boolean AND/OR/phrase matching + TF-IDF or Okapi BM25 ranking)",
            "Persistence, incremental updates/deletes, pagination, and highlighted result snippets",
        ],
        "milestones": [
            "Stage 1: Ingest documents, tokenize text, and build an in-memory inverted index.",
            "Stage 2: Support multi-term Boolean queries and exact phrase search (positional index).",
            "Stage 3: Implement BM25/TF-IDF relevance ranking and highlighted snippets.",
            "Stage 4: Persist index to disk, support incremental indexing, and benchmark query latency.",
        ],
        "verification": [
            "Assert exact ranking order on a controlled corpus where one doc clearly matches more strongly.",
            "Test unknown terms, empty queries, punctuation, Unicode text, and deleted documents.",
        ],
        "aliases": [
            "search engine", "full-text search", "inverted index", "bm25", "tf-idf", "crawler",
            "web crawler", "indexer", "lucene", "elasticsearch", "ranking",
        ],
    },
    "shell": {
        "summary": "Build a Unix/POSIX-style command shell with prompt loop, tokenization, builtins, process spawning, pipes, and I/O redirection.",
        "core_components": [
            "Interactive REPL (prompt, command history, signal handling like Ctrl+C without killing shell)",
            "Lexer & parser (quotes, escapes, env var expansion, `;`, `|`, `<`, `>`, `>>`, `2>`, `&`)",
            "Built-in commands (`cd`, `pwd`, `exit`, `export`, `echo`, `type`, `history`)",
            "Executor (PATH resolution, process spawn/fork-exec, pipe chaining, redirections, job control)",
        ],
        "milestones": [
            "Stage 1: Read-parse-execute loop running external binaries and exiting cleanly.",
            "Stage 2: Add builtins (`cd`, `pwd`, `export`, `echo`, `exit`) and quote/escape parsing.",
            "Stage 3: Add `>`, `>>`, `<` file redirection and multi-stage `|` pipelines.",
            "Stage 4: Add background jobs, `&&`/`||` chaining, history, and tab completion.",
        ],
        "verification": [
            "Verify quoted strings with spaces, `cd` changing parent cwd, redirection writing files, and piped commands.",
            "Verify unknown commands print an error and return non-zero status without exiting the shell.",
        ],
        "aliases": [
            "shell", "bash", "zsh", "posix shell", "command interpreter", "pipes",
            "redirection", "job control", "sh", "repl shell",
        ],
    },
    "template-engine": {
        "summary": "Build a safe template engine supporting variable interpolation, auto-escaping, conditionals, loops, filters, and inheritance.",
        "core_components": [
            "Template lexer/parser splitting literal text, expressions `{{ ... }}`, and control tags `{% ... %}`",
            "AST nodes (Text, Variable/Lookup, If/Elif/Else, For, Block/Extends, Include, Filters)",
            "Compiler/renderer evaluating against context dict with dotted/index lookup and HTML auto-escaping",
            "Compiled template cache and line-numbered syntax/runtime errors",
        ],
        "milestones": [
            "Stage 1: Render literal text and `{{ var }}` / dotted attribute lookups with HTML escaping.",
            "Stage 2: Add `{% if %}` / `{% else %}` / `{% endif %}` and `{% for %}` loops.",
            "Stage 3: Add pipe filters (`upper`, `lower`, `default`, `safe`) and raw/escape control.",
            "Stage 4: Add layout inheritance (`extends`/`block`), `include`, and compiled template caching.",
        ],
        "verification": [
            "Confirm `<script>` payloads in variables are HTML-escaped by default (XSS safety).",
            "Test nested loops, missing keys, conditionals, filters, and block overrides.",
        ],
        "aliases": [
            "template engine", "templating", "jinja", "mustache", "handlebars", "ejs",
            "html template", "auto-escaping", "code template",
        ],
    },
    "text-editor": {
        "summary": "Build a fast terminal or GUI text editor with efficient buffer storage, cursor/viewport scrolling, editing commands, and undo/redo.",
        "core_components": [
            "Text buffer (array of lines, gap buffer, piece table, or rope) with line/col offset mapping",
            "Cursor, selection & viewport manager (wrapping, smooth scrolling, UTF-8/tab width handling)",
            "Terminal raw-mode or GUI canvas renderer (dirty lines, status bar, line numbers, syntax highlight)",
            "File I/O (atomic save, dirty flag), incremental search, and command-based undo/redo stack",
        ],
        "milestones": [
            "Stage 1: Implement buffer data structure with insert/delete/split-line/join-line operations.",
            "Stage 2: Wire viewport rendering, arrow/Home/End/PageUp/Down navigation, and file open/save.",
            "Stage 3: Add undo/redo history, search (`Ctrl+F`), copy/paste, and unsaved-change prompt.",
            "Stage 4: Add lexer-driven syntax highlighting, auto-indent, and large-file responsiveness.",
        ],
        "verification": [
            "Unit-test buffer edits (insert/delete at start, middle, end, multi-line paste, undo/redo symmetry).",
            "Test save/reload preserves exact UTF-8 bytes and newlines.",
        ],
        "aliases": [
            "text editor", "code editor", "kilo", "vim", "nano", "gap buffer", "piece table",
            "rope", "syntax highlighting", "undo redo", "terminal editor",
        ],
    },
    "visual-recognition-system": {
        "summary": "Build a computer vision pipeline for OCR, document scanning, object/face detection, or image classification from raw pixels.",
        "core_components": [
            "Image preprocessing (grayscale, resize, Gaussian blur, adaptive threshold, edge detection)",
            "Feature/region extraction (contours, Sobel/Canny edges, HOG descriptors, perspective transform)",
            "Classifier/matcher (template matching, k-NN/SVM/CNN, or character segmentation + recognizer)",
            "Post-processing & visualization (bounding boxes, confidence filtering, NMS, annotated output)",
        ],
        "milestones": [
            "Stage 1: Load images cleanly and apply grayscale, blur, thresholding, and edge detection.",
            "Stage 2: Extract candidate regions/contours/features or compute descriptors.",
            "Stage 3: Classify/recognize targets and filter overlapping boxes (NMS).",
            "Stage 4: Evaluate precision/accuracy on labeled sample images and export annotated results.",
        ],
        "verification": [
            "Test pipeline on clean and noisy synthetic/sample images and verify output boxes/labels.",
            "Ensure degenerate inputs (blank/tiny/1-channel images) fail gracefully without crashing.",
        ],
        "aliases": [
            "visual recognition", "computer vision", "ocr", "object detection", "face detection",
            "document scanner", "barcode", "image recognition", "opencv", "edge detection", "canny",
        ],
    },
    "voxel-engine": {
        "summary": "Build a Minecraft-style voxel engine with chunked 3D grids, culled mesh generation, procedural terrain, and camera interaction.",
        "core_components": [
            "Voxel storage (fixed-size chunks e.g. 16×16×16/16×256×16, block IDs, flat indexed arrays)",
            "Face-culling mesher (emit only exposed faces; optional greedy meshing + ambient occlusion)",
            "Procedural terrain generator (Perlin/Simplex noise heightmaps, caves, biomes)",
            "Rendering & player physics (texture atlas, frustum culling, AABB collision, raycast place/break)",
        ],
        "milestones": [
            "Stage 1: Create chunk data array and emit culled cube faces for a single test chunk.",
            "Stage 2: Generate heightmap terrain across multiple chunks with seamless border culling.",
            "Stage 3: Add first-person camera, gravity/AABB collision, and raycast block breaking/placing.",
            "Stage 4: Add dynamic chunk streaming, texture atlas, fog/lighting, and world save/load.",
        ],
        "verification": [
            "Verify interior faces between adjacent solid voxels are culled (dramatically fewer triangles).",
            "Verify deterministic noise seed produces identical terrain and raycast picks exact hit voxel.",
        ],
        "aliases": [
            "voxel", "voxel engine", "minecraft", "chunk meshing", "greedy meshing",
            "perlin noise", "block world",
        ],
    },
    "web-browser": {
        "summary": "Build a browser engine pipeline from HTTP fetch and HTML/CSS parsing to DOM, style tree, box layout, and painted display list.",
        "core_components": [
            "Networking & URL loader (URL parser, HTTP/HTTPS GET, redirects, resource decoding)",
            "HTML parser producing DOM tree + CSS parser producing stylesheet rules & specificity",
            "Style resolution (selector matching, cascade, inheritance, default UA stylesheet)",
            "Layout engine (block/inline box model, dimensions, margin/padding/border) + paint display list",
        ],
        "milestones": [
            "Stage 1: Parse URLs and HTML into a clean DOM tree (handling nested tags, attributes, text).",
            "Stage 2: Parse CSS rules and compute resolved style values per DOM node.",
            "Stage 3: Compute box-model layout rectangles (`x, y, width, height`) top-down.",
            "Stage 4: Rasterize/paint display commands (rects, borders, text) to image or GUI window.",
        ],
        "verification": [
            "Verify DOM tree structure on malformed/self-closing HTML and CSS specificity ordering.",
            "Assert computed box layout coordinates on nested blocks with padding, borders, and margins.",
        ],
        "aliases": [
            "web browser", "browser engine", "html parser", "css parser", "dom", "layout engine",
            "rendering engine", "box model", "display list", "browser",
        ],
    },
    "web-server": {
        "summary": "Build a concurrent HTTP/1.1+ web server handling sockets, request parsing, routing, static files, security, and middleware.",
        "core_components": [
            "TCP listener & concurrency model (thread pool, async event loop, or epoll/IOCP reactor)",
            "HTTP request parser (request line, headers, Content-Length/chunked body, query params, limits)",
            "Router & middleware pipeline (method + path params, logging, CORS, error handler, JSON helper)",
            "Response serializer (status codes, keep-alive, MIME types, gzip, safe static file serving)",
        ],
        "milestones": [
            "Stage 1: Accept TCP connections and parse/respond with valid HTTP/1.1 200 responses.",
            "Stage 2: Add concurrent handling, proper header/body parsing, and clean 400/404/405/500 errors.",
            "Stage 3: Build route matching (dynamic params, query strings), JSON APIs, and static files.",
            "Stage 4: Add path-traversal protection, keep-alive, request timeouts, and middleware hooks.",
        ],
        "verification": [
            "Test concurrent GET/POST requests, 404/405 responses, malformed requests, and large headers.",
            "Verify `../../etc/passwd` or `..\\..\\` static paths are strictly rejected (403/404).",
        ],
        "aliases": [
            "web server", "http server", "http", "https", "rest server", "socket server",
            "static server", "asgi", "wsgi", "reverse proxy", "web framework", "express", "flask",
        ],
    },
    "uncategorized": {
        "summary": "Specialized systems engineering builds including DNS servers, spreadsheets, compression tools, package managers, CI runners, chat servers, audio/synth engines, and ML algorithms.",
        "core_components": [
            "Protocol/file-format specification (wire bytes, grammar, formula DAG, or archive layout)",
            "Core algorithm or engine (Huffman/LZ77, DNS record codec, dependency resolver, CI runner)",
            "CLI/API/UI surface with clear input validation and deterministic error handling",
            "Automated conformance test suite covering RFC/format fixtures and edge cases",
        ],
        "milestones": [
            "Stage 1: Define exact data/wire format or algorithm spec and build round-trip parser/serializer.",
            "Stage 2: Implement core execution logic decoupled from I/O.",
            "Stage 3: Connect network/filesystem/UI interface and add caching/persistence.",
            "Stage 4: Validate against real-world fixtures, fuzz edge cases, and measure performance.",
        ],
        "verification": [
            "Run round-trip fidelity checks (compress/decompress, encode/decode, resolve dependencies).",
            "Test edge cases: empty input, cyclic dependencies/formulas, corrupt headers, and Unicode text.",
        ],
        "aliases": [
            "dns", "spreadsheet", "excel clone", "compression", "zip", "huffman", "lz77",
            "package manager", "npm", "ci", "continuous integration", "chat service", "recommender",
            "spam detector", "decision trees", "json algorithm", "webgl", "audio", "synthesizer",
            "pdf", "qrcode", "qr code", "password manager", "redis clone", "kafka", "mqtt",
            "markdown parser", "static site generator", "ssg", "linter", "formatter", "profiler",
        ],
    },
}

_BUILD_INTENT_RE = re.compile(
    r"(?i)\b("
    r"build (?:my|your|an?|the) own|"
    r"from scratch|"
    r"create (?:an?|my) (?:own )?(?:database|compiler|interpreter|llm|rag|git|docker|shell|browser|server|regex|search engine|editor|emulator|vm|blockchain|allocator|kernel|os|physics engine|3d renderer|ray ?tracer|voxel|neural network|bittorrent|template engine|frontend framework|framework|dns|package manager|language)|"
    r"write (?:an?|my) (?:own )?(?:database|compiler|interpreter|llm|git|docker|shell|browser|http server|web server|regex|search engine|text editor|emulator|vm|blockchain|malloc|allocator|kernel|physics engine|ray ?tracer|voxel|neural network|bittorrent|template engine|dns|language)|"
    r"implement (?:an?|my) (?:own )?(?:database|compiler|interpreter|b-?tree|lsm|wal|raft|paxos|llm|transformer|attention|rag|git|container|shell|browser|http server|regex|nfa|dfa|bm25|inverted index|gap buffer|piece table|rope|emulator|chip-?8|blockchain|malloc|tcp|udp|dns|autograd|backprop|sat|physics)"
    r")\b"
)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9+.#-]+", " ", (text or "").lower()).strip()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def _load() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    global _CATALOG, _FLAT_ENTRIES, _CAT_BY_SLUG
    if _CATALOG is not None and _FLAT_ENTRIES is not None and _CAT_BY_SLUG is not None:
        return _CATALOG, _FLAT_ENTRIES, _CAT_BY_SLUG
    with _LOCK:
        if _CATALOG is not None and _FLAT_ENTRIES is not None and _CAT_BY_SLUG is not None:
            return _CATALOG, _FLAT_ENTRIES, _CAT_BY_SLUG
        raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        flat: list[dict[str, Any]] = []
        by_slug: dict[str, dict[str, Any]] = {}
        for cat in raw.get("categories", []):
            by_slug[cat["slug"]] = cat
            for entry in cat.get("entries", []):
                item = dict(entry)
                item["category_slug"] = cat["slug"]
                item["category"] = cat["title"]
                flat.append(item)
        _CATALOG = raw
        _FLAT_ENTRIES = flat
        _CAT_BY_SLUG = by_slug
        return raw, flat, by_slug


def stats() -> dict[str, int]:
    """Return exact counts for the bundled build-your-own-x dataset."""
    cat, flat, _ = _load()
    langs = {e["language"] for e in flat if e.get("language")}
    return {
        "categories": len(cat.get("categories", [])),
        "entries": len(flat),
        "languages": len(langs),
    }


def list_categories() -> list[dict[str, Any]]:
    """Return all 31 categories with counts, languages, and blueprint summaries."""
    cat, _, _ = _load()
    out: list[dict[str, Any]] = []
    for c in cat.get("categories", []):
        bp = BLUEPRINTS.get(c["slug"], {})
        out.append({
            "slug": c["slug"],
            "title": c["title"],
            "count": c["count"],
            "languages": list(c.get("languages", [])),
            "summary": bp.get("summary", ""),
        })
    return out


def _lang_match(entry_lang: str, wanted: str) -> bool:
    if not wanted:
        return True
    w = wanted.strip().lower()
    el = (entry_lang or "").lower()
    if w == el:
        return True
    # Handle aliases like "js" -> "javascript", "ts" -> "typescript", "py" -> "python", "cpp" -> "c++"
    alias_map = {
        "js": "javascript",
        "ts": "typescript",
        "py": "python",
        "cpp": "c++",
        "cs": "c#",
        "csharp": "c#",
        "golang": "go",
        "node": "node.js",
        "nodejs": "node.js",
        "rb": "ruby",
        "rs": "rust",
        "sh": "shell",
    }
    w_norm = alias_map.get(w, w)
    tokens = [t.strip() for t in re.split(r"[/,&]|\bor\b", el) if t.strip()]
    if w_norm in tokens or w in tokens:
        return True
    if w_norm == "c":
        return "c" in tokens
    return w_norm in el and (len(w_norm) > 2 or w_norm == el)


def resolve_category(topic: str) -> str | None:
    """Resolve a free-text topic, slug, or alias to one of the 31 category slugs."""
    raw = (topic or "").strip()
    if not raw:
        return None
    _, _, by_slug = _load()
    s = _slug(raw)
    if s in by_slug:
        return s

    norm = _norm(raw)
    # Exact title match
    for slug, cat in by_slug.items():
        if _norm(cat["title"]) == norm:
            return slug

    # Alias exact or phrase match (longest alias wins)
    best_slug: str | None = None
    best_score = 0
    for slug, bp in BLUEPRINTS.items():
        if slug == "uncategorized":
            continue
        for alias in bp.get("aliases", []):
            an = _norm(alias)
            if not an:
                continue
            if norm == an:
                return slug
            if re.search(rf"\b{re.escape(an)}\b", norm):
                score = 100 + len(an)
                if score > best_score:
                    best_score = score
                    best_slug = slug
        title_norm = _norm(by_slug.get(slug, {}).get("title", ""))
        if title_norm and re.search(rf"\b{re.escape(title_norm)}\b", norm):
            score = 120 + len(title_norm)
            if score > best_score:
                best_score = score
                best_slug = slug

    if best_slug:
        return best_slug

    # Check uncategorized aliases last
    for alias in BLUEPRINTS.get("uncategorized", {}).get("aliases", []):
        an = _norm(alias)
        if an and (norm == an or re.search(rf"\b{re.escape(an)}\b", norm)):
            return "uncategorized"

    # Fuzzy fallback using rapidfuzz
    try:
        from rapidfuzz import fuzz
        scored: list[tuple[int, str]] = []
        for slug, cat in by_slug.items():
            cand = cat["title"] + " " + " ".join(BLUEPRINTS.get(slug, {}).get("aliases", [])[:8])
            sc = int(max(fuzz.token_set_ratio(norm, _norm(cat["title"])), fuzz.partial_ratio(norm, _norm(cand))))
            if sc >= 82:
                scored.append((sc, slug))
        if scored:
            scored.sort(key=lambda x: -x[0])
            return scored[0][1]
    except Exception:
        pass
    return None


def search(
    query: str = "",
    language: str = "",
    category: str = "",
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Search across all 383 build-your-own-x guides with optional language & category filters."""
    _, flat, _ = _load()
    q = (query or "").strip()
    q_norm = _norm(q)
    lang = (language or "").strip()
    cat_slug = resolve_category(category) if category else None
    q_tokens = [t for t in re.findall(r"[a-z0-9+.#-]+", q_norm) if len(t) > 1 or t in ("c", "r")]
    q_cat = resolve_category(q) if (q and not cat_slug) else None

    results: list[tuple[float, dict[str, Any]]] = []
    for entry in flat:
        if cat_slug and entry["category_slug"] != cat_slug:
            continue
        if lang and not _lang_match(entry.get("language", ""), lang):
            continue
        if not q_norm:
            results.append((1.0, entry))
            continue

        title_l = (entry.get("title") or "").lower()
        cat_l = (entry.get("category") or "").lower()
        lang_l = (entry.get("language") or "").lower()
        url_l = (entry.get("url") or "").lower()
        hay = f"{title_l} {cat_l} {lang_l} {url_l}"

        score = 0.0
        if q_norm in title_l:
            score += 90.0
        elif q_norm in hay:
            score += 50.0

        token_hits = 0
        for tok in q_tokens:
            if re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", title_l):
                score += 28.0
                token_hits += 1
            elif re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", cat_l):
                score += 18.0
                token_hits += 1
            elif tok in hay:
                score += 10.0
                token_hits += 1

        if q_cat and entry["category_slug"] == q_cat:
            # Prefer exact phrase/token hits inside uncategorized rather than dumping all 66 entries
            if q_cat != "uncategorized" or token_hits > 0:
                score += 32.0

        if score <= 0.0:
            try:
                from rapidfuzz import fuzz
                fz = float(fuzz.token_set_ratio(q_norm, _norm(f"{title_l} {cat_l}")))
                if fz >= 75.0:
                    score = fz * 0.4
            except Exception:
                pass

        if score > 0.0:
            results.append((score, entry))

    results.sort(key=lambda x: (-x[0], x[1]["category"], x[1]["language"], x[1]["title"]))
    cap = max(1, min(50, int(limit or 12)))
    return [item for _, item in results[:cap]]


def get_blueprint(topic: str, language: str = "", max_refs: int = 10) -> dict[str, Any] | None:
    """Return the full engineering blueprint plus matching curated guides for a topic."""
    slug = resolve_category(topic)
    if not slug:
        return None
    _, _, by_slug = _load()
    cat = by_slug.get(slug)
    bp = BLUEPRINTS.get(slug)
    if not cat or not bp:
        return None

    lang = (language or "").strip()
    refs: list[dict[str, Any]] = []
    if slug == "uncategorized":
        refs = search(query=topic, language=lang, category="uncategorized", limit=max_refs)
        if not refs:
            refs = search(query="", language=lang, category="uncategorized", limit=max_refs)
    else:
        if lang:
            refs = search(query="", language=lang, category=slug, limit=max_refs)
        if len(refs) < max_refs:
            seen = {r["id"] for r in refs}
            extra = search(query="", language="", category=slug, limit=max_refs * 2)
            for item in extra:
                if item["id"] not in seen:
                    refs.append(item)
                    seen.add(item["id"])
                if len(refs) >= max_refs:
                    break

    return {
        "slug": slug,
        "title": cat["title"],
        "entry_count": cat["count"],
        "languages": list(cat.get("languages", [])),
        "summary": bp["summary"],
        "core_components": list(bp["core_components"]),
        "milestones": list(bp["milestones"]),
        "verification": list(bp["verification"]),
        "guides": refs[: max(1, min(25, int(max_refs or 10)))],
    }


def format_categories() -> str:
    """Format all 31 categories with counts and summary counts."""
    st = stats()
    lines = [
        f"Build Your Own X Knowledge Base — {st['categories']} categories, "
        f"{st['entries']} curated guides, {st['languages']} language labels (CC0 1.0):",
    ]
    for c in list_categories():
        sample_langs = ", ".join(c["languages"][:5])
        if len(c["languages"]) > 5:
            sample_langs += f", +{len(c['languages']) - 5}"
        lines.append(f"- {c['title']} (`{c['slug']}`): {c['count']} guides [{sample_langs}]")
    return "\n".join(lines)


def format_search(
    query: str = "",
    language: str = "",
    category: str = "",
    limit: int = 12,
) -> str:
    """Format matching guides as concise readable Markdown bullets with URLs."""
    hits = search(query=query, language=language, category=category, limit=limit)
    if not hits:
        filters = ", ".join(x for x in [f"query='{query}'" if query else "", f"language='{language}'" if language else "", f"category='{category}'" if category else ""] if x)
        return f"No build-your-own-x guides matched ({filters or 'empty query'}). Call search_build_guides with no arguments to list all 31 categories."
    hdr_parts = [f"Found {len(hits)} build-your-own-x guide(s)"]
    if query:
        hdr_parts.append(f"for '{query}'")
    if language:
        hdr_parts.append(f"in {language}")
    if category:
        hdr_parts.append(f"[{category}]")
    lines = [" ".join(hdr_parts) + ":"]
    for h in hits:
        tag_str = f" [{', '.join(h['tags'])}]" if h.get("tags") else ""
        lines.append(f"- [{h['category']}] **{h['language']}**: {h['title']}{tag_str} — {h['url']}")
    return "\n".join(lines)


def format_blueprint(topic: str, language: str = "", max_refs: int = 10) -> str:
    """Format a complete blueprint + curated guides; fall back to search if topic is unmatched."""
    bp = get_blueprint(topic, language=language, max_refs=max_refs)
    if not bp:
        return format_search(query=topic, language=language, limit=max_refs)
    lines = [
        f"## Build Your Own {bp['title']} (`{bp['slug']}`)",
        bp["summary"],
        f"Languages in catalog ({bp['entry_count']} guides): {', '.join(bp['languages'][:16])}"
        + ("..." if len(bp["languages"]) > 16 else ""),
        "",
        "### Core Components",
    ]
    for item in bp["core_components"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("### Build Milestones")
    for item in bp["milestones"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("### Verification Checks")
    for item in bp["verification"]:
        lines.append(f"- {item}")
    if bp["guides"]:
        lines.append("")
        lang_note = f" (prioritizing {language})" if language else ""
        lines.append(f"### Curated Reference Guides{lang_note}")
        for g in bp["guides"]:
            tag_str = f" [{', '.join(g['tags'])}]" if g.get("tags") else ""
            lines.append(f"- **{g['language']}**: {g['title']}{tag_str} — {g['url']}")
    return "\n".join(lines)


def auto_context_for_goal(goal: str) -> str:
    """Return a compact blueprint block ONLY when `goal` clearly asks to build a system from scratch."""
    g = (goal or "").strip()
    if not g or not _BUILD_INTENT_RE.search(g):
        return ""
    slug = resolve_category(g)
    if not slug:
        return ""
    # Detect requested language if mentioned
    lang = ""
    for candidate in ("python", "typescript", "javascript", "rust", "go", "c++", "c#", "java", "ruby", "zig", "kotlin", "swift", "c"):
        if re.search(rf"(?<![a-z0-9]){re.escape(candidate)}(?![a-z0-9])", g.lower()):
            lang = candidate
            break
    text = format_blueprint(slug, language=lang, max_refs=5)
    return text[:2400]

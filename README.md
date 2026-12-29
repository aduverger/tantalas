# Tantalas — Final Fantasy IX 4K Remake Project

**Tantalas** is a 100% AI-coded, clean-room **4K 2026 visual remake engine for *Final Fantasy IX*** combining a **headless original FFIX simulation backend** (100% faithful quests, event scripts, battles, and minigames) with a modern **Unity 6 HDRP** renderer and a hybrid **Next-Gen 2.5D++ + Fixed-Cam 3D Diorama** asset pipeline powered by an RTX 5090.

> **Legal / Clean-Room Notice:** This repository contains **zero Square Enix copyrighted assets**. Running the game or asset pipeline requires a legally owned Steam copy of *Final Fantasy IX*.

---

## Documentation Index

Start here—every design decision, research finding, and workflow guardrail lives in `docs/`:

1. **[Vision & Goals](docs/00-vision-and-goals.md)** — North star, core design principles, clean-room boundary, and non-goals.
2. **[FFIX Engine Research & Open-Source Ecosystem](docs/01-ffix-engine-research.md)** — How FFIX works (`FF9StateSystem`, `EventEngine`/`EBin`, 2.5D walkmeshes & camera matrices, 3D battles) and open-source references (`Memoria`, `FF9Recomp`, `ff9-decomp`, `Hades-Workshop`).
3. **[System Architecture](docs/02-architecture.md)** — Dual-engine architecture (`ffix-core/`, `asset-pipeline/`, `client-unity6/`), state bridge contract, and Strangler-Fig incremental upgrade path.
4. **[Visual Direction & 4-Stage Asset Pipeline](docs/03-visual-and-asset-pipeline.md)** — Why Moguri Mod still feels old, the 2.5D++ PBR/Depth/Relighting pipeline, and how Cloud LLMs + Local RTX 5090 models split the work.
5. **[100% AI-Coded Dev Workflow](docs/04-ai-dev-workflow.md)** — Native Windows + RTX 5090 setup, Unity 6 HDRP code-first rules, Unity MCP autonomous screenshot QA loop, and model routing.
6. **[Implementation Roadmap](docs/05-roadmap.md)** — Phased plan from Phase 0 (Pre-RTX Prep) through Phase 1 (Greybox Bridge), Phase 2 (4K Vertical Slice), Phase 3 (Full-Game Pipeline), and Phase 4 (Hero 3D Dioramas).
7. **[ADR-001: Headless Simulation Backend Choice](docs/adr-001-backend-choice.md)** — Code-verified decision record choosing an out-of-process `.NET 8` headless host for Steam FFIX + Memoria over `ff9-decomp` and in-process Unity 6 hosting.
8. **[Binary Formats & Projection Math Spec](docs/06-binary-formats-spec.md)** — Clean-room byte-level spec for Steam `p0data*.bin`, `.bgi` walkmeshes, `.bgs` cameras/backgrounds, PSX→Unity 6 perspective projection math, and verified Prima Vista / Alexandria Field IDs.
9. **[Windows + RTX 5090 Bring-Up Guide](docs/windows-rtx5090-setup.md)** — Turnkey native Windows workstation setup for Steam FFIX, `.NET 8`, `uv`/PyTorch CUDA (Blackwell), Unity 6 HDRP (DXR), and Unity MCP.
10. **[Unity 6 HDRP Agent Rules](client-unity6/UNITY6_HDRP_RULES.md)** — Mandatory code-first Unity 6 HDRP, camera matrix, IPC, and visual QA guardrails for AI coding agents.

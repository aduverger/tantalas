# Final Fantasy IX Remake — Vision & Goals

## 1. North Star

Build a **4K, 2026-grade remake of *Final Fantasy IX*** whose graphical ambition aligns with ***Final Fantasy IX: Memoria Project*** (lush, stylized, Pixar-like fairytale lighting, rich PBR materials, atmospheric depth, modern 4K characters and VFX) while **preserving 100% of the original game**:

- All playable characters, supporting cast, and NPCs
- All quests, side quests, Active Time Events (ATEs), Chocographs, Tetra Master, and minigames
- Original narrative, dialogue, pacing, battle mechanics, formulas, and secrets

## 2. Core Principles & Architectural Orientations

1. **Preserve Gameplay by Running the Real Game Logic**
   - Do **not** manually re-implement 50+ hours of JRPG event scripts, bitflags, battle math, and edge cases from scratch.
   - Run FFIX's actual simulation logic (Event Engine VM, `FF9StateSystem`, battle engine, minigames) as a **headless backend**, driving a modern 3D renderer on top (the *Demon's Souls Remake* / *Diablo II: Resurrected* / *Oblivion Remastered* dual-engine pattern).

2. **Hybrid Visual Strategy: "Next-Gen 2.5D++" Baseline + Fixed-Cam 3D Diorama Overrides**
   - **Universal Baseline (all ~500+ field screens):** Upgrade every pre-rendered screen far beyond flat 2D upscaling (Moguri Mod) into a **relightable 2.5D++ PBR G-Buffer** (de-lit 4K Albedo + walkmesh-calibrated 32-bit Depth + Normals + Roughness/Metallic + Emissive + Shadow-Catcher proxy meshes) lit by real-time 3D lights, dynamic character shadows, volumetric fog, particles, and subtle camera parallax.
   - **Hero Room Overrides (optional per-screen):** Because both modes share the exact same walkmesh, camera matrix, and headless backend, any iconic area (e.g., *Prima Vista*, *Alexandria Main Square*, *Lindblum*) can seamlessly swap in a **full 3D Diorama scene** built around classic or gently dynamic camera angles.
   - **Already-3D Subsystems:** Battle arenas (~100+) and the World Map are natively 3D and will be upgraded directly with modern PBR geometry, lighting, foliage, skyboxes, and 4K VFX.

3. **100% AI-Coded, Code-First Engineering**
   - Every system, scene builder, shader, extractor, and test harness is designed to be authored, inspected, and verified by AI coding agents via CLI and MCP—avoiding manual GUI clicking and opaque binary workflows wherever possible.
   - Automated **visual self-verification** (deterministic Play-mode screenshot captures inspected by multimodal LLMs) is a first-class engineering requirement.

4. **Strict Clean-Room / Legal Boundary**
   - This repository ships **zero copyrighted Square Enix assets** (no original textures, models, scripts, audio, music, or FMVs).
   - Running the game or asset pipeline requires the user's **legally owned Steam copy of *Final Fantasy IX***. Original scripts, databases, audio, and reference assets are read from the local Steam installation into a gitignored build cache.

## 3. Target Development Environment

- **Primary dev machine:** Native **Windows** workstation with an **NVIDIA RTX 5090 (32 GB VRAM)**.
- **Primary frontend engine:** **Unity 6 (HDRP)** driven **code-first + Unity MCP**, leveraging DXR hardware ray tracing, DLSS, and the largest LLM C#/HLSL pre-training corpus.
- **Engine-agnostic insurance:** Core simulation (`ffix-core/`) and asset processing (`asset-pipeline/`) remain strictly decoupled from Unity so the renderer could be swapped (e.g., to Godot 4 `.NET`) without losing core engineering work.

## 4. Explicit Non-Goals (For Now)

- **Not** an action-RPG gameplay redesign (keep FFIX's faithful ATB/turn-based combat and original content).
- **Not** an in-place binary mod of the legacy 2016 Unity 5.3 Steam executable (Unity 5.3 cannot reach 2026 HDRP/DXR visual fidelity).
- **Not** a free-roaming 360° open-world reconstruction of all ~500 screens in v1 (FFIX's screens are non-Euclidean and scripts assume fixed camera framing; full 3D dioramas are scoped incrementally after the 2.5D++ pipeline works end-to-end).

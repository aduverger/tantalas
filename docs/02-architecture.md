# System Architecture

## 1. Core Pattern: Dual-Engine "Headless Simulation + Modern 3D Frontend"

We decouple **game rules & progression** from **2026 4K presentation**, following the architecture of *Demon's Souls Remake*, *Diablo II: Resurrected*, and *Oblivion Remastered*:

```text
┌─────────────────────────────────────────────────────────────────────────┐
│             client-unity6/  (Unity 6 HDRP + Unity MCP)                  │
│  • Code-first C# scene builders (zero manual GUI / raw YAML authoring)  │
│  • 2.5D++ PBR/Depth/Relighting Shader + DXR Ray-Traced GI/Shadows       │
│  • Optional Fixed-Cam 3D Diorama scene overrides per Field ID           │
│  • 4K PBR Character Rigs, Animation Retargeting, Cloth/Hair, VFX Graph  │
│  • Modern HD UI / Dialogue / Audio / Deterministic Screenshot QA        │
└───────────────────────────────────▲─────────────────────────────────────┘
                                    │  Thin Engine-Agnostic State Bridge
                                    │  (Tick input -> Read snapshot: Field ID,
                                    │   Camera Matrix, Actors [Pos/Rot/Anim],
                                    │   Battle State, Dialogue/UI, Audio Cues)
┌───────────────────────────────────▼─────────────────────────────────────┐
│               ffix-core/  (Pure C# .NET 8 Class Library)                │
│  • Headless FFIX Simulation derived from Memoria + FF9Recomp patterns   │
│  • Runs original EventEngine VM, EBin, FF9StateSystem, Battle ATB/AI    │
│  • Zero Unity 6 rendering coupling -> fast `dotnet test` unit tests     │
│  • Reads original scripts/DBs/walkmeshes from user's Steam FFIX folder  │
└───────────────────────────────────▲─────────────────────────────────────┘
                                    │  Shared Extracted Formats (JSON/GLB/EXR)
┌───────────────────────────────────▼─────────────────────────────────────┐
│            asset-pipeline/  (Python + PyTorch on RTX 5090)              │
│  • Extracts walkmeshes, camera matrices, backgrounds, models from Steam │
│  • Stage 1: Cloud LLM -> scene_manifest.json (lights, FX, atmosphere)   │
│  • Stage 2–3: Local RTX 5090 -> 4K De-lit Albedo, 32-bit Calibrated     │
│    Depth (.exr), Normals, Roughness/Metallic, Shadow-Catcher Mesh       │
│  • Outputs into local gitignored cache (`build-cache/assets/`)          │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Why Unity 6 (HDRP) + Engine-Agnostic Core?

### Why Unity 6 (HDRP) is the Primary Frontend
1. **RTX 5090 Hardware Ceiling:** HDRP ships native **DXR Hardware Ray Tracing** (Ray-Traced GI, reflections, soft shadows), volumetric fog, DLSS, VFX Graph, and Animation Rigging/IK out of the box.
2. **LLM Pre-Training & Library Ecosystem:** ~10x larger public corpus of C#, HLSL, ShaderLab, rigging, and PBR graphics code than Godot C#, plus mature libraries (`glTFast`, `UniTask`, etc.).
3. **Coordinate & Language Alignment:** Native C# end-to-end with Unity's exact `Y-up, left-handed` math conventions matching `Memoria`.
4. **Mature MCP Agent Tooling:** Official `unity mcp` (Unity 6) and community servers (e.g., *CoplayDev MCP for Unity*) allow terminal AI agents to compile, read Console logs, run Play-mode tests, and capture viewport screenshots without manual Editor interaction.

### Engine-Agnostic Escape Hatch
Because `ffix-core/` is pure `.NET 8` C# and `asset-pipeline/` emits standard open formats (`.exr`, `.png`, `.glb`, `.json`), **Unity 6 is strictly a thin rendering client**. If Unity Editor friction ever becomes a blocker during Milestone 0/1, swapping `client-unity6/` for `client-godot4/` preserves ~80% of our engineering investment.

---

## 3. Planned Repository Layout

```text
tantalas/
├── docs/                        # Architecture, research, pipeline, AI workflow, roadmap
├── ffix-core/                   # Pure C# (.NET 8) headless FFIX simulation & file parsers
│   ├── src/
│   │   ├── FfixCore.Formats/    # Parsers for Steam p0data*.bin, walkmeshes, cameras, .eb
│   │   ├── FfixCore.Sim/        # Headless EventEngine, FF9StateSystem, Battle Engine
│   │   └── FfixCore.Bridge/     # Clean snapshot/command interfaces consumed by any renderer
│   └── tests/                   # Fast headless `dotnet test` integration & determinism tests
├── asset-pipeline/              # Python (uv) offline extraction & 2.5D++/3D synthesis
│   ├── extract/                 # Steam FFIX / Moguri extractors -> normalized intermediate data
│   ├── llm_director/            # Cloud multimodal LLM: scene_manifest.json & visual QA
│   ├── gpu_synth/               # Local RTX 5090 PyTorch: de-light, depth, normals, PBR, proxy mesh
│   └── schemas/                 # JSON schemas for FieldManifest, Walkmesh, Camera, SceneLights
├── client-unity6/               # Code-first Unity 6 HDRP project
│   ├── Assets/
│   │   ├── Scripts/             # FieldBuilder, CameraSync, ActorRigSync, BattleRenderer, QAHarness
│   │   └── Shaders/             # HLSL/ShaderGraph 2.5D++ Depth/PBR/Shadow & Stylized Character shaders
│   └── UNITY6_HDRP_RULES.md     # Strict Unity 6 API guardrails for AI coding agents
├── tools/                       # Setup scripts, Steam path locator, visual diff helpers
└── build-cache/                 # GITIGNORED: extracted Steam data + generated 4K PBR/Depth packs
```

---

## 4. Key Architectural Contracts

### A. Backend-to-Frontend Bridge (`FfixCore.Bridge`)
The renderer never mutates FFIX internal state directly. Every simulation tick:
1. **Frontend → Backend (`InputFrame`):** Controller/keyboard input, UI selection commands, debug teleport/field-load commands.
2. **Backend → Frontend (`RenderSnapshot`):**
   - `GameMode` (`Field`, `Battle`, `WorldMap`, `Menu`, `FMV`)
   - `FieldState`: `FieldId`, active `CameraId`, exact projection/view matrix, active ambient/fog flags
   - `Actors[]`: `ActorId`, `ModelId`, world `(x, y, z)`, yaw/pitch/roll, `AnimationId`, normalized frame/time, visibility, talk/icon flags
   - `UiState`: active dialogue boxes, speaker ID, formatted text, choices, HUD/menu overlays
   - `AudioEvents[]`: BGM track/fade, SFX IDs, spatial source actor ID

### B. Strangler-Fig Field Resolution Order
When `FieldBuilder` loads `FieldId`:
1. Check `overrides/diorama/{field_id}/` → if a **Full 3D Diorama** exists, load it (aligned to the exact walkmesh footprint & camera anchor).
2. Else check `build-cache/2.5dpp/{field_id}/` → load the **Next-Gen 2.5D++ PBR/Depth/Lights pack**.
3. Else fallback → load the **raw extracted walkmesh + original/Moguri background** (greybox fallback).

This guarantees the entire 4-disc game stays playable at every stage of development while rooms are upgraded incrementally.

### C. Backend Decision (`ADR-001`)
- **Chosen:** Out-of-process clean-room `.NET 8` headless host loading the user's Steam FFIX + `Albeoris/Memoria` DLLs and streaming semantic snapshots via local IPC (shared memory / named pipe) to Unity 6 HDRP. See [ADR-001: Backend Choice](adr-001-backend-choice.md) and [Binary Formats & Projection Spec](06-binary-formats-spec.md).
- **Rejected:** `maurizi/ff9-decomp` (unlicensed C source, pervasive 32-bit pointer walls across 407 files, PS1 ISO-only data) — retained strictly as a read-only math/behavior oracle.

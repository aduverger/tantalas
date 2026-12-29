# Implementation Roadmap

We build strictly in **vertical slices**, retiring the highest technical risks first before scaling asset production across all ~500 screens.

---

## Phase 0 — Pre-RTX Prep & Architecture Reconnaissance *(Can Start Now on Linux!)*

Everything we can build and verify *before* switching to the Windows RTX 5090 machine:

1. **Repo Scaffolding & Schemas**
   - Set up `.gitignore` (blocking `build-cache/`, Unity `Library/`/`Temp/`, Python `.venv/`, Steam files), root `README.md`, and clean directory scaffolding (`ffix-core/`, `asset-pipeline/`, `client-unity6/`, `tools/`).
   - Define canonical JSON schemas (`asset-pipeline/schemas/`) for `FieldMetadata`, `Walkmesh`, `CameraProjection`, `SceneManifest` (lights/FX/atmosphere), and `RenderSnapshot`.
2. **Deep Code Study of Open-Source References**
   - Clone (into a gitignored `references/` folder) and analyze:
     - `Albeoris/Memoria` (exact `EventEngine`, `EBin`, `FF9StateSystem`, `FieldMap`, `btl_*` boundaries)
     - `bhuiyah/ff9-recomp-android` (exact Unity 5.2 shim surface & `.NET 8` hosting strategy)
     - `Tirlititi/Hades-Workshop` (exact binary layouts for `p0data*.bin`, walkmeshes, camera matrices, and `.eb` scripts)
     - `maurizi/ff9-decomp` (fallback C library feasibility & exact PS1 projection math)
   - Write an architectural ADR (`docs/adr-001-backend-choice.md`) confirming `Memoria/.NET 8` vs. `ff9-decomp/C` with exact file/interface mappings.
3. **Pure-Python Extractor & Math Prototypes (Unit-Tested)**
   - Implement walkmesh parser, PS1→Unity 6 camera projection matrix converter, walkmesh-to-depth least-squares calibrator, and `scene_manifest.json` validator in `asset-pipeline/` using synthetic test fixtures (ready to run against real Steam FFIX files on Day 1 on Windows).
4. **Windows RTX 5090 Bring-Up Checklist**
   - Write a turnkey setup script/guide (`docs/windows-rtx5090-setup.md`) covering Steam FFIX path config, Unity 6 HDRP + Unity MCP installation, `.NET 8`, and `uv` PyTorch CUDA environment verification.

**Exit Criteria:** Repo cleanly structured, backend ADR finalized, JSON schemas & calibration math unit-tested, turnkey Windows bring-up guide ready.

---

## Phase 1 — The "Greybox Bridge" PoC *(First Milestone on Windows RTX 5090)*

**Goal:** Retire 100% of core engine risk by proving real FFIX game logic can drive Unity 6.

- **Target Slice:** Pick **1 iconic enclosed sequence**:
  - *Option A (Recommended first test):* **Prima Vista Opening** (tiny 3-room ship interior, dialogue, cutscene, immediately leads into the first boss battle—lowest asset count, tests Field + Dialogue + Battle!).
  - *Option B:* **Alexandria Main Square** (exact *Memoria Project* benchmark).
- **Deliverables:**
  1. Extract real Steam FFIX walkmesh, camera matrix, and original background for the target room.
  2. Boot `ffix-core` headlessly on `.NET 8`, ticking real `EventEngine` scripts, input, and transitions.
  3. Render the raw walkmesh + matched Unity 6 camera + capsule/original Zidane mesh walking around, triggering real FFIX dialogue boxes and door transitions.
  4. Wire up the **Unity MCP deterministic screenshot QA harness**.

**Exit Criteria:** You can walk Zidane around a real FFIX room in Unity 6 driven by the real `EventEngine`, talk to an NPC, and transition rooms—plus the AI can capture automated screenshots via MCP.

---

## Phase 2 — 4K Vertical Slice ("2026 Quality Proof")

**Goal:** Prove the **2.5D++ visual pipeline** beats Moguri Mod by a generation—and reaches our 2026 visual bar—on that same playable slice.

- **Deliverables:**
  1. Run the **4-Stage Asset Pipeline** (Cloud LLM `scene_manifest.json` + RTX 5090 de-lighting, walkmesh-calibrated 32-bit Depth `.exr`, Normals, Roughness/Metallic, Shadow-Catcher proxy mesh) on the target rooms.
  2. Build the **Unity 6 HDRP 2.5D++ Shader & Custom Pass** (hardware Z-depth occlusion, dynamic PBR relighting, DXR real-time shadows on proxy geometry, HDRP volumetric fog, subtle camera parallax, animated torches/particles).
  3. Upgrade **1–2 hero characters** (Zidane/Vivi) to stylized 4K PBR rigs synced to `ffix-core` animation IDs, with modern cloth/hair physics and foot IK.
  4. Upgrade **1 real-time 3D battle arena** + battle UI/VFX driven live by `ffix-core`'s battle engine.
  5. Run automated visual QA loops comparing Beauty/Depth/Normal passes side-by-side against original Steam FFIX + Moguri Mod.

**Exit Criteria:** A genuinely playable, 4K 60–120fps slice that looks like a 2026 stylized game—visibly leaping past Moguri Mod in lighting, shadows, depth, atmosphere, and character quality.

---

## Phase 3 — Automated Pipeline Scaling (Full Disc 1 → Full Game)

**Goal:** Turn the proven single-room pipeline into a batch factory covering all ~500 screens, ~100 battle arenas, World Map, menus, audio, and FMVs.

- Batch-run Stages 0–3 across Disc 1 (Prima Vista → Alexandria → Evil Forest → Ice Cavern → Dali → Lindblum), then Discs 2–4.
- Implement modern 4K HD UI (menus, ATB battle HUD, dialogue portraits, Tetra Master) cleanly bound to `FfixCore.Bridge`.
- Integrate audio/music (orchestrated soundtrack / Moguri & Echo-S 9 voice hooks).
- Batch-remaster FMVs on the RTX 5090.
- Build automated regression sweeps (boot key save states across the game, verify zero crashes & valid depth/lighting screenshots).

---

## Phase 4 — Hero 3D Dioramas & Polish

**Goal:** Elevate the most iconic locations to full *Memoria Project*-style 3D Dioramas via the Strangler-Fig override system.

- Build Blender → Unity 6 modular architectural kits (Alexandria, Lindblum, Treno, Burmecia, Memoria).
- Replace hero rooms (starting with *Alexandria Main Square*) with full 3D Dioramas locked to exact walkmeshes, enabling subtle cinematic camera pans/dollies and full DXR Global Illumination.
- Polish character animations, facial expressions, summon/spell VFX, and performance profiles.

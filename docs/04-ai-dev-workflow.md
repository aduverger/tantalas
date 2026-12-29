# 100% AI-Coded Development Workflow (Windows + RTX 5090)

This project is designed to be **100% coded by AI agents**, with the human acting as **Tech Lead, Art Director, and Playtester**. Every tooling choice optimizes for fast, deterministic, text-first AI feedback loops.

---

## 1. Windows Machine Setup (Skip WSL2 for the Engine!)

**Do NOT put the repository inside WSL2 (`/home/...`).** Cross-filesystem I/O (`/mnt/c` ↔ WSL2) severely degrades build performance and breaks file watchers, and Unity 6, DX12/DXR (RTX 5090), Steam FFIX, and Unity MCP all run natively on Windows.

### Native Windows Environment
- **Workspace location:** Fast native NVMe path (e.g., `C:\dev\tantalas`).
- **Terminal:** Native **Windows Terminal (PowerShell 7)** running AI coding agents (`agy` CLI / IDE agent).
- **Required local installs on the RTX 5090 workstation:**
  1. **Steam + Legal copy of *Final Fantasy IX*** (plus optional Moguri Mod install as high-res background input).
  2. **.NET 8 SDK** (for `ffix-core/` builds and `dotnet test`).
  3. **Unity Hub + Unity 6 LTS (HDRP template)** with Windows DX12/DXR enabled.
  4. **Unity MCP Server** (Unity 6 official `unity mcp` or *CoplayDev MCP for Unity*) wired into your agent's MCP config.
  5. **Python 3.11+ via `uv` + PyTorch (Windows CUDA for RTX 5090)** for `asset-pipeline/`.
  6. **Git + Git LFS** (if storing any non-IP custom shaders/test fixtures later).
- *WSL2 / Docker exception:* Only spin up a local Docker/WSL2 HTTP microservice (`localhost:8000`) if a specific Linux-only open-source AI vision/3D model cannot install cleanly on native Windows CUDA.

---

## 2. The 2-Monitor Autonomous AI Dev Loop

- **Monitor 1:** Windows Terminal running the AI coding agent (connected to **Unity MCP**, `dotnet`, and Python CLI).
- **Monitor 2:** Unity 6 Editor (open and driven remotely via MCP) + live game preview (or original Steam FFIX side-by-side for 1:1 comparison).

### The 5-Step Loop Per Feature / Room
1. **Extract & Synthesize (`asset-pipeline/`):**
   Agent runs a CLI command (e.g., `uv run python -m asset_pipeline.process_field --field 56`) to extract walkmesh/camera/background and generate the 2.5D++ PBR/Depth/Proxy pack on the RTX 5090.
2. **Code (`ffix-core/` & `client-unity6/`):**
   Agent edits C# and HLSL/ShaderLab files directly. **Rule: never hand-edit noisy `.unity` YAML files—author scenes programmatically in C# or via Unity MCP.**
3. **Compile & Test:**
   - Pure logic: run `dotnet test` in `ffix-core/` (sub-second feedback, zero Unity overhead).
   - Renderer: trigger Unity recompilation and inspect Console errors via **Unity MCP**.
4. **Automated Visual Self-Verification (Critical!):**
   Agent boots a deterministic Play-mode QA harness via Unity MCP (e.g., *"Load Field #56, place Zidane at `(x, y, z)`, toggle torch light, save `beauty.png`, `depth_debug.png`, `normal_debug.png`, `shadow_debug.png`"*), inspects the captured images with multimodal vision, and self-corrects alignment, depth-occlusion, or shader bugs.
5. **Human Playtest & Art Direction:**
   Once automated checks pass, you playtest live with a controller on Monitor 2 and give high-level art/feel direction.

---

## 3. Code-First Unity 6 HDRP Guardrails (For Future Agents)

Because LLMs have heavy pre-training on legacy Unity 2019–2022 Built-in/URP APIs, every coding agent touching `client-unity6/` MUST follow these rules (also mirrored in `client-unity6/UNITY6_HDRP_RULES.md`):

- Target **Unity 6 LTS + HDRP** APIs exclusively (use `RenderGraph` / `CustomPass` APIs; never emit deprecated Unity 5/2019 Built-in or legacy URP `ScriptableRenderPass.Execute` boilerplate).
- Keep Unity scenes minimal (a single bootstrap scene); instantiate fields, cameras, lights, actors, and UI dynamically from C# scripts + `scene_manifest.json`.
- Never commit Steam FFIX binaries, extracted assets, or `build-cache/` to Git.
- Always run `dotnet test` for `ffix-core` changes and capture a deterministic QA screenshot for any shader, camera, or lighting change.

---

## 4. AI Model Routing Strategy

Match the model to the task rather than using one model blindly:

| Task Type | Recommended Models | Why |
|---|---|---|
| **Hard Architecture, Engine Bridge & Complex Shaders** | **Gemini Carbon** or **Claude Opus** *(or Antigravity **Orchestrator** with Carbon/Opus planning + **Helium** executing)* | Best at long-horizon systems design, decoupling `Memoria` from Unity 5.3, PS1→Unity projection math, and custom HDRP depth/relighting shaders. |
| **Daily Engineering & Pipelines** | **Gemini Neon** | Strong coding depth with faster iteration and better quota efficiency for extractors, importers, UI, tests, and iterative features. |
| **Long Autonomous CLI/Visual QA Loops** | **Astra 6.3** *(or Carbon/Neon/Opus with screenshot capture)* | Strong multimodal visual inspection and persistent autonomous build-test-fix loops. *(Note: video-generation ability ≠ writing HLSL shaders; visual verification loops are what make graphics coding accurate.)* |
| **Semantic Scene Manifests (`scene_manifest.json`)** | **Cloud Multimodal LLM** (Gemini Neon/Carbon, Opus, Astra) | Strong visual understanding of medieval fairytale art to place lights, fog, and animated FX accurately. |
| **Pixel-Exact Depth / Normals / De-lighting / PBR** | **Local RTX 5090 Specialized Vision Models** | True 16/32-bit linear `.exr` outputs strictly pixel-locked to FFIX's walkmesh at $0 marginal cost. |

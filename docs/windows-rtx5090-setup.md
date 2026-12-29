# Windows + RTX 5090 Workstation Bring-Up Guide

Turnkey setup checklist for bringing up **Tantalas** on the primary native Windows + NVIDIA RTX 5090 workstation before starting **Phase 1 (Greybox Bridge)**.

> **Rule #1: Stay native Windows — do NOT put this repo in WSL2.**
> Cross-filesystem I/O (`/mnt/c` ↔ WSL2) kills build performance and breaks file watchers, and Steam FFIX, Unity 6 HDRP (DX12/DXR), Unity MCP, and PyTorch CUDA (RTX 5090) all run natively on Windows.

---

## 1. Clone on Native NVMe Storage

Open **Windows Terminal (PowerShell 7)**:

```powershell
mkdir C:\dev -Force
cd C:\dev
git clone git@github.com:aduverger/tantalas.git
cd C:\dev\tantalas
```

Confirm Git & GitHub CLI:

```powershell
git --version
gh auth status --hostname github.com
```

---

## 2. Legal Steam *Final Fantasy IX* (+ Optional Memoria / Moguri Mod)

Tantalas ships **zero** Square Enix assets. Install your legally owned Steam copy of *Final Fantasy IX* (App ID `377840`), then verify the expected files exist:

```powershell
$env:TANTALAS_FFIX_DIR = "C:\Program Files (x86)\Steam\steamapps\common\FINAL FANTASY IX"

# Persist for all future terminals and agents:
[Environment]::SetEnvironmentVariable("TANTALAS_FFIX_DIR", $env:TANTALAS_FFIX_DIR, "User")

# Verify required Steam archives and managed assemblies exist:
@(
  "StreamingAssets\p0data11.bin",
  "StreamingAssets\p0data2.bin",
  "StreamingAssets\p0data4.bin",
  "StreamingAssets\p0data5.bin",
  "StreamingAssets\p0data7.bin",
  "x64\FF9_Data\mainData",
  "x64\FF9_Data\resources.assets",
  "x64\FF9_Data\Managed\Assembly-CSharp.dll",
  "x64\FF9_Data\Managed\UnityEngine.dll",
  "x64\FF9_Data\Plugins\FF9SpecialEffectPlugin.dll"
) | ForEach-Object {
  $p = Join-Path $env:TANTALAS_FFIX_DIR $_
  if (Test-Path $p) { "OK      $_" } else { "MISSING $_" }
}
```

### Recommended Community Installs (Into Steam FFIX)
- **Memoria Engine (`Albeoris/Memoria`):** Install via Memoria's official Windows patcher so `Memoria.Prime.dll`, `SaXAudio.dll`, and updated `Assembly-CSharp.dll` are available in `$env:TANTALAS_FFIX_DIR`.
- **Moguri Mod (optional, recommended for Phase 2):** Provides clean 4K upscaled backgrounds as a high-res input baseline for Stage 2 of `asset-pipeline/`.

> **Clean-Room Guardrail:** Never copy Steam FFIX binaries or extracted files outside gitignored `build-cache/` or `steam-data/`. Always check `git status` before committing.

---

## 3. Core Toolchains (.NET 8 SDK + Python `uv` + RTX 5090 CUDA)

### A. .NET 8 SDK (for `ffix-core/` headless simulation host)
Install **.NET 8 SDK (x64)** via winget or Microsoft installer:

```powershell
winget install Microsoft.DotNet.SDK.8
dotnet --info
```

Verify `8.0.x` appears under `.NET SDKs installed`.

### B. Python 3.11+ via `uv` (for `asset-pipeline/`)

```powershell
winget install astral-sh.uv
cd C:\dev\tantalas\asset-pipeline
uv sync
uv run pytest -v
uv run ruff check src tests
```

All 15 baseline unit tests should pass immediately on Windows.

### C. NVIDIA Driver + PyTorch CUDA for RTX 5090 (Blackwell `sm_120`)
- Install the latest **NVIDIA Game Ready / Studio Driver** supporting Blackwell (RTX 5090, 32 GB VRAM) and confirm with `nvidia-smi`.
- When adding local GPU synthesis models in Phase 2 (`Depth Pro` / `Depth Anything V2`, `Lotus` / `DSINE`, `StableDelight` / `RGB↔X`), install **PyTorch built for CUDA 12.8+** (required for Blackwell `sm_120` native kernels) in an optional `gpu` dependency group so CPU unit tests stay fast and lightweight:

```powershell
# Verification snippet once PyTorch CUDA is installed in Phase 2:
uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

*(If any single niche Linux-only open-source vision/3D model refuses to install on Windows CUDA, isolate only that model in a local Docker/WSL2 HTTP container on `localhost:8000` and keep the rest of Tantalas native Windows.)*

---

## 4. Unity 6 LTS (HDRP + DXR) & Unity MCP Setup

### A. Install Unity 6 LTS
1. Install **Unity Hub** (`winget install Unity.UnityHub`).
2. Install the latest **Unity 6 LTS** editor with **Windows Build Support (IL2CPP)** and **Visual Studio / .NET** tooling.
3. Initialize `C:\dev\tantalas\client-unity6` from the **3D (High Definition Render Pipeline / HDRP)** template: because `client-unity6/` already contains `UNITY6_HDRP_RULES.md` (and Unity Hub blocks creating projects in non-empty folders), create the template in a temporary folder (e.g., `C:\dev\_tmp-unity6`) and move `Assets/`, `Packages/`, and `ProjectSettings/` into `C:\dev\tantalas\client-unity6`—or let the Phase 1 agent scaffold `Packages/` and `ProjectSettings/` directly.
4. Enable **DirectX 12 + Hardware Ray Tracing (DXR)** in Project Settings:
   - `Player Settings → Windows → Graphics APIs`: **Direct3D12** first.
   - `HDRP Global Settings / Asset`: enable **Ray Tracing (DXR)**, **Volumetric Fog**, and **DLSS** (NVIDIA Deep Learning Super Sampling).

### B. Wire Up Unity MCP (For Terminal AI Agents)
Read [client-unity6/UNITY6_HDRP_RULES.md](../client-unity6/UNITY6_HDRP_RULES.md) before writing any Unity code.

Configure either:
- **Official Unity 6 CLI MCP server (`unity mcp`)**, or
- **CoplayDev `MCP for Unity`** (MIT, installed via Unity Package Manager Git URL).

Verify your terminal AI agent (`agy` CLI / IDE agent) can:
1. List active scene objects and read Unity Console errors.
2. Trigger C# script recompilation without manual clicks.
3. Enter/exit Play mode and save a deterministic viewport PNG into `build-cache/qa/`.

---

## 5. Day 1 Bring-Up Smoke Checklist (Before Starting Phase 1)

Run through this 5-minute gate on the Windows RTX 5090 machine:

- [ ] `nvidia-smi` reports **RTX 5090 (32 GB)** on native Windows.
- [ ] `$env:TANTALAS_FFIX_DIR` resolves and all required `p0data*.bin` + `Assembly-CSharp.dll` + `FF9SpecialEffectPlugin.dll` checks report `OK`.
- [ ] `dotnet --info` shows **.NET 8 SDK**.
- [ ] `cd C:\dev\tantalas\asset-pipeline && uv run pytest -v` passes **100%**.
- [ ] First real-archive smoke check: parse `StreamingAssets\p0data11.bin` with `tantalas_pipeline.formats.parse_unity_archive` and confirm `is_unity_raw == True`, `unity_version == "5.2.3p2"`, and non-empty object table.
- [ ] Unity 6 HDRP Editor opens `client-unity6/` on Monitor 2 with DX12/DXR active and responds to **Unity MCP** commands from Windows Terminal on Monitor 1.

Once every box is checked, begin **Phase 1: Greybox Bridge PoC** ([docs/05-roadmap.md](05-roadmap.md)) targeting **Prima Vista Opening (`Field 50/51/52`)** or **Alexandria Main Square (`Field 103/104`)**.

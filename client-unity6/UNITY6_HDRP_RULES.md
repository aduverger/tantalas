# Unity 6 LTS + HDRP Guardrails for AI Coding Agents (`client-unity6/`)

Every AI coding agent authoring C#, HLSL, ShaderLab, or scene code inside `client-unity6/` **MUST** follow these rules. They exist to prevent legacy Unity 5/2020/URP API hallucinations, binary-scene drift, and rendering/camera misregistration.

---

## 1. Engine Target & Forbidden Legacy APIs

- **Target strictly:** **Unity 6 LTS** + **High Definition Render Pipeline (HDRP)** + **Direct3D12 (DXR)** on Windows x64.
- **Render passes:** Use **HDRP `CustomPass` (`CustomPassVolume` / `CustomPass.Execute(CustomPassContext)`)** and **Unity 6 `RenderGraph`** APIs.

| Forbidden (Legacy / Wrong Pipeline) | Use Instead (Unity 6 HDRP) |
|---|---|
| Built-in `OnRenderImage(RenderTexture src, RenderTexture dst)` | HDRP `CustomPass` (`CustomPassInjectionPoint`) |
| Legacy URP `ScriptableRenderPass.Execute` (non-RenderGraph) | HDRP `CustomPass` / Unity 6 `RenderGraph` |
| `new Material(string shaderSource)` (removed after Unity 5) | Compiled `.shader` / `.hlsl` / Shader Graph assets |
| Legacy `WWW` / `Application.LoadLevel` | `System.IO` / `UnityWebRequest` / `SceneManager` |
| Legacy `UnityEngine.GUIText` / `NGUI` | **UI Toolkit** or modern Unity Canvas / TMP |
| `Shader.Find("Standard")` / Built-in `Surface` shaders | `HDRP/Lit`, `HDRP/Unlit`, or custom HDRP Shader Graph / HLSL |
| Loading Steam FFIX's Unity 5.2 `UnityEngine.dll` into Unity 6 | Out-of-process `ffix-core` over Windows Shared Memory IPC |

---

## 2. Code-First Scene Architecture (No Manual GUI / No Raw YAML Edits)

- **Single minimal bootstrap scene:** Keep only one tiny bootstrap scene (`Bootstrap.unity`) containing the entry-point `MonoBehaviour`.
- **Never hand-edit `.unity`, `.prefab`, or `.mat` YAML files** directly to construct levels (GUID/fileID indirection is brittle for AI edits).
- **Build everything programmatically at runtime (or via C# Editor scripts / Unity MCP):**
  - `FieldBuilder` reads `FieldMetadata` + `SceneManifest` JSON + `build-cache/` textures/meshes and instantiates the camera, 2.5D++ background pass or 3D Diorama override, shadow-catcher proxy mesh, HDRP lights, volumetric fog, and particle FX dynamically.
  - `ActorRigSync` spawns/pools character rigs from `RenderSnapshot.Actors[]`.

---

## 3. Exact Camera, Coordinate & Geometry Contracts (From `asset-pipeline`)

All mathematical contracts below are implemented in `asset-pipeline/` (clean-room synthetic tests assert `< 1e-6 px`; spot-checked at `< 1e-12 px` against external FFIX `.bgs.bytes` field maps):

1. **World Space & Scale:**
   - Standard Unity left-handed **Y-up** coordinates (`+X` right, `+Y` up, `+Z` forward).
   - Default HDRP metric scale is **`1 / 256.0`** (`~1.69 m` character height) so HDRP physical light intensities (candela/lux/EV100), shadow cascades, and volumetric fog behave realistically. Never mix raw PSX integer units (`~432` units tall) with HDRP lights.
2. **Camera Matrix Assignment (CRITICAL):**
   - Set `camera.transform.position` and `camera.transform.rotation` from `UnityCameraParams.position_world` and `rotation_matrix_world` (guaranteed strictly orthonormal `det = +1` via RQ decomposition).
   - Set `camera.nearClipPlane = near_clip` and `camera.farClipPlane = far_clip` so HDRP culling, shadow cascades, and volumetric fog match the baked projection matrix.
   - **ALWAYS assign the full `camera.projectionMatrix` from `UnityCameraParams.projection_matrix`** by populating `m[row, col] = projection_matrix[row][col]` (or `m.SetRow(row, ...)` — **do NOT transpose** and do **not** pass JSON rows to `new Matrix4x4(col0, col1, col2, col3)`). Use `GL.GetGPUProjectionMatrix` where needed in custom shaders.
   - **Do NOT** reconstruct the projection solely from scalar `vertical_fov_deg` + `lens_shift_x/y`: real Q12-quantized FFIX cameras can carry a small nonzero `projection_matrix[0, 1]` skew term that scalar physical-camera parameters cannot represent.
3. **Triangle Winding & Culling:**
   - **Shadow-catcher proxy meshes** exported by `tantalas_pipeline.math.shadow_catcher` are already wound **clockwise (front-facing toward the camera)** for Unity's default `Cull Back`. Do not flip winding or force `Cull Off` on depth proxies.
   - **Raw `.bgi` walkmesh triangles** preserve original PSX vertex order after Y-negation and may have mixed winding—render any walkmesh debug visualization double-sided (`Cull Off`) or orient face normals upward (`dot(n, Vector3.up) > 0`) before using them as single-sided shadow catchers.

---

## 4. Out-of-Process Simulation & Frame Pacing (`ffix-core` IPC)

- `client-unity6` is a **pure rendering & input client**—never duplicate FFIX quest flags, battle math, or `EventEngine` logic inside Unity scripts.
- **IPC loop:** Each Unity `Update()`:
  1. Write current controller/keyboard `InputFrame` into shared memory (`MemoryMappedFile`).
  2. When a fixed simulation tick is due (`30 Hz` Field / `15 Hz` Battle / `20 Hz` World), signal `ffix-core` and read the fresh `RenderSnapshot` in the same frame (`< 0.2 ms` target round-trip).
  3. Between sim ticks, smoothly interpolate actor transforms (`Lerp` / `Slerp`) and drive 60–120 FPS character animations, cloth/hair physics, and foot IK so motion is fluid on RTX 5090 displays without breaking FFIX's fixed-step gameplay timing.

---

## 5. Strangler-Fig Room Resolution Order

When loading `FieldId`, `FieldBuilder` MUST resolve in this exact priority order:
1. `overrides/diorama/{field_id}/` → **Fixed-Cam 3D Diorama** (aligned 1:1 to walkmesh + camera matrix)
2. `build-cache/2.5dpp/{field_id}/` → **Next-Gen 2.5D++ PBR/Depth/Lights pack** (`scene_manifest.json` + 4K Albedo + 32-bit Depth `.exr` + Normals + Roughness/Metallic + Shadow-Catcher `.obj`)
3. Fallback → **Greybox walkmesh + raw extracted background**

---

## 6. Mandatory Verification Before Declaring Done

1. **Zero Console errors/warnings** after triggering recompile via **Unity MCP**.
2. **Deterministic Visual Self-Verification:** For any change touching cameras, 2.5D++ depth/relighting shaders, HDRP lighting, shadows, or character rigs, run the Play-mode QA harness via Unity MCP to capture into gitignored `build-cache/qa/`:
   - `beauty.png` (final HDRP lit frame)
   - `depth_debug.png` (linearized calibrated depth + actor depth occlusion check)
   - `normal_debug.png` (world/view-space normal map sanity check)
   - `shadow_debug.png` (character real-time shadow alignment on walkmesh/proxy stairs)
   Inspect the PNGs visually before claiming the visual change works.
3. **Clean-Room & Git Hygiene:** Never commit `Library/`, `Temp/`, `build-cache/`, or any extracted Steam FFIX asset.

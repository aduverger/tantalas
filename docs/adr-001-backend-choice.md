# ADR-001: Headless FFIX Simulation Backend Architecture

- **Status:** Accepted
- **Date:** 2026-12-29
- **Context:** Phase 0 code audit of `Albeoris/Memoria`, `bhuiyah/ff9-recomp-android`, `Tirlititi/Hades-Workshop`, and `maurizi/ff9-decomp`.

---

## 1. Decision

**Tantalas will run the user's legally installed Steam *Final Fantasy IX* + `Albeoris/Memoria` managed assemblies inside a dedicated, out-of-process, clean-room `.NET 8` headless simulation host (`ffix-core`), streaming high-level semantic state snapshots over local IPC (shared memory / named pipe) to the `client-unity6` (Unity 6 HDRP) renderer.**

We explicitly **reject** both:
- **`maurizi/ff9-decomp` (C DLL)** as a Phase 1 backend, and
- **In-process hosting** of Steam FFIX's Unity 5.2 assemblies inside Unity 6.

---

## 2. Options Evaluated

### Option A (Chosen): Out-of-Process Headless `.NET 8` Host for Steam FFIX + Memoria
- **How it works:** Loads the user's own Steam FFIX + Memoria DLLs (`UnityEngine.dll`, `Assembly-CSharp.dll`, `Memoria.Prime.dll`, `UnityEngine.UI.dll`, etc.) on modern `.NET 8` (replacing Unity's `.NET 3.5` BCL with `.NET 8` facades), binds headless shims to `UnityEngine.dll`'s internal calls (`MethodImplOptions.InternalCall`), executes native Windows x64 plugins (`FF9SpecialEffectPlugin.dll`, `SaXAudio.dll`) directly, and extracts high-level semantic state per tick for Unity 6 HDRP.
- **Why out-of-process (IPC) instead of in-process inside Unity 6?**
  - Steam FFIX ships **Unity 5.2.3p2**'s `UnityEngine.dll`, whose types, namespaces, and ABI directly collide with Unity 6's `UnityEngine.*.dll`. They cannot coexist inside the same Unity 6 AppDomain/process.
  - Separating `ffix-core` into its own `.NET 8` host process eliminates all assembly collisions, enables sub-second `dotnet test` loops without launching Unity 6, and allows Unity 6 HDRP to use IL2CPP, Burst, and DXR freely.
- **Why this avoids ~60%+ of `ff9-recomp-android`'s complexity on Windows x64:**
  - **No custom GPU/GLES renderer or D3D9→GLSL shader translator** (Unity 6 HDRP renders from semantic state).
  - **No x86-64 CPU emulator/JIT** for `FF9SpecialEffectPlugin.dll` (Windows x64 loads Steam's or Memoria's `.NET 10 NativeAOT` DLL natively).
  - **No custom audio engine port** (Windows x64 uses Memoria's MIT-licensed native `SaXAudio.dll` directly—also avoiding Memoria's 32-bit `int` pointer truncation bug in its SoLoud wrapper on 64-bit heaps).
- **Clean-room & Legal Alignment:**
  - Ships **zero** Square Enix binaries or decompiled game code.
  - Strictly clean-room: `ff9-recomp-android` and `Hades-Workshop` are **GPL-3.0** and must **never** have code copied into Tantalas; they serve strictly as architectural and format references.

### Option B (Rejected): `maurizi/ff9-decomp` Compiled as Native x64 Windows DLL
Auditing the actual repository revealed four decisive blockers:
1. **No open-source license on `src/`:** Only `tools/` is CC0; the decompiled C source has no license and relies on `.data`/`.rodata` blobs extracted directly from retail PS1 binaries.
2. **Hard 32-bit pointer walls across 407 of 555 C files:** ~3,079 `(u32)`/`(s32)` pointer casts, 17 in-place 32-bit file-offset-to-pointer relocations inside binary assets, 26-bit script pointer compression, 24-bit GPU OT links, overlapping fixed PS1 RAM overlays (`0x800A7000`, `0x801EDF00`), and 2,756 inline MIPS/GTE COP2 calls. Porting to x64 Windows is a multi-month, high-risk project.
3. **PS1 ISO-only data dependency:** Strictly requires 4 raw 2352-byte PS1 disc images (`FF9.IMG`, `0xDB`, TIM, AKAO); cannot consume Steam PC data, Moguri 4K backgrounds, or Echo-S voice hooks.
4. **Tightly fused battle/field rendering loops:** Blocking `VSync` loops and interleaved `btl_updateUnitModel` / VRAM `StoreImage` readbacks.
- **Retained role:** Keep `ff9-decomp` as a read-only **reference oracle** for verifying exact PS1 walkmesh (`bgi.c`), event VM (`event.c`), and battle formula edge cases.

### Option C (Rejected): Porting `Memoria` C# Source Directly Into Unity 6
- `Assembly-CSharp` has deep coupling across ~1,500+ files to Unity 5.2 APIs (`GameObject`, `Transform`, `Animation`, `AssetBundle` format 15, NGUI, D3D9 `vs_2_0` shader text strings).
- Distributing modified `Assembly-CSharp` C# source would also ship Square Enix-derived code inside Tantalas.

---

## 3. Hosting Mechanism: `.NET 8` Icall Binding Strategy

Steam FFIX + Memoria reach **~723** of `UnityEngine.dll`'s 3,788 `InternalCall` methods (primarily `Camera`, `Transform`, `GameObject`, `Animation`, `Application`, `Input`, `Time`, `AssetBundle`, `Mesh`, `Material`, `Shader`, `Font`). Standard `.NET 8` CoreCLR does **not** expose `mono_add_internal_call` for third-party assemblies.

We evaluate two clean-room hosting mechanisms (spiked first in Phase 1):

1. **Primary Spike — In-Memory IL Icall Rewriter on Standard `.NET 8` CoreCLR (`Mono.Cecil`):**
   - At host startup (in memory, never mutating Steam files on disk), rewrite `[MethodImpl(MethodImplOptions.InternalCall)]` methods in `UnityEngine.dll` into normal static calls targeting `Tantalas.UnityShim.dll`, then load the rewritten assembly into a standard `.NET 8` `AssemblyLoadContext`.
   - **Pros:** 100% pure C# on standard Windows `.NET 8` CoreCLR, zero C/ASM thunk compilation, full Visual Studio / `dotnet test` debugging, trivial native Windows P/Invoke.
2. **Proven Fallback — Embedded `.NET 8` MonoVM (`monosgen-2.0.dll`) on Windows x64:**
   - Exactly mirrors `ff9-recomp-android`'s proven mechanism (`mono_add_internal_call_with_flags` + thin C/x64 thunk table), if any edge case in `UnityEngine.dll` or `0Harmony.dll` resists in-memory IL rewriting.

Both options start with a **"named-STOP" bring-up stub** for all 3,788 icalls so we implement strictly the subset invoked during headless field/battle execution.

---

## 4. Authoritative Semantic Extraction Seam (Verified in `Memoria`)

Rather than intercepting low-level GPU draw calls, `ffix-core` reads FFIX's live simulation singletons at the end of each fixed simulation tick (`HonoBehaviorSystem` / `FPSManager`: 30 TPS field, 15 TPS battle, 20 TPS world):

| Domain | Authoritative Managed Singletons / Fields | Exported in `RenderSnapshot` |
|---|---|---|
| **Mode & Progression** | `FF9StateSystem.Instance.mode`, `Common.FF9.fldMapNo`, `EventState.ScenarioCounter` | Active mode (`Field`/`Battle`/`WorldMap`/`Menu`/`FMV`), `FieldId`, `SceneName` (`FBG_*`) |
| **Field Camera & Walkmesh** | `EventEngine.Instance.fieldmap` (`camIdx`, `scene.cameraList[camIdx]` `BGCAM_DEF`, `bgi`, `walkMesh`) | Active camera ID, `BGCAM_DEF` extrinsics + `proj` + `centerOffset` + scroll offset |
| **Field Actors & VFX** | `EventEngine.Instance._context.activeObj` (`cid == 4`, `model`, `pos[]`, `rotAngle`, `animFrame`, `frameN`, `obj.go.transform` bones), `fieldmap.fieldSps.Utility.SpsList` | Actor IDs, Model IDs, world `(x, y, z)`, rotation, `AnimationId` + normalized frame, bone poses, field SPS VFX IDs |
| **Battle State & Camera** | `FF9StateSystem.Battle.FF9Battle` (`btl_phase`, `GetUnit(i)`), `UnifiedBattleSequencer.runningActions`, `Battle Camera` `CustomView`/`CustomProj` (from `FF9SpecialEffectPlugin`) | Battle ID, phase, unit transforms/HP/MP/ATB/Trance/statuses, active spell/ability sequence IDs, battle camera matrices |
| **World Map** | `WMUIData` (`ActiveMapNo`, player/Chocobo/airship transforms) | World map coordinates, vehicle state, camera |
| **UI & Dialogue** | `UIManager.Instance`, `DialogManager` / `ETb`, `UIManager.Battle`, `FF9TextTool` | Active dialogue windows (speaker, text, choices, open/close state), menu/battle command cursor state |
| **Audio & Movies** | Memoria `SaXAudio` / `SoundLib` (runs natively), `MBG` / `MovieMaterial` | Active FMV name & playback timestamp (for 4K Unity video playback) |

---

## 5. Critical Non-Negotiable Risks & Mitigations (Phase 1 Guardrails)

1. **Animation Frame Counts Drive Gameplay (`GeoAnim`, `EventEngine.ProcessAnime`, `btl_mot`):**
   - Scripts and battle ATB poll `AnimationClip.length * clip.frameRate` to know when animations end. **Mitigation:** Our headless asset loader MUST parse `AnimationClip` (Unity ClassID `74`) duration & framerate from `p0data5.bin` (it does not need to skin meshes on the CPU, only report accurate clip lengths/keyframes and sample bone transforms where scripts query `boneNNN`).
2. **Unity 5.2 Lifecycle & Coroutine Ordering:**
   - Subtle deviations in `MonoScript` execution order (`UIPanel` vs `HonoluluBattleMain`), `Start()` vs `Invoke(..., 0)`, `Destroy()` flush timing, and `Coroutine` yield resume order cause real softlocks. **Mitigation:** Implement deterministic Unity 5.2 frame-phase ordering in `ffix-core` from Day 1 and cover it with headless `dotnet test` regressions.
3. **UI/Dialog Back-Pressure Into Core Simulation:**
   - `EBin.ProcessCode` blocks script threads (`WAIT_STATE_MESSAGE = 254`) until `!ETb.MesWinActive(winnum)`, and `btl_cmd.cs` queries `UIManager.Battle` for item reservation and Magic Sword pairing. **Mitigation:** Keep NGUI/`DialogManager`/`UIManager` running headlessly (data-only `Mesh`/`Font` metric stubs, zero rasterization), mirroring state to Unity 6's 4K UI and routing player confirm/cancel inputs back into `UIManager`.
4. **Steam Unity 5.2 Format-15 Asset Deserialization (No TypeTrees):**
   - Steam FFIX's serialized files (`mainData`, `resources.assets`, `p0data*.bin`) have `HasTypeTrees == 0`, so `MonoBehaviour` field layout is reconstructed by reflecting over `Assembly-CSharp` types with Unity's exact 4-byte alignment rules. **Mitigation:** Implement a focused, clean-room format-15 `UnityRaw` + serialized-file reader in `ffix-core` (see `docs/06-binary-formats-spec.md`).
5. **`.NET 3.5 -> .NET 8` Runtime Quirks:**
   - Must handle `Thread.Start(object)` on `ThreadStart`, relative `Assembly.LoadFile`, `0Harmony.dll` net35 IL differences, ISO-8859-1 `Memoria.ini` encoding, Field `70` (`walkMesh == null` guard), and using native `SaXAudio` rather than Memoria's 32-bit-handle SoLoud wrapper.

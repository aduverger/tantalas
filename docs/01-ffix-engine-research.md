# FFIX Engine Research & Open-Source Ecosystem

This document captures our reverse-engineering findings on *Final Fantasy IX* and inventories the open-source projects we can learn from or build upon.

---

## 1. How Final Fantasy IX Works Under the Hood

Rather than a unified modern 3D open-world engine, FFIX is **four specialized subsystems** coordinated by a global state machine:

### A. Global State (`FF9StateSystem`)
- Centralized coordinator holding party state, inventory, equipment, abilities, Gil, active game mode (`Field`, `Battle`, `World Map`, `Minigame/Menu/FMV`), and thousands of story/quest progression variables and bitflags.

### B. The Event Engine (`EventEngine` + `EBin`) — The Heart of FFIX
- A custom **bytecode virtual machine** inherited directly from the 2000 PlayStation (PS1) original.
- Every field map embeds compiled event binaries (`.eb` / `ebData`) organized into cooperative coroutine-like threads (one per NPC, interactive object, or map trigger).
- Controls NPC routing, cutscenes, dialogue windows, camera cuts, doors, treasure chests, ATEs, global/local variables (`VAR_GlobBool_*`, `EBin.SC_COUNTER_SVR`), and battle/world-map transitions.
- **Implication:** Keeping this VM running untouched guarantees 100% quest, script, and edge-case fidelity across the entire 4-disc game.

### C. Field Maps (2.5D Pre-Rendered Architecture)
- Roughly **500+ distinct camera/screen segments** across towns, castles, and dungeons.
- Each field consists of:
  1. **Layered 2D Pre-Rendered Artwork:** Hand-painted over 3D renders and sliced into depth/occlusion planes (foreground pillars/railings vs. midground/background).
  2. **Invisible 3D Walkmesh:** Low-poly triangulated navigation floor grouped into **walkpaths** with elevation/slope data. Every actor moves in walkmesh 3D coordinates `(x, y, z)`.
  3. **Hardcoded Camera Projection Matrix:** Projects 3D actors accurately onto the 2D painting's vanishing point and perspective.
  4. **Z-Priority / Depth Splitting:** Evaluates actor position relative to layer thresholds to draw characters behind or in front of foreground cutouts.
- **Crucial insight for our 2.5D++ pipeline:** Because every screen already ships with an **exact 3D walkmesh and camera projection matrix**, we have ground-truth 3D spatial anchors to calibrate AI depth maps and align 3D lighting/shadow catchers with 1:1 script accuracy.

### D. Battle Engine (`btl_*`) & World Map
- Unlike fields, **battles (~100+ arenas, ~156 enemy types)** and the **World Map** are **true real-time 3D**.
- Battle logic (`btl_cmd.cs`, `btl_abil.cs`, ATB gauges, damage formulas, status effects, enemy AI scripts) is cleanly separable from 3D arena/model rendering.

### E. The 2016 PC/Steam Port (Square Enix / Silicon Studio)
- Built on **Unity 5.2.3p2** (`FFIX_Data/Managed/Assembly-CSharp.dll`).
- Instead of rewriting the game as idiomatic Unity scenes, Silicon Studio ported the PS1 C subsystems directly into C# (`FF9StateSystem`, `EventEngine`, `EBin`, `FieldMap`, `btl_*`) while keeping the original PS1 data formats packed inside `StreamingAssets/` (`p0data*.bin`, `.unity3d` bundles).
- **Why we cannot upgrade the Steam Unity 5.2 binary in-place:** Without Square Enix's original Unity source project, dropping the 2016 compiled bundles (`data.unity3d`, legacy NGUI, Unity 5.2 D3D9 `vs_2_0` shaders, old Mono runtime) into Unity 6 breaks binary compatibility and Memoria's hooks completely. We must run Steam FFIX + Memoria in a **separate headless `.NET 8` simulation process** driving a **fresh Unity 6 HDRP project**.

---

## 2. Scale of Original FFIX Content

| Asset Category | Approximate Count | Original Format |
|---|---|---|
| Field screens / backgrounds | ~500+ unique camera segments | 2D layered tiles + 3D walkmesh + camera matrix |
| Battle arenas | ~100+ unique 3D arenas | Real-time 3D meshes |
| Playable characters | 8 main (multiple field/battle/chibi/Trance/costume variants) | Low-poly 3D skinned meshes |
| Supporting NPCs | Dozens of unique rigs | Low-poly 3D skinned meshes |
| Enemies / Bosses | ~156–157 distinct entries | Real-time 3D meshes + AI scripts |
| Battle effects / spells | ~1,421 effect functions (PS1 count) | Custom procedural/particle routines |
| FMV cutscenes | ~40+ minutes | Pre-rendered video |

*Reference benchmark:* ***Final Fantasy IX: Memoria Project*** (Unreal Engine 5, Lumen/Nanite) required **40–50 AAA industry artists ~2.5–3 years** to produce a single ~25-minute non-playable slice of Alexandria. Attempting manual 3D modeling of all ~500 rooms from scratch is infeasible without an automated pipeline.

---

## 3. Open-Source & Reverse-Engineered Ecosystem

| Repository / Project | Language | What It Provides | How We Use It |
|---|---|---|---|
| **[`Albeoris/Memoria`](https://github.com/Albeoris/Memoria)** | C# | Decompiled, heavily refactored open-source rewrite of Steam FFIX's `Assembly-CSharp.dll` (`EventEngine`, `EBin`, `FF9StateSystem`, `btl_*`, loose-file asset loading, 60+ fps hooks, mod support). | Primary reference & candidate source for our headless `.NET 8` C# simulation core (`ffix-core/`) and Steam data parsing. |
| **[`bhuiyah/ff9-recomp-android`](https://github.com/bhuiyah/ff9-recomp-android)** *(FF9Recomp)* | C# (.NET 8) + Native | Runs Steam FFIX's `.NET` assemblies + Memoria natively on `.NET 8 Mono` **with Unity 5.2 completely stripped out**, driving a custom native renderer, SoLoud audio, and FFmpeg video. Zero copyrighted data shipped. | **Blueprint for decoupling `Memoria` from Unity 5.2** and loading Steam FFIX archives cleanly on modern `.NET` *(GPL-3.0: architectural reference only, never copy code)*. |
| **[`maurizi/ff9-decomp`](https://github.com/maurizi/ff9-decomp)** | C | 100% matching C decompilation of PS1 FFIX (all 3,828 game functions + 1,421 battle effects). Already powers native 3DS/DS ports. | Clean ground-truth reference for PS1 math, camera projection, and battle effects; viable alternative pure-C backend (via DLL/P/Invoke) if Unity-shimming `Memoria` hits friction. |
| **[`Tirlititi/Hades-Workshop`](https://github.com/Tirlititi/Hades-Workshop)** | C++ | Definitive FFIX reverse-engineering editor for PS1 & PC (`p0data*.bin`). Decompiles/recompiles Event VM bytecode; parses walkmeshes, camera matrices, background layers, 3D models, animations, battle arenas, and text DBs. | Authoritative specification for binary file parsers in `asset-pipeline/` (walkmeshes, camera matrices, animations, text, archives). |
| **`arcanis/trivia.ff9`** | C# / Tools | Unpacks `FF9.IMG`, parses `.ff9db`, converts `.ff9bs` battle scenes and models to OBJ/TGA. | Useful secondary reference for PS1/PC asset extraction formats. |
| **Moguri Mod** | Assets + Memoria | AI-upscaled 4K backgrounds with hand-fixed occlusion layers, widescreen, and orchestrated music. | Optional high-resolution baseline input for `asset-pipeline/` (users with Steam FFIX + Moguri installed) and visual quality floor to beat. |
| **Echo-S 9** | Audio + Memoria | Community full voice-acting mod (early-game demo available). | Future audio/voice compatibility reference via Memoria's dialogue/event hooks. |

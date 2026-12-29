# Visual Direction & Hybrid 4-Stage Asset Pipeline

## 1. Why Moguri Mod Still Feels Old (And What We Fix)

Even at 4K resolution, Moguri Mod feels like a 2000 game because:
1. **Baked 2000 lighting ("Sticker on a Postcard"):** Flat RGB pixels with zero depth buffer, zero surface normals, and zero PBR roughness/metallic data. Characters float on top with blob shadows; lights and spells don't illuminate nearby walls or stairs.
2. **Static flat presentation:** No real-time volumetric fog, god rays, animated water/fire/cloth, drifting particles, or subtle camera parallax.
3. **Dated 3D models & shaders:** Low-poly PS1/2016 character meshes, flat Unity 5.2 shading, stiff 15/30fps animations, no cloth/hair physics or facial animation.
4. **PS1-era 3D Battle Arenas & World Map:** Low-poly geometry and 2000-era spell VFX.

Our visual target is **2026 stylized fairytale realism** (aligned with *Final Fantasy IX: Memoria Project*): rich global illumination, warm atmospheric depth, tactile stylized PBR surfaces (cobblestones, brick, timber, stained glass, brass, fabric), crisp real-time character shadows, and expressive 4K characters.

---

## 2. The Hybrid 4-Stage Asset Pipeline (Cloud LLMs + Local RTX 5090)

**Core principle:** Do **not** use cloud image generators for pixel-exact geometry, and do **not** expect local depth models to understand artistic intent. Split the pipeline cleanly:

| Stage | Output | Executed By | Why |
|---|---|---|---|
| **Stage 0: Extraction** | Raw background tiles/layers, 3D walkmesh (`.glb`), exact camera projection matrix (`camera.json`), original models & animations | Deterministic CLI (`asset-pipeline/extract/`) from Steam FFIX (+ optional Moguri 4K) | Exact ground truth from the original game. |
| **Stage 1: Semantic Art Direction** | `scene_manifest.json` (3D light positions/colors/radii, emissive tags, animated water/fire/flag masks, fog density, time-of-day, material hints) | **Cloud Multimodal LLM** (Gemini Neon/Carbon, Opus, or Astra) | Understands *what* is in the painting (e.g., "glowing steam lantern at archway", "wet cobblestone street at sunset"). Cheap across ~500 screens. |
| **Stage 2: 4K Albedo & De-lighting** | Clean 4K Albedo (`.png`/`.exr`) with harsh baked 2000 shadows removed | **Hybrid:** Moguri 4K base + optional **Cloud Image-Edit LLM** for blurry hero details (strictly pixel-locked via optical-flow warp check) + **Local RTX 5090 Intrinsic De-lighter** (`StableDelight` / `RGB↔X`) | Avoids double-shadowing when real-time HDRP lights are added, without burning cloud API budgets on 500× iterations. |
| **Stage 3: Physical 32-Bit G-Buffer & Proxy Mesh** | Walkmesh-calibrated **32-bit Metric Depth** (`.exr`), **Surface Normals** (`.exr`), **Roughness / Metallic / Emissive** maps, and **Invisible Shadow-Catcher 3D Mesh** (`.glb`) | **Local RTX 5090 Specialized Vision Models** (`Depth Pro` / `Depth Anything V2`, `Lotus` / `DSINE` / `Marigold`, `RGB↔X`) | Strictly pixel-aligned linear float outputs, $0 marginal cost, runs in seconds per room, and allows PyTorch least-squares calibration directly against FFIX's 3D walkmesh vertices. |
| **Stage 4: Live Visual QA** | Tuned `scene_manifest.json` & shader parameters | **Cloud Multimodal LLM** inspecting Unity 6 HDRP viewport screenshots (via Unity MCP) | Spots floating shadows, inverted normals, clipping edges, or harsh lighting humans catch immediately. |

---

## 3. How the 2.5D++ Real-Time Renderer Works in Unity 6 HDRP

For each field screen, Unity 6 HDRP loads the generated pack and constructs the scene programmatically:

1. **Exact Camera Alignment:** Configure Unity's `Camera` with the exact projection matrix / FOV / transform converted from FFIX's `camera.json`, with optional subtle micro-parallax (gentle drift tied to Zidane's screen position, bounded so background edges never expose holes).
2. **Depth-Buffer Occlusion:** A full-screen/aligned HDRP custom pass or spatial shader writes the **walkmesh-calibrated 32-bit Depth `.exr`** directly into the hardware depth buffer. 3D characters naturally walk behind pillars, fountains, and arches without manual 2D cutout masks.
3. **Real-Time Relighting & Specular Response:** The de-lit 4K Albedo, Normal, Roughness, Metallic, and Emissive maps participate in HDRP's lighting pipeline so dynamic point/spot lights (torches, lanterns, Vivi's spells, sunbeams) cast real highlights and bounce light across painted walls and floors.
4. **Dynamic Shadows via Proxy Geometry:** The generated **Shadow-Catcher 3D Proxy Mesh** (combining the exact walkmesh floor + extruded depth-map walls/obstacles) sits invisibly in the scene with a shadow-only material—so 4K characters cast crisp, bent real-time shadows onto stairs, cobblestones, and arches.
5. **Living Atmosphere Layer:** Driven by `scene_manifest.json`:
   - HDRP Volumetric Fog & directional god rays
   - 3D particle systems (drifting dust motes, embers, petals, chimney smoke)
   - Animated 3D water/fire overlays and glowing emissive bloom

---

## 4. Upgrading to Full 3D Dioramas (Hero Rooms), Battles & Characters

### A. Fixed-Camera 3D Dioramas (Hero Room Overrides)
- Export the room's **walkmesh + camera matrix + 4K reference** into Blender/Unity as a spatial scaffold.
- Build or generate (using modular architectural kits + RTX 5090 local Image-to-3D tools like Hunyuan3D/TRELLIS for props) **only what is visible inside the camera frustum** (like a movie set).
- Keeps 100% walkmesh/script compatibility and iconic framing while achieving full *Memoria Project* 3D lighting, DXR GI, and dynamic camera pans/dollies.

### B. 3D Battle Arenas & World Map
- Already real-time 3D! Extract original arena/world-map meshes as spatial templates, replace with high-res PBR terrain/foliage/skyboxes, HDRP volumetric lighting, and VFX Graph spell effects.

### C. 4K Characters & Animation Retargeting
- Map original FFIX `ModelId` and `AnimationId` tables to modern stylized 4K PBR character rigs with cloth/hair physics, eye-blink/facial blendshapes, and foot-grounding IK.
- Sync playback duration and keyframe events (footsteps, weapon hit frames) strictly to `ffix-core`'s simulation clock so cutscenes and battles never desync.

### D. FMV Cutscenes
- Remaster the ~40 minutes of original FMVs offline on the RTX 5090 using local AI video restoration/upscaling models, outputting crisp 4K video files played cleanly by Unity's video player when `ffix-core` triggers an FMV event.

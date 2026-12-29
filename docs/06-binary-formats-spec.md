# FFIX Steam PC Binary Formats & Projection Math Specification

Clean-room technical specification derived from our Phase 0 audit of `Memoria`, `Hades-Workshop`, and `ff9-recomp-android`. Used by `ffix-core/FfixCore.Formats` and `asset-pipeline/extract/`.

> **License Note:** Never copy code from `Hades-Workshop` or `ff9-recomp-android` (both GPL-3.0). Implement all parsers cleanly from this specification.

---

## 1. Steam PC Archive Map (`FINAL FANTASY IX`)

Steam FFIX is built on **Unity 5.2.3p2** (`x64/FF9_Data/` + `StreamingAssets/`):

| Archive Path | Contents |
|---|---|
| `StreamingAssets/p0data11.bin` – `p0data19.bin` | Field maps (`assets/resources/fieldmaps/<fbg_lower>/`): `<fbg>.bgs.bytes` (background + cameras), `<fbg>.bgi.bytes` (walkmesh), `atlas.png` (`Texture2D`, ClassID `28`), `spt.tcb.bytes`, `<id>.sps.bytes` (field VFX). |
| `StreamingAssets/p0data2.bin` | Battles (`*.raw17.bytes` cameras/sequences, `dbfile0000.raw16.bytes` enemy groups/stats, `battlemap_all/bbg_*` 3D arenas) and weapon 3D models (`battlemodel/6/<id>/`). |
| `StreamingAssets/p0data3.bin` | World map (`fx.ntp`, `disc.img`, `discmr.img`, world models/textures). |
| `StreamingAssets/p0data4.bin` | Character/NPC/enemy/prop 3D Unity hierarchies (`models/<cat>/<model_id>/`, where `1=accessory, 2=main, 3=enemy, 4=NPC, 5=sub`) + `geotexanim/`. |
| `StreamingAssets/p0data5.bin` | Skeletal animations (`AnimationClip`, ClassID `74`) under `animations/<model_id>/<anim_id>`. |
| `StreamingAssets/p0data61.bin` – `p0data63.bin` | Music & SFX audio (`sounds/...`). |
| `StreamingAssets/p0data7.bin` | Event Engine scripts (`eventbinary/{field,battle,world}/<lang>/<name>.eb.bytes`), animation preload lists (`eventanimation/<evt>.txt.bytes`), `mapconfigdata/`, `vibrationdata/`. |
| `x64/FF9_Data/mainData` | `ResourceManager` (ClassID `147`) mapping resource paths to archive IDs and indices. |
| `x64/FF9_Data/resources.assets` | Localized text (`embeddedasset/text/<lang>/{field,location,battle,ability,item,etc}/*.mes`), `mapLocalizeAreaTitle.txt`, `Localization.txt`, Tetra Master data, audio JSON manifests. |

### Unity 5.2 Archive Framing (`UnityRaw` Format 15)
- **`p0data*.bin` (`UnityRaw`):** Starts with 8-byte signature `"UnityRaw"`. Embedded serialized Unity Assets file begins at offset **`0x70`** (CAB identifier at `0x44..0x63`). (`mainData` and `*.assets` start at offset `0x00`.)
- **SerializedFile Header (big-endian first 5 `u32`s):** `metadataSize`, `fileSize`, `version` (`0x0F` = format 15), `dataOffset`, `endianness/reserved`; followed by 8-byte Unity version string (`5.2.3p2`), LE target platform (`u32`), `hasTypeTrees` (`u8`, `0` in base Steam FFIX), type table, and 4-byte-aligned object table (`count` × `0x1C` bytes: `i64 pathId`, `u32 byteStart`, `u32 byteSize`, `u32 typeId`, `u32 classId`, `u32 flags`).
- **Path lookup:** Inside `p0data*.bin`, ClassID `142` (`AssetBundle`) holds `m_Container` mapping lowercase asset path strings to `PPtr(fileId, pathId)`.
- **Payload headers:**
  - `TextAsset` (ClassID `49`): aligned name string (`u32 len + bytes + pad4`), then `u32 rawByteLength`, then raw file bytes (`.bgi`, `.bgs`, `.eb`, etc.).
  - `Texture2D` (ClassID `28`): aligned name string, then `0x3C`-byte header (`width`, `height`, `completeImageSize`, `textureFormat`, mip/filter/wrap fields, `imageDataSize`), then raw/DXT5 pixel buffer.

---

## 2. Walkmesh Format (`.bgi.bytes`)

All multi-byte fields are **little-endian**.

- **Header (`0x40` = 64 bytes):**
  - `+0x00`: `u32 magic` (`0xACDCDEAD`).
  - **Offset Base (`headerpos = 0x04`):** Every section offset in `.bgi` is relative to byte **`0x04`**.
  - `+0x04`: `i16 dataSize` (total bytes after magic).
  - `+0x06..+0x23`: 5 × `Vec3<i16>` (`orgPos`, `curPos`, `minPos`, `maxPos`, `charPos`).
  - `+0x24..+0x27`: `i16 activeFloor`, `i16 activeTri`.
  - `+0x28..+0x3F`: 6 pairs of `(u16 count, u16 offset)` for: `triangles`, `edges`, `animations`, `floors/walkpaths`, `normals`, `vertices`.
- **Triangles (`40` bytes each):**
  - `u16 triFlags` (`0x0001` Active, `0x0080` Visited, `0x1000` AltStep, `0x4000` PreventNPC, `0x8000` PreventPC)
  - `u16 triData`, `u16 floorIdx`, `i16 normalIdx` (`-1` if horizontal), `u16 thetaX`, `u16 thetaZ`
  - `i16 vertexIdx[3]`, `i16 edgeIdx[3]`, `i16 neighborIdx[3]` (`-1` = boundary)
  - `Vec3<i16> center`, `i32 planeD`
- **Floors / Walkpaths (`32` bytes each):**
  - `u16 flags`, `u16 id`, `Vec3<i16> orgPos`, `Vec3<i16> curPos`, `Vec3<i16> minPos`, `Vec3<i16> maxPos`, `u16 triCount`, `u16 triListOffset` (`triCount` × `u32` triangle indices).
- **Normals (`16` bytes each):** `i32 nx, ny, nz, oneOverY` in **Q16.16 fixed-point** (`/ 65536.0`).
- **Vertices (`6` bytes each):** `i16 x, y_vertical_down, z_depth` (padded by 2 bytes if count is odd).

### Walkmesh Coordinate Convention (Verified in `Memoria/WalkMesh.cs`)
- World position in PSX Y-down units: `P_psx = bgi.orgPos + floor.orgPos + vertex`.
- Conversion to **Unity Y-up world space** (`PSX.MESH_SCALE = 1.0`, character height ≈ `432` units, default collision radius `96` units):
  ```text
  P_unity = (P_psx.x, -P_psx.y, P_psx.z)
  ```
  *(Optional global scale factor, e.g. `1 / 256.0` or `1 / 240.0` meters/unit for Unity HDRP physics/lighting, must be applied uniformly to walkmesh, camera translation `t`, and actor positions.)*

---

## 3. Field Background & Camera Format (`.bgs.bytes`)

All offsets in `.bgs.bytes` are relative to byte **`0x00`**.

- **Header (`0x34` = 52 bytes):**
  - `u16 tilesSize`, `u16 depthShift`, `u16 animCount`, `u16 overlayCount`, `u16 lightCount`, `u16 cameraCount`
  - `u32 animOffset`, `u32 overlayOffset`, `u32 lightOffset`, `u32 cameraOffset`
  - 12 × `i16`: `defaultDepth, depth, defaultX, defaultY, curX, curY, minX, maxX, minY, maxY, screenX, screenY`
- **Camera Records (`BGCAM_DEF` / `FieldTilesCameraDataStruct`, `52` bytes each at `cameraOffset + i * 0x34`):**
  - `+0x00`: `u16 proj` (PSX focal distance `h`)
  - `+0x02`: `i16 r[9]` (3×3 rotation matrix in **Q4.12 fixed-point**: `R_psx[row, col] = r[row*3 + col] / 4096.0`)
  - `+0x14`: `i32 t[3]` (`t_x, t_y, t_z` — camera-space translation vector, **not** world camera position!)
  - `+0x20`: `i16 centerOffsetX, centerOffsetY`
  - `+0x24`: `i16 width, height` (background pixel bounds)
  - `+0x28`: `i16 vrpMinX, vrpMaxX, vrpMinY, vrpMaxY` (camera scroll bounds)
  - `+0x30`: `i32 depthOffset`
- **Tile Overlays & Depth Sorting:**
  - Each overlay (`56` bytes) contains flags (`isScreenStatic`, `isLooping`, `hasParallax`, `depth`, `defaultDepth`), `cameraId`, `tileCount`, `tilePosOffset`, `tileDataOffset`.
  - Effective tile depth = `overlay.depth + tile.depth` (rendered back-to-front from largest to smallest).
  - Steam `atlas.png` packs sequential tiles (`steam_id = 0, 1, ...`) on a `36 × 36` px grid (`32 × 32` px tile + `2` px border padding; PSX base tile = `16 × 16`).

### Exact PSX → Unity 6 HDRP True-3D Perspective Camera Math

Native PSX field viewport is **`320 × 224`** (`HalfW = 160`, `HalfH = 112`).

Given a Unity Y-up walkmesh point `P_unity = (x, y, z)`:
1. **PSX Camera-Space Projection (ground truth from `Memoria/PSX.cs`):**
   ```text
   P_psx   = (P_unity.x, -P_unity.y, P_unity.z)
   C_psx   = R_psx * P_psx + t_psx
   screenX =  C_psx.x * (proj / C_psx.z) + offsetX
   screenY = -C_psx.y * (proj / C_psx.z) + offsetY
   ```
   where `offsetX = centerOffsetX + width/2 - 160` and `offsetY = -centerOffsetY - height/2 + 112` (plus dynamic scroll `charOffset`).
2. **Reconstructing an Equivalent True Unity 6 Perspective Camera:**
   - World-to-Unity-Camera view matrix (`+X` right, `+Y` up, **`-Z` forward**):
     - Conjugate `R_psx` and `t_psx` from PSX Y-down (`+Z` forward) to Unity Y-up (`-Z` forward) via `S_in = diag(1, -1, 1)` and `S_out = diag(1, -1, -1)`:
       ```text
       R_view = S_out * R_psx * S_in
       t_view = S_out * t_psx
       ```
     - Camera world position in Unity Y-up space: `CamPos = -R_view^T * t_view`.
     - Camera world rotation matrix: `R_cam_world = R_view^T`.
   - **Vertical Field of View:**
     ```text
     fovY_rad = 2 * atan((224 / 2) / proj) = 2 * atan(112.0 / proj)
     ```
   - **Off-Center Frustum Shift (Principal Point / Scroll):** Apply an oblique/off-center projection matrix (`Camera.projectionMatrix` or `Camera.lensShift`) corresponding to `(offsetX, offsetY)` + active scroll `(charOffsetX, charOffsetY)` so every walkmesh vertex projects to the **exact same pixel** on the 4K background quad (`<= 0.5 px` reprojection error verified by unit test!).

---

## 4. Event Scripts (`.eb.bytes`) & Animations

- **Event Binary (`.eb.bytes`):**
  - `0x80`-byte header (`u16 magic`, `u8 version`, `u8 entryCount`, interleaved metadata, 84-byte name).
  - Entry table at `0x80` (`entryCount × 8` bytes: `offset`, `size`, `localAlloc`, `flag`).
  - Each entry holds `u8 type`, `u8 funcCount`, function jump table (`u16 funcType, u16 funcOffset`), and bytecode opcodes (`0xFF` extends opcode by `+0x100`).
- **Animation Clips (`p0data5.bin`, Unity ClassID `74`):**
  - Stores bone-path keyed Hermite curves (`localw` quaternion, `localt` position, `locals` scale) and `float frameRate` (typically `30.0`).
  - `EventEngine` advances `animFrame` in 1/16th-frame fixed point (`aspeed = 16` = 1 frame per 30 Hz sim tick); `frameN = round(clip.length * clip.frameRate) + 1`.

---

## 5. Verified Target Slice Field IDs

All Disc 1 Prima Vista and Alexandria Town fields live in **`StreamingAssets/p0data11.bin`** (`p0data7.bin` for `.eb` scripts).

### Slice Option A: Prima Vista Opening *(Recommended First Greybox & Battle Test — Text Block `2`)*
| Field ID | Event Script (`EVT_*`) | FieldMap (`FBG_*`) | Description |
|---|---|---|---|
| `70` | `EVT_ALEX1_TS_OPENING` | *(script-only)* | NewGame bootstrap / opening FMV -> transitions to `50` |
| `50` | `EVT_ALEX1_TS_CARGO_0` | `FBG_N00_TSHP_MAP002_TH_CGR_1` | Prima Vista Cargo Room (opening candle / Masked Man boss fight!) |
| `51` | `EVT_ALEX1_TS_CARGO_3` | `FBG_N00_TSHP_MAP001_TH_CGR_0` | Prima Vista Cargo Room (alternate lit/dark state) |
| `52` | `EVT_ALEX1_TS_MEET_0` | `FBG_N00_TSHP_MAP005_TH_MET_0` | Prima Vista Meeting Room |

### Slice Option B: Alexandria Disc 1 *(Memoria Project Visual Benchmark — Text Block `33`)*
| Field ID | Event Script (`EVT_*`) | FieldMap (`FBG_*`) | Description |
|---|---|---|---|
| `100` | `EVT_ALEX1_AT_STREET_A` | `FBG_N01_ALXT_MAP016_AT_MSA_0` | Alexandria Main Street (Vivi's first playable screen) |
| `103` | `EVT_ALEX1_AT_CENTER` | `FBG_N01_ALXT_MAP019N_AT_CNT_N` | **Alexandria Main Square** |
| `104` | `EVT_ALEX1_AT_TICKET` | `FBG_N01_ALXT_MAP020_AT_CNT_1` | Alexandria Ticket Booth (adjacent square angle) |
| `106` | `EVT_ALEX1_AT_TSS` | `FBG_N01_ALXT_MAP022_AT_TSS_0` | Alexandria By the Steeple |
| `107` | `EVT_ALEX1_AT_GATE` | `FBG_N01_ALXT_MAP025_AT_GAT_0` | Alexandria Castle Gate |

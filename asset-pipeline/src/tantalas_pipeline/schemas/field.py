from __future__ import annotations

from pydantic import BaseModel, Field


class Vec2i(BaseModel):
    x: int
    y: int


class Vec3i(BaseModel):
    x: int
    y: int
    z: int


class Vec3f(BaseModel):
    x: float
    y: float
    z: float


class WalkmeshTriangle(BaseModel):
    index: int
    flags: int
    data: int
    walkpath_index: int
    normal_index: int
    theta_x: int
    theta_z: int
    vertex_indices: tuple[int, int, int]
    edge_indices: tuple[int, int, int]
    neighbor_indices: tuple[int, int, int]
    center_psx: Vec3i
    plane_d: int

    @property
    def is_active(self) -> bool:
        return bool(self.flags & 0x0001)

    @property
    def prevents_pc(self) -> bool:
        return bool(self.flags & 0x8000)

    @property
    def prevents_npc(self) -> bool:
        return bool(self.flags & 0x4000)


class WalkpathData(BaseModel):
    index: int
    flags: int
    walkpath_id: int
    org_pos: Vec3i
    cur_pos: Vec3i
    min_pos: Vec3i
    max_pos: Vec3i
    triangle_indices: list[int] = Field(default_factory=list)


class WalkmeshData(BaseModel):
    """Parsed `.bgi.bytes` walkmesh with PSX raw data and Unity Y-up world vertices."""

    org_pos: Vec3i
    cur_pos: Vec3i
    min_pos: Vec3i
    max_pos: Vec3i
    char_pos: Vec3i
    active_walkpath: int
    active_triangle: int
    vertices_psx: list[Vec3i]
    normals_q16: list[tuple[float, float, float, float]]
    walkpaths: list[WalkpathData]
    triangles: list[WalkmeshTriangle]


class CameraProjectionDef(BaseModel):
    """Parsed `BGCAM_DEF` / `FieldTilesCameraDataStruct` record from `.bgs.bytes`."""

    camera_id: int
    proj: int = Field(gt=0, description="PSX focal distance (h)")
    rotation_q12: list[list[int]] = Field(
        min_length=3,
        max_length=3,
        description="3x3 rotation matrix in Q4.12 signed fixed-point (/ 4096)",
    )
    translation_psx: Vec3i = Field(description="Camera-space translation (t_x, t_y, t_z)")
    center_offset: Vec2i
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    vrp_min_x: int
    vrp_max_x: int
    vrp_min_y: int
    vrp_max_y: int
    depth_offset: int


class BackgroundOverlayDef(BaseModel):
    index: int
    flags: int
    depth: int
    default_depth: int
    width: int
    height: int
    camera_id: int
    tile_count: int


class BackgroundHeader(BaseModel):
    tiles_size: int
    depth_shift: int
    anim_count: int
    overlay_count: int
    light_count: int
    camera_count: int
    overlays: list[BackgroundOverlayDef] = Field(default_factory=list)
    cameras: list[CameraProjectionDef] = Field(default_factory=list)


class UnityCameraParams(BaseModel):
    """Exact Unity 6 HDRP perspective camera reconstructed from `CameraProjectionDef`."""

    camera_id: int
    unit_scale: float = Field(gt=0.0)
    viewport_width: float = Field(gt=0.0)
    viewport_height: float = Field(gt=0.0)
    position_world: Vec3f
    rotation_matrix_world: list[list[float]] = Field(
        min_length=3,
        max_length=3,
        description="Proper 3x3 rotation matrix (det=+1) from Unity camera local to world",
    )
    world_to_camera_matrix: list[list[float]] = Field(min_length=4, max_length=4)
    projection_matrix: list[list[float]] = Field(min_length=4, max_length=4)
    vertical_fov_deg: float = Field(gt=0.0, lt=180.0)
    lens_shift_x: float
    lens_shift_y: float
    near_clip: float = Field(gt=0.0)
    far_clip: float = Field(gt=0.0)


class FieldMetadata(BaseModel):
    """Canonical extracted field description consumed by Stage 1-4 and Unity 6."""

    field_id: int = Field(ge=0)
    event_name: str = Field(min_length=1)
    fbg_name: str = Field(min_length=1)
    archive_name: str = Field(min_length=1)
    unit_scale: float = Field(default=1.0 / 256.0, gt=0.0)
    walkmesh: WalkmeshData
    background: BackgroundHeader
    unity_cameras: list[UnityCameraParams] = Field(default_factory=list)

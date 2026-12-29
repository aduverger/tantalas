from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from tantalas_pipeline.schemas.field import Vec3f


class LightDef(BaseModel):
    """Real-time HDRP light authored by Stage 1 (Cloud Multimodal LLM) or visual QA."""

    id: str = Field(min_length=1)
    kind: Literal["point", "spot", "directional", "area"]
    position_world: Vec3f
    direction_world: Vec3f | None = None
    color_rgb: tuple[float, float, float] = Field(
        description="Linear RGB tint in [0, 1]",
    )
    temperature_kelvin: float = Field(default=5500.0, ge=1500.0, le=20000.0)
    intensity: float = Field(ge=0.0)
    range_meters: float = Field(default=8.0, gt=0.0)
    spot_angle_deg: float | None = Field(default=None, gt=0.0, lt=179.0)
    cast_shadows: bool = True
    flicker_hz: float = Field(default=0.0, ge=0.0)
    flicker_amplitude: float = Field(default=0.0, ge=0.0, le=1.0)
    rationale: str = ""


class EmissiveRegionDef(BaseModel):
    """Screen-space or masked region that glows with HDRP bloom (lanterns, stained glass)."""

    id: str = Field(min_length=1)
    uv_rect: tuple[float, float, float, float] = Field(
        description="Normalized (u_min, v_min, u_max, v_max) in [0, 1]",
    )
    color_rgb: tuple[float, float, float]
    emission_ev: float = Field(default=2.0, ge=0.0)
    description: str = ""


class AnimatedSurfaceDef(BaseModel):
    """Region driven by a real-time shader or 3D overlay (water, fire, banners, clouds)."""

    id: str = Field(min_length=1)
    effect_type: Literal["water", "fire", "banner_cloth", "foliage", "steam", "dust_motes"]
    uv_rect: tuple[float, float, float, float]
    world_anchor: Vec3f | None = None
    intensity: float = Field(default=1.0, ge=0.0, le=5.0)
    description: str = ""


class MaterialZoneDef(BaseModel):
    """Semantic material hint guiding Stage 2-3 PBR roughness/metallic synthesis."""

    label: str = Field(min_length=1)
    material_class: Literal[
        "cobblestone",
        "stone_wall",
        "wood_timber",
        "painted_plaster",
        "metal_brass",
        "metal_iron",
        "fabric",
        "water",
        "foliage",
        "stained_glass",
        "dirt_grass",
    ]
    uv_rect: tuple[float, float, float, float]
    roughness_bias: float = Field(default=0.0, ge=-0.5, le=0.5)
    metallic_bias: float = Field(default=0.0, ge=-0.5, le=0.5)


class AtmosphereConfig(BaseModel):
    time_of_day: Literal["dawn", "day", "sunset", "dusk", "night", "interior_warm", "interior_dark"]
    ambient_color_rgb: tuple[float, float, float] = (0.35, 0.38, 0.45)
    ambient_intensity: float = Field(default=0.6, ge=0.0)
    fog_enabled: bool = True
    fog_color_rgb: tuple[float, float, float] = (0.65, 0.72, 0.85)
    fog_density: float = Field(default=0.015, ge=0.0, le=1.0)
    volumetric_god_rays: bool = False
    exposure_ev: float = Field(default=0.0, ge=-6.0, le=6.0)
    color_grading_preset: str = "fairytale_warm"


class SceneManifest(BaseModel):
    """Canonical Stage 1/4 manifest controlling HDRP 2.5D++ lighting, FX, and camera feel."""

    schema_version: Literal["1.0"] = "1.0"
    field_id: int = Field(ge=0)
    fbg_name: str = Field(min_length=1)
    camera_id: int = Field(default=0, ge=0)
    render_mode: Literal["2.5dpp", "3d_diorama"] = "2.5dpp"
    parallax_strength: float = Field(default=0.02, ge=0.0, le=0.15)
    atmosphere: AtmosphereConfig
    lights: list[LightDef] = Field(default_factory=list)
    emissive_regions: list[EmissiveRegionDef] = Field(default_factory=list)
    animated_surfaces: list[AnimatedSurfaceDef] = Field(default_factory=list)
    material_zones: list[MaterialZoneDef] = Field(default_factory=list)
    art_direction_notes: str = ""

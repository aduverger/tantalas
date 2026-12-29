from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from tantalas_pipeline.schemas import (
    AnimatedSurfaceDef,
    AtmosphereConfig,
    EmissiveRegionDef,
    FieldMetadata,
    LightDef,
    MaterialZoneDef,
    SceneManifest,
    Vec3f,
)


def test_scene_manifest_roundtrip_and_json_schema() -> None:
    manifest = SceneManifest(
        field_id=103,
        fbg_name="FBG_N01_ALXT_MAP019N_AT_CNT_N",
        camera_id=0,
        render_mode="2.5dpp",
        parallax_strength=0.025,
        atmosphere=AtmosphereConfig(
            time_of_day="day",
            fog_density=0.012,
            volumetric_god_rays=True,
        ),
        lights=[
            LightDef(
                id="ticket_booth_lantern",
                kind="point",
                position_world=Vec3f(x=1.2, y=2.4, z=-3.5),
                color_rgb=(1.0, 0.78, 0.45),
                temperature_kelvin=2700.0,
                intensity=180.0,
                range_meters=6.5,
                flicker_hz=3.5,
                flicker_amplitude=0.08,
                rationale="Warm hanging lantern beside Alexandria ticket booth",
            )
        ],
        emissive_regions=[
            EmissiveRegionDef(
                id="lantern_glass",
                uv_rect=(0.42, 0.31, 0.46, 0.37),
                color_rgb=(1.0, 0.8, 0.4),
                emission_ev=3.5,
            )
        ],
        animated_surfaces=[
            AnimatedSurfaceDef(
                id="plaza_banner",
                effect_type="banner_cloth",
                uv_rect=(0.1, 0.1, 0.25, 0.4),
            )
        ],
        material_zones=[
            MaterialZoneDef(
                label="square_cobblestones",
                material_class="cobblestone",
                uv_rect=(0.0, 0.55, 1.0, 1.0),
                roughness_bias=-0.1,
            )
        ],
        art_direction_notes="Crisp fairytale daylight with warm stone bounce.",
    )

    payload = manifest.model_dump_json()
    restored = SceneManifest.model_validate_json(payload)
    assert restored == manifest

    schema = SceneManifest.model_json_schema()
    assert schema["title"] == "SceneManifest"
    assert "atmosphere" in schema["properties"]
    assert "lights" in schema["properties"]

    field_schema = json.dumps(FieldMetadata.model_json_schema())
    assert "walkmesh" in field_schema
    assert "unity_cameras" in field_schema


def test_scene_manifest_rejects_invalid_ranges() -> None:
    with pytest.raises(ValidationError):
        SceneManifest(
            field_id=-1,
            fbg_name="FBG_TEST",
            atmosphere=AtmosphereConfig(time_of_day="day"),
        )

    with pytest.raises(ValidationError):
        LightDef(
            id="bad_light",
            kind="point",
            position_world=Vec3f(x=0.0, y=0.0, z=0.0),
            color_rgb=(1.0, 1.0, 1.0),
            intensity=-5.0,
        )

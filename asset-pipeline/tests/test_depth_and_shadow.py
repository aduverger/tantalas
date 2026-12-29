from __future__ import annotations

import numpy as np
import pytest

from tantalas_pipeline.math import (
    DEFAULT_HDRP_UNIT_SCALE,
    build_depth_proxy_mesh,
    calibrate_depth_map,
    export_obj,
    merge_meshes,
    project_unity_camera,
    reconstruct_unity_camera,
    sample_walkmesh_depth_anchors,
)
from tantalas_pipeline.schemas import CameraProjectionDef, Vec2i, Vec3i


def _front_camera() -> CameraProjectionDef:
    # Pitch down slightly (~20 deg) looking at a floor at y=0.
    cos_p, sin_p = np.cos(np.radians(20.0)), np.sin(np.radians(20.0))
    rot_q12 = [
        [4096, 0, 0],
        [0, int(round(cos_p * 4096)), int(round(-sin_p * 4096))],
        [0, int(round(sin_p * 4096)), int(round(cos_p * 4096))],
    ]
    return CameraProjectionDef(
        camera_id=0,
        proj=256,
        rotation_q12=rot_q12,
        translation_psx=Vec3i(x=0, y=420, z=1800),
        center_offset=Vec2i(x=0, y=0),
        width=320,
        height=224,
        vrp_min_x=-160,
        vrp_max_x=160,
        vrp_min_y=-112,
        vrp_max_y=112,
        depth_offset=0,
    )


def _floor_walkmesh(unit_scale: float) -> tuple[np.ndarray, np.ndarray]:
    verts = (
        np.array(
            [
                [-600.0, 0.0, -500.0],
                [600.0, 0.0, -500.0],
                [600.0, 0.0, 600.0],
                [-600.0, 0.0, 600.0],
            ],
            dtype=np.float64,
        )
        * unit_scale
    )
    tris = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int32)
    return verts, tris


def _true_floor_depth_map(unity_cam, width: int, height: int) -> np.ndarray:
    """Analytical camera-forward Z of the y=0 plane + a foreground pillar at Z=2.5m."""
    proj = np.asarray(unity_cam.projection_matrix, dtype=np.float64)
    c2w = np.linalg.inv(np.asarray(unity_cam.world_to_camera_matrix, dtype=np.float64))
    cam_pos = c2w[:3, 3]

    xs = np.arange(width, dtype=np.float64)
    ys = np.arange(height, dtype=np.float64)
    gx, gy = np.meshgrid(xs, ys)
    ndc_x = (gx / (width - 1)) * 2.0 - 1.0
    ndc_y = 1.0 - (gy / (height - 1)) * 2.0

    # Ray directions in camera space for unit Z=1
    ray_cam = np.stack(
        (
            (ndc_x + proj[0, 2]) / proj[0, 0],
            (ndc_y + proj[1, 2]) / proj[1, 1],
            -np.ones_like(ndc_x),
        ),
        axis=-1,
    )
    ray_world = ray_cam @ c2w[:3, :3].T

    # Intersect with plane y = 0: cam_pos.y + t * ray_world.y = 0 => t = -cam_pos.y / ray_world.y
    with np.errstate(divide="ignore", invalid="ignore"):
        t = -cam_pos[1] / ray_world[..., 1]
    depth = np.where((t > 0.5) & (t < 30.0), t, 25.0)
    return depth.astype(np.float64)


@pytest.mark.parametrize("mode", ["inverse_depth", "linear_depth"])
def test_walkmesh_depth_calibration_resists_occluded_pillar_outliers(mode: str) -> None:
    unit_scale = DEFAULT_HDRP_UNIT_SCALE
    unity_cam = reconstruct_unity_camera(_front_camera(), unit_scale=unit_scale)
    verts, tris = _floor_walkmesh(unit_scale)
    w, h = 320, 224

    anchor_uv, anchor_z = sample_walkmesh_depth_anchors(
        verts, tris, unity_cam, w, h, grid_subdivisions=12
    )
    assert len(anchor_z) > 40

    true_z = _true_floor_depth_map(unity_cam, w, h)
    # Simulate a monocular AI depth model (unknown scale & shift) + foreground pillar
    # occluding the middle-left region of the walkmesh!
    true_z_with_pillar = true_z.copy()
    true_z_with_pillar[60:190, 50:84] = 2.2  # Foreground pillar closer than floor!

    if mode == "inverse_depth":
        raw_ai_depth = 12.5 * (1.0 / true_z_with_pillar) + 0.37
    else:
        raw_ai_depth = 0.4 * true_z_with_pillar + 1.5

    calibrated, metrics = calibrate_depth_map(raw_ai_depth, anchor_uv, anchor_z, mode=mode)

    assert metrics.inlier_count < metrics.anchor_count
    assert metrics.median_abs_error < 0.01
    # Unoccluded floor pixels should match true_z accurately (within 2cm across a 20m room).
    floor_mask = (true_z < 20.0) & (true_z_with_pillar == true_z)
    floor_err = np.median(np.abs(calibrated[floor_mask] - true_z[floor_mask]))
    assert floor_err < 0.02
    # And the foreground pillar retains its true closer depth (~2.2m)!
    assert np.median(calibrated[80:160, 60:76]) == pytest.approx(2.2, abs=0.05)


def test_depth_proxy_mesh_roundtrip_discontinuity_breaking_and_obj_export() -> None:
    unity_cam = reconstruct_unity_camera(_front_camera(), unit_scale=DEFAULT_HDRP_UNIT_SCALE)
    w, h = 80, 56
    depth = _true_floor_depth_map(unity_cam, w, h)
    # Place a sharp foreground pillar discontinuity in the center.
    depth[16:40, 32:48] = 2.0

    proxy_v, proxy_t = build_depth_proxy_mesh(depth, unity_cam, stride=4, max_depth_jump_ratio=0.15)
    assert len(proxy_v) > 0
    assert len(proxy_t) > 0

    # Every proxy vertex must project back to its exact pixel depth without drift.
    _xy, z_reproj, _ndc = project_unity_camera(proxy_v, unity_cam)
    sampled_grid_z = depth[0:h:4, 0:w:4].reshape(-1)
    assert np.allclose(z_reproj, sampled_grid_z, atol=1e-4)

    # No triangle should bridge the pillar (2.0m) directly to distant floor (>3.0m),
    # and every triangle must wind clockwise (front-facing toward the camera in Unity).
    cam_pos = np.array(
        [unity_cam.position_world.x, unity_cam.position_world.y, unity_cam.position_world.z]
    )
    for i0, i1, i2 in proxy_t:
        zs = [sampled_grid_z[i0], sampled_grid_z[i1], sampled_grid_z[i2]]
        assert (max(zs) - min(zs)) / min(zs) <= 0.15001
        p0, p1, p2 = proxy_v[i0], proxy_v[i1], proxy_v[i2]
        assert float(np.dot(np.cross(p1 - p0, p2 - p0), cam_pos - p0)) > 0.0

    floor_v, floor_t = _floor_walkmesh(DEFAULT_HDRP_UNIT_SCALE)
    merged_v, merged_t = merge_meshes([(floor_v, floor_t), (proxy_v, proxy_t)])
    assert len(merged_v) == len(floor_v) + len(proxy_v)
    assert len(merged_t) == len(floor_t) + len(proxy_t)

    obj_text = export_obj(merged_v, merged_t, object_name="alexandria_proxy")
    assert obj_text.startswith("o alexandria_proxy\n")
    assert obj_text.count("\nv ") == len(merged_v)
    assert obj_text.count("\nf ") == len(merged_t)


def test_sample_walkmesh_anchors_culls_behind_tilted_camera_without_error() -> None:
    cy, sy = np.cos(np.radians(60.0)), np.sin(np.radians(60.0))
    cp, sp = np.cos(np.radians(-25.0)), np.sin(np.radians(-25.0))
    cr, sr = np.cos(np.radians(20.0)), np.sin(np.radians(20.0))
    rot = (
        np.array([[cr, -sr, 0.0], [sr, cr, 0.0], [0.0, 0.0, 1.0]])
        @ np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
        @ np.array([[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]])
    )
    tilted_cam = CameraProjectionDef(
        camera_id=0,
        proj=256,
        rotation_q12=np.rint(rot * 4096.0).astype(int).tolist(),
        translation_psx=Vec3i(x=0, y=100, z=400),
        center_offset=Vec2i(x=0, y=0),
        width=320,
        height=224,
        vrp_min_x=-160,
        vrp_max_x=160,
        vrp_min_y=-112,
        vrp_max_y=112,
        depth_offset=0,
    )
    unity_cam = reconstruct_unity_camera(tilted_cam, unit_scale=DEFAULT_HDRP_UNIT_SCALE)
    # Large floor straddling both in front of and behind the tilted camera plane.
    verts = np.array(
        [[-8.0, 0.0, -8.0], [8.0, 0.0, -8.0], [8.0, 0.0, 8.0], [-8.0, 0.0, 8.0]],
        dtype=np.float64,
    )
    tris = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int32)

    uv, depths = sample_walkmesh_depth_anchors(
        verts, tris, unity_cam, 320, 224, grid_subdivisions=10
    )
    assert len(uv) > 0
    assert np.all(depths > unity_cam.near_clip)


def test_calibrate_depth_map_rejects_too_few_anchors() -> None:
    with pytest.raises(ValueError, match="at least 3"):
        calibrate_depth_map(
            np.ones((10, 10), dtype=np.float32),
            np.array([[1, 1], [2, 2]]),
            np.array([3.0, 4.0]),
        )

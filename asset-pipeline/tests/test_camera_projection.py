from __future__ import annotations

import math

import numpy as np
import pytest

from tantalas_pipeline.math import (
    DEFAULT_HDRP_UNIT_SCALE,
    project_psx_gte_rtpt,
    project_unity_camera,
    reconstruct_unity_camera,
)
from tantalas_pipeline.schemas import CameraProjectionDef, Vec2i, Vec3i


def _rotation_matrix_zyx(yaw_deg: float, pitch_deg: float, roll_deg: float) -> np.ndarray:
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    cp, sp = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    cr, sr = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))

    rz = np.array([[cr, -sr, 0.0], [sr, cr, 0.0], [0.0, 0.0, 1.0]])
    ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
    rx = np.array([[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]])
    return rz @ ry @ rx


def _sample_camera(
    *,
    proj: int = 310,
    yaw_deg: float = 22.0,
    pitch_deg: float = -18.0,
    roll_deg: float = 5.0,
    center_x: int = 18,
    center_y: int = -14,
    width: int = 448,
    height: int = 320,
) -> CameraProjectionDef:
    rot = _rotation_matrix_zyx(yaw_deg, pitch_deg, roll_deg)
    rot_q12 = np.rint(rot * 4096.0).astype(int).tolist()
    return CameraProjectionDef(
        camera_id=0,
        proj=proj,
        rotation_q12=rot_q12,
        translation_psx=Vec3i(x=120, y=-85, z=2400),
        center_offset=Vec2i(x=center_x, y=center_y),
        width=width,
        height=height,
        vrp_min_x=-224,
        vrp_max_x=224,
        vrp_min_y=-160,
        vrp_max_y=160,
        depth_offset=0,
    )


@pytest.mark.parametrize(
    ("unit_scale", "viewport_w", "scroll_x", "scroll_y"),
    [
        (1.0, 320.0, 0.0, 0.0),
        (DEFAULT_HDRP_UNIT_SCALE, 320.0, 0.0, 0.0),
        (DEFAULT_HDRP_UNIT_SCALE, 320.0, -35.5, 22.25),
        (DEFAULT_HDRP_UNIT_SCALE, 398.0, 14.0, -9.0),  # 16:9 widescreen width
    ],
)
def test_unity_camera_matches_psx_gte_rtpt_subpixel(
    unit_scale: float,
    viewport_w: float,
    scroll_x: float,
    scroll_y: float,
) -> None:
    cam = _sample_camera()
    unity_cam = reconstruct_unity_camera(
        cam,
        unit_scale=unit_scale,
        viewport_width=viewport_w,
        viewport_height=224.0,
        scroll_x=scroll_x,
        scroll_y=scroll_y,
        near_clip=0.1,
        far_clip=20000.0,
    )

    # World camera rotation must be a proper rotation (det == +1), no negative-scale reflection.
    rot_world = np.asarray(unity_cam.rotation_matrix_world, dtype=np.float64)
    assert np.linalg.det(rot_world) == pytest.approx(1.0, abs=1e-3)

    # Walkmesh points in Unity Y-up space scaled by `unit_scale`.
    rng = np.random.default_rng(12345)
    pts_psx_scale = rng.uniform(
        low=[-600.0, -150.0, -600.0], high=[600.0, 250.0, 600.0], size=(64, 3)
    )
    pts_unity = pts_psx_scale * unit_scale

    psx_xy, psx_z = project_psx_gte_rtpt(
        pts_unity,
        cam,
        unit_scale=unit_scale,
        scroll_x=scroll_x,
        scroll_y=scroll_y,
    )
    unity_xy, unity_z, _ndc = project_unity_camera(pts_unity, unity_cam)

    max_pixel_error = float(np.max(np.abs(unity_xy - psx_xy)))
    assert max_pixel_error < 1e-6
    # Rigid Euclidean depth matches Q12-quantized PSX Z up to row-2 Q12 norm (~1/4096).
    assert np.allclose(unity_z, psx_z, rtol=1e-3)


def test_camera_reprojection_is_scale_invariant() -> None:
    cam = _sample_camera(proj=280, center_x=-10, center_y=6)
    cam_raw = reconstruct_unity_camera(cam, unit_scale=1.0, near_clip=1.0, far_clip=50000.0)
    cam_m = reconstruct_unity_camera(
        cam, unit_scale=DEFAULT_HDRP_UNIT_SCALE, near_clip=0.05, far_clip=500.0
    )

    assert cam_raw.vertical_fov_deg == pytest.approx(cam_m.vertical_fov_deg)
    assert cam_raw.lens_shift_x == pytest.approx(cam_m.lens_shift_x)
    assert cam_raw.lens_shift_y == pytest.approx(cam_m.lens_shift_y)

    pt_raw = np.array([[150.0, 40.0, -220.0]])
    pt_m = pt_raw * DEFAULT_HDRP_UNIT_SCALE

    xy_raw, z_raw, ndc_raw = project_unity_camera(pt_raw, cam_raw)
    xy_m, z_m, ndc_m = project_unity_camera(pt_m, cam_m)

    assert np.allclose(xy_raw, xy_m, atol=1e-9)
    assert np.allclose(ndc_raw, ndc_m, atol=1e-9)
    assert z_m[0] == pytest.approx(z_raw[0] * DEFAULT_HDRP_UNIT_SCALE, rel=1e-9)


def test_ntsc_aspect_scaled_psx_camera_preserves_rigid_transform_and_projection() -> None:
    """Real FFIX `.bgs.bytes` cameras bake NTSC 224/240 aspect scaling into row 1 of R_psx."""
    rot = _rotation_matrix_zyx(yaw_deg=31.0, pitch_deg=-24.0, roll_deg=7.0)
    rot_aspect = np.diag([1.0, 224.0 / 240.0, 1.0]) @ rot
    cam = CameraProjectionDef(
        camera_id=0,
        proj=412,
        rotation_q12=np.rint(rot_aspect * 4096.0).astype(int).tolist(),
        translation_psx=Vec3i(x=-340, y=195, z=3200),
        center_offset=Vec2i(x=14, y=-11),
        width=480,
        height=320,
        vrp_min_x=-240,
        vrp_max_x=240,
        vrp_min_y=-160,
        vrp_max_y=160,
        depth_offset=0,
    )

    unity_cam = reconstruct_unity_camera(cam, unit_scale=DEFAULT_HDRP_UNIT_SCALE)
    rot_world = np.asarray(unity_cam.rotation_matrix_world, dtype=np.float64)
    w2c = np.asarray(unity_cam.world_to_camera_matrix, dtype=np.float64)

    # Rigid orthonormal Unity Transform (det == +1, R^T R == I) matching inv(worldToCamera).
    assert np.linalg.det(rot_world) == pytest.approx(1.0, abs=1e-9)
    assert np.allclose(rot_world.T @ rot_world, np.eye(3), atol=1e-9)
    inv_pos = np.linalg.inv(w2c)[:3, 3]
    pos = np.array(
        [unity_cam.position_world.x, unity_cam.position_world.y, unity_cam.position_world.z]
    )
    assert np.allclose(pos, inv_pos, atol=1e-9)

    rng = np.random.default_rng(99)
    pts_unity = rng.uniform(low=[-3.0, -1.0, -3.0], high=[3.0, 1.5, 3.0], size=(48, 3))
    psx_xy, _ = project_psx_gte_rtpt(pts_unity, cam, unit_scale=DEFAULT_HDRP_UNIT_SCALE)
    unity_xy, _z, _ndc = project_unity_camera(pts_unity, unity_cam)

    assert float(np.max(np.abs(unity_xy - psx_xy))) < 1e-6

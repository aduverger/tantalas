from __future__ import annotations

import math

import numpy as np

from tantalas_pipeline.schemas.field import CameraProjectionDef, UnityCameraParams, Vec3f

PSX_NATIVE_WIDTH = 320.0
PSX_NATIVE_HEIGHT = 224.0
DEFAULT_HDRP_UNIT_SCALE = 1.0 / 256.0

_Q12_INV = 1.0 / 4096.0
_FLIP_Y = np.diag([1.0, -1.0, 1.0])
_UNITY_GL_Z_FLIP = np.diag([1.0, 1.0, -1.0, 1.0])


def compute_screen_offset(
    cam: CameraProjectionDef,
    *,
    scroll_x: float = 0.0,
    scroll_y: float = 0.0,
) -> tuple[float, float]:
    """Compute PSX/Memoria screen projection offset `(offset_x, offset_y)` in native pixels."""
    offset_x = cam.center_offset.x + cam.width * 0.5 - (PSX_NATIVE_WIDTH * 0.5) + scroll_x
    offset_y = -cam.center_offset.y - cam.height * 0.5 + (PSX_NATIVE_HEIGHT * 0.5) + scroll_y
    return offset_x, offset_y


def _psx_extrinsics(cam: CameraProjectionDef) -> tuple[np.ndarray, np.ndarray]:
    r_psx = np.asarray(cam.rotation_q12, dtype=np.float64) * _Q12_INV
    t_psx = np.asarray(
        [cam.translation_psx.x, cam.translation_psx.y, cam.translation_psx.z],
        dtype=np.float64,
    )
    return r_psx, t_psx


def _rq_decompose_3x3(matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Factor a 3x3 matrix into `K @ Q` with upper-triangular `K` (positive diagonal) and
    orthonormal `Q` (`det(Q) == +1`). Used to separate baked PSX NTSC pixel-aspect scaling
    and Q12 quantization shear from the rigid camera rotation.
    """
    if float(np.linalg.det(matrix)) <= 0.0:
        raise ValueError("PSX camera rotation matrix must have a strictly positive determinant")

    flip = np.fliplr(np.eye(3, dtype=np.float64))
    q_qr, r_qr = np.linalg.qr((flip @ matrix).T)
    k = flip @ r_qr.T @ flip
    q = flip @ q_qr.T

    signs = np.where(np.diag(k) < 0.0, -1.0, 1.0)
    k = k * signs[None, :]
    q = signs[:, None] * q
    return k, q


def project_psx_gte_rtpt(
    points_unity: np.ndarray,
    cam: CameraProjectionDef,
    *,
    unit_scale: float = 1.0,
    scroll_x: float = 0.0,
    scroll_y: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Ground-truth PSX GTE RTPT projection matching `Memoria/PSX.CalculateGTE_RTPT_POS`.

    Args:
        points_unity: Array of shape `(N, 3)` in Unity Y-up world space scaled by `unit_scale`.
        cam: Parsed `.bgs` camera record (`BGCAM_DEF`).
        unit_scale: Scale applied to `points_unity` relative to raw PSX integer units.
        scroll_x: Dynamic horizontal camera scroll offset in PSX native pixels.
        scroll_y: Dynamic vertical camera scroll offset in PSX native pixels.

    Returns:
        `(screen_xy [N, 2], camera_z_scaled [N])` where `screen_xy` is centered PSX screen
        space (+X right, +Y up) and `camera_z_scaled` is positive forward depth in `unit_scale`.
    """
    if unit_scale <= 0.0:
        raise ValueError(f"unit_scale must be > 0, got {unit_scale}")

    pts = np.atleast_2d(np.asarray(points_unity, dtype=np.float64))
    if pts.shape[1] != 3:
        raise ValueError(f"points_unity must have shape (N, 3), got {pts.shape}")

    r_psx, t_psx = _psx_extrinsics(cam)
    offset_x, offset_y = compute_screen_offset(cam, scroll_x=scroll_x, scroll_y=scroll_y)

    pts_psx = (pts / unit_scale) @ _FLIP_Y.T
    cam_psx = pts_psx @ r_psx.T + t_psx

    cz = cam_psx[:, 2]
    if np.any(cz <= 0.0):
        raise ValueError("One or more points lie on or behind the PSX camera plane (z <= 0)")

    inv_z = float(cam.proj) / cz
    screen_x = cam_psx[:, 0] * inv_z + offset_x
    screen_y = -cam_psx[:, 1] * inv_z + offset_y
    screen_xy = np.column_stack((screen_x, screen_y))
    return screen_xy, cz * unit_scale


def reconstruct_unity_camera(
    cam: CameraProjectionDef,
    *,
    unit_scale: float = DEFAULT_HDRP_UNIT_SCALE,
    viewport_width: float = PSX_NATIVE_WIDTH,
    viewport_height: float = PSX_NATIVE_HEIGHT,
    scroll_x: float = 0.0,
    scroll_y: float = 0.0,
    near_clip: float = 0.1,
    far_clip: float = 500.0,
) -> UnityCameraParams:
    """Reconstruct an exact Unity 6 HDRP perspective camera matching `BGCAM_DEF`.

    Produces a proper Unity world transform (`det(R_world) == +1`), Unity OpenGL
    `worldToCameraMatrix`, and off-center `projectionMatrix` whose screen reprojection
    matches `project_psx_gte_rtpt` to floating-point precision regardless of `unit_scale`,
    `center_offset`, scroll offset, or widescreen viewport width.
    """
    if unit_scale <= 0.0:
        raise ValueError(f"unit_scale must be > 0, got {unit_scale}")
    if near_clip <= 0.0 or far_clip <= near_clip:
        raise ValueError(f"Invalid clip planes: near={near_clip}, far={far_clip}")
    if viewport_width <= 0.0 or viewport_height <= 0.0:
        raise ValueError("Viewport dimensions must be positive")

    r_psx, t_psx = _psx_extrinsics(cam)
    offset_x, offset_y = compute_screen_offset(cam, scroll_x=scroll_x, scroll_y=scroll_y)

    # Real FFIX `.bgs` matrices bake NTSC pixel aspect (224/240) into row 1 of `r_psx`.
    # RQ decomposition isolates upper-triangular intrinsics `K` from strictly rigid `Q`
    # (`det(Q) == +1`) so Unity's camera Transform is orthonormal with zero position drift.
    k_mat, q_psx = _rq_decompose_3x3(r_psx)
    t_rigid_psx = np.linalg.solve(k_mat, t_psx)

    # Conjugating by diag(1, -1, 1) maps PSX right-handed Y-down rotation into Unity
    # left-handed Y-up worldToLocal rotation while preserving det = +1.
    r_world_to_local = _FLIP_Y @ q_psx @ _FLIP_Y
    t_world_to_local = _FLIP_Y @ (t_rigid_psx * unit_scale)

    r_cam_world = r_world_to_local.T
    cam_pos_world = -(r_cam_world @ t_world_to_local)

    m_world_to_local = np.eye(4, dtype=np.float64)
    m_world_to_local[:3, :3] = r_world_to_local
    m_world_to_local[:3, 3] = t_world_to_local
    world_to_camera = _UNITY_GL_Z_FLIP @ m_world_to_local

    # Fold upper-triangular `K` into Unity's off-center perspective matrix so
    # `projection_matrix @ world_to_camera @ P_U` matches PSX GTE RTPT to <1e-6 px.
    proj = float(cam.proj)
    k22 = float(k_mat[2, 2])
    proj_x = proj * float(k_mat[0, 0]) / k22
    proj_y = proj * float(k_mat[1, 1]) / k22
    skew_xy = proj * float(k_mat[0, 1]) / k22
    eff_offset_x = offset_x + proj * float(k_mat[0, 2]) / k22
    eff_offset_y = offset_y - proj * float(k_mat[1, 2]) / k22

    m_proj = np.zeros((4, 4), dtype=np.float64)
    m_proj[0, 0] = (2.0 * proj_x) / viewport_width
    m_proj[0, 1] = (-2.0 * skew_xy) / viewport_width
    m_proj[0, 2] = (-2.0 * eff_offset_x) / viewport_width
    m_proj[1, 1] = (2.0 * proj_y) / viewport_height
    m_proj[1, 2] = (-2.0 * eff_offset_y) / viewport_height
    m_proj[2, 2] = -(far_clip + near_clip) / (far_clip - near_clip)
    m_proj[2, 3] = -(2.0 * far_clip * near_clip) / (far_clip - near_clip)
    m_proj[3, 2] = -1.0

    fov_y_deg = math.degrees(2.0 * math.atan((viewport_height * 0.5) / proj_y))
    lens_shift_x = -eff_offset_x / viewport_width
    lens_shift_y = -eff_offset_y / viewport_height

    return UnityCameraParams(
        camera_id=cam.camera_id,
        unit_scale=unit_scale,
        viewport_width=viewport_width,
        viewport_height=viewport_height,
        position_world=Vec3f(
            x=float(cam_pos_world[0]),
            y=float(cam_pos_world[1]),
            z=float(cam_pos_world[2]),
        ),
        rotation_matrix_world=r_cam_world.tolist(),
        world_to_camera_matrix=world_to_camera.tolist(),
        projection_matrix=m_proj.tolist(),
        vertical_fov_deg=fov_y_deg,
        lens_shift_x=lens_shift_x,
        lens_shift_y=lens_shift_y,
        near_clip=near_clip,
        far_clip=far_clip,
    )


def project_unity_camera(
    points_unity: np.ndarray,
    unity_cam: UnityCameraParams,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Project Unity Y-up world points `(N, 3)` through `UnityCameraParams`.

    Returns:
        `(screen_xy [N, 2], depth_z [N], ndc_xy [N, 2])` where `screen_xy` is in centered
        viewport coordinates `[-W/2, +W/2] x [-H/2, +H/2]` (+Y up) and `depth_z` is positive
        camera-forward distance in the camera's world units.
    """
    pts = np.atleast_2d(np.asarray(points_unity, dtype=np.float64))
    if pts.shape[1] != 3:
        raise ValueError(f"points_unity must have shape (N, 3), got {pts.shape}")

    w2c = np.asarray(unity_cam.world_to_camera_matrix, dtype=np.float64)
    proj = np.asarray(unity_cam.projection_matrix, dtype=np.float64)

    ones = np.ones((pts.shape[0], 1), dtype=np.float64)
    pts_h = np.hstack((pts, ones))

    cam_space = pts_h @ w2c.T
    depth_z = -cam_space[:, 2]
    if np.any(depth_z <= 0.0):
        raise ValueError("One or more points lie on or behind the Unity camera plane")

    clip = cam_space @ proj.T
    ndc_xy = clip[:, :2] / clip[:, 3:4]

    screen_x = ndc_xy[:, 0] * (unity_cam.viewport_width * 0.5)
    screen_y = ndc_xy[:, 1] * (unity_cam.viewport_height * 0.5)
    screen_xy = np.column_stack((screen_x, screen_y))
    return screen_xy, depth_z, ndc_xy

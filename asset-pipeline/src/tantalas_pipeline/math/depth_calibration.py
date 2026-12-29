from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from tantalas_pipeline.math.camera_projection import project_unity_camera
from tantalas_pipeline.schemas.field import UnityCameraParams


@dataclass(frozen=True)
class DepthCalibrationMetrics:
    mode: Literal["inverse_depth", "linear_depth"]
    scale: float
    shift: float
    median_abs_error: float
    rmse: float
    anchor_count: int
    inlier_count: int


def sample_walkmesh_depth_anchors(
    vertices_unity: np.ndarray,
    indices: np.ndarray,
    unity_cam: UnityCameraParams,
    image_width: int,
    image_height: int,
    *,
    grid_subdivisions: int = 4,
) -> tuple[np.ndarray, np.ndarray]:
    """Sample walkmesh triangles to produce `(pixel_uv [K, 2], metric_z [K])` depth anchors.

    Pixel coordinates use standard top-left origin (`u in [0, image_width-1]`,
    `v in [0, image_height-1]`). When multiple walkmesh floors project to the same
    integer pixel, the nearest (minimum Z) sample wins.
    """
    if image_width <= 0 or image_height <= 0:
        raise ValueError("Image dimensions must be positive")
    if grid_subdivisions < 1:
        raise ValueError("grid_subdivisions must be >= 1")
    if len(indices) == 0:
        return np.zeros((0, 2), dtype=np.int32), np.zeros((0,), dtype=np.float64)

    # Regular barycentric grid inside every walkmesh triangle.
    bary_weights: list[tuple[float, float, float]] = []
    for i in range(grid_subdivisions + 1):
        for j in range(grid_subdivisions + 1 - i):
            u = i / grid_subdivisions
            v = j / grid_subdivisions
            w = 1.0 - u - v
            bary_weights.append((u, v, w))
    bary = np.asarray(bary_weights, dtype=np.float64)

    v0 = vertices_unity[indices[:, 0]]
    v1 = vertices_unity[indices[:, 1]]
    v2 = vertices_unity[indices[:, 2]]

    sampled = (
        bary[None, :, 0:1] * v0[:, None, :]
        + bary[None, :, 1:2] * v1[:, None, :]
        + bary[None, :, 2:3] * v2[:, None, :]
    ).reshape(-1, 3)

    w2c = np.asarray(unity_cam.world_to_camera_matrix, dtype=np.float64)
    cam_z = -(sampled @ w2c[:3, 2] + w2c[2, 3])
    in_front = cam_z > unity_cam.near_clip
    sampled = sampled[in_front]
    if len(sampled) == 0:
        return np.zeros((0, 2), dtype=np.int32), np.zeros((0,), dtype=np.float64)

    _screen_xy, depth_z, ndc_xy = project_unity_camera(sampled, unity_cam)

    # NDC [-1, 1] (+Y up) -> image pixels [0, W-1] x [0, H-1] (+Y down).
    px = np.rint((ndc_xy[:, 0] * 0.5 + 0.5) * (image_width - 1)).astype(np.int32)
    py = np.rint((0.5 - ndc_xy[:, 1] * 0.5) * (image_height - 1)).astype(np.int32)

    valid = (px >= 0) & (px < image_width) & (py >= 0) & (py < image_height)
    px = px[valid]
    py = py[valid]
    depth_z = depth_z[valid]

    nearest_by_pixel: dict[tuple[int, int], float] = {}
    for u_i, v_i, z_i in zip(px.tolist(), py.tolist(), depth_z.tolist(), strict=True):
        key = (u_i, v_i)
        prev = nearest_by_pixel.get(key)
        if prev is None or z_i < prev:
            nearest_by_pixel[key] = z_i

    if not nearest_by_pixel:
        return np.zeros((0, 2), dtype=np.int32), np.zeros((0,), dtype=np.float64)

    coords = np.asarray(list(nearest_by_pixel.keys()), dtype=np.int32)
    depths = np.asarray(list(nearest_by_pixel.values()), dtype=np.float64)
    return coords, depths


def calibrate_depth_map(
    raw_depth: np.ndarray,
    anchor_uv: np.ndarray,
    anchor_z: np.ndarray,
    *,
    mode: Literal["inverse_depth", "linear_depth"] = "inverse_depth",
    ransac_trials: int = 256,
    inlier_rel_tol: float = 0.05,
    min_depth: float = 0.05,
    max_depth: float = 500.0,
) -> tuple[np.ndarray, DepthCalibrationMetrics]:
    """Fit a robust affine model aligning a monocular AI depth map to walkmesh metric Z.

    Uses deterministic 2-point RANSAC followed by least-squares refit on consensus inliers
    so high-leverage foreground occluders (pillars, archways, railings sitting closer than
    the walkmesh floor) cannot bias the room's scale and shift.
    """
    raw = np.asarray(raw_depth, dtype=np.float64)
    if raw.ndim != 2:
        raise ValueError(f"raw_depth must be 2D (H, W), got shape {raw.shape}")

    uv = np.asarray(anchor_uv, dtype=np.int32)
    z_gt = np.asarray(anchor_z, dtype=np.float64)
    if uv.ndim != 2 or uv.shape[1] != 2 or len(uv) != len(z_gt):
        raise ValueError("anchor_uv must have shape (K, 2) matching anchor_z length")
    if len(z_gt) < 3:
        raise ValueError(f"Need at least 3 walkmesh anchors for depth calibration, got {len(z_gt)}")
    if np.any(z_gt <= 0.0):
        raise ValueError("All anchor_z depths must be strictly positive")

    h, w = raw.shape
    in_bounds = (uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h)
    uv = uv[in_bounds]
    z_gt = z_gt[in_bounds]
    if len(z_gt) < 3:
        raise ValueError("Fewer than 3 in-bounds anchors remain after clipping to image bounds")

    x = raw[uv[:, 1], uv[:, 0]]
    y = (1.0 / z_gt) if mode == "inverse_depth" else z_gt
    n = len(y)

    # Tolerance in target space: `inlier_rel_tol` relative to median target magnitude.
    tol = max(inlier_rel_tol * float(np.median(np.abs(y))), 1e-5)

    rng = np.random.default_rng(0)
    idx_a = rng.integers(0, n, size=ransac_trials)
    idx_b = rng.integers(0, n, size=ransac_trials)

    best_inliers = np.ones(n, dtype=bool)
    best_count = -1
    best_err_sum = float("inf")

    for a, b in zip(idx_a.tolist(), idx_b.tolist(), strict=True):
        if a == b:
            continue
        dx = x[b] - x[a]
        if abs(dx) < 1e-9:
            continue
        s = (y[b] - y[a]) / dx
        c = y[a] - s * x[a]

        residuals = np.abs((s * x + c) - y)
        inliers = residuals <= tol
        count = int(np.count_nonzero(inliers))
        err_sum = float(np.sum(np.minimum(residuals, tol)))

        if count > best_count or (count == best_count and err_sum < best_err_sum):
            best_count = count
            best_err_sum = err_sum
            best_inliers = inliers

    inlier_mask = (
        best_inliers if int(np.count_nonzero(best_inliers)) >= 2 else np.ones(n, dtype=bool)
    )
    design = np.column_stack((x[inlier_mask], np.ones(int(np.count_nonzero(inlier_mask)))))
    params, *_ = np.linalg.lstsq(design, y[inlier_mask], rcond=None)
    scale = float(params[0])
    shift = float(params[1])

    fitted_target = scale * raw + shift
    if mode == "inverse_depth":
        eps = 1.0 / max_depth
        calibrated = 1.0 / np.maximum(fitted_target, eps)
    else:
        calibrated = fitted_target

    calibrated = np.clip(calibrated, min_depth, max_depth).astype(np.float32)

    pred_anchor_z = calibrated[uv[:, 1], uv[:, 0]].astype(np.float64)
    abs_err = np.abs(pred_anchor_z - z_gt)
    metrics = DepthCalibrationMetrics(
        mode=mode,
        scale=scale,
        shift=shift,
        median_abs_error=float(np.median(abs_err)),
        rmse=float(np.sqrt(np.mean(abs_err**2))),
        anchor_count=n,
        inlier_count=int(np.count_nonzero(inlier_mask)),
    )
    return calibrated, metrics

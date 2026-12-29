from __future__ import annotations

import numpy as np

from tantalas_pipeline.schemas.field import UnityCameraParams


def build_depth_proxy_mesh(
    calibrated_depth: np.ndarray,
    unity_cam: UnityCameraParams,
    *,
    stride: int = 8,
    max_depth_jump_ratio: float = 0.15,
) -> tuple[np.ndarray, np.ndarray]:
    """Back-project a calibrated metric depth map into a 3D Unity shadow-catcher proxy mesh.

    Triangles spanning steep depth discontinuities (`max_depth_jump_ratio`) are skipped so
    foreground pillars/archways do not create false connecting sheets to distant walls.
    """
    depth = np.asarray(calibrated_depth, dtype=np.float64)
    if depth.ndim != 2:
        raise ValueError(f"calibrated_depth must be 2D (H, W), got shape {depth.shape}")
    if stride < 1:
        raise ValueError(f"stride must be >= 1, got {stride}")
    if max_depth_jump_ratio <= 0.0:
        raise ValueError("max_depth_jump_ratio must be > 0")

    h, w = depth.shape
    ys = np.arange(0, h, stride, dtype=np.int32)
    xs = np.arange(0, w, stride, dtype=np.int32)
    if len(ys) < 2 or len(xs) < 2:
        return np.zeros((0, 3), dtype=np.float64), np.zeros((0, 3), dtype=np.int32)

    grid_x, grid_y = np.meshgrid(xs, ys)
    sub_depth = depth[grid_y, grid_x]

    ndc_x = (grid_x.astype(np.float64) / (w - 1)) * 2.0 - 1.0
    ndc_y = 1.0 - (grid_y.astype(np.float64) / (h - 1)) * 2.0

    proj = np.asarray(unity_cam.projection_matrix, dtype=np.float64)
    w2c = np.asarray(unity_cam.world_to_camera_matrix, dtype=np.float64)
    c2w = np.linalg.inv(w2c)

    # Invert Unity perspective projection using known positive camera-forward depth Z:
    # ndc_y = P11 * (Y_cam / Z) - P12  =>  Y_cam = Z * (ndc_y + P12) / P11
    # ndc_x = (P00 * X_cam + P01 * Y_cam) / Z - P02
    cam_y = sub_depth * (ndc_y + proj[1, 2]) / proj[1, 1]
    cam_x = (sub_depth * (ndc_x + proj[0, 2]) - proj[0, 1] * cam_y) / proj[0, 0]
    cam_z = -sub_depth

    rows, cols = sub_depth.shape
    cam_pts = np.stack((cam_x, cam_y, cam_z, np.ones_like(cam_z)), axis=-1).reshape(-1, 4)
    world_pts = (cam_pts @ c2w.T)[:, :3]

    triangles: list[tuple[int, int, int]] = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            i00 = r * cols + c
            i01 = r * cols + (c + 1)
            i10 = (r + 1) * cols + c
            i11 = (r + 1) * cols + (c + 1)

            z00 = sub_depth[r, c]
            z01 = sub_depth[r, c + 1]
            z10 = sub_depth[r + 1, c]
            z11 = sub_depth[r + 1, c + 1]

            # Clockwise winding when viewed from the camera matches Unity's left-handed front face.
            if _is_continuous_tri(z00, z01, z10, max_depth_jump_ratio):
                triangles.append((i00, i01, i10))
            if _is_continuous_tri(z01, z11, z10, max_depth_jump_ratio):
                triangles.append((i01, i11, i10))

    if not triangles:
        return world_pts, np.zeros((0, 3), dtype=np.int32)
    return world_pts, np.asarray(triangles, dtype=np.int32)


def _is_continuous_tri(z0: float, z1: float, z2: float, max_jump_ratio: float) -> bool:
    z_min = min(z0, z1, z2)
    z_max = max(z0, z1, z2)
    if z_min <= 0.0:
        return False
    return (z_max - z_min) / z_min <= max_jump_ratio


def merge_meshes(
    meshes: list[tuple[np.ndarray, np.ndarray]],
) -> tuple[np.ndarray, np.ndarray]:
    """Merge multiple `(vertices [N, 3], indices [M, 3])` meshes into one indexed mesh."""
    all_verts: list[np.ndarray] = []
    all_tris: list[np.ndarray] = []
    offset = 0

    for verts, tris in meshes:
        if len(verts) == 0:
            continue
        all_verts.append(np.asarray(verts, dtype=np.float64))
        if len(tris) > 0:
            all_tris.append(np.asarray(tris, dtype=np.int32) + offset)
        offset += len(verts)

    if not all_verts:
        return np.zeros((0, 3), dtype=np.float64), np.zeros((0, 3), dtype=np.int32)

    merged_v = np.vstack(all_verts)
    merged_t = np.vstack(all_tris) if all_tris else np.zeros((0, 3), dtype=np.int32)
    return merged_v, merged_t


def export_obj(vertices: np.ndarray, indices: np.ndarray, *, object_name: str = "proxy") -> str:
    """Serialize `(vertices [N, 3], indices [M, 3])` as Wavefront OBJ text."""
    lines = [f"o {object_name}"]
    for vx, vy, vz in vertices:
        lines.append(f"v {vx:.6f} {vy:.6f} {vz:.6f}")
    for i0, i1, i2 in indices:
        lines.append(f"f {int(i0) + 1} {int(i1) + 1} {int(i2) + 1}")
    return "\n".join(lines) + "\n"

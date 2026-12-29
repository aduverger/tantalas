from __future__ import annotations

import struct

import numpy as np

from tantalas_pipeline.schemas.field import Vec3i, WalkmeshData, WalkmeshTriangle, WalkpathData

BGI_MAGIC = 0xACDCDEAD
_HEADER_SIZE = 0x40
_OFFSET_BASE = 0x04
_TRIANGLE_SIZE = 0x28
_WALKPATH_SIZE = 0x20
_NORMAL_SIZE = 0x10
_VERTEX_SIZE = 0x06


def _require_range(data: bytes, offset: int, size: int, label: str) -> None:
    if offset < 0 or size < 0 or offset + size > len(data):
        raise ValueError(
            f"Truncated BGI section '{label}': need [{offset}, {offset + size}) "
            f"in {len(data)}-byte buffer"
        )


def _read_vec3i(data: bytes, offset: int) -> Vec3i:
    x, y, z = struct.unpack_from("<hhh", data, offset)
    return Vec3i(x=x, y=y, z=z)


def parse_bgi(data: bytes) -> WalkmeshData:
    """Parse a clean-room FFIX `.bgi.bytes` walkmesh buffer."""
    _require_range(data, 0, _HEADER_SIZE, "header")

    (magic,) = struct.unpack_from("<I", data, 0)
    if magic != BGI_MAGIC:
        raise ValueError(f"Invalid BGI magic: expected 0x{BGI_MAGIC:08X}, got 0x{magic:08X}")

    org_pos = _read_vec3i(data, _OFFSET_BASE + 0x02)
    cur_pos = _read_vec3i(data, _OFFSET_BASE + 0x08)
    min_pos = _read_vec3i(data, _OFFSET_BASE + 0x0E)
    max_pos = _read_vec3i(data, _OFFSET_BASE + 0x14)
    char_pos = _read_vec3i(data, _OFFSET_BASE + 0x1A)
    active_walkpath, active_triangle = struct.unpack_from("<hh", data, _OFFSET_BASE + 0x20)

    (
        tri_count,
        tri_off,
        _edge_count,
        _edge_off,
        _anim_count,
        _anim_off,
        walkpath_count,
        walkpath_off,
        normal_count,
        normal_off,
        vertex_count,
        vertex_off,
    ) = struct.unpack_from("<12H", data, _OFFSET_BASE + 0x24)

    vertices: list[Vec3i] = []
    if vertex_count > 0:
        v_base = _OFFSET_BASE + vertex_off
        _require_range(data, v_base, vertex_count * _VERTEX_SIZE, "vertices")
        for i in range(vertex_count):
            vertices.append(_read_vec3i(data, v_base + i * _VERTEX_SIZE))

    normals: list[tuple[float, float, float, float]] = []
    if normal_count > 0:
        n_base = _OFFSET_BASE + normal_off
        _require_range(data, n_base, normal_count * _NORMAL_SIZE, "normals")
        for i in range(normal_count):
            nx, ny, nz, inv_y = struct.unpack_from("<iiii", data, n_base + i * _NORMAL_SIZE)
            normals.append((nx / 65536.0, ny / 65536.0, nz / 65536.0, inv_y / 65536.0))

    walkpaths: list[WalkpathData] = []
    if walkpath_count > 0:
        wp_base = _OFFSET_BASE + walkpath_off
        _require_range(data, wp_base, walkpath_count * _WALKPATH_SIZE, "walkpaths")
        for i in range(walkpath_count):
            pos = wp_base + i * _WALKPATH_SIZE
            flags, wp_id = struct.unpack_from("<HH", data, pos)
            wp_org = _read_vec3i(data, pos + 0x04)
            wp_cur = _read_vec3i(data, pos + 0x0A)
            wp_min = _read_vec3i(data, pos + 0x10)
            wp_max = _read_vec3i(data, pos + 0x16)
            wp_tri_count, wp_tri_list_off = struct.unpack_from("<HH", data, pos + 0x1C)

            tri_indices: list[int] = []
            if wp_tri_count > 0:
                tl_base = _OFFSET_BASE + wp_tri_list_off
                _require_range(data, tl_base, wp_tri_count * 4, f"walkpath[{i}].triangles")
                tri_indices = list(struct.unpack_from(f"<{wp_tri_count}I", data, tl_base))

            walkpaths.append(
                WalkpathData(
                    index=i,
                    flags=flags,
                    walkpath_id=wp_id,
                    org_pos=wp_org,
                    cur_pos=wp_cur,
                    min_pos=wp_min,
                    max_pos=wp_max,
                    triangle_indices=tri_indices,
                )
            )

    triangles: list[WalkmeshTriangle] = []
    if tri_count > 0:
        t_base = _OFFSET_BASE + tri_off
        _require_range(data, t_base, tri_count * _TRIANGLE_SIZE, "triangles")
        for i in range(tri_count):
            pos = t_base + i * _TRIANGLE_SIZE
            (
                t_flags,
                t_data,
                t_walkpath,
                t_normal,
                theta_x,
                theta_z,
                v0,
                v1,
                v2,
                e0,
                e1,
                e2,
                n0,
                n1,
                n2,
                cx,
                cy,
                cz,
                plane_d,
            ) = struct.unpack_from("<HHhhhh9hhhh i", data, pos)
            triangles.append(
                WalkmeshTriangle(
                    index=i,
                    flags=t_flags,
                    data=t_data,
                    walkpath_index=t_walkpath,
                    normal_index=t_normal,
                    theta_x=theta_x,
                    theta_z=theta_z,
                    vertex_indices=(v0, v1, v2),
                    edge_indices=(e0, e1, e2),
                    neighbor_indices=(n0, n1, n2),
                    center_psx=Vec3i(x=cx, y=cy, z=cz),
                    plane_d=plane_d,
                )
            )

    return WalkmeshData(
        org_pos=org_pos,
        cur_pos=cur_pos,
        min_pos=min_pos,
        max_pos=max_pos,
        char_pos=char_pos,
        active_walkpath=active_walkpath,
        active_triangle=active_triangle,
        vertices_psx=vertices,
        normals_q16=normals,
        walkpaths=walkpaths,
        triangles=triangles,
    )


def walkmesh_triangles_unity(
    walkmesh: WalkmeshData,
    *,
    unit_scale: float = 1.0,
    active_only: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Return `(vertices_unity [N, 3], indices [M, 3])` in Unity Y-up world space.

    Each triangle expands its walkpath + root `org_pos` offset and converts PSX
    Y-down `(x, y, z)` to Unity Y-up `(x, -y, z) * unit_scale`.
    """
    if unit_scale <= 0.0:
        raise ValueError(f"unit_scale must be > 0, got {unit_scale}")

    tri_vertices: list[tuple[float, float, float]] = []
    tri_indices: list[tuple[int, int, int]] = []

    for tri in walkmesh.triangles:
        if active_only and not tri.is_active:
            continue
        if not (0 <= tri.walkpath_index < len(walkmesh.walkpaths)):
            raise ValueError(
                f"Triangle {tri.index} references out-of-range walkpath {tri.walkpath_index}"
            )
        wp = walkmesh.walkpaths[tri.walkpath_index]
        ox = walkmesh.org_pos.x + wp.org_pos.x
        oy = walkmesh.org_pos.y + wp.org_pos.y
        oz = walkmesh.org_pos.z + wp.org_pos.z

        base = len(tri_vertices)
        for vi in tri.vertex_indices:
            if not (0 <= vi < len(walkmesh.vertices_psx)):
                raise ValueError(f"Triangle {tri.index} references out-of-range vertex {vi}")
            v = walkmesh.vertices_psx[vi]
            px = (v.x + ox) * unit_scale
            py = -(v.y + oy) * unit_scale
            pz = (v.z + oz) * unit_scale
            tri_vertices.append((px, py, pz))
        tri_indices.append((base, base + 1, base + 2))

    if not tri_vertices:
        return np.zeros((0, 3), dtype=np.float64), np.zeros((0, 3), dtype=np.int32)

    return np.asarray(tri_vertices, dtype=np.float64), np.asarray(tri_indices, dtype=np.int32)

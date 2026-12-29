from __future__ import annotations

import struct

import numpy as np
import pytest

from tantalas_pipeline.formats import (
    BGI_MAGIC,
    CLASS_ID_TEXT_ASSET,
    CLASS_ID_TEXTURE_2D,
    extract_text_asset,
    parse_bgi,
    parse_bgs,
    parse_unity_archive,
    walkmesh_triangles_unity,
)


def _build_synthetic_bgi() -> bytes:
    """Build a valid byte-exact `.bgi.bytes` fixture with 1 walkpath, 2 triangles, 4 vertices."""
    # Offsets are relative to byte 0x04 (`_OFFSET_BASE`).
    tri_off = 0x3C  # Immediately after 0x40-byte header
    walkpath_off = tri_off + 2 * 0x28
    wp_trilist_off = walkpath_off + 0x20
    normal_off = wp_trilist_off + 2 * 4
    vertex_off = normal_off + 0x10
    total_after_magic = vertex_off + 4 * 6

    header = bytearray(0x40)
    struct.pack_into("<I", header, 0x00, BGI_MAGIC)
    struct.pack_into("<h", header, 0x04, total_after_magic)
    # org_pos = (10, -20, 30)
    struct.pack_into("<hhh", header, 0x06, 10, -20, 30)
    # cur_pos, min_pos, max_pos, char_pos
    struct.pack_into("<hhh", header, 0x0C, 10, -20, 30)
    struct.pack_into("<hhh", header, 0x12, -500, -100, -500)
    struct.pack_into("<hhh", header, 0x18, 500, 100, 500)
    struct.pack_into("<hhh", header, 0x1E, 0, 0, 0)
    # active_walkpath, active_triangle
    struct.pack_into("<hh", header, 0x24, 0, 0)
    # counts & offsets (relative to 0x04)
    struct.pack_into(
        "<12H",
        header,
        0x28,
        2,
        tri_off,
        0,
        0,
        0,
        0,
        1,
        walkpath_off,
        1,
        normal_off,
        4,
        vertex_off,
    )

    tri0 = struct.pack(
        "<HHhhhh9hhhh i",
        0x0001,  # active
        0,
        0,  # walkpath 0
        0,  # normal 0
        -450,
        -120,
        0,
        1,
        2,
        0,
        1,
        2,
        1,
        -1,
        -1,
        50,
        0,
        50,
        0,
    )
    tri1 = struct.pack(
        "<HHhhhh9hhhh i",
        0x8000,  # inactive + prevent PC
        0,
        0,
        -1,
        0,
        0,
        0,
        2,
        3,
        2,
        3,
        4,
        0,
        -1,
        -1,
        100,
        0,
        100,
        0,
    )

    walkpath0 = struct.pack(
        "<HH12hHH",
        1,
        7,
        100,
        50,
        -10,  # org_pos
        100,
        50,
        -10,  # cur_pos
        0,
        0,
        0,  # min
        200,
        0,
        200,  # max
        2,
        wp_trilist_off,
    )
    wp_trilist = struct.pack("<2I", 0, 1)
    normal0 = struct.pack("<4i", 0, -65536, 0, -65536)
    vertices = b"".join(
        [
            struct.pack("<hhh", 0, 0, 0),
            struct.pack("<hhh", 256, 0, 0),
            struct.pack("<hhh", 256, -128, 256),
            struct.pack("<hhh", 0, -128, 256),
        ]
    )

    return bytes(header) + tri0 + tri1 + walkpath0 + wp_trilist + normal0 + vertices


def _build_synthetic_bgs() -> bytes:
    """Build a valid `.bgs.bytes` fixture with 1 overlay and 1 camera record."""
    overlay_off = 0x34
    camera_off = overlay_off + 0x38

    header = bytearray(0x34)
    struct.pack_into("<6H4I", header, 0, 32, 0, 0, 1, 0, 1, 0, overlay_off, 0, camera_off)

    overlay = bytearray(0x38)
    data1 = (0x01) | (250 << 8) | (300 << 20)
    struct.pack_into("<IHH", overlay, 0, data1, 320, 224)
    struct.pack_into("<BBH", overlay, 0x24, 0, 0, 42)

    camera = struct.pack(
        "<H9h3i8hi",
        256,  # proj
        4096,
        0,
        0,
        0,
        4096,
        0,
        0,
        0,
        4096,
        10,
        -20,
        1000,  # t_x, t_y, t_z
        12,
        -8,  # centerOffset
        320,
        224,  # w, h
        -160,
        160,
        -112,
        112,  # vrp bounds
        64,  # depthOffset
    )
    return bytes(header) + bytes(overlay) + camera


def _build_synthetic_unity_raw(text_name: str, payload: bytes) -> bytes:
    """Build a valid Steam Unity 5.2 `UnityRaw` format-15 buffer containing 1 TextAsset."""
    prefix = bytearray(0x70)
    prefix[0:8] = b"UnityRaw"

    name_bytes = text_name.encode("utf-8")
    name_pad = (-len(name_bytes)) & 3
    text_asset = (
        struct.pack("<I", len(name_bytes))
        + name_bytes
        + (b"\x00" * name_pad)
        + struct.pack("<I", len(payload))
        + payload
    )

    version_str = b"5.2.3p2\x00"
    type_header = struct.pack("<IBI", 5, 0, 0)  # platform=5 (Win), hasTypeTrees=0, 0 types
    obj_count = struct.pack("<I", 1)

    pre_obj_len = 20 + len(version_str) + len(type_header) + len(obj_count)
    align_pad = (-pre_obj_len) & 3
    obj_entry = struct.pack("<qIIiHHI", 42, 0, len(text_asset), 49, CLASS_ID_TEXT_ASSET, 0, 0)

    metadata_size = (
        len(version_str) + len(type_header) + len(obj_count) + align_pad + len(obj_entry)
    )
    data_offset = 20 + metadata_size
    file_size = data_offset + len(text_asset)

    sf_header = struct.pack(">5I", metadata_size, file_size, 0x0F, data_offset, 0)
    return (
        bytes(prefix)
        + sf_header
        + version_str
        + type_header
        + obj_count
        + (b"\x00" * align_pad)
        + obj_entry
        + text_asset
    )


def test_parse_bgi_and_unity_conversion() -> None:
    walkmesh = parse_bgi(_build_synthetic_bgi())
    assert len(walkmesh.vertices_psx) == 4
    assert len(walkmesh.triangles) == 2
    assert walkmesh.triangles[0].is_active is True
    assert walkmesh.triangles[0].theta_x == -450
    assert walkmesh.triangles[0].theta_z == -120
    assert walkmesh.triangles[1].is_active is False
    assert walkmesh.triangles[1].prevents_pc is True
    assert walkmesh.normals_q16[0] == pytest.approx((0.0, -1.0, 0.0, -1.0))

    verts_all, tris_all = walkmesh_triangles_unity(walkmesh, unit_scale=1.0)
    assert verts_all.shape == (6, 3)
    assert tris_all.shape == (2, 3)
    # Vertex 0: psx=(0+10+100, 0-20+50, 0+30-10) = (110, 30, 20) -> Unity Y-up = (110, -30, 20)
    assert np.allclose(verts_all[0], [110.0, -30.0, 20.0])

    verts_active, tris_active = walkmesh_triangles_unity(
        walkmesh, unit_scale=1.0 / 256.0, active_only=True
    )
    assert tris_active.shape == (1, 3)
    assert np.allclose(verts_active[0], [110.0 / 256.0, -30.0 / 256.0, 20.0 / 256.0])


def test_parse_bgi_rejects_bad_magic_and_truncation() -> None:
    with pytest.raises(ValueError, match="Invalid BGI magic"):
        parse_bgi(b"\x00" * 0x40)

    with pytest.raises(ValueError, match="Truncated BGI"):
        parse_bgi(struct.pack("<I", BGI_MAGIC) + b"\x00" * 10)


def test_parse_bgs_cameras_and_overlays() -> None:
    bgs = parse_bgs(_build_synthetic_bgs())
    assert bgs.tiles_size == 32
    assert len(bgs.overlays) == 1
    assert bgs.overlays[0].depth == 250
    assert bgs.overlays[0].default_depth == 300
    assert bgs.overlays[0].tile_count == 42

    assert len(bgs.cameras) == 1
    cam = bgs.cameras[0]
    assert cam.proj == 256
    assert cam.translation_psx.z == 1000
    assert cam.center_offset.x == 12
    assert cam.center_offset.y == -8
    assert cam.depth_offset == 64


def test_parse_unity_raw_and_extract_text_asset() -> None:
    bgi_raw = _build_synthetic_bgi()
    buf = _build_synthetic_unity_raw("fbg_test.bgi", bgi_raw)

    archive = parse_unity_archive(buf)
    assert archive.is_unity_raw is True
    assert archive.unity_version == "5.2.3p2"
    assert len(archive.objects) == 1

    obj = archive.find_by_path_id(42)
    assert obj is not None
    assert obj.class_id == CLASS_ID_TEXT_ASSET

    name, extracted = extract_text_asset(archive, buf, obj)
    assert name == "fbg_test.bgi"
    assert extracted == bgi_raw

    # Ensure extracted BGI parses end-to-end.
    assert len(parse_bgi(extracted).triangles) == 2

    # Wrong class ID fails visibly.
    fake_tex = type(obj)(
        path_id=obj.path_id,
        byte_start=obj.byte_start,
        byte_size=obj.byte_size,
        type_id=obj.type_id,
        class_id=CLASS_ID_TEXTURE_2D,
        flags=0,
    )
    with pytest.raises(ValueError, match="Expected TextAsset"):
        extract_text_asset(archive, buf, fake_tex)

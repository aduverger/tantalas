from __future__ import annotations

import struct

from tantalas_pipeline.schemas.field import (
    BackgroundHeader,
    BackgroundOverlayDef,
    CameraProjectionDef,
    Vec2i,
    Vec3i,
)

_BGS_HEADER_SIZE = 0x34
_CAMERA_RECORD_SIZE = 0x34
_OVERLAY_RECORD_SIZE = 0x38


def _require_range(data: bytes, offset: int, size: int, label: str) -> None:
    if offset < 0 or size < 0 or offset + size > len(data):
        raise ValueError(
            f"Truncated BGS section '{label}': need [{offset}, {offset + size}) "
            f"in {len(data)}-byte buffer"
        )


def parse_bgs(data: bytes) -> BackgroundHeader:
    """Parse a clean-room FFIX `.bgs.bytes` background header, overlays, and camera records."""
    _require_range(data, 0, _BGS_HEADER_SIZE, "header")

    (
        tiles_size,
        depth_shift,
        anim_count,
        overlay_count,
        light_count,
        camera_count,
        _anim_offset,
        overlay_offset,
        _light_offset,
        camera_offset,
    ) = struct.unpack_from("<6H4I", data, 0)

    overlays: list[BackgroundOverlayDef] = []
    if overlay_count > 0:
        _require_range(data, overlay_offset, overlay_count * _OVERLAY_RECORD_SIZE, "overlays")
        for i in range(overlay_count):
            pos = overlay_offset + i * _OVERLAY_RECORD_SIZE
            (data1, width, height) = struct.unpack_from("<IHH", data, pos)
            (camera_id, _data2, tile_count) = struct.unpack_from("<BBH", data, pos + 0x24)
            overlays.append(
                BackgroundOverlayDef(
                    index=i,
                    flags=data1 & 0xFF,
                    depth=(data1 >> 8) & 0xFFF,
                    default_depth=(data1 >> 20) & 0xFFF,
                    width=width,
                    height=height,
                    camera_id=camera_id,
                    tile_count=tile_count,
                )
            )

    cameras: list[CameraProjectionDef] = []
    if camera_count > 0:
        _require_range(data, camera_offset, camera_count * _CAMERA_RECORD_SIZE, "cameras")
        for i in range(camera_count):
            pos = camera_offset + i * _CAMERA_RECORD_SIZE
            (proj,) = struct.unpack_from("<H", data, pos)
            r_flat = struct.unpack_from("<9h", data, pos + 0x02)
            tx, ty, tz = struct.unpack_from("<3i", data, pos + 0x14)
            cx, cy, width, height, vrp_min_x, vrp_max_x, vrp_min_y, vrp_max_y = struct.unpack_from(
                "<8h", data, pos + 0x20
            )
            (depth_offset,) = struct.unpack_from("<i", data, pos + 0x30)

            cameras.append(
                CameraProjectionDef(
                    camera_id=i,
                    proj=proj,
                    rotation_q12=[
                        [r_flat[0], r_flat[1], r_flat[2]],
                        [r_flat[3], r_flat[4], r_flat[5]],
                        [r_flat[6], r_flat[7], r_flat[8]],
                    ],
                    translation_psx=Vec3i(x=tx, y=ty, z=tz),
                    center_offset=Vec2i(x=cx, y=cy),
                    width=width,
                    height=height,
                    vrp_min_x=vrp_min_x,
                    vrp_max_x=vrp_max_x,
                    vrp_min_y=vrp_min_y,
                    vrp_max_y=vrp_max_y,
                    depth_offset=depth_offset,
                )
            )

    return BackgroundHeader(
        tiles_size=tiles_size,
        depth_shift=depth_shift,
        anim_count=anim_count,
        overlay_count=overlay_count,
        light_count=light_count,
        camera_count=camera_count,
        overlays=overlays,
        cameras=cameras,
    )

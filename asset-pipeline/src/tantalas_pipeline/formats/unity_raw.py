from __future__ import annotations

import struct
from dataclasses import dataclass

UNITY_RAW_MAGIC = b"UnityRaw"
UNITY_RAW_SERIALIZED_OFFSET = 0x70
UNITY_FORMAT_5X = 0x0F

CLASS_ID_TEXTURE_2D = 28
CLASS_ID_TEXT_ASSET = 49
CLASS_ID_ASSET_BUNDLE = 142


@dataclass(frozen=True)
class UnityAssetObject:
    path_id: int
    byte_start: int
    byte_size: int
    type_id: int
    class_id: int
    flags: int


@dataclass(frozen=True)
class UnityRawArchive:
    is_unity_raw: bool
    serialized_offset: int
    unity_version: str
    data_offset: int
    has_type_trees: bool
    objects: list[UnityAssetObject]

    def find_by_path_id(self, path_id: int) -> UnityAssetObject | None:
        for obj in self.objects:
            if obj.path_id == path_id:
                return obj
        return None

    def objects_by_class(self, class_id: int) -> list[UnityAssetObject]:
        return [obj for obj in self.objects if obj.class_id == class_id]

    def object_slice(self, buffer: bytes, obj: UnityAssetObject) -> memoryview:
        start = self.serialized_offset + self.data_offset + obj.byte_start
        end = start + obj.byte_size
        if start < 0 or end > len(buffer):
            raise ValueError(
                f"Object path_id={obj.path_id} slice [{start}, {end}) out of bounds ({len(buffer)})"
            )
        return memoryview(buffer)[start:end]


def _align4(offset: int) -> int:
    return (offset + 3) & ~3


def parse_unity_archive(buffer: bytes) -> UnityRawArchive:
    """Parse Steam FFIX Unity 5.2 `UnityRaw` (`p0data*.bin`) or bare format-15 `.assets` header."""
    is_unity_raw = buffer.startswith(UNITY_RAW_MAGIC)
    base = UNITY_RAW_SERIALIZED_OFFSET if is_unity_raw else 0

    if base + 20 > len(buffer):
        raise ValueError(f"Buffer too small ({len(buffer)} bytes) for Unity serialized header")

    _meta_size, _file_size, version, data_offset, _reserved = struct.unpack_from(
        ">5I", buffer, base
    )
    if version != UNITY_FORMAT_5X:
        raise ValueError(
            f"Unsupported Unity serialized format version {version}; expected {UNITY_FORMAT_5X}"
        )

    pos = base + 20
    nul = buffer.find(b"\x00", pos, min(len(buffer), pos + 32))
    if nul == -1:
        raise ValueError("Unterminated Unity version string in archive header")
    unity_version = buffer[pos:nul].decode("ascii", errors="replace")
    pos = nul + 1

    if pos + 9 > len(buffer):
        raise ValueError("Truncated Unity archive platform/type-tree header")

    _target_platform, has_type_trees, type_count = struct.unpack_from("<IBI", buffer, pos)
    pos += 9

    if has_type_trees != 0:
        raise NotImplementedError(
            "TypeTree-enabled Unity archives are not yet implemented; "
            "base Steam FFIX archives have has_type_trees == 0"
        )

    for _ in range(type_count):
        if pos + 4 > len(buffer):
            raise ValueError("Truncated type table entry")
        (class_id,) = struct.unpack_from("<i", buffer, pos)
        pos += 4
        # Script types (class_id < 0) carry a 32-byte hash (script + type), others 16-byte hash.
        hash_size = 32 if class_id < 0 else 16
        if pos + hash_size > len(buffer):
            raise ValueError("Truncated type hash in type table")
        pos += hash_size

    if pos + 4 > len(buffer):
        raise ValueError("Truncated object count in Unity archive")
    (obj_count,) = struct.unpack_from("<I", buffer, pos)
    pos += 4
    pos = _align4(pos)

    if pos + obj_count * 28 > len(buffer):
        raise ValueError("Truncated object table in Unity archive")

    objects: list[UnityAssetObject] = []
    for _ in range(obj_count):
        path_id, byte_start, byte_size, type_id, class_id, _is_destroyed, flags = (
            struct.unpack_from("<qIIiHHI", buffer, pos)
        )
        pos += 28
        objects.append(
            UnityAssetObject(
                path_id=path_id,
                byte_start=byte_start,
                byte_size=byte_size,
                type_id=type_id,
                class_id=class_id,
                flags=flags,
            )
        )

    return UnityRawArchive(
        is_unity_raw=is_unity_raw,
        serialized_offset=base,
        unity_version=unity_version,
        data_offset=data_offset,
        has_type_trees=bool(has_type_trees),
        objects=objects,
    )


def extract_text_asset(
    archive: UnityRawArchive, buffer: bytes, obj: UnityAssetObject
) -> tuple[str, bytes]:
    """Extract `(asset_name, raw_bytes)` from a Unity 5.2 `TextAsset` (ClassID 49)."""
    if obj.class_id != CLASS_ID_TEXT_ASSET:
        raise ValueError(f"Expected TextAsset (ClassID {CLASS_ID_TEXT_ASSET}), got {obj.class_id}")

    view = archive.object_slice(buffer, obj)
    if len(view) < 8:
        raise ValueError("Truncated TextAsset header")

    (name_len,) = struct.unpack_from("<I", view, 0)
    pos = 4
    if pos + name_len > len(view):
        raise ValueError("Truncated TextAsset name")
    name = bytes(view[pos : pos + name_len]).decode("utf-8", errors="replace")
    pos = _align4(pos + name_len)

    if pos + 4 > len(view):
        raise ValueError("Truncated TextAsset payload length")
    (payload_len,) = struct.unpack_from("<I", view, pos)
    pos += 4

    if pos + payload_len > len(view):
        raise ValueError(
            f"Truncated TextAsset payload for '{name}': expected {payload_len} bytes, "
            f"got {len(view) - pos}"
        )
    return name, bytes(view[pos : pos + payload_len])

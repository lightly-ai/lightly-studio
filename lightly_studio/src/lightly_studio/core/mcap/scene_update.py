"""Reading cuboids and frame tags from decoded SceneUpdate messages."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from lightly_studio.core.mcap import capture_time, message_fields, scene_update_schema
from lightly_studio.core.mcap.errors import McapAccessError
from lightly_studio.core.mcap.type_definitions import CuboidLabel, FrameTags, SceneUpdateLabels

FRAME_ENTITY_ID = "frame"

_ENTITY_LIFETIME = {"sec": 0, "nanosec": 150_000_000}

_ENTITIES_FIELDS = ("entities",)
_ID_FIELDS = ("id",)
_TIMESTAMP_FIELDS = ("timestamp",)
_FRAME_ID_FIELDS = ("frame_id",)
_METADATA_FIELDS = ("metadata",)
_CUBES_FIELDS = ("cubes",)
_POSE_FIELDS = ("pose",)
_POSITION_FIELDS = ("position",)
_ORIENTATION_FIELDS = ("orientation",)
_SIZE_FIELDS = ("size",)
_KEY_FIELDS = ("key",)
_VALUE_FIELDS = ("value",)
_SEC_FIELDS = ("sec", "seconds")
_NSEC_FIELDS = ("nsec", "nanosec", "nanoseconds")

_CLASS_KEY = "class"
_TRACK_ID_KEY = "track_id"
# Prediction topics write the track id under this key.
_TRACK_KEY = "track"
_PARENT_TRACK_ID_KEY = "parent_track_id"
_INTERPOLATED_KEY = "interpolated"
_NOTE_KEY = "note"
_ATTRIBUTE_KEY_PREFIX = "attribute."


def from_decoded_message(decoded_message: Any) -> SceneUpdateLabels:
    """Extracts cuboids and frame tags from a decoded SceneUpdate message.

    Reads `foxglove_msgs/msg/SceneUpdate` and JSON dicts that use the same field
    names. `deletions` are ignored. An entity whose `id` is `frame` is tags, not
    a box.

    Args:
        decoded_message: A decoded SceneUpdate message.

    Returns:
        The cuboids and optional frame tags of the message.

    Raises:
        McapAccessError: If an entity is missing required fields, or if a cuboid
            has a non-positive size, a zero quaternion, an attribute without a name
            or a value, or the same attribute twice.
    """
    entities = message_fields.get_field(decoded_message, _ENTITIES_FIELDS) or ()
    cuboids: list[CuboidLabel] = []
    frame_tags: FrameTags | None = None
    for entity in entities:
        if _entity_id(entity) == FRAME_ENTITY_ID:
            if frame_tags is not None:
                raise McapAccessError("SceneUpdate has multiple frame entities.")
            frame_tags = _frame_tags(entity)
            continue
        cuboids.append(_cuboid(entity))
    return SceneUpdateLabels(cuboids=tuple(cuboids), frame_tags=frame_tags)


def to_message(labels: SceneUpdateLabels, frame_id: str) -> dict[str, Any]:
    """Builds a `foxglove_msgs/msg/SceneUpdate` ROS2-dict message from decoded labels.

    The reverse of `from_decoded_message`. `deletions` is always empty.

    Args:
        labels: The cuboids and optional frame tags to encode.
        frame_id: The coordinate frame of every entity. Replaces each cuboid's own
            `CuboidLabel.frame_id`.

    Returns:
        A dict shaped like the decoded ROS2 message, ready for `serialize_dynamic`.
    """
    entities = [_cuboid_entity(cuboid=cuboid, frame_id=frame_id) for cuboid in labels.cuboids]
    if labels.frame_tags is not None:
        entities.append(_frame_tags_entity(frame_tags=labels.frame_tags, frame_id=frame_id))
    return {"deletions": [], "entities": entities}


def _cuboid_entity(cuboid: CuboidLabel, frame_id: str) -> dict[str, Any]:
    """Returns the SceneEntity dict of a single cuboid."""
    return {
        "timestamp": _time(timestamp_ns=cuboid.timestamp_ns),
        "frame_id": frame_id,
        "id": f"{cuboid.class_name}_{cuboid.track_id}",
        "lifetime": _ENTITY_LIFETIME,
        "frame_locked": False,
        "metadata": [
            {"key": _CLASS_KEY, "value": cuboid.class_name},
            {"key": _TRACK_ID_KEY, "value": _optional_str(cuboid.track_id)},
            {"key": _PARENT_TRACK_ID_KEY, "value": _optional_str(cuboid.parent_track_id)},
            {"key": _INTERPOLATED_KEY, "value": "true" if cuboid.interpolated else "false"},
            *(
                {"key": f"{_ATTRIBUTE_KEY_PREFIX}{name}", "value": value}
                for name, value in cuboid.attributes
            ),
        ],
        "arrows": [],
        "cubes": [_cube(cuboid=cuboid)],
        "spheres": [],
        "cylinders": [],
        "lines": [],
        "triangles": [],
        "texts": [],
        "models": [],
    }


def _cube(cuboid: CuboidLabel) -> dict[str, Any]:
    """Returns the single CubePrimitive dict of a cuboid."""
    red, green, blue, alpha = scene_update_schema.class_color(class_name=cuboid.class_name)
    x, y, z = cuboid.position
    quaternion_x, quaternion_y, quaternion_z, quaternion_w = cuboid.rotation
    length, width, height = cuboid.size
    return {
        "pose": {
            "position": {"x": x, "y": y, "z": z},
            "orientation": {
                "x": quaternion_x,
                "y": quaternion_y,
                "z": quaternion_z,
                "w": quaternion_w,
            },
        },
        "size": {"x": length, "y": width, "z": height},
        "color": {"r": red, "g": green, "b": blue, "a": alpha},
    }


def _frame_tags_entity(frame_tags: FrameTags, frame_id: str) -> dict[str, Any]:
    """Returns the metadata-only `frame` SceneEntity dict for frame-level tags."""
    return {
        "timestamp": _time(timestamp_ns=frame_tags.timestamp_ns),
        "frame_id": frame_id,
        "id": FRAME_ENTITY_ID,
        "lifetime": _ENTITY_LIFETIME,
        "frame_locked": False,
        "metadata": [{"key": tag, "value": "true"} for tag in sorted(frame_tags.tags)],
        "arrows": [],
        "cubes": [],
        "spheres": [],
        "cylinders": [],
        "lines": [],
        "triangles": [],
        "texts": [],
        "models": [],
    }


def _optional_str(value: int | None) -> str:
    """Returns the metadata value of an optional integer. `None` is the empty string."""
    return "" if value is None else str(value)


def _time(timestamp_ns: int) -> dict[str, int]:
    """Returns a Time dict for a nanosecond timestamp."""
    return {
        "sec": timestamp_ns // capture_time.NANOSECONDS_PER_SECOND,
        "nanosec": timestamp_ns % capture_time.NANOSECONDS_PER_SECOND,
    }


def _cuboid(entity: Any) -> CuboidLabel:
    """Returns the cuboid described by a SceneEntity."""
    entries = _metadata_entries(entity=entity)
    metadata = _metadata_with_values(entries=entries)
    cube = _first_cube(entity)
    pose = message_fields.require_field(cube, _POSE_FIELDS)
    position = _xyz(message_fields.require_field(pose, _POSITION_FIELDS))
    rotation = _quaternion(message_fields.require_field(pose, _ORIENTATION_FIELDS))
    size = _xyz(message_fields.require_field(cube, _SIZE_FIELDS))
    if not all(math.isfinite(value) for value in (*position, *rotation, *size)):
        raise McapAccessError("Cuboid pose and size must be finite.")
    if any(extent <= 0 for extent in size):
        raise McapAccessError("Cuboid size must be positive.")
    return CuboidLabel(
        timestamp_ns=_timestamp_ns(message_fields.require_field(entity, _TIMESTAMP_FIELDS)),
        frame_id=str(message_fields.require_field(entity, _FRAME_ID_FIELDS)),
        class_name=_require_metadata(metadata, _CLASS_KEY),
        track_id=_track_id(metadata=metadata),
        parent_track_id=_optional_int(metadata.get(_PARENT_TRACK_ID_KEY)),
        interpolated=_parse_bool(metadata.get(_INTERPOLATED_KEY)),
        position=position,
        rotation=rotation,
        size=size,
        attributes=_attributes(entries=entries),
    )


def _frame_tags(entity: Any) -> FrameTags:
    """Returns the frame-level tags of the metadata-only `frame` entity."""
    metadata = _metadata_with_values(entries=_metadata_entries(entity=entity))
    note = metadata.pop(_NOTE_KEY, None)
    tags = tuple(sorted(key for key, value in metadata.items() if _parse_bool(value, key)))
    return FrameTags(
        timestamp_ns=_timestamp_ns(message_fields.require_field(entity, _TIMESTAMP_FIELDS)),
        tags=tags,
        note=None if note is None or str(note) == "" else str(note),
    )


def _entity_id(entity: Any) -> str:
    """Returns the SceneEntity id."""
    return str(message_fields.require_field(entity, _ID_FIELDS))


def _first_cube(entity: Any) -> Any:
    """Returns the only CubePrimitive of a SceneEntity."""
    cubes = message_fields.get_field(entity, _CUBES_FIELDS) or ()
    if not cubes:
        raise McapAccessError("SceneEntity has no cube primitive.")
    if len(cubes) > 1:
        raise McapAccessError("SceneEntity has multiple cube primitives.")
    return cubes[0]


def _metadata_entries(entity: Any) -> list[tuple[str, str | None]]:
    """Returns SceneEntity metadata as (key, value) pairs in file order.

    The value is `None` if the entry has no value. An entry without a key is ignored.
    """
    entries = message_fields.get_field(entity, _METADATA_FIELDS) or ()
    if isinstance(entries, Mapping):
        pairs = list(entries.items())
    else:
        pairs = [
            (
                message_fields.get_field(entry, _KEY_FIELDS),
                message_fields.get_field(entry, _VALUE_FIELDS),
            )
            for entry in entries
        ]
    return [
        (str(key), None if value is None else str(value)) for key, value in pairs if key is not None
    ]


def _metadata_with_values(entries: Sequence[tuple[str, str | None]]) -> dict[str, str]:
    """Returns the metadata by key, without the entries that have no value."""
    return {key: value for key, value in entries if value is not None}


def _attributes(entries: Sequence[tuple[str, str | None]]) -> tuple[tuple[str, str], ...]:
    """Returns the (attribute name, value) pairs of the `attribute.<name>` entries.

    Raises:
        McapAccessError: If an entry has no attribute name or no value, or if two entries
            have the same attribute, ignoring case.
    """
    attributes: list[tuple[str, str]] = []
    seen_names: set[str] = set()
    for key, value in entries:
        if not key.startswith(_ATTRIBUTE_KEY_PREFIX):
            continue
        name = key.removeprefix(_ATTRIBUTE_KEY_PREFIX).strip()
        if not name:
            raise McapAccessError(f"SceneEntity metadata '{key}' has no attribute name.")
        if name.lower() in seen_names:
            raise McapAccessError(f"SceneEntity metadata has the attribute '{name}' twice.")
        if value is None:
            raise McapAccessError(f"SceneEntity metadata: the attribute '{name}' has no value.")
        seen_names.add(name.lower())
        attributes.append((name, value.strip()))
    return tuple(attributes)


def _require_metadata(metadata: Mapping[str, str], key: str) -> str:
    """Returns a required metadata value."""
    value = metadata.get(key)
    if value is None or value == "":
        raise McapAccessError(f"SceneEntity metadata is missing '{key}'.")
    return value


def _track_id(metadata: Mapping[str, str]) -> int | None:
    """Returns the track id from the `track_id` key, or else from the `track` key.

    Returns `None` for an untracked detection that has neither key.
    """
    for key in (_TRACK_ID_KEY, _TRACK_KEY):
        value = metadata.get(key)
        if value is not None and value != "":
            return _parse_int(value, key)
    return None


def _optional_int(value: str | None) -> int | None:
    """Parses an optional integer metadata value."""
    if value is None or value == "":
        return None
    return _parse_int(value, _PARENT_TRACK_ID_KEY)


def _parse_int(value: str, key: str) -> int:
    """Parses an integer metadata value."""
    try:
        return int(value)
    except ValueError as error:
        raise McapAccessError(f"SceneEntity metadata '{key}' is not an integer.") from error


def _parse_bool(value: str | None, key: str = _INTERPOLATED_KEY) -> bool:
    """Parses a boolean metadata value. Missing or empty is false."""
    if value is None or value == "":
        return False
    lowered = value.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise McapAccessError(f"SceneEntity metadata '{key}' must be true or false.")


def _timestamp_ns(timestamp: Any) -> int:
    """Returns a Time message as nanoseconds since the Unix epoch."""
    sec = int(message_fields.require_field(timestamp, _SEC_FIELDS))
    nsec = message_fields.get_field(timestamp, _NSEC_FIELDS)
    return sec * capture_time.NANOSECONDS_PER_SECOND + (0 if nsec is None else int(nsec))


def _xyz(vector: Any) -> tuple[float, float, float]:
    """Returns an (x, y, z) triple from a vector message."""
    return (
        float(message_fields.require_field(vector, ("x",))),
        float(message_fields.require_field(vector, ("y",))),
        float(message_fields.require_field(vector, ("z",))),
    )


def _quaternion(orientation: Any) -> tuple[float, float, float, float]:
    """Returns an (x, y, z, w) quaternion. Rejects the zero quaternion."""
    quaternion = (
        float(message_fields.require_field(orientation, ("x",))),
        float(message_fields.require_field(orientation, ("y",))),
        float(message_fields.require_field(orientation, ("z",))),
        float(message_fields.require_field(orientation, ("w",))),
    )
    if quaternion == (0.0, 0.0, 0.0, 0.0):
        raise McapAccessError("Cuboid quaternion must be non-zero.")
    return quaternion

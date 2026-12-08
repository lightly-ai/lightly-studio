"""Join the line primitives of SceneUpdate topics in a recording to its ticks and persist them.

Each SceneEntity with lines becomes one 3D line annotation, e.g. the bones of a skeleton. An
entity joins the tick whose timestamp equals the entity timestamp.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

import numpy as np
from numpy.typing import NDArray
from scipy.spatial.transform import Rotation

from lightly_studio.core.mcap import add_labels, capture_time, message_fields
from lightly_studio.core.mcap.reader import McapFileReader
from lightly_studio.core.mcap.sequence import McapSequence
from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationType
from lightly_studio.models.annotation.lines_3d import Lines3DCreate, Segment3D
from lightly_studio.transport import active_transport

if TYPE_CHECKING:
    from lightly_studio.core.mcap.mcap_dataset import McapDataset

logger = logging.getLogger(__name__)

# The Foxglove `LinePrimitive` types.
_LINE_STRIP = 0
_LINE_LOOP = 1
_LINE_LIST = 2


@dataclass(frozen=True)
class LinesLabel:
    """The segments of one SceneEntity, in the frame of the entity."""

    timestamp_ns: int
    frame_id: str
    segments: list[Segment3D]


def read_lines(mcap_uri: str, topic: str) -> list[LinesLabel]:
    """Reads the line primitives of every SceneEntity on a SceneUpdate topic.

    Args:
        mcap_uri: The path or URI of the MCAP file.
        topic: The SceneUpdate topic.

    Returns:
        One label per entity that has at least one segment, in file order.

    Raises:
        TopicNotFoundError: If the topic is not in the file.
    """
    with McapFileReader(mcap_uri) as reader:
        return [
            label
            for _, decoded_message in reader.iter_decoded_messages(topic)
            for entity in message_fields.get_field(decoded_message, ("entities",)) or []
            if (label := _lines_label(entity=entity)) is not None
        ]


def add_lines_to_sequence(
    dataset: McapDataset,
    sequence: McapSequence,
    topics_by_label: Mapping[str, str],
    annotation_source: str,
) -> int:
    """Stores the lines of SceneUpdate topics in the recording of a sequence.

    Args:
        dataset: The dataset that holds the sequence.
        sequence: The sequence to store the lines on.
        topics_by_label: The annotation class name and the SceneUpdate topic of each kind
            of lines, e.g. `{"left_hand": "/scene/optim/result/skeleton/lhand"}`.
        annotation_source: The name of the annotation source that stores the lines.

    Returns:
        The number of line annotations that were stored.
    """
    recording = dataset.get_recording(recording_id=sequence.recording_id)
    ticks = add_labels.ticks_by_timestamp(entries=sequence.get_samples())
    label_ids = _label_ids(dataset_id=dataset.dataset_id, label_names=list(topics_by_label))
    annotations: list[AnnotationCreate] = []
    for label_name, topic in topics_by_label.items():
        lines = read_lines(mcap_uri=recording.uri, topic=topic)
        matched = [(ticks[line.timestamp_ns], line) for line in lines if line.timestamp_ns in ticks]
        logger.info(
            "Topic '%s' of '%s': %d of %d line entities match a tick.",
            topic,
            recording.uri,
            len(matched),
            len(lines),
        )
        annotations.extend(
            AnnotationCreate(
                annotation_label_id=label_ids[label_name],
                annotation_type=AnnotationType.LINES_3D,
                parent_sample_id=group_id,
                lines_3d=Lines3DCreate(frame_id=line.frame_id, segments=line.segments),
            )
            for group_id, line in matched
        )
    if annotations:
        active_transport.get_transport().annotations.create(
            parent_collection_id=dataset.group_dataset.collection_id,
            annotations=annotations,
            collection_name=annotation_source,
            covered_sample_ids=[],
        )
    return len(annotations)


def _lines_label(entity: Any) -> LinesLabel | None:
    """Returns the segments of all line primitives of an entity, or `None` if it has none."""
    segments = [
        segment
        for line in message_fields.get_field(entity, ("lines",)) or []
        for segment in _segments(line=line)
    ]
    if not segments:
        return None
    timestamp = message_fields.require_field(entity, ("timestamp",))
    return LinesLabel(
        timestamp_ns=_timestamp_ns(timestamp=timestamp),
        frame_id=str(message_fields.require_field(entity, ("frame_id",))),
        segments=segments,
    )


def _segments(line: Any) -> list[Segment3D]:
    """Returns the segments of a line primitive, with its pose applied to the points."""
    points = _points(line=line)
    line_type = int(message_fields.get_field(line, ("type",)) or _LINE_STRIP)
    if line_type == _LINE_LIST:
        return list(zip(points[0::2], points[1::2]))
    if line_type == _LINE_LOOP and len(points) > 1:
        return list(zip(points, [*points[1:], points[0]]))
    return list(zip(points, points[1:]))


def _points(line: Any) -> list[tuple[float, float, float]]:
    """Returns the points of a line primitive in the frame of its entity.

    The `indices` field, when set, selects and orders the points.
    """
    points = np.array(
        [_xyz(point) for point in message_fields.get_field(line, ("points",)) or []],
        dtype=np.float64,
    ).reshape(-1, 3)
    indices = list(message_fields.get_field(line, ("indices",)) or [])
    if indices:
        points = points[indices]
    pose = message_fields.get_field(line, ("pose",))
    if pose is not None:
        points = _apply_pose(points=points, pose=pose)
    return [(float(x), float(y), float(z)) for x, y, z in points]


def _apply_pose(points: NDArray[np.float64], pose: Any) -> NDArray[np.float64]:
    """Maps points with a pose. An orientation of zero length is the identity."""
    position = np.array(_xyz(message_fields.require_field(pose, ("position",))))
    orientation = message_fields.require_field(pose, ("orientation",))
    quaternion = np.array(
        [*_xyz(orientation), float(message_fields.require_field(orientation, ("w",)))]
    )
    rotated = points
    if np.linalg.norm(quaternion) > 0.0:
        rotated = Rotation.from_quat(quat=quaternion).apply(points)
    result: NDArray[np.float64] = rotated + position
    return result


def _label_ids(dataset_id: UUID, label_names: Sequence[str]) -> dict[str, UUID]:
    """Gets or creates the annotation classes of the line labels."""
    labels = active_transport.get_transport().annotations.get_or_create_labels(
        dataset_id=dataset_id, label_names=list(label_names)
    )
    return {label.annotation_label_name: label.annotation_label_id for label in labels}


def _timestamp_ns(timestamp: Any) -> int:
    """Returns a Time message as nanoseconds."""
    seconds = int(message_fields.require_field(timestamp, ("sec", "seconds")))
    nanoseconds = message_fields.get_field(timestamp, ("nsec", "nanosec", "nanos"))
    return seconds * capture_time.NANOSECONDS_PER_SECOND + int(nanoseconds or 0)


def _xyz(vector: Any) -> tuple[float, float, float]:
    """Returns an (x, y, z) triple from a vector message."""
    return (
        float(message_fields.require_field(vector, ("x",))),
        float(message_fields.require_field(vector, ("y",))),
        float(message_fields.require_field(vector, ("z",))),
    )

"""Load the cuboids of one object track in one sequence and annotation source."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable, Cuboid3DCreate
from lightly_studio.models.annotation.cuboid_interpolation import CuboidInterpolationRange
from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot
from lightly_studio.resolvers import annotation_resolver


@dataclass(frozen=True)
class TrackCuboidRow:
    """A cuboid of the track and the number of its tick."""

    annotation: AnnotationBaseTable
    details: Cuboid3DAnnotationTable
    seq_number: int


def load_track_cuboid_rows(
    session: Session,
    track_id: UUID,
    sequence_id: UUID,
    annotation_source_id: UUID,
    seq_numbers: Sequence[int],
) -> list[TrackCuboidRow]:
    """Return the track's cuboids on all ticks, sorted by tick and then by annotation ID."""
    if not seq_numbers:
        return []
    rows = annotation_resolver.get_track_cuboids_in_sequence(
        session=session,
        object_track_id=track_id,
        seq_number_range=CuboidInterpolationRange(
            sequence_id=sequence_id,
            annotation_source_id=annotation_source_id,
            start_seq_number=min(seq_numbers),
            end_seq_number=max(seq_numbers),
        ),
    )
    return [
        TrackCuboidRow(annotation=annotation, details=details, seq_number=seq_number)
        for annotation, details, seq_number in rows
    ]


def snapshot_of(row: TrackCuboidRow) -> TrackCuboidSnapshot:
    """Return the geometry and the interpolated flag of a cuboid."""
    details = row.details
    return TrackCuboidSnapshot(
        annotation_id=row.annotation.sample_id,
        seq_number=row.seq_number,
        cuboid=Cuboid3DCreate(
            frame_id=details.frame_id,
            px=details.px,
            py=details.py,
            pz=details.pz,
            qx=details.qx,
            qy=details.qy,
            qz=details.qz,
            qw=details.qw,
            sx=details.sx,
            sy=details.sy,
            sz=details.sz,
            interpolated=details.interpolated,
        ),
    )


def write_cuboid(
    session: Session, details: Cuboid3DAnnotationTable, cuboid: Cuboid3DCreate
) -> None:
    """Set all geometry fields and the interpolated flag of a cuboid, without committing."""
    details.frame_id = cuboid.frame_id
    details.px = cuboid.px
    details.py = cuboid.py
    details.pz = cuboid.pz
    details.qx = cuboid.qx
    details.qy = cuboid.qy
    details.qz = cuboid.qz
    details.qw = cuboid.qw
    details.sx = cuboid.sx
    details.sy = cuboid.sy
    details.sz = cuboid.sz
    details.interpolated = cuboid.interpolated
    session.add(details)

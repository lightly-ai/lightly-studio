"""The path parameters of the routes of one object track of an MCAP sequence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Path


@dataclass
class SequenceTrackPath:
    """The dataset, the MCAP sequence and the object track of a route path."""

    dataset_id: Annotated[UUID, Path(title="Dataset ID")]
    sequence_id: Annotated[UUID, Path(title="Sequence ID")]
    track_id: Annotated[UUID, Path(title="Object track ID")]


SequenceTrackPathDep = Annotated[SequenceTrackPath, Depends()]

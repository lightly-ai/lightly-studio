"""Temporal span model.

A temporal span stores start and end times for sample-backed entities. Video
entities use seconds. MCAP sequence entities use integer nanoseconds.
"""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import BigInteger
from sqlalchemy.orm import Mapped
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from lightly_studio.models.sample import SampleTable
else:
    SampleTable = object

MAX_TIME_NS = 2**63 - 1  # The largest value of a signed 64-bit BIGINT column.


class TemporalSpanTable(SQLModel, table=True):
    """Database table model for temporal spans."""

    __tablename__ = "temporal_span"

    sample_id: UUID = Field(foreign_key="sample.sample_id", primary_key=True)

    start_time_s: float | None = None
    end_time_s: float | None = None
    # BigInteger: epoch nanoseconds overflow a 32-bit INTEGER on PostgreSQL.
    start_time_ns: int | None = Field(default=None, sa_type=BigInteger)
    end_time_ns: int | None = Field(default=None, sa_type=BigInteger)

    sample: Mapped["SampleTable"] = Relationship(
        sa_relationship_kwargs={
            "lazy": "select",
            "foreign_keys": "[TemporalSpanTable.sample_id]",
        },
    )


class TemporalSpanView(SQLModel):
    """API response model for temporal spans."""

    start_time_s: float | None = None
    end_time_s: float | None = None
    # Nanosecond values are strings because they exceed the safe integer range of JSON clients.
    start_time_ns: str | None = None
    end_time_ns: str | None = None

    @classmethod
    def from_table(cls, span: TemporalSpanTable) -> "TemporalSpanView":
        """Create the view from a temporal span row."""
        return cls(
            start_time_s=span.start_time_s,
            end_time_s=span.end_time_s,
            start_time_ns=None if span.start_time_ns is None else str(span.start_time_ns),
            end_time_ns=None if span.end_time_ns is None else str(span.end_time_ns),
        )

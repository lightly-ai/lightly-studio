"""This module defines the Sequence model for the application.

A sequence is a sample that puts other samples in order: every linked sample gets a
``seq_number`` inside the sequence and, optionally, the sensor timestamp it was captured
at. Identity is the sequence sample's ``sample_id``, the same pattern as Group.
"""

from uuid import UUID

from sqlalchemy import BigInteger, UniqueConstraint
from sqlmodel import Field, SQLModel


class SequenceTable(SQLModel, table=True):
    """This class defines the Sequence model."""

    __tablename__ = "sequence"
    sample_id: UUID = Field(foreign_key="sample.sample_id", primary_key=True)


class SampleSequenceLinkCreate(SQLModel):
    """Input model for putting one sample in a slot of a sequence.

    The sequence is named once per call, so it is not repeated on every link.
    """

    model_config = {"extra": "forbid"}

    sample_id: UUID
    seq_number: int
    timestamp_ns: int | None = None


class SampleSequenceLinkAddRequest(SQLModel):
    """Request body to put samples in the slots of a sequence."""

    model_config = {"extra": "forbid"}

    links: list[SampleSequenceLinkCreate]
    """The samples to put in the sequence and the slot of each."""


class SampleSequenceLinkView(SQLModel):
    """One slot of a sequence and the sample in it.

    Attributes:
        sample_id: The ID of the sample in the slot, not of the sequence.
        seq_number: The position of the slot in the sequence.
        timestamp_ns: The capture time in nanoseconds. None if it is not known.
    """

    sample_id: UUID
    seq_number: int
    timestamp_ns: int | None


class SampleSequenceLinkTable(SQLModel, table=True):
    """Model to define the ordered links between a Sequence and Samples One-to-Many."""

    __tablename__ = "sample_sequence_link"
    __table_args__ = (
        UniqueConstraint("sequence_sample_id", "seq_number", name="unique_seq_number_per_sequence"),
    )
    # Primary key, so a sample sits in at most one slot of at most one sequence.
    sample_id: UUID = Field(foreign_key="sample.sample_id", primary_key=True)
    sequence_sample_id: UUID = Field(foreign_key="sequence.sample_id", index=True)
    seq_number: int
    # BigInteger: epoch nanoseconds overflow a 32-bit INTEGER on PostgreSQL.
    timestamp_ns: int | None = Field(default=None, sa_type=BigInteger)

from __future__ import annotations

import io
from uuid import UUID

import pyarrow as pa
import pytest

from lightly_studio.metadata import metadata_arrow
from lightly_studio.metadata.gps_coordinate import GPSCoordinate
from lightly_studio.models.sample_query import MetadataRecord


def test_write_batches__read_batches() -> None:
    batches = [
        {
            UUID(int=2): MetadataRecord(data={"weather": "sunny", "count": 1}),
            UUID(int=1): MetadataRecord(
                data={"gps": {"lat": 1.0, "lon": 2.0}},
                metadata_schema={"gps": "gps_coordinate"},
            ),
        },
        {UUID(int=3): MetadataRecord(data={"score": 0.5, "tags": ["a", "b"]})},
    ]

    parts = list(metadata_arrow.write_batches(batches=batches))
    content = b"".join(parts)
    metadata = metadata_arrow.read_batches(source=io.BytesIO(content))

    # One part for each batch and one part for the end of the stream.
    assert len(parts) == 3
    table = pa.ipc.open_stream(content).read_all()
    assert table.column("metadata")[1].as_py() == (
        '{"data":{"gps":{"lat":1.0,"lon":2.0}},"metadata_schema":{"gps":"gps_coordinate"}}'
    )
    assert list(metadata) == [UUID(int=2), UUID(int=1), UUID(int=3)]
    assert metadata[UUID(int=2)] == {"weather": "sunny", "count": 1}
    assert metadata[UUID(int=3)] == {"score": 0.5, "tags": ["a", "b"]}
    gps = metadata[UUID(int=1)]["gps"]
    assert isinstance(gps, GPSCoordinate)
    assert gps.as_dict() == {"lat": 1.0, "lon": 2.0}


def test_write_batches__read_batches__no_batches() -> None:
    content = b"".join(metadata_arrow.write_batches(batches=[]))

    assert metadata_arrow.read_batches(source=io.BytesIO(content)) == {}


def test_read_batches__other_schema() -> None:
    table = pa.table({"sample_id": [str(UUID(int=1))], "vector": [1.0]})
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)

    with pytest.raises(ValueError, match=r"columns `sample_id` \(string\) and `metadata`"):
        metadata_arrow.read_batches(source=io.BytesIO(sink.getvalue().to_pybytes()))

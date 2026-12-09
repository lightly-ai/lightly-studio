"""The Arrow stream that downloads the metadata of samples in the v1 API.

The stream has the columns `sample_id`, a UUID string, and `metadata`, the JSON of a
`MetadataRecord`. The JSON keeps the type of a complex value, for example a GPS coordinate.
"""

from __future__ import annotations

import io
from collections.abc import Iterable, Iterator, Mapping
from typing import Any, BinaryIO
from uuid import UUID

import pyarrow as pa

from lightly_studio.models.sample_query import MetadataRecord

MEDIA_TYPE = "application/vnd.apache.arrow.stream"
_SCHEMA = pa.schema([("sample_id", pa.string()), ("metadata", pa.string())])


def write_batches(batches: Iterable[Mapping[UUID, MetadataRecord]]) -> Iterator[bytes]:
    """Write batches of sample IDs and their metadata to an Arrow stream.

    Each batch is one record batch. The bytes come out after each batch, so a response can
    stream them without the full stream in memory.
    """
    sink = io.BytesIO()
    with pa.ipc.new_stream(sink, _SCHEMA) as writer:
        for batch in batches:
            writer.write_batch(_record_batch(metadata_by_sample_id=batch))
            yield sink.getvalue()
            sink.seek(0)
            sink.truncate()
    yield sink.getvalue()


def read_batches(source: BinaryIO) -> dict[UUID, dict[str, Any]]:
    """Read sample IDs and their metadata from an Arrow stream, one record batch at a time.

    Returns:
        The metadata values for each sample ID, in the order of the stream. A value of a complex
        type, for example `GPSCoordinate`, is an object of that type. NaN and infinity come back
        as None, because pydantic writes them as JSON null. The remote `samples:query` does the
        same.

    Raises:
        ValueError: If the stream does not have the columns `sample_id` and `metadata` as
            strings.
    """
    reader = pa.ipc.open_stream(source)
    if not reader.schema.equals(_SCHEMA):
        raise ValueError(
            "The Arrow stream must have the columns `sample_id` (string) and `metadata` (string)."
        )
    metadata: dict[UUID, dict[str, Any]] = {}
    for batch in reader:
        sample_ids = batch.column("sample_id").to_pylist()
        records = batch.column("metadata").to_pylist()
        for sample_id, record in zip(sample_ids, records):
            metadata[UUID(sample_id)] = MetadataRecord.model_validate_json(record).to_values()
    return metadata


def _record_batch(metadata_by_sample_id: Mapping[UUID, MetadataRecord]) -> pa.RecordBatch:
    sample_ids = [str(sample_id) for sample_id in metadata_by_sample_id]
    records = [record.model_dump_json() for record in metadata_by_sample_id.values()]
    return pa.record_batch(
        [pa.array(sample_ids, type=pa.string()), pa.array(records, type=pa.string())],
        schema=_SCHEMA,
    )

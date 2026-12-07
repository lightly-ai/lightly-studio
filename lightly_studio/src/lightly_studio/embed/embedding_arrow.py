"""The Arrow stream that uploads and downloads the embeddings of samples in the v1 API.

The stream has the columns `sample_id`, a UUID string, and `vector`, a fixed-size list of
float32 values with one value for each dimension.
"""

from __future__ import annotations

import io
from collections.abc import Iterable, Iterator, Sequence
from typing import BinaryIO
from uuid import UUID

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray

MEDIA_TYPE = "application/vnd.apache.arrow.stream"
# The client splits an upload into streams of at most this many samples.
MAX_SAMPLES_PER_STREAM = 10_000
_READ_ERRORS = (pa.ArrowInvalid, pa.ArrowNotImplementedError, pa.ArrowTypeError, OSError)
_END_OF_STREAM_MARKER = b"\xff\xff\xff\xff\x00\x00\x00\x00"


def write_stream(sample_ids: Sequence[UUID], embeddings: NDArray[np.float32]) -> bytes:
    """Write sample IDs and their embeddings to an Arrow stream.

    N is the number of samples and D is the dimension of the embeddings.

    Args:
        sample_ids: The N sample IDs.
        embeddings: The embeddings of shape (N, D).
    """
    parts = write_batches(
        batches=[(sample_ids, embeddings)], embedding_dimension=embeddings.shape[1]
    )
    return b"".join(parts)


def read_stream(content: bytes, embedding_dimension: int) -> tuple[list[UUID], NDArray[np.float32]]:
    """Read sample IDs and their embeddings from an Arrow stream.

    Checks the schema before it reads a batch, and stops at more than
    `MAX_SAMPLES_PER_STREAM` rows.

    N is the number of samples and D is `embedding_dimension`.

    Args:
        content: The Arrow stream.
        embedding_dimension: The dimension D that the `vector` column must have.

    Returns:
        The N sample IDs and the embeddings of shape (N, D) as float32.

    Raises:
        ValueError: If the stream is not valid, does not have the schema for the dimension, has
            more than `MAX_SAMPLES_PER_STREAM` rows, does not end with the end-of-stream marker,
            or has a null value or a sample ID that is not a UUID.
    """
    try:
        reader = pa.ipc.open_stream(content)
        if not _has_schema(schema=reader.schema, embedding_dimension=embedding_dimension):
            raise ValueError(
                "The Arrow stream must have the columns `sample_id` (string) and `vector` "
                f"(fixed-size list of {embedding_dimension} float32 values)."
            )
        batches = []
        row_count = 0
        for batch in reader:
            row_count += batch.num_rows
            if row_count > MAX_SAMPLES_PER_STREAM:
                raise ValueError(
                    f"The Arrow stream must have at most {MAX_SAMPLES_PER_STREAM} rows."
                )
            batches.append(batch)
    except _READ_ERRORS as error:
        raise ValueError("The body is not a valid Arrow stream.") from error
    # PyArrow reads a stream that ends between two batches as complete.
    if not content.endswith(_END_OF_STREAM_MARKER):
        raise ValueError("The Arrow stream must end with the end-of-stream marker.")
    table = pa.Table.from_batches(batches, schema=reader.schema)
    values = table.column("vector").combine_chunks().flatten()
    if any(column.null_count for column in table.columns) or values.null_count:
        raise ValueError("The Arrow stream must not have null values.")
    sample_ids = [UUID(sample_id) for sample_id in table.column("sample_id").to_pylist()]
    return sample_ids, values.to_numpy().reshape(-1, embedding_dimension)


def write_batches(
    batches: Iterable[tuple[Sequence[UUID], NDArray[np.float32]]], embedding_dimension: int
) -> Iterator[bytes]:
    """Write batches of sample IDs and their embeddings to an Arrow stream.

    N is the number of samples in a batch and D is `embedding_dimension`. A batch has N sample
    IDs and embeddings of shape (N, D). Each batch is one record batch. The bytes come out after
    each batch, so a response can stream them without the full stream in memory.
    """
    schema = pa.schema(
        [("sample_id", pa.string()), ("vector", pa.list_(pa.float32(), embedding_dimension))]
    )
    sink = io.BytesIO()
    with pa.ipc.new_stream(sink, schema) as writer:
        for sample_ids, embeddings in batches:
            writer.write_batch(_record_batch(sample_ids=sample_ids, embeddings=embeddings))
            yield sink.getvalue()
            sink.seek(0)
            sink.truncate()
    yield sink.getvalue()


def read_batches(source: BinaryIO) -> tuple[list[UUID], NDArray[np.float32]]:
    """Read sample IDs and their embeddings from an Arrow stream, one record batch at a time.

    The batches are joined at the end, so the read needs about twice the memory of the result.

    N is the number of samples and D is the size of the `vector` column in the schema, so a
    stream without batches gives shape (0, D).

    Returns:
        The N sample IDs and the embeddings of shape (N, D) as float32.

    Raises:
        ValueError: If the stream does not have the columns `sample_id` and `vector` with
            float32 values.
    """
    reader = pa.ipc.open_stream(source)
    schema = reader.schema
    vector_type = schema.field("vector").type if "vector" in schema.names else pa.null()
    embedding_dimension = vector_type.list_size if pa.types.is_fixed_size_list(vector_type) else 0
    if not _has_schema(schema=schema, embedding_dimension=embedding_dimension):
        raise ValueError(
            "The Arrow stream must have the columns `sample_id` (string) and `vector` "
            "(fixed-size list of float32 values)."
        )
    sample_ids: list[UUID] = []
    embeddings = [np.zeros((0, embedding_dimension), dtype=np.float32)]
    for batch in reader:
        sample_ids.extend(UUID(sample_id) for sample_id in batch.column("sample_id").to_pylist())
        values = batch.column("vector").flatten().to_numpy()
        embeddings.append(values.reshape(-1, embedding_dimension))
    return sample_ids, np.concatenate(embeddings)


def _has_schema(schema: pa.Schema, embedding_dimension: int) -> bool:
    if schema.names != ["sample_id", "vector"] or schema.field("sample_id").type != pa.string():
        return False
    vector_type = schema.field("vector").type
    return bool(
        pa.types.is_fixed_size_list(vector_type)
        and vector_type.list_size == embedding_dimension
        and vector_type.value_type == pa.float32()
    )


def _record_batch(sample_ids: Sequence[UUID], embeddings: NDArray[np.float32]) -> pa.RecordBatch:
    vectors = pa.FixedSizeListArray.from_arrays(
        pa.array(embeddings.reshape(-1)), list_size=embeddings.shape[1]
    )
    sample_id_strings = pa.array([str(sample_id) for sample_id in sample_ids], type=pa.string())
    return pa.record_batch([sample_id_strings, vectors], names=["sample_id", "vector"])

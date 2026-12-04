"""The Arrow stream that uploads the embeddings of samples to the v1 API.

The stream has the columns `sample_id`, a UUID string, and `vector`, a fixed-size list of
float32 values with one value for each dimension.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray

MEDIA_TYPE = "application/vnd.apache.arrow.stream"


def write_stream(sample_ids: Sequence[UUID], embeddings: NDArray[np.float32]) -> bytes:
    """Write sample IDs and their embeddings of shape (N, D) to an Arrow stream."""
    vectors = pa.FixedSizeListArray.from_arrays(
        pa.array(embeddings.reshape(-1)), list_size=embeddings.shape[1]
    )
    table = pa.table(
        {
            "sample_id": pa.array([str(sample_id) for sample_id in sample_ids], type=pa.string()),
            "vector": vectors,
        }
    )
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    return bytes(sink.getvalue().to_pybytes())


def read_stream(content: bytes, embedding_dimension: int) -> tuple[list[UUID], NDArray[np.float32]]:
    """Read sample IDs and their embeddings of shape (N, D) from an Arrow stream.

    Raises:
        ValueError: If the stream is not valid, does not have the schema for the dimension, or
            has a null value or a sample ID that is not a UUID.
    """
    table = pa.ipc.open_stream(content).read_all()
    if not table.schema.equals(_schema(embedding_dimension=embedding_dimension)):
        raise ValueError(
            "The Arrow stream must have the columns `sample_id` (string) and `vector` "
            f"(fixed-size list of {embedding_dimension} float32 values)."
        )
    if any(column.null_count for column in table.columns):
        raise ValueError("The Arrow stream must not have null values.")
    sample_ids = [UUID(sample_id) for sample_id in table.column("sample_id").to_pylist()]
    values = table.column("vector").combine_chunks().flatten().to_numpy()
    return sample_ids, values.reshape(-1, embedding_dimension)


def _schema(embedding_dimension: int) -> pa.Schema:
    return pa.schema(
        [("sample_id", pa.string()), ("vector", pa.list_(pa.float32(), embedding_dimension))]
    )

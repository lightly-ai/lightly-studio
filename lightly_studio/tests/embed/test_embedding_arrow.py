from __future__ import annotations

import io
from uuid import UUID

import numpy as np
import pyarrow as pa
import pytest
from pytest_mock import MockerFixture

from lightly_studio.embed import embedding_arrow

_SAMPLE_IDS = [UUID(int=1), UUID(int=2)]


def test_write_stream__read_stream() -> None:
    embeddings = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], dtype=np.float32)

    content = embedding_arrow.write_stream(sample_ids=_SAMPLE_IDS, embeddings=embeddings)
    sample_ids, read_embeddings = embedding_arrow.read_stream(
        content=content, embedding_dimension=3
    )

    assert sample_ids == _SAMPLE_IDS
    assert read_embeddings.dtype == np.float32
    np.testing.assert_array_equal(read_embeddings, embeddings)


def test_write_stream__read_stream__empty() -> None:
    content = embedding_arrow.write_stream(
        sample_ids=[], embeddings=np.zeros((0, 3), dtype=np.float32)
    )
    sample_ids, embeddings = embedding_arrow.read_stream(content=content, embedding_dimension=3)

    assert sample_ids == []
    assert embeddings.shape == (0, 3)


def test_read_stream__other_dimension() -> None:
    content = embedding_arrow.write_stream(
        sample_ids=_SAMPLE_IDS, embeddings=np.zeros((2, 3), dtype=np.float32)
    )

    with pytest.raises(ValueError, match=r"fixed-size list of 4 float32 values"):
        embedding_arrow.read_stream(content=content, embedding_dimension=4)


def test_read_stream__other_columns() -> None:
    content = _table_stream(table=pa.table({"id": [str(UUID(int=1))]}))

    with pytest.raises(ValueError, match=r"must have the columns `sample_id` \(string\)"):
        embedding_arrow.read_stream(content=content, embedding_dimension=1)


def test_read_stream__non_nullable_columns() -> None:
    schema = pa.schema(
        [
            pa.field("sample_id", pa.string(), nullable=False),
            pa.field("vector", pa.list_(pa.float32(), 1), nullable=False),
        ]
    )
    table = pa.table(
        {
            "sample_id": [str(UUID(int=1))],
            "vector": pa.FixedSizeListArray.from_arrays(pa.array([1.0], type=pa.float32()), 1),
        },
        schema=schema,
    )

    sample_ids, embeddings = embedding_arrow.read_stream(
        content=_table_stream(table=table), embedding_dimension=1
    )

    assert sample_ids == [UUID(int=1)]
    np.testing.assert_array_equal(embeddings, np.array([[1.0]], dtype=np.float32))


def test_read_stream__non_nullable_values() -> None:
    vector_type = pa.list_(pa.field("item", pa.float32(), nullable=False), 2)
    table = pa.table(
        {
            "sample_id": [str(UUID(int=1))],
            "vector": pa.FixedSizeListArray.from_arrays(
                pa.array([1.0, 2.0], type=pa.float32()), type=vector_type
            ),
        }
    )

    _, embeddings = embedding_arrow.read_stream(
        content=_table_stream(table=table), embedding_dimension=2
    )

    np.testing.assert_array_equal(embeddings, np.array([[1.0, 2.0]], dtype=np.float32))


def test_read_stream__schema_before_batches() -> None:
    content = embedding_arrow.write_stream(
        sample_ids=_SAMPLE_IDS, embeddings=np.zeros((2, 3), dtype=np.float32)
    )

    with pytest.raises(ValueError, match=r"fixed-size list of 4 float32 values"):
        embedding_arrow.read_stream(content=content[:-10], embedding_dimension=4)


def test_read_stream__too_many_rows(mocker: MockerFixture) -> None:
    mocker.patch.object(embedding_arrow, "MAX_SAMPLES_PER_STREAM", 1)
    content = embedding_arrow.write_stream(
        sample_ids=_SAMPLE_IDS, embeddings=np.ones((2, 3), dtype=np.float32)
    )

    with pytest.raises(ValueError, match=r"must have at most 1 rows\."):
        embedding_arrow.read_stream(content=content, embedding_dimension=3)


def test_read_stream__too_many_rows_across_batches(mocker: MockerFixture) -> None:
    mocker.patch.object(embedding_arrow, "MAX_SAMPLES_PER_STREAM", 1)
    table = pa.table(
        {
            "sample_id": pa.array([str(sample_id) for sample_id in _SAMPLE_IDS]),
            "vector": pa.FixedSizeListArray.from_arrays(pa.array([1.0, 2.0], type=pa.float32()), 1),
        }
    )
    content = _table_stream(table=pa.Table.from_batches(table.to_batches(max_chunksize=1)))

    with pytest.raises(ValueError, match=r"must have at most 1 rows\."):
        embedding_arrow.read_stream(content=content, embedding_dimension=1)


def test_read_stream__null_value() -> None:
    content = _stream(
        sample_ids=pa.array([str(UUID(int=1)), None]),
        vectors=pa.FixedSizeListArray.from_arrays(pa.array([1.0, 2.0], type=pa.float32()), 1),
    )

    with pytest.raises(ValueError, match=r"must not have null values"):
        embedding_arrow.read_stream(content=content, embedding_dimension=1)


def test_read_stream__null_value_in_vector() -> None:
    content = _stream(
        sample_ids=pa.array([str(UUID(int=1))]),
        vectors=pa.FixedSizeListArray.from_arrays(pa.array([1.0, None], type=pa.float32()), 2),
    )

    with pytest.raises(ValueError, match=r"must not have null values"):
        embedding_arrow.read_stream(content=content, embedding_dimension=2)


def test_read_stream__null_vector() -> None:
    content = _stream(
        sample_ids=pa.array([str(UUID(int=1)), str(UUID(int=2))]),
        vectors=pa.array([[1.0], None], type=pa.list_(pa.float32(), 1)),
    )

    with pytest.raises(ValueError, match=r"must not have null values"):
        embedding_arrow.read_stream(content=content, embedding_dimension=1)


def test_read_stream__sample_id_not_uuid() -> None:
    content = _stream(
        sample_ids=pa.array(["cat"]),
        vectors=pa.FixedSizeListArray.from_arrays(pa.array([1.0], type=pa.float32()), 1),
    )

    with pytest.raises(ValueError, match=r"badly formed hexadecimal UUID string"):
        embedding_arrow.read_stream(content=content, embedding_dimension=1)


def test_read_stream__not_arrow() -> None:
    with pytest.raises(ValueError, match=r"The body is not a valid Arrow stream\."):
        embedding_arrow.read_stream(content=b"not arrow", embedding_dimension=1)


def test_read_stream__truncated() -> None:
    content = embedding_arrow.write_stream(
        sample_ids=_SAMPLE_IDS, embeddings=np.zeros((2, 3), dtype=np.float32)
    )

    with pytest.raises(ValueError, match=r"The body is not a valid Arrow stream\."):
        embedding_arrow.read_stream(content=content[:-10], embedding_dimension=3)


def test_read_stream__no_end_of_stream_marker() -> None:
    content = embedding_arrow.write_stream(
        sample_ids=_SAMPLE_IDS, embeddings=np.zeros((2, 3), dtype=np.float32)
    )

    with pytest.raises(ValueError, match=r"must end with the end-of-stream marker"):
        embedding_arrow.read_stream(content=content[:-8], embedding_dimension=3)


@pytest.mark.parametrize(
    "error",
    [pa.ArrowInvalid("bad"), pa.ArrowNotImplementedError("bad"), pa.ArrowTypeError("bad")],
)
def test_read_stream__arrow_error(mocker: MockerFixture, error: pa.ArrowException) -> None:
    mocker.patch.object(pa.ipc, "open_stream", side_effect=error)

    with pytest.raises(ValueError, match=r"The body is not a valid Arrow stream\."):
        embedding_arrow.read_stream(content=b"", embedding_dimension=1)


def test_read_stream__memory_error_propagates(mocker: MockerFixture) -> None:
    mocker.patch.object(pa.ipc, "open_stream", side_effect=pa.ArrowMemoryError("out of memory"))

    with pytest.raises(pa.ArrowMemoryError, match=r"out of memory"):
        embedding_arrow.read_stream(content=b"", embedding_dimension=1)


def test_write_batches__read_batches() -> None:
    batches = [
        (_SAMPLE_IDS, np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)),
        ([UUID(int=3)], np.array([[5.0, 6.0]], dtype=np.float32)),
    ]

    parts = list(embedding_arrow.write_batches(batches=batches, embedding_dimension=2))
    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(b"".join(parts)))

    # One part for each batch and one part for the end of the stream.
    assert len(parts) == 3
    assert pa.ipc.open_stream(b"".join(parts)).read_all().to_batches()[1].num_rows == 1
    assert sample_ids == [UUID(int=1), UUID(int=2), UUID(int=3)]
    assert embeddings.dtype == np.float32
    np.testing.assert_array_equal(embeddings, [[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])


def test_write_batches__read_batches__no_batches() -> None:
    content = b"".join(embedding_arrow.write_batches(batches=[], embedding_dimension=3))

    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(content))

    assert sample_ids == []
    assert embeddings.shape == (0, 3)
    assert embeddings.dtype == np.float32


def test_read_batches__float64_values() -> None:
    content = _stream(
        sample_ids=pa.array([str(UUID(int=1))]),
        vectors=pa.array([[1.0, 2.0]], type=pa.list_(pa.float64(), 2)),
    )

    with pytest.raises(ValueError, match=r"fixed-size list of float32 values"):
        embedding_arrow.read_batches(source=io.BytesIO(content))


def _stream(sample_ids: pa.Array, vectors: pa.Array) -> bytes:
    return _table_stream(table=pa.table({"sample_id": sample_ids, "vector": vectors}))


def _table_stream(table: pa.Table) -> bytes:
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    return bytes(sink.getvalue().to_pybytes())

from __future__ import annotations

from uuid import UUID

import pytest
from pytest_mock import MockerFixture

from lightly_studio.core import sample_writes
from lightly_studio.core.sample_writes import WriteBatch
from lightly_studio.models.caption import CaptionCreate

COLLECTION_ID = UUID("00000000-0000-0000-0000-000000000001")
OTHER_COLLECTION_ID = UUID("00000000-0000-0000-0000-000000000002")
SAMPLE_ID_1 = UUID("00000000-0000-0000-0000-000000000011")
SAMPLE_ID_2 = UUID("00000000-0000-0000-0000-000000000012")
CAPTION_ID = UUID("00000000-0000-0000-0000-000000000021")


class TestWriteBatch:
    def test_send__empty(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        write_batch = WriteBatch()
        write_batch.add_captions(collection_id=COLLECTION_ID, captions=[])
        write_batch.delete_captions(caption_ids=[])

        write_batch.send(transport=transport)

        assert transport.mock_calls == []

    def test_send__tags(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        write_batch = WriteBatch()
        write_batch.add_tag(collection_id=COLLECTION_ID, tag_name="cat", sample_id=SAMPLE_ID_1)
        write_batch.add_tag(collection_id=COLLECTION_ID, tag_name="cat", sample_id=SAMPLE_ID_2)
        write_batch.remove_tag(collection_id=COLLECTION_ID, tag_name="dog", sample_id=SAMPLE_ID_1)
        # The last write for a tag and a sample wins.
        write_batch.remove_tag(collection_id=COLLECTION_ID, tag_name="cat", sample_id=SAMPLE_ID_2)
        write_batch.add_tag(collection_id=COLLECTION_ID, tag_name="dog", sample_id=SAMPLE_ID_1)

        write_batch.send(transport=transport)

        transport.tags.add_to_samples.assert_has_calls(
            [
                mocker.call(collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID_1]),
                mocker.call(collection_id=COLLECTION_ID, tag_name="dog", sample_ids=[SAMPLE_ID_1]),
            ]
        )
        assert transport.tags.add_to_samples.call_count == 2
        transport.tags.remove_from_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID_2]
        )

    def test_send__tags_of_many_samples(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        write_batch = WriteBatch()
        write_batch.add_tag(collection_id=COLLECTION_ID, tag_name="cat", sample_id=SAMPLE_ID_1)
        write_batch.add_tag(collection_id=COLLECTION_ID, tag_name="cat", sample_id=SAMPLE_ID_2)

        write_batch.send(transport=transport)

        transport.tags.add_to_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID_1, SAMPLE_ID_2]
        )

    def test_send__metadata(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        write_batch = WriteBatch()
        write_batch.update_metadata(sample_id=SAMPLE_ID_1, metadata={"a": 1, "b": 2})
        write_batch.update_metadata(sample_id=SAMPLE_ID_2, metadata={"a": 3})
        write_batch.update_metadata(sample_id=SAMPLE_ID_1, metadata={"b": 4})

        write_batch.send(transport=transport)

        transport.metadata.update.assert_called_once_with(
            sample_metadata=[(SAMPLE_ID_1, {"a": 1, "b": 4}), (SAMPLE_ID_2, {"a": 3})]
        )

    def test_send__captions(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        caption_1 = CaptionCreate(parent_sample_id=SAMPLE_ID_1, text="one")
        caption_2 = CaptionCreate(parent_sample_id=SAMPLE_ID_2, text="two")
        caption_3 = CaptionCreate(parent_sample_id=SAMPLE_ID_2, text="three")
        write_batch = WriteBatch()
        write_batch.add_captions(collection_id=COLLECTION_ID, captions=[caption_1])
        write_batch.add_captions(collection_id=OTHER_COLLECTION_ID, captions=[caption_2])
        write_batch.add_captions(collection_id=COLLECTION_ID, captions=[caption_3])
        write_batch.delete_captions(caption_ids=[CAPTION_ID])
        write_batch.delete_captions(caption_ids=[CAPTION_ID])

        write_batch.send(transport=transport)

        transport.captions.delete.assert_called_once_with(caption_ids=[CAPTION_ID])
        transport.captions.add.assert_has_calls(
            [
                mocker.call(parent_collection_id=COLLECTION_ID, captions=[caption_1, caption_3]),
                mocker.call(parent_collection_id=OTHER_COLLECTION_ID, captions=[caption_2]),
            ]
        )
        assert transport.captions.add.call_count == 2

    def test_discard_tags(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        write_batch = WriteBatch()
        write_batch.add_tag(collection_id=COLLECTION_ID, tag_name="cat", sample_id=SAMPLE_ID_1)
        write_batch.add_tag(collection_id=COLLECTION_ID, tag_name="cat", sample_id=SAMPLE_ID_2)

        write_batch.discard_tags(sample_id=SAMPLE_ID_1)
        write_batch.send(transport=transport)

        transport.tags.add_to_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID_2]
        )

    def test_discard_captions(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        caption_1 = CaptionCreate(parent_sample_id=SAMPLE_ID_1, text="one")
        caption_2 = CaptionCreate(parent_sample_id=SAMPLE_ID_2, text="two")
        write_batch = WriteBatch()
        write_batch.add_captions(collection_id=COLLECTION_ID, captions=[caption_1])
        write_batch.add_captions(collection_id=OTHER_COLLECTION_ID, captions=[caption_2])

        write_batch.discard_captions(sample_id=SAMPLE_ID_1)
        write_batch.send(transport=transport)

        transport.captions.add.assert_called_once_with(
            parent_collection_id=OTHER_COLLECTION_ID, captions=[caption_2]
        )


def test_batch(mocker: MockerFixture) -> None:
    transport = mocker.MagicMock()

    with sample_writes.batch(transport=transport) as write_batch:
        _add_tag(write_batch=write_batch, sample_id=SAMPLE_ID_1)
        _add_tag(write_batch=write_batch, sample_id=SAMPLE_ID_2)
        transport.tags.add_to_samples.assert_not_called()

    transport.tags.add_to_samples.assert_called_once_with(
        collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID_1, SAMPLE_ID_2]
    )


def test_batch__nested(mocker: MockerFixture) -> None:
    transport = mocker.MagicMock()

    with sample_writes.batch(transport=transport) as outer_batch:
        _add_tag(write_batch=outer_batch, sample_id=SAMPLE_ID_1)
        with sample_writes.batch(transport=transport) as inner_batch:
            _add_tag(write_batch=inner_batch, sample_id=SAMPLE_ID_2)
        assert inner_batch is outer_batch
        transport.tags.add_to_samples.assert_not_called()

    transport.tags.add_to_samples.assert_called_once_with(
        collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID_1, SAMPLE_ID_2]
    )


def test_batch__exception(mocker: MockerFixture) -> None:
    transport = mocker.MagicMock()

    def write_and_fail() -> None:
        with sample_writes.batch(transport=transport) as write_batch:
            _add_tag(write_batch=write_batch, sample_id=SAMPLE_ID_1)
            raise ValueError("stop")

    with pytest.raises(ValueError, match="stop"):
        write_and_fail()

    assert transport.mock_calls == []
    # The next block starts with an empty batch.
    with sample_writes.batch(transport=transport) as write_batch:
        _add_tag(write_batch=write_batch, sample_id=SAMPLE_ID_2)
    transport.tags.add_to_samples.assert_called_once_with(
        collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID_2]
    )


@pytest.mark.parametrize(
    ("write_count", "warning_count"),
    [(49, 0), (50, 1), (100, 1)],
)
def test_count_single_write(
    caplog: pytest.LogCaptureFixture, write_count: int, warning_count: int
) -> None:
    sample_writes.reset_single_write_count()

    for _ in range(write_count):
        sample_writes.count_single_write()

    assert _batch_warning_count(caplog=caplog) == warning_count


def test_count_single_write__in_batch(
    caplog: pytest.LogCaptureFixture, mocker: MockerFixture
) -> None:
    sample_writes.reset_single_write_count()

    with sample_writes.batch(transport=mocker.MagicMock()):
        for _ in range(50):
            sample_writes.count_single_write()

    assert _batch_warning_count(caplog=caplog) == 0


def test_reset_single_write_count(caplog: pytest.LogCaptureFixture) -> None:
    sample_writes.reset_single_write_count()

    for _ in range(49):
        sample_writes.count_single_write()
    sample_writes.reset_single_write_count()
    for _ in range(49):
        sample_writes.count_single_write()

    assert _batch_warning_count(caplog=caplog) == 0


def _add_tag(write_batch: WriteBatch, sample_id: UUID) -> None:
    write_batch.add_tag(collection_id=COLLECTION_ID, tag_name="cat", sample_id=sample_id)


def _batch_warning_count(caplog: pytest.LogCaptureFixture) -> int:
    return sum("dataset.batch()" in record.message for record in caplog.records)

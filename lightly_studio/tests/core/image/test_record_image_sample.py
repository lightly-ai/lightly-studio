from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import pytest
from pytest_mock import MockerFixture, MockType

from lightly_studio.core.image.record_image_sample import RecordImageSample
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import ImageSampleRecord
from lightly_studio.transport import active_transport

SAMPLE_ID = UUID("00000000-0000-0000-0000-000000000001")
COLLECTION_ID = UUID("00000000-0000-0000-0000-000000000002")
CREATED_AT = datetime(2026, 1, 2, tzinfo=timezone.utc)
WIDTH = 640


class TestRecordImageSample:
    def test_init(self) -> None:
        record = ImageSampleRecord(
            sample_id=SAMPLE_ID,
            collection_id=COLLECTION_ID,
            created_at=CREATED_AT,
            updated_at=CREATED_AT,
            file_name="b.png",
            file_path_abs="/data/b.png",
            width=320,
            height=240,
            tags=["cat"],
        )
        sample = RecordImageSample(record=record)

        assert sample.sample_id == SAMPLE_ID
        assert sample.collection_id == COLLECTION_ID
        assert (sample.file_name, sample.file_path_abs) == ("b.png", "/data/b.png")
        assert (sample.width, sample.height) == (320, 240)
        assert sample.created_at == CREATED_AT
        assert sample.tags == {"cat"}

    def test_init__without_tags(self, mocker: MockerFixture) -> None:
        tag_transport = _patch_tag_transport(mocker=mocker)
        tag_transport.get_names_by_sample_ids.return_value = {SAMPLE_ID: ["cat"]}
        sample = RecordImageSample(record=_record(tags=None))

        assert sample.tags == {"cat"}
        tag_transport.get_names_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_tags__set(self, mocker: MockerFixture) -> None:
        tag_transport = _patch_tag_transport(mocker=mocker)
        tag_transport.get_names_by_sample_ids.return_value = {SAMPLE_ID: ["cat"]}
        sample = RecordImageSample(record=_record(tags=["cat"]))

        sample.tags = ["dog"]

        tag_transport.add_to_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="dog", sample_ids=[SAMPLE_ID]
        )
        tag_transport.remove_from_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID]
        )

    def test_add_tag(self, mocker: MockerFixture) -> None:
        tag_transport = _patch_tag_transport(mocker=mocker)
        sample = RecordImageSample(record=_record(tags=["cat"]))

        sample.add_tag("dog")

        assert sample.tags == {"cat", "dog"}
        tag_transport.add_to_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="dog", sample_ids=[SAMPLE_ID]
        )

    @pytest.mark.parametrize(("is_remote", "warning_count"), [(True, 1), (False, 0)])
    def test_add_tag__many_single_writes(
        self,
        caplog: pytest.LogCaptureFixture,
        mocker: MockerFixture,
        is_remote: bool,
        warning_count: int,
    ) -> None:
        _patch_tag_transport(mocker=mocker)
        mocker.patch.object(active_transport, "is_remote", return_value=is_remote)
        sample = RecordImageSample(record=_record(tags=[]))

        for index in range(50):
            sample.add_tag(f"tag_{index}")

        batch_warnings = [r for r in caplog.records if "dataset.batch()" in r.message]
        assert len(batch_warnings) == warning_count

    def test_remove_tag(self, mocker: MockerFixture) -> None:
        tag_transport = _patch_tag_transport(mocker=mocker)
        sample = RecordImageSample(record=_record(tags=["cat"]))

        sample.remove_tag("cat")

        assert sample.tags == set()
        tag_transport.remove_from_samples.assert_called_once_with(
            collection_id=COLLECTION_ID, tag_name="cat", sample_ids=[SAMPLE_ID]
        )

    def test_add_captions__empty_not_counted(
        self, caplog: pytest.LogCaptureFixture, mocker: MockerFixture
    ) -> None:
        _patch_tag_transport(mocker=mocker)
        mocker.patch.object(active_transport, "is_remote", return_value=True)
        sample = RecordImageSample(record=_record(tags=[]))

        for _ in range(50):
            sample.add_captions(captions=[])

        assert not any("dataset.batch()" in record.message for record in caplog.records)

    def test_annotations(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        transport.annotations.get_by_sample_ids.return_value = []
        mocker.patch.object(active_transport._active, "transport", transport)
        sample = RecordImageSample(record=_record(tags=[]))

        assert sample.annotations == []
        transport.annotations.get_by_sample_ids.assert_called_once_with(sample_ids=[SAMPLE_ID])

    def test_set_field(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        mocker.patch.object(active_transport._active, "transport", transport)
        sample = RecordImageSample(record=_record(tags=[]))

        sample.width = 10

        assert sample.width == 10
        transport.samples.update_fields.assert_called_once_with(
            sample_type=SampleType.IMAGE, sample_fields=[(SAMPLE_ID, {"width": 10})]
        )

    def test_set_field__not_supported(self, mocker: MockerFixture) -> None:
        transport = mocker.MagicMock()
        transport.samples.update_fields.side_effect = NotImplementedError
        mocker.patch.object(active_transport._active, "transport", transport)
        sample = RecordImageSample(record=_record(tags=[]))

        with pytest.raises(NotImplementedError):
            sample.width = 10
        assert sample.width == WIDTH


def _record(tags: list[str] | None) -> ImageSampleRecord:
    return ImageSampleRecord(
        sample_id=SAMPLE_ID,
        collection_id=COLLECTION_ID,
        created_at=CREATED_AT,
        updated_at=CREATED_AT,
        file_name="a.png",
        file_path_abs="/data/a.png",
        width=WIDTH,
        height=480,
        tags=tags,
    )


def _patch_tag_transport(mocker: MockerFixture) -> MockType:
    tag_transport: MockType = mocker.MagicMock()
    transport = mocker.MagicMock(tags=tag_transport)
    mocker.patch.object(active_transport._active, "transport", transport)
    return tag_transport

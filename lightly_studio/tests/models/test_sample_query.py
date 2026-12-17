from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from lightly_studio.models.query_expr import FieldRef
from lightly_studio.models.sample_query import (
    AnySampleRecord,
    EvaluationMetricSortKey,
    GroupSampleRecord,
    ImageSampleRecord,
    McapSampleRecord,
    SampleBatchGetResponse,
    SampleQueryRequest,
    SampleRecord,
    SortKey,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.sort_direction import SortDirection

TIME = datetime(2026, 1, 1, tzinfo=timezone.utc)
BASE = SampleRecord(
    sample_id=UUID(int=1), collection_id=UUID(int=2), created_at=TIME, updated_at=TIME
).model_dump()
VIDEO = VideoSampleRecord(
    **BASE, file_name="v.mp4", file_path_abs="/v.mp4", width=64, height=48, duration_s=2.0, fps=25.0
)


class TestSampleQueryRequest:
    def test_validate_offset(self) -> None:
        assert SampleQueryRequest(offset=5).offset == 5
        assert SampleQueryRequest(cursor="abc").cursor == "abc"

    def test_validate_offset__with_cursor__raises(self) -> None:
        with pytest.raises(ValidationError, match="only on the first page"):
            SampleQueryRequest(cursor="abc", offset=5)

    @pytest.mark.parametrize("limit", [0, 1001])
    def test_limit__out_of_range__raises(self, limit: int) -> None:
        with pytest.raises(ValidationError):
            SampleQueryRequest(limit=limit)

    def test_sort(self) -> None:
        request = SampleQueryRequest.model_validate(
            {
                "sort": [
                    {"field": {"table": "image", "name": "width"}},
                    {"run_name": "run", "metric_name": "miou", "direction": "desc"},
                ]
            }
        )

        assert request.sort == [
            SortKey(field=FieldRef(table="image", name="width")),
            EvaluationMetricSortKey(
                run_name="run", metric_name="miou", direction=SortDirection.desc
            ),
        ]

    def test_sort__field_and_metric_in_one_key__raises(self) -> None:
        with pytest.raises(ValidationError):
            SampleQueryRequest.model_validate(
                {
                    "sort": [
                        {
                            "field": {"table": "image", "name": "width"},
                            "run_name": "run",
                            "metric_name": "miou",
                        }
                    ]
                }
            )


class TestSampleBatchGetResponse:
    @pytest.mark.parametrize(
        "record",
        [
            ImageSampleRecord(
                **BASE, file_name="a.png", file_path_abs="/a.png", width=64, height=48
            ),
            VIDEO,
            VideoFrameSampleRecord(
                **BASE,
                frame_number=3,
                frame_timestamp_s=0.12,
                frame_timestamp_pts=3,
                rotation_deg=90,
                video=VIDEO,
            ),
            GroupSampleRecord(**BASE),
            McapSampleRecord(**BASE, channel_id=1, log_time_ns=10, capture_timestamp_ns=9),
        ],
    )
    def test_round_trip(self, record: AnySampleRecord) -> None:
        response = SampleBatchGetResponse(samples=[record])

        parsed = SampleBatchGetResponse.model_validate(response.model_dump(mode="json"))

        assert [type(sample) for sample in parsed.samples] == [type(record)]
        assert parsed == response

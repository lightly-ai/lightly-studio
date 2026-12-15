from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.core.dataset_query import ImageSampleField
from lightly_studio.core.image.image_dataset import ImageDataset
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.transport import active_transport
from lightly_studio.transport.local.local_compute_transport import LocalComputeTransport
from lightly_studio.validation import run_validation
from tests.api.routes.api.evaluation import helpers as evaluation_helpers

# Each box spans x from 50 to 70, so it is out of bounds only in the image of width 60. It spans
# y from 0 to 10, inside the image height of 1080 that the helper sets.
IMAGE_WIDTHS = (60, 100)
ANNOTATION_BOX = {"x": 50, "y": 0, "width": 20, "height": 10}


class TestImageDataset:
    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.remote_unsupported(reason="Validating annotations over HTTP is not supported yet.")
    def test_validate_annotations__both_transports(self, db_session: Session) -> None:
        collection = evaluation_helpers.create_dataset_with_annotations(
            db_session=db_session,
            image_widths=IMAGE_WIDTHS,
            annotation_data=ANNOTATION_BOX,
        )
        dataset = ImageDataset.load(name=collection.name)

        all_report = dataset.validate_annotations(annotation_source="pred")
        wide_report = dataset.validate_annotations(
            annotation_source="pred", query=dataset.match(ImageSampleField.width > 80)
        )

        assert all_report.degenerate_boxes == []
        assert len(all_report.out_of_bounds_boxes) == 1
        assert wide_report.out_of_bounds_boxes == []

    @pytest.mark.usefixtures("patch_collection")
    def test_validate_annotations__sliced_query(self, mocker: MockerFixture) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        transport = mocker.patch.object(active_transport, "get_transport").return_value

        report = dataset.validate_annotations(
            annotation_source="pred", query=dataset.match(ImageSampleField.width > 10)[1:3]
        )

        transport.compute.validate_annotations.assert_called_once_with(
            collection_id=dataset.collection_id,
            request=SampleQueryRequest(
                query_expr=QueryExpr(
                    match_expr=IntegerExpr(
                        field=FieldRef(table="image", name="width"),
                        operator=OrdinalComparisonOperator.GT,
                        value=10,
                    )
                ),
                offset=1,
            ),
            limit=2,
            annotation_source="pred",
        )
        assert report == transport.compute.validate_annotations.return_value

    @pytest.mark.usefixtures("patch_collection")
    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    def test_validate_annotations__unsupported_query(self, mocker: MockerFixture) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        validate_locally = mocker.patch.object(run_validation, "validate_object_detection")
        transport_validate = mocker.spy(LocalComputeTransport, "validate_annotations")

        report = dataset.validate_annotations(
            annotation_source="pred",
            query=dataset.query().filter_by_sample_ids(select(SampleTable.sample_id)),
        )

        validate_locally.assert_called_once_with(
            session=mocker.ANY,
            collection_id=dataset.collection_id,
            annotation_source="pred",
            sample_ids=[],
        )
        assert report == validate_locally.return_value
        transport_validate.assert_not_called()

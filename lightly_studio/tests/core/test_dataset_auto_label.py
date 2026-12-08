from __future__ import annotations

import numpy as np
import pytest
from pytest_mock import MockerFixture

from lightly_studio import ImageDataset
from lightly_studio.assisted_labeling import fal_sam3_provider
from lightly_studio.assisted_labeling.provider import Prediction
from lightly_studio.database import db_manager
from lightly_studio.models.auto_label import AutoLabelResult
from tests.helpers_resolvers import ImageStub, create_images
from tests.services.assisted_labeling_service.helpers import StubProvider

WIDTH = 4
HEIGHT = 2


@pytest.mark.usefixtures("patch_collection")
def test_auto_label_with_sam3(mocker: MockerFixture) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    images = create_images(
        db_session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        images=[
            ImageStub(path="a.jpg", width=WIDTH, height=HEIGHT),
            ImageStub(path="b.jpg", width=WIDTH, height=HEIGHT),
        ],
    )
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.bool_)
    mask[0, 0] = True
    mocker.patch.object(
        fal_sam3_provider,
        "get_provider",
        return_value=StubProvider(predictions=[Prediction(mask=mask, score=0.75)]),
    )

    first = dataset.auto_label_with_sam3(prompts=["cat"], sample_ids=[images[0].sample_id])
    second = dataset.auto_label_with_sam3(prompts=["cat"])

    assert first == AutoLabelResult(
        labeled_samples=1, failed_samples=0, skipped_samples=0, created_annotations=1
    )
    assert second == AutoLabelResult(
        labeled_samples=1, failed_samples=0, skipped_samples=1, created_annotations=1
    )
    assert sorted(
        sample.sample_id
        for sample in dataset
        for annotation in sample.annotations
        if annotation.annotation_source == "sam3"
    ) == sorted(image.sample_id for image in images)


@pytest.mark.usefixtures("patch_collection")
def test_auto_label_with_sam3__relabel(mocker: MockerFixture) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    create_images(
        db_session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        images=[ImageStub(path="a.jpg", width=WIDTH, height=HEIGHT)],
    )
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.bool_)
    mask[0, 0] = True
    mocker.patch.object(
        fal_sam3_provider,
        "get_provider",
        return_value=StubProvider(predictions=[Prediction(mask=mask, score=0.75)]),
    )
    dataset.auto_label_with_sam3(prompts=["cat"])

    result = dataset.auto_label_with_sam3(prompts=["cat"], relabel=True)

    assert result == AutoLabelResult(
        labeled_samples=1, failed_samples=0, skipped_samples=0, created_annotations=1
    )
    assert [
        annotation.annotation_source for sample in dataset for annotation in sample.annotations
    ] == ["sam3"]

from __future__ import annotations

import io
import json
import pickle
from pathlib import Path
from random import randint, uniform

import numpy as np
import pytest
from pytest_mock import MockerFixture
from sklearn.utils import validation  # type: ignore[import-untyped]

from lightly_studio.errors import InvalidClassifierFileError
from lightly_studio.few_shot_classifier import random_forest_classifier
from lightly_studio.few_shot_classifier.classifier import AnnotatedEmbedding
from lightly_studio.few_shot_classifier.random_forest_classifier import (
    RandomForest,
    load_random_forest_classifier,
)


class TestRandomForestClassifier:
    """Test the RandomForest classifier."""

    def test_train(self) -> None:
        """Test the train method with valid input."""
        classifier = RandomForest(
            name="classifier_name",
            classes=["0", "1"],
            embedding_model_name="name",
        )
        # Create a list of AnnotatedEmbedding objects
        annotated_embeddings = [
            AnnotatedEmbedding(
                # 512-dimensional embedding
                embedding=np.array([uniform(0.0, 1.0) for _ in range(512)], dtype=np.float32),
                # Binary labels (0 or 1)
                annotation=str(randint(0, 1)),
            )
            for i in range(10)  # Generate 10 samples
        ]
        classifier.train(annotated_embeddings)
        # Check if the model is trained.
        validation.check_is_fitted(classifier._model)

    def test_predict(self) -> None:
        """Test the predict method with valid input."""
        classes = [
            "cat",
            "snake",
            "bird",
            "dog",
        ]
        classifier = RandomForest(
            name="classifier_name",
            classes=classes,
            embedding_model_name="name",
        )
        # Step 1: Define embeddings for training
        annotated_embeddings = [
            AnnotatedEmbedding(
                embedding=np.array([0.1, 0.2], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.11, 0.12], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.12, 0.22], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.91, 0.92], dtype=np.float32),
                annotation="dog",
            ),
            AnnotatedEmbedding(
                embedding=np.array([1.0, 0.92], dtype=np.float32),
                annotation="dog",
            ),
        ]

        classifier.train(annotated_embeddings)

        test_embeddings = [
            np.array([0.15, 0.25], dtype=np.float32),
            np.array([0.99, 0.8], dtype=np.float32),
        ]
        predictions = classifier.predict(test_embeddings)
        assert len(predictions) == len(test_embeddings)

        # Check predicion. First embedding should be "cat" and second "dog".
        assert np.allclose(predictions, [[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]], atol=0.1)
        # Predict with empty input.
        predictions = classifier.predict([])
        assert len(predictions) == 0

    def test_predict__single_class(self) -> None:
        """Test the classify method with valid input."""
        classes = [
            "cat",
        ]
        classifier = RandomForest(
            name="classifier_name",
            classes=classes,
            embedding_model_name="name",
        )
        # Step 1: Define embeddings for training
        annotated_embeddings = [
            AnnotatedEmbedding(
                embedding=np.array([0.1, 0.2], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.11, 0.12], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.12, 0.22], dtype=np.float32),
                annotation="cat",
            ),
        ]

        classifier.train(annotated_embeddings)

        test_embeddings = [
            np.array([0.15, 0.25], dtype=np.float32),
            np.array([0.99, 0.8], dtype=np.float32),
        ]
        predictions = classifier.predict(test_embeddings)
        assert len(predictions) == len(test_embeddings)

        # Check predictions.
        assert np.allclose(predictions, [[1.0], [1.0]], atol=0.1)

    def test_train__no_training_data(self) -> None:
        """Test training with empty data."""
        classifier = RandomForest(
            name="classifier_name",
            classes=["1"],
            embedding_model_name="name",
        )
        with pytest.raises(
            ValueError,
            match=r"annotated_embeddings cannot be empty.",
        ):
            classifier.train([])

    def test_train__invalid_class(self) -> None:
        """Test the train method with invalid class."""
        classes = [
            "cat",
        ]
        classifier = RandomForest(
            name="classifier_name",
            classes=classes,
            embedding_model_name="name",
        )
        # Step 1: Define embeddings for training
        annotated_embeddings = [
            AnnotatedEmbedding(
                embedding=np.array([0.1, 0.2], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.11, 0.12], dtype=np.float32),
                annotation="dog",
            ),
        ]
        with pytest.raises(
            ValueError,
            match=r"Found labels not in predefined classes: {'dog'}",
        ):
            classifier.train(annotated_embeddings)

    def test_init__empty_class_list(self) -> None:
        """Test initialization with empty class list."""
        with pytest.raises(
            ValueError,
            match=r"Class list cannot be empty",
        ):
            RandomForest(
                name="classifier_name",
                classes=[],
                embedding_model_name="name",
            )

    def test_predict__different_input_class_order(self) -> None:
        """Test the order of the output prediction."""
        # Define embeddings for training
        annotated_embeddings = [
            AnnotatedEmbedding(
                embedding=np.array([0.1, 0.2], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.11, 0.12], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.12, 0.22], dtype=np.float32),
                annotation="cat",
            ),
            AnnotatedEmbedding(
                embedding=np.array([0.91, 0.92], dtype=np.float32),
                annotation="dog",
            ),
            AnnotatedEmbedding(
                embedding=np.array([1.0, 0.92], dtype=np.float32),
                annotation="dog",
            ),
        ]
        test_embeddings = [
            np.array([0.15, 0.25], dtype=np.float32),
            np.array([0.99, 0.8], dtype=np.float32),
        ]

        classes = ["cat", "snake", "bird", "dog"]
        classifier = RandomForest(
            name="classifier_name",
            classes=classes,
            embedding_model_name="name",
        )
        classifier.train(annotated_embeddings)
        predictions = classifier.predict(test_embeddings)

        # Check prediction.
        # The first embedding should be classified as "cat" (class index 0),
        # and the second as "dog" (class index 3).
        assert np.allclose(predictions, [[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]], atol=0.1)

        # Change class order.
        classes = ["dog", "snake", "bird", "cat"]
        classifier = RandomForest(
            name="classifier_name",
            classes=classes,
            embedding_model_name="name",
        )
        classifier.train(annotated_embeddings)
        predictions = classifier.predict(test_embeddings)

        # Check prediction. Now imput class order is switched.
        # The first embedding should be classified as "cat" (class index 3),
        # and the second as "dog" (class index 0).
        assert np.allclose(predictions, [[0.0, 0.0, 0.0, 1.0], [1.0, 0.0, 0.0, 0.0]], atol=0.1)

    def test_export__file(self, tmp_path: Path) -> None:
        classifier = _trained_classifier()
        export_path = tmp_path / "classifier.json"

        classifier.export(export_path=export_path)
        loaded_classifier = load_random_forest_classifier(classifier_path=export_path, buffer=None)

        _assert_same_classifier(loaded=loaded_classifier, original=classifier)

    def test_export__buffer(self) -> None:
        classifier = _trained_classifier()
        buffer = io.BytesIO()

        classifier.export(buffer=buffer)
        buffer.seek(0)
        loaded_classifier = load_random_forest_classifier(classifier_path=None, buffer=buffer)

        _assert_same_classifier(loaded=loaded_classifier, original=classifier)

    def test_export__writes_json(self) -> None:
        classifier = RandomForest(name="name", classes=["cat", "dog"], embedding_model_name="model")
        # The values are exact in float32.
        classifier.train(
            annotated_embeddings=[
                AnnotatedEmbedding(
                    embedding=np.array([0.5, 0.25], dtype=np.float32), annotation="dog"
                ),
                AnnotatedEmbedding(
                    embedding=np.array([1.0, 0.75], dtype=np.float32), annotation="cat"
                ),
            ]
        )
        buffer = io.BytesIO()

        classifier.export(buffer=buffer)

        document = json.loads(buffer.getvalue())
        assert document["file_format_version"] == "2.0.0"
        assert document["model_type"] == "RandomForest"
        assert document["class_names"] == ["cat", "dog"]
        assert document["labels"] == [1, 0]
        assert document["embeddings"] == [[0.5, 0.25], [1.0, 0.75]]

    def test_export__not_trained(self) -> None:
        classifier = RandomForest(name="name", classes=["0", "1"], embedding_model_name="model")

        with pytest.raises(ValueError, match="not trained"):
            classifier.export(buffer=io.BytesIO())

    def test_export__too_many_classes(self) -> None:
        classifier = RandomForest(
            name="name", classes=[str(index) for index in range(21)], embedding_model_name="model"
        )
        classifier.train(
            annotated_embeddings=[
                AnnotatedEmbedding(embedding=np.array([0.5], dtype=np.float32), annotation="0"),
                AnnotatedEmbedding(embedding=np.array([1.0], dtype=np.float32), annotation="1"),
            ]
        )

        with pytest.raises(
            InvalidClassifierFileError, match="cannot be saved: class_names"
        ) as exc_info:
            classifier.export(buffer=io.BytesIO())
        # The error reporting sends the chained ValidationError, which contains the input.
        assert exc_info.value.__suppress_context__
        assert exc_info.value.__cause__ is None

    def test_export__duplicate_classes(self) -> None:
        classifier = RandomForest(name="name", classes=["cat", "cat"], embedding_model_name="model")
        classifier.train(
            annotated_embeddings=[
                AnnotatedEmbedding(embedding=np.array([0.5], dtype=np.float32), annotation="cat"),
            ]
        )

        with pytest.raises(InvalidClassifierFileError, match="not unique"):
            classifier.export(buffer=io.BytesIO())

    def test_export__too_large(self, mocker: MockerFixture) -> None:
        mocker.patch.object(random_forest_classifier, "MAX_CLASSIFIER_FILE_BYTES", 10)
        buffer = io.BytesIO()

        with pytest.raises(InvalidClassifierFileError, match="larger than 10 bytes"):
            _trained_classifier().export(buffer=buffer)
        assert buffer.getvalue() == b""

    def test_export__after_load(self) -> None:
        first_export = io.BytesIO()
        _trained_classifier().export(buffer=first_export)
        first_export.seek(0)
        loaded_classifier = load_random_forest_classifier(classifier_path=None, buffer=first_export)

        second_export = io.BytesIO()
        loaded_classifier.export(buffer=second_export)

        first_document = json.loads(first_export.getvalue())
        second_document = json.loads(second_export.getvalue())
        assert second_document["embeddings"] == first_document["embeddings"]
        assert second_document["labels"] == first_document["labels"]


def test_load_random_forest_classifier__pickle_does_not_run_code(tmp_path: Path) -> None:
    marker_path = tmp_path / "marker"

    class _Payload:
        def __reduce__(self) -> tuple[object, tuple[Path]]:
            return (Path.touch, (marker_path,))

    pickle_bytes = pickle.dumps({"model": _Payload()})

    with pytest.raises(InvalidClassifierFileError, match="old format"):
        load_random_forest_classifier(classifier_path=None, buffer=io.BytesIO(pickle_bytes))
    assert not marker_path.exists()


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"file_format_version": "1.1.0"}, id="version"),
        pytest.param({"model_type": "Other"}, id="model_type"),
        pytest.param({"labels": [0, 2]}, id="label_out_of_range"),
        pytest.param({"labels": [0, -1]}, id="negative_label"),
        pytest.param({"labels": [0]}, id="label_count"),
        pytest.param({"embeddings": [[0.1, 0.2], [0.1]]}, id="ragged_rows"),
        pytest.param({"embeddings": [], "labels": []}, id="empty"),
        pytest.param({"embeddings": [[], []]}, id="empty_rows"),
        pytest.param({"class_names": []}, id="no_classes"),
        pytest.param({"class_names": ["0", "0"]}, id="duplicate_classes"),
        pytest.param({"embeddings": [[0.1] * 4_097, [0.1] * 4_097]}, id="row_too_long"),
        pytest.param(
            {"embeddings": [[0.1]] * 5_001, "labels": [0, 1] + [0] * 4_999},
            id="too_many_rows",
        ),
        pytest.param({"class_names": [str(index) for index in range(21)]}, id="too_many_classes"),
        pytest.param({"class_names": ["0", "x" * 257]}, id="class_name_too_long"),
        pytest.param({"name": "x" * 257}, id="name_too_long"),
        pytest.param({"embedding_model_name": "x" * 257}, id="embedding_model_name_too_long"),
    ],
)
def test_load_random_forest_classifier__invalid_document(change: dict[str, object]) -> None:
    document = _exported_document()
    document.update(change)
    buffer = io.BytesIO(json.dumps(document).encode())

    with pytest.raises(InvalidClassifierFileError):
        load_random_forest_classifier(classifier_path=None, buffer=buffer)


def test_load_random_forest_classifier__nan() -> None:
    document = _exported_document()
    document["embeddings"] = [[float("nan")] * 5, [0.1] * 5]
    # json.dumps writes the non-standard literal NaN.
    buffer = io.BytesIO(json.dumps(document).encode())

    with pytest.raises(InvalidClassifierFileError):
        load_random_forest_classifier(classifier_path=None, buffer=buffer)


def test_load_random_forest_classifier__float32_overflow() -> None:
    document = _exported_document()
    document["embeddings"] = [[1e300] * 5, [0.1] * 5]
    buffer = io.BytesIO(json.dumps(document).encode())

    with pytest.raises(InvalidClassifierFileError):
        load_random_forest_classifier(classifier_path=None, buffer=buffer)


def test_load_random_forest_classifier__many_invalid_values() -> None:
    document = _exported_document()
    document["embeddings"] = [[None] * 100] * 100
    document["labels"] = [0] * 100
    buffer = io.BytesIO(json.dumps(document).encode())

    with pytest.raises(InvalidClassifierFileError) as exc_info:
        load_random_forest_classifier(classifier_path=None, buffer=buffer)
    # The message names one error only, not each of the 10 000 values.
    assert len(str(exc_info.value)) < 500
    assert "input_value" not in str(exc_info.value)
    # The error reporting sends the chained ValidationError, which contains the input.
    assert exc_info.value.__suppress_context__
    assert exc_info.value.__cause__ is None


def test_load_random_forest_classifier__long_version() -> None:
    document = _exported_document()
    document["file_format_version"] = "x" * 10_000
    buffer = io.BytesIO(json.dumps(document).encode())

    with pytest.raises(InvalidClassifierFileError) as exc_info:
        load_random_forest_classifier(classifier_path=None, buffer=buffer)
    assert str(exc_info.value) == "The file format version is not supported. Expected '2.0.0'."


def test_load_random_forest_classifier__not_json() -> None:
    with pytest.raises(InvalidClassifierFileError):
        load_random_forest_classifier(classifier_path=None, buffer=io.BytesIO(b"not json"))


def test_load_random_forest_classifier__too_large(mocker: MockerFixture) -> None:
    mocker.patch.object(random_forest_classifier, "MAX_CLASSIFIER_FILE_BYTES", 10)
    buffer = io.BytesIO(b"{" + b" " * 20 + b"}")

    with pytest.raises(InvalidClassifierFileError, match="larger than 10 bytes"):
        load_random_forest_classifier(classifier_path=None, buffer=buffer)


def _trained_classifier() -> RandomForest:
    classifier = RandomForest(
        name="classifier_name",
        classes=["0", "1"],
        embedding_model_name="model_name",
    )
    classifier.train(
        annotated_embeddings=[
            AnnotatedEmbedding(
                embedding=np.array([0.1, 0.2, 0.3, 0.4, 0.5], dtype=np.float32),
                annotation="0",
            ),
            AnnotatedEmbedding(
                embedding=np.array([1.0, 0.9, 0.8, 0.7, 0.6], dtype=np.float32),
                annotation="1",
            ),
        ]
    )
    return classifier


def _exported_document() -> dict[str, object]:
    buffer = io.BytesIO()
    _trained_classifier().export(buffer=buffer)
    document: dict[str, object] = json.loads(buffer.getvalue())
    return document


def _assert_same_classifier(loaded: RandomForest, original: RandomForest) -> None:
    test_embeddings = [
        np.array([0.15, 0.25, 0.35, 0.145, 0.155], dtype=np.float32),
        np.array([0.9, 0.8, 0.7, 0.6, 0.6], dtype=np.float32),
    ]
    assert loaded.predict(test_embeddings) == original.predict(test_embeddings)
    assert loaded.name == original.name
    assert loaded.classes == original.classes
    assert loaded.embedding_model_name == original.embedding_model_name

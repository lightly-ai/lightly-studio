"""RandomForest classifier implementations."""

from __future__ import annotations

import io
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import sklearn  # type: ignore[import-untyped]
from pydantic import BaseModel, Field, FiniteFloat, ValidationError
from sklearn.ensemble import (  # type: ignore[import-untyped]
    RandomForestClassifier,
)
from sklearn.utils import validation  # type: ignore[import-untyped]

from lightly_studio.database.db_vector import Embedding
from lightly_studio.errors import InvalidClassifierFileError

from .classifier import AnnotatedEmbedding, FewShotClassifier

# The version of the file format used for exporting and importing classifiers.
# If the format changes, this version must be incremented.
FILE_FORMAT_VERSION = "2.0.0"

# A load trains a new forest in the request. These limits keep one load at
# approximately 5 seconds or less.
MAX_CLASSIFIER_FILE_BYTES = 50 * 1024 * 1024
MAX_TRAINING_SAMPLES = 5_000
MAX_EMBEDDING_DIMENSION = 4_096
# Each tree stores one value per class in each node, so the class count multiplies the memory.
MAX_CLASSES = 20
MAX_NAME_LENGTH = 256

# The first byte of each pickle of protocol 2 or higher.
_PICKLE_PROTOCOL_MARKER = b"\x80"

# With fail_fast, a file with many invalid values gives one error, not one error per value.
_EmbeddingRow = Annotated[
    list[FiniteFloat],
    Field(min_length=1, max_length=MAX_EMBEDDING_DIMENSION, fail_fast=True),
]
_Name = Annotated[str, Field(max_length=MAX_NAME_LENGTH)]


class ClassifierExport(BaseModel):
    """The content of a classifier file.

    The file contains the training data, not the trained model. A load trains a new
    model, so that a file cannot contain code.
    """

    file_format_version: str
    model_type: Literal["RandomForest"]
    name: _Name
    embedding_model_name: _Name
    created_at: _Name
    sklearn_version: _Name
    """Information only. A load does not check it."""
    class_names: list[_Name] = Field(min_length=1, max_length=MAX_CLASSES)
    embeddings: list[_EmbeddingRow] = Field(
        min_length=1, max_length=MAX_TRAINING_SAMPLES, fail_fast=True
    )
    labels: list[int] = Field(max_length=MAX_TRAINING_SAMPLES, fail_fast=True)
    """The index in class_names of each embedding."""


class RandomForest(FewShotClassifier):
    """RandomForest classifier.

    Attributes:
        name: Name of the classifier.
        classes: Ordered list of class labels used for training and predictions.
        embedding_model_name: Name of the model used for creating the embeddings.
    """

    def __init__(
        self,
        name: str,
        classes: list[str],
        embedding_model_name: str,
    ) -> None:
        """Initialize the RandomForestClassifier with predefined classes.

        Args:
            name: Name of the classifier.
            classes: Ordered list of class labels that will be used for training
                and predictions. The order of this list determines the order of
                probability values in predictions.
            embedding_model_name: Name of the model used for creating the
                embeddings. Used for traceability in the exported model metadata.

        Raises:
            ValueError: If classes list is empty.
        """
        if not classes:
            raise ValueError("Class list cannot be empty.")

        # Fix the random seed for reproducibility.
        self._model = RandomForestClassifier(class_weight="balanced", random_state=42)
        self.name = name
        self.classes = classes
        self._class_to_index = {label: idx for idx, label in enumerate(classes)}
        self.embedding_model_name = embedding_model_name
        # The export writes the training data, not the model.
        self._training_embeddings: np.ndarray | None = None
        self._training_labels: list[int] | None = None

    def train(self, annotated_embeddings: list[AnnotatedEmbedding]) -> None:
        """Trains a classifier using the provided input.

        Args:
            annotated_embeddings: A list of annotated embeddings to train the
            classifier.

        Raises:
            ValueError: If annotated_embeddings is empty or contains invalid
            classes.
        """
        if not annotated_embeddings:
            raise ValueError("annotated_embeddings cannot be empty.")

        # Extract embeddings and labels.
        embeddings = [ae.embedding for ae in annotated_embeddings]
        labels = [ae.annotation for ae in annotated_embeddings]
        # Validate that all labels are in predefined classes.
        invalid_labels = set(labels) - set(self.classes)
        if invalid_labels:
            raise ValueError(f"Found labels not in predefined classes: {invalid_labels}")

        # Convert to NumPy arrays.
        embeddings_np = np.array(embeddings)
        labels_encoded = [self._class_to_index[label] for label in labels]

        # Train the RandomForestClassifier.
        self._model.fit(embeddings_np, labels_encoded)
        self._training_embeddings = embeddings_np
        self._training_labels = labels_encoded

    def predict(self, embeddings: Sequence[Embedding]) -> list[list[float]]:
        """Predicts the classification scores for a list of embeddings.

        Args:
            embeddings: One embedding per sample.

        Returns:
            One inner list per sample. Each inner list represents the probability
            distribution over classes for the corresponding input embedding.
            Each value in the inner list corresponds to the likelihood of the
            embedding belonging to a specific class.
            If embeddings is empty, returns an empty list.
        """
        if len(embeddings) == 0:
            return []

        # Convert embeddings to a NumPy array.
        embeddings_np = np.array(embeddings)

        # Get the classes that the model was trained on.
        trained_classes: list[int] = self._model.classes_

        # Initialize full-size probability array.
        full_probabilities = []

        # Get raw probabilities from model.
        raw_probabilities = self._model.predict_proba(embeddings_np)

        for raw_probs in raw_probabilities:
            # Initialize zeros for all possible classes.
            full_probs = [0.0 for _ in range(len(self.classes))]
            # Map probabilities to their correct positions.
            for trained_class, prob in zip(trained_classes, raw_probs):
                full_probs[trained_class] = prob
            full_probabilities.append(full_probs)
        return full_probabilities

    def export(
        self,
        export_path: Path | None = None,
        buffer: io.BytesIO | None = None,
    ) -> None:
        """Exports the training data of the classifier as JSON.

        Args:
            export_path: The full file path where the export will be saved.
            buffer: A BytesIO buffer to save the export to.

        Raises:
            ValueError: If the classifier is not trained.
            InvalidClassifierFileError: If a load of the file would fail.
        """
        if self._training_embeddings is None or self._training_labels is None:
            raise ValueError(f"Classifier '{self.name}' is not trained yet.")

        try:
            classifier_export = ClassifierExport(
                file_format_version=FILE_FORMAT_VERSION,
                model_type="RandomForest",
                name=self.name,
                embedding_model_name=self.embedding_model_name,
                created_at=datetime.now(timezone.utc).isoformat(),
                sklearn_version=sklearn.__version__,
                class_names=self.classes,
                embeddings=self._training_embeddings.tolist(),
                labels=self._training_labels,
            )
        except ValidationError as error:
            # "from None": the error reporting must not get the input in the ValidationError.
            raise InvalidClassifierFileError(
                f"The classifier cannot be saved: {_first_error_text(error=error)}"
            ) from None
        _check_consistency(classifier_export=classifier_export)
        export_bytes = classifier_export.model_dump_json().encode()
        if len(export_bytes) > MAX_CLASSIFIER_FILE_BYTES:
            raise InvalidClassifierFileError(
                f"The classifier file is larger than {MAX_CLASSIFIER_FILE_BYTES} bytes. "
                "Train the classifier with fewer samples."
            )

        if buffer is not None:
            buffer.write(export_bytes)
        elif export_path is not None:
            export_path.parent.mkdir(parents=True, exist_ok=True)
            export_path.write_bytes(export_bytes)

    def is_trained(self) -> bool:
        """Checks if the classifier is trained.

        Returns:
            True if the classifier is trained, False otherwise.
        """
        try:
            validation.check_is_fitted(self._model)
            return True
        except sklearn.exceptions.NotFittedError:
            return False


def load_random_forest_classifier(
    classifier_path: Path | None, buffer: io.BytesIO | None
) -> RandomForest:
    """Loads a RandomForest classifier from a file or a buffer.

    The file contains only data. The load validates it and trains a new model.

    Args:
        classifier_path: The path to the exported classifier file.
        buffer: A BytesIO buffer containing the exported classifier.
    If both path and buffer are provided, the path will be used.

    Returns:
        A fully initialized RandomForest classifier instance.

    Raises:
        FileNotFoundError: If the classifier_path does not exist.
        InvalidClassifierFileError: If the file is too large, has the old format, or
            is not a valid classifier file.
    """
    file_bytes = _read_limited(classifier_path=classifier_path, buffer=buffer)
    if file_bytes.startswith(_PICKLE_PROTOCOL_MARKER):
        raise InvalidClassifierFileError(
            "The classifier file has the old format of LightlyStudio. "
            "Train the classifier again and save it."
        )
    try:
        classifier_export = ClassifierExport.model_validate_json(file_bytes)
    except ValidationError as error:
        # "from None": the error reporting must not get the input in the ValidationError.
        raise InvalidClassifierFileError(
            f"The classifier file is not valid: {_first_error_text(error=error)}"
        ) from None
    _check_consistency(classifier_export=classifier_export)
    with np.errstate(over="ignore"):
        embeddings = np.asarray(classifier_export.embeddings, dtype=np.float32)
    if not np.isfinite(embeddings).all():
        raise InvalidClassifierFileError("An embedding value is too large for float32.")

    classifier = RandomForest(
        name=classifier_export.name,
        classes=classifier_export.class_names,
        embedding_model_name=classifier_export.embedding_model_name,
    )
    classifier.train(
        annotated_embeddings=[
            AnnotatedEmbedding(
                embedding=embedding,
                annotation=classifier_export.class_names[label],
            )
            for embedding, label in zip(embeddings, classifier_export.labels)
        ]
    )
    return classifier


def _read_limited(classifier_path: Path | None, buffer: io.BytesIO | None) -> bytes:
    """Reads at most MAX_CLASSIFIER_FILE_BYTES from the file or the buffer."""
    read_size = MAX_CLASSIFIER_FILE_BYTES + 1
    if classifier_path is not None:
        if not classifier_path.exists():
            raise FileNotFoundError(f"The file {classifier_path} does not exist.")
        with classifier_path.open("rb") as file:
            file_bytes = file.read(read_size)
    elif buffer is not None:
        file_bytes = buffer.read(read_size)
    else:
        raise ValueError("Give a classifier path or a buffer.")

    if len(file_bytes) > MAX_CLASSIFIER_FILE_BYTES:
        raise InvalidClassifierFileError(
            f"The classifier file is larger than {MAX_CLASSIFIER_FILE_BYTES} bytes."
        )
    return file_bytes


def _first_error_text(error: ValidationError) -> str:
    """Gives the first validation error without the input value.

    The text of all errors can be very long: each invalid value gives one error.
    """
    first_error = error.errors(include_url=False, include_input=False)[0]
    location = ".".join(str(part) for part in first_error["loc"])
    return f"{location}: {first_error['msg']}"


def _check_consistency(classifier_export: ClassifierExport) -> None:
    """Checks the relations between the fields of a classifier file."""
    if classifier_export.file_format_version != FILE_FORMAT_VERSION:
        raise InvalidClassifierFileError(
            f"The file format version is not supported. Expected '{FILE_FORMAT_VERSION}'."
        )
    class_names = classifier_export.class_names
    if len(set(class_names)) != len(class_names):
        raise InvalidClassifierFileError("The class names are not unique.")
    embeddings = classifier_export.embeddings
    if len({len(row) for row in embeddings}) != 1:
        raise InvalidClassifierFileError("The embeddings do not have the same length.")
    labels = classifier_export.labels
    if len(labels) != len(embeddings):
        raise InvalidClassifierFileError("The number of labels and embeddings is not the same.")
    if any(label < 0 or label >= len(class_names) for label in labels):
        raise InvalidClassifierFileError("A label is not a valid class index.")

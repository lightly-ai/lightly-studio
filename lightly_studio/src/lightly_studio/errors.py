"""Lightly Studio Exceptions types."""


class NotFoundError(Exception):
    """Exception signaling that a requested resource has not been found."""


class WebappFileNotFoundError(NotFoundError):
    """No webapp file exists at the requested path."""


class TagNameConflictError(Exception):
    """A tag with this name already exists in the collection."""


class TagNotFoundError(ValueError):
    """Exception signaling that a tag has not been found. It is a ValueError."""


class EmbeddingModelNotFoundError(ValueError):
    """Exception signaling that an embedding model of a collection has not been found."""


class CollectionMismatchError(ValueError):
    """Exception signaling that a request body is for another collection than the path.

    It is a ValueError, so the ValueError handler of the routes gives status 400.
    """


class InvalidClassifierFileError(ValueError):
    """Exception signaling that a classifier file is not valid.

    It is a ValueError, so the ValueError handler of the routes gives status 400.
    """


class InvalidAttributeValuesError(ValueError):
    """Exception signaling that attribute values cannot be stored on an annotation.

    It is a ValueError, so the ValueError handler of the routes gives status 400.
    """


class InvalidAttributeDefinitionError(ValueError):
    """Exception signaling that an attribute cannot be created or extended as defined.

    It is a ValueError, so the ValueError handler of the routes gives status 400.
    """


class EvaluationNotFoundError(NotFoundError, ValueError):
    """Exception signaling that a collection or an evaluation run of an evaluation does not exist.

    The NotFoundError handler of the routes gives status 404. It is also a ValueError, the error
    of the Python API for this case.
    """


class EvaluationTaskTypeNotSupportedError(NotImplementedError):
    """Exception signaling that the task type of an evaluation run does not support a read."""


class QueryExprError(Exception):
    """Exception raised when a query expression cannot be translated."""


class UnknownImageSizeError(Exception):
    """Exception raised when a stored image has no known width or height."""


class ExportError(Exception):
    """An export cannot be written. The message says why and is shown to the user."""


class MediaFileAccessError(Exception):
    """A stored media file cannot be read.

    The message can contain the file path, so this error is not sent to error tracking.
    """


class RangeNotSatisfiableError(Exception):
    """The Range header of a request starts at or after the end of the file.

    Attributes:
        file_size: The total size of the file in bytes.
    """

    def __init__(self, file_size: int) -> None:
        """Create the error for a file of `file_size` bytes."""
        super().__init__(f"The range starts at or after the end of the file of {file_size} bytes.")
        self.file_size = file_size


class AnnotationSourceInUseError(Exception):
    """Exception raised when an annotation source cannot change because other rows use it."""


class UnauthenticatedError(Exception):
    """The request has no valid user identity."""


class ForbiddenError(Exception):
    """The user of the request may not do the requested operation."""


class SamplingFilterError(ValueError):
    """Sampling does not support this collection or filter type."""


class SampleFieldError(ValueError):
    """A sample type cannot set a field. It is a ValueError, so the routes give status 400."""


class NamedFilterError(ValueError):
    """A named filter is not registered, or it refuses a value.

    It is a ValueError, so the routes give status 400.
    """

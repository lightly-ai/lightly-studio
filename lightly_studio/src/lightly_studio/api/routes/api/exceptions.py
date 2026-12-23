"""This module contains the FastAPI app configuration."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError, OperationalError

from lightly_studio.analytics import tracking
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_GATEWAY,
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CONFLICT,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_INTERNAL_SERVER_ERROR,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_NOT_IMPLEMENTED,
    HTTP_STATUS_RANGE_NOT_SATISFIABLE,
    HTTP_STATUS_SERVICE_UNAVAILABLE,
    HTTP_STATUS_UNAUTHORIZED,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.assisted_labeling.provider import ProviderError, ProviderUnavailableError
from lightly_studio.assisted_labeling.remote_labeling_model_runner import RemoteLabelingModelError
from lightly_studio.core.file_outcome_report import AllInputFilesFailedError
from lightly_studio.core.mcap.errors import McapAccessError
from lightly_studio.embed.errors import QueryEmbedderError, RemoteEmbedderUnavailableError
from lightly_studio.embed.remote.errors import RemoteEmbedderError
from lightly_studio.errors import (
    AnnotationSourceInUseError,
    EvaluationTaskTypeNotSupportedError,
    ExportError,
    ForbiddenError,
    MediaFileAccessError,
    NotFoundError,
    QueryExprError,
    RangeNotSatisfiableError,
    TagNameConflictError,
    UnauthenticatedError,
    UnknownImageSizeError,
    WebappFileNotFoundError,
)

# Set up logger for error handling
logger = logging.getLogger("lightly_studio.api.exceptions")


def _report_error(
    *,
    exc: Exception,
    status_code: int,
) -> None:
    """Log and track error information."""
    logger.error(f"Server Error {status_code}: {exc}")
    tracking.track_exception(exc)


def register_exception_handlers(app: FastAPI) -> None:  # noqa: C901, PLR0915
    """Register exception handlers for the FastAPI app."""

    @app.exception_handler(TagNameConflictError)
    async def _tag_name_conflict_handler(
        _request: Request, _exc: TagNameConflictError
    ) -> JSONResponse:
        """Keep the original detail field for clients of the tag creation endpoint."""
        return JSONResponse(
            status_code=HTTP_STATUS_CONFLICT,
            content={"error": str(_exc), "detail": str(_exc)},
        )

    @app.exception_handler(IntegrityError)
    async def _integrity_error_handler(_request: Request, _exc: IntegrityError) -> JSONResponse:
        """Handle database integrity errors."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_CONFLICT,
        )

        return JSONResponse(
            status_code=HTTP_STATUS_CONFLICT,
            content={"error": "Database constraint violated."},
        )

    @app.exception_handler(OperationalError)
    async def _operational_error_handler(_request: Request, _exc: OperationalError) -> JSONResponse:
        """Handle database operational errors."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_INTERNAL_SERVER_ERROR,
        )
        return JSONResponse(
            status_code=HTTP_STATUS_INTERNAL_SERVER_ERROR,
            content={"error": "Database operation failed."},
        )

    @app.exception_handler(DataError)
    async def _data_error_handler(_request: Request, _exc: DataError) -> JSONResponse:
        """Handle database data errors."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_BAD_REQUEST,
        )
        return JSONResponse(
            status_code=HTTP_STATUS_BAD_REQUEST,
            content={"error": "Invalid response."},
        )

    @app.exception_handler(ResponseValidationError)
    async def _data_validation_error_handler(
        _request: Request, _exc: ResponseValidationError
    ) -> JSONResponse:
        """Handle database data errors."""
        error_details = _exc.errors()
        if error_details:
            detail = error_details[0].get("msg", "Invalid data provided.")
        else:
            detail = "Invalid data provided."

        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_BAD_REQUEST,
        )

        return JSONResponse(status_code=HTTP_STATUS_BAD_REQUEST, content={"error": detail})

    @app.exception_handler(ValueError)
    async def _value_error_handler(_request: Request, _exc: ValueError) -> JSONResponse:
        """Handle value errors."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_BAD_REQUEST,
        )
        return JSONResponse(status_code=HTTP_STATUS_BAD_REQUEST, content={"error": str(_exc)})

    @app.exception_handler(EvaluationTaskTypeNotSupportedError)
    async def _evaluation_task_type_not_supported_error_handler(
        _request: Request, _exc: EvaluationTaskTypeNotSupportedError
    ) -> JSONResponse:
        """Handle a read that the task type of an evaluation run does not support."""
        return JSONResponse(status_code=HTTP_STATUS_NOT_IMPLEMENTED, content={"error": str(_exc)})

    @app.exception_handler(RequestValidationError)
    async def _request_validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Handle a request that does not match the route parameters.

        The request values can hold secrets, for example an API key. The log, the error report,
        and the response do not contain the request body or the `input` of each error.
        """
        errors = _without_request_values(errors=exc.errors())
        _report_error(
            exc=RequestValidationError(errors=errors, endpoint_ctx=exc.endpoint_ctx),
            status_code=HTTP_STATUS_UNPROCESSABLE_ENTITY,
        )
        logger.warning(
            "Request validation error on %s?%s | errors=%s",
            request.url.path,
            request.url.query,
            errors,
        )
        return JSONResponse(
            status_code=HTTP_STATUS_UNPROCESSABLE_ENTITY,
            content={"detail": jsonable_encoder(errors)},
        )

    @app.exception_handler(NotFoundError)
    async def _not_found_error_handler(_request: Request, _exc: NotFoundError) -> JSONResponse:
        """Handle not-found errors."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_NOT_FOUND,
        )
        return JSONResponse(
            status_code=HTTP_STATUS_NOT_FOUND,
            content={"error": str(_exc) or "Resource not found."},
        )

    @app.exception_handler(WebappFileNotFoundError)
    async def _webapp_file_not_found_error_handler(
        _request: Request, _exc: WebappFileNotFoundError
    ) -> JSONResponse:
        """Handle a missing webapp file. No report: browsers and scanners request many of them."""
        return JSONResponse(status_code=HTTP_STATUS_NOT_FOUND, content={"error": str(_exc)})

    @app.exception_handler(AnnotationSourceInUseError)
    async def _annotation_source_in_use_error_handler(
        _request: Request, _exc: AnnotationSourceInUseError
    ) -> JSONResponse:
        """Handle the delete of an annotation source that other rows use."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_CONFLICT,
        )
        return JSONResponse(
            status_code=HTTP_STATUS_CONFLICT,
            content={"error": str(_exc)},
        )

    # An auth failure is an expected client error, so it is logged but not reported.
    @app.exception_handler(UnauthenticatedError)
    async def _unauthenticated_error_handler(
        request: Request, exc: UnauthenticatedError
    ) -> JSONResponse:
        """Handle a request without a valid user identity."""
        logger.warning(f"Unauthenticated request to {request.url.path}: {exc}")
        return JSONResponse(
            status_code=HTTP_STATUS_UNAUTHORIZED,
            content={"error": "The request has no valid user identity."},
        )

    # The message and the cause can contain file paths and storage URLs, so it is not reported.
    @app.exception_handler(MediaFileAccessError)
    async def _media_file_access_error_handler(
        _request: Request, _exc: MediaFileAccessError
    ) -> JSONResponse:
        """Handle a media file that is missing or cannot be read."""
        logger.warning(str(_exc))
        return JSONResponse(status_code=HTTP_STATUS_NOT_FOUND, content={"error": str(_exc)})

    # A browser can ask for a range of a file that changed, so it is not reported.
    @app.exception_handler(RangeNotSatisfiableError)
    async def _range_not_satisfiable_error_handler(
        _request: Request, _exc: RangeNotSatisfiableError
    ) -> JSONResponse:
        """Handle a Range header that starts at or after the end of the file."""
        return JSONResponse(
            status_code=HTTP_STATUS_RANGE_NOT_SATISFIABLE,
            content={"error": str(_exc)},
            headers={"Content-Range": f"bytes */{_exc.file_size}"},
        )

    @app.exception_handler(ForbiddenError)
    async def _forbidden_error_handler(_request: Request, _exc: ForbiddenError) -> JSONResponse:
        """Handle a user who may not do the requested operation."""
        return JSONResponse(status_code=HTTP_STATUS_FORBIDDEN, content={"error": str(_exc)})

    @app.exception_handler(UnknownImageSizeError)
    async def _unknown_image_size_error_handler(
        _request: Request, _exc: UnknownImageSizeError
    ) -> JSONResponse:
        """Handle a stored image without a known size."""
        _report_error(exc=_exc, status_code=HTTP_STATUS_UNPROCESSABLE_ENTITY)
        return JSONResponse(
            status_code=HTTP_STATUS_UNPROCESSABLE_ENTITY, content={"error": str(_exc)}
        )

    @app.exception_handler(QueryExprError)
    async def _query_expr_error_handler(_request: Request, _exc: QueryExprError) -> JSONResponse:
        """Handle query expression errors."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_BAD_REQUEST,
        )
        return JSONResponse(
            status_code=HTTP_STATUS_BAD_REQUEST,
            content={"error": str(_exc) or "Invalid query expression."},
        )

    @app.exception_handler(ExportError)
    async def _export_error_handler(_request: Request, _exc: ExportError) -> JSONResponse:
        """Handle an export that cannot be written."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_BAD_REQUEST,
        )
        return JSONResponse(status_code=HTTP_STATUS_BAD_REQUEST, content={"error": str(_exc)})

    @app.exception_handler(McapAccessError)
    async def _mcap_access_error_handler(_request: Request, _exc: McapAccessError) -> JSONResponse:
        """Handle an MCAP recording that cannot be read."""
        _report_error(exc=_exc, status_code=HTTP_STATUS_BAD_REQUEST)
        return JSONResponse(status_code=HTTP_STATUS_BAD_REQUEST, content={"error": str(_exc)})

    @app.exception_handler(AllInputFilesFailedError)
    async def _all_input_files_failed_error_handler(
        _request: Request, _exc: AllInputFilesFailedError
    ) -> JSONResponse:
        """Handle a request in which each input file is missing or broken."""
        _report_error(exc=_exc, status_code=HTTP_STATUS_BAD_REQUEST)
        return JSONResponse(status_code=HTTP_STATUS_BAD_REQUEST, content={"error": str(_exc)})

    @app.exception_handler(QueryEmbedderError)
    async def _query_embedder_error_handler(
        _request: Request, _exc: QueryEmbedderError
    ) -> JSONResponse:
        """Handle a query that the embedding space of a collection cannot answer."""
        status_code = (
            HTTP_STATUS_BAD_GATEWAY
            if isinstance(_exc, RemoteEmbedderUnavailableError)
            else HTTP_STATUS_CONFLICT
        )
        _report_error(exc=_exc, status_code=status_code)
        return JSONResponse(status_code=status_code, content={"error": str(_exc)})

    @app.exception_handler(RemoteEmbedderError)
    async def _remote_embedder_error_handler(
        _request: Request, _exc: RemoteEmbedderError
    ) -> JSONResponse:
        """Handle a remote embedding server that failed to give embeddings."""
        _report_error(exc=_exc, status_code=HTTP_STATUS_BAD_GATEWAY)
        return JSONResponse(
            status_code=HTTP_STATUS_BAD_GATEWAY,
            content={"error": "The embedding server did not give embeddings."},
        )

    @app.exception_handler(ProviderError)
    async def _provider_error_handler(_request: Request, _exc: ProviderError) -> JSONResponse:
        """Handle an assisted labeling provider that failed to compute a segmentation."""
        _report_error(exc=_exc, status_code=HTTP_STATUS_BAD_GATEWAY)
        return JSONResponse(status_code=HTTP_STATUS_BAD_GATEWAY, content={"error": str(_exc)})

    @app.exception_handler(ProviderUnavailableError)
    async def _provider_unavailable_error_handler(
        _request: Request, _exc: ProviderUnavailableError
    ) -> JSONResponse:
        """Handle an assisted labeling provider that is not usable."""
        _report_error(exc=_exc, status_code=HTTP_STATUS_SERVICE_UNAVAILABLE)
        return JSONResponse(
            status_code=HTTP_STATUS_SERVICE_UNAVAILABLE, content={"error": str(_exc)}
        )

    @app.exception_handler(RemoteLabelingModelError)
    async def _remote_labeling_model_error_handler(
        _request: Request, _exc: RemoteLabelingModelError
    ) -> JSONResponse:
        """Handle a labeling server that cannot be registered."""
        _report_error(exc=_exc, status_code=HTTP_STATUS_BAD_REQUEST)
        return JSONResponse(status_code=HTTP_STATUS_BAD_REQUEST, content={"error": str(_exc)})

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
        """Handle all unhandled exceptions."""
        _report_error(
            exc=_exc,
            status_code=HTTP_STATUS_INTERNAL_SERVER_ERROR,
        )
        return JSONResponse(
            status_code=HTTP_STATUS_INTERNAL_SERVER_ERROR,
            content={"error": "Internal server error."},
        )


def _without_request_values(errors: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return the validation errors without the `input` entry, which has the request value."""
    return [{key: value for key, value in error.items() if key != "input"} for error in errors]

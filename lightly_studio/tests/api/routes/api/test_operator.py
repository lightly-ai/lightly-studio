from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

import lightly_studio.api.dependencies.action_context as action_context_dependency_module
import lightly_studio.api.routes.api.operator as operator_routes_module
import lightly_studio.plugins.operator_registry as operator_registry_module
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from lightly_studio.models.collection import SampleType
from lightly_studio.plugins.base_operator import BaseOperator, OperatorResult, OperatorStatus
from lightly_studio.plugins.operator_context import ExecutionContext, OperatorScope
from lightly_studio.plugins.operator_registry import OperatorRegistry
from lightly_studio.plugins.parameter import (
    BaseParameter,
    BoolParameter,
    FloatParameter,
    StringParameter,
    TableParameter,
)
from lightly_studio.resolvers.image_filter import FilterDimensions, ImageFilter
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from tests import helpers_resolvers


@pytest.fixture
def isolated_operator_registry() -> Generator[OperatorRegistry, None, None]:
    original_registry = operator_registry_module.operator_registry
    registry = OperatorRegistry()
    operator_registry_module.operator_registry = registry
    operator_routes_module.operator_registry = registry  # type: ignore [attr-defined]
    action_context_dependency_module.operator_registry = registry  # type: ignore [attr-defined]
    try:
        yield registry
    finally:
        operator_registry_module.operator_registry = original_registry
        operator_routes_module.operator_registry = original_registry  # type: ignore [attr-defined]
        action_context_dependency_module.operator_registry = original_registry  # type: ignore [attr-defined]


def test_get_operators__empty(
    test_client: TestClient,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    _ = isolated_operator_registry  # ensure fixture is used for mypy
    response = test_client.get("/api/operators")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == []


def test_get_operators__multiple(
    test_client: TestClient,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    isolated_operator_registry.register(TestOperator(name="Op A"))
    isolated_operator_registry.register(TestOperator(name="Op B"))

    response = test_client.get("/api/operators")

    assert response.status_code == HTTP_STATUS_OK
    payload = response.json()
    assert {payload[0]["name"], payload[1]["name"]} == {"Op A", "Op B"}
    assert len(payload) == 2


def test_get_operator_parameters__operator_not_found(
    test_client: TestClient,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    _ = isolated_operator_registry  # ensure fixture is used for mypy
    response = test_client.get("/api/operators/unknown-id/parameters")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": "Operator 'unknown-id' not found"}


def test_get_operator_parameters__no_parameters(
    test_client: TestClient,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    # Add an operator with empty parameters:
    isolated_operator_registry.register(EmptyParamsOperator(name="empty"))

    operator_id = _get_operator_id_by_name(isolated_operator_registry, "empty")

    response = test_client.get(f"/api/operators/{operator_id}/parameters")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == []


def test_get_operator_parameters__multiple_parameters(
    test_client: TestClient,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    # Add an operator with multiple parameters:
    # - BoolParameter(name="test flag", required=True)
    # - StringParameter(name="test str", required=True)
    isolated_operator_registry.register(TestOperator(name="multi"))

    operator_id = _get_operator_id_by_name(isolated_operator_registry, "multi")

    response = test_client.get(f"/api/operators/{operator_id}/parameters")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [
        {
            "name": "test flag",
            "description": "",
            "default": None,
            "required": True,
            "param_type": "bool",
            "columns": None,
        },
        {
            "name": "test str",
            "description": "",
            "default": None,
            "required": True,
            "param_type": "str",
            "columns": None,
        },
    ]


def test_get_operator_parameters__table_parameter(
    test_client: TestClient,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    isolated_operator_registry.register(TableParamsOperator(name="table"))

    operator_id = _get_operator_id_by_name(isolated_operator_registry, "table")

    response = test_client.get(f"/api/operators/{operator_id}/parameters")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [
        {
            "name": "prompts",
            "description": "Prompts and labels.",
            "default": [{"prompt": "person", "threshold": 0.5}],
            "required": True,
            "param_type": "table",
            "columns": [
                {
                    "name": "prompt",
                    "description": "What to segment.",
                    "default": None,
                    "required": True,
                    "param_type": "str",
                },
                {
                    "name": "threshold",
                    "description": "",
                    "default": 0.5,
                    "required": False,
                    "param_type": "float",
                },
            ],
        }
    ]


def test_execute_operator__operator_not_found(
    test_client: TestClient,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    _ = isolated_operator_registry  # ensure fixture is used for mypy
    unknown_operator_id = "missing"

    response = test_client.post(
        f"/api/operators/{unknown_operator_id}/execute",
        json={"parameters": {"x": 1}, "context": {"collection_id": str(collection_id)}},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": "Operator 'missing' not found"}


@pytest.mark.parametrize("status", [OperatorStatus.PENDING, OperatorStatus.STARTING])
def test_execute_operator__operator_starting_up(
    test_client: TestClient,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
    status: OperatorStatus,
) -> None:
    operator = TestOperator(name="not-ready")
    operator.status = status
    isolated_operator_registry.register(operator)
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "not-ready")

    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={"parameters": {}, "context": {"collection_id": str(collection_id)}},
    )

    assert response.status_code == HTTP_STATUS_OK
    payload = response.json()
    assert payload["success"] is False
    assert "starting" in payload["message"]
    assert "please try again" in payload["message"]


@pytest.mark.parametrize("status", [OperatorStatus.STOPPING, OperatorStatus.STOPPED])
def test_execute_operator__operator_stopped(
    test_client: TestClient,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
    status: OperatorStatus,
) -> None:
    operator = TestOperator(name="not-ready")
    operator.status = status
    isolated_operator_registry.register(operator)
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "not-ready")

    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={"parameters": {}, "context": {"collection_id": str(collection_id)}},
    )

    assert response.status_code == HTTP_STATUS_OK
    payload = response.json()
    assert payload["success"] is False
    assert "stopped" in payload["message"]


def test_execute_operator__operator_error_state(
    test_client: TestClient,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    operator = TestOperator(name="not-ready")
    operator.status = OperatorStatus.ERROR
    isolated_operator_registry.register(operator)
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "not-ready")

    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={"parameters": {}, "context": {"collection_id": str(collection_id)}},
    )

    assert response.status_code == HTTP_STATUS_OK
    payload = response.json()
    assert payload["success"] is False
    assert "error state" in payload["message"]


def test_execute_operator__successful(
    test_client: TestClient,
    db_session: Session,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    operator = TestOperator(name="success")
    isolated_operator_registry.register(operator)
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "success")

    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={
            "parameters": {"test flag": True, "test str": "Some text"},
            "context": {"collection_id": str(collection_id)},
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "success": True,
        "message": "Some text " + str(db_session) + " " + str(collection_id),
    }


def test_execute_operator__runs_with_the_operator_source(
    test_client: TestClient,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    operator = ActionContextOperator()
    isolated_operator_registry.register(operator)
    operator_id = _get_operator_id_by_name(
        registry=isolated_operator_registry, target_name="action-context"
    )

    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={"parameters": {}, "context": {"collection_id": str(collection_id)}},
    )

    assert response.status_code == HTTP_STATUS_OK
    context = operator.captured_action_context
    assert context is not None
    assert context.source == ChangeSource.OPERATOR
    # The local user has no user ID.
    assert context.actor_user_id is None
    assert context.name == "execute_operator"
    assert context.operator_name == "action-context"


def _get_operator_id_by_name(registry: OperatorRegistry, target_name: str) -> str:
    for metadata in registry.get_all_metadata():
        if metadata.name == target_name:
            return metadata.operator_id
    raise AssertionError(f"Operator named '{target_name}' not found in registry metadata.")


def test_execute_operator__context_collection_not_found(
    test_client: TestClient,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    collection_id = str(uuid4())
    isolated_operator_registry.register(TestOperator())
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "test operator")

    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={"parameters": {}, "context": {"collection_id": collection_id}},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Collection '{collection_id}' not found"}


def test_execute_operator__scope_mismatch(
    test_client: TestClient,
    db_session: Session,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    """An operator that doesn't support the collection's scope returns success=False."""
    isolated_operator_registry.register(ImageScopeOperator())
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "image-only")
    video_collection = helpers_resolvers.create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    )

    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={"parameters": {}, "context": {"collection_id": str(video_collection.collection_id)}},
    )

    response_payload = response.json()
    assert response.status_code == HTTP_STATUS_OK
    assert response_payload["success"] is False
    assert "image-only" in response_payload["message"]


def test_execute_operator__filter_is_passed_through(
    test_client: TestClient,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    """The context_filter provided in the request is forwarded to the operator."""
    operator = ImageScopeOperator()
    isolated_operator_registry.register(operator)
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "image-only")

    expected_filter = ImageFilter(width=FilterDimensions(min=100, max=200))

    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={
            "parameters": {},
            "context": {
                "collection_id": str(collection_id),
                "context_filter": {"filter_type": "image", "width": {"min": 100, "max": 200}},
            },
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert operator.captured_context is not None
    assert operator.captured_context.context_filter == expected_filter


def test_execute_operator__table_parameter_rows_reach_the_operator(
    test_client: TestClient,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    operator = TableParamsOperator(name="table")
    isolated_operator_registry.register(operator)
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "table")

    rows = [{"prompt": "person", "threshold": 0.5}, {"prompt": "car", "threshold": 0.25}]
    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={
            "parameters": {"prompts": rows},
            "context": {"collection_id": str(collection_id)},
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert operator.captured_parameters == {"prompts": rows}


def test_execute_operator__sample_ids_filter_resolves_to_sample_filter(
    test_client: TestClient,
    collection_id: UUID,
    isolated_operator_registry: OperatorRegistry,
) -> None:
    """A detail-view payload (bare ``sample_ids``) must resolve to SampleFilter.

    Regression guard: ``sample_ids`` is structurally valid for both SampleFilter
    and AnnotationsFilter. The ``filter_type`` discriminator must route it to
    SampleFilter rather than letting union declaration order decide.
    """
    operator = ImageScopeOperator()
    isolated_operator_registry.register(operator)
    operator_id = _get_operator_id_by_name(isolated_operator_registry, "image-only")

    sample_id = uuid4()
    response = test_client.post(
        f"/api/operators/{operator_id}/execute",
        json={
            "parameters": {},
            "context": {
                "collection_id": str(collection_id),
                "context_filter": {"filter_type": "sample", "sample_ids": [str(sample_id)]},
            },
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert operator.captured_context is not None
    assert operator.captured_context.context_filter == SampleFilter(sample_ids=[sample_id])


@dataclass
class TestOperator(BaseOperator):
    name: str = "test operator"
    description: str = "used to test the operator and registry system"
    status: OperatorStatus = OperatorStatus.READY

    @property
    def parameters(self) -> list[BaseParameter]:
        """Return the list of parameters this operator expects."""
        return [
            BoolParameter(name="test flag", required=True),
            StringParameter(name="test str", required=True),
        ]

    @property
    def supported_scopes(self) -> list[OperatorScope]:
        """Return the list of scopes this operator can be triggered from."""
        return [OperatorScope.ROOT]

    def execute(
        self,
        session: Session,
        context: ExecutionContext,
        parameters: dict[str, Any],
    ) -> OperatorResult:
        """Execute the operator with the given parameters.

        Args:
            session: Database session.
            context: Execution context containing collection_id and optional filter.
            parameters: Parameters passed to the operator.

        Returns:
            Dictionary with 'success' (bool) and 'message' (str) keys.
        """
        return OperatorResult(
            success=bool(parameters.get("test flag")),
            message=str(parameters.get("test str"))
            + " "
            + str(session)
            + " "
            + str(context.collection_id),
        )


class EmptyParamsOperator(TestOperator):
    status: OperatorStatus = OperatorStatus.READY

    @property
    def parameters(self) -> list[BaseParameter]:
        return []


class TableParamsOperator(TestOperator):
    status: OperatorStatus = OperatorStatus.READY
    captured_parameters: dict[str, Any] | None = None

    @property
    def parameters(self) -> list[BaseParameter]:
        return [
            TableParameter(
                name="prompts",
                description="Prompts and labels.",
                columns=[
                    StringParameter(name="prompt", description="What to segment."),
                    FloatParameter(name="threshold", default=0.5, required=False),
                ],
                default=[{"prompt": "person", "threshold": 0.5}],
            )
        ]

    def execute(
        self,
        session: Session,
        context: ExecutionContext,
        parameters: dict[str, Any],
    ) -> OperatorResult:
        _, _ = session, context
        self.captured_parameters = parameters
        return OperatorResult(success=True, message="captured")


@dataclass
class ImageScopeOperator(BaseOperator):
    """Operator that only supports IMAGE scope — used to test scope mismatch."""

    name: str = "image-only"
    description: str = "supports only image scope"
    captured_context: ExecutionContext | None = None
    status: OperatorStatus = OperatorStatus.READY

    @property
    def parameters(self) -> list[BaseParameter]:
        return []

    @property
    def supported_scopes(self) -> list[OperatorScope]:
        return [OperatorScope.IMAGE]

    def execute(
        self,
        session: Session,
        context: ExecutionContext,
        parameters: dict[str, Any],
    ) -> OperatorResult:
        _, _ = session, parameters
        self.captured_context = context
        return OperatorResult(success=True, message="ok")


@dataclass
class ActionContextOperator(BaseOperator):
    """Operator that keeps the change log action context of its run."""

    name: str = "action-context"
    description: str = "keeps the action context"
    captured_action_context: ActionContext | None = None
    status: OperatorStatus = OperatorStatus.READY

    @property
    def parameters(self) -> list[BaseParameter]:
        return []

    @property
    def supported_scopes(self) -> list[OperatorScope]:
        return [OperatorScope.ROOT]

    def execute(
        self,
        session: Session,
        context: ExecutionContext,
        parameters: dict[str, Any],
    ) -> OperatorResult:
        _, _, _ = session, context, parameters
        self.captured_action_context = action_context.current_action_context()
        return OperatorResult(success=True, message="ok")

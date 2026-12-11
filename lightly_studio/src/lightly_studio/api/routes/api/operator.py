"""API routes for operators."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND
from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.plugins import operator_context
from lightly_studio.plugins.base_operator import OperatorResult, OperatorStatus
from lightly_studio.plugins.operator_context import AnyFilter, ExecutionContext
from lightly_studio.plugins.operator_registry import RegisteredOperatorMetadata, operator_registry
from lightly_studio.plugins.parameter import BaseParameter, TableParameter
from lightly_studio.resolvers import collection_resolver

operator_router = APIRouter(prefix="/operators", tags=["operators"])


class ParameterColumnView(BaseModel):
    """A single column of a table parameter as exposed to the GUI."""

    name: str
    description: str
    default: Any = None
    required: bool
    param_type: str | None


class ParameterView(ParameterColumnView):
    """An operator parameter as exposed to the GUI."""

    columns: list[ParameterColumnView] | None = None
    """The columns of a table parameter, `None` for every other parameter type."""


class OperatorContextRequest(BaseModel):
    """Client-supplied execution context for scoped operator calls."""

    collection_id: UUID
    """The collection_id the operator shall be executed on."""

    context_filter: AnyFilter | None = None
    """The filter for the provided collection."""


class ExecuteOperatorRequest(BaseModel):
    """Request model for executing an operator."""

    parameters: dict[str, Any]
    context: OperatorContextRequest


@operator_router.get("")
def get_operators() -> list[RegisteredOperatorMetadata]:
    """Get all registered operators (id, name)."""
    return operator_registry.get_all_metadata()


@operator_router.get("/{operator_id}/parameters")
def get_operator_parameters(operator_id: str) -> list[ParameterView]:
    """Get the parameters for a registered operator."""
    operator = operator_registry.get_by_id(operator_id=operator_id)
    if operator is None:
        raise HTTPException(
            status_code=HTTP_STATUS_NOT_FOUND,
            detail=f"Operator '{operator_id}' not found",
        )
    return [_parameter_view(parameter=parameter) for parameter in operator.parameters]


@operator_router.post(
    "/{operator_id}/execute",
    response_model=OperatorResult,
    dependencies=[Depends(authorization.require(action=Action.OPERATOR_RUN))],
)
def execute_operator(
    operator_id: str,
    request: ExecuteOperatorRequest,
    session: SessionDep,
) -> OperatorResult:
    """Execute an operator with the provided parameters.

    Args:
        operator_id: The ID of the operator to execute.
        request: The execution request containing parameters and context.
        session: Database session.

    Returns:
        The execution result.
    """
    # Get the operator
    operator = operator_registry.get_by_id(operator_id=operator_id)
    if operator is None:
        raise HTTPException(
            status_code=HTTP_STATUS_NOT_FOUND,
            detail=f"Operator '{operator_id}' not found",
        )

    if operator.status != OperatorStatus.READY:
        if operator.status in (OperatorStatus.PENDING, OperatorStatus.STARTING):
            message = f"Operator '{operator_id}' is still starting, please try again in a moment."
        elif operator.status in (OperatorStatus.STOPPING, OperatorStatus.STOPPED):
            message = f"Operator '{operator_id}' has been stopped and cannot be executed."
        else:
            message = f"Operator '{operator_id}' is in an error state and cannot be executed."
        return OperatorResult(success=False, message=message)

    context = request.context

    # The context may specify a focused sub-collection; fall back to the route collection.
    collection = collection_resolver.get_by_id(session=session, collection_id=context.collection_id)
    if collection is None:
        raise HTTPException(
            status_code=HTTP_STATUS_NOT_FOUND,
            detail=f"Collection '{context.collection_id}' not found",
        )

    # Get the scopes for the collection and validate against the scopes supported by the operator.
    collection_scopes = operator_context.get_allowed_scopes_for_collection(
        sample_type=collection.sample_type,
        is_root_collection=collection.parent_collection_id is None,
    )
    if not any(scope in operator.supported_scopes for scope in collection_scopes):
        supported = ", ".join(s.value for s in operator.supported_scopes)
        return OperatorResult(
            success=False,
            message=(
                f"Operator '{operator.name}' cannot be executed in this context. "
                f"Supported scopes: {supported}."
            ),
        )

    # The changes of the run come from the operator, on behalf of the user who started it.
    operator_run_context = ActionContext(
        source=ChangeSource.OPERATOR,
        actor_user_id=action_context.current_action_context().actor_user_id,
    )
    with action_context.use_action_context(context=operator_run_context):
        return operator.execute(
            session=session,
            context=ExecutionContext(
                collection_id=context.collection_id, context_filter=context.context_filter
            ),
            parameters=request.parameters,
        )


def _parameter_view(parameter: BaseParameter) -> ParameterView:
    """Convert an operator parameter into its API representation.

    Args:
        parameter: The parameter as declared by the operator.

    Returns:
        The parameter as exposed to the GUI, with the columns filled in for table parameters.
    """
    columns = (
        [_parameter_column_view(parameter=column) for column in parameter.columns]
        if isinstance(parameter, TableParameter)
        else None
    )
    return ParameterView(
        name=parameter.name,
        description=parameter.description,
        default=parameter.default,
        required=parameter.required,
        param_type=parameter.param_type,
        columns=columns,
    )


def _parameter_column_view(parameter: BaseParameter) -> ParameterColumnView:
    """Convert a table parameter column into its API representation.

    Args:
        parameter: The column as declared by the operator.

    Returns:
        The column as exposed to the GUI.
    """
    return ParameterColumnView(
        name=parameter.name,
        description=parameter.description,
        default=parameter.default,
        required=parameter.required,
        param_type=parameter.param_type,
    )

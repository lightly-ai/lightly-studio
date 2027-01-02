"""Tests for the EmbeddingModel secret handling."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.models.embedding_model import EmbeddingModelCreate
from lightly_studio.resolvers import embedding_model_resolver
from tests.helpers_resolvers import create_collection

_API_KEY = "super-secret-token"


def test_embedding_model_table__api_key_absent_from_repr(db_session: Session) -> None:
    """Dumping the row into a log line must not leak the API key."""
    collection = create_collection(session=db_session)
    embedding_model = embedding_model_resolver.create(
        session=db_session,
        embedding_model=EmbeddingModelCreate(
            dataset_id=collection.dataset_id,
            name="remote_model",
            embedding_dimension=128,
            remote_embedder_url="https://embedder.example.com",
            api_key=_API_KEY,
        ),
    )

    assert _API_KEY not in repr(embedding_model)
    assert _API_KEY not in str(embedding_model)
    assert "remote_model" in repr(embedding_model)


def test_embedding_model_table__api_key_absent_from_log_line(
    db_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """A log line that dumps the row must not contain the API key."""
    collection = create_collection(session=db_session)
    embedding_model = embedding_model_resolver.create(
        session=db_session,
        embedding_model=EmbeddingModelCreate(
            dataset_id=collection.dataset_id,
            name="remote_model",
            embedding_dimension=128,
            api_key=_API_KEY,
        ),
    )

    logger = logging.getLogger(__name__)
    with caplog.at_level(logging.INFO, logger=__name__):
        logger.info("Resolved embedding model %s", embedding_model)
        logger.info(f"Resolved embedding model {embedding_model}")

    assert _API_KEY not in caplog.text
    assert "remote_model" in caplog.text


def test_embedding_model_table__api_key_absent_from_response_models(
    test_client: TestClient,
) -> None:
    """No route may return the API key, so no response schema may declare it.

    A request schema may declare it, because a client sends the key to register a server.
    """
    openapi = test_client.get("/openapi.json").json()
    schemas = openapi["components"]["schemas"]
    responses = [
        operation["responses"] for path in openapi["paths"].values() for operation in path.values()
    ]

    response_schemas = _referenced_schemas(node=responses, schemas=schemas, found=set())
    leaking = [name for name in response_schemas if "api_key" in _properties(schema=schemas[name])]
    assert leaking == []


def _properties(schema: dict[str, Any]) -> set[str]:
    """Collect the property names of a schema, including its `anyOf` and `allOf` branches."""
    names = set(schema.get("properties", {}))
    for branch in schema.get("anyOf", []) + schema.get("allOf", []) + schema.get("oneOf", []):
        names |= _properties(schema=branch)
    return names


def _referenced_schemas(node: Any, schemas: dict[str, Any], found: set[str]) -> set[str]:
    """Collect the names of the component schemas that `node` refers to, also indirectly."""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            name = ref.removeprefix("#/components/schemas/")
            if name not in found:
                found.add(name)
                _referenced_schemas(node=schemas[name], schemas=schemas, found=found)
        for value in node.values():
            _referenced_schemas(node=value, schemas=schemas, found=found)
    elif isinstance(node, list):
        for value in node:
            _referenced_schemas(node=value, schemas=schemas, found=found)
    return found

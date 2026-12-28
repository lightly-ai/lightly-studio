"""Base class of the request models of the v1 API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class RequestModel(BaseModel):
    """A request body, or a part of one. An unknown field is an error, so a typo is not ignored."""

    model_config = ConfigDict(extra="forbid")

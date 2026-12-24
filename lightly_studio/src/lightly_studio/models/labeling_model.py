"""This module defines the labeling model servers that a dataset saves."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class LabelingModelBase(SQLModel):
    """Base class for a labeling model on a remote server.

    Attributes:
        dataset_id: The dataset that saves the labeling model.
        model_id: The ID of the model on the server. It is unique in a dataset.
        url: The base URL of the server.
        api_key: The bearer token for the requests to the server, or None if the server does
            not need a token.
    """

    dataset_id: UUID = Field(foreign_key="dataset.dataset_id", index=True)
    model_id: str
    url: str
    # Secret: `repr=False` keeps it out of logged rows, and it must never reach a response model.
    api_key: str | None = Field(default=None, repr=False)


class LabelingModelCreate(LabelingModelBase):
    """Model used for saving a labeling model on a remote server."""


class LabelingModelRegisterRemoteRequest(SQLModel):
    """Request body to save a labeling server in a dataset.

    Attributes:
        url: The base URL of the server.
        api_key: The bearer token of the server, or None if the server needs none.
    """

    model_config = {"extra": "forbid"}

    url: str
    api_key: str | None = Field(default=None, repr=False)


class LabelingModelTable(LabelingModelBase, table=True):
    """A labeling model on a remote server, saved in a dataset.

    Attributes:
        labeling_model_id: The primary key of the row.
        created_at: The time when the labeling model was saved first, in UTC.
    """

    __tablename__ = "labeling_model"
    __table_args__ = (UniqueConstraint("dataset_id", "model_id", name="unique_labeling_model_id"),)
    labeling_model_id: UUID = Field(default_factory=uuid4, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)

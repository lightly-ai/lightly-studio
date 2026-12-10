"""The change log: who changed an annotation or caption, when, and what it was before."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Column, Index
from sqlmodel import AutoString, Field, SQLModel


class ChangeSource(str, Enum):
    """The entry point through which a change came.

    Attributes:
        UI: A request from the GUI, to any route outside the public API under `/api/v1/`.
        API: A request to the public API under `/api/v1/`.
        SDK: The Python SDK, in process or through a request that it sends.
        OPERATOR: An operator run, for example SAM3, also when a user starts it from the GUI.
    """

    UI = "ui"
    API = "api"
    SDK = "sdk"
    OPERATOR = "operator"


class ChangeOp(str, Enum):
    """What a change did to one entity."""

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class ChangeEntityType(str, Enum):
    """The kind of entity that a change record describes."""

    ANNOTATION = "annotation"
    CAPTION = "caption"


class ChangeActionTable(SQLModel, table=True):
    """One action of a user, for example "moved a box" or "added 10k annotations".

    The actor columns have no foreign key: the local user has no row, and an auth proxy does
    not always send a user id.

    Attributes:
        action_id: The id of the action.
        created_at: The time of the action, in UTC.
        dataset_id: The dataset of the changed entities.
        collection_id: The collection of the changed entities.
        actor_user_id: The id of the user. None for the local user.
        actor_email: The email of the user. None for the local user.
        actor_role: The role of the user.
        source: The entry point through which the change came.
        action_type: The kind of action, for example `annotation.update_geometry`.
        group_id: The id that joins the actions of one gesture that sends several requests.
        summary: The count, source and actor of a bulk action that has no records.
        reverts_action_id: The action that this action reverts. Reserved for undo.
    """

    __tablename__ = "change_action"

    action_id: UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    dataset_id: UUID = Field(index=True)
    collection_id: UUID | None = None
    actor_user_id: UUID | None = None
    actor_email: str | None = None
    actor_role: str | None = None
    source: ChangeSource = Field(sa_type=AutoString)
    action_type: str
    group_id: UUID | None = None
    summary: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    reverts_action_id: UUID | None = None


class ChangeRecordTable(SQLModel, table=True):
    """The change of one entity in an action, with the full entity before and after.

    The id columns have no foreign key: the entity can be deleted, and the record must not
    block that delete. The enum columns are strings, so a new entity type needs no migration.

    Attributes:
        record_id: The id of the record.
        action_id: The action that contains this record.
        created_at: The time of the action. A copy, so that the history index covers it.
        owner_sample_id: The sample whose history shows this change, for example the image of
            an annotation.
        entity_type: The kind of the changed entity.
        entity_id: The id of the changed entity.
        op: What the change did to the entity.
        frame_index: The frame of a video or the tick of an MCAP sequence. None otherwise.
        before: The entity before the change. None for a create.
        after: The entity after the change. None for a delete.
    """

    __tablename__ = "change_record"
    __table_args__ = (
        Index("ix_change_record_owner_sample_id_created_at", "owner_sample_id", "created_at"),
    )

    record_id: UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    action_id: UUID = Field(index=True)
    created_at: datetime
    owner_sample_id: UUID
    entity_type: ChangeEntityType = Field(sa_type=AutoString)
    entity_id: UUID = Field(index=True)
    op: ChangeOp = Field(sa_type=AutoString)
    frame_index: int | None = None
    before: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    after: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))

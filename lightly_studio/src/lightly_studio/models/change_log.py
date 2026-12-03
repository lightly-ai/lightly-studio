"""The change log: who changed an annotation or caption, when, and what it was before.

One `ChangeActionTable` row is one thing a user does, for example "moved a box". It has one
`ChangeRecordTable` row for each entity that the action changed, with the full entity before
and after.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, Column, Index
from sqlmodel import AutoString, Field, SQLModel


class ChangeSource(str, Enum):
    """The entry point through which a change came."""

    UI = "ui"
    API = "api"
    SDK = "sdk"
    OPERATOR = "operator"
    SYSTEM = "system"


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
    """One action of a user, for example "moved a box" or "imported 10k annotations".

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

    action_id: UUID = Field(default_factory=uuid4, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    dataset_id: UUID | None = Field(default=None, index=True)
    collection_id: UUID | None = None
    actor_user_id: UUID | None = None
    actor_email: str | None = None
    actor_role: str | None = None
    source: ChangeSource = Field(sa_type=AutoString)
    action_type: str
    group_id: UUID | None = None
    summary: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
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

    record_id: UUID = Field(default_factory=uuid4, primary_key=True)
    action_id: UUID = Field(index=True)
    created_at: datetime
    owner_sample_id: UUID
    entity_type: ChangeEntityType = Field(sa_type=AutoString)
    entity_id: UUID = Field(index=True)
    op: ChangeOp = Field(sa_type=AutoString)
    frame_index: int | None = None
    before: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    after: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))


class ChangeRecordView(SQLModel):
    """The change of one entity, as the sample history shows it.

    Attributes:
        record_id: The id of the record.
        entity_type: The kind of the changed entity.
        entity_id: The id of the changed entity.
        op: What the change did to the entity.
        frame_index: The frame of a video or the tick of an MCAP sequence. None otherwise.
        before: The entity before the change. None for a create.
        after: The entity after the change. None for a delete.
        before_label_name: The annotation class name in `before`. None for a caption.
        after_label_name: The annotation class name in `after`. None for a caption.
    """

    record_id: UUID
    entity_type: ChangeEntityType
    entity_id: UUID
    op: ChangeOp
    frame_index: int | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    before_label_name: str | None
    after_label_name: str | None


class ChangeActionView(SQLModel):
    """One user action in the history of a sample.

    Attributes:
        action_id: The id of the action.
        created_at: The time of the action.
        actor_user_id: The user who acted. None for a local user or a system action.
        actor_email: The email of the user who acted.
        source: Where the action came from.
        action_type: The kind of action, for example `annotation.update_label`.
        group_id: The id that groups actions of one gesture.
        reverts_action_id: The action that this action reverts.
        records: The changes of the sample's entities in this action.
    """

    action_id: UUID
    created_at: datetime
    actor_user_id: UUID | None
    actor_email: str | None
    source: ChangeSource
    action_type: str
    group_id: UUID | None
    reverts_action_id: UUID | None
    records: list[ChangeRecordView]


class ChangeLogEntryView(SQLModel):
    """One row in the history of a sample.

    An entry is one action, or the consecutive edits of one annotation or caption by one person,
    merged into their net change.

    Attributes:
        entry_id: The id of the newest action in the entry.
        action_ids: The actions in the entry, newest first.
        action_types: The kinds of the actions, oldest first, each kind once.
        created_at: The time of the newest action.
        actor_user_id: The user who acted. None for a local user or a system action.
        actor_email: The email of the user who acted.
        source: Where the actions came from.
        has_net_change: False when the entity ends as it started, for example an annotation
            that was created and deleted again.
        records: The net changes. A merged entry has one record from the `before` of its oldest
            action to the `after` of its newest action.
    """

    entry_id: UUID
    action_ids: list[UUID]
    action_types: list[str]
    created_at: datetime
    actor_user_id: UUID | None
    actor_email: str | None
    source: ChangeSource
    has_net_change: bool
    records: list[ChangeRecordView]

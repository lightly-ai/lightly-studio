"""The interface through which a write names the objects that it changes.

A write runs in a write block of the recorder. A recorder can keep the changes of the block, for
example by comparing the named objects before and after it. The default recorder runs the block
and does nothing else. A request can run more than one write block.

A route also tells the annotation listener (`api.dependencies.annotation_listener`) which samples
its write changed. The two hooks are separate, so a new annotation write calls both.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable, Collection, Iterator
from contextlib import AbstractContextManager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Protocol, TypeAlias
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override  # typing.override needs Python 3.12.

from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType

logger = logging.getLogger(__name__)

IdLookup: TypeAlias = Callable[[], Collection[UUID]]
"""A function that returns the IDs of named objects.

Give one in place of the IDs when the IDs cost a query. A recorder calls it at most once, before
`will_change` or `will_delete` returns. A recorder that keeps nothing does not call it.
"""


class RecordedWrites(Protocol):
    """The writes of one write block while they run. The writes name the objects that they touch.

    A write block can touch objects of different types. A recorder ignores the types that it does
    not know.

    The writes can name an object more than once. The first call decides: the recorder keeps the
    state that it read then, and an object that the block created stays a created object.

    A recorder may flush the session and lock the named objects in each call. See `record`.
    """

    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        """Names existing objects that the next writes may update.

        Call it before the write, because the recorder can read the objects in this call, and
        it can lock them until the next commit. An object that does not change, or does not
        exist, gives no change.

        Args:
            entity_type: The type of the objects.
            entity_ids: The IDs, or an `IdLookup` if they cost a query.
        """

    def will_delete(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        """Names existing objects that the next writes may delete.

        Call it before the write, as `will_change`. A delete can name many objects, so the
        recorder can read them in batches. An object that stays, or does not exist, gives no
        change.

        Args:
            entity_type: The type of the objects.
            entity_ids: The IDs, or an `IdLookup` if they cost a query.
        """

    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        """Names objects that the block created. Call it after the write."""


class WriteRecorder(Protocol):
    """Keeps the changes that writes make."""

    def record(
        self, session: Session, action_type: ActionType
    ) -> AbstractContextManager[RecordedWrites]:
        """Keeps the changes of the block as one unit.

        After the block, the recorder can add the changes to the session. It does not commit. If
        the block raises, the recorder keeps nothing and must let the error through. A block
        without changes is not kept.

        A recorder may flush the session, lock the named objects until the next commit, and read
        and write inside savepoints. A resolver can commit inside the block, which releases the
        locks. Callers of the block write a named object only through the session of the block.

        A write can delete and insert the rows of an object again. So a recorder copies the values
        of the named objects and does not keep the ORM objects.

        If the recorder raises after the block, `record_writes` logs the error and commits the
        write without a record. The recorder flushes its changes in a savepoint, because an error
        outside one can stop that commit. It must not roll back the session and so the write.

        Args:
            session: The session of the writes.
            action_type: The kind of the write block.
        """


class NoRecorder(WriteRecorder):
    """The default recorder. It keeps no changes."""

    @override
    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        """Runs the block and keeps nothing."""
        yield _UnrecordedWrites()


class _UnrecordedWrites(RecordedWrites):
    """Writes that nobody keeps."""

    @override
    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        """Does nothing. It does not call a function in `entity_ids`."""

    @override
    def will_delete(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        """Does nothing. It does not call a function in `entity_ids`."""

    @override
    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        """Does nothing."""


@dataclass(frozen=True)
class _ActiveBlock:
    session: Session
    writes: RecordedWrites


@dataclass
class _ProcessRecorder:
    """Holds the recorder that `get_recorder` returns."""

    recorder: WriteRecorder


_process_recorder = _ProcessRecorder(recorder=NoRecorder())
_active_blocks: ContextVar[tuple[_ActiveBlock, ...]] = ContextVar(
    "write_recorder_blocks", default=()
)


def set_recorder(recorder: WriteRecorder | None) -> None:
    """Sets the recorder of the process. None restores the default, which keeps nothing."""
    _process_recorder.recorder = NoRecorder() if recorder is None else recorder


def get_recorder() -> WriteRecorder:
    """Returns the recorder of the process."""
    return _process_recorder.recorder


def resolve_ids(entity_ids: Collection[UUID] | IdLookup) -> Collection[UUID]:
    """Returns the IDs in `entity_ids`. Calls it first if it is a function."""
    return entity_ids() if callable(entity_ids) else entity_ids


@contextlib.contextmanager
def record_writes(session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
    """Reports the writes of the block to the recorder, then commits the session.

    The block names the objects that it touches on the yielded writes:

        with record_writes(session=session, action_type=...) as writes:
            writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=annotation_ids)
            ...  # Update the annotations.

    Name the objects of a delete with `will_delete`. Give a function, for example a `lambda`,
    when the IDs cost a query.

    Services open the block, not resolvers, because resolvers also make changes that are not
    reported. A block inside another block with the same session joins it, also across a block
    with another session: the outer block gives the action type and commits.

    A recorder may lock the named objects until the next commit, see `WriteRecorder.record`.
    Write a named object only through the session of the block, because a write through another
    session can wait for the lock for ever.

    A resolver can commit inside the block. If the block raises after that, the committed writes
    stay and the recorder does not keep them. Check the input before the block. If a joined block
    raises, let the outer block raise too, because the names of the joined block stay.

    Enter and leave the block in the same thread or task. A sync FastAPI dependency with `yield`
    does not do that.

    Args:
        session: The session of the writes.
        action_type: The kind of the write block.
    """
    outer_block = next((block for block in _active_blocks.get() if block.session is session), None)
    if outer_block is not None:
        yield outer_block.writes
        return

    block_done = False
    try:
        with (
            get_recorder().record(session=session, action_type=action_type) as writes,
            _activate_block(block=_ActiveBlock(session=session, writes=writes)),
        ):
            yield writes
            # A write that fails to flush raises here, and not as a failure of the recorder.
            session.flush()
            block_done = True
    except Exception:
        if not block_done:
            raise
        logger.exception("The write recorder failed, so the write has no record.")
    session.commit()


@contextlib.contextmanager
def _activate_block(block: _ActiveBlock) -> Iterator[None]:
    """Lets the blocks inside this one find `block`."""
    token = _active_blocks.set((*_active_blocks.get(), block))
    try:
        yield
    finally:
        _active_blocks.reset(token)

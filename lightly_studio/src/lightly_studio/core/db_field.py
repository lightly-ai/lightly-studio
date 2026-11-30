"""Database field descriptor."""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Any, ClassVar, Generic, Protocol, TypeVar, cast
from uuid import UUID

from sqlalchemy.orm import InstrumentedAttribute, Mapped
from sqlalchemy.orm.attributes import set_committed_value

from lightly_studio.core import sample_writes
from lightly_studio.core.sample_writes import WriteBatch
from lightly_studio.models.collection import SampleType
from lightly_studio.transport import active_transport

T = TypeVar("T")


class _DBFieldOwner(Protocol):
    inner: Any
    sample_type: ClassVar[SampleType]

    @property
    def sample_id(self) -> UUID: ...


class DBField(Generic[T]):
    """Descriptor for a database-backed field.

    Provides interface to a SQLAlchemy model field. Setting the field writes it through the
    transport. The owner class must implement the inner attribute, the sample_id property
    and the sample_type class attribute.
    """

    __slots__ = ("_field_name", "_sqla_descriptor")
    """Store the SQLAlchemy descriptor for accessing the field, and the field name."""

    def __init__(self, sqla_descriptor: Mapped[T]) -> None:
        """Initialize the DBField with a SQLAlchemy descriptor."""
        self._sqla_descriptor = sqla_descriptor
        # `col()` types the table attribute as `Mapped`, but it is an `InstrumentedAttribute`.
        self._field_name = cast(InstrumentedAttribute[T], sqla_descriptor).key

    def __get__(self, obj: _DBFieldOwner | None, owner: type | None = None) -> T:
        """Get the value of the field from the database."""
        if obj is None:
            raise RuntimeError("DBField must be accessed via an instance, not the class")
        # Delegate to SQLAlchemy's descriptor.
        value: T = self._sqla_descriptor.__get__(obj.inner, type(obj.inner))
        return value

    def __set__(self, obj: _DBFieldOwner, value: T) -> None:
        """Set the value of the field through the transport.

        Outside a `with dataset.batch():` block, the value is sent at once. In the block, it
        is sent when the block ends. The local copy of the field gets the value at once.
        """
        with _write_batch() as write_batch:
            write_batch.update_fields(
                sample_type=obj.sample_type,
                sample_id=obj.sample_id,
                fields={self._field_name: value},
            )
        # The row is up to date, so it must not write the value again.
        set_committed_value(obj.inner, self._field_name, value)


def _write_batch() -> AbstractContextManager[WriteBatch]:
    if active_transport.is_remote():
        sample_writes.count_single_write()
    return sample_writes.batch(transport=active_transport.get_transport())

"""Test support for the tests of the sample write check."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session

from lightly_studio.api.dependencies.authorization import ActionBase
from lightly_studio.errors import ForbiddenError


class DenyAllSamples:
    """Records each call and denies it."""

    def __init__(self) -> None:
        self.calls: list[tuple[ActionBase, set[UUID]]] = []

    def check(self, session: Session, action: ActionBase, sample_ids: Collection[UUID]) -> None:  # noqa: ARG002
        self.calls.append((action, set(sample_ids)))
        raise ForbiddenError("You may not change these samples.")


class AllowAllSamples:
    """Allows each write."""

    def check(self, session: Session, action: ActionBase, sample_ids: Collection[UUID]) -> None:
        pass

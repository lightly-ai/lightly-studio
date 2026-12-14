"""Helpers for tests of the change log."""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.change_log.recorder import Change


class ListRecorder:
    """A recorder that keeps each change in a list."""

    def __init__(self) -> None:
        self.calls: list[tuple[Session, Change]] = []

    @property
    def is_recording(self) -> bool:
        return True

    def record(self, session: Session, change: Change) -> None:
        self.calls.append((session, change))

    @property
    def changes(self) -> list[Change]:
        return [change for _, change in self.calls]

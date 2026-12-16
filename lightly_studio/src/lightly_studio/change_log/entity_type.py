"""The kinds of object that writes report to the change log."""

from __future__ import annotations

from enum import Enum


class EntityType(str, Enum):
    """The kind of an object whose changes the change log keeps.

    A deployment that keeps a change log stores the value, so do not rename one.

    Attributes:
        ANNOTATION: An annotation, with its box, mask, polygons, cuboid or temporal span. The
            writes do not name the interpolated cuboids that an interpolation creates or
            replaces. They name one that a user changes or deletes.
    """

    ANNOTATION = "annotation"

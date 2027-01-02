"""The kinds of object that writes name."""

from __future__ import annotations

from enum import Enum


class EntityType(str, Enum):
    """The kind of an object that a write changes.

    A recorder can store the value, so do not rename one.

    Attributes:
        ANNOTATION: An annotation, with its box, mask, polygons, cuboid or temporal span. The
            writes do not name the interpolated cuboids that an interpolation creates or
            replaces. They name one that a user changes or deletes.
        CAPTION: A caption, with its temporal span.
    """

    ANNOTATION = "annotation"
    CAPTION = "caption"

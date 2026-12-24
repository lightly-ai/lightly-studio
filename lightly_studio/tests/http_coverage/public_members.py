"""The public members of the Python API that must work after `ls.connect()`."""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any

import lightly_studio as ls
from lightly_studio.core.annotation.annotation import Annotation
from lightly_studio.core.dataset import Dataset
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.image.transport_image_dataset_evaluate import TransportImageDatasetEvaluate
from lightly_studio.core.mcap.component import McapComponent
from lightly_studio.core.mcap.recording import Recording
from lightly_studio.core.mcap.sequence import McapSequence
from lightly_studio.core.sample import Sample, SampleMetadata
from lightly_studio.core.transport_dataset_export import (
    TransportImageDatasetExport,
    TransportVideoFrameDatasetExport,
)
from lightly_studio.core.video.transport_video_dataset_export import TransportVideoDatasetExport
from lightly_studio.sampling.sample import Sampling

# The concrete subclasses of these classes are public.
_BASE_CLASSES: tuple[type[Any], ...] = (Dataset, Sample, Annotation)
_CLASSES: tuple[type[Any], ...] = (
    DatasetQuery,
    McapComponent,
    McapSequence,
    Recording,
    SampleMetadata,
    Sampling,
    TransportImageDatasetEvaluate,
    TransportImageDatasetExport,
    TransportVideoFrameDatasetExport,
    TransportVideoDatasetExport,
    ls.McapDataset,
)
_PUBLIC_OPERATORS = frozenset({"__getitem__", "__iter__", "__setitem__"})


@dataclass(frozen=True)
class PublicMember:
    """A public method or property.

    Attributes:
        owner: The class that defines the member.
        name: The name of the member.
    """

    owner: type[Any]
    name: str

    @property
    def key(self) -> str:
        """The name of the member with its class, for example `Dataset.match`."""
        return f"{self.owner.__name__}.{self.name}"

    @property
    def setter_key(self) -> str:
        """The name of the setter of the member, for example `Sample.tags (set)`."""
        return f"{self.key} (set)"

    @property
    def keys(self) -> list[str]:
        """The name of the member, and the name of its setter if there is one."""
        value = vars(self.owner)[self.name]
        has_setter = isinstance(value, property) and value.fset is not None
        return [self.key, self.setter_key] if has_setter else [self.key]


def get_public_members() -> list[PublicMember]:
    """Get the public methods and properties of the Python API, without duplicates."""
    classes = [*_CLASSES]
    for base_class in _BASE_CLASSES:
        classes.extend(get_concrete_subclasses(base_class=base_class))
    members = {
        member.key: member for class_ in classes for member in _get_members_of_class(class_=class_)
    }
    return list(members.values())


def get_concrete_subclasses(base_class: type[Any]) -> list[type[Any]]:
    """Get the subclasses of a class in `lightly_studio` that are not abstract."""
    subclasses = []
    for subclass in base_class.__subclasses__():
        if not subclass.__module__.startswith("lightly_studio."):
            continue
        if not inspect.isabstract(subclass):
            subclasses.append(subclass)
        subclasses.extend(get_concrete_subclasses(base_class=subclass))
    return subclasses


def _get_members_of_class(class_: type[Any]) -> list[PublicMember]:
    """Get the public members of a class. An inherited member belongs to its base class."""
    members: dict[str, PublicMember] = {}
    for owner in class_.__mro__:
        if not owner.__module__.startswith("lightly_studio."):
            continue
        for name, value in vars(owner).items():
            is_public = not name.startswith("_") or name in _PUBLIC_OPERATORS
            is_callable = isinstance(value, (classmethod, property, staticmethod))
            if is_public and (is_callable or inspect.isfunction(value)):
                members.setdefault(name, PublicMember(owner=owner, name=name))
    return list(members.values())

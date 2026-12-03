"""Handler for database operations related to annotation labels."""

from .create import create
from .delete import delete
from .get_all import (
    get_all,
    get_all_sorted_alphabetically,
)
from .get_annotation_counts import get_annotation_counts
from .get_by_id import get_by_id
from .get_by_ids import get_by_ids
from .get_by_label_name import get_by_label_name
from .get_or_create_by_names import get_or_create_by_names
from .names_by_ids import names_by_ids
from .set_color import set_color
from .update import update

__all__ = [
    "create",
    "delete",
    "get_all",
    "get_all_sorted_alphabetically",
    "get_annotation_counts",
    "get_by_id",
    "get_by_ids",
    "get_by_label_name",
    "get_or_create_by_names",
    "names_by_ids",
    "set_color",
    "update",
]

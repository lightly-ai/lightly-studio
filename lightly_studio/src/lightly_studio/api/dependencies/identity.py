"""The user and the role that send a request.

`get_identity` is a replaceable dependency, a field of `api.replaceable.Replaceable`. The
default returns the local user. A deployment behind an auth proxy replaces it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

_EMAIL_HEADER = "X-User-Email"
_ROLE_HEADER = "X-User-Role"
_USER_ID_HEADER = "X-User-Id"
_USER_HEADERS = (_EMAIL_HEADER, _ROLE_HEADER, _USER_ID_HEADER)


class Role(str, Enum):
    """The role of a user."""

    VIEWER = "viewer"
    LABELER = "labeler"
    EDITOR = "editor"
    ADMIN = "admin"


@dataclass(frozen=True)
class Identity:
    """The user that sends a request.

    Attributes:
        email: The email of the user. None for the local user.
        role: The role of the user.
        user_id: The id of the user in the `user_account` table. None for the local user, and
            for a request without the user id header.
    """

    email: str | None
    role: Role
    user_id: UUID | None


LOCAL_USER = Identity(email=None, role=Role.ADMIN, user_id=None)


def get_identity(request: Request) -> Identity:
    """Returns the local user. Every request is the same anonymous admin.

    Raises:
        RuntimeError: If the request carries user headers. They are only valid behind an auth
            proxy, and that deployment replaces this dependency.
    """
    if any(request.headers.getlist(name) for name in _USER_HEADERS):
        raise RuntimeError("User headers are not supported in a local run.")
    return LOCAL_USER


IdentityDep = Annotated[Identity, Depends(get_identity)]

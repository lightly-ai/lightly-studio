from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlmodel import Session

from lightly_studio.transport.local import local_session


def test_persistent_session(persistent_session: Session) -> None:
    session = local_session.persistent_session(feature="Getting MCAP sequences")

    assert session is persistent_session


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
@pytest.mark.usefixtures("patch_collection")
def test_persistent_session__remote(
    connect_transport: Callable[[], None],
) -> None:
    connect_transport()

    with pytest.raises(
        NotImplementedError, match=r"^Getting MCAP sequences over HTTP is not supported yet\.$"
    ):
        local_session.persistent_session(feature="Getting MCAP sequences")

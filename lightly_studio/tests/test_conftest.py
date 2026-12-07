"""Test the `both_transports` fixture."""

from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.database import db_manager
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import create_collection, create_image

pytestmark = pytest.mark.usefixtures("both_transports")


def test_both_transports(request: pytest.FixtureRequest, db_session: Session) -> None:
    collection = create_collection(session=db_session)
    create_image(session=db_session, collection_id=collection.collection_id)

    samples = DatasetQuery(dataset=collection, session=db_session).to_list()

    is_remote = request.node.callspec.params["both_transports"] == "remote"
    assert len(samples) == 1
    assert active_transport.is_remote() == is_remote


@pytest.mark.remote_unsupported("Remote mode blocks the local database.")
def test_both_transports__remote_unsupported() -> None:
    # The fixture gives `db_manager.session` to the app, so check the persistent session.
    db_manager.persistent_session()

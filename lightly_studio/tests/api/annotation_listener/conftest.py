from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api import app as app_module
from lightly_studio.api.replaceable import Replaceable
from lightly_studio.database import db_manager
from tests.api.annotation_listener.helpers import FakeListener


@pytest.fixture
def listener() -> FakeListener:
    return FakeListener()


@pytest.fixture
def client(db_session: Session, listener: FakeListener) -> TestClient:
    app = app_module.create_app(replace=Replaceable(get_annotation_listener=lambda: listener))
    app.dependency_overrides[db_manager._session_dependency] = lambda: db_session
    return TestClient(app)

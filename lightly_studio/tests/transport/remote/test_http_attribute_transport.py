from __future__ import annotations

from uuid import uuid4

import pytest

from lightly_studio.transport.attribute_transport import AttributeTransport
from lightly_studio.transport.remote.http_attribute_transport import HttpAttributeTransport


class TestHttpAttributeTransport:
    def test_get_all(self) -> None:
        transport: AttributeTransport = HttpAttributeTransport()

        with pytest.raises(NotImplementedError, match="not supported on a remote server"):
            transport.get_all(dataset_id=uuid4())

from __future__ import annotations

from uuid import uuid4

import pytest

from lightly_studio.models.attribute import AttributeDefinition
from lightly_studio.transport.attribute_transport import AttributeTransport
from lightly_studio.transport.remote.http_attribute_transport import HttpAttributeTransport


class TestHttpAttributeTransport:
    def test_add(self) -> None:
        transport: AttributeTransport = HttpAttributeTransport()

        with pytest.raises(NotImplementedError, match="not supported on a remote server"):
            transport.add(
                dataset_id=uuid4(),
                definitions=[AttributeDefinition(name="parked", option_names=["yes", "no"])],
            )

    def test_get_all(self) -> None:
        transport: AttributeTransport = HttpAttributeTransport()

        with pytest.raises(NotImplementedError, match="not supported on a remote server"):
            transport.get_all(dataset_id=uuid4())

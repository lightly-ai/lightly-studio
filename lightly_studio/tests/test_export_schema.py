from __future__ import annotations

import json
import sys
from pathlib import Path

from pytest_mock import MockerFixture

from lightly_studio import export_schema


def test_main(tmp_path: Path, mocker: MockerFixture) -> None:
    output_path = tmp_path / "openapi.json"
    mocker.patch.object(sys, "argv", ["export_schema.py", "--output", str(output_path)])

    export_schema.main()

    schema_text = output_path.read_text()
    assert "/api/settings" in json.loads(schema_text)["paths"]
    assert '"contentMediaType": "application/octet-stream"' not in schema_text
    assert '"format": "binary"' in schema_text


def test_mark_file_uploads_as_binary() -> None:
    schema = {
        "properties": {
            "file": {"type": "string", "contentMediaType": "application/octet-stream"},
            "name": {"type": "string"},
        },
        "anyOf": [{"type": "string", "contentMediaType": "application/octet-stream"}],
    }

    export_schema._mark_file_uploads_as_binary(schema=schema)

    assert schema == {
        "properties": {
            "file": {"type": "string", "format": "binary"},
            "name": {"type": "string"},
        },
        "anyOf": [{"type": "string", "format": "binary"}],
    }

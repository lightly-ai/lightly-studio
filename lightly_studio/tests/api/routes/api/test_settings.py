from __future__ import annotations

from fastapi.testclient import TestClient

from lightly_studio.api.routes.api.status import HTTP_STATUS_OK


def test_get_settings(test_client: TestClient) -> None:
    response = test_client.get("/api/settings")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["grid_view_sample_rendering"] == "contain"
    assert response.json()["key_toolbar_slic"] == "a"


def test_set_settings(test_client: TestClient) -> None:
    current_settings = test_client.get("/api/settings").json()

    response = test_client.post(
        "/api/settings",
        json={**current_settings, "grid_view_sample_rendering": "cover", "key_go_back": "b"},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["grid_view_sample_rendering"] == "cover"
    assert response.json()["key_go_back"] == "b"
    stored_settings = test_client.get("/api/settings").json()
    assert stored_settings["grid_view_sample_rendering"] == "cover"
    assert stored_settings["key_go_back"] == "b"

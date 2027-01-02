"""Test module for the Server class."""

from __future__ import annotations

import socket as socket_module
from pathlib import Path
from socket import AF_INET, SOCK_STREAM, socket

import pytest
from brotli_asgi import BrotliMiddleware
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from starlette.middleware.trustedhost import TrustedHostMiddleware

from lightly_studio.api import server as server_module
from lightly_studio.api.app import app
from lightly_studio.api.routes import webapp
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.api.server import Server, _is_ipv6_available
from lightly_studio.dataset import env


def test_lifespan_calls_startup_all(mocker: MockerFixture) -> None:
    """Operator startup_all is called when the app starts."""
    mock_registry = mocker.patch("lightly_studio.api.app.operator_registry")
    with TestClient(app):
        mock_registry.startup_all.assert_called_once()


def test_lifespan_calls_shutdown_all(mocker: MockerFixture) -> None:
    """Operator shutdown_all is called when the app shuts down."""
    mock_registry = mocker.patch("lightly_studio.api.app.operator_registry")
    with TestClient(app):
        pass
    mock_registry.shutdown_all.assert_called_once()


def test_lifespan_shutdown_all_called_even_if_startup_raises(mocker: MockerFixture) -> None:
    """Operator shutdown_all and db_manager.close still run if startup_all raises."""
    mock_registry = mocker.patch("lightly_studio.api.app.operator_registry")
    mock_db = mocker.patch("lightly_studio.api.app.db_manager")
    mock_registry.startup_all.side_effect = RuntimeError("startup failed")
    with pytest.raises(RuntimeError), TestClient(app):
        pass
    mock_registry.shutdown_all.assert_called_once()
    mock_db.close.assert_called_once()


def test_lifespan_db_close_called_even_if_shutdown_all_raises(mocker: MockerFixture) -> None:
    """db_manager.close still runs if shutdown_all raises."""
    mock_registry = mocker.patch("lightly_studio.api.app.operator_registry")
    mock_db = mocker.patch("lightly_studio.api.app.db_manager")
    mock_registry.shutdown_all.side_effect = RuntimeError("shutdown failed")
    with pytest.raises(RuntimeError), TestClient(app):
        pass
    mock_db.close.assert_called_once()


def test_server_initialization() -> None:
    """Test that the Server class initializes correctly."""
    host = "127.0.0.1"
    port = 8000
    server = Server(host, port)

    assert server.host == host
    assert server.port == port


def test_server_create_uvicorn_server__given_app() -> None:
    """Test that the uvicorn server of a Server runs the given app."""
    custom_app = FastAPI()

    served_app = _served_app(Server(app=custom_app))

    assert served_app.app is custom_app


@pytest.mark.parametrize("host", ["localhost:8001", "127.0.0.1:8001", "[::1]:8001"])
def test_server_create_uvicorn_server__accepts_local_host(host: str) -> None:
    served_app = _served_app(Server(host="127.0.0.1"))

    response = TestClient(served_app).get("/healthz", headers={"Host": host})

    assert response.status_code == HTTP_STATUS_OK


def test_server_create_uvicorn_server__rejects_other_host() -> None:
    served_app = _served_app(Server(host="127.0.0.1"))

    response = TestClient(served_app).get("/healthz", headers={"Host": "attacker.example.com:8001"})

    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_server_create_uvicorn_server__accepts_extra_host(mocker: MockerFixture) -> None:
    mocker.patch.object(env, "LIGHTLY_STUDIO_ALLOWED_HOSTS", ["studio.example.com"])
    served_app = _served_app(Server(host="127.0.0.1"))

    response = TestClient(served_app).get("/healthz", headers={"Host": "studio.example.com"})

    assert response.status_code == HTTP_STATUS_OK


def test__allowed_hosts() -> None:
    loopback = ["localhost", "127.0.0.1", "[::1]"]
    assert server_module._allowed_hosts(host="0.0.0.0", extra_hosts=["a.com"]) == ["*"]
    assert server_module._allowed_hosts(host="::", extra_hosts=[]) == ["*"]
    assert server_module._allowed_hosts(host="", extra_hosts=[]) == ["*"]
    assert server_module._allowed_hosts(host="localhost", extra_hosts=[]) == [
        *loopback,
        "localhost",
    ]
    assert server_module._allowed_hosts(host="my-host", extra_hosts=["a.com"]) == [
        *loopback,
        "my-host",
        "a.com",
    ]
    assert server_module._allowed_hosts(host="fe80::1", extra_hosts=[]) == [*loopback, "[fe80::1]"]


def test_server_static_webapp(mocker: MockerFixture, tmp_path: Path) -> None:
    # Stub files instead of a real webapp build, so the test does not need the frontend build
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "favicon.png").write_bytes(b"png")
    (tmp_path / "_app").mkdir()
    (tmp_path / "_app" / "version.json").write_text("{}")
    mocker.patch.object(webapp, "webapp_dir", tmp_path)
    mocker.patch.object(webapp, "index_file", tmp_path / "index.html")
    client = TestClient(app)

    # check webapp index file being returned for all non-file paths
    static_webapp = client.get("/")
    assert static_webapp.status_code == HTTP_STATUS_OK
    assert static_webapp.headers["content-type"] == "text/html; charset=utf-8"

    static_webapp = client.get("/index.html")
    assert static_webapp.status_code == HTTP_STATUS_OK
    assert static_webapp.headers["content-type"] == "text/html; charset=utf-8"
    assert static_webapp.headers["cache-control"] == "no-cache, no-store, must-revalidate"

    static_webapp = client.get("/deeper/path/")
    assert static_webapp.status_code == HTTP_STATUS_OK
    assert static_webapp.headers["content-type"] == "text/html; charset=utf-8"

    # check that we otherwise try to resolve files
    static_file = client.get("/favicon.png")
    assert static_file.status_code == HTTP_STATUS_OK
    assert static_file.headers["content-type"] == "image/png"
    assert static_file.headers["cache-control"] == "public, max-age=604800, immutable"

    static_file = client.get("/_app/version.json")
    assert static_file.status_code == HTTP_STATUS_OK
    assert "json" in static_file.headers["content-type"]

    static_file = client.get("/non-existing-file.png")
    assert static_file.status_code == HTTP_STATUS_NOT_FOUND
    assert static_file.json() == {"error": "File 'non-existing-file.png' not found."}


def test_server_static_webapp__absolute_path(mocker: MockerFixture, tmp_path: Path) -> None:
    webapp_dir = tmp_path / "webapp"
    webapp_dir.mkdir()
    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("secret content")
    mocker.patch.object(webapp, "webapp_dir", webapp_dir)
    client = TestClient(app)

    # The double slash makes the route path absolute.
    response = client.get(f"http://testserver/{secret_file}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert "secret content" not in response.text


def test_server_static_webapp__parent_path(mocker: MockerFixture, tmp_path: Path) -> None:
    webapp_dir = tmp_path / "webapp"
    webapp_dir.mkdir()
    (tmp_path / "secret.txt").write_text("secret content")
    mocker.patch.object(webapp, "webapp_dir", webapp_dir)
    client = TestClient(app)

    # The client removes a plain ".." segment, the encoded one reaches the server.
    response = client.get("/%2e%2e/secret.txt")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert "secret content" not in response.text


def test_server_static_webapp__parent_path_without_suffix(
    mocker: MockerFixture, tmp_path: Path
) -> None:
    webapp_dir = tmp_path / "webapp"
    webapp_dir.mkdir()
    (webapp_dir / "index.html").write_text("<html></html>")
    mocker.patch.object(webapp, "webapp_dir", webapp_dir)
    mocker.patch.object(webapp, "index_file", webapp_dir / "index.html")
    client = TestClient(app)

    response = client.get("/%2e%2e/secret")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_server_static_webapp__null_byte(mocker: MockerFixture, tmp_path: Path) -> None:
    mocker.patch.object(webapp, "webapp_dir", tmp_path)
    client = TestClient(app)

    response = client.get("/file%00.png")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_server_static_webapp__no_index_file(mocker: MockerFixture, tmp_path: Path) -> None:
    mocker.patch.object(webapp, "index_file", tmp_path / "index.html")
    client = TestClient(app)

    with pytest.raises(RuntimeError, match="Did you forget to build the webapp"):
        client.get("/")


def test_app_has_brotli_middleware() -> None:
    middleware_classes = [middleware.cls for middleware in app.user_middleware]

    assert BrotliMiddleware in middleware_classes  # type: ignore[comparison-overlap]


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_app_allows_local_vite_origin(origin: str) -> None:
    response = TestClient(app).get("/healthz", headers={"Origin": origin})

    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers


def test_app_does_not_allow_other_origin() -> None:
    client = TestClient(app)

    response = client.get("/healthz", headers={"Origin": "https://attacker.example.com"})
    preflight = client.options(
        "/api/collections",
        headers={
            "Origin": "https://attacker.example.com",
            "Access-Control-Request-Method": "DELETE",
        },
    )

    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-origin" not in preflight.headers


def test__get_available_port__preferred_port_in_use() -> None:
    """Test that a different port is returned if the preferred port is used."""
    host = "localhost"
    port = 8001

    # Bind to the preferred port to simulate it being in use.
    s = socket(AF_INET, SOCK_STREAM)
    s.bind((host, port))
    s.listen(1)

    server = Server(host, port)
    s.close()
    assert server.port != port


def test__is_ipv6_available(mocker: MockerFixture) -> None:
    mock_socket = mocker.patch("lightly_studio.api.server.socket.socket")
    # Test True
    assert _is_ipv6_available() is True
    mock_socket.assert_called_with(socket_module.AF_INET6, socket_module.SOCK_STREAM)
    mock_socket.return_value.__enter__.return_value.bind.assert_called_with(("::1", 0))

    # Test False
    mock_socket.return_value.__enter__.return_value.bind.side_effect = OSError
    assert _is_ipv6_available() is False


def _served_app(server: Server) -> TrustedHostMiddleware:
    """Get the app that the uvicorn server of the given server runs."""
    served_app = server.create_uvicorn_server().config.app
    assert isinstance(served_app, TrustedHostMiddleware)
    return served_app

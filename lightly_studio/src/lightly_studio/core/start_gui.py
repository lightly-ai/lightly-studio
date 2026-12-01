"""Module to launch the GUI."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import webbrowser
from dataclasses import dataclass

import uvicorn
from fastapi import FastAPI

from lightly_studio.api.server import Server
from lightly_studio.database import db_manager
from lightly_studio.resolvers import collection_resolver, sample_resolver
from lightly_studio.transport import active_transport
from lightly_studio.transport.remote.http_transport import HttpTransport

logger = logging.getLogger(__name__)


def start_gui(
    host: str | None = None,
    port: int | None = None,
    open_browser: bool = True,
) -> Server:
    """Launch the web interface for the loaded dataset.

    This call blocks until the server stops.

    Args:
        host: Host to bind the server to. Falls back to LIGHTLY_STUDIO_HOST env var.
        port: Port to bind the server to. Falls back to LIGHTLY_STUDIO_PORT env var.
        open_browser: Whether to open the URL in a browser once the server is ready.

    Returns:
        The Server instance.

    Raises:
        RuntimeError: If the Python client is connected to a remote server.
    """
    _raise_if_remote()
    _validate_has_samples()
    return _serve(server=Server(host=host, port=port), open_browser=open_browser)


def serve_app(
    app: FastAPI,
    host: str | None = None,
    port: int | None = None,
    open_browser: bool = True,
) -> Server:
    """Launch the given app. The database can have no samples.

    Use it for a server that starts empty and gets its datasets later. This call blocks until
    the server stops.

    Args:
        app: The FastAPI app to serve.
        host: Host to bind the server to. Falls back to LIGHTLY_STUDIO_HOST env var.
        port: Port to bind the server to. Falls back to LIGHTLY_STUDIO_PORT env var.
        open_browser: Whether to open the URL in a browser once the server is ready.

    Returns:
        The Server instance.
    """
    return _serve(server=Server(host=host, port=port, app=app), open_browser=open_browser)


def _serve(server: Server, open_browser: bool) -> Server:
    """Run the server until it stops."""
    uvicorn_server = server.create_uvicorn_server()

    logger.info(f"Open the LightlyStudio GUI under: {server.url}")

    if open_browser:
        threading.Thread(
            target=_open_browser_when_ready,
            args=(uvicorn_server, server.url),
            daemon=True,
            name="lightly-studio-browser-opener",
        ).start()

    try:
        _run_uvicorn_server(uvicorn_server)
    except KeyboardInterrupt:
        # Uvicorn shuts down gracefully on Ctrl+C and then raises the captured SIGINT again
        logger.info("LightlyStudio GUI stopped.")
    return server


def _open_browser_when_ready(uvicorn_server: uvicorn.Server, url: str) -> None:
    """Open the browser at url once the uvicorn server starts accepting connections."""
    while not uvicorn_server.started and not uvicorn_server.should_exit:
        time.sleep(0.1)
    if not uvicorn_server.started:
        return
    try:
        webbrowser.open(url)
    except webbrowser.Error:
        logger.debug("No runnable browser found; skipping auto-open.", exc_info=True)


@dataclass
class _GuiBackgroundState:
    # Store background execution details so stop can target the right server.
    uvicorn_server: uvicorn.Server
    thread: threading.Thread


_GUI_BACKGROUND_STATE: _GuiBackgroundState | None = None


def start_gui_background(
    host: str | None = None,
    port: int | None = None,
) -> Server:
    """Launch the web interface in a background thread.

    Args:
        host: Host to bind the server to. Falls back to LIGHTLY_STUDIO_HOST env var.
        port: Port to bind the server to. Falls back to LIGHTLY_STUDIO_PORT env var.

    Returns:
        The Server instance.

    Raises:
        RuntimeError: If the Python client is connected to a remote server.
    """
    global _GUI_BACKGROUND_STATE  # noqa: PLW0603
    # TODO(Malte, 01/26): Handle start when a background server is already running.

    _raise_if_remote()
    _validate_has_samples()

    server = Server(host=host, port=port)
    uvicorn_server = server.create_uvicorn_server()

    thread = threading.Thread(
        target=_run_uvicorn_server,
        args=(uvicorn_server,),
        daemon=True,
        name="lightly-studio-gui",
    )
    state = _GuiBackgroundState(uvicorn_server=uvicorn_server, thread=thread)
    _GUI_BACKGROUND_STATE = state

    logger.info(f"Open the LightlyStudio GUI under: {server.url}")

    thread.start()
    # TODO(Malte, 01/26): Wait for server startup and surface background errors.
    return server


def stop_gui_background() -> None:
    """Stop the background GUI server."""
    global _GUI_BACKGROUND_STATE  # noqa: PLW0603
    state = _GUI_BACKGROUND_STATE
    if state is None:
        # TODO(Malte, 01/26): Handle stop when no background server is running.
        return

    state.uvicorn_server.should_exit = True
    state.thread.join()
    _GUI_BACKGROUND_STATE = None
    # TODO(Malte, 01/26): Handle background server shutdown failures.


def _run_uvicorn_server(uvicorn_server: uvicorn.Server) -> None:
    """Start a Uvicorn server, handling notebook event loops."""
    # Notebook environments (Colab/Jupyter) already run an event loop.
    # We do this to support running the app in a notebook environment.
    # Reuse the same server instance so serve/run share the same lifecycle state.
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        loop.create_task(uvicorn_server.serve())
        return

    # start the app with connection limits and timeouts
    uvicorn_server.run()


def _raise_if_remote() -> None:
    transport = active_transport.get_transport()
    if isinstance(transport, HttpTransport):
        raise RuntimeError(
            "Cannot start the GUI while the Python client is connected to a remote server. "
            f"Open the GUI of the server at {transport.api_url}"
        )


def _validate_has_samples() -> None:
    """Validate that there are samples in the database before starting GUI.

    Raises:
        ValueError: If no datasets are found or if no samples exist in any dataset.
    """
    session = db_manager.persistent_session()

    # Check if any datasets exist
    datasets = collection_resolver.get_all(session=session, offset=0, limit=1)

    if not datasets:
        raise ValueError(
            "No datasets found. Please load a dataset using Dataset class methods "
            "(e.g., add_images_from_path(), add_samples_from_yolo(), etc.) "
            "before starting the GUI."
        )

    # Check if there are any samples in the first dataset
    first_dataset = datasets[0]
    sample_count = sample_resolver.count_by_collection_id(
        session=session, collection_id=first_dataset.collection_id
    )

    if sample_count == 0:
        raise ValueError(
            "No images have been indexed for the first dataset. "
            "Please ensure your dataset contains valid images and try loading again."
        )

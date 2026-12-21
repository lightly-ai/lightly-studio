"""This module contains the API routes for managing collections."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

from lightly_studio.errors import WebappFileNotFoundError

app_router = APIRouter()

# Get the current project root directory
project_root = Path(__file__).resolve().parent.parent.parent

webapp_dir = (project_root / "dist_lightly_studio_view_app").resolve()

index_file = webapp_dir / "index.html"

NO_CACHE_HEADERS = {
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}

# The browser must get the current version of these files after an upgrade
NO_CACHE_FILE_NAMES = {"index.html", "version.json"}

# Static assets have content hashes in their names, so they are immutable
IMMUTABLE_CACHE_HEADERS = {
    "Cache-Control": "public, max-age=604800, immutable",
}


@app_router.get("/{path:path}", include_in_schema=False)
async def serve_static_webapp_files_or_default_index_file(
    path: str,
) -> FileResponse:
    """Serve static files of webapp or serve the index.html file.

    Try to serve static files with file extensions or return 404.
    If no file extension, return the main webapp index.html.
    A path outside the webapp folder gives 404.
    """
    file_path = _resolve_inside_webapp_dir(path=path)
    if not file_path.suffix:
        return FileResponse(_get_index_file(), headers=NO_CACHE_HEADERS)
    if not file_path.is_file():
        raise WebappFileNotFoundError(f"File '{path}' not found.")

    if file_path.name in NO_CACHE_FILE_NAMES:
        return FileResponse(file_path, headers=NO_CACHE_HEADERS)
    return FileResponse(file_path, headers=IMMUTABLE_CACHE_HEADERS)


def _resolve_inside_webapp_dir(path: str) -> Path:
    """Resolve the request path in the webapp folder.

    Raises:
        WebappFileNotFoundError: The path is outside the webapp folder or is not a valid path.
    """
    try:
        file_path = (webapp_dir / path).resolve()
    except ValueError as error:
        # A null byte in the path
        raise WebappFileNotFoundError(f"File '{path}' not found.") from error
    if not file_path.is_relative_to(webapp_dir):
        raise WebappFileNotFoundError(f"File '{path}' not found.")
    return file_path


def _get_index_file() -> Path:
    """Return the index.html file of the webapp build.

    The file is checked at request time, so that the package imports without a webapp build.
    """
    if not index_file.is_file():
        raise RuntimeError(f"No index file '{index_file}'. Did you forget to build the webapp?")
    return index_file

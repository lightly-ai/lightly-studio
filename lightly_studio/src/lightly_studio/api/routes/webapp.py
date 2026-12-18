"""This module contains the API routes for managing collections."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .api.status import HTTP_STATUS_NOT_FOUND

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
    if not Path(path).suffix:
        return FileResponse(_get_index_file(), headers=NO_CACHE_HEADERS)

    file_path = (webapp_dir / path).resolve()
    is_inside_webapp_dir = file_path.is_relative_to(webapp_dir)
    if not is_inside_webapp_dir or not file_path.is_file():
        raise HTTPException(
            status_code=HTTP_STATUS_NOT_FOUND,
            detail=f"File '{path}' not found",
        )

    if file_path.name == "version.json":
        return FileResponse(file_path, headers=NO_CACHE_HEADERS)
    return FileResponse(file_path, headers=IMMUTABLE_CACHE_HEADERS)


def _get_index_file() -> Path:
    """Return the index.html file of the webapp build.

    The file is checked at request time, so that the package imports without a webapp build.
    """
    if not index_file.is_file():
        raise RuntimeError(f"No index file '{index_file}'. Did you forget to build the webapp?")
    return index_file

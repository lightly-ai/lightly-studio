"""Versions that decide if a server and a Python client can work together over HTTP."""

API_VERSION = 19
"""Version of the `/api/v1` REST API of the server.

It goes up by 1 when a route or a field is added to `/api/v1`. A breaking change goes to a new
URL, for example `/api/v2`. It does not follow the package version.
"""

MIN_CLIENT_VERSION = "1.5.0"
"""Lowest `lightly-studio` release that the server accepts as an HTTP client."""

MIN_SERVER_API_VERSION = 19
"""Lowest `API_VERSION` of a server that this client can use.

Raise it to the new `API_VERSION` when a public Python method needs a route, a field or a behavior
that older servers do not have. The client then fails at `ls.connect()`, not in the middle of a
script.
"""

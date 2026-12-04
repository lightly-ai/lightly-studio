"""Initialize environment variables for the dataset module."""

from pathlib import Path

from environs import Env

env = Env()
env.read_env()
LIGHTLY_STUDIO_EMBEDDINGS_MODEL_TYPE: str = env.str(
    "LIGHTLY_STUDIO_EMBEDDINGS_MODEL_TYPE", "MOBILE_CLIP"
)
LIGHTLY_STUDIO_MODEL_CACHE_DIR: Path = env.path(
    "LIGHTLY_STUDIO_MODEL_CACHE_DIR", Path.home() / ".cache" / "lightly-studio"
)
LIGHTLY_STUDIO_PROTOCOL: str = env.str("LIGHTLY_STUDIO_PROTOCOL", "http")
LIGHTLY_STUDIO_PORT: int = env.int("LIGHTLY_STUDIO_PORT", 8001)
LIGHTLY_STUDIO_HOST: str = env.str("LIGHTLY_STUDIO_HOST", "localhost")
LIGHTLY_STUDIO_DEBUG: bool = env.bool("LIGHTLY_STUDIO_DEBUG", False)

LIGHTLY_STUDIO_DATABASE_URL: str | None = env.str("LIGHTLY_STUDIO_DATABASE_URL", default=None)

LIGHTLY_STUDIO_API_URL: str | None = env.str("LIGHTLY_STUDIO_API_URL", default=None)
LIGHTLY_STUDIO_TOKEN: str | None = env.str("LIGHTLY_STUDIO_TOKEN", default=None)
LIGHTLY_STUDIO_API_KEY: str | None = env.str("LIGHTLY_STUDIO_API_KEY", default=None)
# Internal: `ls.connect` uses the HTTP transport, not a database connection.
LIGHTLY_STUDIO_HTTP_CLIENT: bool = env.bool("LIGHTLY_STUDIO_HTTP_CLIENT", False)
# Internal: dataset queries go through the local transport. Tests set it until all queries do.
LIGHTLY_STUDIO_TRANSPORT_QUERIES: bool = env.bool("LIGHTLY_STUDIO_TRANSPORT_QUERIES", False)

# Anonymous usage tracking. Covers the Python package and the GUI, which reads the flag back from
# the API. See lightly_studio/analytics/tracking.py.
LIGHTLY_STUDIO_ANALYTICS_ENABLED: bool = env.bool("LIGHTLY_STUDIO_ANALYTICS_ENABLED", True)
# Overrides the project to report against. Unset or empty, it follows the cohort of the
# installation, see lightly_studio/analytics/posthog_project.py.
LIGHTLY_STUDIO_POSTHOG_KEY: str | None = env.str("LIGHTLY_STUDIO_POSTHOG_KEY", default=None)

# The EU instance. The GUI reads this back from the API rather than carrying its own copy. Not an
# environment variable: the key above is the only part worth pointing elsewhere.
LIGHTLY_STUDIO_POSTHOG_HOST: str = "https://eu.i.posthog.com"
# Marks this machine as a Lightly dev or staff machine, so internal usage can be filtered out of
# the product metrics. See lightly_studio/analytics/cohort.py for the alternative marker file,
# which survives recreating the virtualenv.
LIGHTLY_STUDIO_INTERNAL: bool = env.bool("LIGHTLY_STUDIO_INTERNAL", False)

# Reporting of paid service usage (AI-assisted labeling, embedding) to a central service.
# Reports are sent only when both are set. See lightly_studio/usage/usage_reporter.py.
LIGHTLY_STUDIO_USAGE_REPORT_URL: str | None = env.str(
    "LIGHTLY_STUDIO_USAGE_REPORT_URL", default=None
)
# The token this installation presents to the central service, for every call it makes there.
LIGHTLY_STUDIO_SERVICE_TOKEN: str | None = env.str("LIGHTLY_STUDIO_SERVICE_TOKEN", default=None)

LIGHTLY_STUDIO_REMOTE_IMAGE_PROBE_WORKERS: int = max(
    1, env.int("LIGHTLY_STUDIO_REMOTE_IMAGE_PROBE_WORKERS", 32)
)

# The address policy of a remote embedding server, see embed/remote/url_policy.py.
# True keeps every address usable. False requires https and a public address.
LIGHTLY_STUDIO_REMOTE_EMBEDDER_ALLOW_PRIVATE_URLS: bool = env.bool(
    "LIGHTLY_STUDIO_REMOTE_EMBEDDER_ALLOW_PRIVATE_URLS", True
)

LIGHTLY_STUDIO_REQUEST_TIMING_ENABLED: bool = env.bool(
    "LIGHTLY_STUDIO_REQUEST_TIMING_ENABLED", False
)
LIGHTLY_STUDIO_REQUEST_TIMING_ERROR_MS: int = env.int("LIGHTLY_STUDIO_REQUEST_TIMING_ERROR_MS", 200)
LIGHTLY_STUDIO_REQUEST_TIMING_FAIL_ON_ERROR: bool = env.bool(
    "LIGHTLY_STUDIO_REQUEST_TIMING_FAIL_ON_ERROR", False
)

# The AI agent of the GUI chat panel. The agent is off while no API key or no model is set; see
# lightly_studio/agent and lightly_studio/api/features.py.
# The key of the Lightly GenAI gateway. It goes in the X-Gravitee-Api-Key header.
LIGHTLY_STUDIO_LLM_API_KEY: str | None = env.str("LIGHTLY_STUDIO_LLM_API_KEY", default=None)
LIGHTLY_STUDIO_LLM_BASE_URL: str = env.str(
    "LIGHTLY_STUDIO_LLM_BASE_URL", "https://genai-api.lightly.ai/llm/v1"
)
# A model of the gateway that supports tool calling. GET /v1/models lists the served models.
LIGHTLY_STUDIO_AGENT_MODEL: str | None = env.str("LIGHTLY_STUDIO_AGENT_MODEL", default=None)
# How much the agent model reasons before it answers, for example "low", "medium" or "high".
# "none" sends no reasoning setting, for models that cannot reason.
_AGENT_REASONING_EFFORT: str = env.str("LIGHTLY_STUDIO_AGENT_REASONING_EFFORT", "medium")
LIGHTLY_STUDIO_AGENT_REASONING_EFFORT: str | None = (
    None if _AGENT_REASONING_EFFORT == "none" else _AGENT_REASONING_EFFORT
)

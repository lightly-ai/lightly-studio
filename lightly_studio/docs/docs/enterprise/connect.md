# Connect from Python

This guide shows how to connect to your LightlyStudio Enterprise instance from a Python
environment. It is intended for editors and admins who populate or update datasets from Python.
Other users can use the web app without connecting from Python.

After `ls.connect()`, the Python client sends all requests to the REST API of the server. Use
an `https://` URL. The client does not connect to the database, so the server does not need
to expose a database port. The Python API works as in the open-source version, with these
differences:

- The server reads the images, videos and recordings that you add. Use paths in a cloud bucket
  or on a disk that the server can read.
- Your script reads the annotation files, for example a COCO JSON. For YOLO and Pascal VOC it
  also reads the images, and for YouTube-VIS it lists the video folder. The script needs its
  own access to these paths.
- The data is stored on the server and shared with your team.

## Prerequisites

- Editor or admin access to a running LightlyStudio Enterprise instance
- `lightly_studio` installed (`pip install lightly-studio`). Use the same version as the
  server. You can check the server version in the GUI footer.

!!! warning "Upgrade the server and the clients together"
    There is no transition period between versions. When you upgrade the server, upgrade
    `lightly-studio` in every Python environment that runs your scripts at the same time.
    An older client fails at `ls.connect()` with an upgrade message. A newer client fails
    at `ls.connect()` when the server is older.

For hardware guidance for the machine running the Python client, see
[Hardware Requirements](hardware-requirements.md#python-client-requirements).

## Step 1: Get Your Connection Credentials

1. Open your LightlyStudio Enterprise instance in the browser.
2. Open the user menu, click **API keys**, then click **Create API key**. Copy the key. The
   GUI shows it only once.
3. Take note of the URL of your instance, for example `https://your-server`. This is the
   `LIGHTLY_STUDIO_API_URL`.

Admins can use a JWT token instead of an API key for a short test. Go to the `Datasets` page
and click the **"Connect from Python"** button. The dialog shows `LIGHTLY_STUDIO_API_URL` and
`LIGHTLY_STUDIO_TOKEN`. Use them in place of `LIGHTLY_STUDIO_API_KEY` (or `token=` in place
of `api_key=`). The token expires soon, and a script stops with a `PermissionError` when it
does. Use an API key for long jobs. It stays valid until it expires or you revoke it.
Set only one of `LIGHTLY_STUDIO_API_KEY` and `LIGHTLY_STUDIO_TOKEN`, also in `.env` and your
shell. If both are set, `ls.connect()` raises a `ValueError`.

![Connect from Python dialog](../_static/connect_from_python_dialog.jpg){ width="100%" }

## Step 2: Configure Your Environment

=== ".env File (Recommended)"

    Create a `.env` file in your working directory. LightlyStudio reads it automatically.
    Just paste the values you copied from the GUI:

    ```shell title=".env"
    LIGHTLY_STUDIO_API_URL="https://your-server"
    LIGHTLY_STUDIO_API_KEY="ls_..."
    ```

=== "Environment Variables"

    You can also set them as environment variables in your shell.
    ```shell title="export_env_vars.sh"
    export LIGHTLY_STUDIO_API_URL="https://your-server"
    export LIGHTLY_STUDIO_API_KEY="ls_..."
    ```

=== "Pass Parameters Directly"

    You can also pass the values directly to `ls.connect()`. Explicit parameters take precedence
    over environment variables.

    ```python title="connect_explicit.py"
    import lightly_studio as ls

    ls.connect(
        api_url="https://your-server",
        api_key="ls_...",
    )
    ```

## Step 3: Connect and Use the API

```python title="enterprise_connect.py"
import lightly_studio as ls

# Reads LIGHTLY_STUDIO_API_URL and LIGHTLY_STUDIO_API_KEY from .env
ls.connect()

# From here on, the API works as in the open-source version,
# but the data is stored on the server.
dataset = ls.ImageDataset.load("my_dataset")
for sample in list(dataset)[:3]:
    print(f"{sample.file_name} has {len(sample.annotations)} annotations")
```

!!! note
    After `ls.connect()`, all dataset operations go to the server instead of
    a local DuckDB file. You do **not** need to call `ls.start_gui()` — the GUI is already
    running on the enterprise server.

## Next Steps

- [Custom Embeddings](embeddings.md) — use your own embedding model for the
  embedding plot, sampling, and similarity search.
- [Local Storage](local_storage.md) — use local disk or NAS/shared storage in an
  on-premise deployment.
- [Cloud Storage](cloud_storage/index.md) — configure cloud storage credentials so
  the server can read your buckets.

## API Reference for ls.connect()

::: lightly_studio.enterprise.connect

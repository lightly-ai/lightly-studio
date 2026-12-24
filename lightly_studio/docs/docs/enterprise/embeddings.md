# Custom Embeddings

This guide shows how to use your own embedding model with LightlyStudio Enterprise. It is
intended for admins who add data from Python with [`ls.connect()`](connect.md).

After `ls.connect()`, the server ingests your data and embeds it with its built-in models. The
server cannot use an embedder of your Python script, so `ls.register_default_embedder` raises an
error. Instead, compute the vectors yourself and add them with `dataset.add_embeddings`.

## What Works with Your Own Vectors

| Feature | Embedding model |
|---|---|
| Sampling and metadata from Python | Your model, if you pass `embedding_model_name` |
| Embedding plot | The default embedding model of the dataset |
| Similarity search and text axes | The default embedding model of the dataset |

`add_embeddings` does not change the default embedding model. If you ingest with `embed=False` and
only add your own vectors, the dataset has no default embedding model. The embedding plot,
similarity search and text axes are then not available. To use them with a built-in model, keep
embedding turned on in the ingestion and add your own vectors after it.

## Add Your Own Vectors

=== "Local Embedder"

    Your model runs in the Python script, or the script loads vectors that you computed before.

    1. Ingest the data. To skip the built-in model, pass `embed=False`.
    2. Compute one vector for each sample.
    3. Add the vectors with `add_embeddings`.

    ```python title="add_embeddings.py"
    import numpy as np

    import lightly_studio as ls

    ls.connect()

    dataset = ls.ImageDataset.create(name="my_dataset")
    dataset.add_images_from_path(path="s3://my-bucket/images/", embed=False)

    samples = list(dataset)
    # Replace `my_model` with your model.
    embeddings = np.stack([my_model.embed(sample.file_path_abs) for sample in samples])
    dataset.add_embeddings(
        sample_ids=[sample.sample_id for sample in samples],
        embeddings=embeddings,
        embedding_model_name="my_model",
    )

    dataset.query().sampling().diverse(
        n_samples_to_select=100,
        sampling_result_tag_name="diverse_100",
        embedding_model_name="my_model",
    )
    ```

    `file_path_abs` is the path that the server uses. Your script needs its own access to the
    files.

=== "Remote Embedder"

    Your model runs on an embedding server. Follow the steps for a local embedder, but let your
    script call the embedding server to compute the vectors. The enterprise server does not call
    it during the ingestion.

    To serve a model, see
    [Serving an Embedder from a Remote Server](../workflows/embeddings.md#serving-an-embedder-from-a-remote-server).

`embedding_model_name` must not be the name of a built-in model or of another model that an
embedder computes. All vectors with one name must have the same dimension.

`embed=False` does not turn off the embedding of video frames and annotation crops. If the ingestion
method has the argument `embed_frames` or `embed_annotations`, set it to `False` too.

## Search on a Remote Embedder

`ls.register_remote_embedder` tells the enterprise server to embed search queries on your embedding
server. Search uses it only if both are true:

- The `space_key` and the dimension of the embedding server match an embedding model of the
  dataset.
- This embedding model is the default embedding model of the dataset.

```python
ls.register_remote_embedder(
    dataset=dataset, url="https://embedder.example.com", api_key="your-secret-key"
)
```

!!! warning "Not for vectors from `add_embeddings`"
    `add_embeddings` does not set the default embedding model. Search does not use these vectors,
    even if you call `register_remote_embedder` for them. After that call, you also cannot add more
    vectors with the same `embedding_model_name`.

For text search and text axes, the embedding server must implement `TextEmbedder`. For image search,
it must implement `ImageBytesEmbedder`. The dataset stores the URL and the API key in plain text.

## Reach the Remote Embedder

The enterprise server contacts the embedding server when you register it, and sends search queries
to it. The enterprise server must be able to reach the URL.

The enterprise server accepts only an HTTPS URL that resolves to a public address. To use a
model server on your own network or over plain HTTP, set
`LIGHTLY_STUDIO_REMOTE_EMBEDDER_ALLOW_PRIVATE_URLS=true` in the `.env` file of an on-premises
installation.

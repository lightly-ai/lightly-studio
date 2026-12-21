# Cloud Storage

LightlyStudio Enterprise lets admins configure cloud storage credentials centrally.
The server uses them to read your buckets, also for files that Python clients add after
`ls.connect()`. No per-user setup is needed. Read access is enough, except to export MCAP
annotations to a bucket: the server writes them, so this needs write access.

Currently supported: **AWS S3**, **Google Cloud Storage (GCS)**, and
**Azure Blob Storage**.

## How It Works

1. **Admin creates cloud provider credentials** with read access to the storage bucket.
   See the provider-specific setup guides below for step-by-step instructions.
2. **Admin saves the credentials** in the LightlyStudio Enterprise GUI.
3. **Python clients call `ls.connect()`** and add files from the bucket. The server reads them.

## Step 1: Get Your Cloud Credentials

Follow the guide for your cloud provider to create credentials with the required permissions:

- [AWS S3](aws.md)
- [Google Cloud Storage](gcs.md)
- [Azure Blob Storage](azure.md)

## Step 2: Add Credentials in the GUI

1. Open your LightlyStudio Enterprise instance in the browser.
2. Go to the **Datasets** page and click the **Cloud Storage Credentials** button.
   This button is only visible to admins.
3. Select your provider.
4. Enter the credentials requested for the selected provider. For Azure Blob
   Storage, enter the storage account name and a read-only container SAS token.
5. Click **Save Credentials**.

The credentials are now stored on the server. Saving replacement credentials also refreshes
the active server configuration. Python clients do not need to connect again.

## Step 3: Use Cloud Storage from Python

If you have not set up Python access yet, start with
[Connect from Python](../connect.md). After calling `ls.connect()`, the server reads images,
videos and MCAP files from remote paths, so the client needs no credentials for them.
Label files are read by your script. If they are in a bucket, the client needs its own read
access. This applies to the COCO JSON of `add_samples_from_coco`, `add_annotations_from_coco`
and `add_samples_from_coco_caption`, to labelformat input files, and to the annotation MCAPs
of `McapDataset.add_labels_from_folder`. For YOLO and Pascal VOC, the script also reads the
images, and for YouTube-VIS it lists the video folder.

```python title="enterprise_cloud_storage.py"
import lightly_studio as ls

ls.connect()

dataset = ls.ImageDataset.load_or_create(name="s3_dataset")
dataset.add_images_from_path(path="s3://my-bucket/images/")
```

For Google Cloud Storage, use a `gcs://` path:

```python title="enterprise_gcs_storage.py"
import lightly_studio as ls

ls.connect()

dataset = ls.ImageDataset.load_or_create(name="gcs_dataset")
dataset.add_images_from_path(path="gcs://my-bucket/images/")
```

For Azure Blob Storage, use an `abfs://` path:

```python title="enterprise_azure_storage.py"
import lightly_studio as ls

ls.connect()

dataset = ls.ImageDataset.load_or_create(name="azure_dataset")
dataset.add_images_from_path(path="abfs://my-container/images/")
```

!!! note
    To read label files from a bucket, the Python client needs the cloud storage
    dependencies:
    ```shell
    pip install "lightly-studio[cloud-storage]"
    ```
    See [Using Cloud Storage](../../ecosystem/cloud_storage.md) for more details on
    supported cloud operations.

"""Shows egocentric World Engine MCAP recordings in LightlyStudio.

Each recording is from a headset. It has four cameras at 30 Hz: a forward-facing stereo pair
(`/image/camera/vst/...`) and a downward-facing stereo pair (`/image/camera/cv_lower/...`).
It also has a sparse scene point cloud at 2.5 Hz, hand and body poses, and per-frame
quality flags. The point cloud is in the frame of the forward-left camera.

The example also loads the annotations of the recordings: the hand and body skeletons as 3D
line annotations, the task description as a caption on each sequence, and the per-frame
quality flags as tags on the ticks.

Usage:
    1. Go to the `lightly_studio` folder.
    2. Put the `.mcap` files in a folder, for example `datasets/world_engine`.
    3. Run the example:

        uv run src/lightly_studio/examples/example_mcap_world_engine.py

To use other MCAP files, set `EXAMPLES_WORLD_ENGINE_MCAP_PATH` to a file or a folder.
"""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from environs import Env

import lightly_studio as ls
from lightly_studio.core.mcap.reader import McapFileReader
from lightly_studio.core.mcap.sequence import McapSequence
from lightly_studio.database import db_manager
from lightly_studio.models.caption import CaptionCreate
from lightly_studio.transport import active_transport

CAMERA_COMPONENTS = [
    ls.McapComponentSpec(
        name=f"{rig}_{side}",
        mcap_data_type=ls.McapDataType.VIDEO_FRAME,
        topic=f"/image/camera/{rig}/{view}/image",
        camera_info_topic=f"/image/camera/{rig}/{view}/intrinsics",
    )
    for rig in ["vst", "cv_lower"]
    for side, view in [("left", "lview"), ("right", "rview")]
]

POINT_CLOUD_COMPONENT = ls.McapComponentSpec(
    name="scene",
    mcap_data_type=ls.McapDataType.POINT_CLOUD,
    topic="/scene/droid/pointcloud",
    frame_id="left_vst_headcam_1",
)

COMPONENTS = [*CAMERA_COMPONENTS, POINT_CLOUD_COMPONENT]

SYNC_COMPONENT = "vst_left"

# One period of the point cloud, which is at 2.5 Hz. Each group gets the closest point cloud,
# also the groups after the last one. The cameras are at 30 Hz, so each group gets the camera
# frames of its own time.
MAX_PAIRING_DIFF_NS = 400_000_000

# The recordings publish all transforms on this topic: `world -> pelvis` and `pelvis` to the
# cameras and the body joints.
DYNAMIC_TRANSFORM_TOPIC = "/scene/tf"

# The first frame is the default in the viewer. It is the frame of the point cloud, so the
# scene keeps the view of the forward-left camera.
REFERENCE_FRAME_IDS = ["left_vst_headcam_1", "pelvis", "world"]

# The skeletons, one SceneEntity of lines per frame, in the `pelvis` frame.
SKELETON_TOPICS = {
    "left_hand": "/scene/optim/result/skeleton/lhand",
    "right_hand": "/scene/optim/result/skeleton/rhand",
    "body": "/scene/body/skeleton",
}
VERDICT_TOPIC = "/annotation/verdict"
QUALITY_TOPIC = "/quality/frame_validity"


def add_verdict_caption(dataset: ls.McapDataset, sequence: McapSequence, mcap_uri: str) -> None:
    """Adds the task description of the recording as a caption on its sequence."""
    with McapFileReader(mcap_uri) as reader:
        descriptions = [
            message["description"] for _, message in reader.iter_decoded_messages(VERDICT_TOPIC)
        ]
    active_transport.get_transport().captions.add(
        parent_collection_id=dataset.collection_id,
        captions=[
            CaptionCreate(parent_sample_id=sequence.sample_id, text=description)
            for description in descriptions
        ],
    )


def add_quality_tags(dataset: ls.McapDataset, sequence: McapSequence, mcap_uri: str) -> None:
    """Tags each tick with the name of every quality flag that is true on its frame."""
    tick_ids = {entry.timestamp_ns: entry.sample_id for entry in sequence.get_samples()}
    tick_ids_by_flag: dict[str, list[UUID]] = defaultdict(list)
    with McapFileReader(mcap_uri) as reader:
        for log_time_ns, flags in reader.iter_decoded_messages(QUALITY_TOPIC):
            tick_id = tick_ids.get(log_time_ns)
            if tick_id is None:
                continue
            for name, value in flags.items():
                if value is True:
                    tick_ids_by_flag[name].append(tick_id)
    for name, sample_ids in tick_ids_by_flag.items():
        active_transport.get_transport().tags.add_to_samples(
            collection_id=dataset.group_dataset.collection_id, tag_name=name, sample_ids=sample_ids
        )


env = Env()
env.read_env()
mcap_path = env.str(
    "EXAMPLES_WORLD_ENGINE_MCAP_PATH", r"D:\data\world-engine-sample-data-for-studio"
)

db_manager.connect(cleanup_existing=True)
dataset = ls.McapDataset.load_or_create(components=COMPONENTS, name="world_engine")
dataset.add_mcaps_from_path(
    path=mcap_path,
    sync_component=SYNC_COMPONENT,
    components=COMPONENTS,
    max_pairing_diff_ns=MAX_PAIRING_DIFF_NS,
    reference_frame_ids=REFERENCE_FRAME_IDS,
    dynamic_transform_topic=DYNAMIC_TRANSFORM_TOPIC,
)
dataset.add_lines_from_recordings(topics_by_label=SKELETON_TOPICS, annotation_source="skeletons")

for sequence in dataset.get_sequences():
    recording = dataset.get_recording(recording_id=sequence.recording_id)
    add_verdict_caption(dataset=dataset, sequence=sequence, mcap_uri=recording.uri)
    add_quality_tags(dataset=dataset, sequence=sequence, mcap_uri=recording.uri)
    print(f"{len(sequence.get_samples())} groups indexed from {recording.uri}")

ls.start_gui()

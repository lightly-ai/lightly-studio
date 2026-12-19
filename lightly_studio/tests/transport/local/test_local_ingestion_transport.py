from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image
from pytest_mock import MockerFixture

from lightly_studio.core.file_outcome_report import FileOutcome
from lightly_studio.core.group.group_dataset import GroupDataset
from lightly_studio.core.image.create_image import CreateImage
from lightly_studio.core.mcap import matching
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.database import db_manager
from lightly_studio.embed import embed_samples
from lightly_studio.models.collection import SampleType
from lightly_studio.models.image import ImageCreate
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.models.recording import RecordingFormat, RecordingView
from lightly_studio.models.static_transform import StaticTransformCreate
from lightly_studio.resolvers import (
    collection_resolver,
    image_resolver,
    mcap_group_component_definition_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
    sequence_resolver,
    static_transform_resolver,
    tag_resolver,
    video_resolver,
)
from lightly_studio.transport.ingestion_transport import IngestionTransport
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport
from tests.core.mcap import helpers as mcap_helpers
from tests.core.mcap.test_add_mcaps import COMPONENTS, MAX_PAIRING_DIFF_NS, POINT_CLOUD_COMPONENT
from tests.helpers_resolvers import create_collection, create_image
from tests.resolvers.video.helpers import create_video_file


@pytest.mark.usefixtures("patch_collection")
class TestLocalIngestionTransport:
    def test_init__session(self, mocker: MockerFixture) -> None:
        session = mocker.Mock()
        persistent_session = mocker.spy(db_manager, "persistent_session")
        add_samples = mocker.patch.object(sequence_resolver, "add_samples")
        sequence_sample_id = uuid4()

        LocalIngestionTransport(session=session).add_sequence_samples(
            sequence_sample_id=sequence_sample_id, links=[]
        )

        add_samples.assert_called_once_with(
            session=session, sequence_sample_id=sequence_sample_id, links=[]
        )
        persistent_session.assert_not_called()

    def test_add_images_from_path(self, tmp_path: Path) -> None:
        for name in ["cat/a.png", "cat/b.jpg", "dog/c.png"]:
            (tmp_path / name).parent.mkdir(exist_ok=True)
            Image.new("RGB", (4, 3)).save(tmp_path / name)
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        transport: IngestionTransport = LocalIngestionTransport()

        transport.add_images_from_path(
            collection_id=collection_id,
            path=str(tmp_path),
            allowed_extensions=[".PNG"],
            embed=False,
            tag_depth=1,
            limit=None,
        )

        images = image_resolver.get_all_by_collection_id(
            session=session, collection_id=collection_id
        ).samples
        assert sorted(image.file_name for image in images) == ["a.png", "c.png"]
        assert {(image.width, image.height) for image in images} == {(4, 3)}
        tag_names = tag_resolver.get_names_by_sample_ids(
            session=session, sample_ids=[image.sample_id for image in images]
        )
        assert sorted(names[0] for names in tag_names.values()) == ["cat", "dog"]

    def test_add_images_from_path__negative_tag_depth(self, tmp_path: Path) -> None:
        transport: IngestionTransport = LocalIngestionTransport()

        with pytest.raises(ValueError, match="tag_depth must be non-negative"):
            transport.add_images_from_path(
                collection_id=uuid4(),
                path=str(tmp_path),
                allowed_extensions=None,
                embed=False,
                tag_depth=-1,
                limit=None,
            )

    def test_add_images(self, tmp_path: Path) -> None:
        for name in ["new.png", "present.png"]:
            (tmp_path / name).touch()
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        create_image(
            session=session, collection_id=collection_id, file_path_abs=f"{tmp_path}/present.png"
        )
        images = [
            ImageCreate(file_name=name, file_path_abs=f"{tmp_path}/{name}", width=4, height=3)
            for name in ["new.png", "present.png", "new.png", "missing.png"]
        ]
        transport: IngestionTransport = LocalIngestionTransport()

        result = transport.add_images(collection_id=collection_id, images=images)

        assert result.outcomes == [
            FileOutcome.ADDED,
            FileOutcome.ALREADY_PRESENT,
            FileOutcome.ALREADY_PRESENT,
            FileOutcome.MISSING,
        ]
        new_image = image_resolver.get_by_id(
            session=session, sample_id=result.sample_ids[f"{tmp_path}/new.png"]
        )
        assert new_image is not None
        assert (new_image.width, new_image.height) == (4, 3)
        assert len(result.sample_ids) == 1

    def test_add_directory_tags(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(
            session=session, collection_id=collection_id, file_path_abs=f"{tmp_path}/a/b/c.png"
        )
        transport: IngestionTransport = LocalIngestionTransport()

        transport.add_directory_tags(
            collection_id=collection_id,
            path=str(tmp_path),
            sample_ids=[image.sample_id],
            tag_depth=1,
        )

        tag_names = tag_resolver.get_names_by_sample_ids(
            session=session, sample_ids=[image.sample_id]
        )
        assert tag_names == {image.sample_id: ["a"]}

    def test_add_videos(self, tmp_path: Path) -> None:
        video_path = create_video_file(output_path=tmp_path / "a.mp4", num_frames=2)
        session = db_manager.persistent_session()
        collection_id = create_collection(
            session=session, sample_type=SampleType.VIDEO
        ).collection_id
        transport: IngestionTransport = LocalIngestionTransport()

        path_to_id = transport.add_videos(
            collection_id=collection_id,
            paths=[str(video_path), str(video_path)],
            embed_frames=False,
            target_fps=None,
        )

        video = video_resolver.get_by_id(session=session, sample_id=path_to_id[str(video_path)])
        assert video is not None
        assert len(video.frames) == 2
        assert len(path_to_id) == 1

    def test_embed_images__duplicate_sample_ids(self, mocker: MockerFixture) -> None:
        embed_image_samples = mocker.patch.object(embed_samples, "embed_image_samples")
        collection_id = create_collection(session=db_manager.persistent_session()).collection_id
        sample_id = uuid4()
        transport: IngestionTransport = LocalIngestionTransport()

        transport.embed_images(collection_id=collection_id, sample_ids=[sample_id, sample_id])

        embed_image_samples.assert_called_once_with(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            sample_ids=[sample_id],
        )

    def test_embed_videos(self, mocker: MockerFixture) -> None:
        embed_video_samples = mocker.patch.object(embed_samples, "embed_video_samples")
        collection_id = uuid4()
        sample_ids = [uuid4()]
        transport: IngestionTransport = LocalIngestionTransport()

        transport.embed_videos(collection_id=collection_id, sample_ids=sample_ids)

        embed_video_samples.assert_called_once_with(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            sample_ids=sample_ids,
        )

    def test_embed_videos__duplicate_sample_ids(self, mocker: MockerFixture) -> None:
        embed_video_samples = mocker.patch.object(embed_samples, "embed_video_samples")
        collection_id = uuid4()
        sample_id = uuid4()
        transport: IngestionTransport = LocalIngestionTransport()

        transport.embed_videos(collection_id=collection_id, sample_ids=[sample_id, sample_id])

        embed_video_samples.assert_called_once_with(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            sample_ids=[sample_id],
        )

    def test_embed_videos__empty_sample_ids(self, mocker: MockerFixture) -> None:
        embed_video_samples = mocker.patch.object(embed_samples, "embed_video_samples")
        transport: IngestionTransport = LocalIngestionTransport()

        transport.embed_videos(collection_id=uuid4(), sample_ids=[])

        embed_video_samples.assert_not_called()

    def test_embed_annotations(self, mocker: MockerFixture) -> None:
        embed_annotation_collection = mocker.patch.object(
            embed_samples, "embed_annotation_collection"
        )
        collection_id = uuid4()

        LocalIngestionTransport().embed_annotations(collection_id=collection_id)

        embed_annotation_collection.assert_called_once_with(
            session=db_manager.persistent_session(), annotation_collection_id=collection_id
        )

    def test_add_group_samples(self, tmp_path: Path) -> None:
        Image.new("RGB", (4, 3)).save(tmp_path / "a.png")
        group_ds = GroupDataset.create(components=[("img", SampleType.IMAGE)])
        transport: IngestionTransport = LocalIngestionTransport()

        group_ids = transport.add_group_samples(
            collection_id=group_ds.collection_id,
            groups=[{"img": CreateImage(path=str(tmp_path / "a.png"))}, {}],
        )

        images = [group_ds.get_sample(sample_id=group_id)["img"] for group_id in group_ids]
        assert [image is not None for image in images] == [True, False]

    def test_add_group_samples__wrong_sample_type(self) -> None:
        group_ds = GroupDataset.create(components=[("vid", SampleType.VIDEO)])
        transport: IngestionTransport = LocalIngestionTransport()

        with pytest.raises(ValueError, match="Component 'vid' expects samples of type 'VIDEO'"):
            transport.add_group_samples(
                collection_id=group_ds.collection_id,
                groups=[{"vid": CreateImage(path="/a.png")}],
            )

    def test_create_mcap_components(self) -> None:
        session = db_manager.persistent_session()
        group_collection = create_collection(session=session, sample_type=SampleType.GROUP)
        transport: IngestionTransport = LocalIngestionTransport()

        transport.create_mcap_components(
            group_collection_id=group_collection.collection_id,
            components=[("front", McapDataType.VIDEO_FRAME)],
        )

        created = mcap_group_component_definition_resolver.get_components_by_group_collection_id(
            session=session, group_collection_id=group_collection.collection_id
        )
        assert [(c.name, c.mcap_data_type) for c in created] == [
            ("front", McapDataType.VIDEO_FRAME)
        ]

    def test_update_mcap_component_definition(self) -> None:
        session = db_manager.persistent_session()
        group_collection = create_collection(session=session, sample_type=SampleType.GROUP)
        components = collection_resolver.create_group_components(
            session=session,
            parent_collection_id=group_collection.collection_id,
            components=[("front", SampleType.MCAP)],
        )
        collection_id = components["front"].collection_id
        mcap_group_component_definition_resolver.create(
            session=session, collection_id=collection_id, mcap_data_type=McapDataType.VIDEO_FRAME
        )
        transport: IngestionTransport = LocalIngestionTransport()

        transport.update_mcap_component_definition(
            collection_id=collection_id, channel_id=7, frame_id="cam_front"
        )

        definition = mcap_group_component_definition_resolver.get_by_collection_id(
            session=session, collection_id=collection_id
        )
        assert definition is not None
        assert (definition.channel_id, definition.frame_id) == (7, "cam_front")

    def test_create_recording(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session, sample_type=SampleType.SEQUENCE)
        transport: IngestionTransport = LocalIngestionTransport()

        recording = transport.create_recording(
            dataset_id=collection.dataset_id,
            uri="/data/a.mcap",
            recording_format=RecordingFormat.MCAP,
        )

        assert recording == RecordingView(
            recording_id=recording.recording_id,
            dataset_id=collection.dataset_id,
            format=RecordingFormat.MCAP,
            uri="/data/a.mcap",
            reference_frame_ids=[],
        )
        assert (
            recording_resolver.get_by_id(session=session, recording_id=recording.recording_id)
            is not None
        )

    def test_create_mcap_sequence(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session, sample_type=SampleType.SEQUENCE)
        recording_id = recording_resolver.create(
            session=session,
            dataset_id=collection.dataset_id,
            uri="/data/a.mcap",
            format_=RecordingFormat.MCAP,
        )
        transport: IngestionTransport = LocalIngestionTransport()

        sample_id = transport.create_mcap_sequence(
            collection_id=collection.collection_id, recording_id=recording_id
        )

        sequence = mcap_group_sequence_resolver.get_by_id(session=session, sample_id=sample_id)
        assert sequence is not None
        assert sequence.recording_id == recording_id

    def test_set_reference_frame_ids(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session, sample_type=SampleType.SEQUENCE)
        recording_id = recording_resolver.create(
            session=session,
            dataset_id=collection.dataset_id,
            uri="/data/a.mcap",
            format_=RecordingFormat.MCAP,
        )
        transport: IngestionTransport = LocalIngestionTransport()

        transport.set_reference_frame_ids(recording_id=recording_id, frame_ids=["map", "lidar"])

        recording = recording_resolver.get_by_id(session=session, recording_id=recording_id)
        assert recording is not None
        assert recording.reference_frame_ids == ["map", "lidar"]

    def test_add_mcaps_from_path(self, tmp_path: Path) -> None:
        mcap_helpers.write_mcap(tmp_path / "a.mcap")
        mcap_helpers.write_mcap(tmp_path / "a_labeled.mcap")
        dataset = McapDataset.create(components=COMPONENTS, name="perception")
        transport: IngestionTransport = LocalIngestionTransport()

        transport.add_mcaps_from_path(
            collection_id=dataset.collection_id,
            path=str(tmp_path),
            sync_component=POINT_CLOUD_COMPONENT,
            components=COMPONENTS,
            sync_rule=matching.latest_at_or_before(max_diff_ns=MAX_PAIRING_DIFF_NS),
            limit=None,
            reference_frame_ids=None,
            embed=False,
        )

        recordings = recording_resolver.get_all_by_dataset_id(
            session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
        )
        assert [Path(recording.uri).name for recording in recordings] == ["a.mcap"]

    def test_add_static_transforms(self) -> None:
        session = db_manager.persistent_session()
        collection = create_collection(session=session, sample_type=SampleType.SEQUENCE)
        recording_id = recording_resolver.create(
            session=session,
            dataset_id=collection.dataset_id,
            uri="/data/a.mcap",
            format_=RecordingFormat.MCAP,
        )
        row = StaticTransformCreate(
            recording_id=recording_id,
            parent="map",
            child="base",
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            tx=0.0,
            ty=0.0,
            tz=0.0,
        )
        transport: IngestionTransport = LocalIngestionTransport()

        transform_ids = transport.add_static_transforms(rows=[row])

        stored = static_transform_resolver.get_all_by_recording_id(
            session=session, recording_id=recording_id
        )
        assert [transform.static_transform_id for transform in stored] == transform_ids

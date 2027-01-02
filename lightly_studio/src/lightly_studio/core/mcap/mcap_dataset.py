"""LightlyStudio MCAP dataset."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Self
from uuid import UUID

from lightly_studio.analytics import ingest_tracking
from lightly_studio.analytics.ingest_tracking import IngestFormat
from lightly_studio.core import annotation_attributes, dataset, path_utils
from lightly_studio.core.annotation_attributes import SingleChoiceAttribute
from lightly_studio.core.dataset import DEFAULT_DATASET_NAME
from lightly_studio.core.mcap import (
    add_labels,
    add_mcaps,
    annotation_mcap,
    dataset_schema,
    folder_labels,
)
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.group_dataset import McapGroupDataset
from lightly_studio.core.mcap.matching import MatchFunction
from lightly_studio.core.mcap.recording import Recording
from lightly_studio.core.mcap.sequence import McapSequence
from lightly_studio.dataset import remote_storage
from lightly_studio.models.collection import CollectionWithoutChildrenView, SampleType
from lightly_studio.models.export_task import ExportMcapAnnotationsBody
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.transport import active_transport
from lightly_studio.type_definitions import PathLike


class McapDataset:
    """A dataset of recordings, indexed from `.mcap` files.

    The components of the dataset are laid out once, and every recording added to it
    is read through the same ones, e.g. one camera and one lidar. A group holds one
    sample per component, all captured at about the same time, and a sequence puts the
    groups of one recording in the order they were recorded in:

    ```python
    import lightly_studio as ls

    components = [
        ls.McapComponentSpec(
            name="front",
            mcap_data_type=ls.McapDataType.VIDEO_FRAME,
            topic="/cam/front/compressed_video",
            camera_info_topic="/cam/front/camera_info",
        ),
        ls.McapComponentSpec(
            name="pcl_front",
            mcap_data_type=ls.McapDataType.POINT_CLOUD,
            topic="/lidar/points",
            frame_id="livox_front_left",
        ),
    ]
    dataset = ls.McapDataset.load_or_create(components=components, name="perception")
    dataset.add_mcaps_from_path(
        path="/data/bags/",
        sync_component="pcl_front",
        components=components,
    )
    ```

    Methods `McapDataset.create()` and `McapDataset.load()` are also available. To index
    a recording step by step instead, use `create_recording`, `group_dataset` and
    `create_sequence`.
    """

    def __init__(self, collection: CollectionWithoutChildrenView) -> None:
        """Initialize the dataset.

        Args:
            collection: The root collection of the dataset, of type SEQUENCE.
        """
        self._inner = collection
        self._group_dataset: McapGroupDataset | None = None

    @classmethod
    def create(cls, components: Sequence[McapComponentSpec], name: str | None = None) -> Self:
        """Create a dataset for recordings, with the given components.

        Which MCAP channel a component is read from, and which coordinate frame its
        data is in, are not part of this call. They are read from the first recording
        that is indexed, with `McapComponent.update_mcap_definition`.

        Args:
            components: The components of the dataset, one spec per sensor.
            name: The name of the dataset. If None, a default name is used.

        Returns:
            The created dataset.

        Raises:
            ValueError: If `components` is empty, if two components have the same name,
                or if a dataset of that name exists.
        """
        if not components:
            raise ValueError("components must not be empty.")
        # The names are checked before anything is written. The resolver that creates the
        # components also checks them, but only after the collections are committed.
        duplicate_names = _get_duplicate_names(components=components)
        if duplicate_names:
            raise ValueError(
                "components must not repeat a name. These names are used more than once: "
                f"{_format_names(names=duplicate_names)}."
            )
        if name is None:
            name = DEFAULT_DATASET_NAME

        root_collection, group_collection = dataset_schema.create_collections(name=name)
        dataset_schema.create_components(
            group_collection_id=group_collection.collection_id,
            components=components,
        )
        return cls(collection=root_collection)

    @classmethod
    def load(cls, name: str | None = None) -> Self:
        """Load an MCAP dataset that exists.

        The topics of the components are not stored. To index another recording, pass
        `components` to `add_mcaps_from_path`.

        Args:
            name: The name of the dataset. If None, a default name is used.

        Returns:
            The dataset.

        Raises:
            ValueError: If no MCAP dataset of that name exists.
        """
        collection = dataset.load_root_collection(name=name, sample_type=SampleType.SEQUENCE)
        if collection is None:
            raise ValueError(f"Dataset with name '{name}' not found.")
        return cls(collection=collection)

    @classmethod
    def load_or_create(
        cls, components: Sequence[McapComponentSpec], name: str | None = None
    ) -> Self:
        """Create a dataset for recordings, or load the one of that name.

        Args:
            components: The components of the dataset, one spec per sensor. A dataset
                that exists must have exactly these names and data types, in this order.
            name: The name of the dataset. If None, a default name is used.

        Returns:
            The loaded or created dataset.

        Raises:
            ValueError: If `components` is empty, or if a dataset of that name exists
                with other components.
        """
        if not components:
            raise ValueError("components must not be empty.")
        collection = dataset.load_root_collection(name=name, sample_type=SampleType.SEQUENCE)
        if collection is None:
            return cls.create(components=components, name=name)

        mcap_dataset = cls(collection=collection)
        dataset_schema.check_components_match(
            group_collection_id=mcap_dataset.group_dataset.collection_id,
            components=components,
            dataset_name=collection.name,
        )
        return mcap_dataset

    @property
    def collection_id(self) -> UUID:
        """The ID of the root collection of the dataset."""
        return self._inner.collection_id

    @property
    def dataset_id(self) -> UUID:
        """The ID of the dataset."""
        return self._inner.dataset_id

    @property
    def name(self) -> str:
        """The name of the dataset."""
        return self._inner.name

    @property
    def group_dataset(self) -> McapGroupDataset:
        """The groups of the dataset, one per synchronized tick of a recording."""
        if self._group_dataset is None:
            self._group_dataset = McapGroupDataset(collection=self._group_collection())
        return self._group_dataset

    def add_attributes(self, attributes: Sequence[SingleChoiceAttribute]) -> None:
        """Add attributes that the annotations of the dataset can have a value for.

        The method adds only what is missing, so a script can call it again. If the dataset
        already has an attribute with the name, new options go after its existing options. Nothing
        is deleted or reordered. Names match ignoring case, and spaces around them are removed.

        Args:
            attributes: The attributes that the dataset must have. A remote server accepts at
                most 1000 in one call.

        Raises:
            ValueError: If a name is empty, an attribute or one of its options is listed more than
                once, or an attribute has no options or more than 1000. Nothing is added then.
            PermissionError: If your role on the remote server does not allow it.
            NotFoundError: If the dataset does not exist on the remote server.

        Example:
            ```python
            dataset.add_attributes(attributes=[
                ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
                ls.SingleChoiceAttribute(name="visibility", options=["poor", "fair", "good"]),
            ])
            ```
        """
        annotation_attributes.add_attributes(
            transport=active_transport.get_transport().attributes,
            dataset_id=self.dataset_id,
            attributes=attributes,
            remote=active_transport.is_remote(),
        )

    def get_attributes(self) -> list[SingleChoiceAttribute]:
        """Get the attributes that the annotations of the dataset can have a value for.

        The result can be passed to `add_attributes` of another dataset.

        Returns:
            The attributes in the order of their creation, each with its options in display order.
            The list is empty if the dataset has no attributes.

        Raises:
            NotFoundError: If the dataset does not exist on the remote server.

        Example:
            ```python
            source = ls.McapDataset.load(name="source")
            target = ls.McapDataset.load(name="target")
            target.add_attributes(attributes=source.get_attributes())
            ```
        """
        return annotation_attributes.from_attributes_with_options(
            attributes=active_transport.get_transport().attributes.get_all(
                dataset_id=self.dataset_id
            )
        )

    def add_mcaps_from_path(  # noqa: PLR0913
        self,
        path: PathLike,
        sync_component: str,
        components: Sequence[McapComponentSpec],
        sync_rule: MatchFunction = add_mcaps.DEFAULT_SYNC_RULE,
        limit: int | None = None,
        reference_frame_ids: Sequence[str] | None = None,
        embed: bool = True,
    ) -> None:
        """Index every `.mcap` recording under a path into the dataset.

        One recording becomes one sequence of groups. Every message of the sync
        component is a tick, and `sync_rule` selects the message of each other component
        for the tick. A component that cannot be paired to a tick is left out of that
        group:

        ```python
        dataset.add_mcaps_from_path(
            path="/data/bags/",
            sync_component="pcl_front",
            components=components,
        )
        ```

        Topics are not stored, so `components` is passed on every call. They must be the
        components the dataset was created with.

        A recording that is already indexed is skipped. Recordings are matched by file
        name, so the same name under another path is skipped too, including a different
        recording. A recording that cannot be read is reported and the others are still
        indexed. Files named `*_labeled.mcap` are annotation MCAPs, not recordings, and
        are not indexed.

        Args:
            path: A folder of `.mcap` files, a single file, or a glob. It can also be a
                URI into object storage, e.g. `s3://my-bucket/bags/`. A local path is
                stored on the recording as an absolute path.
            sync_component: The name of the component whose messages are the ticks.
            components: The specs the recordings are read through.
            sync_rule: Selects the message of each component that pairs with a tick.
                By default, the latest message at or before the tick, at most 50 ms
                earlier. Use `ls.matching.latest_at_or_before(max_diff_ns=...)` for a
                different limit, or `ls.matching.closest(max_diff_ns=...)` to also pair
                a message captured after the tick.
            limit: Maximum number of recordings to index. By default, all are indexed.
            reference_frame_ids: The coordinate frames shown in the viewer, in menu
                order. The first is the default. Each id is the frame string from the
                bag, for example `map` or `CABIN`. When omitted, no frames are
                stored and the viewer keeps each point cloud in its sensor frame.
            embed: If True, generate embeddings for the newly indexed sequences. The
                embedding of a sequence is computed from evenly spaced keyframes of the
                first camera component.

        Raises:
            ValueError: If `path` is empty or only whitespace, if `components` names
                other components than the dataset has, if `sync_component` is not one of
                them, if `limit` is not None and not greater than 0, if a reference frame
                id is empty or repeated, or if the client is remote and `sync_rule` is a
                custom function.
            AllInputFilesFailedError: If every recording under the path failed.
        """
        # An empty path resolves to the working directory.
        if not str(path).strip():
            raise ValueError("path must not be empty.")
        source = ingest_tracking.get_source(path=path)
        active_transport.get_transport().ingestion.add_mcaps_from_path(
            collection_id=self.collection_id,
            # The server can have another working directory than the client.
            path=path_utils.normalize_path_root(path=path),
            sync_component=sync_component,
            components=components,
            sync_rule=sync_rule,
            limit=limit,
            reference_frame_ids=reference_frame_ids,
            embed=embed,
        )
        ingest_tracking.track_samples_ingested(
            source=source, sample_type=SampleType.MCAP, ingest_format=IngestFormat.MCAP
        )

    def add_labels_from_folder(
        self,
        path: PathLike,
        topic: str,
        suffix: str = annotation_mcap.DEFAULT_ANNOTATION_MCAP_SUFFIX,
        annotation_source: str = add_labels.DEFAULT_ANNOTATION_SOURCE,
        overwrite: bool = False,
    ) -> None:
        """Attach cuboids from annotation MCAPs in a folder to indexed sequences.

        A cuboid can have attribute values in its metadata, with the key `attribute.<name>` and
        the name of an option as the value. The case of the names is ignored. A cuboid with
        a track but without a value gets the value of the nearest earlier frame of its track. A
        file with an attribute or option that the dataset does not have is skipped, and the
        reason is logged.
        Create the attributes with `add_attributes` first.

        Args:
            path: Folder of annotation MCAPs, or an object-storage URI.
            topic: The SceneUpdate topic in the annotation MCAP.
            suffix: Inserted before `.mcap`. The default is `_labeled`.
            annotation_source: Name of the annotation source that stores the cuboids.
            overwrite: Replace the annotations of `annotation_source` on a sequence that
                already has them, with their attribute values. By default, such a sequence
                is skipped. Frame tags that the earlier file added are kept. A file whose
                labels match no tick of the sequence is skipped, and the annotations are kept.
                Frame tags are added before the annotations, so the new frame tags stay on
                the sequence if the annotations cannot be added.
                After `ls.connect()`, a failed run can leave a part of the annotations on
                a sequence. Use `overwrite=True` to replace them.

        Raises:
            PermissionError: If the remote server rejects your credentials or your role.
        """
        source = ingest_tracking.get_source(path=path)
        remote_storage.configure_connections(paths=[str(path)])
        attribute_value_count = folder_labels.add_labels_from_folder(
            dataset=self,
            path=path,
            topic=topic,
            suffix=suffix,
            annotation_source=annotation_source,
            overwrite=overwrite,
        )
        ingest_tracking.track_samples_ingested(
            source=source,
            sample_type=SampleType.MCAP,
            ingest_format=IngestFormat.MCAP_LABELS,
            attribute_value_count=attribute_value_count,
        )

    def export_annotations_to_folder(  # noqa: PLR0913
        self,
        output_dir: str,
        sequences: Sequence[McapSequence] | None = None,
        annotation_source: str = add_labels.DEFAULT_ANNOTATION_SOURCE,
        target_frame_id: str | None = None,
        topic: str = annotation_mcap.DEFAULT_SCENE_UPDATE_TOPIC,
        suffix: str = annotation_mcap.DEFAULT_ANNOTATION_MCAP_SUFFIX,
    ) -> list[str]:
        """Export cuboids as Foxglove SceneUpdate annotation MCAPs, one per sequence.

        Each file is named after the sequence's recording, with `suffix` inserted before
        `.mcap`. Existing files are never overwritten.

        The attribute values of a cuboid are written to its metadata, with the key
        `attribute.<name>` and the name of the option as the value. This includes values from an
        earlier frame of its track. `add_labels_from_folder` skips the whole file if the dataset
        that you add it to does not have one of these attributes or options.

        Args:
            output_dir: Folder to write the files to, or an object-storage URI. After
                `ls.connect()`, the server writes to an object-storage URI with its own
                credentials, and the files for a local folder are downloaded first.
            sequences: The sequences to export. The default is all sequences of the dataset.
            annotation_source: Name of the annotation source to export the cuboids of.
            target_frame_id: The coordinate frame to map every cuboid into. The default is
                the frame that most of the exported cuboids are stored in. Without cuboids,
                it is the first reference frame that all exported recordings share.
            topic: The topic to write the SceneUpdate messages on.
            suffix: Inserted before `.mcap`. The default is `_labeled`.

        Returns:
            The URIs of the written files, in the order of the exported sequences.

        Raises:
            ValueError: If the dataset has no annotation source of that name.
            ExportError: If a destination file exists, two sequences map to the same file
                name, or no `target_frame_id` is given and the recordings share no frame.

        Example:
            ```python
            import lightly_studio as ls

            dataset = ls.McapDataset.load(name="perception")
            uris = dataset.export_annotations_to_folder(output_dir="s3://bucket/labels")
            ```
        """
        exported = self.get_sequences() if sequences is None else list(sequences)
        body = ExportMcapAnnotationsBody(
            sequence_ids=[sequence.sample_id for sequence in exported],
            annotation_source=annotation_source,
            target_frame_id=target_frame_id,
            topic=topic,
            suffix=suffix,
            output_dir=output_dir,
        )
        return active_transport.get_transport().export.export_mcap_annotations(
            collection_id=self.group_dataset.collection_id, body=body
        )

    def get_sequences(self) -> list[McapSequence]:
        """Get the sequences of the dataset, one per recording that was indexed.

        Returns:
            The sequences, ordered by the time they were created at.
        """
        views = active_transport.get_transport().samples.get_mcap_sequences(
            dataset_id=self.dataset_id
        )
        return [
            McapSequence(sample_id=view.sample_id, recording_id=view.recording_id) for view in views
        ]

    def get_recording(self, recording_id: UUID) -> Recording:
        """Get one recording of the dataset by its ID.

        Args:
            recording_id: The ID of the recording, e.g. `sequence.recording_id`.

        Returns:
            The recording.

        Raises:
            ValueError: If no recording of that ID exists.
        """
        recording = active_transport.get_transport().samples.get_recording(
            recording_id=recording_id
        )
        if recording is None:
            raise ValueError(f"Recording with id {recording_id} not found.")
        return Recording(inner=recording)

    def create_recording(
        self, uri: str, recording_format: RecordingFormat = RecordingFormat.MCAP
    ) -> Recording:
        """Add a recording to the dataset.

        Create the recording before its groups, so that its calibration can be stored
        before anything refers to it.

        Args:
            uri: Where the bytes of the recording are, e.g. `/data/perception.mcap` or
                `s3://my-bucket/perception.mcap`.
            recording_format: The format of the recording.

        Returns:
            The created recording.

        Raises:
            ValueError: If `uri` is empty or only whitespace. After `ls.connect()`, also if
                `uri` is not an MCAP file on the server or in a cloud bucket.
        """
        recording = active_transport.get_transport().ingestion.create_recording(
            dataset_id=self.dataset_id, uri=uri, recording_format=recording_format
        )
        return Recording(inner=recording)

    def create_sequence(self, recording_id: UUID) -> McapSequence:
        """Add a sequence that orders the groups of one recording.

        Args:
            recording_id: The ID of the recording the groups are indexed from.

        Returns:
            The created sequence.

        Raises:
            ValueError: If no recording of that ID exists in the dataset.
        """
        sample_id = active_transport.get_transport().ingestion.create_mcap_sequence(
            collection_id=self.collection_id, recording_id=recording_id
        )
        return McapSequence(sample_id=sample_id, recording_id=recording_id)

    def _group_collection(self) -> CollectionWithoutChildrenView:
        """Return the GROUP child collection holding the groups of the dataset.

        Raises:
            RuntimeError: If the dataset has no GROUP child collection.
        """
        children = active_transport.get_transport().collections.get_all_by_parent(
            parent_collection_id=self.collection_id, name=None
        )
        for child in children:
            if child.sample_type == SampleType.GROUP:
                return child
        raise RuntimeError(
            f"Dataset '{self.name}' has no group collection. It was not created with "
            "`McapDataset.create`."
        )


def _get_duplicate_names(components: Sequence[McapComponentSpec]) -> list[str]:
    """Return the names that more than one component uses, in the order they appear."""
    seen: set[str] = set()
    duplicates: list[str] = []
    for component in components:
        if component.name in seen and component.name not in duplicates:
            duplicates.append(component.name)
        seen.add(component.name)
    return duplicates


def _format_names(names: Sequence[str]) -> str:
    """Format names as quoted, comma separated items for an error message."""
    return ", ".join(f"'{name}'" for name in names)

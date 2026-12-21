from lightly_studio.write_recorder.action_type import ActionType


def test_action_type__values() -> None:
    # A recorder can store these values, so a rename breaks the stored rows.
    assert [action_type.value for action_type in ActionType] == [
        "annotation.create",
        "annotation.update",
        "annotation.update_class",
        "annotation.update_geometry",
        "annotation.update_temporal_span",
        "annotation.update_track",
        "annotation.update_track_extent",
        "annotation.delete",
        "annotation.delete_class",
        "annotation.delete_source",
        "annotation.classify",
        "caption.create",
        "caption.update",
        "caption.delete",
    ]

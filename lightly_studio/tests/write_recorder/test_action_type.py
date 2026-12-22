from lightly_studio.write_recorder.action_type import ActionType


def test_action_type__values() -> None:
    # A recorder can store these values, so a rename breaks the stored rows.
    assert {action_type.name: action_type.value for action_type in ActionType} == {
        "ANNOTATION_CREATE": "annotation.create",
        "ANNOTATION_UPDATE": "annotation.update",
        "ANNOTATION_UPDATE_CLASS": "annotation.update_class",
        "ANNOTATION_UPDATE_GEOMETRY": "annotation.update_geometry",
        "ANNOTATION_UPDATE_TEMPORAL_SPAN": "annotation.update_temporal_span",
        "ANNOTATION_UPDATE_TRACK": "annotation.update_track",
        "ANNOTATION_UPDATE_TRACK_EXTENT": "annotation.update_track_extent",
        "ANNOTATION_DELETE": "annotation.delete",
        "ANNOTATION_DELETE_CLASS": "annotation.delete_class",
        "ANNOTATION_DELETE_SOURCE": "annotation.delete_source",
        "ANNOTATION_CLASSIFY": "annotation.classify",
        "CAPTION_CREATE": "caption.create",
        "CAPTION_UPDATE": "caption.update",
        "CAPTION_DELETE": "caption.delete",
    }

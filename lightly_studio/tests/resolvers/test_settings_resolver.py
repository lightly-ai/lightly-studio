"""Tests for the settings resolver."""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.settings import (
    GridViewSampleRenderingType,
    GridViewThumbnailQualityType,
    SettingView,
)
from lightly_studio.resolvers import settings_resolver


def test_get_settings_creates_default_settings(
    db_session: Session,
) -> None:
    """Test that get_settings creates default settings when none exist."""
    settings = settings_resolver.get_settings(session=db_session)

    assert settings is not None
    assert settings.grid_view_sample_rendering == GridViewSampleRenderingType.CONTAIN
    assert settings.grid_view_thumbnail_quality == GridViewThumbnailQualityType.RAW
    assert settings.image_interpolation is True
    assert settings.show_annotation_text_labels is False
    assert settings.show_sample_filenames is False
    assert settings.show_bounding_boxes_for_segmentation is True
    assert settings.enforce_coloring_by_class is False
    assert settings.show_annotation_card is True
    assert settings.key_toolbar_slic == "a"
    assert settings.key_toolbar_polygon == "p"
    assert settings.key_toolbar_brush == "r"
    assert settings.key_toolbar_eraser == "x"
    assert settings.key_previous_camera == "["
    assert settings.key_next_camera == "]"
    assert settings.key_point_cloud_select == "q"
    assert settings.key_point_cloud_create_cuboid == "c"
    assert settings.key_point_cloud_spray_cuboid == "b"


def test_set_settings_updates_grid_view_rendering(
    db_session: Session,
) -> None:
    """Test that set_settings updates the grid view rendering setting."""
    # First get settings to obtain a valid setting_id
    current_settings = settings_resolver.get_settings(session=db_session)

    # Include the required datetime fields
    input_settings = SettingView(
        setting_id=current_settings.setting_id,
        grid_view_sample_rendering=GridViewSampleRenderingType.CONTAIN,
        grid_view_thumbnail_quality=GridViewThumbnailQualityType.HIGH,
        image_interpolation=False,
        created_at=current_settings.created_at,
        updated_at=current_settings.updated_at,
        key_hide_annotations=current_settings.key_hide_annotations,
        key_go_back=current_settings.key_go_back,
        key_toggle_edit_mode=current_settings.key_toggle_edit_mode,
        show_annotation_text_labels=current_settings.show_annotation_text_labels,
        show_sample_filenames=False,
        show_bounding_boxes_for_segmentation=False,
        enforce_coloring_by_class=True,
        show_annotation_card=current_settings.show_annotation_card,
        key_toolbar_selection="d",
        key_toolbar_drag="s",
        key_toolbar_bounding_box="m",
        key_toolbar_segmentation_mask="b",
        key_toolbar_slic="f",
        key_toolbar_polygon="o",
        key_toolbar_brush="r",
        key_toolbar_eraser="x",
        key_previous_camera="[",
        key_next_camera="]",
        key_point_cloud_select="q",
        key_point_cloud_create_cuboid="c",
        key_point_cloud_spray_cuboid="b",
    )

    updated_settings = settings_resolver.set_settings(session=db_session, settings=input_settings)

    assert updated_settings is not None
    assert updated_settings.grid_view_sample_rendering == GridViewSampleRenderingType.CONTAIN
    assert updated_settings.grid_view_thumbnail_quality == GridViewThumbnailQualityType.HIGH
    assert updated_settings.image_interpolation is False
    assert updated_settings.show_sample_filenames is False
    assert updated_settings.key_hide_annotations == current_settings.key_hide_annotations
    assert updated_settings.key_go_back == current_settings.key_go_back
    assert (
        updated_settings.show_annotation_text_labels == current_settings.show_annotation_text_labels
    )
    assert updated_settings.show_bounding_boxes_for_segmentation is False
    assert updated_settings.enforce_coloring_by_class is True
    assert updated_settings.key_toolbar_selection == "d"
    assert updated_settings.key_toolbar_drag == "s"
    assert updated_settings.key_toolbar_bounding_box == "m"
    assert updated_settings.key_toolbar_segmentation_mask == "b"
    assert updated_settings.key_toolbar_slic == "f"
    assert updated_settings.key_toolbar_polygon == "o"
    assert updated_settings.key_toolbar_brush == "r"
    assert updated_settings.key_toolbar_eraser == "x"

    settings = settings_resolver.get_settings(session=db_session)
    assert settings.grid_view_sample_rendering == GridViewSampleRenderingType.CONTAIN
    assert settings.grid_view_thumbnail_quality == GridViewThumbnailQualityType.HIGH
    assert settings.image_interpolation is False
    assert settings.show_sample_filenames is False
    assert settings.key_hide_annotations == current_settings.key_hide_annotations
    assert settings.key_go_back == current_settings.key_go_back
    assert settings.show_annotation_text_labels == current_settings.show_annotation_text_labels
    assert settings.show_bounding_boxes_for_segmentation is False
    assert settings.enforce_coloring_by_class is True
    assert settings.key_toolbar_slic == "f"
    assert settings.key_toolbar_polygon == "o"
    assert settings.key_toolbar_brush == "r"
    assert settings.key_toolbar_eraser == "x"


def test_set_settings_updates_camera_shortcuts(
    db_session: Session,
) -> None:
    """Test that set_settings persists the previous and next camera shortcuts."""
    current_settings = settings_resolver.get_settings(session=db_session)

    settings_resolver.set_settings(
        session=db_session,
        settings=current_settings.model_copy(
            update={"key_previous_camera": "q", "key_next_camera": "r"}
        ),
    )

    settings = settings_resolver.get_settings(session=db_session)
    assert settings.key_previous_camera == "q"
    assert settings.key_next_camera == "r"


def test_set_settings_updates_show_annotation_card(
    db_session: Session,
) -> None:
    """Test that set_settings persists the setting for the selected annotation editor."""
    current_settings = settings_resolver.get_settings(session=db_session)

    updated_settings = settings_resolver.set_settings(
        session=db_session,
        settings=current_settings.model_copy(update={"show_annotation_card": False}),
    )

    assert updated_settings.show_annotation_card is False
    assert settings_resolver.get_settings(session=db_session).show_annotation_card is False


def test_set_settings_updates_point_cloud_tool_shortcuts(
    db_session: Session,
) -> None:
    """Test that set_settings persists the point cloud tool shortcuts."""
    current_settings = settings_resolver.get_settings(session=db_session)

    settings_resolver.set_settings(
        session=db_session,
        settings=current_settings.model_copy(
            update={
                "key_point_cloud_select": "z",
                "key_point_cloud_create_cuboid": "n",
                "key_point_cloud_spray_cuboid": "y",
            }
        ),
    )

    settings = settings_resolver.get_settings(session=db_session)
    assert settings.key_point_cloud_select == "z"
    assert settings.key_point_cloud_create_cuboid == "n"
    assert settings.key_point_cloud_spray_cuboid == "y"

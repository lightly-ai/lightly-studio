"""This module contains the resolvers for user settings."""

from sqlmodel import Session, select

from lightly_studio.models.settings import SettingTable, SettingView


def get_settings(session: Session) -> SettingView:
    """Get current settings.

    Args:
        session: Database session.

    Returns:
        The current settings.
    """
    statement = select(SettingTable)
    result = session.exec(statement).first()

    # If no settings exist, create default settings
    if result is None:
        result = SettingTable()
        session.add(result)
        session.commit()
        session.refresh(result)

    return SettingView.model_validate(result)


def set_settings(session: Session, settings: SettingView) -> SettingView:
    """Update settings.

    Args:
        session: Database session.
        settings: New settings to apply.

    Returns:
        Updated settings.
    """
    current_settings = session.exec(select(SettingTable)).first()
    if current_settings is None:
        current_settings = SettingTable()
        session.add(current_settings)

    # Update grid view sample rendering
    current_settings.grid_view_sample_rendering = settings.grid_view_sample_rendering
    current_settings.grid_view_thumbnail_quality = settings.grid_view_thumbnail_quality
    current_settings.image_interpolation = settings.image_interpolation

    # Update keyboard shortcut mapping
    current_settings.key_hide_annotations = settings.key_hide_annotations
    current_settings.key_go_back = settings.key_go_back
    current_settings.key_toggle_edit_mode = settings.key_toggle_edit_mode
    current_settings.key_toolbar_selection = settings.key_toolbar_selection
    current_settings.key_toolbar_drag = settings.key_toolbar_drag
    current_settings.key_toolbar_bounding_box = settings.key_toolbar_bounding_box
    current_settings.key_toolbar_segmentation_mask = settings.key_toolbar_segmentation_mask
    current_settings.key_toolbar_slic = settings.key_toolbar_slic
    current_settings.key_toolbar_polygon = settings.key_toolbar_polygon
    current_settings.key_toolbar_brush = settings.key_toolbar_brush
    current_settings.key_toolbar_eraser = settings.key_toolbar_eraser
    current_settings.key_previous_camera = settings.key_previous_camera
    current_settings.key_next_camera = settings.key_next_camera
    current_settings.key_point_cloud_select = settings.key_point_cloud_select
    current_settings.key_point_cloud_create_cuboid = settings.key_point_cloud_create_cuboid
    current_settings.key_point_cloud_spray_cuboid = settings.key_point_cloud_spray_cuboid

    # Update show annotation text labels
    current_settings.show_annotation_text_labels = settings.show_annotation_text_labels

    # Update sample filename visibility
    current_settings.show_sample_filenames = settings.show_sample_filenames

    # Update segmentation bounding box visibility
    current_settings.show_bounding_boxes_for_segmentation = (
        settings.show_bounding_boxes_for_segmentation
    )

    # Update annotation coloring enforcement
    current_settings.enforce_coloring_by_class = settings.enforce_coloring_by_class

    # Update visibility of the editor next to the selected annotation
    current_settings.show_annotation_card = settings.show_annotation_card

    session.commit()
    session.refresh(current_settings)

    return SettingView.model_validate(current_settings)

"""Add point cloud spray cuboid shortcut setting.

Revision ID: 9e3a6c1f4b20
Revises: c7d1e5a9b302
"""

import sqlalchemy as sa
from alembic import op

revision = "9e3a6c1f4b20"
down_revision = "c7d1e5a9b302"
branch_labels = None
depends_on = None

# The settings dialog does not let these shortcuts share a key with the spray shortcut.
_CONFLICTING_COLUMNS = (
    "key_toggle_edit_mode",
    "key_previous_camera",
    "key_next_camera",
    "key_point_cloud_select",
    "key_point_cloud_create_cuboid",
)
# One key more than the conflicting columns, so that one key is always free.
_SPRAY_KEY_CANDIDATES = ("b", "n", "g", "t", "y", "u")


def upgrade() -> None:
    """Add spray cuboid tool shortcut with a free key for existing settings."""
    op.add_column(
        "setting",
        sa.Column("key_point_cloud_spray_cuboid", sa.String(), nullable=False, server_default="b"),
    )
    _move_conflicting_spray_shortcuts()


def downgrade() -> None:
    """Remove spray cuboid tool shortcut."""
    op.drop_column("setting", "key_point_cloud_spray_cuboid")


def _move_conflicting_spray_shortcuts() -> None:
    """Give the spray shortcut a free key where another shortcut already uses the default."""
    setting = sa.table(
        "setting",
        sa.column("setting_id"),
        sa.column("key_point_cloud_spray_cuboid"),
        *(sa.column(name) for name in _CONFLICTING_COLUMNS),
    )
    connection = op.get_bind()
    conflicting_keys = [setting.c[name] for name in _CONFLICTING_COLUMNS]
    rows = connection.execute(sa.select(setting.c.setting_id, *conflicting_keys)).all()
    for setting_id, *used_keys in rows:
        # The shortcut handlers ignore the case of a key.
        taken = {key.lower() for key in used_keys}
        free_key = next(key for key in _SPRAY_KEY_CANDIDATES if key not in taken)
        if free_key == _SPRAY_KEY_CANDIDATES[0]:
            continue
        connection.execute(
            sa.update(setting)
            .where(setting.c.setting_id == setting_id)
            .values(key_point_cloud_spray_cuboid=free_key)
        )

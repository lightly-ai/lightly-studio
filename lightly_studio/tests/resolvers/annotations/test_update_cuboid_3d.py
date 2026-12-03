from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation_label,
    create_groups,
    cuboid_create,
    get_change_history,
)


def test_update_cuboid_3d__records_change(db_session: Session) -> None:
    parent_collection_id, group_ids = create_groups(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=parent_collection_id)
    [annotation_id] = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=parent_collection_id,
        annotations=[
            cuboid_create(
                parent_sample_id=group_ids[0], annotation_label_id=label.annotation_label_id, px=1.0
            )
        ],
    )

    annotation_resolver.update_cuboid_3d(
        session=db_session,
        annotation_id=annotation_id,
        cuboid_3d=Cuboid3DCreate(
            frame_id="odom",
            px=4.0,
            py=0.0,
            pz=0.5,
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            sx=2.0,
            sy=1.0,
            sz=1.5,
            interpolated=False,
        ),
    )

    [history] = get_change_history(
        session=db_session,
        owner_sample_id=group_ids[0],
        action_type="annotation.update_geometry",
    )
    [record] = history.records
    assert record.before is not None
    assert record.after is not None
    assert record.before["cuboid_3d"]["px"] == pytest.approx(1.0)
    assert record.after["cuboid_3d"]["px"] == pytest.approx(4.0)

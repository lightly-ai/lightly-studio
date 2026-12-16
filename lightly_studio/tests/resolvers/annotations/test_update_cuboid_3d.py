"""Tests for updating the cuboid_3d geometry of an annotation."""

from uuid import uuid4

import pytest
from sqlmodel import Session

from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.resolvers import annotation_resolver


def test_update_cuboid_3d__annotation_not_found(db_session: Session) -> None:
    annotation_id = uuid4()

    with pytest.raises(ValueError, match=f"Annotation with ID {annotation_id} not found."):
        annotation_resolver.update_cuboid_3d(
            session=db_session,
            annotation_id=annotation_id,
            cuboid_3d=Cuboid3DCreate(
                frame_id="odom",
                px=1.0,
                py=0.0,
                pz=0.5,
                qx=0.0,
                qy=0.0,
                qz=0.0,
                qw=1.0,
                sx=2.0,
                sy=1.0,
                sz=1.5,
            ),
        )

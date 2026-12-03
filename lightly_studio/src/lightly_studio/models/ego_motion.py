"""API views for the motion of the ego frame in an MCAP sequence."""

from pydantic import BaseModel


class EgoMotionTickView(BaseModel):
    """Motion values of the ego frame at one tick.

    A value is `None` when the tick has no ego pose. Speed and yaw rate are also
    `None` when the previous tick has no ego pose.
    """

    seq_number: int
    speed_mps: float | None
    """Horizontal speed in the world frame, from the previous tick."""
    yaw_rate_degrees_per_second: float | None
    """Turn rate around the z axis of the world frame, from the previous tick."""
    roll_degrees: float | None
    pitch_degrees: float | None
    height_m: float | None
    """Height above the origin of the world frame."""


class EgoMotionView(BaseModel):
    """Motion of the ego frame in one MCAP sequence.

    The frame ids are `None` and `values` is empty when the recording has no dynamic
    transforms.
    """

    ego_frame_id: str | None
    world_frame_id: str | None
    values: list[EgoMotionTickView]

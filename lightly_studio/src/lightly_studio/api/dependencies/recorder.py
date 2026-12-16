"""The change log recorder of a request.

`get_recorder` is a replaceable dependency, a field of `api.replaceable.Replaceable`. The default
keeps no changes. A deployment that keeps a change log replaces it.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from lightly_studio.change_log.recorder import ChangeRecorder, NoRecorder


def get_recorder() -> ChangeRecorder:
    """Returns the recorder that keeps the changes of the request. The default keeps none."""
    return NoRecorder()


RecorderDep = Annotated[ChangeRecorder, Depends(get_recorder)]

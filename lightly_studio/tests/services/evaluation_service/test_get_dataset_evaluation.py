from __future__ import annotations

from sqlmodel import Session

from lightly_studio.services import evaluation_service
from tests.api.routes.api.evaluation import helpers as evaluation_helpers


def test_get_dataset_evaluation(db_session: Session) -> None:
    collection_id, run_id = evaluation_helpers.create_object_detection_run(
        db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
    )

    evaluation = evaluation_service.get_dataset_evaluation(
        session=db_session, collection_id=collection_id
    )

    assert evaluation.sample_ids == set()
    assert [run.id for run in evaluation.list_runs()] == [run_id]

"""Example script demonstrating classification model evaluation capabilities."""

import random
from collections import defaultdict
from collections.abc import Sequence
from time import perf_counter
from uuid import UUID

from environs import Env

import lightly_studio as ls
from lightly_studio.core.annotation.annotation_create import CreateClassification
from lightly_studio.core.dataset_query import ImageSampleField
from lightly_studio.core.image.image_dataset import ImageDataset
from lightly_studio.database import db_manager
from lightly_studio.models.evaluation_run import EvaluationRunView
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricView

DATASET_NAME = "classification_evaluation_example_dataset"
GT_ANNOTATION_SOURCE = "gt"
PRED_ANNOTATION_SOURCE = "pred"

TAGGED_SAMPLES_EVALUATION_NAME = "cls-evaluation-tagged-samples"
ALL_SAMPLES_EVALUATION_NAME = "cls-evaluation-all-samples"

TAGGED_SAMPLE_COUNT = 10
CLASS_NAMES = ("cat", "dog", "bird")
RANDOM_SEED = 42


def get_evaluation_run(dataset: ImageDataset, name: str) -> EvaluationRunView:
    """Return the evaluation run with the given name."""
    evaluation_runs = dataset.evaluate().list_runs()
    evaluation_run = next((run for run in evaluation_runs if run.name == name), None)
    if evaluation_run is None:
        raise ValueError(f"Could not resolve evaluation run: {name}")
    return evaluation_run


def create_classification_annotations(dataset: ImageDataset) -> None:
    """Create GT and prediction classification annotations."""
    rng = random.Random(RANDOM_SEED)
    with dataset.batch():
        for sample in dataset:
            gt_label = rng.choice(CLASS_NAMES)
            pred_label = rng.choice(CLASS_NAMES)
            pred_confidence = rng.uniform(0.5, 1.0)
            sample.add_annotation(
                annotation=CreateClassification(class_name=gt_label),
                annotation_source=GT_ANNOTATION_SOURCE,
            )
            sample.add_annotation(
                annotation=CreateClassification(class_name=pred_label, confidence=pred_confidence),
                annotation_source=PRED_ANNOTATION_SOURCE,
            )


def print_evaluation_metrics(
    dataset: ImageDataset,
    name: str,
) -> None:
    """Print metric bounds and per-sample metrics for an evaluation run."""
    evaluation_run = get_evaluation_run(dataset=dataset, name=name)

    sample_metrics = dataset.evaluate().sample_metrics(run_id=evaluation_run.id)
    values_by_metric: dict[str, list[float]] = defaultdict(list)
    for sample_metric in sample_metrics:
        values_by_metric[sample_metric.metric_name].append(sample_metric.value)
    print(f"\n=== {name} Evaluation ===")
    print("\n=== Metric Bounds ===")
    for metric_name, values in sorted(values_by_metric.items()):
        print(f"- {metric_name}: min={min(values):.2f}, max={max(values):.2f}")

    metrics = dataset.evaluate().metrics(run_id=evaluation_run.id)
    print("\n=== Aggregate Metrics ===")
    print(f"- precision={metrics.precision:.3f}, recall={metrics.recall:.3f}, f1={metrics.f1:.3f}")
    if metrics.accuracy is not None:
        print(f"- accuracy={metrics.accuracy:.3f}")

    print_per_sample_metrics(sample_metrics=sample_metrics)


def print_per_sample_metrics(sample_metrics: Sequence[EvaluationSampleMetricView]) -> None:
    """Print disagreement scores per sample."""
    metrics_by_sample: dict[UUID, dict[str, float]] = defaultdict(dict)
    for row in sample_metrics:
        metrics_by_sample[row.sample_id][row.metric_name] = row.value

    print("\n=== Per-Sample Metrics ===")
    for sample_id in sorted(metrics_by_sample):
        disagreement = metrics_by_sample[sample_id].get("disagreement", 0.0)
        print(f"- sample_id={sample_id}: disagreement={disagreement:.2f}")


def main() -> None:
    """Run the classification evaluation example."""
    env = Env()
    env.read_env()

    db_manager.connect(cleanup_existing=True)

    images_path = env.path("EXAMPLES_COCO_IMAGES_PATH")

    dataset = ImageDataset.create(name=DATASET_NAME)
    dataset.add_images_from_path(path=images_path)
    create_classification_annotations(dataset=dataset)

    tag_name = "evaluated_samples"
    dataset[:TAGGED_SAMPLE_COUNT].add_tag(tag_name)
    tagged_evaluation_query = dataset.query().match(ImageSampleField.tags.contains(tag_name))

    print("\nEvaluating tagged samples...")
    start_time = perf_counter()
    evaluation_result = dataset.evaluate(query=tagged_evaluation_query).classification(
        name=TAGGED_SAMPLES_EVALUATION_NAME,
        gt_annotation_source=GT_ANNOTATION_SOURCE,
        pred_annotation_source=PRED_ANNOTATION_SOURCE,
    )
    print(
        f"Completed in {perf_counter() - start_time:.2f}s "
        f"using {evaluation_result.sample_count} samples, "
        f"{evaluation_result.gt_annotation_count} GT annotations, and "
        f"{evaluation_result.pred_annotation_count} prediction annotations"
    )
    print_evaluation_metrics(
        dataset=dataset,
        name=TAGGED_SAMPLES_EVALUATION_NAME,
    )

    print("\nEvaluating all annotated samples...")
    start_time = perf_counter()
    evaluation_result = dataset.evaluate().classification(
        name=ALL_SAMPLES_EVALUATION_NAME,
        gt_annotation_source=GT_ANNOTATION_SOURCE,
        pred_annotation_source=PRED_ANNOTATION_SOURCE,
    )
    print(
        f"Completed in {perf_counter() - start_time:.2f}s "
        f"using {evaluation_result.sample_count} samples, "
        f"{evaluation_result.gt_annotation_count} GT annotations, and "
        f"{evaluation_result.pred_annotation_count} prediction annotations"
    )
    print_evaluation_metrics(
        dataset=dataset,
        name=ALL_SAMPLES_EVALUATION_NAME,
    )
    ls.start_gui()


if __name__ == "__main__":
    main()

import type { AutoLabelRequest, LabelingModelView } from '$lib/api/lightly_studio_local';

export const SAM3_CHOICE = 'sam3';
export const DEFAULT_THRESHOLD = 0.5;
export const DEFAULT_MAX_INSTANCES = 16;

export interface AutoLabelFormValues {
    /** `SAM3_CHOICE` or the ID of a labeling model. */
    choice: string;
    threshold: number;
    /** Comma-separated SAM3 text prompts. */
    prompts: string;
    /** Comma-separated annotation classes to keep. Empty keeps all classes of the model. */
    classNames: string;
    maxInstances: number;
    boxesOnly: boolean;
    annotationSource: string;
    /** Label the samples that the annotation source covers again and replace their annotations. */
    relabel: boolean;
}

export function createDefaultValues(choice: string, prompts: string[]): AutoLabelFormValues {
    return {
        choice,
        threshold: DEFAULT_THRESHOLD,
        prompts: prompts.join(', '),
        classNames: '',
        maxInstances: DEFAULT_MAX_INSTANCES,
        boxesOnly: false,
        annotationSource: getDefaultAnnotationSource(choice),
        relabel: false
    };
}

export function getDefaultAnnotationSource(choice: string): string {
    return choice === SAM3_CHOICE ? 'sam3' : choice;
}

/** Splits comma-separated names, trims them and drops empty and repeated names. */
export function parseNames(text: string): string[] {
    const names = text.split(',').map((name) => name.trim());
    return [...new Set(names.filter((name) => name.length > 0))];
}

/** Returns the labeler of the request, or null if the form cannot start a run. */
export function buildLabeler(values: AutoLabelFormValues): AutoLabelRequest['labeler'] | null {
    if (values.choice === SAM3_CHOICE) {
        const prompts = parseNames(values.prompts);
        if (prompts.length === 0) return null;
        return {
            kind: 'sam3',
            prompts,
            threshold: values.threshold,
            max_instances: values.maxInstances,
            boxes_only: values.boxesOnly
        };
    }
    if (!values.choice) return null;
    const classNames = parseNames(values.classNames);
    return {
        kind: 'model',
        model_id: values.choice,
        threshold: values.threshold,
        class_names: classNames.length > 0 ? classNames : null
    };
}

export function describeModel(model: LabelingModelView): string {
    const task =
        model.task === 'instance_segmentation' ? 'instance segmentation' : 'object detection';
    const classCount = model.class_names.length;
    return `${model.id} · ${task} · ${classCount} ${classCount === 1 ? 'class' : 'classes'}`;
}

import type { LabelingModelView } from '#lib/api/lightly_studio_local/index.ts';
import {
    isAssistedLabelingStatus,
    type AssistedLabelingStatus,
    type ToolbarStatus
} from '#lib/contexts/SampleDetailsToolbar.svelte.ts';

export const toAssistedLabelingTool = (
    tool: ToolbarStatus | undefined
): AssistedLabelingStatus | null => (tool && isAssistedLabelingStatus(tool) ? tool : null);

/** A null or unknown id selects the first model. */
export const findSelectedModel = (
    models: LabelingModelView[],
    modelId: string | null
): LabelingModelView | null => models.find((model) => model.id === modelId) ?? models[0] ?? null;

/** Object detection models return no masks. */
export const getModelSaveAs = (
    model: Pick<LabelingModelView, 'task'> | null,
    saveAs: 'mask' | 'box'
): 'mask' | 'box' => (model?.task === 'instance_segmentation' ? saveAs : 'box');

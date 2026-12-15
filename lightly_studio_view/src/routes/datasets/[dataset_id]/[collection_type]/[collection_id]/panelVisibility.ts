import type { PanelType } from '$lib/hooks/useGlobalStorage';

interface PanelVisibilityOptions {
    isImages: boolean;
    hasMediaWithEmbeddings: boolean;
    supportsDistribution: boolean;
    supportsQuery?: boolean;
    supportsSampling?: boolean;
}

export function isPanelVisible(
    activePanel: PanelType,
    {
        isImages,
        hasMediaWithEmbeddings,
        supportsDistribution,
        supportsSampling = false,
        supportsQuery = isImages
    }: PanelVisibilityOptions
): boolean {
    return {
        none: false,
        sampling: isImages && supportsSampling,
        evaluationRuns: isImages,
        embeddingPlot: hasMediaWithEmbeddings,
        queryEditor: supportsQuery,
        distribution: supportsDistribution
    }[activePanel];
}

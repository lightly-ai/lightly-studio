import { createBrushDrawer } from './brushDrawer';
import { createPreviewRenderer } from './previewRenderer';
import { createCanvasMaskManager } from './canvasMaskManager';
import type { SchedulePreviewComposeParams, UseSegmentationMaskPreviewParams } from './types';

export function useSegmentationMaskPreview({
    onPreviewVisibilityChange
}: UseSegmentationMaskPreviewParams = {}) {
    const canvasMaskManager = createCanvasMaskManager();
    const previewRenderer = createPreviewRenderer({ onPreviewVisibilityChange });
    const brushDrawer = createBrushDrawer({
        ensureSourceMaskContext: canvasMaskManager.ensureCanvasMaskContext,
        ensureStrokeMaskContext: canvasMaskManager.ensureStrokeMaskContext
    });

    let previewRenderFrameId: number | null = null;

    const cancelScheduledPreviewCompose = () => {
        if (previewRenderFrameId === null) return;

        cancelAnimationFrame(previewRenderFrameId);
        previewRenderFrameId = null;
    };

    const schedulePreviewCompose = ({
        width,
        height,
        color,
        isDrawing
    }: SchedulePreviewComposeParams) => {
        // Keep only the latest compose request.
        cancelScheduledPreviewCompose();

        previewRenderFrameId = requestAnimationFrame(() => {
            previewRenderFrameId = null;
            if (!isDrawing) return;

            canvasMaskManager.ensureCanvasMaskContext(width, height);
            previewRenderer.composePreviewFromSourceMask(
                canvasMaskManager.getCanvasMaskCanvas(),
                color
            );
        });
    };

    const clearPreview = () => {
        cancelScheduledPreviewCompose();
        previewRenderer.clearPreview();
    };

    const destroy = () => {
        cancelScheduledPreviewCompose();
        previewRenderer.destroy();
        canvasMaskManager.destroy();
    };

    return {
        setPreviewCanvas: previewRenderer.setPreviewCanvas,
        clearPreview,
        drawMaskToCanvas: canvasMaskManager.drawMaskToCanvas,
        drawBrushDot: brushDrawer.drawBrushDot,
        drawBrushLine: brushDrawer.drawBrushLine,
        toBinaryMaskFromCanvas: canvasMaskManager.toBinaryMaskFromCanvas,
        toStrokeMaskFromCanvas: canvasMaskManager.toStrokeMaskFromCanvas,
        schedulePreviewCompose,
        cancelScheduledPreviewCompose,
        destroy
    };
}

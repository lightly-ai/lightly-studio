import { vi } from 'vitest';
import type { AnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';

// Reactive like the real context, so a selection change during a stroke reaches the component.
export const mockAnnotationContext: AnnotationLabelContext = $state({
    annotationId: null,
    lastCreatedAnnotationId: null,
    isDrawing: false,
    isOnAnnotationDetailsView: false
});

export const setAnnotationId = vi.fn((id: string | null) => {
    mockAnnotationContext.annotationId = id;
});

export const setIsDrawing = vi.fn((value: boolean) => {
    mockAnnotationContext.isDrawing = value;
});

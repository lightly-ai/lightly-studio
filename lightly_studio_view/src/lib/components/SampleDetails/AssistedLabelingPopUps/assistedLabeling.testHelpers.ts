import { QueryClient } from '@tanstack/svelte-query';
import { fireEvent, render } from '@testing-library/svelte';
import { onTestFinished, vi } from 'vitest';
import { client } from '#lib/api/lightly_studio_local/client.gen.ts';
import {
    getAssistedLabelingStatusQueryKey,
    getLabelingModelsQueryKey,
    readAnnotationLabelsQueryKey
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import type {
    AnnotationPreview,
    LabelingModelView,
    ModelAnnotationPreview
} from '#lib/api/lightly_studio_local/index.ts';
import type { AssistedLabelingStatus } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import AssistedLabelingHarness from './AssistedLabelingHarness.test.svelte';

export const COLLECTION_ID = 'collection-1';
export const SAMPLE_ID = 'sample-1';
const SAMPLE_SIZE = 100;
const ANNOTATIONS_PATH = `/api/collections/${COLLECTION_ID}/annotations`;

const DETECTOR: LabelingModelView = { id: 'detector', task: 'object_detection', class_names: [] };
const SEGMENTER: LabelingModelView = {
    id: 'segmenter',
    task: 'instance_segmentation',
    class_names: []
};

// The empty mask draws nothing, because jsdom has no canvas.
export const PREVIEW: AnnotationPreview = {
    bbox: { x: 10, y: 20, width: 30, height: 40 },
    segmentation_mask: [],
    score: null
};
const CAT: ModelAnnotationPreview = { ...PREVIEW, class_name: 'cat', score: 0.9 };
const DOG: ModelAnnotationPreview = { ...PREVIEW, class_name: 'dog', score: 0.6 };

const API_RESPONSES = {
    '/api/annotate/interactive': { prediction: PREVIEW },
    '/api/annotate/instances': { predictions: [PREVIEW] },
    '/api/annotate/models/predict': { predictions: [CAT, DOG] },
    [ANNOTATIONS_PATH]: {
        sample_id: 'annotation-1',
        annotation_type: 'object_detection',
        annotation_label: { annotation_label_name: 'cat' },
        created_at: '2026-01-01T00:00:00Z'
    }
};

interface ApiRequest {
    path: string;
    body: unknown;
}

/** Answers the API requests with the response of their path and records them. */
const createApiStub = (responses: Record<string, unknown>) => {
    const requests: ApiRequest[] = [];
    return {
        fetch: async (input: RequestInfo | URL) => {
            const request = input as Request;
            const path = new URL(request.url).pathname;
            if (!(path in responses)) return Response.json({}, { status: 404 });
            requests.push({ path, body: await request.json() });
            return Response.json(responses[path]);
        },
        getRequestBodies: (path: string) =>
            requests.filter((request) => request.path === path).map(({ body }) => body)
    };
};

const installApiFetch = (fetch: typeof globalThis.fetch) => {
    const originalConfig = client.getConfig();
    client.setConfig({ baseUrl: 'http://localhost', fetch });
    onTestFinished(() => {
        client.setConfig({ ...originalConfig, fetch: originalConfig.fetch });
    });
};

// Loaded queries, so the tool is available from the start.
const createLoadedQueryClient = () => {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { staleTime: Infinity, retry: false } }
    });
    queryClient.setQueryData(getAssistedLabelingStatusQueryKey(), { unavailable_reason: null });
    queryClient.setQueryData(
        getLabelingModelsQueryKey({ query: { collection_id: COLLECTION_ID } }),
        {
            models: [DETECTOR, SEGMENTER],
            has_loading_models: false
        }
    );
    queryClient.setQueryData(
        readAnnotationLabelsQueryKey({ path: { collection_id: COLLECTION_ID } }),
        ['cat', 'dog', 'object'].map((name) => ({
            annotation_label_name: name,
            annotation_label_id: `label-${name}`
        }))
    );
    return queryClient;
};

interface ImagePoint {
    x: number;
    y: number;
    shiftKey?: boolean;
}

const enableEditMode = () => {
    const { setIsEditingMode } = useGlobalStorage();
    setIsEditingMode(true);
    onTestFinished(() => setIsEditingMode(false));
};

const createImageInteractions = (container: HTMLElement) => {
    const getImage = () => {
        const image = container.querySelector('rect[role="button"]');
        if (!image) throw new Error('Missing interaction rect');
        // jsdom has no layout. One screen pixel is one image pixel.
        image.getBoundingClientRect = () => new DOMRect(0, 0, SAMPLE_SIZE, SAMPLE_SIZE);
        return image;
    };
    // The PointerEvent of jsdom drops the coordinates, a MouseEvent keeps them.
    const firePointerEvent = (type: string, { x, y, shiftKey }: ImagePoint) =>
        fireEvent(
            getImage(),
            new MouseEvent(type, { bubbles: true, clientX: x, clientY: y, shiftKey })
        );

    return {
        getImage,
        clickImage: async (point: ImagePoint) => {
            await firePointerEvent('pointerdown', point);
            await firePointerEvent('pointerup', point);
        },
        dragOnImage: async (start: ImagePoint, end: ImagePoint) => {
            await firePointerEvent('pointerdown', start);
            await firePointerEvent('pointermove', end);
            await firePointerEvent('pointerup', end);
        }
    };
};

interface RenderAssistedLabelingParams {
    tool: AssistedLabelingStatus;
}

/** Renders the image and the pop-up of a tool in edit mode. Only the API is a stub. */
export const renderAssistedLabeling = ({ tool }: RenderAssistedLabelingParams) => {
    const { fetch, getRequestBodies } = createApiStub(API_RESPONSES);
    installApiFetch(fetch);
    enableEditMode();

    const refetch = vi.fn();
    const { component, container } = render(AssistedLabelingHarness, {
        props: {
            tool,
            queryClient: createLoadedQueryClient(),
            collectionId: COLLECTION_ID,
            sample: { sampleId: SAMPLE_ID, width: SAMPLE_SIZE, height: SAMPLE_SIZE },
            refetch
        }
    });

    return {
        harness: component,
        refetch,
        getRequestBodies,
        getSavedAnnotations: () => getRequestBodies(ANNOTATIONS_PATH),
        ...createImageInteractions(container)
    };
};

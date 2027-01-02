import { flushSync } from 'svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/types.gen.ts';
import type { CloudPointFrame } from '#lib/hooks/useCloudPointFrame/types.d.ts';
import type { PointCloudWorkspaceContext } from '../provider/types';
import { useWorkspaceSceneData } from './useWorkspaceSceneData.svelte';

const collectionsQuery = vi.hoisted(() => ({
    current: {
        data: [] as { collection_id: string; name: string }[] | undefined,
        isError: false,
        refetch: () => Promise.resolve()
    }
}));
vi.mock('#lib/hooks/index.ts', () => ({
    useAnnotationCollections: () => collectionsQuery.current,
    useLocalStorage: () => ({ subscribe: () => () => undefined })
}));
vi.mock('#lib/hooks/useCustomLabelColors.ts', async () => {
    const { writable } = await import('svelte/store');
    return { useCustomLabelColors: () => ({ customLabelColorsStore: writable({}) }) };
});
vi.mock('#lib/utils/index.ts', () => ({
    getColorByLabel: () => ({ color: '#00ff00' }),
    cn: () => ''
}));

function annotation(id: string, frameId = 'map'): AnnotationView {
    return {
        parent_sample_id: 'tick',
        sample_id: id,
        annotation_collection_id: 'source',
        annotation_type: 'cuboid_3d',
        annotation_label: { annotation_label_name: 'car' },
        created_at: new Date('2026-01-01'),
        cuboid_3d_details: {
            frame_id: frameId,
            px: 1,
            py: 2,
            pz: 3,
            qx: 0,
            qy: 0,
            qz: 0,
            qw: 1,
            sx: 4,
            sy: 5,
            sz: 6
        }
    };
}

function frame(frameId = 'map') {
    return {
        batch: { positions: new Float32Array(3), intensities: new Float32Array(1), count: 1 },
        channels: [{ frameId }],
        bounds: null as null,
        currentTickBatches: undefined as CloudPointFrame['currentTickBatches']
    };
}

let dispose = () => {};
afterEach(() => dispose());

function setup() {
    const workspace = $state({
        currentTick: 0,
        referenceFrameId: 'map',
        isShowingSensorFrames: false,
        cloudPointFrame: { data: frame(), isPlaceholderData: false },
        tickDetails: {
            data: {
                sample_id: 'tick-0',
                collection_id: 'source',
                tags: [],
                annotations: [annotation('map-box'), annotation('sensor-box', 'sensor')]
            },
            isPlaceholderData: false
        }
    });
    let data!: ReturnType<typeof useWorkspaceSceneData>;
    dispose = $effect.root(() => {
        data = useWorkspaceSceneData(
            () => workspace as unknown as PointCloudWorkspaceContext,
            () => ({ datasetId: 'dataset', sequenceId: 'sequence' })
        );
    });
    flushSync();
    return { workspace, data };
}

describe('scene snapshot consistency', () => {
    it.each(['cloud', 'annotations'] as const)(
        'retains the cloud but clears stale annotations until both queries finish (%s first)',
        (first) => {
            const { workspace, data } = setup();
            const initialCloud = data.snapshot?.frame;
            workspace.currentTick = 1;
            workspace.referenceFrameId = 'sensor';
            workspace.isShowingSensorFrames = true;
            workspace.cloudPointFrame.isPlaceholderData = true;
            workspace.tickDetails.isPlaceholderData = true;
            flushSync();

            expect(data.snapshot?.frame).toBe(initialCloud);
            expect(data.snapshotAnnotations).toEqual([]);
            expect(data.cuboids).toEqual([]);
            expect(data.tick?.isStale).toBe(true);
            expect(data.currentSnapshot).toBeUndefined();

            workspace.cloudPointFrame.data = frame('sensor');
            workspace.tickDetails.data = {
                ...workspace.tickDetails.data,
                sample_id: 'tick-1',
                annotations: [annotation('next-box', 'sensor')]
            };
            const firstQuery =
                first === 'cloud' ? workspace.cloudPointFrame : workspace.tickDetails;
            const lastQuery = first === 'cloud' ? workspace.tickDetails : workspace.cloudPointFrame;
            firstQuery.isPlaceholderData = false;
            flushSync();
            expect(data.snapshot?.fitKey).toBe('sequence/map/false');
            expect(data.cuboids).toEqual([]);

            lastQuery.isPlaceholderData = false;
            flushSync();
            expect(data.currentSnapshot?.tick).toBe(1);
            expect(data.snapshot?.fitKey).toBe('sequence/sensor/true');
            expect(data.snapshot?.frame).toBe(workspace.cloudPointFrame.data);
            expect(data.cuboids.map(({ id }) => id)).toEqual(['next-box']);
            expect(data.tick).toMatchObject({ sampleId: 'tick-1', isStale: false });
        }
    );

    it('only renders annotations in the loaded coordinate frame, including sensor fallback', () => {
        const { workspace, data } = setup();
        expect(data.cuboids.map(({ id }) => id)).toEqual(['map-box']);
        workspace.cloudPointFrame.data = frame('sensor');
        workspace.isShowingSensorFrames = true;
        flushSync();
        expect(data.cuboids.map(({ id }) => id)).toEqual(['sensor-box']);
    });
});

describe('attribute values', () => {
    it('shows the values of the new frame, not those of the previous frame', () => {
        const { workspace, data } = setup();
        workspace.tickDetails.data = {
            ...workspace.tickDetails.data,
            annotations: [
                {
                    ...annotation('box-0'),
                    attribute_values: [
                        {
                            attribute: { attribute_id: 'parked', name: 'parked' },
                            option: { attribute_option_id: 'yes', name: 'yes' },
                            source: 'set'
                        }
                    ]
                }
            ]
        };
        flushSync();
        expect(data.cuboids[0].attributeValues).toEqual([
            {
                attribute: { attribute_id: 'parked', name: 'parked' },
                option: { attribute_option_id: 'yes', name: 'yes' },
                source: 'set'
            }
        ]);

        // A buffered frame has its data at once, without placeholder data.
        workspace.currentTick = 1;
        workspace.tickDetails.data = {
            ...workspace.tickDetails.data,
            annotations: [
                {
                    ...annotation('box-1'),
                    attribute_values: [
                        {
                            attribute: { attribute_id: 'parked', name: 'parked' },
                            option: { attribute_option_id: 'yes', name: 'yes' },
                            source: 'inherited'
                        }
                    ]
                }
            ]
        };
        flushSync();

        expect(data.cuboids[0].attributeValues).toEqual([
            {
                attribute: { attribute_id: 'parked', name: 'parked' },
                option: { attribute_option_id: 'yes', name: 'yes' },
                source: 'inherited'
            }
        ]);
    });
});

describe('current tick points', () => {
    it('keeps the same batch when annotations reload on the same accumulated frame', () => {
        const { workspace, data } = setup();
        const tickBatch = {
            positions: new Float32Array(9),
            intensities: new Float32Array(3),
            count: 3
        };
        workspace.cloudPointFrame.data = {
            ...frame(),
            batch: tickBatch,
            currentTickBatches: [tickBatch]
        };
        flushSync();
        const points = data.currentTickPoints;

        workspace.tickDetails.data = {
            ...workspace.tickDetails.data,
            annotations: [annotation('reloaded')]
        };
        flushSync();

        expect(data.currentTickPoints).toBe(points);
        expect(data.cuboids.map(({ id }) => id)).toEqual(['reloaded']);
    });
});

describe('annotation sources', () => {
    it('has no source names until the sources load', () => {
        collectionsQuery.current = { data: undefined, isError: false, refetch: vi.fn() };
        const { data } = setup();
        expect(data.annotationSourceNames).toBeUndefined();
        expect(data.annotationSourcesError).toBe(false);
    });

    it('lists the loaded source names and reports a failed load', () => {
        collectionsQuery.current = {
            data: [
                { collection_id: 's1', name: 'labels' },
                { collection_id: 's2', name: 'predictions' }
            ],
            isError: true,
            refetch: vi.fn()
        };
        const { data } = setup();
        expect(data.annotationSourceNames).toEqual(['labels', 'predictions']);
        expect(data.annotationSourcesError).toBe(true);
    });

    it('refetches the sources', async () => {
        const refetch = vi.fn().mockResolvedValue(undefined);
        collectionsQuery.current = { data: [], isError: false, refetch };
        const { data } = setup();
        await data.refetchAnnotationSources();
        expect(refetch).toHaveBeenCalled();
    });
});

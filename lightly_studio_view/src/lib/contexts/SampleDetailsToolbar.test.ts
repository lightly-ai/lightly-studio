import { expect, it, vi } from 'vitest';
import {
    createSampleDetailsToolbarContext,
    getActiveTool,
    isAssistedLabelingStatus,
    useSampleDetailsToolbarContext
} from './SampleDetailsToolbar.svelte';

const contexts = vi.hoisted(() => new Map());
vi.mock('svelte', async (importOriginal) => ({
    ...(await importOriginal<typeof import('svelte')>()),
    getContext: (key: string) => contexts.get(key),
    setContext: (key: string, value: unknown) => contexts.set(key, value)
}));

it('initializes and reuses toolbar state and applies tool settings', () => {
    expect(() => useSampleDetailsToolbarContext()).toThrow('SampleDetailsToolbarContext not found');
    const context = createSampleDetailsToolbarContext();
    expect(context.slic).toEqual({ level: 'medium', status: 'idle' });
    expect(createSampleDetailsToolbarContext()).toBe(context);
    const toolbar = useSampleDetailsToolbarContext();
    toolbar.setSlicLevel('fine');
    toolbar.setSlicStatus('computing');
    toolbar.setStatus('slic');
    toolbar.setBrushMode('eraser');
    toolbar.setPolygonOutput('mask');
    toolbar.setBrushSize(25);
    expect(context).toEqual({
        status: 'slic',
        slic: { level: 'fine', status: 'computing' },
        brush: { mode: 'eraser', size: 25 },
        polygon: { output: 'mask' }
    });
});

it('tells the assisted labeling statuses apart', () => {
    expect(isAssistedLabelingStatus('smart-select')).toBe(true);
    expect(isAssistedLabelingStatus('find-instances')).toBe(true);
    expect(isAssistedLabelingStatus('brush')).toBe(false);
});

it('the active tool is the tool that a Space pan interrupts, else the status', () => {
    const context = createSampleDetailsToolbarContext();
    expect(getActiveTool({ ...context, status: 'drag', panFrom: 'brush' })).toBe('brush');
    expect(getActiveTool({ ...context, status: 'drag' })).toBeUndefined();
    expect(getActiveTool({ ...context, status: 'slic' })).toBe('slic');
});

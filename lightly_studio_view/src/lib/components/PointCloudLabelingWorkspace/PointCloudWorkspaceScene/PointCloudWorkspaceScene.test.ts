import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { expect, it, vi } from 'vitest';
import type { PointCloudWorkspaceLayoutState } from '../pointCloudWorkspaceLayoutContext.svelte';
import WorkspaceSceneProviderHarness from '../WorkspaceSceneProviderHarness.test.svelte';
import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';
import { createCuboidTransformState } from '../CuboidLayer/cuboidTransformState';

vi.mock('../SceneViewport/SceneViewport.svelte', async () => ({
    default: (await import('../SceneViewport/SceneViewportContentHarness.test.svelte')).default
}));

type Props = PointCloudWorkspaceLayoutState;
const defaultProps: Props = {
    workspace: {
        status: 'ready',
        tickDetails: { isError: false },
        cloudPointFrame: { isError: false }
    } as Props['workspace'],
    sceneFrame: {
        batch: { positions: new Float32Array(), intensities: new Float32Array(), count: 0 },
        bounds: null
    } as Props['sceneFrame'],
    sceneCuboids: [],
    datasetId: 'dataset',
    sequenceId: 'sequence',
    snapshotAnnotations: [],
    selectedCameraChannelIds: [],
    cameraStripCollapsed: false,
    bufferEntireSequence: false,
    bufferedRanges: [],
    onCameraStripCollapsedChange: vi.fn(),
    openCamera: undefined,
    onOpenCameraChange: vi.fn(),
    onBufferEntireSequenceChange: vi.fn(),
    onPlayToggle: vi.fn(),
    onPlaybackIntervalChange: vi.fn(),
    onSelectTick: vi.fn(),
    onSeekStart: vi.fn(),
    onSeekEnd: vi.fn(),
    annotationClasses: [],
    annotationSources: [],
    sourceStyles: {},
    cuboidTarget: { targetSource: null, blockedReason: null, needsPick: false },
    transforms: createCuboidTransformState({ onTransform: async () => true }),
    isCuboidHidden: () => false,
    isTickAnnotationHidden: () => false,
    isCuboidLocked: () => false,
    isTickAnnotationLocked: () => false,
    isTrackLocked: () => false,
    activeTool: 'select',
    effectiveTool: 'select',
    isEditingMode: true,
    showOrthographicViews: true,
    orthographicDock: 'bottom' as const,
    cameraStripDock: 'bottom' as const,
    pointSize: 2,
    showNavigationHelpers: true,
    colorMode: 'intensity',
    selectedCuboidId: null,
    hoveredCuboidId: null,
    draftCuboid: null,
    onToggleOrthographicProjections: vi.fn(),
    onOrthographicDockChange: vi.fn(),
    onColorModeChange: vi.fn(),
    selectedLidarChannelIds: [],
    onToggleLidarChannel: vi.fn(),
    onSetLidarChannels: vi.fn(),
    onToggleCameraChannel: vi.fn(),
    onSetCameraChannels: vi.fn(),
    onCameraStripDockChange: vi.fn(),
    onPointSizeChange: vi.fn(),
    onToggleNavigationHelpers: vi.fn(),
    onToolChange: vi.fn(),
    onSelect: vi.fn(),
    onHover: vi.fn(),
    onCuboidDraftChange: vi.fn(),
    onCreateCuboid: vi.fn(),
    isAddingTrack: false,
    onToggleAddTrack: vi.fn(),
    onExtendTrack: vi.fn(),
    onDeleteTrack: vi.fn(),
    onStartTrack: vi.fn(),
    onPreviousFrame: vi.fn(),
    onNextFrame: vi.fn()
};

const viewportRegions = () =>
    screen.getAllByRole('region', { name: /^(perspective|top|side|front)$/ });

it('keeps the toolbar in the main viewport and restores all views without remounting them', async () => {
    render(WorkspaceSceneProviderHarness, { props: { state: defaultProps } });
    const main = screen.getByRole('region', { name: 'perspective' });
    expect(main.contains(screen.getByTestId('workspace-tool-rail'))).toBe(true);
    const viewports = screen.getAllByTestId('scene-viewport-instance');

    for (const label of ['Top', 'Side', 'Front', '3D scene']) {
        await fireEvent.click(screen.getByRole('button', { name: `Expand ${label} view` }));
        expect(viewportRegions()).toHaveLength(1);
        expect(screen.getAllByTestId('scene-viewport-instance')).toEqual(viewports);
        await fireEvent.click(screen.getByRole('button', { name: 'Restore views' }));
        expect(viewportRegions()).toHaveLength(4);
    }
});

it('keeps navigation independent, preserves views through expansion, and resets on a new fit key', async () => {
    const { rerender } = render(WorkspaceSceneProviderHarness, {
        props: { state: { ...defaultProps, fitKey: 'sequence/map' } }
    });
    const scales = { perspective: 'unset', top: 'unset', side: 'unset', front: 'unset' };
    for (const cameraMode of ['perspective', 'top', 'side', 'front'] as const) {
        await fireEvent.click(screen.getByRole('button', { name: `Navigate ${cameraMode}` }));
        scales[cameraMode] = cameraMode === 'perspective' ? '0.05' : '0.025';
        for (const mode of ['perspective', 'top', 'side', 'front'] as const) {
            expect(screen.getByLabelText(`${mode} scale`)).toHaveTextContent(scales[mode]);
        }
    }
    await fireEvent.click(screen.getByRole('button', { name: 'Expand Front view' }));
    expect(screen.getByLabelText('front scale')).toHaveTextContent('0.025');
    await fireEvent.click(screen.getByRole('button', { name: 'Restore views' }));
    await rerender({ state: { ...defaultProps, fitKey: 'sequence/sensor' } });
    for (const mode of ['perspective', 'top', 'side', 'front']) {
        expect(screen.getByLabelText(`${mode} scale`)).toHaveTextContent('unset');
    }
});

it('restores the main viewport when projections are disabled while one is expanded', async () => {
    const { rerender } = render(WorkspaceSceneProviderHarness, { props: { state: defaultProps } });
    await fireEvent.click(screen.getByRole('button', { name: 'Expand Top view' }));
    expect(defaultProps.onCuboidDraftChange).not.toHaveBeenCalled();
    await rerender({ state: { ...defaultProps, showOrthographicViews: false } });
    // A draft drawn in a removed viewport must not keep its highlight.
    expect(defaultProps.onCuboidDraftChange).toHaveBeenCalledExactlyOnceWith(null);
    expect(screen.getByRole('region', { name: 'perspective' })).toBeVisible();
    expect(screen.queryByRole('region', { name: 'top' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Restore views' })).not.toBeInTheDocument();
});

it('isolates camera state between separate workspace providers', async () => {
    const first = render(WorkspaceSceneProviderHarness, { props: { state: defaultProps } });
    const second = render(WorkspaceSceneProviderHarness, { props: { state: defaultProps } });
    await fireEvent.click(within(first.container).getByRole('button', { name: 'Navigate top' }));
    expect(within(first.container).getByLabelText('top scale')).toHaveTextContent('0.025');
    expect(within(first.container).getByLabelText('perspective scale')).toHaveTextContent('unset');
    expect(within(second.container).getByLabelText('perspective scale')).toHaveTextContent('unset');
});

it('moves the orthographic views to the right from their panel header', async () => {
    const onOrthographicDockChange = vi.fn();
    const { rerender } = render(WorkspaceSceneProviderHarness, {
        props: { state: { ...defaultProps, onOrthographicDockChange } }
    });
    expect(screen.getByTestId('projection-top').parentElement).toHaveClass('grid-cols-3');

    await fireEvent.click(
        screen.getByRole('button', { name: 'Show orthographic views on the right' })
    );
    expect(onOrthographicDockChange).toHaveBeenCalledWith('right');

    await rerender({ state: { ...defaultProps, orthographicDock: 'right' as const } });
    expect(screen.getByTestId('projection-top').parentElement).toHaveClass('grid-rows-3');
    expect(
        screen.getByRole('button', { name: 'Show orthographic views at the bottom' })
    ).toBeInTheDocument();
});

it('passes the lock state to every viewport', () => {
    const locked = createAnnotationFixture();
    const transforms = createCuboidTransformState({ onTransform: async () => true });
    transforms.reconcile([locked, { ...locked, id: 'unlocked' }]);
    render(WorkspaceSceneProviderHarness, {
        props: {
            state: { ...defaultProps, transforms, isCuboidLocked: ({ id }) => id === locked.id }
        }
    });

    for (const mode of ['perspective', 'top', 'side', 'front']) {
        expect(screen.getByLabelText(`${mode} locked cuboids`)).toHaveTextContent('1');
    }
});

it('hides the orthographic views from their close button', async () => {
    const onToggleOrthographicProjections = vi.fn();
    render(WorkspaceSceneProviderHarness, {
        props: { state: { ...defaultProps, onToggleOrthographicProjections } }
    });

    await fireEvent.click(screen.getByRole('button', { name: 'Hide orthographic views' }));

    expect(onToggleOrthographicProjections).toHaveBeenCalledWith(false);
});

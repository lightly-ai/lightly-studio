import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { QueryClient } from '@tanstack/svelte-query';
import type { ComponentProps } from 'svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';
import TrackEditingHarness from './TrackEditingHarness.test.svelte';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/sdk.gen.ts')>()),
    getTracks: async () => ({ data: [] }),
    getFeatures: async () => ({ data: [] }),
    getAnalyticsConfig: async () => ({ data: undefined })
}));
vi.mock(
    '#lib/components/PointCloudLabelingWorkspace/pointCloudWorkspaceLayoutContext.svelte.ts',
    () => ({
        usePointCloudWorkspaceLayoutContext: () => () => ({
            datasetId: 'ds-1',
            isTrackLocked: () => false
        })
    })
);

const BUTTON_NAME = 'Apply dimensions to track';

function renderDetails(props: Omit<ComponentProps<typeof TrackEditingHarness>, 'client'>) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(TrackEditingHarness, { props: { ...props, client } });
}

describe('apply dimensions button', () => {
    beforeEach(() => {
        Element.prototype.scrollIntoView = vi.fn();
    });

    it('shows the button for an editable cuboid of a track', async () => {
        const onApplyDimensions = vi.fn();
        renderDetails({
            annotation: createAnnotationFixture(),
            editable: true,
            onApplyDimensions
        });

        await userEvent.click(screen.getByRole('button', { name: BUTTON_NAME }));

        expect(onApplyDimensions).toHaveBeenCalledOnce();
    });

    it('disables the button while the dimensions are applied', () => {
        renderDetails({
            annotation: createAnnotationFixture(),
            editable: true,
            onApplyDimensions: vi.fn(),
            isApplyingDimensions: true
        });

        expect(screen.getByRole('button', { name: 'Applying dimensions…' })).toBeDisabled();
    });

    it('hides the button when the cuboid has no track', () => {
        renderDetails({
            annotation: { ...createAnnotationFixture(), trackId: null },
            editable: true,
            onApplyDimensions: vi.fn()
        });

        expect(screen.queryByRole('button', { name: BUTTON_NAME })).not.toBeInTheDocument();
    });

    it('hides the button when the panel is not editable', () => {
        renderDetails({
            annotation: createAnnotationFixture(),
            editable: false,
            onApplyDimensions: vi.fn()
        });

        expect(screen.queryByRole('button', { name: BUTTON_NAME })).not.toBeInTheDocument();
    });

    it('commits a typed dimension before it applies', async () => {
        const calls: string[] = [];
        const onAnnotationChange = vi.fn((annotation: { size: readonly number[] }) => {
            calls.push(`change ${annotation.size[0]}`);
        });
        const onApplyDimensions = vi.fn(() => {
            calls.push('apply');
        });
        renderDetails({
            annotation: createAnnotationFixture(),
            editable: true,
            onAnnotationChange,
            onApplyDimensions
        });
        const user = userEvent.setup();

        const input = screen.getByRole('spinbutton', { name: 'dimension l' });
        await user.clear(input);
        await user.type(input, '5');
        await user.click(screen.getByRole('button', { name: BUTTON_NAME }));

        expect(calls).toEqual(['change 5', 'apply']);
    });
});

import { render } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { describe, it, expect, vi } from 'vitest';
import ProviderHarness from './PointCloudWorkspaceProviderHarness.svelte';
import NoProviderHarness from './UsePointCloudWorkspaceContextNoProviderHarness.svelte';
import type { PointCloudWorkspaceContext } from './types';

// The provider harness builds the context, which calls query-backed hooks; stub them out.
vi.mock('#lib/hooks/useMcapSequenceSummary/useMcapSequenceSummary.ts', () => ({
    useMcapSequenceSummary: () => ({
        summary: { data: undefined, isLoading: false, isError: false },
        refetch: vi.fn()
    })
}));
vi.mock('#lib/hooks/useTickDetails/useTickDetails.ts', () => ({
    useTickDetails: () => ({
        tickDetails: { data: undefined, isLoading: false, isError: false, refetch: vi.fn() }
    })
}));
vi.mock('#lib/hooks/useMcapSequenceTicks/useMcapSequenceTicks.svelte.ts', () => ({
    useMcapSequenceTicks: () => ({
        ticks: { data: { ticks: [] } },
        refetch: vi.fn()
    })
}));
vi.mock('#lib/hooks/useCloudPointFrame/useCloudPointFrame.svelte.ts', () => ({
    useCloudPointFrame: () => ({
        query: { data: undefined, isLoading: false, isError: false, refetch: vi.fn() }
    })
}));

describe('usePointCloudWorkspaceContext', () => {
    it('returns the context registered by the provider', () => {
        let result:
            | { created: PointCloudWorkspaceContext; used: PointCloudWorkspaceContext }
            | undefined;
        render(ProviderHarness, {
            datasetId: 'dataset-1',
            sequenceId: 'seq-1',
            onReady: (r: {
                created: PointCloudWorkspaceContext;
                used: PointCloudWorkspaceContext;
            }) => {
                result = r;
            }
        });
        flushSync();
        expect(result?.used).toBe(result?.created);
    });

    it('throws when no provider is present', () => {
        expect(() => render(NoProviderHarness)).toThrow('PointCloudWorkspaceContext not found');
    });
});

<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { QueryClientProvider } from '@tanstack/svelte-query';
    import type { ComponentProps } from 'svelte';
    import { expect, fn } from 'storybook/test';
    import { client } from '$lib/api/lightly_studio_local/client.gen';
    import { useGlobalStorage } from '$lib/hooks';
    import SamplingActions from './SamplingActions.svelte';

    const sampleIds = ['first', 'second'];
    const SERVICE_UNAVAILABLE = 503;
    const ASSIGNMENT_LATENCY_MS = 100;
    const retryCollection = 'story-assign-retry';

    function previewArgs(collectionId: string) {
        const view = { collection_id: collectionId, mode: 'normal' as const };
        return { result: { ids: sampleIds, view }, viewParams: view };
    }
    const videoView = { collection_id: 'story-video-preview', mode: 'video' as const, filter: {} };
    const filtered = previewArgs('story-filtered-preview');

    function mockSamplingRequests(collectionId: string) {
        const collection = '/api/collections/' + collectionId;
        let failAssignment = collectionId === retryCollection;
        const id = client.interceptors.request.use((request, options) => {
            const path = new URL(request.url).pathname;
            if (path === collection + '/tags') {
                options.fetch = async () =>
                    Response.json(request.method === 'POST' ? { tag_id: 'batch' } : []);
            }
            if (path === collection + '/tags/batch/add/samples') {
                options.fetch = async () => {
                    await new Promise((resolve) => setTimeout(resolve, ASSIGNMENT_LATENCY_MS));
                    if (!failAssignment) return Response.json(true);
                    failAssignment = false;
                    return Response.json(
                        { detail: 'Assignment unavailable' },
                        { status: SERVICE_UNAVAILABLE }
                    );
                };
            }
            if (path === collection + '/images/list')
                options.fetch = async () => Response.json({ data: [], total_count: 1 });
            if (path === '/api/features') options.fetch = async () => Response.json([]);
            if (path === '/api/analytics/config') options.fetch = async () => Response.json(null);
            return request;
        });
        return () => client.interceptors.request.eject(id);
    }

    const { Story } = defineMeta({
        title: 'Components/Sampling/SamplingActions',
        component: SamplingActions,
        args: { preview: { run: fn(), reset: fn(), disabled: false, busy: false } },
        beforeEach: ({ args }) => {
            const collectionId = args.viewParams.collection_id;
            const { setAllSelectedSampleIds } = useGlobalStorage();
            setAllSelectedSampleIds(collectionId, new Set(args.result?.ids));
            const removeMocks = mockSamplingRequests(collectionId);
            return () => {
                removeMocks();
                setAllSelectedSampleIds(collectionId, new Set());
            };
        }
    });
</script>

{#snippet template(args: ComponentProps<typeof SamplingActions>)}
    <QueryClientProvider>
        <SamplingActions {...args} />
    </QueryClientProvider>
{/snippet}

<Story
    name="Empty view"
    args={{
        viewParams: previewArgs('story-empty-view').viewParams,
        preview: { run: fn(), reset: fn(), disabled: true, busy: false }
    }}
    {template}
/>

<Story
    name="Filtered preview"
    args={{ ...filtered, viewParams: { ...filtered.viewParams, filters: { tag_ids: ['narrow'] } } }}
    {template}
    play={async ({ canvas }) => {
        await expect(
            await canvas.findByText('1 of 2 previewed images match the current view.')
        ).toBeVisible();
    }}
/>

<Story
    name="Assignment failed"
    args={previewArgs(retryCollection)}
    {template}
    play={async ({ canvas, userEvent }) => {
        const name = canvas.getByLabelText('Result tag');
        await userEvent.type(name, 'Batch 1');
        await userEvent.click(canvas.getByRole('button', { name: 'Save tag' }));
        await expect(await canvas.findByRole('alert')).toHaveTextContent('Click Save tag to retry');
        await expect(name).toBeDisabled();
    }}
/>

<Story
    name="Saved tag"
    args={previewArgs('story-saved-tag')}
    {template}
    play={async ({ canvas, userEvent }) => {
        await userEvent.type(canvas.getByLabelText('Result tag'), 'Batch 1');
        await userEvent.click(canvas.getByRole('button', { name: 'Save tag' }));
        await expect(await canvas.findByText('Saved 2 images to Batch 1.')).toBeVisible();
    }}
/>

<Story
    name="Save video preview"
    args={{ result: { ids: sampleIds, view: videoView }, viewParams: videoView }}
    {template}
    play={async ({ canvas, userEvent }) => {
        await expect(canvas.getByText('Save all 2 previewed videos.')).toBeVisible();
        await userEvent.type(canvas.getByLabelText('Result tag'), 'Review');
        await userEvent.click(canvas.getByRole('button', { name: 'Save tag' }));
        await expect(await canvas.findByText('Saved 2 videos to Review.')).toBeVisible();
    }}
/>

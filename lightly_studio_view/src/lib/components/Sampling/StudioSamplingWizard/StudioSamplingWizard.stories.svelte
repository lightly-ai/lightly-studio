<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { QueryClient, QueryClientProvider } from '@tanstack/svelte-query';
    import type { ComponentProps } from 'svelte';
    import { expect, fn, waitFor, within } from 'storybook/test';
    import { client } from '$lib/api/lightly_studio_local/client.gen';
    import { useGlobalStorage } from '$lib/hooks';
    import { createImagesInfiniteOptions } from '$lib/hooks/useImagesInfinite';
    import StudioSamplingWizard from './StudioSamplingWizard.svelte';

    const SERVICE_UNAVAILABLE_STATUS = 503;
    const REQUEST_LATENCY_MS = 100;
    const imageIds = ['image-1', 'image-2', 'image-3', 'image-4'];
    function storyArgs(scenario: string) {
        const collectionId = 'sampling-story-' + scenario;
        return {
            collectionId,
            viewParams: { collection_id: collectionId, mode: 'normal' as const }
        };
    }

    const loading = storyArgs('loading');
    const failure = storyArgs('error');
    const retry = storyArgs('retry');

    async function previewResponse(collectionId: string, request: Request): Promise<Response> {
        if (collectionId === loading.collectionId) {
            return new Promise((_, reject) => {
                request.signal.addEventListener('abort', () => reject(request.signal.reason), {
                    once: true
                });
            });
        }
        await new Promise((resolve) => setTimeout(resolve, REQUEST_LATENCY_MS));
        if (collectionId === failure.collectionId) {
            return Response.json(
                { detail: 'Preview unavailable' },
                { status: SERVICE_UNAVAILABLE_STATUS }
            );
        }
        const { n_samples_to_select } = await request.json();
        return Response.json(imageIds.slice(0, n_samples_to_select));
    }

    function gridClient(view: ComponentProps<typeof StudioSamplingWizard>['viewParams']) {
        const queryClient = new QueryClient();
        queryClient.setQueryData(createImagesInfiniteOptions(view).queryKey, {
            pages: [{ data: [], total_count: imageIds.length }],
            pageParams: [0]
        });
        return queryClient;
    }

    const { Story } = defineMeta({
        title: 'Components/Sampling/StudioSamplingWizard',
        component: StudioSamplingWizard,
        args: { onClose: fn() },
        beforeEach: ({ args }) => {
            let failAssignment = args.collectionId === retry.collectionId;
            const collection = '/api/collections/' + args.collectionId;
            const emptyEndpoints = ['/metadata/info', '/annotation_labels'];
            const id = client.interceptors.request.use((request, options) => {
                const pathname = new URL(request.url).pathname;
                if (pathname === collection + '/annotation_collections')
                    options.fetch = async () =>
                        Response.json([
                            {
                                collection_id: 'boxes',
                                name: 'Ground truth',
                                annotation_types: ['object_detection']
                            }
                        ]);
                if (pathname === collection + '/metadata/value-counts')
                    options.fetch = async () => Response.json({});
                if (pathname === collection + '/tags')
                    options.fetch = async () =>
                        Response.json(request.method === 'POST' ? { tag_id: 'batch' } : []);
                if (pathname === collection + '/tags/batch/add/samples')
                    options.fetch = async () => {
                        await new Promise((resolve) => setTimeout(resolve, REQUEST_LATENCY_MS));
                        if (failAssignment) {
                            failAssignment = false;
                            return Response.json({}, { status: SERVICE_UNAVAILABLE_STATUS });
                        }
                        return Response.json(true);
                    };
                if (pathname === collection + '/sampling')
                    options.fetch = async () => {
                        await new Promise((resolve) => setTimeout(resolve, REQUEST_LATENCY_MS));
                        const { n_samples_to_select } = await request.json();
                        return Response.json({
                            n_samples_selected: n_samples_to_select,
                            n_samples_without_embedding: 0
                        });
                    };
                if (pathname === collection + '/sampling/preview')
                    options.fetch = () => previewResponse(args.collectionId, request);
                if (emptyEndpoints.some((endpoint) => pathname === collection + endpoint))
                    options.fetch = async () => Response.json([]);
                if (pathname === '/api/features') options.fetch = async () => Response.json([]);
                if (pathname === '/api/analytics/config')
                    options.fetch = async () => Response.json(null);
                return request;
            });
            return () => client.interceptors.request.eject(id);
        }
    });
</script>

{#snippet template(args: ComponentProps<typeof StudioSamplingWizard>)}
    <QueryClientProvider client={gridClient(args.viewParams)}>
        <StudioSamplingWizard {...args} />
    </QueryClientProvider>
{/snippet}

<Story
    name="Invalid count"
    args={storyArgs('validation')}
    {template}
    play={async ({ canvas, userEvent }) => {
        const count = canvas.getByRole('spinbutton', { name: 'Number of images' });
        await userEvent.clear(count);
        await userEvent.type(count, '5');
        await expect(canvas.getByRole('button', { name: 'Preview' })).toBeDisabled();
    }}
/>
<Story
    name="Loading"
    args={loading}
    {template}
    play={async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: 'Preview' }));
        await expect(await canvas.findByRole('button', { name: 'Previewing…' })).toBeDisabled();
    }}
/>
<Story
    name="Success"
    args={storyArgs('success')}
    {template}
    play={async ({ canvas, userEvent }) => {
        const count = canvas.getByRole('spinbutton', { name: 'Number of images' });
        await userEvent.clear(count);
        await userEvent.type(count, '2');
        await userEvent.click(canvas.getByRole('button', { name: 'Preview' }));
        await expect(await canvas.findByRole('status')).toHaveTextContent(
            '2 images selected in the grid.'
        );
    }}
/>
<Story
    name="Error"
    args={failure}
    {template}
    play={async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: 'Preview' }));
        await expect(await canvas.findByRole('alert')).toBeVisible();
        await expect(canvas.getByRole('button', { name: 'Preview' })).toBeEnabled();
    }}
/>

<Story
    name="Cleared grid selection"
    args={storyArgs('cleared')}
    {template}
    play={async ({ args, canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: 'Preview' }));
        const status = await canvas.findByRole('status');
        await expect(status).toHaveTextContent('4 images selected in the grid.');
        useGlobalStorage().setAllSelectedSampleIds(args.collectionId, new Set());
        await expect(await canvas.findByText('0 images selected in the grid.')).toBe(status);
    }}
/>

<Story
    name="Saved tag"
    args={storyArgs('saved')}
    {template}
    play={async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: 'Preview' }));
        await expect(await canvas.findByText('4 images selected in the grid.')).toBeVisible();
        await userEvent.type(await canvas.findByLabelText('Result tag'), 'Batch 1');
        await userEvent.click(canvas.getByRole('button', { name: 'Save tag' }));
        await expect(await canvas.findByText('Saved 4 images to Batch 1.')).toBeVisible();
    }}
/>

<Story
    name="Save directly from the current view"
    args={storyArgs('direct-save')}
    {template}
    play={async ({ canvas, userEvent }) => {
        await canvas.findByText('4 images in the current view.');
        await userEvent.type(canvas.getByLabelText('Result tag'), 'Batch 1');
        const save = canvas.getByRole('button', { name: 'Save tag' });
        await waitFor(() => expect(save).toBeEnabled());
        await userEvent.click(save);
        await expect(await canvas.findByText('Saved 4 images to Batch 1.')).toBeVisible();
    }}
/>

<Story
    name="Annotated objects"
    args={storyArgs('objects')}
    {template}
    play={async ({ canvas, userEvent }) => {
        const objects = canvas.getByRole('radio', { name: 'Annotated objects' });
        await waitFor(() => expect(objects).toBeEnabled());
        await userEvent.click(objects);
        const source = canvas.getByRole('button', { name: 'Annotation source' });
        await expect(source).toHaveTextContent('All eligible sources');
        await userEvent.click(source);
        await userEvent.click(
            await within(source.ownerDocument.body).findByRole('option', { name: 'Ground truth' })
        );
        await expect(source).toHaveTextContent('Ground truth');
    }}
/>

<Story
    name="Remove near-duplicates"
    args={storyArgs('near-duplicates')}
    {template}
    play={async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: /Change goal/ }));
        await userEvent.click(canvas.getByRole('button', { name: /^Remove near-duplicates/ }));
        await expect(canvas.getByRole('spinbutton', { name: /Minimum distance/i })).toHaveValue(
            0.2
        );
        const maximum = canvas.getByRole('spinbutton', { name: 'Maximum images to keep' });
        await expect(maximum).toHaveValue(null);
        await userEvent.type(maximum, '2');
        await userEvent.click(canvas.getByRole('button', { name: 'Preview' }));
        await expect(await canvas.findByText('Save all 2 previewed images.')).toBeVisible();
    }}
/>

<Story
    name="Advanced combination"
    args={storyArgs('advanced')}
    {template}
    play={async ({ canvas, userEvent }) => {
        const advanced = canvas.getByRole('button', { name: 'Advanced' });
        await userEvent.click(advanced);
        const page = within(advanced.ownerDocument.body);
        const dialog = within(await page.findByRole('dialog', { name: 'Advanced sampling' }));
        await userEvent.click(dialog.getByTestId('add-strategy-button'));
        await userEvent.click(await page.findByTestId('add-strategy-typicality'));
        await userEvent.click(dialog.getByRole('button', { name: 'Apply' }));
        await expect(
            await canvas.findByRole('button', { name: 'Change goal: Custom combination' })
        ).toBeVisible();
        await userEvent.click(canvas.getByRole('button', { name: 'Preview' }));
        await expect(await canvas.findByText('Save all 4 previewed images.')).toBeVisible();
    }}
/>

<Story
    name="Retry saving outliers"
    args={retry}
    {template}
    play={async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: /Change goal/ }));
        await userEvent.click(canvas.getByRole('button', { name: /^Find outliers/ }));
        const count = canvas.getByRole('spinbutton', { name: 'Number of images' });
        await userEvent.clear(count);
        await userEvent.type(count, '2');
        await userEvent.click(canvas.getByRole('button', { name: 'Preview' }));
        await canvas.findByText('Save all 2 previewed images.');
        await userEvent.type(canvas.getByLabelText('Result tag'), 'Review');
        const save = canvas.getByRole('button', { name: 'Save tag' });
        await userEvent.click(save);
        await expect(await canvas.findByRole('alert')).toHaveTextContent('Click Save tag to retry');
        await userEvent.click(save);
        await expect(await canvas.findByText('Saved 2 images to Review.')).toBeVisible();
    }}
/>

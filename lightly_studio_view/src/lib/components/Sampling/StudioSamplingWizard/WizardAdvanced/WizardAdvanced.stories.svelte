<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { QueryClient, QueryClientProvider } from '@tanstack/svelte-query';
    import type { ComponentProps } from 'svelte';
    import { readable } from 'svelte/store';
    import { fn } from 'storybook/test';
    import { createStrategyInstance, isStrategyInstanceValid } from '#lib/hooks/index.ts';
    import WizardAdvanced from './WizardAdvanced.svelte';

    const tagList = {
        tags: readable([]),
        error: readable(null),
        isLoading: readable(false),
        loadTags: fn(async () => {})
    };
    const { Story } = defineMeta({
        title: 'Components/Sampling/WizardAdvanced',
        component: WizardAdvanced,
        args: {
            sampleType: 'image',
            collectionId: 'example',
            initial: [createStrategyInstance('diversity')],
            tagList,
            draftProblem: (draft) =>
                draft.length && draft.every(isStrategyInstanceValid)
                    ? undefined
                    : 'Check the settings for each strategy.',
            onapply: fn(),
            onclose: fn()
        }
    });
</script>

{#snippet template(args: ComponentProps<typeof WizardAdvanced>)}
    <QueryClientProvider
        client={new QueryClient({
            defaultOptions: { queries: { initialData: [], staleTime: Infinity } }
        })}
    >
        <WizardAdvanced {...args} />
    </QueryClientProvider>
{/snippet}

<Story name="Apply or cancel" {template} />
<Story name="Invalid draft" args={{ initial: [createStrategyInstance('similarity')] }} {template} />
<Story
    name="Loading tags"
    args={{ tagList: { ...tagList, isLoading: readable(true) } }}
    {template}
/>

<Story
    name="Tag load error"
    args={{ tagList: { ...tagList, error: readable(new Error('Offline')) } }}
    {template}
/>

<Story name="Video strategies" args={{ sampleType: 'video' }} {template} />

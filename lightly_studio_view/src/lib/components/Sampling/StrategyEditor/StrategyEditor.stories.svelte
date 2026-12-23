<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { QueryClient, QueryClientProvider } from '@tanstack/svelte-query';
    import type { ComponentProps } from 'svelte';
    import { readable } from 'svelte/store';
    import { useStrategyBuilder } from '#lib/hooks/index.ts';
    import StrategyEditor from './StrategyEditor.svelte';

    function populated() {
        const builder = useStrategyBuilder();
        builder.addStrategy('diversity');
        builder.addStrategy('typicality');
        return builder;
    }

    const { Story } = defineMeta({
        title: 'Components/Sampling/StrategyEditor',
        component: StrategyEditor,
        args: {
            collectionId: 'example',
            tagList: { tags: readable([]), isLoading: readable(false), error: readable(null) },
            isVideoCollection: false,
            isSequenceCollection: false
        }
    });
</script>

{#snippet template(args: ComponentProps<typeof StrategyEditor>)}
    <QueryClientProvider
        client={new QueryClient({
            defaultOptions: { queries: { initialData: [], staleTime: Infinity } }
        })}
    >
        <StrategyEditor {...args} />
    </QueryClientProvider>
{/snippet}

<Story name="Empty" args={{ builder: useStrategyBuilder() }} {template} />
<Story name="Populated" args={{ builder: populated() }} {template} />
<Story
    name="Video restrictions"
    args={{ builder: useStrategyBuilder(), isVideoCollection: true }}
    {template}
    play={async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByTestId('add-strategy-button'));
    }}
/>

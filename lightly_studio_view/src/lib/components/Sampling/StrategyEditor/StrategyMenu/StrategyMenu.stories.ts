import type { Meta, StoryObj } from '@storybook/sveltekit';
import { fn } from 'storybook/test';
import { createStrategyInstance } from '$lib/hooks/useStrategyBuilder';
import StrategyMenu from './StrategyMenu.svelte';

const fields = {
    metadataStatus: 'success' as const,
    labelsStatus: 'success' as const,
    sourcesStatus: 'success' as const,
    metadataFieldNames: [],
    categoricalMetadataFieldNames: [],
    annotationLabels: [],
    annotationSourceOptions: [],
    croppableAnnotationSourceOptions: [],
    hasMetadataFields: false,
    hasCategoricalMetadataFields: false,
    hasAnnotationLabels: false,
    hasCroppableAnnotationSources: false
};
const meta = {
    title: 'Components/Sampling/StrategyMenu',
    component: StrategyMenu,
    args: {
        fields,
        instances: [],
        tagStatus: 'success',
        hasTags: false,
        isVideoCollection: false,
        isSequenceCollection: false,
        onAdd: fn(),
        onMenuOpen: fn()
    },
    play: async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByTestId('add-strategy-button'));
    }
} satisfies Meta<typeof StrategyMenu>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Empty: Story = {};
export const Loading: Story = {
    args: {
        tagStatus: 'pending',
        fields: {
            ...fields,
            metadataStatus: 'pending',
            labelsStatus: 'pending',
            sourcesStatus: 'pending'
        }
    }
};
export const Error: Story = {
    args: {
        tagStatus: 'error',
        fields: {
            ...fields,
            metadataStatus: 'error',
            labelsStatus: 'error',
            sourcesStatus: 'error'
        }
    }
};
export const Video: Story = { args: { isVideoCollection: true } };
export const Sequence: Story = { args: { isSequenceCollection: true } };
export const Duplicates: Story = {
    args: {
        instances: [createStrategyInstance('diversity'), createStrategyInstance('deduplication')]
    }
};

import type { QueryStatus } from '@tanstack/svelte-query';
import type { Meta, StoryObj } from '@storybook/sveltekit';
import { fn } from 'storybook/test';
import { createStrategyInstance } from '#lib/hooks/index.ts';
import StrategyMenu from './StrategyMenu.svelte';

function fields(status: QueryStatus) {
    return {
        metadataStatus: status,
        labelsStatus: status,
        sourcesStatus: status,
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
}
const meta = {
    title: 'Components/Sampling/StrategyMenu',
    component: StrategyMenu,
    args: {
        fields: fields('success'),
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
export const Loading: Story = { args: { tagStatus: 'pending', fields: fields('pending') } };
export const Error: Story = { args: { tagStatus: 'error', fields: fields('error') } };
export const Video: Story = { args: { isVideoCollection: true } };
export const Sequence: Story = { args: { isSequenceCollection: true } };
export const Duplicates: Story = {
    args: {
        instances: [createStrategyInstance('diversity'), createStrategyInstance('deduplication')]
    }
};

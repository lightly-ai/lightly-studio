import type { Meta, StoryObj } from '@storybook/sveltekit';
import { fn } from 'storybook/test';
import GoalSettings from './GoalSettings.svelte';
import { defaultPresetSettings } from '../useSamplingRequest.svelte';

const meta = {
    title: 'Components/Sampling/GoalSettings',
    component: GoalSettings,
    args: {
        sampleType: 'image',
        ...defaultPresetSettings,
        sources: [{ id: 'boxes', name: 'Ground truth' }],
        disabled: false,
        onchange: fn()
    }
} satisfies Meta<typeof GoalSettings>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Scenes: Story = {};
export const AnnotatedObjects: Story = { args: { objectSource: '' } };
export const SelectedSource: Story = { args: { objectSource: 'boxes' } };
export const SourceUnavailable: Story = { args: { objectSource: 'removed' } };
export const Videos: Story = { args: { sampleType: 'video' } };

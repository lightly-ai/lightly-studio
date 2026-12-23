<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';
    import PointCloudAnnotationDetails from './PointCloudAnnotationDetails.svelte';
    import WorkspaceStoryProvider from '#lib/components/PointCloudLabelingWorkspace/WorkspaceStoryProvider/WorkspaceStoryProvider.test.svelte';

    const base = createAnnotationFixture();
    const baseAnnotation = {
        ...base,
        center: [10.5, -2.3, 1.8] as [number, number, number],
        size: [4.2, 1.9, 1.6] as [number, number, number],
        rotation: [0, 0, Math.sin(Math.PI / 8), Math.cos(Math.PI / 8)] as [
            number,
            number,
            number,
            number
        ]
    };

    const { Story } = defineMeta({
        title: 'Components/PointCloudLabelingWorkspace/PointCloudAnnotationDetails',
        component: PointCloudAnnotationDetails,
        decorators: [() => ({ Component: WorkspaceStoryProvider })],
        tags: ['autodocs'],
        parameters: { layout: 'padded' },
        args: {
            annotation: baseAnnotation,
            annotationSourceName: 'Ground Truth'
        }
    });
</script>

<Story name="Default" />

<Story name="With point count" args={{ pointCount: 12345 }} />

<Story
    name="Without track number"
    args={{
        annotation: { ...baseAnnotation, trackNumber: null }
    }}
/>

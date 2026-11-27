<script module>
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { fn } from 'storybook/test';
    import TimeSeriesPlot from './TimeSeriesPlot.svelte';

    const { Story } = defineMeta({
        title: 'Components/TimeSeriesPlot',
        component: TimeSeriesPlot,
        tags: ['autodocs'],
        args: { onMarkerClick: fn(), onXClick: fn() }
    });
</script>

<script lang="ts">
    import type { TimeSeriesGroup, TimeSeriesMarker, TimeSeriesSignal } from './types';

    const FRAME_COUNT = 60;
    const frames = Array.from({ length: FRAME_COUNT }, (_, index) => index);
    const formatFrame = (x: number) => `Frame ${x + 1}`;

    const trackSignals: TimeSeriesSignal[] = [
        {
            id: 'speed',
            label: 'Speed',
            unit: 'm/s',
            groupId: 'speed',
            threshold: 8,
            points: frames.map((x) => ({
                x,
                y: x >= 30 && x < 37 ? null : x === 20 ? 14 : 4 + Math.sin(x / 5)
            }))
        },
        {
            id: 'size',
            label: 'Size change',
            unit: '%',
            groupId: 'size',
            threshold: 10,
            points: frames.map((x) => ({ x, y: x >= 30 && x < 37 ? null : 2 + (x % 7) }))
        },
        {
            id: 'heading',
            label: 'Heading change',
            unit: '°',
            groupId: 'heading',
            threshold: 20,
            points: frames.map((x) => ({ x, y: x === 45 ? 170 : x % 5 }))
        }
    ];
    const trackGroups: TimeSeriesGroup[] = [
        { id: 'speed', label: 'Speed', unit: 'm/s' },
        { id: 'size', label: 'Size change', unit: '%' },
        { id: 'heading', label: 'Heading change', unit: '°' }
    ];
    const trackMarkers: TimeSeriesMarker[] = [
        { id: 'spike', x: 20, signalId: 'speed', label: 'Speed spike' },
        { id: 'flip', x: 45, signalId: 'heading', label: 'Heading flip', severity: 'error' },
        { id: 'gap', x: 30, xEnd: 36, label: 'Gap', severity: 'error' }
    ];

    const imuSignals: TimeSeriesSignal[] = ['ax', 'ay', 'az'].map((id, axis) => ({
        id,
        label: id,
        unit: 'm/s²',
        groupId: 'acceleration',
        points: frames.map((x) => ({ x: x / 10, y: Math.sin(x / 6 + axis) * (axis + 1) }))
    }));
    const imuGroups: TimeSeriesGroup[] = [
        { id: 'acceleration', label: 'Acceleration', unit: 'm/s²' }
    ];
</script>

<Story
    name="Track quality (3 groups)"
    args={{
        title: 'Car #3 · 3 warnings',
        signals: trackSignals,
        groups: trackGroups,
        markers: trackMarkers,
        cursorX: 25,
        formatX: formatFrame
    }}
/>

<Story
    name="IMU (one group)"
    args={{
        title: 'IMU',
        signals: imuSignals,
        groups: imuGroups,
        formatX: (x: number) => `${x.toFixed(1)} s`
    }}
/>

<Story name="Empty" args={{ title: 'Track quality', signals: [] }} />

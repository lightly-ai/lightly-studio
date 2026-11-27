import { describe, expect, it } from 'vitest';
import { trackQualityToTimeSeries } from './trackQualityToTimeSeries';
import { createQuality, createTrack, createWarning } from './trackQualityFixtures';

const track = createTrack();

function getSignal(speeds: (number | null)[], id: string) {
    const { signals } = trackQualityToTimeSeries({ track, quality: createQuality({ speeds }) });
    return signals.find((signal) => signal.id === id)!;
}

describe('trackQualityToTimeSeries', () => {
    it('maps values to three grouped signals', () => {
        const { signals } = trackQualityToTimeSeries({ track, quality: createQuality() });
        expect(signals.map((s) => [s.id, s.groupId, s.unit])).toEqual([
            ['speed', 'speed', 'm/s'],
            ['size_change', 'size_change', '%'],
            ['heading_change', 'heading_change', '°']
        ]);
    });

    it('uses the tick as x and keeps a missing speed as null', () => {
        expect(getSignal([10, null], 'speed').points).toEqual([
            { x: 0, y: 10 },
            { x: 1, y: null }
        ]);
    });

    it('sets the speed threshold at three times the median', () => {
        expect(getSignal([10, 10, 10, 40], 'speed').threshold).toBe(30);
    });

    it('sets the speed threshold two above a small median', () => {
        expect(getSignal([0.5, 0.5, 0.5, 5], 'speed').threshold).toBe(2.5);
    });

    it('sets the size threshold at the floor for a small median', () => {
        expect(getSignal([10, 10, 10], 'size_change').threshold).toBe(10);
    });

    it('sets no median threshold with fewer than three values', () => {
        const quality = createQuality({ speeds: [10, 10] });
        const { signals } = trackQualityToTimeSeries({ track, quality });
        expect(signals.map((s) => s.threshold)).toEqual([undefined, undefined, 150]);
    });

    it('maps a speed spike to a marker on the speed signal with its annotation as target', () => {
        const quality = createQuality({ warnings: [createWarning()] });
        const { markers, targets } = trackQualityToTimeSeries({ track, quality });
        expect(markers).toEqual([
            {
                id: 'speed_spike:3',
                x: 3,
                signalId: 'speed',
                label: 'Speed jump',
                severity: 'error'
            }
        ]);
        expect(targets.get('speed_spike:3')).toEqual({ seqNumber: 3, annotationId: 'a-pred-3' });
    });

    it.each([
        ['size_change', 'size_change', 'Size change'],
        ['heading_flip', 'heading_change', 'Heading flip'],
        ['heading_spike', 'heading_change', 'Heading jump']
    ] as const)('maps %s to the %s signal', (rule, signalId, label) => {
        const quality = createQuality({ warnings: [createWarning({ rule })] });
        const { markers } = trackQualityToTimeSeries({ track, quality });
        expect(markers[0]).toMatchObject({ id: `${rule}:3`, signalId, label });
    });

    it('maps a gap to a range marker without annotation', () => {
        const warning = createWarning({ rule: 'gap', seq_number: 4, end_seq_number: 9, value: 6 });
        const { markers, targets } = trackQualityToTimeSeries({
            track,
            quality: createQuality({ warnings: [warning] })
        });
        expect(markers[0]).toEqual({
            id: 'gap:4',
            x: 4,
            xEnd: 9,
            label: 'Gap of 6 frames',
            severity: 'error'
        });
        expect(markers[0].signalId).toBeUndefined();
        expect(targets.get('gap:4')).toEqual({ seqNumber: 4, annotationId: null });
    });
});

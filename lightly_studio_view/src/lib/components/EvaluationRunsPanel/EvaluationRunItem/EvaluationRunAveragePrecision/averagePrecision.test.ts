import { describe, expect, it } from 'vitest';
import {
    classesByAveragePrecision,
    formatAveragePrecision,
    hasAveragePrecision,
    meanAveragePrecisionAtIou
} from './averagePrecision';

describe('hasAveragePrecision', () => {
    it('is true only for a run that stored average precision', () => {
        expect(hasAveragePrecision({ compute_average_precision: true })).toBe(true);
        expect(hasAveragePrecision({ compute_average_precision: false })).toBe(false);
        expect(hasAveragePrecision({ iou_threshold: 0.5 })).toBe(false);
    });
});

describe('formatAveragePrecision', () => {
    it('shows three decimals, and a dash for a missing value', () => {
        expect(formatAveragePrecision(0.42317)).toBe('0.423');
        expect(formatAveragePrecision(null)).toBe('–');
        expect(formatAveragePrecision(undefined)).toBe('–');
    });
});

describe('meanAveragePrecisionAtIou', () => {
    it('reads the threshold from its string key', () => {
        const metrics = { mean_average_precision_by_iou_threshold: { '0.5': 0.6, '0.75': 0.4 } };

        expect(meanAveragePrecisionAtIou(metrics, 0.5)).toBe(0.6);
        expect(meanAveragePrecisionAtIou(metrics, 0.75)).toBe(0.4);
        expect(
            meanAveragePrecisionAtIou({ mean_average_precision_by_iou_threshold: null }, 0.5)
        ).toBeUndefined();
    });
});

describe('classesByAveragePrecision', () => {
    it('lists the classes with average precision, the best first', () => {
        expect(
            classesByAveragePrecision([
                { label: 'cat', average_precision: 0.3 },
                { label: 'dog', average_precision: 0.8 },
                { label: 'bird', average_precision: null }
            ])
        ).toEqual([
            { label: 'dog', averagePrecision: 0.8 },
            { label: 'cat', averagePrecision: 0.3 }
        ]);
    });
});

import { describe, expect, it } from 'vitest';
import { keepPreviousTickPosition } from './keepPreviousTickPosition';

const previous = { position: [12, -3, 0] };
const key = {
    datasetId: 'dataset-1',
    sequenceId: 'sequence-1',
    referenceFrameId: 'map',
    egoFrameId: 'CABIN'
};

function previousQuery({
    datasetId = 'dataset-1',
    sequenceId = 'sequence-1',
    targetFrameId = 'map',
    egoFrameId = 'CABIN'
} = {}) {
    return {
        queryKey: [
            {
                path: { dataset_id: datasetId, sequence_id: sequenceId, seq_number: 3 },
                query: { target_frame_id: targetFrameId, ego_frame_id: egoFrameId }
            }
        ]
    };
}

describe('keepPreviousTickPosition', () => {
    it('keeps the previous position of another tick in the same sequence and frames', () => {
        expect(keepPreviousTickPosition(previous, previousQuery(), key)).toBe(previous);
    });

    it('drops the previous position after the dataset changes', () => {
        const query = previousQuery({ datasetId: 'dataset-2' });

        expect(keepPreviousTickPosition(previous, query, key)).toBeUndefined();
    });

    it('drops the previous position after the sequence changes', () => {
        const query = previousQuery({ sequenceId: 'sequence-2' });

        expect(keepPreviousTickPosition(previous, query, key)).toBeUndefined();
    });

    it('drops the previous position after the reference frame changes', () => {
        const query = previousQuery({ targetFrameId: 'CABIN' });

        expect(keepPreviousTickPosition(previous, query, key)).toBeUndefined();
    });

    it('drops the previous position after the ego frame changes', () => {
        const query = previousQuery({ egoFrameId: 'base_link' });

        expect(keepPreviousTickPosition(previous, query, key)).toBeUndefined();
    });

    it('drops the previous position when the previous query key has no path or query', () => {
        expect(keepPreviousTickPosition(previous, { queryKey: [{}] }, key)).toBeUndefined();
    });

    it('drops the previous position without a previous query', () => {
        expect(keepPreviousTickPosition(previous, undefined, key)).toBeUndefined();
    });
});

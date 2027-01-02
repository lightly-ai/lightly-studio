import { describe, expect, it, vi } from 'vitest';
import type { MaskEditStore } from './createMaskEditStore';
import { sendCardRequests } from './sendCardRequests';

describe('sendCardRequests', () => {
    it('queues all requests in the store in one call', () => {
        const results = [Promise.resolve('copy'), Promise.resolve(undefined)];
        const queueRequests = vi.fn(() => results);
        const store = { queueRequests } as unknown as MaskEditStore;
        const requests = [
            { send: vi.fn(async () => 'copy') },
            { send: vi.fn(async () => undefined), deletes: 'a' }
        ];

        expect(sendCardRequests(store, requests)).toBe(results);

        expect(queueRequests).toHaveBeenCalledExactlyOnceWith(requests);
        expect(requests[0].send).not.toHaveBeenCalled();
    });

    it('sends directly and in order without a store, and rejects the rest after a failure', async () => {
        const failure = new Error('offline');
        const sent: string[] = [];
        let finishFirst!: (value: string) => void;
        const first = vi.fn(() => {
            sent.push('first');
            return new Promise<string>((resolve) => (finishFirst = resolve));
        });
        const second = vi.fn(async () => {
            sent.push('second');
            throw failure;
        });
        const third = vi.fn(async () => 'third');

        const [one, two, three] = sendCardRequests(undefined, [
            { send: first },
            { send: second },
            { send: third, deletes: 'a' }
        ]);
        await Promise.resolve();
        expect(sent).toEqual(['first']);
        finishFirst('first');

        await expect(one).resolves.toBe('first');
        await expect(two).rejects.toBe(failure);
        await expect(three).rejects.toBe(failure);
        expect(sent).toEqual(['first', 'second']);
        expect(third).not.toHaveBeenCalled();
    });
});

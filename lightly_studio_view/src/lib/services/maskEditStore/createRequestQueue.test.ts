import { describe, expect, it, vi } from 'vitest';
import { createRequestQueue } from './createRequestQueue';

interface Deferred {
    item: number;
    resolve: () => void;
    reject: (error: unknown) => void;
}

function setUpQueue() {
    const sent: Deferred[] = [];
    const onFailure = vi.fn<(item: number, error: unknown) => void>();
    const onEmpty = vi.fn<() => void>();
    const send = vi.fn((item: number) => {
        return new Promise<void>((resolve, reject) => {
            sent.push({ item, resolve, reject });
        });
    });
    const queue = createRequestQueue<number>({ send, onFailure, onEmpty });
    const sentItems = () => sent.map((request) => request.item);
    return { queue, send, sent, sentItems, onFailure, onEmpty };
}

const flushPromises = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

describe('createRequestQueue', () => {
    it('sends one item at a time, in order', async () => {
        const { queue, sent, sentItems } = setUpQueue();

        queue.push([1, 2]);
        expect(sentItems()).toEqual([1]);

        sent[0].resolve();
        await flushPromises();

        expect(sentItems()).toEqual([1, 2]);
    });

    it('sends items pushed while one is in flight after it', async () => {
        const { queue, sent, sentItems } = setUpQueue();

        queue.push([1]);
        queue.push([2]);
        expect(sentItems()).toEqual([1]);

        sent[0].resolve();
        await flushPromises();

        expect(sentItems()).toEqual([1, 2]);
    });

    it('calls onFailure with the failed item and keeps going with what is left', async () => {
        const { queue, sent, sentItems, onFailure } = setUpQueue();
        const error = new Error('boom');

        queue.push([1, 2]);
        sent[0].reject(error);
        await flushPromises();

        expect(onFailure).toHaveBeenCalledWith(1, error);
        expect(sentItems()).toEqual([1, 2]);
    });

    it('sends nothing more when onFailure drops the pending items', async () => {
        const { queue, sent, onFailure, onEmpty } = setUpQueue();
        const dropped: number[][] = [];
        onFailure.mockImplementation(() => dropped.push(queue.dropPending()));

        queue.push([1, 2, 3]);
        sent[0].reject(new Error('boom'));
        await flushPromises();

        expect(dropped).toEqual([[2, 3]]);
        expect(sent).toHaveLength(1);
        expect(queue.isEmpty()).toBe(true);
        expect(onEmpty).toHaveBeenCalledTimes(1);
    });

    it('sends an item pushed from onFailure after the items left', async () => {
        const { queue, sent, sentItems, onFailure } = setUpQueue();
        onFailure.mockImplementationOnce(() => queue.push([9]));

        queue.push([1, 2]);
        sent[0].reject(new Error('boom'));
        await flushPromises();
        sent[1].resolve();
        await flushPromises();

        expect(sentItems()).toEqual([1, 2, 9]);
    });

    it('treats a synchronous throw of send like a rejection', async () => {
        const onFailure = vi.fn();
        const onEmpty = vi.fn();
        const error = new Error('sync');
        const send = vi.fn((item: number): Promise<void> => {
            if (item === 1) throw error;
            return Promise.resolve();
        });
        const queue = createRequestQueue<number>({ send, onFailure, onEmpty });

        queue.push([1, 2]);
        await flushPromises();

        expect(onFailure).toHaveBeenCalledWith(1, error);
        expect(send).toHaveBeenCalledWith(2);
        expect(onEmpty).toHaveBeenCalledTimes(1);
    });

    it('calls onEmpty once after the last item settles', async () => {
        const { queue, sent, onEmpty } = setUpQueue();

        queue.push([1, 2]);
        sent[0].resolve();
        await flushPromises();
        expect(onEmpty).not.toHaveBeenCalled();

        sent[1].resolve();
        await flushPromises();

        expect(onEmpty).toHaveBeenCalledTimes(1);
    });

    it('calls onEmpty after the failure of the last item', async () => {
        const { queue, sent, onFailure, onEmpty } = setUpQueue();
        queue.push([1]);
        sent[0].reject(new Error('boom'));
        await flushPromises();

        expect(onEmpty).toHaveBeenCalledTimes(1);
        expect(onFailure.mock.invocationCallOrder[0]).toBeLessThan(
            onEmpty.mock.invocationCallOrder[0]
        );
    });

    it('does nothing when an empty list is pushed to an idle queue', async () => {
        const { queue, send, onEmpty } = setUpQueue();

        queue.push([]);
        await flushPromises();

        expect(send).not.toHaveBeenCalled();
        expect(onEmpty).not.toHaveBeenCalled();
    });

    it('is not empty while an item is in flight or queued', async () => {
        const { queue, sent } = setUpQueue();
        expect(queue.isEmpty()).toBe(true);

        queue.push([1, 2]);
        expect(queue.isEmpty()).toBe(false);

        sent[0].resolve();
        await flushPromises();
        expect(queue.isEmpty()).toBe(false);

        sent[1].resolve();
        await flushPromises();
        expect(queue.isEmpty()).toBe(true);
    });

    it('drops the pending items and leaves the one in flight', async () => {
        const { queue, sent, sentItems, onEmpty } = setUpQueue();

        queue.push([1, 2, 3]);
        expect(queue.dropPending()).toEqual([2, 3]);
        expect(queue.isEmpty()).toBe(false);

        sent[0].resolve();
        await flushPromises();

        expect(sentItems()).toEqual([1]);
        expect(onEmpty).toHaveBeenCalledTimes(1);
    });

    it('starts sending again when onEmpty pushes', async () => {
        const { queue, sent, sentItems, onEmpty } = setUpQueue();
        onEmpty.mockImplementationOnce(() => queue.push([2]));

        queue.push([1]);
        sent[0].resolve();
        await flushPromises();

        expect(sentItems()).toEqual([1, 2]);
        expect(queue.isEmpty()).toBe(false);
    });
});

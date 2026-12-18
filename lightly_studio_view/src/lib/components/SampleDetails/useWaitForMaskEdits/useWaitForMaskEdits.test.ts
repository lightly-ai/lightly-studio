import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
    createTestStore,
    flushPromises,
    segmentation
} from '$lib/services/maskEditStore/tests/helpers';
import { useWaitForMaskEdits } from './useWaitForMaskEdits.svelte';

type NavigateCallback = () => Promise<void> | void;

const { navigateCallbacks, destroyCallbacks } = vi.hoisted(() => ({
    navigateCallbacks: [] as NavigateCallback[],
    destroyCallbacks: [] as (() => void)[]
}));

vi.mock('$app/navigation', () => ({
    onNavigate: (callback: NavigateCallback) => navigateCallbacks.push(callback)
}));
vi.mock('svelte', async (importOriginal) => ({
    ...(await importOriginal<typeof import('svelte')>()),
    onDestroy: (callback: () => void) => destroyCallbacks.push(callback)
}));

function setup() {
    const testStore = createTestStore([segmentation('a', '1000')]);
    useWaitForMaskEdits(() => testStore.store);
    const navigate = () => navigateCallbacks[0]();
    return { ...testStore, navigate };
}

/** Whether the promise has resolved, after the microtasks ran. */
async function isResolved(promise: Promise<void> | void): Promise<boolean> {
    let resolved = false;
    void Promise.resolve(promise).then(() => {
        resolved = true;
    });
    await flushPromises();
    return resolved;
}

describe('useWaitForMaskEdits', () => {
    beforeEach(() => {
        navigateCallbacks.length = 0;
        destroyCallbacks.length = 0;
    });

    afterEach(() => {
        vi.useRealTimers();
        document.body.style.cursor = '';
    });

    it('returns nothing to wait for when the store is not busy', () => {
        const { navigate } = setup();

        expect(navigate()).toBeUndefined();
    });

    it('returns a promise that resolves once the store is idle', async () => {
        const { store, api, brush, navigate } = setup();
        store.stroke(brush('a', '0011'));

        const waiting = navigate();

        expect(waiting).toBeInstanceOf(Promise);
        expect(await isResolved(waiting)).toBe(false);
        await api.respond();
        expect(await isResolved(waiting)).toBe(true);
    });

    it('waits also for a stroke made during the wait', async () => {
        const { store, api, brush, navigate } = setup();
        store.stroke(brush('a', '0011'));
        const waiting = navigate();
        await flushPromises();

        store.stroke(brush('a', '0110'));
        await api.respond();

        expect(await isResolved(waiting)).toBe(false);
        await api.respond();
        expect(await isResolved(waiting)).toBe(true);
    });

    it('waits for a stroke that waits for its class', async () => {
        const { store, navigate } = setup();
        const open = store.openStroke();

        const waiting = navigate();

        expect(waiting).toBeInstanceOf(Promise);
        expect(await isResolved(waiting)).toBe(false);
        open.close();
    });

    it('stops waiting when the tool closes its open stroke', async () => {
        const { store, navigate } = setup();
        const open = store.openStroke();
        const waiting = navigate();

        open.close();

        expect(await isResolved(waiting)).toBe(true);
    });

    it('resolves after a failed request', async () => {
        const { store, api, brush, navigate } = setup();
        store.stroke(brush('a', '0011'));
        const waiting = navigate();

        await api.fail(new Error('boom'));

        expect(await isResolved(waiting)).toBe(true);
    });

    it('shows the busy cursor only while a navigation waits longer than 150 ms', async () => {
        vi.useFakeTimers();
        const { store, api, brush, navigate } = setup();
        store.stroke(brush('a', '0011'));
        void navigate();

        await vi.advanceTimersByTimeAsync(149);
        expect(document.body.style.cursor).toBe('');
        await vi.advanceTimersByTimeAsync(1);
        expect(document.body.style.cursor).toBe('progress');

        api.calls[0].resolve();
        await vi.advanceTimersByTimeAsync(0);
        expect(document.body.style.cursor).toBe('');
    });

    it('clears the busy cursor of every navigation that waited during one save', async () => {
        vi.useFakeTimers();
        const { store, brush, api, navigate } = setup();
        store.stroke(brush('a', '0011'));
        void navigate();
        await vi.advanceTimersByTimeAsync(100);
        void navigate();

        api.calls[0].resolve();
        await vi.advanceTimersByTimeAsync(0);
        await vi.advanceTimersByTimeAsync(1000);

        expect(document.body.style.cursor).toBe('');
        expect(vi.getTimerCount()).toBe(0);
    });

    it('removes the busy cursor when the panel unmounts during the wait', async () => {
        vi.useFakeTimers();
        const { store, brush, navigate } = setup();
        store.stroke(brush('a', '0011'));
        void navigate();
        await vi.advanceTimersByTimeAsync(150);

        destroyCallbacks.forEach((callback) => callback());

        expect(document.body.style.cursor).toBe('');
    });
});

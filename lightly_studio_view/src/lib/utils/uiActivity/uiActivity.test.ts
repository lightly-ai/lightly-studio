import { QueryClient } from '@tanstack/svelte-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
    NOT_AN_EDIT,
    PLAYBACK_REPORT_INTERVAL_MS,
    reportUiEdits,
    subscribeUiActivity,
    uiActivityArea,
    type UiActivityEvent,
    type UiActivityFilter,
    type UiViewName
} from './uiActivity';

const cleanups: (() => void)[] = [];

function mountArea(view: UiViewName = 'sample-details.image', playing = false) {
    const node = document.createElement('div');
    const child = document.createElement('button');
    node.appendChild(child);
    document.body.appendChild(node);
    const action = uiActivityArea(node, { view, playing });
    cleanups.push(() => {
        action.destroy?.();
        node.remove();
    });
    return { node, child, action };
}

function listen(filter?: UiActivityFilter) {
    const events: UiActivityEvent[] = [];
    cleanups.push(subscribeUiActivity((event) => events.push(event), filter));
    return events;
}

const kinds = (events: UiActivityEvent[]) => events.map((event) => event.kind);

function setHidden(hidden: boolean) {
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
    document.dispatchEvent(new Event('visibilitychange'));
}

describe('ui activity events', () => {
    beforeEach(() => {
        vi.useFakeTimers();
        vi.setSystemTime(new Date('2026-12-15T10:00:00Z'));
    });

    afterEach(() => {
        cleanups.splice(0).forEach((cleanup) => cleanup());
        vi.useRealTimers();
    });

    it('reports each kind of input on the area with its time and view', () => {
        const { node } = mountArea('sample-details.mcap');
        const events = listen();

        node.dispatchEvent(new MouseEvent('pointerdown'));
        node.dispatchEvent(new WheelEvent('wheel'));
        node.dispatchEvent(new MouseEvent('pointermove', { buttons: 1 }));
        node.dispatchEvent(new MouseEvent('pointerenter'));
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'a' }));

        expect(events).toEqual([
            { kind: 'click', at: Date.parse('2026-12-15T10:00:00Z'), view: 'sample-details.mcap' },
            { kind: 'wheel', at: expect.any(Number), view: 'sample-details.mcap' },
            { kind: 'drag', at: expect.any(Number), view: 'sample-details.mcap' },
            { kind: 'key', at: expect.any(Number), view: 'sample-details.mcap' }
        ]);
    });

    it('reports a plain mouse move as its own kind', () => {
        const { node } = mountArea();
        const events = listen();

        node.dispatchEvent(new MouseEvent('pointermove', { buttons: 0 }));

        expect(kinds(events)).toEqual(['pointer-move']);
    });

    it('reports a key only while the pointer is over the area or the key goes inside it', () => {
        const { node, child } = mountArea();
        const events = listen();

        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'a' }));
        child.dispatchEvent(new KeyboardEvent('keydown', { key: 'b', bubbles: true }));
        node.dispatchEvent(new MouseEvent('pointerenter'));
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'c' }));
        node.dispatchEvent(new MouseEvent('pointerleave'));
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'd' }));

        expect(kinds(events)).toEqual(['key', 'key']);
    });

    it('reports playback when it starts and while it runs, and stops when it stops', () => {
        const { action } = mountArea();
        const events = listen();

        action.update?.({ view: 'sample-details.image', playing: true });
        vi.advanceTimersByTime(PLAYBACK_REPORT_INTERVAL_MS * 2);
        action.update?.({ view: 'sample-details.image', playing: false });
        vi.advanceTimersByTime(PLAYBACK_REPORT_INTERVAL_MS * 3);

        expect(kinds(events)).toEqual(['playback', 'playback', 'playback']);
    });

    it('stops reporting playback when the area goes away', () => {
        const events = listen();
        const { action } = mountArea('sample-details.image', true);

        action.destroy?.();
        vi.advanceTimersByTime(PLAYBACK_REPORT_INTERVAL_MS * 3);

        expect(kinds(events)).toEqual(['playback']);
    });

    it('reports when the tab becomes hidden or visible', () => {
        mountArea();
        const events = listen();

        setHidden(true);
        setHidden(false);

        expect(kinds(events)).toEqual(['tab-hidden', 'tab-visible']);
    });

    it('reports a saved change as an edit in each view on screen', async () => {
        const client = new QueryClient();
        cleanups.push(reportUiEdits(client));
        mountArea('sample-details.mcap');
        const events = listen();

        await client
            .getMutationCache()
            .build(client, { mutationFn: async () => 'ok' })
            .execute(undefined);
        await client
            .getMutationCache()
            .build(client, { mutationFn: async () => Promise.reject(new Error('no')) })
            .execute(undefined)
            .catch(() => undefined);

        expect(events).toEqual([
            { kind: 'edit', at: expect.any(Number), view: 'sample-details.mcap' }
        ]);
    });

    it('reports no edit for a saved change marked as not an edit', async () => {
        const client = new QueryClient();
        cleanups.push(reportUiEdits(client));
        mountArea('sample-details.image');
        const events = listen();

        await client
            .getMutationCache()
            .build(client, { mutationFn: async () => 'ok', meta: NOT_AN_EDIT })
            .execute(undefined);

        expect(events).toEqual([]);
    });

    it('reports no edit when no view takes part', async () => {
        const client = new QueryClient();
        cleanups.push(reportUiEdits(client));
        const events = listen();

        await client
            .getMutationCache()
            .build(client, { mutationFn: async () => 'ok' })
            .execute(undefined);

        expect(events).toEqual([]);
    });

    it('gives each subscriber only the kinds and views it asked for', () => {
        const image = mountArea('sample-details.image');
        const mcap = mountArea('sample-details.mcap');
        const clicksOnMcap = listen({ kinds: ['click'], views: ['sample-details.mcap'] });
        const everything = listen();

        image.node.dispatchEvent(new MouseEvent('pointerdown'));
        mcap.node.dispatchEvent(new WheelEvent('wheel'));
        mcap.node.dispatchEvent(new MouseEvent('pointerdown'));

        expect(clicksOnMcap).toEqual([
            { kind: 'click', at: expect.any(Number), view: 'sample-details.mcap' }
        ]);
        expect(kinds(everything)).toEqual(['click', 'wheel', 'click']);
    });

    it('stops sending to a subscriber that unsubscribed', () => {
        const { node } = mountArea();
        const events: UiActivityEvent[] = [];
        const unsubscribe = subscribeUiActivity((event) => events.push(event));

        node.dispatchEvent(new MouseEvent('pointerdown'));
        unsubscribe();
        node.dispatchEvent(new MouseEvent('pointerdown'));

        expect(events).toHaveLength(1);
    });

    it('does nothing when nobody subscribes', () => {
        const { node, action } = mountArea();
        const click = new MouseEvent('pointerdown');
        const wheel = new WheelEvent('wheel');
        const now = vi.spyOn(Date, 'now');

        node.dispatchEvent(click);
        node.dispatchEvent(wheel);
        action.update?.({ view: 'sample-details.image', playing: true });

        expect(now).not.toHaveBeenCalled();
    });

    it('stops reporting input once the area goes away', () => {
        const { node, action } = mountArea();
        const events = listen();

        action.destroy?.();
        node.dispatchEvent(new MouseEvent('pointerdown'));
        setHidden(true);

        expect(events).toEqual([]);
    });
});

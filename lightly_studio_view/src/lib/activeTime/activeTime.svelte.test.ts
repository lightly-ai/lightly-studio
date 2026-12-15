import { flushSync } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/svelte-query';
import { reportUiEdits, uiActivityArea } from '$lib/utils';
import type { WorkflowFile } from '$lib/hooks';
import { HEARTBEAT_INTERVAL_MS, trackActiveTime, type ActiveTimeTarget } from './activeTime.svelte';

const params = { projectId: 'p', batchId: 'b', sampleId: 's1' };
const yourTurn = { sample_id: 's1', can_edit: true, your_turn: true } as WorkflowFile;
const cleanups: (() => void)[] = [];

function track(target: ActiveTimeTarget | null) {
    let current = target;
    const send = vi.fn(async () => {});
    cleanups.push($effect.root(() => trackActiveTime(() => current, send)));
    flushSync();
    const node = document.createElement('div');
    document.body.appendChild(node);
    const area = uiActivityArea(node, { view: 'sample-details.image' });
    cleanups.push(() => {
        area.destroy?.();
        node.remove();
    });
    return {
        send,
        node,
        area,
        setTarget: (next: ActiveTimeTarget | null) => (current = next)
    };
}

const click = (node: HTMLElement) => node.dispatchEvent(new Event('pointerdown'));

beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-15T12:00:00Z'));
});

afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup());
    vi.restoreAllMocks();
    vi.useRealTimers();
});

it('sends a heartbeat for canvas activity on the user’s turn', () => {
    const { send, node } = track({ params, file: yourTurn });
    node.dispatchEvent(new Event('wheel'));
    expect(send).toHaveBeenCalledWith(params, Date.parse('2026-12-15T12:00:00Z'));
});

it.each(['pointerdown', 'wheel'])('counts %s as activity', (type) => {
    const { send, node } = track({ params, file: yourTurn });
    node.dispatchEvent(new MouseEvent(type));
    expect(send).toHaveBeenCalledOnce();
});

it('does not count a plain mouse move', () => {
    const { send, node } = track({ params, file: yourTurn });
    node.dispatchEvent(new MouseEvent('pointermove'));
    vi.advanceTimersByTime(HEARTBEAT_INTERVAL_MS * 2);
    node.dispatchEvent(new MouseEvent('pointermove'));
    expect(send).not.toHaveBeenCalled();
});

it('counts a drag as activity', () => {
    const { send, node } = track({ params, file: yourTurn });
    node.dispatchEvent(new MouseEvent('pointermove', { buttons: 1 }));
    expect(send).toHaveBeenCalledOnce();
});

it('counts playback as activity while it plays', () => {
    const { send, area } = track({ params, file: yourTurn });
    area.update?.({ view: 'sample-details.image', playing: true });
    expect(send).toHaveBeenCalledOnce();
    area.update?.({ view: 'sample-details.image', playing: false });
    vi.advanceTimersByTime(HEARTBEAT_INTERVAL_MS * 2);
    expect(send).toHaveBeenCalledOnce();
});

it('counts a key press over the canvas as activity', () => {
    const { send, node } = track({ params, file: yourTurn });
    node.dispatchEvent(new Event('pointerenter'));
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'a' }));
    expect(send).toHaveBeenCalledOnce();
});

it('counts a saved annotation edit as activity', async () => {
    const client = new QueryClient();
    cleanups.push(reportUiEdits(client));
    const { send } = track({ params, file: yourTurn });
    await client
        .getMutationCache()
        .build(client, { mutationFn: async () => 'ok' })
        .execute(undefined);
    expect(send).toHaveBeenCalledOnce();
});

it('sends at most one heartbeat per interval, also across files', () => {
    const { send, node, setTarget } = track({ params, file: yourTurn });
    click(node);
    vi.advanceTimersByTime(HEARTBEAT_INTERVAL_MS - 1);
    setTarget({ params: { ...params, sampleId: 's2' }, file: { ...yourTurn, sample_id: 's2' } });
    click(node);
    expect(send).toHaveBeenCalledOnce();
    vi.advanceTimersByTime(1);
    click(node);
    expect(send).toHaveBeenCalledTimes(2);
    expect(send).toHaveBeenLastCalledWith({ ...params, sampleId: 's2' }, expect.any(Number));
});

it.each([
    ['outside a batch', null],
    ['while the file loads', { params, file: undefined }],
    ['when it is not the user’s turn', { params, file: { ...yourTurn, your_turn: false } }],
    ['when the user may not edit', { params, file: { ...yourTurn, can_edit: false } }]
])('sends nothing %s', (_case, target) => {
    const { send, node } = track(target);
    click(node);
    expect(send).not.toHaveBeenCalled();
});

it('does not count blocked activity against the interval', () => {
    const { send, node, setTarget } = track({ params, file: { ...yourTurn, your_turn: false } });
    click(node);
    setTarget({ params, file: yourTurn });
    click(node);
    expect(send).toHaveBeenCalledOnce();
});

it('keeps working when a heartbeat fails', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const { send, node } = track({ params, file: yourTurn });
    send.mockRejectedValueOnce(new Error('offline'));
    click(node);
    await vi.runAllTimersAsync();
    expect(warn).toHaveBeenCalled();
    vi.advanceTimersByTime(HEARTBEAT_INTERVAL_MS);
    click(node);
    expect(send).toHaveBeenCalledTimes(2);
});

describe('while the tab is hidden', () => {
    beforeEach(() => vi.spyOn(document, 'hidden', 'get').mockReturnValue(true));

    it('sends nothing for activity', () => {
        const { send, node } = track({ params, file: yourTurn });
        click(node);
        node.dispatchEvent(new Event('wheel'));
        expect(send).not.toHaveBeenCalled();
    });

    it('sends nothing even while playback keeps going', () => {
        const { send, area } = track({ params, file: yourTurn });
        area.update?.({ view: 'sample-details.image', playing: true });
        vi.advanceTimersByTime(HEARTBEAT_INTERVAL_MS * 2);
        expect(send).not.toHaveBeenCalled();
    });

    it('counts again once the tab is visible', () => {
        const { send, node } = track({ params, file: yourTurn });
        click(node);
        vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
        click(node);
        expect(send).toHaveBeenCalledOnce();
    });
});

it('stops listening when torn down', () => {
    const { send, node } = track({ params, file: yourTurn });
    cleanups.shift()?.();
    click(node);
    expect(send).not.toHaveBeenCalled();
});

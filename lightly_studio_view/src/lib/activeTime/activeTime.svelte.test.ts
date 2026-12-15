import { flushSync } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/svelte-query';
import { reportUiEdits, uiActivityArea } from '$lib/utils';
import type { WorkflowFile } from '$lib/hooks';
import {
    HEARTBEAT_INTERVAL_MS,
    IDLE_CUTOFF_MS,
    resumeActiveTime,
    trackActiveTime,
    type ActiveTime,
    type ActiveTimeTarget
} from './activeTime.svelte';

const params = { projectId: 'p', batchId: 'b', sampleId: 's1' };
const yourTurn = {
    sample_id: 's1',
    can_edit: true,
    your_turn: true,
    your_role: 'labeler',
    your_active_seconds: 0
} as WorkflowFile;
const cleanups: (() => void)[] = [];

function track(target: ActiveTimeTarget | null) {
    let current = $state(target);
    const send = vi.fn(async () => {});
    let activeTime: ActiveTime | undefined;
    cleanups.push($effect.root(() => void (activeTime = trackActiveTime(() => current, send))));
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
        time: () => activeTime!,
        setTarget: (next: ActiveTimeTarget | null) => (current = next)
    };
}

const click = (node: HTMLElement) => {
    node.dispatchEvent(new Event('pointerdown'));
    flushSync();
};

beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-15T12:00:00Z'));
});

afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup());
    resumeActiveTime();
    vi.restoreAllMocks();
    vi.useRealTimers();
});

it('sends a heartbeat for canvas activity on the user’s turn', () => {
    const { send, node } = track({ params, file: yourTurn });
    node.dispatchEvent(new Event('wheel'));
    expect(send).toHaveBeenCalledWith(params, Date.parse('2026-12-15T12:00:00Z'), true);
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
    expect(send).toHaveBeenLastCalledWith({ ...params, sampleId: 's2' }, expect.any(Number), false);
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
    await vi.advanceTimersByTimeAsync(0);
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

describe('the user’s time on the file', () => {
    const tick = (seconds: number) => {
        vi.advanceTimersByTime(seconds * 1_000);
        flushSync();
    };

    it('starts from the saved time and adds the time between heartbeats, like the service', () => {
        const { node, send, time } = track({
            params,
            file: { ...yourTurn, your_active_seconds: 90 }
        });
        expect(time().seconds).toBe(90);
        click(node);
        tick(5);
        click(node);
        expect(time().counting).toBe(true);
        tick(5);
        expect(time().seconds).toBe(100);
        tick(5);
        expect(send).toHaveBeenCalledTimes(2);
        expect(time().seconds).toBe(105);
        expect(time().counting).toBe(false);
        tick(30);
        expect(time().seconds).toBe(105);
    });

    it('starts at 0:00 on a file the user never worked on', () => {
        const { node, time } = track({ params, file: yourTurn });
        click(node);
        expect(time().seconds).toBe(0);
    });

    it('credits nothing for a gap past the idle cutoff', () => {
        const { node, time } = track({ params, file: yourTurn });
        click(node);
        tick(IDLE_CUTOFF_MS / 1_000 + 1);
        click(node);
        expect(time().seconds).toBe(0);
    });

    it('credits a gap up to the cutoff, as the service does', () => {
        const { node, time } = track({ params, file: yourTurn });
        click(node);
        tick(40);
        click(node);
        expect(time().seconds).toBe(40);
    });

    it('sends no trailing heartbeat and stops counting once the tab is hidden', () => {
        const { node, send, time } = track({ params, file: yourTurn });
        click(node);
        tick(2);
        click(node);
        vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
        tick(20);
        expect(send).toHaveBeenCalledOnce();
        expect(time().counting).toBe(false);
        expect(time().seconds).toBe(0);
    });

    it('shows the next file’s own saved time after a switch, and credits the switch to it', () => {
        const { node, time, setTarget } = track({ params, file: yourTurn });
        click(node);
        setTarget({
            params: { ...params, sampleId: 's2' },
            file: { ...yourTurn, sample_id: 's2', your_active_seconds: 30 }
        });
        flushSync();
        expect(time().seconds).toBe(30);
        tick(20);
        click(node);
        expect(time().seconds).toBe(50);
    });

    it('goes back to the saved time once the file is read again', () => {
        const { node, time, setTarget } = track({ params, file: yourTurn });
        click(node);
        tick(20);
        click(node);
        expect(time().seconds).toBe(20);
        setTarget({ params, file: { ...yourTurn, your_active_seconds: 20 } });
        flushSync();
        expect(time().seconds).toBe(20);
    });

    it.each([
        ['it is not the user’s turn', { your_turn: false }],
        ['the user is a manager, admin or viewer of the file', { your_role: null }],
        ['the user cannot edit the file', { can_edit: false }]
    ])('shows no time when %s', (_, change) => {
        const { time } = track({ params, file: { ...yourTurn, ...change } as WorkflowFile });
        expect(time().seconds).toBeUndefined();
    });
});

describe('pause and resume', () => {
    const tick = (seconds: number) => {
        vi.advanceTimersByTime(seconds * 1_000);
        flushSync();
    };

    it('stops counting at once, saving the seconds counted so far', () => {
        const { node, send, time } = track({ params, file: yourTurn });
        click(node);
        tick(5);
        click(node);
        tick(3);
        time().pause();
        flushSync();
        expect(time().paused).toBe(true);
        expect(time().counting).toBe(false);
        expect(time().seconds).toBe(8);
        expect(send).toHaveBeenLastCalledWith(params, Date.now(), false);
        tick(30);
        expect(time().seconds).toBe(8);
        expect(send).toHaveBeenCalledTimes(2);
    });

    it('sends nothing and stays paused while the user keeps working', () => {
        const { node, send, time } = track({ params, file: yourTurn });
        time().pause();
        click(node);
        node.dispatchEvent(new KeyboardEvent('keydown'));
        tick(HEARTBEAT_INTERVAL_MS / 1_000 + 1);
        click(node);
        expect(send).not.toHaveBeenCalled();
        expect(time().paused).toBe(true);
        expect(time().seconds).toBe(0);
    });

    it('counts again after Resume, starting a new span that credits nothing for the pause', () => {
        const { node, send, time } = track({ params, file: yourTurn });
        click(node);
        tick(5);
        click(node);
        tick(5);
        time().pause();
        tick(20);
        time().resume();
        flushSync();
        expect(time().paused).toBe(false);
        click(node);
        expect(send).toHaveBeenLastCalledWith(params, Date.now(), true);
        expect(time().seconds).toBe(10);
        tick(15);
        click(node);
        expect(time().seconds).toBe(25);
    });

    it('stays paused on the next file and on a new page', () => {
        const first = track({ params, file: yourTurn });
        first.time().pause();
        first.setTarget({
            params: { ...params, sampleId: 's2' },
            file: { ...yourTurn, sample_id: 's2' }
        });
        flushSync();
        expect(first.time().paused).toBe(true);
        const next = track({ params, file: yourTurn });
        expect(next.time().paused).toBe(true);
        click(next.node);
        expect(next.send).not.toHaveBeenCalled();
    });
});

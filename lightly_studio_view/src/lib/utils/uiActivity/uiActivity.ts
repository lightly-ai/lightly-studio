import type { QueryClient } from '@tanstack/svelte-query';
import type { ActionReturn } from 'svelte/action';

// Activity in the views that take part. 'edit' is any change saved while a view is on screen,
// except a mutation with NOT_AN_EDIT as its meta, such as a state change of the sample;
// 'tab-hidden' and 'tab-visible' come once per view on screen. Subscribers filter what they need.
export type UiActivityKind =
    | 'click'
    | 'key'
    | 'wheel'
    | 'drag'
    | 'pointer-move'
    | 'edit'
    | 'playback'
    | 'tab-hidden'
    | 'tab-visible';

export type UiViewName = 'sample-details.image' | 'sample-details.mcap';

export interface UiActivityEvent {
    kind: UiActivityKind;
    at: number;
    view: UiViewName;
}

export interface UiActivityFilter {
    kinds?: readonly UiActivityKind[];
    views?: readonly UiViewName[];
}

export interface UiActivityAreaOptions {
    // An area without a view takes no part.
    view?: UiViewName;
    playing?: boolean;
}

export const PLAYBACK_REPORT_INTERVAL_MS = 5_000;
export const NOT_AN_EDIT = { uiEdit: false } as const;

interface Subscription {
    listener: (event: UiActivityEvent) => void;
    filter: UiActivityFilter;
}

const subscriptions = new Set<Subscription>();
const viewOfArea = new Map<HTMLElement, () => UiViewName | undefined>();

export function subscribeUiActivity(
    listener: (event: UiActivityEvent) => void,
    filter: UiActivityFilter = {}
): () => void {
    const subscription = { listener, filter };
    subscriptions.add(subscription);
    return () => subscriptions.delete(subscription);
}

function emit(kind: UiActivityKind, view: UiViewName | undefined) {
    if (view === undefined || subscriptions.size === 0) return;
    const event = { kind, at: Date.now(), view };
    for (const { listener, filter } of [...subscriptions]) {
        if (filter.kinds && !filter.kinds.includes(kind)) continue;
        if (filter.views && !filter.views.includes(view)) continue;
        listener(event);
    }
}

export function uiActivityArea(
    node: HTMLElement,
    options: UiActivityAreaOptions
): ActionReturn<UiActivityAreaOptions> {
    let current = options;
    let hovering = false;
    let playbackTimer: ReturnType<typeof setInterval> | undefined;

    const report = (kind: UiActivityKind) => emit(kind, current.view);
    const onPointerDown = () => report('click');
    const onWheel = () => report('wheel');
    const onPointerMove = (event: MouseEvent) =>
        report(event.buttons !== 0 ? 'drag' : 'pointer-move');
    const onEnter = () => (hovering = true);
    const onLeave = () => (hovering = false);
    const onKey = (event: KeyboardEvent) => {
        if (hovering || (event.target instanceof Node && node.contains(event.target))) {
            report('key');
        }
    };
    const onVisibility = () => report(document.hidden ? 'tab-hidden' : 'tab-visible');
    const syncPlayback = () => {
        if (current.playing && playbackTimer === undefined) {
            report('playback');
            playbackTimer = setInterval(() => report('playback'), PLAYBACK_REPORT_INTERVAL_MS);
        } else if (!current.playing && playbackTimer !== undefined) {
            clearInterval(playbackTimer);
            playbackTimer = undefined;
        }
    };

    node.addEventListener('pointerenter', onEnter);
    node.addEventListener('pointerleave', onLeave);
    node.addEventListener('pointerdown', onPointerDown, { passive: true });
    node.addEventListener('wheel', onWheel, { passive: true });
    node.addEventListener('pointermove', onPointerMove, { passive: true });
    window.addEventListener('keydown', onKey);
    document.addEventListener('visibilitychange', onVisibility);
    viewOfArea.set(node, () => current.view);
    syncPlayback();

    return {
        update(next) {
            current = next;
            syncPlayback();
        },
        destroy() {
            current = { ...current, playing: false };
            syncPlayback();
            viewOfArea.delete(node);
            node.removeEventListener('pointerenter', onEnter);
            node.removeEventListener('pointerleave', onLeave);
            node.removeEventListener('pointerdown', onPointerDown);
            node.removeEventListener('wheel', onWheel);
            node.removeEventListener('pointermove', onPointerMove);
            window.removeEventListener('keydown', onKey);
            document.removeEventListener('visibilitychange', onVisibility);
        }
    };
}

export function reportUiEdits(queryClient: QueryClient): () => void {
    return queryClient.getMutationCache().subscribe((event) => {
        if (event.type !== 'updated' || event.action.type !== 'success') return;
        if (event.mutation.meta?.uiEdit === false) return;
        for (const getView of viewOfArea.values()) emit('edit', getView());
    });
}

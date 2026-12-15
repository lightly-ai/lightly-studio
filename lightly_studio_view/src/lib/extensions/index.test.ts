import { describe, expect, it } from 'vitest';
import { uiActivityArea } from '$lib/utils/uiActivity/uiActivity';
import { subscribeUiActivity, type UiActivityEvent } from '$lib/extensions';

describe('UI activity through the extensions', () => {
    it('gives another build the activity of the views that take part', () => {
        const node = document.createElement('div');
        const area = uiActivityArea(node, { view: 'sample-details.image' });
        const events: UiActivityEvent[] = [];
        const unsubscribe = subscribeUiActivity((event) => events.push(event));

        node.dispatchEvent(new Event('pointerdown'));
        unsubscribe();
        node.dispatchEvent(new Event('pointerdown'));
        area.destroy?.();

        expect(events.map(({ kind, view }) => ({ kind, view }))).toEqual([
            { kind: 'click', view: 'sample-details.image' }
        ]);
    });
});

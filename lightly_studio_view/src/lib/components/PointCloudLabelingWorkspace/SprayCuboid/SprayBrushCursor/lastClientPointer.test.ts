import { describe, expect, it } from 'vitest';
import { getLastClientPointer } from './lastClientPointer';

describe('getLastClientPointer', () => {
    it('tracks a pointer move that a canvas handler stops from propagating', () => {
        const canvas = document.createElement('canvas');
        canvas.addEventListener('pointermove', (event) => event.stopImmediatePropagation(), {
            capture: true
        });
        document.body.append(canvas);

        canvas.dispatchEvent(
            new MouseEvent('pointermove', { bubbles: true, clientX: 12, clientY: 34 })
        );

        expect(getLastClientPointer()).toEqual({ x: 12, y: 34 });
    });
});

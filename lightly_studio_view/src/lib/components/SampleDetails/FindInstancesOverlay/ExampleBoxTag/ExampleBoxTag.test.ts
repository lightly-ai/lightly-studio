import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import ExampleBoxTag from './ExampleBoxTag.svelte';

describe('ExampleBoxTag', () => {
    it('shows the number above the top-left corner of the box', () => {
        render(ExampleBoxTag, {
            props: {
                box: { x: 0.5, y: 0.5, width: 0.25, height: 0.25 },
                image: { width: 200, height: 100 },
                number: 2,
                scale: 2
            }
        });

        const tag = screen.getByTestId('example-box-tag');
        expect(tag).toHaveTextContent('2');
        // 18 screen pixels at scale 2 are 9 image pixels above y = 50
        expect(tag).toHaveAttribute('transform', 'translate(100 41) scale(0.5)');
    });

    it('keeps the tag inside the right edge of the image', () => {
        render(ExampleBoxTag, {
            props: {
                box: { x: 0.98, y: 0.5, width: 0.01, height: 0.25 },
                image: { width: 200, height: 100 },
                number: 1,
                scale: 2
            }
        });

        // The 9 image pixels of the tag end at x = 200, not at 196 + 9
        expect(screen.getByTestId('example-box-tag')).toHaveAttribute(
            'transform',
            'translate(191 41) scale(0.5)'
        );
    });
});

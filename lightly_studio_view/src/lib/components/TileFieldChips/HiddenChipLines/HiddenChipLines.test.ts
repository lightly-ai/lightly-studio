import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/svelte';
import '@testing-library/jest-dom';
import HiddenChipLines from './HiddenChipLines.svelte';

describe('HiddenChipLines', () => {
    it('gives one line per kind and name, in chip order', () => {
        const { container } = render(HiddenChipLines, {
            props: {
                chips: [
                    { kind: 'tag', group: 'Tags', text: 'indoor' },
                    { kind: 'class', group: 'Classes', text: 'cat' },
                    { kind: 'tag', group: 'Tags', text: 'outdoor' },
                    { kind: 'metadata', group: 'Tags', text: 'legacy' }
                ]
            }
        });

        const lines = [...container.querySelectorAll('dt')].map(
            (term) => `${term.textContent}: ${term.nextElementSibling?.textContent}`
        );
        expect(lines).toEqual(['Tags: indoor, outdoor', 'Classes: cat', 'Tags: legacy']);
    });
});

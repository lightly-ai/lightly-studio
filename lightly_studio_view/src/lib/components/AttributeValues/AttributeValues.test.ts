import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import AttributeValues from './AttributeValues.svelte';

describe('AttributeValues', () => {
    it('shows a title and one line per value, and marks only the inherited value', () => {
        render(AttributeValues, {
            values: [
                {
                    attribute: { attribute_id: 'parked-id', name: 'parked' },
                    option: { attribute_option_id: 'yes-id', name: 'yes' },
                    source: 'set'
                },
                {
                    attribute: { attribute_id: 'visibility-id', name: 'visibility' },
                    option: { attribute_option_id: 'fair-id', name: 'fair' },
                    source: 'inherited'
                }
            ]
        });

        expect(screen.getByText('Attributes:')).toBeInTheDocument();
        const lines = screen.getAllByTestId('attribute-value');
        expect(lines).toHaveLength(2);
        expect(lines[0]).toHaveTextContent(/^parked: yes$/);
        expect(lines[1]).toHaveTextContent(/^visibility: fair from an earlier frame$/);
    });

    it('shows the full line on hover', () => {
        render(AttributeValues, {
            values: [
                {
                    attribute: { attribute_id: 'visibility-id', name: 'visibility' },
                    option: { attribute_option_id: 'poor-id', name: 'poor' },
                    source: 'inherited'
                }
            ]
        });

        expect(screen.getByTitle('visibility: poor from an earlier frame')).toBeInTheDocument();
    });

    it.each([
        ['null values', { values: null }],
        ['missing values', {}],
        ['empty values', { values: [] }]
    ])('shows no title and no line for %s', (_, props) => {
        render(AttributeValues, props);

        expect(screen.queryByText('Attributes:')).not.toBeInTheDocument();
        expect(screen.queryByTestId('attribute-value')).not.toBeInTheDocument();
    });
});

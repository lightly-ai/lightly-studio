import { render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import ParameterCheckbox from './ParameterCheckbox.svelte';

describe('ParameterCheckbox', () => {
    it('asks for a value when a required field is missing one', () => {
        render(ParameterCheckbox, {
            props: {
                name: 'overwrite',
                value: null,
                required: true,
                isMissing: true,
                onUpdate: vi.fn()
            }
        });

        expect(screen.getByRole('checkbox', { name: /overwrite/ })).toBeInvalid();
        expect(screen.getByText('This field is required.')).toBeInTheDocument();
    });
});

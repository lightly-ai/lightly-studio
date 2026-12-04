import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import { createRawSnippet } from 'svelte';
import '@testing-library/jest-dom';
import SampleDetailsPageContainer from './SampleDetailsPageContainer.svelte';

describe('SampleDetailsPageContainer', () => {
    it('renders the children inside the container with the given attributes', () => {
        render(SampleDetailsPageContainer, {
            props: {
                'data-testid': 'sample-details',
                'data-onboarding-detail': true,
                children: createRawSnippet(() => ({ render: () => '<p>Sample content</p>' }))
            }
        });

        const container = screen.getByTestId('sample-details');
        expect(container).toHaveAttribute('data-onboarding-detail');
        expect(container).toContainElement(screen.getByText('Sample content'));
    });
});

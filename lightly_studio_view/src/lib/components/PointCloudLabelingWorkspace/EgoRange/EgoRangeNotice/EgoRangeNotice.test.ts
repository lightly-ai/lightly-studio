import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import EgoRangeNotice from './EgoRangeNotice.svelte';

describe('EgoRangeNotice', () => {
    it('shows the reason', () => {
        render(EgoRangeNotice, { props: { reason: 'No transform from CABIN to map.' } });

        expect(screen.getByTestId('ego-range-notice')).toHaveTextContent(
            /^No transform from CABIN to map\.$/
        );
    });
});

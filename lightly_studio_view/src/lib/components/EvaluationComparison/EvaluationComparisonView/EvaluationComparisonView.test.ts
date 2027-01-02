import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import { makeComparedRun } from '../EvaluationComparison.testHelpers';
import EvaluationComparisonView from './EvaluationComparisonView.svelte';

describe('EvaluationComparisonView', () => {
    it('ranks the runs by mAP', () => {
        render(EvaluationComparisonView, {
            props: {
                taskType: 'object_detection',
                runs: [
                    makeComparedRun('low', { mean_average_precision: 0.2 }),
                    makeComparedRun('high', { mean_average_precision: 0.9 })
                ]
            }
        });

        const [, firstRow, secondRow] = screen.getAllByRole('row');
        expect(firstRow).toHaveTextContent('high');
        expect(secondRow).toHaveTextContent('low');
    });
});

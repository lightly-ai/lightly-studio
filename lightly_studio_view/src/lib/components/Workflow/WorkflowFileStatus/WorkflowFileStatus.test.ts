import { render, screen } from '@testing-library/svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { SlotRegistry } from '$lib/extensions';
import { registry } from '$lib/extensions/registry';
import WorkflowFileStatus from './WorkflowFileStatus.svelte';
import FakeFileStatusItem from './FakeFileStatusItem.test.svelte';
import { workflowFile } from '../workflowFile.fixture';

vi.mock('$lib/extensions/registry', () => ({ registry: {} as SlotRegistry }));

describe('WorkflowFileStatus', () => {
    afterEach(() => {
        delete registry['sample.details.batch-file-status'];
    });

    it('shows the state badge, an unsubmitted round and the user’s turn', () => {
        render(WorkflowFileStatus, { props: { file: workflowFile } });

        expect(screen.getByTestId('workflow-state-badge')).toHaveTextContent('In progress');
        expect(screen.getByTestId('workflow-round')).toHaveTextContent('---');
        expect(screen.getByTestId('workflow-turn')).toHaveTextContent('Your turn');
        expect(screen.getByTestId('workflow-turn')).toHaveStyle({ color: '#3bd99f' });
    });

    it('shows the round and who the file is waiting for', () => {
        render(WorkflowFileStatus, {
            props: {
                file: {
                    ...workflowFile,
                    state: 'rework',
                    round: 2,
                    your_turn: false
                }
            }
        });

        expect(screen.getByTestId('workflow-state-badge')).toHaveTextContent('Rework');
        expect(screen.getByTestId('workflow-round')).toHaveTextContent('Round 2');
        expect(screen.getByTestId('workflow-turn')).toHaveTextContent(
            'Waiting for pedro@example.com'
        );
        expect(screen.getByTestId('workflow-turn')).toHaveStyle({ color: '#9f9fa6' });
    });

    it('shows nothing after the turn when no other build adds to it', () => {
        render(WorkflowFileStatus, { props: { file: workflowFile } });

        expect(screen.getByTestId('workflow-turn').nextElementSibling).toBeNull();
    });

    it('shows the components another build adds right after the turn, for this file', () => {
        registry['sample.details.batch-file-status'] = [FakeFileStatusItem];
        render(WorkflowFileStatus, { props: { file: workflowFile } });

        const added = screen.getByTestId('workflow-turn').nextElementSibling;
        expect(added).toBe(screen.getByTestId('fake-file-status-item'));
        expect(added).toHaveTextContent('sample-3');
    });
});

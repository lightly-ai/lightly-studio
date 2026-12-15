import { describe, expect, it } from 'vitest';
import {
    assignActionLanes,
    assignContinuousActionLanes,
    getActionColors,
    type TimelineAction
} from './timelineActions';

function makeAction(overrides: Partial<TimelineAction>): TimelineAction {
    return {
        id: 'a',
        label: 'walk',
        start: 0,
        end: 1,
        color: 'rgba(0,0,0,1)',
        contrastColor: 'rgba(255,255,255,1)',
        ...overrides
    };
}

const laneOf = (actions: { id: string; lane: number }[], id: string) =>
    actions.find((action) => action.id === id)?.lane;

describe('assignActionLanes', () => {
    it('stacks overlapping ranges onto separate lanes', () => {
        const { actions, laneCount } = assignActionLanes([
            makeAction({ id: 'a', start: 0, end: 5 }),
            makeAction({ id: 'b', start: 3, end: 8 })
        ]);

        expect(laneCount).toBe(2);
        expect(laneOf(actions, 'a')).toBe(0);
        expect(laneOf(actions, 'b')).toBe(1);
    });

    it('puts touching ranges on separate lanes, because both ends are inclusive', () => {
        const { laneCount } = assignActionLanes([
            makeAction({ id: 'a', start: 0, end: 4 }),
            makeAction({ id: 'b', start: 4, end: 6 })
        ]);

        expect(laneCount).toBe(2);
    });

    it('reuses a lane for a range that starts after the previous one ends', () => {
        const { actions, laneCount } = assignActionLanes([
            makeAction({ id: 'late', start: 5, end: 6 }),
            makeAction({ id: 'early', start: 0, end: 4 })
        ]);

        expect(laneCount).toBe(1);
        expect(actions.map((action) => action.id)).toEqual(['early', 'late']);
    });

    it('keeps the extra fields of the actions', () => {
        const { actions } = assignActionLanes([{ ...makeAction({}), source: 'actions' }]);

        expect(actions[0].source).toBe('actions');
    });
});

describe('assignContinuousActionLanes', () => {
    it('puts touching ranges on one lane', () => {
        const { laneCount } = assignContinuousActionLanes([
            makeAction({ id: 'a', start: 0, end: 2 }),
            makeAction({ id: 'b', start: 2, end: 4 })
        ]);

        expect(laneCount).toBe(1);
    });
});

describe('getActionColors', () => {
    it('gives the same colors for the same label', () => {
        expect(getActionColors('walk')).toEqual(getActionColors('walk'));
        expect(getActionColors('walk').contrastColor).toBeTruthy();
    });
});

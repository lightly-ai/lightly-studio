import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import { useReversibleActions, type ReversibleAction } from './useReversibleActions';

describe('useReversibleActions', () => {
    let storage: ReturnType<typeof useReversibleActions>;

    beforeEach(() => {
        storage = useReversibleActions();
        storage.clearReversibleActions();
    });

    it('should initially have no reversible actions', () => {
        expect(get(storage.reversibleActions)).toEqual([]);
        expect(storage.hasReversibleActions()).toBe(false);
    });

    it('should add a reversible action', () => {
        const mockExecute = vi.fn();
        const action = {
            id: 'test-action-1',
            description: 'Test action',
            execute: mockExecute,
            timestamp: new Date(),
            groupId: 'test-group'
        };

        storage.addReversibleAction(action);

        const actions = get(storage.reversibleActions);
        expect(actions).toHaveLength(1);
        expect(actions[0]).toEqual(action);
        expect(storage.hasReversibleActions()).toBe(true);
    });

    it('should add multiple reversible actions in reverse chronological order', () => {
        const mockExecute1 = vi.fn();
        const mockExecute2 = vi.fn();
        const action1 = {
            id: 'test-action-1',
            description: 'First action',
            execute: mockExecute1,
            timestamp: new Date('2023-01-01'),
            groupId: 'test-group'
        };
        const action2 = {
            id: 'test-action-2',
            description: 'Second action',
            execute: mockExecute2,
            timestamp: new Date('2023-01-02'),
            groupId: 'test-group'
        };

        storage.addReversibleAction(action1);
        storage.addReversibleAction(action2);

        const actions = get(storage.reversibleActions);
        expect(actions).toHaveLength(2);
        // Most recent action should be first
        expect(actions[0]).toEqual(action2);
        expect(actions[1]).toEqual(action1);
    });

    it('should limit actions to 50 items', () => {
        const mockExecute = vi.fn();

        // Add 55 actions
        for (let i = 0; i < 55; i++) {
            storage.addReversibleAction({
                id: `test-action-${i}`,
                description: `Test action ${i}`,
                execute: mockExecute,
                timestamp: new Date(),
                groupId: 'test-group'
            });
        }

        const actions = get(storage.reversibleActions);
        expect(actions).toHaveLength(50);
        // Should contain the most recent 50 actions (ids 5-54)
        expect(actions[0].id).toBe('test-action-54');
        expect(actions[49].id).toBe('test-action-5');
    });

    it('should clear all reversible actions', () => {
        const mockExecute = vi.fn();
        const action1 = {
            id: 'test-action-1',
            description: 'First action',
            execute: mockExecute,
            timestamp: new Date(),
            groupId: 'test-group'
        };
        const action2 = {
            id: 'test-action-2',
            description: 'Second action',
            execute: mockExecute,
            timestamp: new Date(),
            groupId: 'test-group'
        };

        storage.addReversibleAction(action1);
        storage.addReversibleAction(action2);

        expect(get(storage.reversibleActions)).toHaveLength(2);
        expect(storage.hasReversibleActions()).toBe(true);

        storage.clearReversibleActions();

        expect(get(storage.reversibleActions)).toHaveLength(0);
        expect(storage.hasReversibleActions()).toBe(false);
    });

    it('should trigger subscribers when actions are added or removed', () => {
        const subscriber = vi.fn();
        storage.reversibleActions.subscribe(subscriber);

        // Reset mock call count (initial subscription call)
        subscriber.mockClear();

        const mockExecute = vi.fn();
        const action = {
            id: 'test-action',
            description: 'Test action',
            execute: mockExecute,
            timestamp: new Date(),
            groupId: 'test-group'
        };

        // Adding an action should trigger subscriber
        storage.addReversibleAction(action);
        expect(subscriber).toHaveBeenCalled();

        // Reset mock call count
        subscriber.mockClear();

        // Clearing actions should trigger subscriber
        storage.clearReversibleActions();
        expect(subscriber).toHaveBeenCalled();
    });

    it('should clear reversible actions by group ID', () => {
        const mockExecute = vi.fn();
        const action1 = {
            id: 'test-action-1',
            description: 'First action',
            execute: mockExecute,
            timestamp: new Date(),
            groupId: 'group-1'
        };
        const action2 = {
            id: 'test-action-2',
            description: 'Second action',
            execute: mockExecute,
            timestamp: new Date(),
            groupId: 'group-2'
        };
        const action3 = {
            id: 'test-action-3',
            description: 'Third action',
            execute: mockExecute,
            timestamp: new Date(),
            groupId: 'group-1'
        };

        storage.addReversibleAction(action1);
        storage.addReversibleAction(action2);
        storage.addReversibleAction(action3);

        expect(get(storage.reversibleActions)).toHaveLength(3);

        // Clear actions with group-1
        storage.clearReversibleActionsByGroupId('group-1');

        const remainingActions = get(storage.reversibleActions);
        expect(remainingActions).toHaveLength(1);
        expect(remainingActions[0].id).toBe('test-action-2');
        expect(remainingActions[0].groupId).toBe('group-2');
    });

    it('should do nothing when clearing non-existent group ID', () => {
        const mockExecute = vi.fn();
        const action = {
            id: 'test-action',
            description: 'Test action',
            execute: mockExecute,
            timestamp: new Date(),
            groupId: 'existing-group'
        };

        storage.addReversibleAction(action);

        expect(get(storage.reversibleActions)).toHaveLength(1);

        // Clear actions with non-existent group
        storage.clearReversibleActionsByGroupId('non-existent-group');

        expect(get(storage.reversibleActions)).toHaveLength(1);
        expect(get(storage.reversibleActions)[0].id).toBe('test-action');
    });

    describe('undo and redo', () => {
        const createAction = (id: string) => ({
            id,
            description: `Action ${id}`,
            execute: vi.fn(),
            redo: vi.fn(),
            timestamp: new Date(),
            groupId: 'test-group'
        });
        const createUndoOnlyAction = (id: string): ReversibleAction => ({
            id,
            description: `Action ${id}`,
            execute: vi.fn(),
            timestamp: new Date(),
            groupId: 'test-group'
        });

        it('undo moves a redoable action to the redo stack', async () => {
            const actionA = createAction('A');
            storage.addReversibleAction(actionA);

            await storage.undo();

            expect(actionA.execute).toHaveBeenCalledOnce();
            expect(get(storage.reversibleActions)).toEqual([]);
            expect(get(storage.redoableActions)).toEqual([actionA]);
        });

        it('undo of an undo-only action clears the redo stack', async () => {
            const actionA = createUndoOnlyAction('A');
            const actionB = createAction('B');
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);

            await storage.undo();
            await storage.undo();

            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('undo does nothing when there is no action', async () => {
            await storage.undo();

            expect(get(storage.reversibleActions)).toEqual([]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('redo moves the action back to the undo stack', async () => {
            const actionA = createAction('A');
            storage.addReversibleAction(actionA);
            await storage.undo();

            await storage.redo();

            expect(actionA.redo).toHaveBeenCalledOnce();
            expect(get(storage.reversibleActions)).toEqual([actionA]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('redo does nothing when there is no action', async () => {
            await storage.redo();

            expect(get(storage.reversibleActions)).toEqual([]);
        });

        it('adding an action keeps the redo stack; invalidateRedo clears it', async () => {
            const actionA = createAction('A');
            storage.addReversibleAction(actionA);
            await storage.undo();

            // The edit request of the new action may still fail, so only its success clears redo.
            storage.addReversibleAction(createAction('B'));
            expect(get(storage.redoableActions)).toEqual([actionA]);

            storage.invalidateRedo();
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('redo does not clear the remaining redo stack', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();
            await storage.undo();

            await storage.redo();

            expect(get(storage.redoableActions)).toEqual([actionB]);
        });

        it('a failed undo keeps the stacks unchanged', async () => {
            const actionA = createAction('A');
            actionA.execute.mockRejectedValue(new Error('failed'));
            storage.addReversibleAction(actionA);

            await expect(storage.undo()).rejects.toThrow('failed');

            expect(get(storage.reversibleActions)).toEqual([actionA]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('a failed redo keeps the stacks unchanged', async () => {
            const actionA = createAction('A');
            actionA.redo.mockRejectedValue(new Error('failed'));
            storage.addReversibleAction(actionA);
            await storage.undo();

            await expect(storage.redo()).rejects.toThrow('failed');

            expect(get(storage.reversibleActions)).toEqual([]);
            expect(get(storage.redoableActions)).toEqual([actionA]);
        });

        it('an invalidation while an undo runs clears the redo stack also when the undo fails', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            actionA.execute.mockImplementation(() => {
                storage.invalidateRedo();
                return Promise.reject(new Error('failed'));
            });
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();

            await expect(storage.undo()).rejects.toThrow('failed');

            expect(get(storage.reversibleActions)).toEqual([actionA]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('an edit added during a failed undo leaves nothing to redo', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            const edit = createAction('edit');
            actionA.execute.mockImplementation(() => {
                storage.addReversibleAction(edit);
                return Promise.reject(new Error('failed'));
            });
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();

            await expect(storage.undo()).rejects.toThrow('failed');

            expect(get(storage.reversibleActions)).toEqual([edit, actionA]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('an invalidation while a redo runs clears the redo stack also when the redo fails', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            actionA.redo.mockImplementation(() => {
                storage.invalidateRedo();
                return Promise.reject(new Error('failed'));
            });
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();
            await storage.undo();

            await expect(storage.redo()).rejects.toThrow('failed');

            expect(get(storage.reversibleActions)).toEqual([]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('invalidateRedo clears the redo stack', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();

            storage.invalidateRedo();

            expect(get(storage.redoableActions)).toEqual([]);
            expect(get(storage.reversibleActions)).toEqual([actionA]);
        });

        it('an invalidation while an undo runs clears the redo stack', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            actionA.execute.mockImplementation(() => storage.invalidateRedo());
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();

            await storage.undo();

            expect(get(storage.reversibleActions)).toEqual([]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('an invalidation while a redo runs clears the redo stack', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            const actionC = createAction('C');
            actionA.redo.mockImplementation(() => storage.invalidateRedo());
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            storage.addReversibleAction(actionC);
            await storage.undo();
            await storage.undo();
            await storage.undo();

            await storage.redo();

            expect(get(storage.reversibleActions)).toEqual([actionA]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('an invalidation while an undo runs does not change the redo stack before the undo is complete', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();
            let redoableDuringUndo: ReversibleAction[] = [];
            actionA.execute.mockImplementation(() => {
                storage.invalidateRedo();
                redoableDuringUndo = get(storage.redoableActions);
            });

            await storage.undo();

            expect(redoableDuringUndo).toEqual([actionB]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('an invalidation during one step does not affect the next step', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            actionB.execute.mockImplementation(() => storage.invalidateRedo());
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();
            storage.addReversibleAction(actionB);
            actionB.execute.mockImplementation(() => undefined);

            await storage.undo();
            await storage.undo();

            expect(get(storage.redoableActions)).toEqual([actionA, actionB]);
        });

        it('an edit added during an undo leaves nothing to redo', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            const edit = createAction('edit');
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();
            actionA.execute.mockImplementation(() => {
                storage.addReversibleAction(edit);
                storage.invalidateRedo();
            });

            await storage.undo();

            expect(get(storage.reversibleActions)).toEqual([edit]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('an edit added during a redo clears the rest of the redo stack', async () => {
            const actionA = createAction('A');
            const actionB = createAction('B');
            const edit = createAction('edit');
            storage.addReversibleAction(actionA);
            storage.addReversibleAction(actionB);
            await storage.undo();
            await storage.undo();
            actionA.redo.mockImplementation(() => {
                storage.addReversibleAction(edit);
                storage.invalidateRedo();
            });

            await storage.redo();

            expect(get(storage.reversibleActions)).toEqual([edit, actionA]);
            expect(get(storage.redoableActions)).toEqual([]);
        });

        it('each stack keeps 50 entries', async () => {
            for (let i = 0; i < 51; i++) {
                storage.addReversibleAction(createAction(`${i}`));
            }
            expect(get(storage.reversibleActions)).toHaveLength(50);

            for (let i = 0; i < 50; i++) {
                await storage.undo();
            }
            expect(get(storage.redoableActions)).toHaveLength(50);
        });

        it('clearReversibleActions clears both stacks and the ID map', async () => {
            storage.addReversibleAction(createAction('A'));
            storage.addReversibleAction(createAction('B'));
            await storage.undo();
            annotationIds.replace('a', 'b');

            storage.clearReversibleActions();

            expect(get(storage.reversibleActions)).toEqual([]);
            expect(get(storage.redoableActions)).toEqual([]);
            expect(annotationIds.resolve('a')).toBe('a');
        });

        it('clearReversibleActions starts a new history generation', () => {
            const generationBefore = storage.getHistoryGeneration();

            storage.clearReversibleActions();

            expect(storage.getHistoryGeneration()).not.toBe(generationBefore);
        });

        it('clearReversibleActionsByGroupId removes the group from both stacks', async () => {
            const undoneKept = { ...createAction('undone-kept'), groupId: 'other' };
            const keptOnUndo = { ...createAction('kept-on-undo'), groupId: 'other' };
            const undoneRemoved = createAction('undone-removed');
            const removedOnUndo = createAction('removed-on-undo');
            storage.addReversibleAction(undoneKept);
            storage.addReversibleAction(undoneRemoved);
            storage.addReversibleAction(keptOnUndo);
            storage.addReversibleAction(removedOnUndo);
            // The redo stack gets the last two entries, the undo stack keeps the first two.
            await storage.undo();
            await storage.undo();

            storage.clearReversibleActionsByGroupId('test-group');

            expect(get(storage.reversibleActions)).toEqual([undoneKept]);
            expect(get(storage.redoableActions)).toEqual([keptOnUndo]);
        });

        it('removes the given entries from both stacks', async () => {
            const undoneKept = createAction('undone-kept');
            const undoneRemoved = createAction('undone-removed');
            const keptOnUndo = createAction('kept-on-undo');
            const removedOnUndo = createAction('removed-on-undo');
            storage.addReversibleAction(undoneKept);
            storage.addReversibleAction(undoneRemoved);
            storage.addReversibleAction(keptOnUndo);
            storage.addReversibleAction(removedOnUndo);
            // The redo stack gets the last two entries, the undo stack keeps the first two.
            await storage.undo();
            await storage.undo();

            storage.removeReversibleActions(['undone-removed', 'removed-on-undo', 'unknown']);

            expect(get(storage.reversibleActions)).toEqual([undoneKept]);
            expect(get(storage.redoableActions)).toEqual([keptOnUndo]);
        });

        describe('history changes while a callback runs', () => {
            it('an entry added during an undo stays on the undo stack and is not redoable', async () => {
                const added = createAction('added');
                const undone = createAction('undone');
                undone.execute.mockImplementation(() => storage.addReversibleAction(added));
                storage.addReversibleAction(undone);

                await storage.undo();

                expect(get(storage.reversibleActions)).toEqual([added]);
                // The new edit invalidates the undone entry.
                expect(get(storage.redoableActions)).toEqual([]);
            });

            it('a clear during an undo leaves both stacks empty', async () => {
                const undone = createAction('undone');
                undone.execute.mockImplementation(() => storage.clearReversibleActions());
                storage.addReversibleAction(undone);

                await storage.undo();

                expect(get(storage.reversibleActions)).toEqual([]);
                expect(get(storage.redoableActions)).toEqual([]);
            });

            it('an entry added during a redo stays on top of the redone entry', async () => {
                const added = createAction('added');
                const redone = createAction('redone');
                storage.addReversibleAction(redone);
                await storage.undo();
                redone.redo.mockImplementation(() => storage.addReversibleAction(added));

                await storage.redo();

                expect(get(storage.reversibleActions)).toEqual([added, redone]);
                expect(get(storage.redoableActions)).toEqual([]);
            });

            it('the redone entry goes below the entries added during the redo', async () => {
                const older = createAction('older');
                const redone = createAction('redone');
                const firstAdded = createAction('first-added');
                const secondAdded = createAction('second-added');
                storage.addReversibleAction(older);
                storage.addReversibleAction(redone);
                await storage.undo();
                redone.redo.mockImplementation(() => {
                    storage.addReversibleAction(firstAdded);
                    storage.addReversibleAction(secondAdded);
                });

                await storage.redo();

                expect(get(storage.reversibleActions)).toEqual([
                    secondAdded,
                    firstAdded,
                    redone,
                    older
                ]);
            });

            it('an edit that started earlier goes below the entries added since', () => {
                const older = createAction('older');
                const newer = createAction('newer');
                const slow = createAction('slow');
                storage.addReversibleAction(older);
                const undoStackBefore = get(storage.reversibleActions);
                storage.addReversibleAction(newer);

                storage.addReversibleAction(slow, undoStackBefore);

                expect(get(storage.reversibleActions)).toEqual([newer, slow, older]);
            });

            it('a clear during a redo leaves both stacks empty', async () => {
                const redone = createAction('redone');
                storage.addReversibleAction(redone);
                await storage.undo();
                redone.redo.mockImplementation(() => storage.clearReversibleActions());

                await storage.redo();

                expect(get(storage.reversibleActions)).toEqual([]);
                expect(get(storage.redoableActions)).toEqual([]);
            });
        });
    });
});

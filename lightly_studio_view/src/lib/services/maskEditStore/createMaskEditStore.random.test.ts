import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useReversibleActions } from '$lib/hooks';
import { createRandomRun } from './tests/randomRun';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const { clearReversibleActions } = useReversibleActions();

const SEED_COUNT = 1000;
/** Set `MASK_EDIT_SEED` to replay one seed. */
const replaySeed = Number(process.env.MASK_EDIT_SEED);
const seeds = Number.isInteger(replaySeed)
    ? [replaySeed]
    : Array.from({ length: SEED_COUNT }, (_, index) => index + 1);

type RandomRun = ReturnType<typeof createRandomRun>;

/**
 * Checks what holds whenever no request is in flight. The fake server commits a failed call at
 * once or never, so a call never commits after the reload that its failure started (spec §6,
 * Limit). A lost create response can leave a second copy; that adds pixels, so neither check
 * fails for it.
 */
function expectQuietInvariants(run: RandomRun): void {
    // A pixel that some annotation held is held by one still, unless a stroke or delete removed it.
    expect(run.lostPixels()).toEqual([]);
    // Rule 1: the edits are what the server holds once the request queue is empty.
    if (run.isRuleOneApplicable()) {
        const edited = run.editedMasks();
        expect(edited).toEqual(run.serverMasksOf(Object.keys(edited)));
    }
}

async function runSeed(run: RandomRun): Promise<void> {
    for (let index = 0; index < run.stepCount; index++) {
        await run.step();
        if (!run.isQuiet()) continue;
        expectQuietInvariants(run);
        run.resetPixelHistory();
    }
    await run.finish();

    // Every stroke, undo, redo, card and whenIdle promise settled.
    expect(run.unsettled()).toEqual([]);
    await expect(run.store().whenIdle()).resolves.toBeUndefined();
    expectQuietInvariants(run);
    // One store: a closed store sends only what it queued before.
    expect(run.callsQueuedAfterDestroy()).toEqual([]);
    expect(run.violations).toEqual([]);

    run.emitServerLoad();
    if (run.isRuleOneApplicable()) expect(run.currentMasks()).toEqual(run.serverMasks());
    expect(run.lostPixels()).toEqual([]);
}

describe('createMaskEditStore on random orders of events', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('keeps the invariants', async () => {
        for (const seed of seeds) {
            clearReversibleActions();
            const run = createRandomRun(seed);
            try {
                await runSeed(run);
            } catch (error) {
                console.error(
                    `Seed ${seed} failed. Replay it with MASK_EDIT_SEED=${seed}.\n${run.trace.join('\n')}`
                );
                throw error;
            }
        }
    });
});

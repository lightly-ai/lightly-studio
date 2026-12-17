import { get } from 'svelte/store';
import { useReversibleActions } from '$lib/hooks';
import type {
    MaskEditStore,
    StrokeInput,
    StrokeOutcome,
    StrokeStart
} from '../createMaskEditStore';
import type { MaskStroke } from '../types';
import { bitsOf, setIndices } from './fakeServer';
import { pick } from './random';
import {
    addRemovedPixels,
    knownIds,
    LABELS,
    randomMask,
    visibleIds,
    type RunState,
    type StoreRecord
} from './runState';

const { reversibleActions } = useReversibleActions();

const TOOLS = ['brush', 'eraser', 'slic-add', 'slic-remove'] as const;
const WHOLE_TARGET_PROBABILITY = 0.3;
const LOCK_PROBABILITY = 0.15;
const TRIM_PROBABILITY = 0.85;
const NEW_TARGET_PROBABILITY = 0.3;
const MASKLESS_TARGET_PROBABILITY = 0.1;

type Tool = (typeof TOOLS)[number];

/** A random stroke of a random tool, on a random target or none, with random locks. */
export function randomStrokeInput(
    state: RunState,
    record: StoreRecord,
    start: StrokeStart
): StrokeInput {
    const tool = pick(state.random, TOOLS);
    const targetId = randomTargetId(state, record.store, tool === 'brush' || tool === 'slic-add');
    const stroke = randomStroke(state, record.store, targetId, tool);
    const visible = visibleIds(state, record.store);
    const lockedIds = new Set(visible.filter(() => state.random() < LOCK_PROBABILITY));
    const trimsOthers = state.random() < TRIM_PROBABILITY;
    const base = { stroke, start, lockedIds, trimsOthers };
    if (targetId !== null) return { ...base, targetId };
    const newAnnotation = { labelName: pick(state.random, LABELS), annotationSource: null };
    return { ...base, targetId: null, newAnnotation };
}

/** Hands the stroke to the store, checks the outcome that the spec fixes, and records what
 *  the stroke may remove. Returns the trace line. */
export function strokeOn(state: RunState, record: StoreRecord, input: StrokeInput): string {
    const expected = expectedOutcomeKind(record, input.open?.isClosed === true);
    const outcome = record.store.stroke(input);
    if (expected !== null && outcome.kind !== expected) {
        state.violations.push(
            `store ${record.storeIndex}: expected ${expected}, got ${outcome.kind}`
        );
    }
    if (outcome.kind === 'applied' || outcome.kind === 'deleted') {
        recordAcceptedStroke(state, record, input.stroke, outcome.annotationId);
    }
    return `store ${record.storeIndex}: ${describeStroke(input)} -> ${outcome.kind}`;
}

function randomTargetId(state: RunState, store: MaskEditStore, canCreate: boolean): string | null {
    const roll = state.random();
    if (canCreate && roll < NEW_TARGET_PROBABILITY) return null;
    const visible = visibleIds(state, store);
    const isMaskless = roll > 1 - MASKLESS_TARGET_PROBABILITY || visible.length === 0;
    if (isMaskless) return pick(state.random, [...knownIds(state, store), 'gone']);
    return pick(state.random, visible);
}

function randomStroke(
    state: RunState,
    store: MaskEditStore,
    targetId: string | null,
    tool: Tool
): MaskStroke {
    const mode = tool === 'brush' || tool === 'slic-add' ? 'add' : 'remove';
    const targetMask = targetId === null ? null : store.currentMask(targetId);
    // Now and then a remove covers the whole target, so it can empty it.
    const coversTarget = mode === 'remove' && state.random() < WHOLE_TARGET_PROBABILITY;
    const pixels = coversTarget && targetMask !== null ? targetMask : randomMask(state);
    if (tool === 'brush') return { tool, mode: 'add', pixels };
    if (tool === 'eraser') return { tool, mode: 'remove', pixels };
    return { tool: 'slic', mode, pixels };
}

function expectedOutcomeKind(
    record: StoreRecord,
    isHandOverAfterClose: boolean
): StrokeOutcome['kind'] | null {
    if (isHandOverAfterClose) return 'none';
    return record.isDestroyed ? 'refused' : null;
}

function recordAcceptedStroke(
    state: RunState,
    record: StoreRecord,
    stroke: MaskStroke,
    targetId: string
): void {
    const strokePixels = setIndices(bitsOf(stroke.pixels));
    state.entryStrokes.set(get(reversibleActions)[0].id, { record, targetId, strokePixels });
    if (stroke.mode === 'remove') addRemovedPixels(state, strokePixels);
}

function describeStroke(input: StrokeInput): string {
    const target = input.targetId ?? `new ${input.newAnnotation.labelName}`;
    const locks = [...input.lockedIds].join(',');
    const { tool, mode, pixels } = input.stroke;
    return `${tool} ${mode} ${bitsOf(pixels)} on ${target} locks [${locks}] trims ${input.trimsOthers}`;
}

import type { PixelMask } from '../types';

/** Returns numbers in [0, 1), like `Math.random`. */
export type Random = () => number;

/** Mulberry32: a small seeded generator, so a seed replays the same run. */
export function createRandom(seed: number): Random {
    let state = seed >>> 0;
    return () => {
        state = (state + 0x6d2b79f5) >>> 0;
        let value = state;
        value = Math.imul(value ^ (value >>> 15), value | 1);
        value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
        return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
    };
}

export function randomInt(random: Random, min: number, max: number): number {
    return min + Math.floor(random() * (max - min + 1));
}

export function pick<T>(random: Random, items: readonly T[]): T {
    return items[Math.floor(random() * items.length)];
}

/** Picks an item with a chance in proportion to its weight. */
export function weightedPick<T>(random: Random, items: readonly [number, T][]): T {
    const total = items.reduce((sum, [weight]) => sum + weight, 0);
    let roll = random() * total;
    for (const [weight, item] of items) {
        roll -= weight;
        if (roll < 0) return item;
    }
    return items[items.length - 1][1];
}

/** A mask one row high; each pixel is set with the chance `probability`. */
export function randomPixels(random: Random, width: number, probability: number): PixelMask {
    return Uint8Array.from({ length: width }, () => (random() < probability ? 1 : 0));
}

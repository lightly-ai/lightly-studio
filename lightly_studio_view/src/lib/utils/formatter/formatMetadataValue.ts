import { formatFloat } from './formatFloat';
import { formatInteger } from './formatInteger';

const MAX_INLINE_OBJECT_KEYS = 3;

/**
 * Format a metadata value for display
 * @param value - The metadata value to format
 * @returns Formatted string representation of the value
 */
export const formatMetadataValue = (value: unknown): string => {
    if (value === null || value === undefined) {
        return 'null';
    }
    if (typeof value === 'number') {
        return Number.isInteger(value) ? formatInteger(value) : formatFloat(value);
    }
    if (Array.isArray(value)) {
        return `[${value.map((item) => formatMetadataValue(item)).join(', ')}]`;
    }
    if (typeof value === 'object') {
        return formatObject(value as Record<string, unknown>);
    }
    return String(value);
};

const formatObject = (obj: Record<string, unknown>): string => {
    const pairs = Object.entries(obj).map(([key, val]) => `${key}: ${formatMetadataValue(val)}`);
    if (isInlineObject(obj)) {
        return `{${pairs.join(', ')}}`;
    }
    return `{\n${pairs.join('\n')}\n}`;
};

const isInlineObject = (obj: Record<string, unknown>): boolean => {
    const values = Object.values(obj);
    return values.length <= MAX_INLINE_OBJECT_KEYS && values.every(isInlineValue);
};

const isInlineValue = (value: unknown): boolean =>
    typeof value !== 'object' || value === null || Array.isArray(value);

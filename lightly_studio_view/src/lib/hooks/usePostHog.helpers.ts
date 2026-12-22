import type { BeforeSendFn, Properties } from 'posthog-js';

const EXCEPTION_EVENT = '$exception';
const EXCEPTION_PROPERTY_PREFIX = '$exception';
const FALLBACK_EXCEPTION_TYPE = 'Error';
const ERROR_CLASS_NAME_PATTERN = /^[A-Za-z]*(Error|Exception)$/;

const HTTP_URL_PATTERN = /^https?:\/\//i;
const URL_DETAILS_PATTERN = /[?#].*$/s;
const URL_ATTRIBUTE_KEYS = ['attr__href', 'attr__src'];
const ELEMENTS_CHAIN_KEY = '$elements_chain';
const ELEMENTS_CHAIN_URL_DETAILS_PATTERN = /((?:href|src)="[^"?#]*)[?#][^"]*/g;
const HEATMAP_KEY = '$heatmap_data';

interface ReportedException {
    type?: unknown;
}

/**
 * Keep only the error types in the exception details of an event, before PostHog sends it.
 *
 * Messages, stack traces and exception steps can contain file paths, URLs or search text.
 * The standard PostHog properties, such as the page URL, stay. Other events do not change.
 */
export const keepOnlyExceptionTypes: BeforeSendFn = (captureResult) => {
    if (captureResult.event !== EXCEPTION_EVENT) return captureResult;

    const { $exception_list: exceptions, ...properties } = captureResult.properties;
    const otherProperties = Object.fromEntries(
        Object.entries(properties).filter(([key]) => !key.startsWith(EXCEPTION_PROPERTY_PREFIX))
    );

    return {
        ...captureResult,
        properties: {
            ...otherProperties,
            $exception_list: Array.isArray(exceptions) ? exceptions.map(toTypeOnly) : []
        }
    };
};

const toTypeOnly = ({ type }: ReportedException) => ({
    type: isErrorClassName(type) ? type : FALLBACK_EXCEPTION_TYPE,
    value: ''
});

// PostHog uses the `name` of a rejected plain object as the type, and that can be a file or dataset name.
const isErrorClassName = (type: unknown): type is string =>
    typeof type === 'string' && ERROR_CLASS_NAME_PATTERN.test(type);

/**
 * Remove the query string and the hash from each URL in an event, before PostHog sends it.
 *
 * They can contain names from user data, for example the open camera of an MCAP sequence.
 * Values that are not URLs and compressed session replay content do not change.
 */
export const removeUrlDetails: BeforeSendFn = (captureResult) => {
    const { properties, $set, $set_once } = captureResult;
    return {
        ...captureResult,
        properties: cleanProperties(properties),
        ...($set && { $set: cleanProperties($set) }),
        ...($set_once && { $set_once: cleanProperties($set_once) })
    };
};

const cleanProperties = (properties: Properties): Properties =>
    Object.fromEntries(
        Object.entries(properties).map(([key, value]) => [key, cleanValue(value, key)])
    );

const cleanValue = (value: unknown, key: string): unknown => {
    if (typeof value === 'string') return cleanText(value, key);
    if (Array.isArray(value)) return value.map((item) => cleanValue(item, key));
    if (!isPlainObject(value)) return value;
    return key === HEATMAP_KEY ? cleanHeatmap(value) : cleanProperties(value);
};

const cleanText = (text: string, key: string): string => {
    if (key === ELEMENTS_CHAIN_KEY) return text.replace(ELEMENTS_CHAIN_URL_DETAILS_PATTERN, '$1');
    const isUrl = HTTP_URL_PATTERN.test(text) || URL_ATTRIBUTE_KEYS.includes(key);
    return isUrl ? text.replace(URL_DETAILS_PATTERN, '') : text;
};

// PostHog uses the page URL as the key of the heatmap points.
const cleanHeatmap = (pointsByUrl: Properties): Properties => {
    const cleaned: Record<string, unknown[]> = {};
    for (const [url, points] of Object.entries(pointsByUrl)) {
        (cleaned[cleanText(url, HEATMAP_KEY)] ??= []).push(...points);
    }
    return cleaned;
};

const isPlainObject = (value: unknown): value is Properties =>
    Object.prototype.toString.call(value) === '[object Object]';

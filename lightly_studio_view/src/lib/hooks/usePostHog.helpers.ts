import type { BeforeSendFn } from 'posthog-js';

const EXCEPTION_EVENT = '$exception';
const EXCEPTION_PROPERTY_PREFIX = '$exception';
const FALLBACK_EXCEPTION_TYPE = 'Error';
const ERROR_CLASS_NAME_PATTERN = /^[A-Za-z]*(Error|Exception)$/;

interface ReportedException {
    type?: unknown;
}

/**
 * Remove everything but the error types from an exception event, before PostHog sends it.
 *
 * Messages, stack traces and exception steps can contain file paths, URLs or search text.
 * Other events do not change.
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

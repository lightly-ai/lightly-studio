import type { CaptureResult } from 'posthog-js';
import { describe, expect, it } from 'vitest';
import { keepOnlyExceptionTypes } from './usePostHog.helpers';

const buildEvent = (event: string, properties: CaptureResult['properties']): CaptureResult => ({
    uuid: '0199f1a2-b775-76b8-9b09-c2fd260c67c1',
    event,
    properties
});

describe('keepOnlyExceptionTypes', () => {
    it('should send only the types of an exception and its cause', () => {
        const event = buildEvent('$exception', {
            token: 'prod-key',
            app_version: '1.2.3',
            $exception_level: 'error',
            $exception_steps: [{ $message: 'Opened /home/user/secret/image.png' }],
            $exception_list: [
                {
                    type: 'NotFoundError',
                    value: '/home/user/secret/image.png not found',
                    mechanism: { type: 'generic', handled: false },
                    stacktrace: {
                        type: 'raw',
                        frames: [{ filename: 'http://secret-host/app.js', lineno: 1 }]
                    }
                },
                { type: 'TypeError', value: 'secret cause' }
            ]
        });

        expect(keepOnlyExceptionTypes(event)).toEqual(
            buildEvent('$exception', {
                token: 'prod-key',
                app_version: '1.2.3',
                $exception_list: [
                    { type: 'NotFoundError', value: '' },
                    { type: 'TypeError', value: '' }
                ]
            })
        );
    });

    // PostHog uses the `name` of a rejected plain object as the type.
    it.each(['secret/image.png', 'private_dataset'])(
        'should replace the type %s, which is not an error class name',
        (type) => {
            const event = buildEvent('$exception', { $exception_list: [{ type, value: '' }] });

            expect(keepOnlyExceptionTypes(event)?.properties).toEqual({
                $exception_list: [{ type: 'Error', value: '' }]
            });
        }
    );

    it('should not change other events', () => {
        const event = buildEvent('collection_loaded', { sample_count: 100 });

        expect(keepOnlyExceptionTypes(event)).toEqual(event);
    });
});

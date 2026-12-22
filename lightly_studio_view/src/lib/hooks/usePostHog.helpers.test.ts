import type { CaptureResult } from 'posthog-js';
import { describe, expect, it } from 'vitest';
import { keepOnlyExceptionTypes, removeUrlDetails } from './usePostHog.helpers';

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

describe('removeUrlDetails', () => {
    const PAGE = 'http://localhost:8001/app';
    const PAGE_WITH_DETAILS = `${PAGE}?group_id=secret#tick=3&camera=secret`;

    it('should remove the query string and the hash from event and person URLs', () => {
        const event = {
            ...buildEvent('$identify', {
                $current_url: PAGE_WITH_DETAILS,
                $referrer: `${PAGE}#camera=secret`,
                $session_entry_url: `${PAGE}?group_id=secret`
            }),
            $set: { $current_url: PAGE_WITH_DETAILS },
            $set_once: { $initial_current_url: PAGE_WITH_DETAILS }
        };

        expect(removeUrlDetails(event)).toEqual({
            ...buildEvent('$identify', {
                $current_url: PAGE,
                $referrer: PAGE,
                $session_entry_url: PAGE
            }),
            $set: { $current_url: PAGE },
            $set_once: { $initial_current_url: PAGE }
        });
    });

    it('should remove the details from nested URLs', () => {
        const event = buildEvent('$web_vitals', {
            $web_vitals_LCP_event: { value: 32, navigationURL: PAGE_WITH_DETAILS },
            $snapshot_data: [{ type: 4, data: { href: PAGE_WITH_DETAILS } }]
        });

        expect(removeUrlDetails(event)?.properties).toEqual({
            $web_vitals_LCP_event: { value: 32, navigationURL: PAGE },
            $snapshot_data: [{ type: 4, data: { href: PAGE } }]
        });
    });

    it('should remove the details from relative URLs of clicked elements', () => {
        const event = buildEvent('$autocapture', {
            $elements: [{ tag_name: 'a', attr__href: '/app?id=secret#camera=secret' }],
            $elements_chain: 'a:attr__href="/app?id=secret"href="/app#camera=secret"text="Why?"'
        });

        expect(removeUrlDetails(event)?.properties).toEqual({
            $elements: [{ tag_name: 'a', attr__href: '/app' }],
            $elements_chain: 'a:attr__href="/app"href="/app"text="Why?"'
        });
    });

    it('should merge the heatmap points of URLs that differ only in the details', () => {
        const event = buildEvent('$$heatmap', {
            $heatmap_data: { [`${PAGE}?id=1`]: [{ x: 1 }], [`${PAGE}?id=2`]: [{ x: 2 }] }
        });

        expect(removeUrlDetails(event)?.properties).toEqual({
            $heatmap_data: { [PAGE]: [{ x: 1 }, { x: 2 }] }
        });
    });

    it('should not change values that are not URLs', () => {
        const event = buildEvent('collection_loaded', {
            sample_count: 100,
            question: 'Is this #1?',
            source: null,
            tags: ['a?b', 'c#d']
        });

        expect(removeUrlDetails(event)).toEqual(event);
    });
});

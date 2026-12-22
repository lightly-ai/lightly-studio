import { describe, expect, it } from 'vitest';
import * as extensions from '#lib/extensions/index.ts';

const VALUE_EXPORTS = [
    'WorkspacePanel',
    'Segment',
    'Typography',
    'SelectClassDialog',
    'useSelectClassDialog',
    'useReversibleActions',
    'useDeleteAnnotation',
    'TimelineTickGrid',
    'TimelineLane',
    'WorkspaceLayoutToggles',
    'getActionColors',
    'assignActionLanes',
    'cn',
    'TrackExtendHandles',
    'useTrackExtendDrag',
    'FormField',
    'Select'
] as const;

describe('extensions', () => {
    it('re-exports the supported surface', () => {
        VALUE_EXPORTS.forEach((name) => {
            expect(extensions[name], name).toBeDefined();
        });
    });
});

import type { ChangeLogEntryView, ChangeRecordView } from '$lib/api/lightly_studio_local';

export const BOX_BEFORE = {
    annotation_type: 'object_detection',
    x: 10,
    y: 20,
    width: 30,
    height: 40
};
export const BOX_AFTER = {
    annotation_type: 'object_detection',
    x: 12,
    y: 20,
    width: 30,
    height: 44
};
export const POLYGON = [
    [
        [0, 0],
        [10, 0],
        [10, 10]
    ]
];

export function makeRecord(overrides: Partial<ChangeRecordView> = {}): ChangeRecordView {
    return {
        record_id: 'r1',
        entity_type: 'annotation',
        entity_id: 'a1',
        op: 'update',
        frame_index: null,
        before: BOX_BEFORE,
        after: BOX_AFTER,
        before_label_name: 'toilet',
        after_label_name: 'toilet',
        ...overrides
    };
}

export function makeEntry(overrides: Partial<ChangeLogEntryView> = {}): ChangeLogEntryView {
    const entryId = overrides.entry_id ?? 'act1';
    return {
        entry_id: entryId,
        action_ids: [entryId],
        action_types: ['annotation.update_geometry'],
        created_at: new Date(2026, 11, 2, 11, 58),
        actor_user_id: 'u1',
        actor_email: 'anna.keller@example.com',
        source: 'ui',
        has_net_change: true,
        records: [makeRecord()],
        ...overrides
    };
}

import { describe, expect, it } from 'vitest';
import type { ChangeLogEntryView } from '$lib/api/lightly_studio_local';
import { BOX_AFTER, BOX_BEFORE, POLYGON, makeEntry, makeRecord } from './sampleHistoryFixtures';
import { formatRelativeTime, groupByDay, toHistoryRows } from './sampleHistoryRows';

function rowOf(action: ChangeLogEntryView) {
    return toHistoryRows([action])[0];
}

describe('toHistoryRows', () => {
    it('maps a box geometry update to "moved" with the old and new box, no number diffs', () => {
        const row = rowOf(makeEntry());

        expect(row.verb).toBe('moved');
        expect(row.title).toBe('toilet');
        expect(row.labelName).toBe('toilet');
        expect(row.shapeChanged).toBe(false);
        expect(row.diffs).toEqual([]);
        expect(row.shapeDiff).toEqual({
            before: { kind: 'box', x: 10, y: 20, width: 30, height: 40 },
            after: { kind: 'box', x: 12, y: 20, width: 30, height: 44 }
        });
    });

    it('maps a polygon geometry update to "reshaped" with the old and new polygons', () => {
        const before = {
            annotation_type: 'polygon',
            x: 0,
            y: 0,
            width: 10,
            height: 10,
            polygons: POLYGON
        };
        const after = {
            ...before,
            width: 12,
            polygons: [
                [
                    [0, 0],
                    [12, 0],
                    [12, 10]
                ]
            ]
        };
        const row = rowOf(makeEntry({ records: [makeRecord({ before, after })] }));

        expect(row.verb).toBe('reshaped');
        expect(row.shapeChanged).toBe(false);
        expect(row.diffs).toEqual([]);
        expect(row.shapeDiff).toEqual({
            before: { kind: 'polygon', polygons: POLYGON },
            after: { kind: 'polygon', polygons: after.polygons }
        });
        expect(row.ghost).toEqual({ kind: 'polygon', polygons: POLYGON, isCreate: false });
    });

    it('maps a segmentation mask geometry update to "reshaped" with ghost null', () => {
        const before = {
            annotation_type: 'segmentation_mask',
            x: 0,
            y: 0,
            width: 5,
            height: 5,
            segmentation_mask: [1, 2]
        };
        const after = { ...before, segmentation_mask: [1, 3] };
        const row = rowOf(makeEntry({ records: [makeRecord({ before, after })] }));

        expect(row.verb).toBe('reshaped');
        expect(row.shapeChanged).toBe(true);
        expect(row.shapeDiff).toBeNull();
        expect(row.ghost).toBeNull();
    });

    it('maps a label update to "class" with title "bowl → sink" and a class diff', () => {
        const record = makeRecord({
            after: BOX_BEFORE,
            before_label_name: 'bowl',
            after_label_name: 'sink'
        });
        const row = rowOf(
            makeEntry({ action_types: ['annotation.update_label'], records: [record] })
        );

        expect(row.verb).toBe('class');
        expect(row.title).toBe('bowl → sink');
        expect(row.labelName).toBe('sink');
        expect(row.diffs).toEqual([{ field: 'class', before: 'bowl', after: 'sink' }]);
    });

    it('maps create and delete to "added" and "deleted"', () => {
        const created = makeEntry({
            action_types: ['annotation.create'],
            records: [makeRecord({ op: 'create', before: null })]
        });
        const deleted = makeEntry({
            action_types: ['annotation.delete'],
            records: [makeRecord({ op: 'delete', after: null })]
        });

        expect(rowOf(created).verb).toBe('added');
        expect(rowOf(deleted).verb).toBe('deleted');
    });

    it('maps a caption update to "edited", title cut to 40 chars plus "…", text diff', () => {
        const longText = 'A man rides a red bicycle down a narrow street at night';
        const record = makeRecord({
            entity_type: 'caption',
            before: { text: 'A man' },
            after: { text: longText },
            before_label_name: null,
            after_label_name: null
        });
        const row = rowOf(makeEntry({ action_types: ['caption.update'], records: [record] }));

        expect(row.verb).toBe('edited');
        expect(row.title).toBe(`${longText.slice(0, 40)}…`);
        expect(row.labelName).toBeNull();
        expect(row.diffs).toEqual([{ field: 'text', before: 'A man', after: longText }]);
        expect(row.ghost).toBeNull();
    });

    it('maps a temporal span update to "time span" with start_time_s and end_time_s diffs', () => {
        const record = makeRecord({
            before: { ...BOX_BEFORE, start_time_s: 1, end_time_s: 2 },
            after: { ...BOX_BEFORE, start_time_s: 1.5, end_time_s: 3 }
        });
        const row = rowOf(
            makeEntry({ action_types: ['annotation.update_temporal_span'], records: [record] })
        );

        expect(row.verb).toBe('time span');
        expect(row.diffs).toEqual([
            { field: 'start_time_s', before: '1', after: '1.5' },
            { field: 'end_time_s', before: '2', after: '3' }
        ]);
    });

    it('uses the raw action_type as verb when the type is unknown', () => {
        const row = rowOf(makeEntry({ action_types: ['annotation.split'] }));

        expect(row.verb).toBe('annotation.split');
        expect(row.title).toBe('toilet');
    });

    it('turns a 3-record create into title "3 annotations", verb "added", subtitle "person, car"', () => {
        const records = [
            makeRecord({ op: 'create', before: null, after_label_name: 'person' }),
            makeRecord({ op: 'create', before: null, after_label_name: 'car' }),
            makeRecord({ op: 'create', before: null, after_label_name: 'person' })
        ];
        const row = rowOf(makeEntry({ action_types: ['annotation.create'], records }));

        expect(row.title).toBe('3 annotations');
        expect(row.verb).toBe('added');
        expect(row.subtitle).toBe('person, car');
        expect(row.labelName).toBeNull();
        expect(row.diffs).toEqual([]);
        expect(row.ghost).toBeNull();
        expect(row.records).toEqual([
            { title: 'person', verb: 'added' },
            { title: 'car', verb: 'added' },
            { title: 'person', verb: 'added' }
        ]);
    });

    it('shows the actor email with initials for a ui action', () => {
        expect(rowOf(makeEntry()).actor).toEqual({
            kind: 'user',
            name: 'anna.keller@example.com',
            initials: 'AN'
        });
    });

    it('shows "You" when a ui action has no actor_email, as for the local user', () => {
        expect(rowOf(makeEntry({ actor_email: null })).actor).toEqual({
            kind: 'user',
            name: 'You',
            initials: 'Y'
        });
    });

    it('shows the source label "SDK" for source sdk and "Plugin" for operator', () => {
        expect(rowOf(makeEntry({ source: 'sdk' })).actor).toEqual({
            kind: 'source',
            label: 'SDK'
        });
        expect(rowOf(makeEntry({ source: 'operator' })).actor).toEqual({
            kind: 'source',
            label: 'Plugin'
        });
    });

    it('names the annotation of a one-record annotation row, and none for captions or bulk rows', () => {
        const caption = makeRecord({
            entity_type: 'caption',
            before: { text: 'a' },
            after: { text: 'b' }
        });
        const bulk = [makeRecord(), makeRecord({ entity_id: 'a2' })];

        expect(rowOf(makeEntry()).annotationId).toBe('a1');
        expect(
            rowOf(makeEntry({ action_types: ['caption.update'], records: [caption] })).annotationId
        ).toBeNull();
        expect(rowOf(makeEntry({ records: bulk })).annotationId).toBeNull();
    });

    it('falls back to title "annotation" when both label names are null', () => {
        const record = makeRecord({ before_label_name: null, after_label_name: null });

        expect(rowOf(makeEntry({ records: [record] })).title).toBe('annotation');
    });

    it('builds a dashed box ghost from before on update and a primary box from after on create', () => {
        const created = makeEntry({
            action_types: ['annotation.create'],
            records: [makeRecord({ op: 'create', before: null })]
        });

        expect(rowOf(makeEntry()).ghost).toEqual({
            kind: 'box',
            x: 10,
            y: 20,
            width: 30,
            height: 40,
            isCreate: false
        });
        expect(rowOf(created).ghost).toEqual({
            kind: 'box',
            x: 12,
            y: 20,
            width: 30,
            height: 44,
            isCreate: true
        });
    });

    it('returns ghost null for a classification', () => {
        const classification = { annotation_type: 'classification' };
        const record = makeRecord({ before: classification, after: classification });

        expect(
            rowOf(makeEntry({ action_types: ['annotation.update_label'], records: [record] })).ghost
        ).toBeNull();
    });

    it('returns ghost null for an update with before null', () => {
        expect(rowOf(makeEntry({ records: [makeRecord({ before: null })] })).ghost).toBeNull();
    });
});

describe('toHistoryRows with merged entries', () => {
    const BOX_MIDDLE = { ...BOX_BEFORE, x: 11 };

    it('joins the verbs of a move and a class change and keeps the crop and the class diff', () => {
        const record = makeRecord({
            after: BOX_MIDDLE,
            before_label_name: 'bowl',
            after_label_name: 'sink'
        });
        const [row] = toHistoryRows([
            makeEntry({
                action_types: ['annotation.update_geometry', 'annotation.update_label'],
                records: [record]
            })
        ]);

        expect(row.verb).toBe('moved · class');
        expect(row.title).toBe('bowl → sink');
        expect(row.diffs).toEqual([{ field: 'class', before: 'bowl', after: 'sink' }]);
        expect(row.shapeDiff?.before).toEqual({ kind: 'box', x: 10, y: 20, width: 30, height: 40 });
        expect(row.shapeDiff?.after).toEqual({ kind: 'box', x: 11, y: 20, width: 30, height: 40 });
    });

    it('reads a create followed by a move as "added" with the final box', () => {
        const [row] = toHistoryRows([
            makeEntry({
                action_types: ['annotation.create', 'annotation.update_geometry'],
                records: [makeRecord({ op: 'create', before: null, after: BOX_AFTER })]
            })
        ]);

        expect(row.verb).toBe('added');
        expect(row.shapeChanged).toBe(false);
        expect(row.shapeDiff).toBeNull();
        expect(row.ghost).toEqual({ kind: 'box', ...boxOf(BOX_AFTER), isCreate: true });
    });

    it('shows an entry with no net change as "no net change" with nothing to compare', () => {
        const [row] = toHistoryRows([
            makeEntry({
                action_types: ['annotation.create', 'annotation.delete'],
                has_net_change: false,
                records: [makeRecord({ op: 'create', before: null, after: null })]
            })
        ]);

        expect(row.hasNetChange).toBe(false);
        expect(row.verb).toBe('no net change');
        expect(row.title).toBe('toilet');
        expect(row.diffs).toEqual([]);
        expect(row.shapeDiff).toBeNull();
        expect(row.ghost).toBeNull();
    });
});

function boxOf(snapshot: typeof BOX_AFTER) {
    return { x: snapshot.x, y: snapshot.y, width: snapshot.width, height: snapshot.height };
}

describe('groupByDay', () => {
    const now = new Date(2026, 11, 2, 12, 0);

    it('groups rows into "Today", "Yesterday" and "Nov 28", newest first', () => {
        const rows = toHistoryRows([
            makeEntry({ entry_id: 'a', created_at: new Date(2026, 11, 2, 9, 0) }),
            makeEntry({ entry_id: 'b', created_at: new Date(2026, 11, 2, 8, 0) }),
            makeEntry({ entry_id: 'c', created_at: new Date(2026, 11, 1, 23, 0) }),
            makeEntry({ entry_id: 'd', created_at: new Date(2026, 10, 28, 10, 0) })
        ]);

        const groups = groupByDay(rows, now);

        expect(groups.map((group) => group.day)).toEqual(['Today', 'Yesterday', 'Nov 28']);
        expect(groups[0].rows.map((row) => row.actionId)).toEqual(['a', 'b']);
    });
});

describe('formatRelativeTime', () => {
    const now = new Date(2026, 11, 2, 12, 0, 0);
    const secondsAgo = (seconds: number) => new Date(now.getTime() - seconds * 1000);

    it('formats 30 s as "now", 2 min as "2 min", 90 min as "1 h", 3 days as "3 d"', () => {
        expect(formatRelativeTime(secondsAgo(30), now)).toBe('now');
        expect(formatRelativeTime(secondsAgo(120), now)).toBe('2 min');
        expect(formatRelativeTime(secondsAgo(90 * 60), now)).toBe('1 h');
        expect(formatRelativeTime(secondsAgo(3 * 24 * 3600), now)).toBe('3 d');
    });
});

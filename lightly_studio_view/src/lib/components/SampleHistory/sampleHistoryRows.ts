import type {
    ChangeLogEntryView,
    ChangeRecordView,
    ChangeSource
} from '$lib/api/lightly_studio_local';

export type FieldDiff = { field: string; before: string; after: string };

export type HistoryShape =
    | { kind: 'box'; x: number; y: number; width: number; height: number }
    | { kind: 'polygon'; polygons: Array<Array<[number, number]>> };

export type HistoryGhost = HistoryShape & { isCreate: boolean };

export type HistoryActor =
    | { kind: 'user'; name: string; initials: string }
    | { kind: 'source'; label: string };

export type HistoryRow = {
    actionId: string;
    createdAt: Date;
    title: string;
    labelName: string | null;
    // The annotation that a one-record row changed, else null.
    annotationId: string | null;
    verb: string;
    // False when the entity ended as it started, for example added and deleted again.
    hasNetChange: boolean;
    subtitle: string | null;
    actor: HistoryActor;
    diffs: FieldDiff[];
    shapeChanged: boolean;
    shapeDiff: { before: HistoryShape; after: HistoryShape } | null;
    records: Array<{ title: string; verb: string }>;
    ghost: HistoryGhost | null;
};

type Snapshot = Record<string, unknown>;

const CAPTION_TITLE_LENGTH = 40;
const GEOMETRY_UPDATE = 'annotation.update_geometry';
const VERB_SEPARATOR = ' · ';
const NO_NET_CHANGE_FIELDS = {
    verb: 'no net change',
    diffs: [],
    shapeChanged: false,
    shapeDiff: null,
    ghost: null
};
const BOX_FIELDS = ['x', 'y', 'width', 'height'];
const SPAN_FIELDS = ['start_time_s', 'end_time_s'];
const SHAPE_TYPES = new Set(['polygon', 'segmentation_mask']);
const SECONDS_PER_MINUTE = 60;
const SECONDS_PER_HOUR = 3600;
const SECONDS_PER_DAY = 86400;

const VERB_BY_ACTION_TYPE: Record<string, string> = {
    'annotation.update_label': 'class',
    'annotation.update_temporal_span': 'time span',
    'annotation.update_track': 'track',
    'annotation.interpolate': 'interpolated',
    'caption.update': 'edited'
};

const VERB_BY_OP: Record<string, string> = { create: 'added', delete: 'deleted' };

const SOURCE_LABELS: Record<ChangeSource, string> = {
    ui: 'GUI',
    api: 'API',
    sdk: 'SDK',
    operator: 'Plugin',
    system: 'System'
};

export function toHistoryRows(entries: ChangeLogEntryView[]): HistoryRow[] {
    return entries.map(toHistoryRow);
}

export function groupByDay(
    rows: HistoryRow[],
    now: Date
): Array<{ day: string; rows: HistoryRow[] }> {
    const groups: Array<{ day: string; rows: HistoryRow[] }> = [];
    for (const row of rows) {
        const day = dayLabel(row.createdAt, now);
        const lastGroup = groups.at(-1);
        if (lastGroup?.day === day) {
            lastGroup.rows.push(row);
        } else {
            groups.push({ day, rows: [row] });
        }
    }
    return groups;
}

export function formatRelativeTime(date: Date, now: Date): string {
    const seconds = Math.floor((now.getTime() - date.getTime()) / 1000);
    if (seconds < SECONDS_PER_MINUTE) return 'now';
    if (seconds < SECONDS_PER_HOUR) return `${Math.floor(seconds / SECONDS_PER_MINUTE)} min`;
    if (seconds < SECONDS_PER_DAY) return `${Math.floor(seconds / SECONDS_PER_HOUR)} h`;
    return `${Math.floor(seconds / SECONDS_PER_DAY)} d`;
}

function toHistoryRow(entry: ChangeLogEntryView): HistoryRow {
    const [firstActionType] = entry.action_types;
    const common = {
        actionId: entry.entry_id,
        createdAt: entry.created_at,
        actor: toActor(entry),
        hasNetChange: entry.has_net_change,
        records: entry.records.map((record) => ({
            title: recordTitle(record),
            verb: recordVerb(record, firstActionType)
        }))
    };
    if (entry.records.length !== 1) {
        return { ...common, ...multiRecordFields(entry) };
    }
    const record = entry.records[0];
    const rowFields = {
        ...common,
        title: recordTitle(record),
        labelName: record.after_label_name ?? record.before_label_name,
        annotationId: record.entity_type === 'annotation' ? record.entity_id : null,
        subtitle: null
    };
    if (!entry.has_net_change) {
        return { ...rowFields, ...NO_NET_CHANGE_FIELDS };
    }
    const isUpdate = record.op === 'update';
    const actionTypes = new Set(entry.action_types);
    const hasGeometryUpdate = isUpdate && actionTypes.has(GEOMETRY_UPDATE);
    const shapeDiff = hasGeometryUpdate ? toShapeDiff(record) : null;
    return {
        ...rowFields,
        verb: isUpdate
            ? joinedVerbs(record, entry.action_types)
            : recordVerb(record, firstActionType),
        diffs: isUpdate ? fieldDiffs(record, actionTypes) : [],
        shapeChanged: hasGeometryUpdate && shapeDiff === null,
        shapeDiff,
        ghost: toGhost(record)
    };
}

// The verb of each action type once, oldest first: "moved · class".
function joinedVerbs(record: ChangeRecordView, actionTypes: string[]): string {
    const verbs = actionTypes.map((actionType) => recordVerb(record, actionType));
    return [...new Set(verbs)].join(VERB_SEPARATOR);
}

function multiRecordFields(entry: ChangeLogEntryView) {
    const first = entry.records[0];
    const entityName = first?.entity_type === 'caption' ? 'captions' : 'annotations';
    const labelNames = entry.records
        .map((record) => record.after_label_name ?? record.before_label_name)
        .filter((name): name is string => name !== null);
    const uniqueLabelNames = [...new Set(labelNames)];
    return {
        title: `${entry.records.length} ${entityName}`,
        labelName: null,
        annotationId: null,
        verb: first ? recordVerb(first, entry.action_types[0]) : entry.action_types[0],
        subtitle: uniqueLabelNames.length > 0 ? uniqueLabelNames.join(', ') : null,
        diffs: [],
        shapeChanged: false,
        shapeDiff: null,
        ghost: null
    };
}

function recordVerb(record: ChangeRecordView, actionType: string): string {
    const opVerb = VERB_BY_OP[record.op];
    if (opVerb) return opVerb;
    if (actionType === GEOMETRY_UPDATE) {
        return isShapeType(record.after ?? record.before) ? 'reshaped' : 'moved';
    }
    return VERB_BY_ACTION_TYPE[actionType] ?? actionType;
}

function recordTitle(record: ChangeRecordView): string {
    if (record.entity_type === 'caption') {
        return captionExcerpt(String((record.after ?? record.before)?.text ?? ''));
    }
    const { before_label_name: before, after_label_name: after } = record;
    if (record.op === 'update' && before && after && before !== after) {
        return `${before} → ${after}`;
    }
    return after ?? before ?? 'annotation';
}

function captionExcerpt(text: string): string {
    if (text.length <= CAPTION_TITLE_LENGTH) return text;
    return `${text.slice(0, CAPTION_TITLE_LENGTH)}…`;
}

function fieldDiffs(record: ChangeRecordView, actionTypes: ReadonlySet<string>): FieldDiff[] {
    const diffs = [...actionTypes].flatMap((actionType) => fieldDiffsOfType(record, actionType));
    const uniqueByField = new Map(diffs.map((diff) => [diff.field, diff]));
    return [...uniqueByField.values()];
}

function fieldDiffsOfType(record: ChangeRecordView, actionType: string): FieldDiff[] {
    if (actionType === 'annotation.update_label') {
        return labelDiff(record);
    }
    if (actionType === 'annotation.update_temporal_span') {
        return snapshotDiffs(record, SPAN_FIELDS);
    }
    if (actionType === 'caption.update') {
        return snapshotDiffs(record, ['text']);
    }
    return [];
}

function labelDiff(record: ChangeRecordView): FieldDiff[] {
    const before = record.before_label_name ?? '';
    const after = record.after_label_name ?? '';
    return before === after ? [] : [{ field: 'class', before, after }];
}

function snapshotDiffs(record: ChangeRecordView, fields: string[]): FieldDiff[] {
    const diffs: FieldDiff[] = [];
    for (const field of fields) {
        const before = record.before?.[field];
        const after = record.after?.[field];
        if (before === after) continue;
        diffs.push({ field, before: formatValue(before), after: formatValue(after) });
    }
    return diffs;
}

function formatValue(value: unknown): string {
    return value === undefined || value === null ? '' : String(value);
}

function isShapeType(snapshot: Snapshot | null): boolean {
    return SHAPE_TYPES.has(String(snapshot?.annotation_type));
}

function toShapeDiff(
    record: ChangeRecordView
): { before: HistoryShape; after: HistoryShape } | null {
    const before = toShape(record.before);
    const after = toShape(record.after);
    return before && after ? { before, after } : null;
}

function toGhost(record: ChangeRecordView): HistoryGhost | null {
    if (record.entity_type !== 'annotation') return null;
    const isCreate = record.op === 'create';
    const shape = toShape(isCreate ? record.after : record.before);
    return shape ? { ...shape, isCreate } : null;
}

function toShape(snapshot: Snapshot | null): HistoryShape | null {
    if (snapshot?.annotation_type === 'polygon' && Array.isArray(snapshot.polygons)) {
        return { kind: 'polygon', polygons: snapshot.polygons as Array<Array<[number, number]>> };
    }
    if (snapshot?.annotation_type !== 'object_detection') return null;
    const [x, y, width, height] = BOX_FIELDS.map((field) => snapshot[field]);
    if (![x, y, width, height].every((value) => typeof value === 'number')) return null;
    return {
        kind: 'box',
        x: x as number,
        y: y as number,
        width: width as number,
        height: height as number
    };
}

function toActor(entry: ChangeLogEntryView): HistoryActor {
    if (entry.source !== 'ui') {
        return { kind: 'source', label: SOURCE_LABELS[entry.source] };
    }
    // The backend sends no email for the local user of a server without login.
    if (!entry.actor_email) {
        return { kind: 'user', name: 'You', initials: 'Y' };
    }
    const initials = entry.actor_email.split('@')[0].slice(0, 2).toUpperCase();
    return { kind: 'user', name: entry.actor_email, initials };
}

function dayLabel(date: Date, now: Date): string {
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    if (isSameDay(date, now)) return 'Today';
    if (isSameDay(date, yesterday)) return 'Yesterday';
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function isSameDay(left: Date, right: Date): boolean {
    return left.toDateString() === right.toDateString();
}

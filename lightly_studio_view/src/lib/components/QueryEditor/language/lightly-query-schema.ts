/** Schema describing the LightlyQuery language surface area.
 *
 * The Langium grammar in `lightly-query.langium` accepts unqualified field
 * names. Their meaning depends on the surrounding scope:
 *  - top-level: image fields, or video fields when the query starts with `video:`
 *  - inside `object_detection(...)`: object detection fields
 *  - inside `classification(...)`: classification fields
 *  - inside `segmentation_mask(...)`: segmentation mask fields
 *
 * Mirroring the field tables here lets the Monaco hover and completion
 * providers attach human-friendly documentation without re-parsing the
 * grammar at runtime. Keep both in sync when the grammar changes. */

import type { FieldDoc, KeywordDoc, Scope, ScopeDoc } from './types';

const classificationFields: FieldDoc[] = [
    {
        name: 'class_name',
        type: 'string',
        description: 'Annotation class of the classification.'
    },
    {
        name: 'source',
        type: 'string',
        description: 'Annotation source.'
    },
    {
        name: 'confidence',
        type: 'float',
        description: 'Classification confidence score.'
    }
];

export const SCOPES: Record<Scope, ScopeDoc> = {
    sample_evaluation: {
        scope: 'sample_evaluation',
        title: 'Sample evaluation',
        description: 'Metrics for a sample in the selected evaluation run.',
        fields: [
            {
                name: 'name',
                type: 'string',
                description: 'Evaluation run name. Start with name = "run-name".'
            },
            {
                name: 'tp',
                insertText: '"tp"',
                type: 'float',
                description: 'True positive metric in the selected run.'
            },
            {
                name: 'fp',
                insertText: '"fp"',
                type: 'float',
                description: 'False positive metric in the selected run.'
            },
            {
                name: 'fn',
                insertText: '"fn"',
                type: 'float',
                description: 'False negative metric in the selected run.'
            },
            {
                name: 'disagreement',
                insertText: '"disagreement"',
                type: 'float',
                description: 'Classification disagreement score in the selected run.'
            },
            {
                name: 'miou',
                insertText: '"miou"',
                type: 'float',
                description:
                    'Mean intersection over union for semantic segmentation in the selected run.'
            }
        ]
    },
    image: {
        scope: 'image',
        title: 'Image',
        description: 'Top-level image scope. Unqualified field names refer to image fields.',
        fields: [
            { name: 'width', type: 'int', description: 'Image width in pixels.' },
            { name: 'height', type: 'int', description: 'Image height in pixels.' },
            { name: 'file_name', type: 'string', description: 'Image file name.' },
            {
                name: 'file_path_abs',
                type: 'string',
                description: 'Absolute path to the image on disk.'
            },
            {
                name: 'created_at',
                type: 'datetime',
                description: 'When the image was created (ISO-8601 string).'
            }
        ]
    },
    frame: {
        scope: 'frame',
        title: 'Frame',
        description: 'A single frame of the video.',
        fields: [
            {
                name: 'frame_timestamp_s',
                type: 'float',
                description: 'Frame presentation timestamp in seconds on the video timeline.'
            },
            { name: 'frame_number', type: 'int', description: 'Frame index in the video.' },
            {
                name: 'frame_timestamp_pts',
                type: 'int',
                description: 'Frame presentation timestamp in stream time base units.'
            },
            {
                name: 'rotation_deg',
                type: 'int',
                description: 'Frame rotation in degrees: 0, 90, 180, or 270.'
            }
        ]
    },
    event: {
        scope: 'event',
        title: 'Event',
        description: 'A temporal classification annotation on a video.',
        fields: [
            ...classificationFields,
            {
                name: 'start_time_s',
                type: 'float',
                description: 'Event start in seconds from the start of the video.'
            },
            {
                name: 'end_time_s',
                type: 'float',
                description: 'Event end in seconds from the start of the video.'
            }
        ]
    },
    video: {
        scope: 'video',
        title: 'Video',
        description: 'Video scope. Reached by prefixing the query with `video:`.',
        fields: [
            { name: 'width', type: 'int', description: 'Video frame width in pixels.' },
            { name: 'height', type: 'int', description: 'Video frame height in pixels.' },
            {
                name: 'fps',
                type: 'float',
                description: 'Frames per second.'
            },
            { name: 'duration_s', type: 'float', description: 'Duration in seconds.' },
            { name: 'file_name', type: 'string', description: 'Video file name.' },
            {
                name: 'file_path_abs',
                type: 'string',
                description: 'Absolute path to the video on disk.'
            },
            {
                name: 'created_at',
                type: 'datetime',
                description: 'When the video was created (ISO-8601 string).'
            }
        ]
    },
    object_detection: {
        scope: 'object_detection',
        title: 'ObjectDetection',
        description: 'Object detection on a sample. Used inside `object_detection(...)`.',
        fields: [
            {
                name: 'class_name',
                type: 'string',
                description: 'Annotation class of the detection.'
            },
            {
                name: 'source',
                type: 'string',
                description: 'Annotation source.'
            },
            {
                name: 'confidence',
                type: 'float',
                description: 'Detection confidence score.'
            },
            { name: 'x', type: 'int', description: 'Top-left X coordinate of the bounding box.' },
            { name: 'y', type: 'int', description: 'Top-left Y coordinate of the bounding box.' },
            { name: 'width', type: 'int', description: 'Bounding box width in pixels.' },
            { name: 'height', type: 'int', description: 'Bounding box height in pixels.' }
        ]
    },
    classification: {
        scope: 'classification',
        title: 'Classification',
        description: 'Classification annotation on a sample. Used inside `classification(...)`.',
        fields: classificationFields
    },
    segmentation_mask: {
        scope: 'segmentation_mask',
        title: 'SegmentationMask',
        description:
            'Segmentation mask annotation on a sample. Used inside `segmentation_mask(...)`.',
        fields: [
            {
                name: 'class_name',
                type: 'string',
                description: 'Annotation class of the segmentation mask.'
            },
            {
                name: 'source',
                type: 'string',
                description: 'Annotation source.'
            },
            {
                name: 'confidence',
                type: 'float',
                description: 'Segmentation confidence score.'
            },
            { name: 'x', type: 'int', description: 'Top-left X coordinate of the mask bounds.' },
            { name: 'y', type: 'int', description: 'Top-left Y coordinate of the mask bounds.' },
            { name: 'width', type: 'int', description: 'Mask width in pixels.' },
            { name: 'height', type: 'int', description: 'Mask height in pixels.' }
        ]
    }
};

export const BOOLEAN_KEYWORDS: KeywordDoc[] = [
    { name: 'true', description: 'Boolean true. Use with `=` or `!=` on sample metadata.' },
    { name: 'false', description: 'Boolean false. Use with `=` or `!=` on sample metadata.' }
];

export const VIDEO_KEYWORDS: KeywordDoc[] = [
    {
        name: 'frame',
        description: 'Match a video if at least one frame satisfies the expression.',
        insertText: 'frame(object_detection(class_name = "${1:person}"))'
    },
    {
        name: 'event',
        description: 'Match a video if at least one temporal event satisfies the expression.',
        insertText: 'event(class_name = "${1:...}")'
    }
];

export const TOP_LEVEL_KEYWORDS: KeywordDoc[] = [
    {
        name: 'sample_evaluation',
        description:
            'Filter samples evaluated by a named run. All metric names require single or double quotes, including "tp", "fp", "fn", "disagreement", and "miou". Use numeric comparisons and AND/OR/NOT. Missing metrics do not match comparisons, including !=. Inner NOT still requires membership in the run.',
        insertText: 'sample_evaluation(name = "${1:run-name}" AND "${2:tp}" >= ${3:1})'
    },
    {
        name: 'metadata',
        description:
            'Sample metadata at a quoted path, e.g. `metadata["camera"] = "front"` or `metadata["odometry.acc[1]"] < -0.2`. ' +
            'Numbers support `=`, `!=`, `<`, `<=`, `>`, and `>=`. Strings and booleans support `=` and `!=`. ' +
            'Missing paths, null, and values of another type do not match, including for `!=`. ' +
            '`NOT metadata["camera"] = "front"` also matches missing paths, null, and values of another type.',
        insertText: 'metadata["${1:path}"]'
    },
    { name: 'AND', description: 'Boolean AND. Combines two conditions.' },
    { name: 'OR', description: 'Boolean OR.' },
    { name: 'NOT', description: 'Boolean NOT.' },
    { name: 'IN', description: 'Membership operator. Used as `"tag" IN tags`.' },
    {
        name: 'tags',
        description: 'The set of tags attached to the current sample. Use with `IN`.'
    },
    {
        name: 'video:',
        description:
            'Switch the top-level scope from image to video. Must appear at the start of the query.',
        insertText: 'video:'
    },
    {
        name: 'object_detection',
        description: 'Match an object detection.',
        insertText: 'object_detection(class_name = "${1:...}")'
    },
    {
        name: 'classification',
        description:
            'Match an image, frame, or whole-video classification. Use event(...) for temporal events.',
        insertText: 'classification(class_name = "${1:...}")'
    },
    {
        name: 'segmentation_mask',
        description: 'Match a segmentation mask annotation.',
        insertText: 'segmentation_mask(class_name = "${1:...}")'
    }
];

export function findFieldInScope(scope: Scope, name: string): FieldDoc | undefined {
    return SCOPES[scope].fields.find((f) => f.name === name || f.insertText === name);
}

export function findKeyword(name: string): KeywordDoc | undefined {
    return [...TOP_LEVEL_KEYWORDS, ...VIDEO_KEYWORDS, ...BOOLEAN_KEYWORDS].find(
        (k) => k.name.toLowerCase() === name.toLowerCase()
    );
}
export { detectScopeAt } from './detectScopeAt';

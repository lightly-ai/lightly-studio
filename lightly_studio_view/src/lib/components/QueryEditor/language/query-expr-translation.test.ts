import { describe, it, expect } from 'vitest';
import {
    EmptyFileSystem,
    createDefaultCoreModule,
    createDefaultSharedCoreModule,
    inject
} from 'langium';
import type { LangiumParser } from 'langium';
import { parseLightlyQuery } from './query-expr-translation.js';
import {
    LightlyQueryGeneratedModule,
    LightlyQueryGeneratedSharedModule
} from './generated/module.js';
import type {
    QueryExpr,
    StringExpr,
    IntegerExpr,
    DatetimeExpr,
    TagsContainsExpr,
    ObjectDetectionMatchExpr,
    ClassificationMatchExpr,
    SegmentationMaskMatchExpr,
    AndExpr,
    OrExpr,
    NotExpr
} from '#lib/api/lightly_studio_local/index.ts';

function createParser(): LangiumParser {
    const shared = inject(
        createDefaultSharedCoreModule(EmptyFileSystem),
        LightlyQueryGeneratedSharedModule
    );
    const lightlyQuery = inject(createDefaultCoreModule({ shared }), LightlyQueryGeneratedModule);
    shared.ServiceRegistry.register(lightlyQuery);
    return lightlyQuery.parser.LangiumParser;
}

const parser = createParser();

it.each(['object_detection', 'classification', 'segmentation_mask'])(
    'translates %s without a condition',
    (name) => {
        expect(parseLightlyQuery(parser, `${name}()`)).toEqual({
            status: 'ok',
            queryExpr: { match_expr: { type: `${name}_match_expr` } }
        });
    }
);

it.each(['=', '!=', '<', '<=', '>', '>='])('translates fps %s 29.97', (operator) => {
    expect(parseLightlyQuery(parser, `video: fps ${operator} 29.97`)).toEqual({
        status: 'ok',
        queryExpr: {
            match_expr: {
                type: 'ordinal_float_expr',
                field: { table: 'video', name: 'fps' },
                operator: operator === '=' ? '==' : operator,
                value: 29.97
            }
        }
    });
});

it('translates all event criteria under one video event match', () => {
    const result = parseLightlyQuery(
        parser,
        'event(class_name = "run" AND start_time_s < 5)',
        'video'
    );
    const run = str('event', 'class_name', '==', 'run');
    const early = float('event', 'start_time_s', '<', 5);
    expect(result).toEqual({
        status: 'ok',
        queryExpr: query({ type: 'video_event_match_expr', subexpr: and(run, early) })
    });
});

it.each([
    'event(start_time_s < 5)',
    'video: classification(start_time_s < 5)',
    'video: event(width > 10)',
    'video: event(classification(class_name = "run"))'
])('rejects misplaced event syntax in %s', (source) => {
    expect(parseLightlyQuery(parser, source).status).toBe('error');
});

it('rejects an event timestamp that overflows', () => {
    const source = `video: event(end_time_s < ${'9'.repeat(400)})`;
    expect(parseLightlyQuery(parser, source).status).toBe('error');
});

it('keeps same-frame criteria together and separate frame searches independent', () => {
    const car = 'object_detection(class_name = "car")';
    const person = 'object_detection(class_name = "person")';
    const match = (value: string) =>
        objectDetection(str('object_detection', 'class_name', '==', value));
    expect(parseLightlyQuery(parser, `video: frame(${car} AND ${person})`)).toEqual({
        status: 'ok',
        queryExpr: query(frame(and(match('car'), match('person'))))
    });
    expect(parseLightlyQuery(parser, `frame(${car}) AND frame(${person})`, 'video')).toEqual({
        status: 'ok',
        queryExpr: query(and(frame(match('car')), frame(match('person'))))
    });
});

it.each([
    ['0', 'ok'],
    ['9'.repeat(400), 'error']
])('translates frame timestamp %s with status %s', (timestamp, status) => {
    const source = `video: frame(frame_timestamp_s = ${timestamp})`;
    expect(parseLightlyQuery(parser, source).status).toBe(status);
});

it('translates frame time with nested boolean and annotation conditions', () => {
    const result = parseLightlyQuery(
        parser,
        'video: frame(frame_timestamp_s <= 1.25 AND NOT (classification(class_name = "night") OR segmentation_mask(source = "model")))'
    );
    const timestamp = float('video_frame', 'frame_timestamp_s', '<=', 1.25);
    const night = classification(str('classification', 'class_name', '==', 'night'));
    const model = segmentationMask(str('segmentation_mask', 'source', '==', 'model'));
    expect(result).toEqual({
        status: 'ok',
        queryExpr: query(frame(and(timestamp, not(or(night, model)))))
    });
});

it('translates integer frame fields and frame tags', () => {
    const result = parseLightlyQuery(
        parser,
        'video: frame(frame_number >= 10 AND frame_timestamp_pts < 3000 AND rotation_deg = 90 AND "blurry" IN tags)'
    );
    expect(result).toEqual({
        status: 'ok',
        queryExpr: query(
            frame(
                and(
                    int('video_frame', 'frame_number', '>=', 10),
                    int('video_frame', 'frame_timestamp_pts', '<', 3000),
                    int('video_frame', 'rotation_deg', '==', 90),
                    tagsContains('video_frame', 'blurry')
                )
            )
        )
    });
});

it.each([
    'frame(frame_timestamp_s = 0)',
    'video: frame_timestamp_s > 1',
    'video: frame_number > 1',
    'video: frame(frame_number > 1.5)',
    'video: frame(frame_number > 99999999999999999999)',
    'video: frame(created_at > "2025-01-01")',
    'video: frame(fps = 30)',
    'video: frame(NOT event(start_time_s < 5))',
    'video: frame(frame(frame_timestamp_s > 0))',
    'video: frame(object_detection(frame_timestamp_s > 0))'
])('rejects invalid frame syntax in %s', (source) => {
    expect(parseLightlyQuery(parser, source).status).toBe('error');
});

describe('collection query scope', () => {
    it.each(['', ' \n\t ', '# width > 100', '# first\r\n# second\r\n'])(
        'treats a document without an expression as empty: %s',
        (source) => {
            expect(parseLightlyQuery(parser, source)).toEqual({ status: 'empty' });
            expect(parseLightlyQuery(parser, source, 'image')).toEqual({ status: 'empty' });
            expect(parseLightlyQuery(parser, source, 'video')).toEqual({ status: 'empty' });
            expect(parseLightlyQuery(parser, `video: ${source}`, 'video')).toEqual({
                status: 'empty'
            });
        }
    );

    it.each([
        'width > 100',
        '# video: is optional\nduration_s > 10',
        '# comment\nduration_s > 10 AND fps = 30',
        'NOT classification(class_name = "outdoor")',
        '"reviewed" IN tags AND metadata["score"] > 0.5',
        'file_name = "sample#1.mp4" # trailing comment',
        'file_name = "video: clip.mp4"'
    ])('infers video scope without changing the expression: %s', (source) => {
        const explicit = parseLightlyQuery(parser, `video: ${source}`);
        expect(explicit.status).toBe('ok');
        expect(parseLightlyQuery(parser, source, 'video')).toEqual(explicit);
    });

    it('reports lexer errors at the visible line and column', () => {
        const result = parseLightlyQuery(parser, '# comment\nduration_s > @', 'video');
        expect(result).toMatchObject({
            status: 'error',
            errors: [expect.objectContaining({ line: 2, column: 14 }), expect.anything()]
        });
    });

    it.each([
        ['image', 'video: # no conditions'],
        ['image', '# comment\nvideo: duration_s > 10']
    ] as const)('rejects an incompatible query for %s collections: %s', (sampleType, source) => {
        expect(parseLightlyQuery(parser, source, sampleType).status).toBe('error');
    });

    it.each([
        ['video', '# comment\nvideo: duration_s > 10 AND fps = 30'],
        ['video', 'video: "reviewed" IN tags AND metadata["score"] > 0.5'],
        ['video', 'created_at = "2025-01-01"'],
        ['image', 'width > 100']
    ] as const)('accepts a query for %s collections: %s', (sampleType, source) => {
        expect(parseLightlyQuery(parser, source, sampleType).status).toBe('ok');
    });
});

describe('parseLightlyQuery error handling', () => {
    it('returns an error result when the parser reports errors', () => {
        const result = parseLightlyQuery(parser, '@');

        expect(result.status).toBe('error');
        if (result.status !== 'error') return;
        expect(result.errors).toHaveLength(1);
        expect(result.errors[0].message).toMatch(/unexpected character/);
    });

    const PARSE_FAILURE_CASES: Array<{ name: string; source: string }> = [
        { name: 'comment after an incomplete expression', source: 'width > # 100' },
        { name: 'unknown field', source: 'x = 1' },
        { name: 'metric outside evaluation', source: 'custom_score > 0' },
        { name: 'double equals operator', source: 'height == 400' },
        { name: 'unterminated string literal', source: 'file_name = "cat' },
        { name: 'unmatched opening paren', source: '(height > 400' },
        { name: 'unmatched closing paren', source: 'height > 400)' },
        { name: 'trailing boolean operator', source: 'height > 400 AND' },
        { name: 'missing right-hand side', source: 'height >' },
        { name: 'string compared to int field', source: 'height = "tall"' },
        { name: 'incomplete detection condition', source: 'object_detection(class_name =)' },
        { name: 'obj detection unknown field', source: 'object_detection(file_name = "a.jpg")' },
        { name: 'frame without a condition', source: 'video: frame()' },
        { name: 'event without a condition', source: 'video: event()' },
        {
            name: 'segmentation unknown field',
            source: 'segmentation_mask(file_name = "a.jpg")'
        },
        { name: 'classification unknown field', source: 'classification(x = 0)' },
        { name: 'wrong in operator use', source: '"jpg" IN file_name' },
        { name: 'stray punctuation', source: '@@@' }
    ];

    it.each(PARSE_FAILURE_CASES)('reports errors for $name', ({ source }) => {
        const result = parseLightlyQuery(parser, source);
        expect(result.status).toBe('error');
    });

    it('returns an error result for an invalid datetime literal', () => {
        const result = parseLightlyQuery(parser, 'created_at = "not-a-date"');

        expect(result).toEqual({
            status: 'error',
            errors: [{ message: 'Invalid datetime literal: not-a-date' }]
        });
    });
});

/*
 * Helper functions to construct expected QueryExpr shapes, followed by tests cases.
 */

type MatchExpr = QueryExpr['match_expr'];
type OrdOp = IntegerExpr['operator'];
type EqOp = StringExpr['operator'];

const int = (table: string, name: string, operator: OrdOp, value: number): MatchExpr => ({
    type: 'integer_expr',
    field: { table, name },
    operator,
    value
});

const float = (table: string, name: string, operator: OrdOp, value: number): MatchExpr => ({
    type: 'ordinal_float_expr',
    field: { table, name },
    operator,
    value
});

const str = (table: string, name: string, operator: EqOp, value: string): MatchExpr => ({
    type: 'string_expr',
    field: { table, name },
    operator,
    value
});

const dt = (table: string, name: string, operator: OrdOp, iso: string): MatchExpr => ({
    type: 'datetime_expr',
    field: { table, name },
    operator,
    value: new Date(iso) as unknown as DatetimeExpr['value']
});

const tagsContains = (table: string, tag: string): MatchExpr =>
    ({
        type: 'tags_contains_expr',
        field: { table, name: 'tags' },
        tag_name: tag
    }) satisfies TagsContainsExpr & { type: 'tags_contains_expr' };

const frame = (subexpr: MatchExpr): MatchExpr => ({ type: 'video_frame_match_expr', subexpr });

const objectDetection = (subexpr: MatchExpr): MatchExpr =>
    ({
        type: 'object_detection_match_expr',
        subexpr
    }) satisfies ObjectDetectionMatchExpr & { type: 'object_detection_match_expr' };

const classification = (subexpr: MatchExpr): MatchExpr =>
    ({
        type: 'classification_match_expr',
        subexpr
    }) satisfies ClassificationMatchExpr & { type: 'classification_match_expr' };

const segmentationMask = (subexpr: MatchExpr): MatchExpr =>
    ({
        type: 'segmentation_mask_match_expr',
        subexpr
    }) satisfies SegmentationMaskMatchExpr & { type: 'segmentation_mask_match_expr' };

const and = (...children: MatchExpr[]): MatchExpr =>
    ({
        type: 'and',
        children
    }) satisfies AndExpr & { type: 'and' };

const or = (...children: MatchExpr[]): MatchExpr =>
    ({
        type: 'or',
        children
    }) satisfies OrExpr & { type: 'or' };

const not = (child: MatchExpr): MatchExpr =>
    ({
        type: 'not',
        child
    }) satisfies NotExpr & { type: 'not' };

const query = (match_expr: MatchExpr): QueryExpr => ({ match_expr });

interface TranslationTestCase {
    name: string;
    source: string;
    expected: QueryExpr;
}

const TRANSLATION_TEST_CASES: TranslationTestCase[] = [
    {
        name: 'classification without a detection',
        source: 'NOT object_detection( ) AND classification()',
        expected: query(
            and(not({ type: 'object_detection_match_expr' }), { type: 'classification_match_expr' })
        )
    },
    {
        name: 'video with a detection on any frame',
        source: 'video: frame(object_detection())',
        expected: query(frame({ type: 'object_detection_match_expr' }))
    },
    /* Image table fields */
    {
        name: 'image height greater than',
        source: 'height > 400',
        expected: query(int('image', 'height', '>', 400))
    },
    {
        name: 'image width greater than or equal',
        source: 'width >= 640',
        expected: query(int('image', 'width', '>=', 640))
    },
    {
        name: 'image file name equality',
        source: 'file_name = "cat.jpg"',
        expected: query(str('image', 'file_name', '==', 'cat.jpg'))
    },
    {
        name: 'image absolute path inequality',
        source: 'file_path_abs != "/datasets/cats/cat-001.jpg"',
        expected: query(str('image', 'file_path_abs', '!=', '/datasets/cats/cat-001.jpg'))
    },
    {
        name: 'image creation time less than or equal',
        source: 'created_at <= "2026-04-28T12:30:00+02:00"',
        expected: query(dt('image', 'created_at', '<=', '2026-04-28T12:30:00+02:00'))
    },
    {
        name: 'video creation time greater than',
        source: 'video: created_at > "2025-01-01T00:00:00Z"',
        expected: query(dt('video', 'created_at', '>', '2025-01-01T00:00:00Z'))
    },

    /* Tags expression */
    {
        name: 'tag in expression',
        source: '"training" IN tags',
        expected: query(tagsContains('image', 'training'))
    },

    /* Object detection expression */
    {
        name: 'object detection class_name',
        source: 'object_detection(class_name = "cat")',
        expected: query(objectDetection(str('object_detection', 'class_name', '==', 'cat')))
    },
    {
        name: 'object detection x inequality',
        source: 'object_detection(x != 0)',
        expected: query(objectDetection(int('object_detection', 'x', '!=', 0)))
    },
    {
        name: 'object detection y less than',
        source: 'object_detection(y < 200)',
        expected: query(objectDetection(int('object_detection', 'y', '<', 200)))
    },
    {
        name: 'object detection width greater than',
        source: 'object_detection(width > 80)',
        expected: query(objectDetection(int('object_detection', 'width', '>', 80)))
    },
    {
        name: 'object detection height less than or equal',
        source: 'object_detection(height <= 120)',
        expected: query(objectDetection(int('object_detection', 'height', '<=', 120)))
    },
    {
        name: 'object detection confidence greater than',
        source: 'object_detection(confidence > 0.5)',
        expected: query(objectDetection(float('object_detection', 'confidence', '>', 0.5)))
    },
    {
        name: 'object detection annotation source equality',
        source: 'object_detection(source = "predictions")',
        expected: query(objectDetection(str('object_detection', 'source', '==', 'predictions')))
    },

    /* Classification expression */
    {
        name: 'classification class_name',
        source: 'classification(class_name = "cat")',
        expected: query(classification(str('classification', 'class_name', '==', 'cat')))
    },
    {
        name: 'classification annotation source equality',
        source: 'classification(source = "ground_truth")',
        expected: query(classification(str('classification', 'source', '==', 'ground_truth')))
    },
    {
        name: 'classification confidence greater than',
        source: 'classification(confidence > 0.9)',
        expected: query(classification(float('classification', 'confidence', '>', 0.9)))
    },
    {
        name: 'segmentation class_name',
        source: 'segmentation_mask(class_name = "cat")',
        expected: query(segmentationMask(str('segmentation_mask', 'class_name', '==', 'cat')))
    },
    {
        name: 'segmentation confidence greater than',
        source: 'segmentation_mask(confidence > 0.9)',
        expected: query(segmentationMask(float('segmentation_mask', 'confidence', '>', 0.9)))
    },
    {
        name: 'segmentation annotation source equality',
        source: 'segmentation_mask(source = "predictions")',
        expected: query(segmentationMask(str('segmentation_mask', 'source', '==', 'predictions')))
    },
    {
        name: 'segmentation x inequality',
        source: 'segmentation_mask(x != 0)',
        expected: query(segmentationMask(int('segmentation_mask', 'x', '!=', 0)))
    },
    {
        name: 'segmentation width greater than',
        source: 'segmentation_mask(width > 80)',
        expected: query(segmentationMask(int('segmentation_mask', 'width', '>', 80)))
    },

    /* Boolean operators */
    {
        name: 'boolean and',
        source: 'height > 400 AND width >= 640',
        expected: query(and(int('image', 'height', '>', 400), int('image', 'width', '>=', 640)))
    },
    {
        name: 'boolean or',
        source: 'file_name = "cat.jpg" OR file_name = "dog.jpg"',
        expected: query(
            or(
                str('image', 'file_name', '==', 'cat.jpg'),
                str('image', 'file_name', '==', 'dog.jpg')
            )
        )
    },
    {
        name: 'boolean not',
        source: 'NOT "rejected" IN tags',
        expected: query(not(tagsContains('image', 'rejected')))
    },
    {
        name: 'parenthesized precedence',
        source: '(height > 400 OR width > 640) AND "reviewed" IN tags',
        expected: query(
            and(
                or(int('image', 'height', '>', 400), int('image', 'width', '>', 640)),
                tagsContains('image', 'reviewed')
            )
        )
    },

    /* Boolean operators in subexpressions */
    {
        name: 'object detection boolean expression',
        source: 'object_detection(class_name = "cat" AND width >= 50 AND height >= 40)',
        expected: query(
            objectDetection(
                and(
                    str('object_detection', 'class_name', '==', 'cat'),
                    int('object_detection', 'width', '>=', 50),
                    int('object_detection', 'height', '>=', 40)
                )
            )
        )
    },
    {
        name: 'object detection alternatives',
        source: 'object_detection(class_name = "cat" OR class_name = "dog")',
        expected: query(
            objectDetection(
                or(
                    str('object_detection', 'class_name', '==', 'cat'),
                    str('object_detection', 'class_name', '==', 'dog')
                )
            )
        )
    },
    {
        name: 'object detection negation',
        source: 'object_detection(NOT class_name = "background")',
        expected: query(
            objectDetection(not(str('object_detection', 'class_name', '==', 'background')))
        )
    },
    {
        name: 'segmentation boolean expression',
        source: 'segmentation_mask(class_name = "cat" AND width >= 50 AND height >= 40)',
        expected: query(
            segmentationMask(
                and(
                    str('segmentation_mask', 'class_name', '==', 'cat'),
                    int('segmentation_mask', 'width', '>=', 50),
                    int('segmentation_mask', 'height', '>=', 40)
                )
            )
        )
    },

    /* Additional syntax features */
    {
        name: 'single quoted string',
        source: "file_name = 'frame-0001.jpg'",
        expected: query(str('image', 'file_name', '==', 'frame-0001.jpg'))
    },
    {
        name: 'trailing comment',
        source: 'height > 400 # high resolution image',
        expected: query(int('image', 'height', '>', 400))
    },
    {
        name: 'multiline whitespace',
        source: 'height > 400\nAND "reviewed" IN tags\nAND object_detection(class_name = "cat")',
        expected: query(
            and(
                int('image', 'height', '>', 400),
                tagsContains('image', 'reviewed'),
                objectDetection(str('object_detection', 'class_name', '==', 'cat'))
            )
        )
    },

    /* Video queries */
    {
        name: 'video height greater than',
        source: 'video:height > 720',
        expected: query(int('video', 'height', '>', 720))
    },

    /* Complex queries */
    {
        name: 'complex reviewed large cat image',
        source: 'height > 400 AND width >= 640 AND "reviewed" IN tags AND object_detection(class_name = "cat" AND width > 80 AND height > 80)',
        expected: query(
            and(
                int('image', 'height', '>', 400),
                int('image', 'width', '>=', 640),
                tagsContains('image', 'reviewed'),
                objectDetection(
                    and(
                        str('object_detection', 'class_name', '==', 'cat'),
                        int('object_detection', 'width', '>', 80),
                        int('object_detection', 'height', '>', 80)
                    )
                )
            )
        )
    },
    {
        name: 'complex dataset curation query',
        source: '(file_path_abs != "/datasets/archive/bad.jpg" AND created_at >= "2025-01-01T00:00:00Z") AND ("training" IN tags OR "validation" IN tags) AND object_detection((class_name = "cat" OR class_name = "dog") AND NOT (x < 5 OR y < 5))',
        expected: query(
            and(
                and(
                    str('image', 'file_path_abs', '!=', '/datasets/archive/bad.jpg'),
                    dt('image', 'created_at', '>=', '2025-01-01T00:00:00Z')
                ),
                or(tagsContains('image', 'training'), tagsContains('image', 'validation')),
                objectDetection(
                    and(
                        or(
                            str('object_detection', 'class_name', '==', 'cat'),
                            str('object_detection', 'class_name', '==', 'dog')
                        ),
                        not(
                            or(
                                int('object_detection', 'x', '<', 5),
                                int('object_detection', 'y', '<', 5)
                            )
                        )
                    )
                )
            )
        )
    }
];

describe('parseLightlyQuery translates example queries', () => {
    it.each(TRANSLATION_TEST_CASES)('$name', ({ source, expected }) => {
        const result = parseLightlyQuery(parser, source);
        expect(result).toEqual({ status: 'ok', queryExpr: expected });
    });
});

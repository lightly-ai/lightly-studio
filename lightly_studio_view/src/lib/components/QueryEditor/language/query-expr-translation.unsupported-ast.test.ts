import { describe, expect, it } from 'vitest';
import type { Expression, Query } from './generated/ast.js';
import { parseLightlyQuery } from './query-expr-translation.js';

/*
 * The grammar rejects these expressions, so the real parser cannot produce them. The tests pass
 * the syntax tree directly, to check that the translation fails with a clear message when the
 * grammar and the translation are out of sync.
 */

const node = (type: string, properties: object = {}) =>
    ({ $type: type, ...properties }) as unknown as Expression;

const text = node('StringLiteral', { value: 'text' });
const number = node('NumberLiteral', { value: 1 });
const field = (member: string) => node('FieldReference', { member });
const metadata = node('MetadataReference', { path: 'score' });
const compare = (left: Expression, operator: string, right: Expression) =>
    node('ComparisonExpression', { left, operator, right });
const call = (name: string, condition: Expression) =>
    node('FunctionCall', { name, args: [condition] });

const translate = (expression: Expression, isVideo = false) =>
    parseLightlyQuery(
        {
            parse: () => ({
                lexerErrors: [],
                parserErrors: [],
                value: { $type: 'Query', expression, isVideo } as Query
            })
        },
        ''
    );

describe('parseLightlyQuery with a syntax tree that the grammar rejects', () => {
    it.each([
        ['expression type', text, 'Unsupported expression type: StringLiteral'],
        ['function', call('keypoint', text), 'Unsupported function: keypoint'],
        [
            'boolean operator',
            node('BooleanExpression', { operator: 'XOR', children: [] }),
            'Unsupported boolean operator: XOR'
        ],
        [
            'left side of a comparison',
            compare(number, '=', number),
            'Unsupported expression: ComparisonExpression'
        ],
        [
            'equality operator',
            compare(field('file_name'), '<', text),
            'Unsupported equality operator: <'
        ],
        [
            'ordinal operator',
            compare(field('width'), '~', number),
            'Unsupported ordinal operator: ~'
        ],
        [
            'metadata value',
            compare(metadata, '=', field('width')),
            'Unsupported metadata value: FieldReference'
        ]
    ])('reports an unsupported %s', (_, expression, message) => {
        expect(translate(expression)).toEqual({ status: 'error', errors: [{ message }] });
    });

    it.each(['object_detection', 'segmentation_mask', 'classification'])(
        'reports a number compared to a text field in %s',
        (scope) => {
            expect(translate(call(scope, compare(field('class_name'), '=', number)))).toEqual({
                status: 'error',
                errors: [{ message: 'Unsupported comparison: class_name = NumberLiteral' }]
            });
        }
    );

    it.each(['object_detection', 'segmentation_mask'])(
        'reports text compared to a number field in %s',
        (scope) => {
            expect(translate(call(scope, compare(field('width'), '=', text)))).toEqual({
                status: 'error',
                errors: [{ message: 'Unsupported comparison: width = StringLiteral' }]
            });
        }
    );

    it.each([
        ['image', false],
        ['video', true]
    ])('reports a value of the wrong type for a field of the %s', (_, isVideo) => {
        expect(translate(compare(field('width'), '=', text), isVideo)).toEqual({
            status: 'error',
            errors: [{ message: 'Unsupported comparison: width = StringLiteral' }]
        });
        expect(translate(compare(field('file_name'), '=', number), isVideo)).toEqual({
            status: 'error',
            errors: [{ message: 'Unsupported comparison: file_name = NumberLiteral' }]
        });
    });
});

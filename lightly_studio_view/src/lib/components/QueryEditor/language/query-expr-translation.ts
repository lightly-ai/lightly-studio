// Shared contract for translating a parsed query into the backend QueryExpr.
// Both sides import this module so the request method and result shape stay
// in sync.
import type {
    EqualityComparisonOperator,
    OrdinalComparisonOperator,
    QueryExpr
} from '$lib/api/lightly_studio_local';
import {
    isBooleanExpression,
    isBooleanLiteral,
    isMetadataReference,
    isComparisonExpression,
    isFieldReference,
    isFrameIntFieldName,
    isFunctionCall,
    isSampleEvaluationQuery,
    isImageDateTimeFieldName,
    isImageIntFieldName,
    isImageStringFieldName,
    isNotExpression,
    isNumberLiteral,
    isObjectDetectionIntFieldName,
    isObjectDetectionStringFieldName,
    isObjectDetectionFloatFieldName,
    isClassificationFloatFieldName,
    isSegmentationMaskIntFieldName,
    isSegmentationMaskStringFieldName,
    isSegmentationMaskFloatFieldName,
    isStringLiteral,
    isTagInExpression,
    isVideoDateTimeFieldName,
    isVideoIntFieldName,
    isVideoOrdinalFloatFieldName,
    isVideoStringFieldName,
    type ComparisonExpression,
    type Expression,
    type Query
} from './generated/ast.js';
import { getQuerySource } from './getQuerySource';
import { getQueryScopeError } from './getQueryScopeError';
import { translateSampleEvaluation } from './sampleEvaluationQueryTranslation';

export interface QueryParseError {
    message: string;
    line?: number;
    column?: number;
}

export type QueryExprTranslationResult =
    | { status: 'ok'; queryExpr: QueryExpr }
    | { status: 'empty' }
    | { status: 'error'; errors: QueryParseError[] };

type QueryScope =
    | 'video_frame'
    | 'event'
    | 'image'
    | 'video'
    | 'object_detection'
    | 'classification'
    | 'segmentation_mask';

interface TranslationParser {
    parse: (value: string) => {
        lexerErrors: Array<{ message: string; line?: number; column?: number }>;
        parserErrors: Array<{ message: string; line?: number; column?: number }>;
        value: Query;
    };
}

export function parseLightlyQuery(
    parser: TranslationParser,
    value: string,
    sampleType?: 'image' | 'video'
): QueryExprTranslationResult {
    const { text, lineOffset } = getQuerySource(value, sampleType);
    const parseResult = parser.parse(text);
    const errors = [...parseResult.lexerErrors, ...parseResult.parserErrors];
    if (errors.length > 0) {
        return {
            status: 'error',
            errors: errors.map((error) => ({
                message: error.message,
                line: error.line === undefined ? undefined : Math.max(1, error.line - lineOffset),
                column: error.column
            }))
        };
    }

    try {
        const scopeError = getQueryScopeError(parseResult.value, sampleType);
        if (scopeError) throw new Error(scopeError);
        if (!parseResult.value.expression) return { status: 'empty' };
        return {
            status: 'ok',
            queryExpr: {
                match_expr: visit(parseResult.value.expression, getRootScope(parseResult.value))
            }
        };
    } catch (error) {
        return {
            status: 'error',
            errors: [{ message: toErrorMessage(error) }]
        };
    }
}

/**
 * Recursively visits the AST nodes of an expression and translates them into a
 * backend-compatible `QueryExpr` structure, scoped to the specified data table.
 *
 * @param expr The current AST expression node to translate.
 * @param table The context scope for field resolution.
 * @returns A structured object representation of the query expression.
 * @throws Error if an unsupported expression type is encountered.
 */
function visit(expr: Expression, table: QueryScope): QueryExpr['match_expr'] {
    if (isBooleanExpression(expr)) {
        return {
            type: toBooleanExprType(expr.operator),
            children: expr.children.map((child) => visit(child, table))
        };
    }
    if (isNotExpression(expr)) {
        return {
            type: 'not',
            child: visit(expr.expression, table)
        };
    }
    if (isComparisonExpression(expr)) {
        return visitComparisonExpression(expr, table);
    }
    if (isTagInExpression(expr)) {
        if (isStringLiteral(expr.tag_name)) {
            return {
                type: 'tags_contains_expr',
                field: { table, name: 'tags' },
                tag_name: expr.tag_name.value
            };
        }
        throw new Error(`Unsupported tag type: ${expr.tag_name}`);
    }
    if (isFunctionCall(expr)) {
        if (expr.name === 'frame') {
            return { type: 'video_frame_match_expr', subexpr: visit(expr.args[0], 'video_frame') };
        }
        if (expr.name === 'event') {
            return { type: 'video_event_match_expr', subexpr: visit(expr.args[0], 'event') };
        }
        const subTable = getFunctionScope(expr.name);
        const type = toAnnotationMatchExprType(subTable);
        const [condition] = expr.args;
        return condition ? { type, subexpr: visit(condition, subTable) } : { type };
    }
    if (isSampleEvaluationQuery(expr)) {
        return translateSampleEvaluation(expr);
    }
    throw new Error(`Unsupported expression type: ${expr.$type}`);
}

function visitComparisonExpression(
    expr: ComparisonExpression,
    table: QueryScope
): QueryExpr['match_expr'] {
    const left = expr.left;
    if (isMetadataReference(left)) {
        return visitMetadataComparison(expr);
    }
    if (!isFieldReference(left)) {
        throw new Error(`Unsupported expression: ${expr.$type}`);
    }

    let fieldName = left.member;
    const right = expr.right;
    if (isStringLiteral(right)) {
        switch (table) {
            case 'image':
                if (isImageStringFieldName(fieldName)) {
                    return {
                        type: 'string_expr',
                        field: { table, name: fieldName },
                        operator: toEqualityComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                if (isImageDateTimeFieldName(fieldName)) {
                    return {
                        type: 'datetime_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: parseDatetimeLiteral(right.value)
                    };
                }
                break;
            case 'video':
                if (isVideoStringFieldName(fieldName)) {
                    return {
                        type: 'string_expr',
                        field: { table, name: fieldName },
                        operator: toEqualityComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                if (isVideoDateTimeFieldName(fieldName)) {
                    return {
                        type: 'datetime_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: parseDatetimeLiteral(right.value)
                    };
                }
                break;
            case 'object_detection':
                if (isObjectDetectionStringFieldName(fieldName)) {
                    return {
                        type: 'string_expr',
                        field: { table, name: fieldName },
                        operator: toEqualityComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                break;
            case 'segmentation_mask':
                if (isSegmentationMaskStringFieldName(fieldName)) {
                    return {
                        type: 'string_expr',
                        field: { table, name: fieldName },
                        operator: toEqualityComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                break;
            case 'event':
            case 'classification':
                return {
                    type: 'string_expr',
                    field: { table, name: fieldName },
                    operator: toEqualityComparisonOperator(expr.operator),
                    value: right.value
                };
        }
    }

    if (isNumberLiteral(right)) {
        switch (table) {
            case 'image':
                if (isImageIntFieldName(fieldName)) {
                    return {
                        type: 'integer_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                break;
            case 'event':
            case 'video_frame':
            case 'video':
                if (table === 'video_frame' && isFrameIntFieldName(fieldName)) {
                    return {
                        type: 'integer_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                if (table !== 'video' || isVideoOrdinalFloatFieldName(fieldName)) {
                    if (!Number.isFinite(right.value)) {
                        throw new Error(`${fieldName} requires a finite number`);
                    }
                    return {
                        type: 'ordinal_float_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                if (isVideoIntFieldName(fieldName)) {
                    return {
                        type: 'integer_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                break;
            case 'object_detection':
                if (isObjectDetectionIntFieldName(fieldName)) {
                    return {
                        type: 'integer_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                if (isObjectDetectionFloatFieldName(fieldName)) {
                    return {
                        type: 'ordinal_float_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                break;
            case 'segmentation_mask':
                if (isSegmentationMaskIntFieldName(fieldName)) {
                    return {
                        type: 'integer_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                if (isSegmentationMaskFloatFieldName(fieldName)) {
                    return {
                        type: 'ordinal_float_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                break;
            case 'classification':
                if (isClassificationFloatFieldName(fieldName)) {
                    return {
                        type: 'ordinal_float_expr',
                        field: { table, name: fieldName },
                        operator: toOrdinalComparisonOperator(expr.operator),
                        value: right.value
                    };
                }
                break;
        }
    }

    throw new Error(`Unsupported comparison: ${fieldName} ${expr.operator} ${right.$type}`);
}

function visitMetadataComparison(expr: ComparisonExpression): QueryExpr['match_expr'] {
    const right = expr.right;
    if (!isMetadataReference(expr.left)) {
        throw new Error('Expected a metadata reference');
    }
    if (!isNumberLiteral(right) && !isStringLiteral(right) && !isBooleanLiteral(right)) {
        throw new Error(`Unsupported metadata value: ${right.$type}`);
    }
    if (isNumberLiteral(right) && !Number.isFinite(right.value)) {
        throw new Error('Metadata comparison requires a finite number');
    }
    return {
        type: 'metadata_comparison_expr',
        path: expr.left.path,
        operator: isNumberLiteral(right)
            ? toOrdinalComparisonOperator(expr.operator)
            : toEqualityComparisonOperator(expr.operator),
        value: right.value
    };
}

function getRootScope(parseResult: Query): Extract<QueryScope, 'image' | 'video'> {
    return parseResult.isVideo ? 'video' : 'image';
}

function getFunctionScope(
    name: string
): Extract<QueryScope, 'object_detection' | 'classification' | 'segmentation_mask'> {
    if (name === 'object_detection' || name === 'classification' || name === 'segmentation_mask') {
        return name;
    }

    throw new Error(`Unsupported function: ${name}`);
}

function toAnnotationMatchExprType(
    scope: Extract<QueryScope, 'object_detection' | 'classification' | 'segmentation_mask'>
): Extract<
    QueryExpr['match_expr']['type'],
    'object_detection_match_expr' | 'classification_match_expr' | 'segmentation_mask_match_expr'
> {
    switch (scope) {
        case 'object_detection':
            return 'object_detection_match_expr';
        case 'classification':
            return 'classification_match_expr';
        case 'segmentation_mask':
            return 'segmentation_mask_match_expr';
    }
}

function toBooleanExprType(operator: string): 'and' | 'or' {
    const normalizedOperator = operator.toLowerCase();
    if (normalizedOperator === 'and' || normalizedOperator === 'or') {
        return normalizedOperator;
    }

    throw new Error(`Unsupported boolean operator: ${operator}`);
}

function toEqualityComparisonOperator(operator: string): EqualityComparisonOperator {
    if (operator === '=') {
        return '==';
    }

    if (operator === '!=') {
        return operator;
    }

    throw new Error(`Unsupported equality operator: ${operator}`);
}

function toOrdinalComparisonOperator(operator: string): OrdinalComparisonOperator {
    if (operator === '=') {
        return '==';
    }

    if (
        operator === '==' ||
        operator === '!=' ||
        operator === '<' ||
        operator === '>' ||
        operator === '<=' ||
        operator === '>='
    ) {
        return operator;
    }

    throw new Error(`Unsupported ordinal operator: ${operator}`);
}

function parseDatetimeLiteral(value: string): Date {
    // TODO(lukas, 04/2026): Replace this with a stricter ISO 8601 parser to avoid
    // environment-dependent parsing. We might be able to also validate the format in Langium.
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) {
        throw new Error(`Invalid datetime literal: ${value}`);
    }

    return parsed;
}

function toErrorMessage(error: unknown): string {
    if (error instanceof Error) {
        return error.message;
    }

    return 'Unknown query translation error';
}

grammar LightlyQuery

interface Expression {
}

interface BooleanExpression extends Expression {
  operator: string;
  children: Expression[];
}

interface NotExpression extends Expression {
  expression: Expression;
}

interface ComparisonExpression extends Expression {
  left: Expression;
  operator: '=' | '!=' | '<' | '>' | '<=' | '>=';
  right: Expression;
}

interface FunctionCall extends Expression {
  name: string;
  args: Expression[];
}

interface SampleEvaluationQuery extends Expression {
  runName: string;
  criteria?: Expression;
}

interface EvaluationMetricComparison extends Expression {
  metricName: string;
  operator: '=' | '!=' | '<' | '>' | '<=' | '>=';
  value: number;
}

interface FieldReference extends Expression {
  member: string;
}

interface MetadataReference extends Expression {
  path: string;
}

interface BooleanLiteral extends Expression {
  value: boolean;
}

interface TagInExpression extends Expression {
  tag_name: Expression;
}

interface NumberLiteral extends Expression {
  value: number;
}

interface StringLiteral extends Expression {
  value: string;
}

// Create a Query node even when the document contains only whitespace or comments.
// The outer optional group allows both query alternatives to be absent.
entry Query:
  {infer Query} (expression=Sample<true> |
    (isVideo?='video:' (expression=Sample<false>)?))?;

Sample<isImage> returns Expression:
  SampleOr<isImage>;

SampleOr<isImage> returns Expression:
  SampleAnd<isImage> ({BooleanExpression.children+=current} operator=OR children+=SampleAnd<isImage> (OR children+=SampleAnd<isImage>)*)?;

SampleAnd<isImage> returns Expression:
  SampleUnary<isImage> ({BooleanExpression.children+=current} operator=AND children+=SampleUnary<isImage> (AND children+=SampleUnary<isImage>)*)?;

SampleUnary<isImage> returns Expression:
  '(' Sample<isImage> ')'
    | {NotExpression} NOT expression=SampleUnary<isImage>
    | SampleComparison<isImage>
    | MetadataComparison
    | TagInExpression
    | AnnotationQuery
    | <!isImage> VideoFrameQuery
    | <!isImage> VideoEventQuery
    | SampleEvaluationQuery;

// The run selector scopes every metric predicate, including OR and NOT.
SampleEvaluationQuery returns SampleEvaluationQuery:
  {SampleEvaluationQuery} SAMPLE_EVALUATION_FUNCTION '(' 'name' '=' runName=STRING
    (AND criteria=EvaluationMetricOr)? ')';

EvaluationMetricOr returns Expression:
  EvaluationMetricAnd ({BooleanExpression.children+=current} operator=OR children+=EvaluationMetricAnd (OR children+=EvaluationMetricAnd)*)?;

EvaluationMetricAnd returns Expression:
  EvaluationMetricUnary ({BooleanExpression.children+=current} operator=AND children+=EvaluationMetricUnary (AND children+=EvaluationMetricUnary)*)?;

EvaluationMetricUnary returns Expression:
  '(' EvaluationMetricOr ')'
    | {NotExpression} NOT expression=EvaluationMetricUnary
    | EvaluationMetricComparison;

EvaluationMetricComparison returns EvaluationMetricComparison:
  {EvaluationMetricComparison} metricName=STRING
    operator=('=' | '!=' | '<' | '>' | '<=' | '>=') value=SignedNumber;

SampleComparison<isImage> returns ComparisonExpression:
  SampleIntFieldReference<isImage> {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=IntLiteral
   | SampleOrdinalFloatFieldReference<isImage> {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=NumericLiteral
   | SampleStringFieldReference<isImage> {ComparisonExpression.left=current} operator=('=' | '!=') right=StringLiteral
   | SampleDateTimeFieldReference<isImage> {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=StringLiteral;

MetadataComparison returns ComparisonExpression:
  MetadataReference {ComparisonExpression.left=current}
    (operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=SignedNumericLiteral
    | operator=('=' | '!=') right=StringLiteral
    | operator=('=' | '!=') right=BooleanLiteral);

MetadataReference returns MetadataReference:
  {MetadataReference} 'metadata' '[' path=STRING ']';

SignedNumericLiteral returns Expression:
  {NumberLiteral} value=SignedNumber;

SignedNumber returns number:
  ('-' | '+')? (FLOAT | INT);

BooleanLiteral returns Expression:
  {BooleanLiteral} value=BOOLEAN;

SampleIntFieldReference<isImage> returns FieldReference:
  (<isImage> {FieldReference} member=ImageIntFieldName)
    | (<!isImage> {FieldReference} member=VideoIntFieldName);

SampleOrdinalFloatFieldReference<isImage> returns FieldReference:
  (<!isImage> {FieldReference} member=VideoOrdinalFloatFieldName);

SampleStringFieldReference<isImage> returns FieldReference:
  (<isImage> {FieldReference} member=ImageStringFieldName)
    | (<!isImage> {FieldReference} member=VideoStringFieldName);

SampleDateTimeFieldReference<isImage> returns FieldReference:
  (<isImage> {FieldReference} member=ImageDateTimeFieldName)
    | (<!isImage> {FieldReference} member=VideoDateTimeFieldName);

ObjectDetection returns Expression:
  ObjectDetectionOr;

ObjectDetectionOr returns Expression:
  ObjectDetectionAnd ({BooleanExpression.children+=current} operator=OR children+=ObjectDetectionAnd (OR children+=ObjectDetectionAnd)*)?;

ObjectDetectionAnd returns Expression:
  ObjectDetectionUnary ({BooleanExpression.children+=current} operator=AND children+=ObjectDetectionUnary (AND children+=ObjectDetectionUnary)*)?;

ObjectDetectionUnary returns Expression:
  '(' ObjectDetection ')'
    | {NotExpression} NOT expression=ObjectDetectionUnary
    | ObjectDetectionComparison;

ObjectDetectionComparison returns ComparisonExpression:
  ObjectDetectionIntFieldReference {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=IntLiteral
   | ObjectDetectionFloatFieldReference {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=NumericLiteral
   | ObjectDetectionStringFieldReference {ComparisonExpression.left=current} operator=('=' | '!=') right=StringLiteral;

ObjectDetectionIntFieldReference returns FieldReference:
  {FieldReference} member=ObjectDetectionIntFieldName;

ObjectDetectionFloatFieldReference returns FieldReference:
  {FieldReference} member=ObjectDetectionFloatFieldName;

ObjectDetectionStringFieldReference returns FieldReference:
  {FieldReference} member=ObjectDetectionStringFieldName;

Classification<isEvent> returns Expression:
  ClassificationOr<isEvent>;

ClassificationOr<isEvent> returns Expression:
  ClassificationAnd<isEvent> ({BooleanExpression.children+=current} operator=OR children+=ClassificationAnd<isEvent> (OR children+=ClassificationAnd<isEvent>)*)?;

ClassificationAnd<isEvent> returns Expression:
  ClassificationUnary<isEvent> ({BooleanExpression.children+=current} operator=AND children+=ClassificationUnary<isEvent> (AND children+=ClassificationUnary<isEvent>)*)?;

ClassificationUnary<isEvent> returns Expression:
  '(' Classification<isEvent> ')'
    | {NotExpression} NOT expression=ClassificationUnary<isEvent>
    | ClassificationComparison<isEvent>;

ClassificationComparison<isEvent> returns ComparisonExpression:
  ClassificationStringFieldReference {ComparisonExpression.left=current} operator=('=' | '!=') right=StringLiteral
   | ClassificationFloatFieldReference {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=NumericLiteral
   | <isEvent> EventTimeReference {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=NumericLiteral;

EventTimeReference returns FieldReference:
  {FieldReference} member=EVENT_TIME_FIELD;

ClassificationStringFieldReference returns FieldReference:
  {FieldReference} member=ClassificationStringFieldName;

ClassificationFloatFieldReference returns FieldReference:
  {FieldReference} member=ClassificationFloatFieldName;

SegmentationMask returns Expression:
  SegmentationMaskOr;

SegmentationMaskOr returns Expression:
  SegmentationMaskAnd ({BooleanExpression.children+=current} operator=OR children+=SegmentationMaskAnd (OR children+=SegmentationMaskAnd)*)?;

SegmentationMaskAnd returns Expression:
  SegmentationMaskUnary ({BooleanExpression.children+=current} operator=AND children+=SegmentationMaskUnary (AND children+=SegmentationMaskUnary)*)?;

SegmentationMaskUnary returns Expression:
  '(' SegmentationMask ')'
    | {NotExpression} NOT expression=SegmentationMaskUnary
    | SegmentationMaskComparison;

SegmentationMaskComparison returns ComparisonExpression:
  SegmentationMaskIntFieldReference {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=IntLiteral
   | SegmentationMaskFloatFieldReference {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=NumericLiteral
   | SegmentationMaskStringFieldReference {ComparisonExpression.left=current} operator=('=' | '!=') right=StringLiteral;

SegmentationMaskIntFieldReference returns FieldReference:
  {FieldReference} member=SegmentationMaskIntFieldName;

SegmentationMaskFloatFieldReference returns FieldReference:
  {FieldReference} member=SegmentationMaskFloatFieldName;

SegmentationMaskStringFieldReference returns FieldReference:
  {FieldReference} member=SegmentationMaskStringFieldName;

VideoFrameQuery returns Expression:
  {FunctionCall} name=FRAME_FUNCTION '(' args+=FrameOr ')';

FrameOr returns Expression:
  FrameAnd ({BooleanExpression.children+=current} operator=OR children+=FrameAnd (OR children+=FrameAnd)*)?;

FrameAnd returns Expression:
  FrameUnary ({BooleanExpression.children+=current} operator=AND children+=FrameUnary (AND children+=FrameUnary)*)?;

FrameUnary returns Expression:
  '(' FrameOr ')'
    | {NotExpression} NOT expression=FrameUnary
    | AnnotationQuery
    | TagInExpression
    | FrameTimeComparison
    | FrameIntComparison;

FrameTimeComparison returns ComparisonExpression:
  FrameTimeReference {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=NumericLiteral;

FrameIntComparison returns ComparisonExpression:
  FrameIntFieldReference {ComparisonExpression.left=current} operator=('=' | '!=' | '<' | '>' | '<=' | '>=') right=IntLiteral;

FrameIntFieldReference returns FieldReference:
  {FieldReference} member=FrameIntFieldName;

FrameTimeReference returns FieldReference:
  {FieldReference} member=FRAME_TIMESTAMP_FIELD;

VideoEventQuery returns Expression:
  {FunctionCall} name=EVENT_FUNCTION '(' args+=Classification<true> ')';

AnnotationQuery returns Expression:
  {FunctionCall} name=OBJECT_DETECTION_FUNCTION '(' (args+=ObjectDetection)? ')'
  | {FunctionCall} name=CLASSIFICATION_FUNCTION '(' (args+=Classification<false>)? ')'
  | {FunctionCall} name=SEGMENTATION_MASK_FUNCTION '(' (args+=SegmentationMask)? ')';

TagInExpression returns Expression:
  {TagInExpression} tag_name=StringLiteral IN TAGS_KEYWORD;

terminal HEIGHT returns string: /\bheight\b/;
terminal WIDTH returns string: /\bwidth\b/;
terminal CLASS_NAME returns string: /\bclass_name\b/;
terminal SOURCE returns string: /\bsource\b/;
terminal X_COORD returns string: /\bx\b/;
terminal Y_COORD returns string: /\by\b/;
terminal CONFIDENCE returns string: /\bconfidence\b/;

ImageIntFieldName returns string:
  HEIGHT | WIDTH;

ImageStringFieldName returns string:
  STRING_FIELD_NAME;

ImageDateTimeFieldName returns string:
  DATE_TIME_FIELD_NAME;

VideoIntFieldName returns string:
  HEIGHT | WIDTH;

VideoOrdinalFloatFieldName returns string:
  ORDINAL_FLOAT_FIELD_NAME;

VideoStringFieldName returns string:
  STRING_FIELD_NAME;

VideoDateTimeFieldName returns string:
  DATE_TIME_FIELD_NAME;

FrameIntFieldName returns string:
  FRAME_INT_FIELD_NAME;

ObjectDetectionIntFieldName returns string:
  HEIGHT | WIDTH | X_COORD | Y_COORD;

ObjectDetectionFloatFieldName returns string:
  CONFIDENCE;

ObjectDetectionStringFieldName returns string:
  CLASS_NAME | SOURCE;

ClassificationFloatFieldName returns string:
  CONFIDENCE;

ClassificationStringFieldName returns string:
  CLASS_NAME | SOURCE;

SegmentationMaskIntFieldName returns string:
  HEIGHT | WIDTH | X_COORD | Y_COORD;

SegmentationMaskFloatFieldName returns string:
  CONFIDENCE;

SegmentationMaskStringFieldName returns string:
  CLASS_NAME | SOURCE;

NumericLiteral returns Expression:
  IntLiteral | FloatLiteral;

IntLiteral returns Expression:
  {NumberLiteral} value=INT;

FloatLiteral returns Expression:
  {NumberLiteral} value=FLOAT;

StringLiteral returns Expression:
  {StringLiteral} value=STRING;

terminal BOOLEAN returns boolean: /\b(true|false)\b/i;
terminal FLOAT returns number: /[0-9]+\.[0-9]*/;
terminal INT returns number: /[0-9]+/;
terminal QUOTED_STRING: /"([^"\\\n\r]|\\.)*"|'([^'\\\n\r]|\\.)*'/;

terminal AND: /\bAND\b/i;
terminal OR: /\bOR\b/i;
terminal NOT: /\bNOT\b/i;
terminal IN returns string: /\bIN\b/i;
terminal FRAME_FUNCTION returns string: /\bframe\b/;
terminal FRAME_TIMESTAMP_FIELD returns string: /\bframe_timestamp_s\b/;
terminal FRAME_INT_FIELD_NAME returns string: /\b(frame_number|frame_timestamp_pts|rotation_deg)\b/;
terminal EVENT_FUNCTION returns string: /\bevent\b/;
terminal EVENT_TIME_FIELD returns string: /\b(start_time_s|end_time_s)\b/;
terminal OBJECT_DETECTION_FUNCTION returns string: /\bobject_detection\b/;
terminal CLASSIFICATION_FUNCTION returns string: /\bclassification\b/;
terminal SEGMENTATION_MASK_FUNCTION returns string: /\bsegmentation_mask\b/;
terminal TAGS_KEYWORD returns string: /\btags\b/;
terminal ORDINAL_FLOAT_FIELD_NAME returns string: /\b(duration_s|fps)\b/;
terminal STRING_FIELD_NAME returns string: /\b(file_name|file_path_abs)\b/;
terminal DATE_TIME_FIELD_NAME returns string: /\bcreated_at\b/;
terminal SAMPLE_EVALUATION_FUNCTION returns string: /\bsample_evaluation\b/;

// Keep built-in metrics valid wherever a string is accepted.
STRING returns string:
  QUOTED_STRING | '"tp"' | '"fp"' | '"fn"'
    | '"disagreement"' | '"miou"';

hidden terminal WS: /\s+/;
hidden terminal SL_COMMENT: /#[^\n\r]*/;

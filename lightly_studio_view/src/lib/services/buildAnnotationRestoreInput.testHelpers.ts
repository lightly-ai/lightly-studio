import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';

/** `visibility: good` is set on the annotation, `parked: yes` comes from an earlier frame. */
export const oneSetAndOneInheritedValue: NonNullable<AnnotationView['attribute_values']> = [
    {
        attribute: { attribute_id: 'visibility', name: 'visibility' },
        option: { attribute_option_id: 'good', name: 'good' },
        source: 'set'
    },
    {
        attribute: { attribute_id: 'parked', name: 'parked' },
        option: { attribute_option_id: 'yes', name: 'yes' },
        source: 'inherited'
    }
];

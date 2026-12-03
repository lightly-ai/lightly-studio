import { getSampleChangeLogOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { createQuery } from '@tanstack/svelte-query';

export const useSampleChangeLog = (getParams: () => { sampleId: string }) => {
    const query = createQuery(() =>
        getSampleChangeLogOptions({ path: { sample_id: getParams().sampleId } })
    );
    return { query };
};

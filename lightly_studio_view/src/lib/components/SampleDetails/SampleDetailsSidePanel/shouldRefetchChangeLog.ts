export type ChangeLogTrigger = {
    sampleId: string;
    annotations: unknown;
    captions: unknown;
    tab: 'details' | 'history';
};

/**
 * Whether the change log of the shown sample is out of date. An edit refetches the sample, so
 * new annotations or captions mean a new history entry.
 */
export function shouldRefetchChangeLog(
    previous: ChangeLogTrigger | null,
    next: ChangeLogTrigger
): boolean {
    if (previous === null || previous.sampleId !== next.sampleId) return false;
    const isSampleEdited =
        previous.annotations !== next.annotations || previous.captions !== next.captions;
    const isHistoryOpened = previous.tab !== 'history' && next.tab === 'history';
    return isSampleEdited || isHistoryOpened;
}

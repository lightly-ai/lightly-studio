import { usePolygonDeleteKey } from '../usePolygonDeleteKey/usePolygonDeleteKey';
import { usePolygonEscapeKey } from '../usePolygonEscapeKey/usePolygonEscapeKey';

type UsePolygonEditKeysParams = Parameters<typeof usePolygonDeleteKey>[0];

interface UsePolygonEditKeysReturn {
    /** Returns whether the edit layer used the key. */
    handleKeyDown: (event: KeyboardEvent) => boolean;
}

/** Delete and Escape keys of the edit layer. Call it during component init. */
export function usePolygonEditKeys(params: UsePolygonEditKeysParams): UsePolygonEditKeysReturn {
    const deleteKey = usePolygonDeleteKey(params);
    const escapeKey = usePolygonEscapeKey({
        getSelection: params.getSelection,
        select: params.select
    });

    const handleKeyDown = (event: KeyboardEvent): boolean =>
        deleteKey.handleKeyDown(event) || escapeKey.handleKeyDown(event);

    return { handleKeyDown };
}

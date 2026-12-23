import useAuth from '#lib/hooks/useAuth/useAuth.ts';
import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';

/**
 * Whether the current user may create annotation classes.
 * Only editors and admins can; without a role (standalone mode) it is allowed.
 */
export function useCanCreateAnnotationClass(): boolean {
    return hasMinimumRole(useAuth().user?.role, 'editor');
}

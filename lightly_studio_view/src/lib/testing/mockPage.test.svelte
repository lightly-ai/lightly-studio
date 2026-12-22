<script module lang="ts">
    import type { page as appPage } from '$app/state';

    /** Replaces `page` of `$app/state`. A test assigns to it to change the route in place. */
    export const page = $state({
        params: {},
        data: {},
        url: new URL('http://localhost')
    } as unknown as typeof appPage);
</script>

<script lang="ts">
    import { untrack } from 'svelte';
    import {
        getGridFocusContext,
        setGridFocusContext,
        type GridFocusContext
    } from './gridFocusContext';

    interface Props {
        providedContext?: GridFocusContext;
        onRead: (context: GridFocusContext) => void;
    }

    let props: Props = $props();

    // A context can only be set and read during initialization, so the probe reads the
    // initial props once.
    untrack(() => {
        if (props.providedContext) {
            setGridFocusContext(props.providedContext);
        }
        props.onRead(getGridFocusContext());
    });
</script>

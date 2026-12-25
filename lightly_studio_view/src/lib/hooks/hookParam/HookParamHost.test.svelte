<script lang="ts" generics="Param, Hook">
    interface Props {
        param: Param;
        createHook: (getParam: () => Param) => Hook;
        onCreate: (hook: Hook) => void;
    }

    const { param, createHook, onCreate }: Props = $props();
    // svelte-ignore state_referenced_locally
    onCreate(createHook(() => param));
</script>

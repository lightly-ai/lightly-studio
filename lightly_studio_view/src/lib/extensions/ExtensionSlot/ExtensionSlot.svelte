<script lang="ts">
    import type { Component, Snippet } from 'svelte';
    import { registry } from '#lib/extensions/registry.ts';
    import type {
        AddSlotName,
        FallbackParams,
        SlotProps,
        WrapSlotName
    } from '#lib/extensions/slots.d.ts';

    // A union over all slots, so a call site can only pair a slot name with its own props. A
    // wrap slot takes its default content as children; an add slot has none.
    type Props =
        | {
              [Name in AddSlotName]: { name: Name; props: SlotProps[Name]; children?: never };
          }[AddSlotName]
        | {
              [Name in WrapSlotName]: {
                  name: Name;
                  props: SlotProps[Name];
                  children: Snippet<FallbackParams[Name]>;
              };
          }[WrapSlotName];

    const { name, props, children }: Props = $props();

    // The call site checked the name and props pair, so the registered components accept props.
    type RegisteredComponent = Component<Record<string, unknown>>;
    const entry = $derived(
        registry[name] as RegisteredComponent[] | RegisteredComponent | undefined
    );
</script>

{#if Array.isArray(entry)}
    <!-- Add slot: render each registered component in order. -->
    {#each entry as Item, index (index)}
        <Item {...props} />
    {/each}
{:else if entry}
    <!-- Wrap slot: the registered component decides if it renders the default content. -->
    {@const Wrapper = entry}
    <Wrapper {...props} fallback={children} />
{:else}
    <!-- Nothing registered: a wrap slot renders its default content, an add slot nothing. -->
    {@render children?.()}
{/if}

<script lang="ts">
    import GridItem from './GridItem.svelte';

    let {
        content = '',
        width,
        height,
        style,
        dataTestId = 'grid-item',
        ariaLabel = 'View item',
        isSelected = false,
        tag = true,
        caption,
        dataSampleName,
        dataIndex,
        dragData,
        onSelect,
        onOpen
    }: {
        content?: string;
        width?: string | number;
        height?: string | number;
        style?: string;
        dataTestId?: string;
        ariaLabel?: string;
        isSelected?: boolean;
        tag?: boolean;
        caption?: string;
        dataSampleName?: string;
        dataIndex?: number;
        dragData?: {
            url: string;
            fileName: string;
        };
        onSelect?: (event: MouseEvent | KeyboardEvent) => void;
        onOpen?: (event: MouseEvent | KeyboardEvent) => void;
    } = $props();
</script>

<GridItem
    {width}
    {height}
    {style}
    {dataTestId}
    {ariaLabel}
    {isSelected}
    {tag}
    {caption}
    {dataSampleName}
    {dataIndex}
    {dragData}
    {onSelect}
    {onOpen}
>
    {content}
</GridItem>

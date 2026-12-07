const RGB_PATTERN = /rgba?\((\d+),\s*(\d+),\s*(\d+)/;

// The relative luminance at which black text and white text have the same WCAG contrast.
const EQUAL_CONTRAST_LUMINANCE = 0.179;

/** sRGB channel (0-255) to linear light (0-1), as WCAG 2 defines it for relative luminance. */
const toLinear = (channel: number): number => {
    const c = channel / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};

/**
 * Returns `black` or `white`, whichever has more contrast on an `rgb(...)` or `rgba(...)` fill.
 * Returns `white` for a color in another format.
 */
export const getReadableTextColor = (fill: string): 'black' | 'white' => {
    const match = fill.match(RGB_PATTERN);
    if (!match) return 'white';
    const [r, g, b] = match.slice(1).map((channel) => toLinear(Number(channel)));
    const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    return luminance > EQUAL_CONTRAST_LUMINANCE ? 'black' : 'white';
};

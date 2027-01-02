import { PUBLIC_SAMPLES_URL } from '$app/env/public';

export const getImageURL = (imageID: string): string => `${PUBLIC_SAMPLES_URL}/sample/${imageID}`;

export type RequestQuery = Record<string, string>;

/** Adds the query to the request options. Without a query, the options stay as they are. */
export function withRequestQuery<Options extends object>(
    options: Options,
    query: RequestQuery | undefined
): Options {
    if (!query) return options;
    // A replaced server dependency reads the query. It is in no generated client type.
    return { ...options, query } as Options;
}

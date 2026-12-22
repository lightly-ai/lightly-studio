import { registerApiErrorInterceptor } from '#lib/api/registerApiErrorInterceptor.ts';
import { registerApiErrorTracking } from '#lib/api/registerApiErrorTracking.ts';

// Registered here, not in a component, so it also covers requests from `load` functions, which
// run before the root layout.
registerApiErrorInterceptor();
// The order matters: the tracking reads the `ApiError` that the first interceptor returns.
registerApiErrorTracking();

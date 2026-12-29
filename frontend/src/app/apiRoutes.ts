// Addresses the server answers itself. The service worker must not serve the app for them, or a
// sign-in would never reach the API.
export const API_PAGES: RegExp[] = [/^\/auth\//, /^\/v1\//];

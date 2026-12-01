/**
 * Single source of truth for every URL the dashboard uses.
 *
 * The Vite build is deployed under a sub-path (default `/trading/`), while the
 * Python API is exposed by nginx under `<sub-path>/api/` and proxied to the
 * FastAPI process with the prefix stripped. Keeping the prefix here means the
 * REST calls, SSE streams and WebSocket URLs all follow the deployment path
 * without editing every page.
 *
 * Override with `VITE_API_BASE_URL` when the API lives on another origin
 * (for example `https://api.example.com`).
 */

function trimTrailingSlash(value: string): string {
  return value.replace(/\/+$/, "");
}

/** Public base path of the SPA, e.g. `/trading`. Empty when served at root. */
export const APP_BASE = trimTrailingSlash(import.meta.env.BASE_URL || "/");

const configuredApiBase = trimTrailingSlash(
  String(import.meta.env.VITE_API_BASE_URL ?? "").trim(),
);

/**
 * Public base path of the REST API, e.g. `/trading/api`.
 *
 * nginx exposes FastAPI under `<sub-path>/api` and strips that prefix before
 * forwarding, so the API base is the SPA base plus `/api`.
 */
export const API_BASE = configuredApiBase || `${APP_BASE}/api`;

/** Build an absolute (same-origin) URL for a REST/SSE path. */
export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
}

/** Build a `ws://`/`wss://` URL for a backend WebSocket path. */
export function wsUrl(path: string): string {
  if (/^wss?:\/\//i.test(path)) return path;
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}${apiUrl(path)}`;
}

/** Build a URL for a file shipped in `web/public` (icons, manifest). */
export function assetUrl(path: string): string {
  return `${APP_BASE}/${path.replace(/^\/+/, "")}`;
}

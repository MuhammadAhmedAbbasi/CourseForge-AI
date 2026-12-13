export interface Health {
  status: "ok";
  service: "courseforge-api";
  version: string;
  scope: "process";
}

function getBaseUrl(): string {
  const configured =
    import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
  if (configured === "") return ""; // Same-origin API behind the Compose reverse proxy.
  const url = new URL(configured);
  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    url.pathname !== "/"
  ) {
    throw new Error(
      "Set VITE_API_BASE_URL to an HTTP(S) origin or an empty string.",
    );
  }
  return url.origin;
}

export function apiUrl(path: string): string {
  return `${getBaseUrl()}${path}`;
}

export async function fetchHealth(signal: AbortSignal): Promise<Health> {
  const response = await fetch(apiUrl("/api/v1/health"), {
    signal,
    headers: { Accept: "application/json" },
    cache: "no-store",
    credentials: "omit",
  });
  if (!response.ok)
    throw new Error(`The API returned HTTP ${response.status}.`);
  const data: unknown = await response.json();
  if (
    typeof data !== "object" ||
    data === null ||
    !("status" in data) ||
    data.status !== "ok" ||
    !("service" in data) ||
    data.service !== "courseforge-api" ||
    !("version" in data) ||
    typeof data.version !== "string" ||
    !("scope" in data) ||
    data.scope !== "process"
  ) {
    throw new Error("The API returned an unexpected health response.");
  }
  return data as Health;
}

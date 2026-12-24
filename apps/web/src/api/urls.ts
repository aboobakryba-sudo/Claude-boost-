import { env } from "@/env";

const trimTrailingSlash = (value: string): string => value.replace(/\/+$/u, "");

const clientBaseUrl = (value: string): string => {
  const base = trimTrailingSlash(value);
  return base.endsWith("/api") ? base.slice(0, -"/api".length) : base;
};

export const apiUrlFromBase = (baseUrl: string, path: string): string => {
  const base = trimTrailingSlash(baseUrl);
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (base === "") {
    return normalizedPath;
  }
  if (base.endsWith("/api") && normalizedPath.startsWith("/api/")) {
    return `${base}${normalizedPath.slice(4)}`;
  }
  return `${base}${normalizedPath}`;
};

export const webSocketUrlFromBase = (baseUrl: string, path: string, origin: string): string => {
  const url = new URL(apiUrlFromBase(baseUrl, path), origin);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
};

export const apiBaseUrl = trimTrailingSlash(env.VITE_API_URL);
export const apiClientBaseUrl = clientBaseUrl(apiBaseUrl);

export const apiUrl = (path: string): string => apiUrlFromBase(apiBaseUrl, path);

export const webSocketUrl = (path: string): string =>
  webSocketUrlFromBase(
    apiBaseUrl,
    path,
    typeof window === "undefined" ? "http://localhost" : window.location.origin,
  );

export const meetingAudioUrl = (meetingId: string): string =>
  apiUrl(`/api/v1/meetings/${encodeURIComponent(meetingId)}/audio`);

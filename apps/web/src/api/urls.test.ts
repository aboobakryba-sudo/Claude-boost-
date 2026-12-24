import { describe, expect, test } from "bun:test";

import { apiUrlFromBase, meetingAudioUrl, webSocketUrlFromBase } from "./urls";

describe("API URLs", () => {
  test("keeps same-origin URLs when no API override is configured", () => {
    expect(apiUrlFromBase("", "/api/v1/meetings")).toBe("/api/v1/meetings");
    expect(webSocketUrlFromBase("", "/api/v1/meetings/123/transcription", "http://localhost")).toBe(
      "ws://localhost/api/v1/meetings/123/transcription",
    );
  });

  test("uses the configured API origin for HTTP, audio and WebSocket URLs", () => {
    const base = "http://127.0.0.1:3000";
    expect(apiUrlFromBase(base, "/api/v1/meetings")).toBe("http://127.0.0.1:3000/api/v1/meetings");
    expect(webSocketUrlFromBase(base, "/api/v1/meetings/123/transcription", "http://localhost:3001")).toBe(
      "ws://127.0.0.1:3000/api/v1/meetings/123/transcription",
    );
  });

  test("uses wss for an HTTPS API and does not duplicate an /api suffix", () => {
    expect(webSocketUrlFromBase("https://api.example.com/", "/api/v1/meetings/123/transcription", "https://web.example.com")).toBe(
      "wss://api.example.com/api/v1/meetings/123/transcription",
    );
    expect(apiUrlFromBase("https://api.example.com/api", "/api/v1/meetings")).toBe(
      "https://api.example.com/api/v1/meetings",
    );
  });

  test("encodes the meeting identifier in the audio URL", () => {
    expect(meetingAudioUrl("meeting id")).toContain("meeting%20id/audio");
  });
});

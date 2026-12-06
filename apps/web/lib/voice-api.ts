import { getToken } from "@/lib/api";
import type { RealtimeToken } from "@/lib/livekit";

export type VoiceStatus = {
  asr: { configured: boolean; model: string | null };
  tts: { configured: boolean; model: string | null; voice: string | null };
};

export type RealtimeConfig = {
  configured: boolean;
  url: string | null;
  token_ttl_seconds: number;
};

export type Transcript = { text: string; latency_ms: number; source: string };
export type Speech = { audio_base64: string; mime: string; latency_ms: number; source: string };

export type VoiceSessionInput = {
  room: string;
  started_at?: string;
  ended_at?: string;
  turns?: number;
  asr_ms?: number;
  llm_ms?: number;
  tts_ms?: number;
  total_ms?: number;
  error?: string;
  transcript?: string;
};

export type VoiceSession = VoiceSessionInput & {
  id: string;
  user_id: number;
  started_at: string;
  ended_at: string | null;
  turns: number;
  asr_ms: number;
  llm_ms: number;
  tts_ms: number;
  total_ms: number;
  error: string | null;
  transcript: string | null;
};

export class VoiceApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "VoiceApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    let detail = text;
    try {
      const data = JSON.parse(text) as { detail?: unknown; message?: unknown };
      const nested = data.detail;
      if (typeof nested === "string") {
        detail = nested;
      } else if (nested && typeof nested === "object" && "message" in nested) {
        detail = String((nested as { message: unknown }).message);
      } else if (typeof data.message === "string") {
        detail = data.message;
      }
    } catch {
      // keep raw text
    }
    throw new VoiceApiError(detail || res.statusText, res.status);
  }
  return (await res.json()) as T;
}

export const voiceApi = {
  status: () => request<VoiceStatus>("/api/voice/status"),
  realtimeStatus: () => request<RealtimeConfig>("/api/realtime/status"),
  realtimeToken: () => request<RealtimeToken>("/api/realtime/token", { method: "POST" }),
  transcribe: (audioBase64: string, mime: string, durationMs = 0) =>
    request<Transcript>("/api/voice/transcribe", {
      method: "POST",
      body: JSON.stringify({ audio_base64: audioBase64, mime, language: "en", duration_ms: durationMs }),
    }),
  speak: (text: string, durationMs = 0) =>
    request<Speech>("/api/voice/tts", {
      method: "POST",
      body: JSON.stringify({ text, duration_ms: durationMs }),
    }),
  createSession: (session: VoiceSessionInput, keepalive = false) =>
    request<{ session: VoiceSession }>("/api/voice/sessions", {
      method: "POST",
      body: JSON.stringify(session),
      keepalive,
    }),
  sessions: (limit = 20) => request<{ sessions: VoiceSession[] }>(`/api/voice/sessions?limit=${limit}`),
};

import { getToken } from "@/lib/api";

export type VoiceStatus = {
  asr: { configured: boolean; model: string | null };
  tts: { configured: boolean; model: string | null; voice: string | null };
};

export type Transcript = { text: string; latency_ms: number; source: string };
export type Speech = { audio_base64: string; mime: string; latency_ms: number; source: string };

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
      const data = JSON.parse(text) as { detail?: string };
      if (data.detail) detail = data.detail;
    } catch {
      // keep raw text
    }
    throw new VoiceApiError(detail || res.statusText, res.status);
  }
  return (await res.json()) as T;
}

export const voiceApi = {
  status: () => request<VoiceStatus>("/api/voice/status"),
  transcribe: (audioBase64: string, mime: string) =>
    request<Transcript>("/api/voice/transcribe", {
      method: "POST",
      body: JSON.stringify({ audio_base64: audioBase64, mime, language: "en" }),
    }),
  speak: (text: string) =>
    request<Speech>("/api/voice/tts", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
};

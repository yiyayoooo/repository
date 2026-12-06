import type { Room, RemoteTrack } from "livekit-client";

export type RealtimeToken = {
  url: string;
  token: string;
  room: string;
  identity: string;
  api_token: string;
  api_token_expires_at: string;
};

export type RealtimeStatus = "idle" | "connecting" | "connected" | "reconnecting" | "disconnected";

export type TranscriptEvent = {
  type: "transcript";
  role: "user" | "assistant";
  text: string;
  final: boolean;
  ts: string;
};

export type LatencyEvent = {
  type: "latency";
  asr_ms: number;
  tutor_ms: number;
  tts_ms: number;
  total_ms: number;
  ts: string;
};

export type RealtimeHandlers = {
  onStatus: (status: RealtimeStatus) => void;
  onTranscript: (event: TranscriptEvent) => void;
  onLatency: (event: LatencyEvent) => void;
  onAudioBlocked: () => void;
  onError: (message: string) => void;
};

function parseEvent(raw: string): TranscriptEvent | LatencyEvent | null {
  try {
    const value = JSON.parse(raw) as Record<string, unknown>;
    if (value.type === "transcript" && (value.role === "user" || value.role === "assistant")) {
      if (typeof value.text === "string" && value.text.trim()) {
        return {
          type: "transcript",
          role: value.role,
          text: value.text,
          final: value.final !== false,
          ts: String(value.ts || ""),
        };
      }
    }
    if (value.type === "latency") {
      return {
        type: "latency",
        asr_ms: Number(value.asr_ms) || 0,
        tutor_ms: Number(value.tutor_ms) || 0,
        tts_ms: Number(value.tts_ms) || 0,
        total_ms: Number(value.total_ms) || 0,
        ts: String(value.ts || ""),
      };
    }
  } catch {
    // Ignore malformed or unrelated data messages.
  }
  return null;
}

export class RealtimeVoiceSession {
  private room: Room | null = null;
  private audio = new Map<string, HTMLAudioElement>();
  private apiToken = "";
  private handlers: RealtimeHandlers;

  constructor(handlers: RealtimeHandlers) {
    this.handlers = handlers;
  }

  async connect(token: RealtimeToken): Promise<void> {
    const { ConnectionState, Room, RoomEvent, Track } = await import("livekit-client");
    const room = new Room({ adaptiveStream: true, dynacast: true });
    this.room = room;
    this.apiToken = token.api_token;

    room.on(RoomEvent.ConnectionStateChanged, (state) => {
      if (state === ConnectionState.Connecting) this.handlers.onStatus("connecting");
      else if (state === ConnectionState.Connected) this.handlers.onStatus("connected");
      else if (state === ConnectionState.Reconnecting) this.handlers.onStatus("reconnecting");
      else if (state === ConnectionState.Disconnected) this.handlers.onStatus("disconnected");
    });
    room.on(RoomEvent.Reconnecting, () => this.handlers.onStatus("reconnecting"));
    room.on(RoomEvent.Reconnected, () => {
      this.handlers.onStatus("connected");
      void this.publishAuth().catch(() =>
        this.handlers.onError("实时语音重新认证失败，请重连。")
      );
    });
    room.on(RoomEvent.Disconnected, () => this.handlers.onStatus("disconnected"));
    room.on(RoomEvent.AudioPlaybackStatusChanged, () => {
      if (!room.canPlaybackAudio) this.handlers.onAudioBlocked();
    });
    room.on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
      if (track.kind !== Track.Kind.Audio) return;
      const element = track.attach() as HTMLAudioElement;
      element.autoplay = true;
      element.setAttribute("playsinline", "true");
      element.style.display = "none";
      document.body.appendChild(element);
      this.audio.set(track.mediaStreamID, element);
      element.play().catch(() => this.handlers.onAudioBlocked());
    });
    room.on(RoomEvent.TrackUnsubscribed, (track: RemoteTrack) => {
      const element = this.audio.get(track.mediaStreamID);
      if (!element) return;
      track.detach(element);
      element.remove();
      this.audio.delete(track.mediaStreamID);
    });
    room.on(RoomEvent.DataReceived, (payload: Uint8Array, _participant, _kind, topic?: string) => {
      if (topic && topic !== "yiyayo") return;
      const event = parseEvent(new TextDecoder().decode(payload));
      if (!event) return;
      if (event.type === "transcript") this.handlers.onTranscript(event);
      else this.handlers.onLatency(event);
    });

    await room.connect(token.url, token.token);
    await room.localParticipant.setMicrophoneEnabled(true);
    await this.publishAuth();
    if (!room.canPlaybackAudio) this.handlers.onAudioBlocked();
    this.handlers.onStatus("connected");
  }

  private async publishAuth(): Promise<void> {
    if (!this.room || !this.apiToken) return;
    await this.room.localParticipant.publishData(
      new TextEncoder().encode(JSON.stringify({ type: "auth", api_token: this.apiToken })),
      { reliable: true, topic: "yiyayo" }
    );
  }

  async setMuted(muted: boolean): Promise<void> {
    if (!this.room) return;
    await this.room.localParticipant.setMicrophoneEnabled(!muted);
  }

  async resumeAudio(): Promise<boolean> {
    if (!this.room) return false;
    await this.room.startAudio();
    return this.room.canPlaybackAudio;
  }

  async disconnect(): Promise<void> {
    const room = this.room;
    this.room = null;
    for (const element of this.audio.values()) {
      element.pause();
      element.srcObject = null;
      element.remove();
    }
    this.audio.clear();
    if (!room) return;
    room.removeAllListeners();
    await room.disconnect();
  }
}

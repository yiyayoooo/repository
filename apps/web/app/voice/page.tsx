"use client";

import { useEffect, useRef, useState } from "react";
import { api, ensureUser } from "@/lib/api";
import { speak, stopSpeaking, useSpeechInput } from "@/lib/useSpeech";
import { VoiceApiError, voiceApi, VoiceStatus } from "@/lib/voice-api";

const personas = [
  { id: "sam", name: "Sam", role: "复试考官", color: "#d9481c" },
  { id: "alex", name: "Alex", role: "同事", color: "#2f6f4e" },
  { id: "mia", name: "Mia", role: "旅伴", color: "#2f4fd8" },
];

type Message = { role: "ai" | "user" | "tip"; text: string };
type Latency = { asr: number; tutor: number; tts: number; total: number };

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      resolve(result.includes(",") ? result.split(",")[1] : result);
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

export default function VoicePage() {
  const [status, setStatus] = useState<VoiceStatus | null>(null);
  const [persona, setPersona] = useState("alex");
  const [stage, setStage] = useState(0);
  const [done, setDone] = useState(false);
  const [started, setStarted] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [recording, setRecording] = useState(false);
  const [notice, setNotice] = useState("");
  const [latencies, setLatencies] = useState<Latency[]>([]);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const { supported: browserAsr, listening, start: startBrowserAsr, stop: stopBrowserAsr } =
    useSpeechInput((text) => {
      setInput(text);
      setNotice("浏览器识别完成，点「发送」继续。");
    });

  useEffect(() => {
    let alive = true;
    (async () => {
      await ensureUser().catch(() => undefined);
      try {
        const value = await voiceApi.status();
        if (alive) setStatus(value);
      } catch {
        if (alive) setStatus(null);
      }
      try {
        const res = await api.tutorStart("alex");
        if (!alive) return;
        setMessages([{ role: "ai", text: res.reply }]);
        setStage(res.stage);
        setStarted(true);
      } catch {
        if (alive) setNotice("开始对话失败，请刷新重试。");
      }
    })();
    return () => {
      alive = false;
      stopSpeaking();
      audioRef.current?.pause();
    };
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function startConversation(id: string) {
    if (busy) return;
    setBusy(true);
    try {
      const res = await api.tutorStart(id);
      setPersona(id);
      setMessages([{ role: "ai", text: res.reply }]);
      setStage(res.stage);
      setDone(false);
      setStarted(true);
      setNotice("");
    } catch {
      setNotice("切换角色失败，再试一次。");
    } finally {
      setBusy(false);
    }
  }

  async function runTurn(text: string, startedAt: number, asrMs: number) {
    const clean = text.trim();
    if (!clean || busy || done) return;
    setInput("");
    setNotice("");
    setMessages((prev) => [...prev, { role: "user", text: clean }]);
    setBusy(true);
    try {
      const t1 = performance.now();
      const res = await api.tutorTurn(persona, stage, clean);
      const tutorMs = Math.round(performance.now() - t1);
      setStage(res.stage);
      setDone(res.done);
      setMessages((prev) => {
        const next: Message[] = [...prev, { role: "ai", text: res.reply }];
        if (res.tip) next.push({ role: "tip", text: res.tip });
        return next;
      });

      let ttsMs = 0;
      if (status?.tts.configured) {
        const speech = await voiceApi.speak(res.reply);
        ttsMs = speech.latency_ms;
        const audio = new Audio(`data:${speech.mime};base64,${speech.audio_base64}`);
        audioRef.current?.pause();
        audioRef.current = audio;
        await audio.play().catch(() => undefined);
      } else {
        speak(res.reply);
      }
      const total = Math.round(performance.now() - startedAt);
      setLatencies((prev) =>
        [{ asr: asrMs, tutor: tutorMs, tts: ttsMs, total }, ...prev].slice(0, 5)
      );
    } catch {
      setNotice("这一轮失败了，再试一次。");
    } finally {
      setBusy(false);
    }
  }

  async function handleAudio(blob: Blob) {
    if (busy) return;
    const t0 = performance.now();
    setTranscribing(true);
    setNotice("正在识别…");
    try {
      const audio = await blobToBase64(blob);
      const result = await voiceApi.transcribe(audio, blob.type || "audio/webm");
      setTranscribing(false);
      await runTurn(result.text, t0, result.latency_ms);
    } catch (error) {
      setTranscribing(false);
      const detail = error instanceof VoiceApiError ? error.message : "语音识别失败";
      setNotice(detail);
    }
  }

  async function startRecording() {
    if (!status?.asr.configured || recording || busy || done) return;
    if (!navigator.mediaDevices || typeof MediaRecorder === "undefined") {
      setNotice("当前浏览器不支持录音，请用文字输入。");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "";
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      chunks.current = [];
      rec.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.current.push(event.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        const blob = new Blob(chunks.current, { type: rec.mimeType || "audio/webm" });
        if (blob.size > 0) await handleAudio(blob);
      };
      rec.start();
      recorder.current = rec;
      setRecording(true);
      setNotice("录音中，松开发送。");
    } catch {
      setNotice("没有拿到麦克风权限，请允许后重试。");
    }
  }

  function stopRecording() {
    if (recorder.current?.state === "recording") recorder.current.stop();
    setRecording(false);
  }

  const current = personas.find((item) => item.id === persona) ?? personas[0];
  const canRecord = Boolean(status?.asr.configured);

  return (
    <div data-testid="voice-page" className="mx-auto max-w-3xl pt-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold">语音对话 POC</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            录音 → ASR → 陪练 → TTS，全程记录分段延迟。未配置服务端模型时自动用浏览器语音。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span data-testid="voice-asr-status" className="chip">
            ASR：{status?.asr.configured ? `服务端 ${status.asr.model}` : browserAsr ? "浏览器" : "不可用"}
          </span>
          <span data-testid="voice-tts-status" className="chip">
            TTS：{status?.tts.configured ? `服务端 ${status.tts.model}` : "浏览器"}
          </span>
        </div>
      </div>

      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        {personas.map((item) => (
          <button
            key={item.id}
            onClick={() => startConversation(item.id)}
            disabled={busy}
            className={`card p-4 text-left transition hover:-translate-y-0.5 disabled:opacity-50 ${
              started && persona === item.id ? "ring-2 ring-[var(--ink)]" : ""
            }`}
          >
            <div className="flex items-center gap-2">
              <span
                className="flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold text-white"
                style={{ background: item.color }}
              >
                {item.name[0]}
              </span>
              <div>
                <div className="text-sm font-semibold">{item.name}</div>
                <div className="text-xs text-[var(--muted)]">{item.role}</div>
              </div>
            </div>
          </button>
        ))}
      </div>

      <div className="card mt-6 overflow-hidden">
        <div className="flex items-center justify-between border-b border-[var(--line)] px-5 py-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <span
              className="flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold text-white"
              style={{ background: current.color }}
            >
              {current.name[0]}
            </span>
            {current.name} · {current.role}
          </div>
          <span className="text-xs text-[var(--muted)]">
            {done ? "本轮结束" : `第 ${Math.min(stage + 1, 3)} / 3 轮`}
          </span>
        </div>

        <div className="max-h-[360px] space-y-3 overflow-y-auto p-5">
          {messages.map((message, index) =>
            message.role === "tip" ? (
              <div
                key={index}
                className="mx-auto max-w-[90%] rounded-lg bg-[var(--accent)]/10 px-3 py-2 text-xs text-[var(--accent)]"
              >
                {message.text}
              </div>
            ) : (
              <div
                key={index}
                className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm ${
                  message.role === "ai"
                    ? "rounded-tl-sm bg-[var(--paper-2)]"
                    : "ml-auto rounded-tr-sm bg-[var(--ink)] text-[var(--paper)]"
                }`}
              >
                {message.text}
              </div>
            )
          )}
          <div ref={bottom} />
        </div>

        <div className="space-y-3 border-t border-[var(--line)] p-4">
          <div className="flex gap-2">
            <button
              onPointerDown={startRecording}
              onPointerUp={stopRecording}
              onPointerLeave={stopRecording}
              onPointerCancel={stopRecording}
              disabled={!canRecord || busy || transcribing || done}
              data-testid="voice-record"
              className={`btn shrink-0 px-5 ${recording ? "btn-accent" : "btn-ghost"} disabled:opacity-40`}
              title={canRecord ? "按住录音，松开发送" : "服务端 ASR 未配置"}
            >
              {recording ? "● 松开" : transcribing ? "识别中…" : "🎙 按住说"}
            </button>
            {browserAsr && (
              <button
                onClick={listening ? stopBrowserAsr : startBrowserAsr}
                data-testid="voice-browser-asr"
                className={`btn shrink-0 px-4 ${listening ? "btn-accent" : "btn-ghost"}`}
                title="浏览器语音识别"
              >
                {listening ? "■" : "🌐"}
              </button>
            )}
            <input
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") runTurn(input, performance.now(), 0);
              }}
              placeholder={canRecord ? "也可以直接打字" : "服务端 ASR 未配置，先打字或用浏览器语音"}
              className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]"
            />
            <button
              onClick={() => runTurn(input, performance.now(), 0)}
              disabled={busy || !input.trim() || done}
              className="btn btn-accent shrink-0 disabled:opacity-50"
            >
              发送
            </button>
          </div>
          {notice && <div data-testid="voice-notice" className="text-xs text-[var(--muted)]">{notice}</div>}
        </div>
      </div>

      <div className="card mt-5 p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold">最近 5 轮延迟</h2>
          <span className="text-xs text-[var(--muted)]">毫秒</span>
        </div>
        {latencies.length === 0 ? (
          <p className="mt-2 text-xs text-[var(--muted)]">完成一轮对话后显示 ASR / 对话 / TTS / 总计。</p>
        ) : (
          <table className="mt-3 w-full text-left text-xs">
            <thead className="text-[var(--muted)]">
              <tr>
                <th className="py-1">ASR</th>
                <th>对话</th>
                <th>TTS</th>
                <th>总计</th>
              </tr>
            </thead>
            <tbody>
              {latencies.map((row, index) => (
                <tr key={index} className="border-t border-[var(--line)]">
                  <td className="py-1.5">{row.asr}</td>
                  <td>{row.tutor}</td>
                  <td>{row.tts || "浏览器"}</td>
                  <td className="font-semibold">{row.total}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="mt-4 text-xs leading-6 text-[var(--muted)]">
        ASR 默认用 Groq `whisper-large-v3-turbo`（设置 `GROQ_API_KEY`），可用 `VOICE_ASR_URL` /
        `VOICE_ASR_KEY` / `VOICE_ASR_MODEL` 覆盖；TTS 通过 `VOICE_TTS_URL` / `VOICE_TTS_KEY` /
        `VOICE_TTS_MODEL` / `VOICE_TTS_VOICE` 配置。接口兼容 OpenAI `audio/transcriptions` 与
        `audio/speech`。下一阶段接 LiveKit 实时流与自建 SenseVoice / CosyVoice2。
      </div>
    </div>
  );
}

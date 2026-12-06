"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, api, ensureUser, Quota } from "@/lib/api";
import { QuotaMeter, QuotaNotice } from "@/components/quota";
import { speak, stopSpeaking, useSpeechInput } from "@/lib/useSpeech";

const personas = [
  { id: "sam", name: "Sam", role: "复试考官", desc: "考研复试 / 雅思 Part 3", color: "#d9481c" },
  { id: "alex", name: "Alex", role: "同事", desc: "会议 / 汇报 / 面试", color: "#2f6f4e" },
  { id: "mia", name: "Mia", role: "旅伴", desc: "机场 / 酒店 / 餐厅", color: "#2f4fd8" },
];

type Message = { role: "ai" | "user" | "tip"; text: string };

export default function TutorPage() {
  const [persona, setPersona] = useState("sam");
  const [messages, setMessages] = useState<Message[]>([]);
  const [stage, setStage] = useState(0);
  const [done, setDone] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [started, setStarted] = useState(false);
  const [autoSpeak, setAutoSpeak] = useState(true);
  const [quota, setQuota] = useState<Quota | null>(null);
  const [quotaError, setQuotaError] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const autoStarted = useRef(false);
  const lastTurnAt = useRef(0);
  const { supported: micSupported, listening, start: startMic, stop: stopMic } = useSpeechInput((text) =>
    setInput(text)
  );

  async function loadQuota() {
    try {
      setQuota(await api.quota());
    } catch {
      // quota is advisory on this page; the API still enforces it
    }
  }

  useEffect(() => {
    ensureUser()
      .then(async () => {
        await loadQuota();
        if (autoStarted.current) return;
        const requested = new URLSearchParams(window.location.search).get("persona");
        if (requested && personas.some((item) => item.id === requested)) {
          autoStarted.current = true;
          start(requested).catch(() => undefined);
        }
      })
      .catch(() => undefined);
    return () => stopSpeaking();
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function start(id: string) {
    setBusy(true);
    setQuotaError("");
    try {
      const res = await api.tutorStart(id);
      setPersona(id);
      setMessages([{ role: "ai", text: res.reply }]);
      setStage(res.stage);
      setDone(false);
      setStarted(true);
      lastTurnAt.current = Date.now();
      if (autoSpeak) speak(res.reply);
    } finally {
      setBusy(false);
      await loadQuota();
    }
  }

  async function send() {
    const text = input.trim();
    if (!text || busy || done || quotaExhausted) return;
    setInput("");
    setQuotaError("");
    setMessages((prev) => [...prev, { role: "user", text }]);
    setBusy(true);
    const now = Date.now();
    const durationMs = lastTurnAt.current ? Math.min(60_000, Math.max(1000, now - lastTurnAt.current)) : 3000;
    lastTurnAt.current = now;
    try {
      const res = await api.tutorTurn(persona, stage, text, durationMs);
      setStage(res.stage);
      setMessages((prev) => {
        const next: Message[] = [...prev, { role: "ai", text: res.reply }];
        if (res.tip) next.push({ role: "tip", text: res.tip });
        return next;
      });
      setDone(res.done);
      if (autoSpeak) speak(res.reply);
    } catch (error) {
      if (error instanceof ApiError && error.status === 402) {
        setQuotaError(error.message.replace(/^402:\s*/, ""));
        await loadQuota();
      } else {
        setMessages((prev) => [...prev, { role: "tip", text: "网络开了个小差，再发一次试试。" }]);
      }
    } finally {
      setBusy(false);
      await loadQuota();
    }
  }

  const current = personas.find((p) => p.id === persona) ?? personas[0];
  const quotaExhausted = Boolean(quota && !quota.unlimited && (quota.ai_seconds_remaining ?? 0) <= 0);

  return (
    <div className="mx-auto max-w-3xl pt-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold">AI 陪练</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">选一个角色，直接开口。演示版为文字对话，语音在 App 内。</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <QuotaMeter quota={quota} />
          <button
            onClick={() => {
              setAutoSpeak((value) => !value);
              if (autoSpeak) stopSpeaking();
            }}
            className={`chip ${autoSpeak ? "border-[var(--ink)] text-[var(--ink)]" : ""}`}
          >
            {autoSpeak ? "自动朗读：开" : "自动朗读：关"}
          </button>
          <span className="chip">单轮最多 2 处纠错</span>
        </div>
      </div>

      {quotaError && (
        <div className="mt-4">
          <QuotaNotice message={quotaError} />
        </div>
      )}

      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        {personas.map((p) => (
          <button
            key={p.id}
            onClick={() => start(p.id)}
            className={`card p-4 text-left transition hover:-translate-y-0.5 ${
              started && persona === p.id ? "ring-2 ring-[var(--ink)]" : ""
            }`}
          >
            <div className="flex items-center gap-2">
              <span
                className="flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold text-white"
                style={{ background: p.color }}
              >
                {p.name[0]}
              </span>
              <div>
                <div className="text-sm font-semibold">
                  {p.name} · {p.role}
                </div>
                <div className="text-xs text-[var(--muted)]">{p.desc}</div>
              </div>
            </div>
          </button>
        ))}
      </div>

      {!started ? (
        <div className="card mt-6 p-10 text-center text-[var(--muted)]">选择上方角色开始对话</div>
      ) : (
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
            <span className="text-xs text-[var(--muted)]">{done ? "本轮结束" : `第 ${Math.min(stage + 1, 3)} / 3 轮`}</span>
          </div>

          <div className="max-h-[420px] space-y-3 overflow-y-auto p-5">
            {messages.map((m, i) =>
              m.role === "tip" ? (
                <div key={i} className="mx-auto max-w-[90%] rounded-lg bg-[var(--accent)]/10 px-3 py-2 text-xs text-[var(--accent)]">
                  {m.text}
                </div>
              ) : (
                <div
                  key={i}
                  onClick={() => m.role === "ai" && speak(m.text)}
                  title={m.role === "ai" ? "点击朗读" : undefined}
                  className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm ${
                    m.role === "ai"
                      ? "cursor-pointer rounded-tl-sm bg-[var(--paper-2)] hover:bg-[var(--paper)]"
                      : "ml-auto rounded-tr-sm bg-[var(--ink)] text-[var(--paper)]"
                  }`}
                >
                  {m.text}
                </div>
              )
            )}
            <div ref={bottom} />
          </div>

          <div className="border-t border-[var(--line)] p-4">
            <div className="flex gap-2">
              {micSupported && (
                <button
                  onClick={listening ? stopMic : startMic}
                  className={`btn shrink-0 px-4 ${listening ? "btn-accent" : "btn-ghost"}`}
                  title={listening ? "停止录音" : "语音输入"}
                >
                  {listening ? "■" : "🎤"}
                </button>
              )}
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && send()}
                disabled={done}
                placeholder={done ? "本轮已结束，换一个角色继续" : "用英语回答…"}
                className="flex-1 rounded-full border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)] disabled:opacity-50"
              />
              <button
                onClick={send}
                disabled={busy || done || !input.trim() || quotaExhausted}
                className="btn btn-primary disabled:opacity-40"
              >
                发送
              </button>
            </div>
            <p className="mt-2 text-xs text-[var(--muted)]">演示版不保存对话；正式版默认不留存原始录音。</p>
          </div>
        </div>
      )}
    </div>
  );
}

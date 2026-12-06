"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, ensureUser, Exam, ExamResult } from "@/lib/api";

const tracks = [
  { id: "kaoyan", name: "考研英语二", desc: "长难句 + 熟词僻义 + 复试表达" },
  { id: "workplace", name: "职场英语", desc: "会议 + 邮件 + 面试" },
  { id: "travel", name: "旅游英语", desc: "机场 + 酒店 + 餐厅" },
  { id: "daily", name: "日常口语", desc: "社交 + 兴趣 + 生活" },
];

const typeLabel: Record<string, string> = { choice: "选择", fill: "填空", order: "排序" };

function formatTime(seconds: number) {
  const m = Math.floor(seconds / 60).toString().padStart(2, "0");
  const s = (seconds % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}

export default function ExamPage() {
  const [stage, setStage] = useState<"pick" | "run" | "done">("pick");
  const [track, setTrack] = useState("kaoyan");
  const [exam, setExam] = useState<Exam | null>(null);
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<unknown[]>([]);
  const [remaining, setRemaining] = useState(900);
  const [result, setResult] = useState<ExamResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submitting = useRef(false);

  useEffect(() => {
    ensureUser().catch(() => undefined);
  }, []);

  useEffect(() => {
    if (stage !== "run") return;
    const timer = window.setInterval(() => setRemaining((value) => Math.max(0, value - 1)), 1000);
    return () => window.clearInterval(timer);
  }, [stage]);

  useEffect(() => {
    if (stage === "run" && remaining === 0) submit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [remaining, stage]);

  async function start() {
    setBusy(true);
    setError("");
    try {
      const created = await api.createExam(track, 8);
      setExam(created);
      setAnswers(new Array(created.total).fill(null));
      setIndex(0);
      setRemaining(created.seconds);
      setResult(null);
      setStage("run");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!exam || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    try {
      const payload = answers.map((value) => (value === null ? "" : value));
      const res = await api.submitExam(exam.id, payload);
      setResult(res);
      setStage("done");
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
      submitting.current = false;
    }
  }

  function setAnswer(value: unknown) {
    setAnswers((prev) => prev.map((item, i) => (i === index ? value : item)));
  }

  if (stage === "pick") {
    return (
      <div className="mx-auto max-w-3xl pt-4">
        <h1 className="font-display text-3xl font-bold">模考</h1>
        <p className="mt-1 text-sm text-[var(--muted)]">8 道客观题 · 15 分钟 · 交卷后逐题回顾。</p>
        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          {tracks.map((item) => (
            <button
              key={item.id}
              onClick={() => setTrack(item.id)}
              className={`card p-5 text-left transition ${
                track === item.id ? "ring-2 ring-[var(--ink)]" : "hover:-translate-y-0.5"
              }`}
            >
              <div className="font-semibold">{item.name}</div>
              <div className="mt-1 text-sm text-[var(--muted)]">{item.desc}</div>
            </button>
          ))}
        </div>
        {error && <div className="mt-4 text-sm text-[var(--accent)]">{error}</div>}
        <button onClick={start} disabled={busy} className="btn btn-accent mt-6 w-full disabled:opacity-50">
          {busy ? "组卷中…" : "开始模考"}
        </button>
      </div>
    );
  }

  if (stage === "done" && result) {
    return (
      <div className="mx-auto max-w-2xl pt-4">
        <div className="card p-8 text-center">
          <div className="text-sm text-[var(--muted)]">模考完成</div>
          <div className="font-display mt-2 text-6xl font-bold text-[var(--accent)]">{result.score}</div>
          <div className="mt-1 text-sm text-[var(--muted)]">
            答对 {result.correct} / {result.total} · +{result.xp_earned} XP
          </div>
          <div className="mt-6 flex justify-center gap-3">
            <button onClick={() => setStage("pick")} className="btn btn-primary">
              再来一套
            </button>
            <Link href="/learn" className="btn btn-ghost">
              返回学习
            </Link>
          </div>
        </div>

        <div className="mt-6 space-y-3">
          {result.detail.map((item) => (
            <div key={item.id} className="card p-4">
              <div className="flex items-start gap-3">
                <span
                  className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs ${
                    item.correct ? "bg-[var(--green)] text-white" : "bg-[var(--accent)] text-white"
                  }`}
                >
                  {item.correct ? "✓" : "✕"}
                </span>
                <div className="min-w-0">
                  <div className="text-sm font-medium">{item.prompt}</div>
                  <div className="mt-2 text-xs text-[var(--muted)]">
                    你的答案：{String(item.your_answer) || "未作答"}
                  </div>
                  {!item.correct && (
                    <div className="mt-1 text-xs text-[var(--green)]">正确答案：{item.correct_answer}</div>
                  )}
                  {item.explain && <div className="mt-2 text-xs text-[var(--muted)]">{item.explain}</div>}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (!exam) return null;
  const question = exam.questions[index];
  const answered = answers.filter((value) => value !== null && value !== "").length;
  const value = answers[index];

  return (
    <div className="mx-auto max-w-2xl pt-4">
      <div className="flex items-center justify-between text-sm">
        <span className="text-[var(--muted)]">
          {tracks.find((t) => t.id === exam.track)?.name} · {index + 1} / {exam.total}
        </span>
        <span className={`font-mono ${remaining < 60 ? "text-[var(--accent)]" : "text-[var(--muted)]"}`}>
          {formatTime(remaining)}
        </span>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-[var(--paper-2)]">
        <div
          className="h-full rounded-full bg-[var(--accent)] transition-all"
          style={{ width: `${((index + 1) / exam.total) * 100}%` }}
        />
      </div>

      <div className="mt-4 flex flex-wrap gap-1">
        {exam.questions.map((item, i) => (
          <button
            key={item.id}
            onClick={() => setIndex(i)}
            className={`h-7 w-7 rounded-md text-xs ${
              i === index
                ? "bg-[var(--ink)] text-[var(--paper)]"
                : answers[i] !== null && answers[i] !== ""
                  ? "bg-[var(--green)]/15 text-[var(--green)]"
                  : "bg-[var(--paper-2)] text-[var(--muted)]"
            }`}
          >
            {i + 1}
          </button>
        ))}
      </div>

      <div className="card mt-4 p-6">
        <div className="flex items-center gap-2 text-xs text-[var(--muted)]">
          <span className="chip">{typeLabel[question.type]}</span>
          <span>{question.lesson_title}</span>
        </div>
        <h1 className="font-display mt-4 text-xl font-bold leading-snug">{question.prompt}</h1>

        {question.type === "choice" && (
          <div className="mt-5 space-y-2">
            {question.options?.map((option, i) => (
              <button
                key={option}
                onClick={() => setAnswer(i)}
                className={`w-full rounded-xl border px-4 py-3 text-left text-sm transition ${
                  value === i
                    ? "border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]"
                    : "border-[var(--line)] bg-white hover:bg-[var(--paper-2)]"
                }`}
              >
                <span className="mr-2 text-xs opacity-50">{"ABCD"[i]}</span>
                {option}
              </button>
            ))}
          </div>
        )}

        {question.type === "fill" && (
          <input
            value={typeof value === "string" ? value : ""}
            onChange={(e) => setAnswer(e.target.value)}
            placeholder="输入答案"
            className="mt-5 w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]"
          />
        )}

        {question.type === "order" && (
          <div className="mt-5 space-y-3">
            <div className="min-h-12 rounded-xl border border-dashed border-[var(--line)] bg-white p-3">
              {Array.isArray(value) && value.length > 0 ? (
                <div className="flex flex-col gap-2">
                  {value.map((item, i) => (
                    <button
                      key={`${item}-${i}`}
                      onClick={() => setAnswer(value.filter((_, j) => j !== i))}
                      className="rounded-lg bg-[var(--ink)] px-3 py-2 text-left text-sm text-[var(--paper)]"
                    >
                      {i + 1}. {item}
                    </button>
                  ))}
                </div>
              ) : (
                <span className="text-sm text-[var(--muted)]">按顺序点击下方句子</span>
              )}
            </div>
            <div className="flex flex-col gap-2">
              {question.items
                ?.filter((item) => !(Array.isArray(value) && value.includes(item)))
                .map((item) => (
                  <button
                    key={item}
                    onClick={() => setAnswer([...(Array.isArray(value) ? value : []), item])}
                    className="rounded-lg border border-[var(--line)] bg-white px-3 py-2 text-left text-sm hover:bg-[var(--paper-2)]"
                  >
                    {item}
                  </button>
                ))}
            </div>
          </div>
        )}
      </div>

      {error && <div className="mt-3 text-sm text-[var(--accent)]">{error}</div>}

      <div className="mt-4 flex gap-2">
        <button
          onClick={() => setIndex(Math.max(0, index - 1))}
          disabled={index === 0}
          className="btn btn-ghost flex-1 disabled:opacity-40"
        >
          上一题
        </button>
        {index + 1 < exam.total ? (
          <button onClick={() => setIndex(index + 1)} className="btn btn-primary flex-1">
            下一题
          </button>
        ) : (
          <button onClick={submit} disabled={busy} className="btn btn-accent flex-1 disabled:opacity-50">
            {busy ? "判分中…" : `交卷（已答 ${answered}/${exam.total}）`}
          </button>
        )}
      </div>
      {index + 1 < exam.total && (
        <button onClick={submit} disabled={busy} className="mt-2 w-full text-xs text-[var(--muted)] underline">
          提前交卷
        </button>
      )}
    </div>
  );
}

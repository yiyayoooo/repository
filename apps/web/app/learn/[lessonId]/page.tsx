"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, ensureUser, Lesson, notifyUserChanged } from "@/lib/api";
import { useSpeechInput } from "@/lib/useSpeech";

type Feedback = { correct: boolean; score: number; expected: string; explain: string };

const typeLabel: Record<string, string> = {
  choice: "选择",
  fill: "填空",
  order: "排序",
  retell: "复述",
};

export default function LessonPage() {
  const params = useParams();
  const lessonId = String(params.lessonId);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [index, setIndex] = useState(0);
  const [choice, setChoice] = useState<number | null>(null);
  const [fill, setFill] = useState("");
  const [order, setOrder] = useState<string[]>([]);
  const [retell, setRetell] = useState("");
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [results, setResults] = useState<number[]>([]);
  const [finished, setFinished] = useState<null | { xp: number; streak: number; score: number }>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { supported: micSupported, listening, start: startMic, stop: stopMic } = useSpeechInput((text) =>
    setRetell(text)
  );

  useEffect(() => {
    ensureUser().catch(() => undefined);
    api
      .lesson(lessonId)
      .then(setLesson)
      .catch((e) => setError(String(e)));
  }, [lessonId]);

  const activity = lesson?.activities[index];
  const progress = lesson ? ((index + (feedback ? 1 : 0)) / lesson.activities.length) * 100 : 0;

  const answer = useMemo(() => {
    if (!activity) return null;
    if (activity.type === "choice") return choice;
    if (activity.type === "fill") return fill;
    if (activity.type === "order") return order;
    return retell;
  }, [activity, choice, fill, order, retell]);

  const canCheck =
    activity &&
    ((activity.type === "choice" && choice !== null) ||
      (activity.type === "fill" && fill.trim().length > 0) ||
      (activity.type === "order" && order.length === (activity.items?.length ?? 0)) ||
      (activity.type === "retell" && retell.trim().length > 0));

  async function check() {
    if (!activity || !canCheck) return;
    setBusy(true);
    setError("");
    try {
      const res = await api.answer(lessonId, index, answer);
      setFeedback(res);
      setResults((prev) => [...prev, res.score]);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function next() {
    if (!lesson) return;
    setFeedback(null);
    setChoice(null);
    setFill("");
    setOrder([]);
    setRetell("");
    if (index + 1 < lesson.activities.length) {
      setIndex(index + 1);
      return;
    }
    setBusy(true);
    try {
      const avg = Math.round(results.reduce((a, b) => a + b, 0) / Math.max(1, results.length));
      const res = await api.complete(lessonId, avg);
      notifyUserChanged();
      setFinished({ xp: res.xp_earned, streak: res.streak, score: res.score });
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (error && !lesson) {
    return <div className="pt-20 text-center text-[var(--muted)]">课程加载失败：{error}</div>;
  }
  if (!lesson) return <div className="pt-20 text-center text-[var(--muted)]">加载中…</div>;

  if (finished) {
    return (
      <div className="mx-auto max-w-xl pt-10">
        <div data-testid="lesson-complete" className="card p-8 text-center">
          <div className="text-sm text-[var(--muted)]">课时完成</div>
          <div data-testid="lesson-score" className="font-display mt-2 text-6xl font-bold text-[var(--green)]">{finished.score}</div>
          <div className="mt-2 text-sm text-[var(--muted)]">综合得分</div>
          <div className="mt-6 flex justify-center gap-3">
            <span data-testid="xp-earned" className="chip">+{finished.xp} XP</span>
            <span data-testid="streak-earned" className="chip">🔥 {finished.streak} 天</span>
          </div>
          <div className="mt-8 flex flex-col gap-3">
            <Link href="/learn" className="btn btn-primary">
              返回学习页
            </Link>
            <Link href="/tutor" className="btn btn-ghost">
              去和 AI 练一轮
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (!activity) return null;

  return (
    <div className="mx-auto max-w-2xl pt-4">
      <div className="flex items-center justify-between text-sm">
        <Link href="/learn" className="text-[var(--muted)] hover:underline">
          ← 返回
        </Link>
        <span className="text-[var(--muted)]">
          {index + 1} / {lesson.activities.length}
        </span>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-[var(--paper-2)]">
        <div className="h-full rounded-full bg-[var(--accent)] transition-all" style={{ width: `${progress}%` }} />
      </div>

      <div className="mt-6 flex items-center gap-2 text-xs text-[var(--muted)]">
        <span className="chip">{typeLabel[activity.type]}</span>
        <span>{lesson.title}</span>
      </div>

      <div className="card mt-4 p-7">
        <h1 data-testid="activity-prompt" className="font-display text-2xl font-bold leading-snug">{activity.prompt}</h1>

        {activity.type === "choice" && (
          <div className="mt-6 space-y-3">
            {activity.options?.map((option, i) => (
              <button
                key={option}
                data-testid={`choice-option-${i}`}
                onClick={() => !feedback && setChoice(i)}
                disabled={!!feedback}
                className={`w-full rounded-xl border px-4 py-3 text-left transition ${
                  choice === i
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

        {activity.type === "fill" && (
          <input
            value={fill}
            data-testid="fill-input"
            onChange={(e) => setFill(e.target.value)}
            disabled={!!feedback}
            placeholder="输入答案"
            className="mt-6 w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 outline-none focus:border-[var(--ink)]"
          />
        )}

        {activity.type === "order" && (
          <div className="mt-6 space-y-4">
            <div className="min-h-12 rounded-xl border border-dashed border-[var(--line)] bg-white p-3">
              {order.length === 0 ? (
                <span className="text-sm text-[var(--muted)]">按顺序点击下方句子</span>
              ) : (
                <div className="flex flex-col gap-2">
                  {order.map((item, i) => (
                    <button
                      key={`${item}-${i}`}
                      onClick={() => !feedback && setOrder(order.filter((_, j) => j !== i))}
                      className="rounded-lg bg-[var(--ink)] px-3 py-2 text-left text-sm text-[var(--paper)]"
                    >
                      {i + 1}. {item}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div data-testid="order-pool" className="flex flex-col gap-2">
              {activity.items
                ?.filter((item) => !order.includes(item))
                .map((item) => (
                  <button
                    key={item}
                    onClick={() => !feedback && setOrder([...order, item])}
                    className="rounded-lg border border-[var(--line)] bg-white px-3 py-2 text-left text-sm hover:bg-[var(--paper-2)]"
                  >
                    {item}
                  </button>
                ))}
            </div>
          </div>
        )}

        {activity.type === "retell" && (
          <div>
            {micSupported && (
              <button
                onClick={listening ? stopMic : startMic}
                disabled={!!feedback}
                className={`btn mb-2 px-4 py-2 text-sm ${listening ? "btn-accent" : "btn-ghost"}`}
              >
                {listening ? "■ 停止录音" : "🎤 语音作答"}
              </button>
            )}
          <textarea
            value={retell}
            data-testid="retell-input"
            onChange={(e) => setRetell(e.target.value)}
            disabled={!!feedback}
            rows={4}
            placeholder="用英语写下来（语音版将在 App 内提供）"
            className="mt-2 w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 outline-none focus:border-[var(--ink)]"
          />
          </div>
        )}

        {feedback && (
          <div
            data-testid="answer-feedback"
            className={`mt-6 rounded-xl border p-4 ${
              feedback.correct
                ? "border-[var(--green)]/30 bg-[var(--green)]/5"
                : "border-[var(--accent)]/30 bg-[var(--accent)]/5"
            }`}
          >
            <div className="flex items-center justify-between text-sm font-semibold">
              <span>{feedback.correct ? "答对了" : "再试一次也没关系"}</span>
              <span>{feedback.score} 分</span>
            </div>
            {feedback.expected && (
              <div className="mt-2 text-sm text-[var(--muted)]">参考：{feedback.expected}</div>
            )}
            {feedback.explain && <div className="mt-2 text-sm">{feedback.explain}</div>}
            {!feedback.correct && (
              <div className="mt-2 text-xs text-[var(--muted)]">已加入错题本，明天可到复习页重做。</div>
            )}
          </div>
        )}

        {error && <div className="mt-4 text-sm text-[var(--accent)]">{error}</div>}

        <div className="mt-6 flex gap-3">
          {!feedback ? (
            <button
              onClick={check}
              disabled={!canCheck || busy}
              data-testid="check-answer"
              className="btn btn-primary flex-1 disabled:opacity-40"
            >
              {busy ? "判分中…" : "检查"}
            </button>
          ) : (
            <button
              onClick={next}
              disabled={busy}
              data-testid="next-activity"
              className="btn btn-accent flex-1 disabled:opacity-40"
            >
              {index + 1 === lesson.activities.length ? (busy ? "结算中…" : "完成课时") : "下一题"}
            </button>
          )}
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-2 text-xs text-[var(--muted)]">
        {lesson.objectives.map((o) => (
          <span key={o} className="chip">
            {o}
          </span>
        ))}
      </div>
    </div>
  );
}

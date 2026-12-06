"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ensureUser, ReviewItem, ReviewRating } from "@/lib/api";

const typeLabel: Record<string, string> = {
  choice: "选择",
  fill: "填空",
  order: "排序",
  retell: "复述",
  listen: "听力",
  shadow: "跟读",
};

const ratings: { value: ReviewRating; label: string; hint: string; className: string }[] = [
  { value: "again", label: "再来一次", hint: "明天再见", className: "btn-ghost" },
  { value: "hard", label: "困难", hint: "间隔小步加", className: "btn-ghost" },
  { value: "good", label: "一般", hint: "按难度推进", className: "btn-primary" },
  { value: "easy", label: "简单", hint: "间隔拉长", className: "btn-accent" },
];

function dueLabel(days: number) {
  return days <= 1 ? "明天" : `${days} 天后`;
}

export default function ReviewPage() {
  const [items, setItems] = useState<ReviewItem[] | null>(null);
  const [index, setIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [nextDue, setNextDue] = useState("");

  useEffect(() => {
    ensureUser()
      .then(() => api.reviewQueue())
      .then((data) => setItems(data.items))
      .catch((e) => setError(String(e)));
  }, []);

  async function rate(rating: ReviewRating) {
    if (!items) return;
    const current = items[index];
    setBusy(true);
    setError("");
    try {
      const res = await api.rateReview(current.id, rating);
      setNextDue(dueLabel(res.item.interval_days));
      setRevealed(false);
      setIndex((value) => value + 1);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (error && !items) {
    return <div className="pt-20 text-center text-[var(--muted)]">复习队列加载失败：{error}</div>;
  }
  if (!items) return <div className="pt-20 text-center text-[var(--muted)]">加载中…</div>;

  if (items.length === 0) {
    return (
      <div className="mx-auto max-w-xl pt-10">
        <div className="card p-10 text-center">
          <div className="text-sm text-[var(--muted)]">错题本</div>
          <h1 className="font-display mt-2 text-3xl font-bold">今天没有到期错题</h1>
          <p className="mt-3 text-sm text-[var(--muted)]">
            答错的题会自动进入错题本，并按 SM-2 间隔在到期后回到这里。
          </p>
          <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
            <Link href="/learn" className="btn btn-primary">
              去学习一节课
            </Link>
            <Link href="/tutor" className="btn btn-ghost">
              去和 AI 练一轮
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (index >= items.length) {
    return (
      <div className="mx-auto max-w-xl pt-10">
        <div className="card p-10 text-center">
          <div className="text-sm text-[var(--muted)]">本轮复习完成</div>
          <div className="font-display mt-2 text-6xl font-bold text-[var(--green)]">{items.length}</div>
          <div className="mt-2 text-sm text-[var(--muted)]">道题已安排下次复习</div>
          <p className="mt-4 text-sm text-[var(--muted)]">刚才最后一题安排到 {nextDue || "稍后"}。</p>
          <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
            <Link href="/learn" className="btn btn-primary">
              继续学习
            </Link>
            <Link href="/" className="btn btn-ghost">
              返回首页
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const item = items[index];
  const progress = ((index + (revealed ? 1 : 0)) / items.length) * 100;

  return (
    <div className="mx-auto max-w-2xl pt-4">
      <div className="flex items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold">错题复习</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">按到期时间排序 · 先回想，再看答案</p>
        </div>
        <span className="chip">{items.length} 题到期</span>
      </div>

      <div className="mt-4 flex items-center justify-between text-sm text-[var(--muted)]">
        <span>
          {index + 1} / {items.length}
        </span>
        <span>{item.lesson_title ?? item.lesson_id}</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[var(--paper-2)]">
        <div className="h-full rounded-full bg-[var(--accent)] transition-all" style={{ width: `${progress}%` }} />
      </div>

      <div className="card mt-5 p-7">
        <div className="flex items-center gap-2 text-xs text-[var(--muted)]">
          <span className="chip">{typeLabel[item.activity_type] ?? item.activity_type}</span>
          <span>第 {item.activity_index + 1} 题</span>
        </div>
        <h2 className="font-display mt-4 text-2xl font-bold leading-snug">{item.prompt}</h2>

        {!revealed ? (
          <button onClick={() => setRevealed(true)} className="btn btn-primary mt-8 w-full">
            显示答案
          </button>
        ) : (
          <div className="mt-6 space-y-3">
            <div className="rounded-xl border border-[var(--accent)]/30 bg-[var(--accent)]/5 p-4">
              <div className="text-xs text-[var(--muted)]">你的答案</div>
              <div className="mt-1 text-sm">{item.user_answer}</div>
            </div>
            <div className="rounded-xl border border-[var(--green)]/30 bg-[var(--green)]/5 p-4">
              <div className="text-xs text-[var(--muted)]">正确答案</div>
              <div className="mt-1 text-sm">{item.correct_answer}</div>
            </div>
            <div>
              <div className="mt-5 text-xs text-[var(--muted)]">这次记得怎么样？</div>
              <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {ratings.map((rating) => (
                  <button
                    key={rating.value}
                    onClick={() => rate(rating.value)}
                    disabled={busy}
                    className={`btn flex-col gap-0.5 px-3 py-2 text-sm disabled:opacity-40 ${rating.className}`}
                  >
                    <span>{rating.label}</span>
                    <span className="text-[10px] font-normal opacity-60">{rating.hint}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {error && <div className="mt-4 text-sm text-[var(--accent)]">{error}</div>}
      </div>

      <p className="mt-4 text-center text-xs text-[var(--muted)]">
        答对一次，间隔会变长；忘记就回到 1 天，明天再来。
      </p>
    </div>
  );
}

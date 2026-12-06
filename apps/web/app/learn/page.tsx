"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, ensureUser, GrowthToday, LessonSummary, Quota, Track, User } from "@/lib/api";
import { QuotaMeter } from "@/components/quota";

export default function LearnPage() {
  const [user, setUser] = useState<User | null>(null);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [lessons, setLessons] = useState<LessonSummary[]>([]);
  const [completed, setCompleted] = useState<Set<string>>(new Set());
  const [growth, setGrowth] = useState<GrowthToday | null>(null);
  const [quota, setQuota] = useState<Quota | null>(null);
  const [active, setActive] = useState("kaoyan");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const track = new URLSearchParams(window.location.search).get("track");
    if (track) setActive(track);
    (async () => {
      const u = await ensureUser();
      const [t, l, m, g, q] = await Promise.all([
        api.tracks(),
        api.lessons(),
        api.me(),
        api.growthToday(),
        api.quota().catch(() => null),
      ]);
      if (!active) return;
      setUser(u);
      setTracks(t.tracks);
      setLessons(l.lessons);
      setCompleted(new Set(m.attempts.map((a) => a.lesson_id)));
      setGrowth(g);
      setQuota(q);
    })()
      .catch(() => undefined)
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const visible = useMemo(() => lessons.filter((l) => l.track === active), [lessons, active]);
  const track = tracks.find((t) => t.id === active);

  if (loading) return <div data-testid="learn-loading" className="pt-20 text-center text-[var(--muted)]">加载中…</div>;

  return (
    <div data-testid="learn-page" className="space-y-8 pt-4">
      <div className="flex justify-end">
        <QuotaMeter quota={quota} />
      </div>
      <section className="grid gap-4 md:grid-cols-3">
        <div className="card p-5">
          <div className="text-sm text-[var(--muted)]">今天的学习</div>
          <div className="font-display mt-1 text-3xl font-bold">{user?.streak ?? 0} 天连续</div>
          <div className="mt-2 text-sm text-[var(--muted)]">
            {completed.size} / {lessons.length} 节课完成 · {user?.xp ?? 0} XP
          </div>
          <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-[var(--paper-2)]">
            <div
              className="h-full rounded-full bg-[var(--green)]"
              style={{ width: `${lessons.length ? (completed.size / lessons.length) * 100 : 0}%` }}
            />
          </div>
          <div className="mt-3 text-xs text-[var(--muted)]">
            冻结卡 {growth?.freeze_cards ?? 0} 张 · 漏学一天自动使用（每周最多 1 次）
          </div>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between">
            <div className="text-sm text-[var(--muted)]">今日任务</div>
            <span className="text-xs text-[var(--muted)]">{growth?.xp ?? 0} XP</span>
          </div>
          <div className="mt-3 space-y-2">
            {growth?.tasks.map((task) => (
              <div key={task.id} className="flex items-center gap-2 text-sm">
                <span
                  className={`flex h-5 w-5 items-center justify-center rounded-full text-[10px] ${
                    task.done ? "bg-[var(--green)] text-white" : "border border-[var(--line)] text-[var(--muted)]"
                  }`}
                >
                  {task.done ? "✓" : ""}
                </span>
                <span className={task.done ? "text-[var(--muted)] line-through" : ""}>{task.label}</span>
                <span className="ml-auto text-xs text-[var(--muted)]">
                  {task.progress}/{task.target}
                </span>
              </div>
            ))}
          </div>
          <Link href="/exam" className="mt-3 inline-block text-sm underline underline-offset-4">
            去模考 →
          </Link>
          <Link href="/review" className="mt-3 ml-4 inline-block text-sm underline underline-offset-4">
            去复习 →
          </Link>
        </div>

        <div className="card p-5">
          <div className="text-sm text-[var(--muted)]">本周</div>
          <div className="font-display mt-1 text-3xl font-bold">{growth?.week_xp ?? 0} XP</div>
          <div className="mt-2 text-sm text-[var(--muted)]">当前计划：{user?.plan ?? "free"}</div>
          <div className="mt-3 flex flex-wrap gap-3 text-sm">
            <Link href="/leaderboard" className="underline underline-offset-4">
              周榜
            </Link>
            <Link href="/pricing" className="underline underline-offset-4">
              管理订阅
            </Link>
            <Link href="/tutor" className="underline underline-offset-4">
              去陪练
            </Link>
          </div>
        </div>
      </section>

      <section>
        <div className="flex flex-wrap gap-2">
          {tracks.map((t) => (
            <button
              key={t.id}
              onClick={() => setActive(t.id)}
              className={`rounded-full px-4 py-2 text-sm transition ${
                active === t.id
                  ? "bg-[var(--ink)] text-[var(--paper)]"
                  : "bg-white text-[var(--muted)] hover:bg-[var(--paper-2)]"
              }`}
            >
              {t.name}
            </button>
          ))}
        </div>
        {track && <p className="mt-3 text-sm text-[var(--muted)]">{track.desc}</p>}
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        {visible.map((lesson) => {
          const isDone = completed.has(lesson.id);
          return (
            <Link
              key={lesson.id}
              href={`/learn/${lesson.id}`}
              data-testid={`lesson-card-${lesson.id}`}
              className="card group p-5 transition hover:-translate-y-0.5"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-xs text-[var(--muted)]">
                    {lesson.cefr} · {lesson.minutes} 分钟 · {lesson.activity_count} 个活动
                  </div>
                  <h3 className="mt-2 text-lg font-semibold">{lesson.title}</h3>
                  <p className="mt-1 text-sm text-[var(--muted)]">{lesson.subtitle}</p>
                </div>
                <span
                  className={`shrink-0 rounded-full px-3 py-1 text-xs ${
                    isDone ? "bg-[var(--green)] text-white" : "bg-[var(--paper-2)] text-[var(--muted)]"
                  }`}
                >
                  {isDone ? "已完成" : "开始"}
                </span>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                {lesson.objectives.map((o) => (
                  <span key={o} className="chip text-xs">
                    {o}
                  </span>
                ))}
              </div>
            </Link>
          );
        })}
      </section>
    </div>
  );
}

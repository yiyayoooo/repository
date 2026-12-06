"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, ensureUser, LessonSummary, Track, User } from "@/lib/api";

export default function LearnPage() {
  const [user, setUser] = useState<User | null>(null);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [lessons, setLessons] = useState<LessonSummary[]>([]);
  const [completed, setCompleted] = useState<Set<string>>(new Set());
  const [active, setActive] = useState("kaoyan");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const track = new URLSearchParams(window.location.search).get("track");
    if (track) setActive(track);
    Promise.all([ensureUser(), api.tracks(), api.lessons(), api.me()])
      .then(([u, t, l, m]) => {
        setUser(u);
        setTracks(t.tracks);
        setLessons(l.lessons);
        setCompleted(new Set(m.attempts.map((a) => a.lesson_id)));
      })
      .catch(() => undefined)
      .finally(() => setLoading(false));
  }, []);

  const visible = useMemo(() => lessons.filter((l) => l.track === active), [lessons, active]);
  const track = tracks.find((t) => t.id === active);

  if (loading) return <div className="pt-20 text-center text-[var(--muted)]">加载中…</div>;

  return (
    <div className="space-y-8 pt-4">
      <section className="grid gap-4 sm:grid-cols-4">
        <div className="card p-5 sm:col-span-2">
          <div className="text-sm text-[var(--muted)]">今天的学习</div>
          <div className="font-display mt-1 text-3xl font-bold">{user?.streak ?? 0} 天连续</div>
          <div className="mt-2 text-sm text-[var(--muted)]">
            {completed.size} / {lessons.length} 节课已完成 · {user?.xp ?? 0} XP
          </div>
          <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-[var(--paper-2)]">
            <div
              className="h-full rounded-full bg-[var(--green)]"
              style={{ width: `${lessons.length ? (completed.size / lessons.length) * 100 : 0}%` }}
            />
          </div>
        </div>
        <div className="card p-5">
          <div className="text-sm text-[var(--muted)]">当前计划</div>
          <div className="font-display mt-1 text-2xl font-bold capitalize">{user?.plan ?? "free"}</div>
          <Link href="/pricing" className="mt-3 inline-block text-sm underline underline-offset-4">
            管理订阅
          </Link>
        </div>
        <div className="card p-5">
          <div className="text-sm text-[var(--muted)]">AI 对话</div>
          <div className="font-display mt-1 text-2xl font-bold">3 个角色</div>
          <Link href="/tutor" className="mt-3 inline-block text-sm underline underline-offset-4">
            去练口语 →
          </Link>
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

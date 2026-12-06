"use client";

import { useEffect, useState } from "react";
import { api, ensureUser } from "@/lib/api";

type Data = Awaited<ReturnType<typeof api.leaderboard>>;

export default function LeaderboardPage() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    ensureUser().catch(() => undefined);
    api
      .leaderboard()
      .then(setData)
      .catch((e) => setError(String(e)));
  }, []);

  if (error) return <div className="pt-20 text-center text-[var(--muted)]">周榜加载失败：{error}</div>;
  if (!data) return <div className="pt-20 text-center text-[var(--muted)]">加载中…</div>;

  return (
    <div className="mx-auto max-w-2xl pt-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold">本周排行榜</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            按本周获得的 XP 排序 · 起始 {data.week_start} · 仅同区域
          </p>
        </div>
        <span className="chip">每周一重置</span>
      </div>

      <div className="card mt-6 flex items-center justify-between p-5">
        <div>
          <div className="text-sm text-[var(--muted)]">我的排名</div>
          <div className="font-display mt-1 text-3xl font-bold">#{data.me.rank}</div>
        </div>
        <div className="text-right">
          <div className="text-sm text-[var(--muted)]">本周 XP</div>
          <div className="font-display mt-1 text-3xl font-bold">{data.me.xp}</div>
        </div>
      </div>

      <div className="card mt-4 overflow-hidden">
        {data.entries.length === 0 ? (
          <div className="p-10 text-center text-[var(--muted)]">本周还没有人上榜，完成一节课就能进榜。</div>
        ) : (
          <ul>
            {data.entries.map((entry, index) => {
              const me = entry.id === data.me.id;
              return (
                <li
                  key={entry.id}
                  className={`flex items-center gap-4 border-b border-[var(--line)] px-5 py-3 last:border-0 ${
                    me ? "bg-[var(--accent)]/5" : ""
                  }`}
                >
                  <span
                    className={`w-8 text-center font-display text-lg font-bold ${
                      index === 0 ? "text-[var(--accent)]" : "text-[var(--muted)]"
                    }`}
                  >
                    {index + 1}
                  </span>
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--ink)] text-xs font-bold text-[var(--paper)]">
                    {entry.name.slice(0, 1)}
                  </span>
                  <span className="flex-1 truncate text-sm">
                    {entry.name}
                    {me && <span className="ml-2 text-xs text-[var(--accent)]">我</span>}
                  </span>
                  <span className="text-sm font-semibold">{entry.xp} XP</span>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <p className="mt-4 text-center text-xs text-[var(--muted)]">
        排行榜只统计学习行为，付费不带来 XP 加成。
      </p>
    </div>
  );
}

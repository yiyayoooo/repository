"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Stats = Awaited<ReturnType<typeof api.adminStats>>;

const trackName: Record<string, string> = {
  kaoyan: "考研英语二",
  workplace: "职场",
  travel: "旅游",
  daily: "日常",
};

export default function AdminPage() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [funnel, setFunnel] = useState<Awaited<ReturnType<typeof api.adminFunnel>> | null>(null);
  const [retention, setRetention] = useState<Awaited<ReturnType<typeof api.adminRetention>> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.adminStats(), api.adminFunnel(30), api.adminRetention(56)])
      .then(([nextStats, nextFunnel, nextRetention]) => {
        setStats(nextStats);
        setFunnel(nextFunnel);
        setRetention(nextRetention);
      })
      .catch((e) => setError(String(e)));
  }, []);

  if (error) return <div className="pt-20 text-center text-[var(--muted)]">后台数据加载失败：{error}</div>;
  if (!stats || !funnel || !retention) return <div className="pt-20 text-center text-[var(--muted)]">加载中…</div>;

  const maxLessons = Math.max(1, ...Object.values(stats.lessons_by_track));
  const registered = Math.max(1, funnel.counts.registered);
  const recentCohorts = retention.cohorts.slice(-14).reverse();

  return (
    <div className="space-y-8 pt-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-bold">运营后台</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">演示数据 · 实时来自 API</p>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/admin/content" className="btn btn-ghost">
            课程管理
          </Link>
          <span className="chip">只读视图</span>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {[
          ["总用户", stats.users],
          ["注册", stats.registered],
          ["今日活跃", stats.active_today],
          ["完成课时", stats.attempts],
          ["模考", stats.exams],
          ["平均分", stats.avg_score],
        ].map(([label, value]) => (
          <div key={String(label)} className="card p-5">
            <div className="text-sm text-[var(--muted)]">{label}</div>
            <div className="font-display mt-1 text-3xl font-bold">{value}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card p-5">
          <div className="flex items-baseline justify-between">
            <div className="text-sm font-semibold">转化漏斗</div>
            <div className="text-xs text-[var(--muted)]">最近 {funnel.days} 天注册用户</div>
          </div>
          <div className="mt-4 space-y-4">
            {funnel.steps.map((step) => (
              <div key={step.key}>
                <div className="flex justify-between text-sm">
                  <span>{step.label}</span>
                  <span className="text-[var(--muted)]">
                    {step.count} · {(step.rate * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-[var(--paper-2)]">
                  <div
                    className="h-full rounded-full bg-[var(--accent)]"
                    style={{ width: `${Math.min(100, (step.count / registered) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
            {funnel.steps.length === 0 && <div className="text-sm text-[var(--muted)]">暂无数据</div>}
          </div>
        </div>

        <div className="card p-5">
          <div className="flex items-baseline justify-between">
            <div className="text-sm font-semibold">注册留存</div>
            <div className="text-xs text-[var(--muted)]">最近 8 周 · D1 {(retention.summary.d1_rate * 100).toFixed(1)}% · D7 {(retention.summary.d7_rate * 100).toFixed(1)}%</div>
          </div>
          {recentCohorts.length === 0 ? (
            <div className="mt-4 text-sm text-[var(--muted)]">暂无足够注册数据</div>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-[var(--muted)]">
                  <tr>
                    <th className="py-2 pr-3 font-medium">注册日</th>
                    <th className="py-2 pr-3 font-medium">人数</th>
                    <th className="py-2 pr-3 font-medium">D1</th>
                    <th className="py-2 font-medium">D7</th>
                  </tr>
                </thead>
                <tbody>
                  {recentCohorts.map((cohort) => (
                    <tr key={cohort.date} className="border-t border-[var(--line)]">
                      <td className="py-2 pr-3">{cohort.date}</td>
                      <td className="py-2 pr-3">{cohort.size}</td>
                      <td className="py-2 pr-3">
                        {cohort.d1} · {(cohort.d1_rate * 100).toFixed(0)}%
                      </td>
                      <td className="py-2">
                        {cohort.d7} · {(cohort.d7_rate * 100).toFixed(0)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card p-5">
          <div className="text-sm font-semibold">各轨道课时数</div>
          <div className="mt-4 space-y-3">
            {Object.entries(stats.lessons_by_track).map(([track, count]) => (
              <div key={track}>
                <div className="flex justify-between text-sm">
                  <span>{trackName[track] ?? track}</span>
                  <span className="text-[var(--muted)]">{count}</span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-[var(--paper-2)]">
                  <div className="h-full rounded-full bg-[var(--ink)]" style={{ width: `${(count / maxLessons) * 100}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card p-5">
          <div className="text-sm font-semibold">计划分布</div>
          <div className="mt-4 space-y-3">
            {Object.entries(stats.plans).map(([plan, count]) => (
              <div key={plan} className="flex items-center justify-between rounded-lg bg-[var(--paper-2)] px-3 py-2 text-sm">
                <span className="capitalize">{plan}</span>
                <span className="font-semibold">{count}</span>
              </div>
            ))}
            {Object.keys(stats.plans).length === 0 && <div className="text-sm text-[var(--muted)]">暂无数据</div>}
          </div>
        </div>
      </div>

      <div className="card overflow-hidden">
        <div className="border-b border-[var(--line)] px-5 py-3 text-sm font-semibold">最近完成</div>
        <table className="w-full text-left text-sm">
          <thead className="bg-[var(--paper-2)] text-xs text-[var(--muted)]">
            <tr>
              <th className="px-5 py-2 font-medium">用户</th>
              <th className="px-5 py-2 font-medium">课时</th>
              <th className="px-5 py-2 font-medium">得分</th>
              <th className="px-5 py-2 font-medium">时间</th>
            </tr>
          </thead>
          <tbody>
            {stats.recent.map((row, i) => (
              <tr key={i} className="border-t border-[var(--line)]">
                <td className="px-5 py-3">{row.name}</td>
                <td className="px-5 py-3 text-[var(--muted)]">{row.lesson_id}</td>
                <td className="px-5 py-3">{row.score}</td>
                <td className="px-5 py-3 text-[var(--muted)]">{new Date(row.completed_at + "Z").toLocaleString("zh-CN")}</td>
              </tr>
            ))}
            {stats.recent.length === 0 && (
              <tr>
                <td colSpan={4} className="px-5 py-6 text-center text-[var(--muted)]">
                  还没有学习记录
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
